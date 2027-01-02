"""Main program: keeps all 15 machines cooking.

    .venv/bin/python -m macros.sandwich.bot            # normal run
    .venv/bin/python -m macros.sandwich.bot --dry-run  # 100 lever pulls, never buys
    .venv/bin/python -m macros.sandwich.bot --once     # one delivery of each food, then exit

Control+Option+P (or fn+F8) pause/resume, Control+Option+Q (or fn+F9) quit.\nTouching the keyboard/trackpad pauses the bot.
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import time
import traceback

from .. import paths, roblox, status, turning
from .. import settings as app_settings
from . import config
from . import vision as V
from ..capture import screen_points
from .config import DATA, FOODS
from .game import Game, NeedRecovery, NoFreeMachine, ScreenBlocked
from ..inputs import Controller, InputMonitor, Inputs, NotFocused, Paused, Stopped
from ..notify import notify
from ..runner import EXIT_OK, BaseBot, app_hotkeys, setup_logging
from ..registry import MACROS
from .rescue import Rescue
from .scheduler import Scheduler

log = logging.getLogger("bot")



class Bot(BaseBot):
    name = "Sandwicher"
    wait_errors = (NoFreeMachine,)

    def __init__(self, args):
        self.args = args
        self.cfg = config.load()
        self.env = config.load_env()
        self.T = self.cfg["timing"]
        self.ctl = Controller()
        self.ctl.on_change = self._on_state
        self.inp = Inputs(self.ctl, screen_points(), self.cfg["screen"]["no_click"],
                          allow=MACROS["sandwicher"].allow)
        self.inp.focus_check = roblox.frontmost_is_roblox
        self.inp.drag_scale = turning.load()
        self.sched = Scheduler(os.path.join(DATA, "state.json"), self.cfg["machines_per_type"],
                               self.T["ready_margin_s"])
        rc = self.cfg["rescue"]
        if args.app:
            # run by the app: its settings decide (Claude only when switched on there)
            st = app_settings.load()
            self.cfg["collect_below"] = st["macros"]["sandwicher"]["collect_below"]
            rescue_on = st["rescue"]["enabled"] and bool(self.env.get("ANTHROPIC_API_KEY"))
        else:
            rescue_on = rc["enabled"]
        self.rescue = Rescue(self.env.get("ANTHROPIC_API_KEY"), self.sched, rc["daily_cap_usd"],
                             rescue_on and not args.no_rescue)
        self.game = Game(self.cfg, self.inp, self.ctl, self.sched, self.env, self.rescue,
                         debug_dir=os.path.join(DATA, "debug"))
        # with the app, its hotkeys (handled there) are not 'touching the keyboard'
        ignore = app_hotkeys() if args.app else []
        self.monitor = InputMonitor(self.ctl, self.inp, auto_pause=not args.no_auto_pause,
                                    own_hotkeys=not args.app, ignore=ignore)
        if args.app:
            self.monitor.touch_reason = "you used the mouse or keyboard"
        self.status.bind(self.sched, self.game)
        self.failures = 0
        self.not_focused = 0            # Roblox would not come to the front, in a row
        self.exit_code = EXIT_OK
        self.held_failures = 0          # times the held food's machine was not found free
        self.held_retry_at = 0.0        # ...and not looked for again before this
        self.not_before: dict[str, float] = {}   # food -> not fetched before (trashed: nowhere to go)
        self.fetch_blocks: dict[str, int] = {}   # food -> such trashes in a row
        self.confirmed: dict[str, float] = {}    # machine type -> last read made to confirm a decision
        self._dialog_notified = 0.0     # last "a dialog covers Roblox" notification
        self.started_up = False
        self.last_safety = 0.0
        self.last_summary = 0.0
        self.once_done: set[str] = set()

    # ------------------------------------------------------------- helpers
    @property
    def holding(self) -> str | None:
        """Which food we carry; saved in state.json so a restart remembers it."""
        return self.sched.learned.get("holding")

    @holding.setter
    def holding(self, key: str | None):
        if self.sched.learned.get("holding") != key:
            self.sched.learned["holding"] = key
            self.sched.save()
            self.held_failures = 0
            self.held_retry_at = 0.0

    def idle_until(self, t_end: float):
        """Wait (interruptibly) while keeping Roblox from idling us out."""
        while True:
            self.ctl.check()
            now = time.time()
            if now >= t_end:
                return
            if now - self.last_safety >= self.T["safety_check_every_s"]:
                self.last_safety = now
                fr = self.game.snap()
                if not fr.roblox:
                    raise NotFocused("Roblox is not in front")
                if not V.in_game(fr):           # a dialog dims the HUD; a disconnect hides it
                    raise NeedRecovery("state changed while idle")
            if now - self.game.last_input_time >= self.T["anti_afk_every_s"]:
                self.game.anti_afk()
            if now - self.last_summary >= 600:
                self.last_summary = now
                log.info("status: %s | stats %s", self.sched.summary(), self.sched.stats)
            time.sleep(min(2.0, max(0.05, t_end - now)))

    def dry_run(self):
        counts = self.game.dry_roll(self.args.pulls)
        log.info("dry-run label counts: %s", counts)
        print("dry-run results:", counts)

    def on_wait_error(self, e):
        self._no_free_machine(str(e))

    # ---------------------------------------------------------------- trip
    def trip(self, wanted_keys: set[str], deliver: bool = True):
        """Fetch one of ``wanted_keys`` and deliver it. With ``deliver=False``
        (every machine busy) only fetch it and keep it until its machine frees."""
        g = self.game
        fr = g.home()
        if V.holding_food(fr):
            if self.holding:
                candidates = [FOODS[self.holding]]
            else:   # unknown (e.g. first run after a crash): try each machine type
                guess = g.identify_held()
                candidates = ([guess] if guess else []) + [f for f in FOODS.values() if f is not guess]
            for food in candidates:
                log.info("holding food (%s?); trying to deliver it", food.name)
                try:
                    g.deliver(food)
                except NoFreeMachine:
                    if len(candidates) > 1:
                        g.home()
                        continue
                    raise
                self.holding = None
                self.once_done.add(food.key)
                self.fetch_blocks.pop(food.key, None)
                return
            if self.holding:
                raise NoFreeMachine(candidates[0].machine)
            # unknown food that fits nowhere right now: not worth blocking every trip for
            if not g.trash("unknown held food with no free machine"):
                raise NeedRecovery("could not trash the unknown held food")
            return
        lost = FOODS[self.holding] if self.holding else None
        self.holding = None
        if lost is not None:
            # we thought we carried it, but the hands are empty: it went into a
            # machine before an interruption, which may still need starting. Then
            # fetch whatever is wanted now -- not only that food again.
            log.info("not holding %s any more; checking its %s, then choosing again", lost.name, lost.machine)
            wanted_keys = self._wanted_keys()
        try:
            if lost is not None and lost.floor == "top":
                g.go_up()
                g.finish_pending(g.snap(), floor="top", peek=True)
                g.home()
            elif g.finish_pending(fr, floor="ground", peek=lost is not None):
                g.home()
        except NeedRecovery as e:
            log.warning("pending machine: %s", e)
            g.home()
        if deliver:
            wanted_keys = self._verify_unknowns(wanted_keys)
        if not wanted_keys:
            return
        key = g.roll(wanted_keys)
        if key is None:
            raise NeedRecovery("lever produced no wanted food")
        food = FOODS[key]
        self.status.activity(f"Buying {food.name}")
        if not g.buy(food):
            raise NeedRecovery(f"could not buy {food.name}")
        self.holding = key
        # money is rarely short: only walk to the Collect pad when the balance is low
        # misreads lose digits or the suffix ('37.78Qa' as '37.7B'), so a single low
        # reading proves nothing: the best of three must be low
        # one look at the balance; two more only when it seems low (a misread
        # must not send it collecting)
        reads = [b for b in (V.read_balance(g.snap()),) if b is not None]
        if not reads or reads[0] < self.cfg["collect_below"]:
            reads += [b for b in (V.read_balance(g.snap()) for _ in range(2)) if b is not None]
        bal = max(reads) if reads else None
        if bal is not None:
            self.status.set(balance=bal)
        if bal is not None and bal < self.cfg["collect_below"]:
            log.info("balance looks low (%s): collecting", ", ".join(f"{b:.4g}" for b in reads))
            g.collect()
        if not deliver:
            log.info("holding %s until a %s frees up", food.name, food.machine)
            return
        g.deliver(food)
        self.holding = None
        self.once_done.add(food.key)
        self.fetch_blocks.pop(food.key, None)
        g.home()

    def _wanted_keys(self, now: float | None = None) -> set[str]:
        """Foods worth fetching now (a free or unknown machine of their type)."""
        now = now or time.time()
        wanted = self.sched.wanted(now)
        if self.args.once:
            wanted = [f for f in wanted if f.key not in self.once_done]
        return {f.key for f in wanted if now >= self.not_before.get(f.key, 0.0)}

    def _verify_unknowns(self, wanted_keys: set[str]) -> set[str]:
        """Never buy a food whose machines are only 'unknown' (not seen free):
        holding food with nowhere to put it would block every other machine.
        Look first; whatever is still unconfirmed is rechecked later."""
        now = time.time()
        out = set()
        for key in sorted(wanted_keys, key=lambda k: FOODS[k].priority):
            food = FOODS[key]
            # trust 'free' only from a fresh look: an expired timer may have been a
            # misread, and a bought food with nowhere to go blocks every other trip
            last = max(self.game.scanned_at.get(food.floor, 0), self.game.scanned_at.get(food.machine, 0))
            fresh = now - last < (60 if food.floor == "ground" else 120)
            if fresh and self.sched.free_count(food.machine, now) > 0:
                out.add(key)
                continue
            self.game.scan(food.machine)
            if self.sched.free_count(food.machine) > 0:
                out.add(key)
            else:
                self.sched.presume_busy(food.machine, self.T["unknown_recheck_s"])
                log.info("no confirmed free %s; will recheck in %ds", food.machine, self.T["unknown_recheck_s"])
        return out

    # ---------------------------------------------------------------- loop
    def step(self):
        if not self.started_up:
            self.status.activity("Getting ready")
            self.game.ensure_focus()
            fr = self.game.snap()
            if not V.in_game(fr):
                self.status.activity("Joining the game")
                self.game.recover("startup: not in game")
            self.status.activity("Setting up the camera")
            self.game.normalize_camera("startup")
            if not self.args.skip_scan:
                self.game.scan_ground()
                self.game.scan("board")
            self.started_up = True
            if not self.ctl.paused.is_set():
                self.status.set(state="running")
            log.info("startup complete: %s", self.sched.summary())
        # a machine loaded but never started earns nothing: start it first. Rows are
        # walked to with the camera squared on the plate, which held food hides:
        # with food in hand that waits until it is delivered
        if not self.holding:
            for m in ("toaster", "pan", "board"):
                if self.game.pending[m] and self.game.mapped(m):
                    self.game.start_pending_row(m)
                    return
            # a row whose machines may be mixed up (e.g. after a delivery found by sight)
            for m in list(self.game.rescan):
                t0 = time.time()
                self.game.scan(m)
                log.info("re-read the %s row in %.1f s", m, time.time() - t0)
                if m in self.game.rescan:          # could not be read now: not again at once
                    self.game.rescan.discard(m)
                    self.game.scanned_at[m] = 0.0  # ...but soon (the idle recheck)
                return
        now = time.time()
        if self.args.once and len(self.once_done) >= len(FOODS):
            raise Stopped("--once finished")
        foods = self._foods()
        # carrying something already: it can only go into its own machine type
        if self.holding:
            food = FOODS[self.holding]
            # its machine was not found free: look again once the recheck is due, not
            # sooner (live: reading 'free' again at once and walking to the same running
            # machine looped every 16 s for 22 minutes), and read the real timers first
            retry = self.held_retry_at if self.held_failures else 0.0
            if self.held_failures and now >= retry:
                self.game.scan(food.machine)
                now = time.time()
            # after a failed look, only timers actually read count for the held food
            t = self.sched.next_ready(food.machine, now, known_only=self.held_failures > 0)
            alt = self.sched.next_event(now, [f for f in foods if f.key != food.key], known_only=True)
            # decide to trash only when the other machine is about to free: until
            # then a hidden machine may turn up free (live: a strudel was trashed
            # for a pan 43 min away, and once a minute before its toaster freed) --
            # and never while its own machine frees about as soon (live: a strudel
            # was trashed a minute before its toaster freed, then bought again)
            look = self.T["trash_lookahead_s"]
            alt_soon = alt is not None and alt[0] - now <= look
            if alt_soon and t - alt[0] > self.T["switch_margin_s"]:
                if self._confirm(alt[1].machine, now, fresh_s=60):
                    return                       # that row read again first: decide with it
                own = f"only at {_hm(t)}" if t != float("inf") else "at a time not read"
                why = f"a {alt[1].machine} frees at {_hm(alt[0])}, the {food.machine} {own}"
                if self.held_failures:
                    n = self.held_failures
                    why += f" (no free {food.machine} found {n} time{'s' if n > 1 else ''})"
                self._drop_held(why)
                return
            # wake for the first read timer, a recheck of machines we cannot see
            # (one may be free), or the moment the trash question comes up
            wake = self.sched.next_ready(food.machine, now) if self.held_failures else t
            wake = max(wake, retry)
            if alt is not None and alt[0] - look > now:
                wake = min(wake, alt[0] - look)
            if wake == float("inf"):
                wake = now + 60                  # no timer read for it at all: look again soon
            if wake > now:
                if wake - now > 120 and self._recheck_a_row(now):
                    return                       # time to spare: a row was read again first
                log.info("holding %s; next look for a free %s at %s (%s)", food.name, food.machine,
                         time.strftime("%H:%M:%S", time.localtime(wake)), self.sched.summary())
                nm = self.sched.next_machine(food.machine, now)
                self.status.activity(f"Holding {food.name} until a {status.MACHINE_NAME[food.machine].lower()} "
                                     f"is free", wait_until=wake,
                                     target=(food.machine, nm[0]) if nm and self.game.mapped(food.machine) else None)
                self.idle_until(wake)
                return                           # decide again with fresh times
            self.trip({food.key})
            return
        wanted = self._wanted_keys(now)
        if wanted:
            self.trip(wanted)
            return
        # real timers decide what to fetch; an unknown machine's recheck time is not one
        nxt = self.sched.next_event(now, foods, known_only=True) or self.sched.next_event(now, foods)
        if nxt is None:
            if self.args.once:
                raise Stopped("--once: nothing left to do")
            self.status.activity("Waiting for a machine to free up", wait_until=now + 60)
            self.idle_until(now + 60)
            return
        # every machine is busy: with time to spare, learn a missing route first
        # (empty-handed: walks to a running machine, never presses anything there)
        wake, food = nxt
        if wake - now > 240 and self.game.learn_a_route(now):
            return
        # make sure that machine does free first before rolling for it: its row is read
        # again unless read lately (a misread, or food booked to the wrong machine,
        # had food fetched for a machine an hour from free, then trashed)
        if self._confirm(food.machine, now, fresh_s=self.T["confirm_fresh_s"]):
            return
        # then fetch the food whose machine frees first now, and keep it until then
        # (the roll takes a while anyway)
        log.info("all machines busy; a %s frees first, at %s: fetching %s now (%s)", food.machine,
                 time.strftime("%H:%M:%S", time.localtime(wake)), food.name, self.sched.summary())
        self.status.activity(f"Every machine is cooking: getting {food.name} ready for the next "
                             f"{status.MACHINE_NAME[food.machine].lower()}", wait_until=wake)
        self.trip({food.key}, deliver=False)

    def _recheck_a_row(self, now: float) -> bool:
        """With time to spare, read a mapped row not read for a while: a timer
        misread or a delivery that went to a neighbour shows up within minutes
        instead of leaving a machine idle for an hour."""
        g = self.game
        retry = self.__dict__.setdefault("_recheck_retry", {})
        for m in ("toaster", "pan", "board"):
            if g.mapped(m) and now - g.scanned_at.get(m, 0) > self.T["row_recheck_s"] \
                    and now >= retry.get(m, 0):
                if g.scan_row(m) is None:
                    # unreadable now (held food hides the plate the camera is squared
                    # on): not again at once -- live, this looped every 4 s
                    retry[m] = now + 300
                return True
        return False

    def _no_free_machine(self, machine: str) -> None:
        """No free machine of this type was found where one was expected."""
        # holding food: look again in a minute (a timer read a little early), then
        # less and less often -- never the same failed look in a loop
        u = self.T["unknown_recheck_s"]
        recheck = (60, u, 2 * u, 3 * u)[min(self.held_failures, 3)] if self.holding else u
        if self.holding:
            self.held_failures += 1
            self.held_retry_at = time.time() + recheck
        log.warning("no empty %s visible; rechecking in %ds", machine, recheck)
        if machine in self.sched.slots:
            self.sched.presume_busy(machine, recheck)
        else:
            time.sleep(60)

    def _confirm(self, machine: str, now: float, fresh_s: float) -> bool:
        """A decision rests on this machine type's timers (fetching its food, or
        trashing other food for it): read its row again first, unless it was read
        within ``fresh_s`` -- then a misread or food booked to the wrong machine
        costs nothing. Mapped rows only (boards tracked as a group are read at each
        look upstairs), and one such read per row every two minutes at most,
        whether it worked or not. True if a read was tried: decide again with what
        it showed."""
        g = self.game
        if not g.mapped(machine):
            return False
        if now - g.scanned_at.get(machine, 0.0) < fresh_s or now - self.confirmed.get(machine, 0.0) < 120:
            return False
        self.confirmed[machine] = now
        log.info("reading the %s row again before deciding", machine)
        g.scan_row(machine)
        return True

    def _foods(self):
        """Foods in play: all of them (or those not yet done with --once), except a
        food just trashed for want of a free machine."""
        now = time.time()
        return [f for f in FOODS.values() if not (self.args.once and f.key in self.once_done)
                and now >= self.not_before.get(f.key, 0.0)]

    def _drop_held(self, why: str):
        """Trash the held food: it is the wrong one to wait with."""
        g = self.game
        key, failed = self.holding, self.held_failures
        fr = g.home()
        if V.holding_food(fr) and not g.trash(why):
            raise NeedRecovery("could not trash the held food")
        self.holding = None
        if key and failed:
            # its machine was looked for and not found free: fetching the same food at
            # once only repeats that (live: raspberry bought and trashed 27 times in
            # two hours). Not before a while, longer each time in a row
            n = self.fetch_blocks.get(key, 0) + 1
            self.fetch_blocks[key] = n
            secs = min(3600, 600 * 2 ** (n - 1))
            self.not_before[key] = time.time() + secs
            log.info("not fetching %s again for %d min", FOODS[key].name, secs // 60)

    def _recover(self, why: str):
        if roblox.screen_locked():
            return                          # the main loop waits for the unlock
        owner = roblox.blocking_dialog()
        if owner:
            raise ScreenBlocked(owner)      # waited for, not recovered from
        self.failures += 1
        self.sched.count("failures")
        self.inp.release_all()
        if self.failures >= 15:
            self._stop_stuck(f"it could not get back on track after {self.failures} tries ({why})")
            return
        self.status.activity("Getting back on track", detail=why)
        self.status.event("recover", text=why)
        try:
            if self.failures >= 3 and self.rescue.available:
                fr = self.game.snap()
                self.game.save_debug(fr, "rescue")
                res = self.rescue.ask(fr.img, f"{why}; failures in a row: {self.failures}; "
                                              f"holding: {self.holding}; machines: {self.sched.summary()}")
                if res:
                    self._apply_rescue(res[0])
                    return
            if self.failures == 8:
                notify(f"Sandwicher is struggling ({why}); still trying. It stops after 15 tries in a row.")
            if self.failures >= 8:
                self._nap(30)
            try:
                self.game.recover(why)
            except ScreenBlocked:
                self.failures -= 1          # a dialog in the way is not the bot failing
                raise
        except (Paused, Stopped, ScreenBlocked):
            raise
        except NeedRecovery as e:
            log.warning("recovery failed: %s", e)
            self._nap(min(60, 5 * self.failures))
        except NotFocused:
            roblox.focus()
        except Exception:
            log.error("recovery crashed:\n%s", traceback.format_exc())
            self._nap(10)

    def _apply_rescue(self, action: str):
        if action == "stop_and_alert":
            self.ctl.stop("rescue advisor asked for a human")
            notify("STOPPED: it couldn't find its way back. Check Roblox.")
            return
        g = self.game
        # Claude looked at an older picture: a purchase window open now comes first
        fr = g.snap()
        pw = V.purchase_window(fr) if g.is_roblox(fr) and not V.in_game(fr) else None
        if pw:
            g.close_purchase(fr, pw)
            return
        step = {"walk_forward": "w", "walk_back": "s", "walk_left": "a", "walk_right": "d"}
        if action == "press_home":
            g.home()
        elif action == "go_up":
            g.go_up()
        elif action in ("rotate_left", "rotate_right"):
            g.rotate(-1 if action == "rotate_left" else 1)
        elif action in step:
            self.inp.hold([step[action]], 0.3)
        elif action == "close_purchase_window":
            log.info("no purchase window is open any more")
        elif action == "click_reconnect":
            g.recover("rescue: reconnect")
        elif action == "rejoin_server":
            g.rejoin()
        elif action == "wait":
            time.sleep(8)


def _hm(t: float) -> str:
    return "an unknown time" if t == float("inf") else time.strftime("%H:%M:%S", time.localtime(t))


def main(argv=None):
    ap = argparse.ArgumentParser(description="My Giant Sandwich AFK bot")
    ap.add_argument("--dry-run", action="store_true", help="pull the lever N times without buying, log labels")
    ap.add_argument("--pulls", type=int, default=100)
    ap.add_argument("--once", action="store_true", help="deliver one of each food, then exit")
    ap.add_argument("--skip-scan", action="store_true", help="skip the startup timer scan")
    ap.add_argument("--no-rescue", action="store_true", help="never call Claude")
    ap.add_argument("--no-auto-pause", action="store_true", help="only F8/F9 pause/stop")
    ap.add_argument("--no-monitor-ok", action="store_true", help="run even if the input monitor cannot start")
    ap.add_argument("-v", "--verbose", action="store_true")
    ap.add_argument("--app", action="store_true", help="run by the app (status pipe, its settings)")
    args = ap.parse_args(argv)
    if args.app:
        try:
            sys.stdout.reconfigure(line_buffering=True)
        except (AttributeError, ValueError):
            pass
    paths.bring_over()
    os.makedirs(DATA, exist_ok=True)
    setup_logging(args.verbose, DATA)
    try:
        sys.exit(Bot(args).run())
    except KeyboardInterrupt:          # Control-C / the runner's 'stop': already cleaned up
        log.info("stopped")
        sys.exit(0)


if __name__ == "__main__":
    main()
