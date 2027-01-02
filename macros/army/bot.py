"""Platooner: rolls for troops in Build an Army! and buys Medevac, Titan and Atlas Walker.

    .venv/bin/python -m macros.army.bot              # roll and buy until stopped
    .venv/bin/python -m macros.army.bot --rolls 1    # one roll, buying what's wanted, then stop
    .venv/bin/python -m macros.army.bot --dry-run    # press nothing: only read what is on the screen

How it plays, and what stops it: docs/PLATOONER.md.
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import time

from .. import roblox, settings, turning
from ..capture import screen_points
from ..errors import NeedRecovery, ScreenBlocked
from ..inputs import Controller, InputMonitor, Inputs, NotFocused, Paused, Stopped
from ..notify import notify
from ..registry import MACROS
from ..runner import EXIT_OK, BaseBot, app_hotkeys, setup_logging
from . import config
from .game import Game, Stuck, in_front, stands
from .reading import SURE_MARKS, TROOPS, same_roll, stand_names
from .tally import Tally

log = logging.getLogger("bot")
WATCH_S = 300.0                            # a dry run ends after this long without a new roll


def full_name(troop: str, version: str) -> str:
    return f"{version} {TROOPS[troop]}".strip()


class Bot(BaseBot):
    name = "Platooner"
    guard_args = {"span_s": 40.0}          # a roll takes about 4 s, whatever happens
    watch_note = "Platooner is watching. It presses nothing: roll as usual."

    def __init__(self, args):
        self.args = args
        self.cfg = config.load()
        self.ctl = Controller()
        self.ctl.on_change = self._on_state
        # a dry run may press nothing at all, not even by mistake
        self.inp = Inputs(self.ctl, screen_points(), self.cfg["no_click"], allow=MACROS["platooner"].allow,
                          dry=args.dry_run)
        self.inp.focus_check = in_front
        self.inp.drag_scale = turning.load()
        self.sched = Tally(os.path.join(config.DATA, "state.json"))
        self.game = Game(self.cfg, self.inp, self.ctl, self.sched, os.path.join(config.DATA, "debug"))
        self.monitor = InputMonitor(self.ctl, self.inp, auto_pause=not (args.no_auto_pause or args.dry_run),
                                    own_hotkeys=not args.app, ignore=app_hotkeys() if args.app else [])
        if args.app:
            self.monitor.touch_reason = "you used the mouse or keyboard"
        self.status.bind(self.sched)
        self.exit_code = EXIT_OK
        self.failures = self.not_focused = 0
        self._dialog_notified = 0.0
        self.started_up = False
        self.unread = self.failed_buys = 0       # in a row
        self.left: list | None = None            # wanted troops on the stands, still to buy (None: not looked yet)
        self.lost = False

    # ---------------------------------------------------------------- start
    def preflight(self) -> bool:
        if not roblox.is_running() and not self.args.dry_run:
            link = settings.load_env("platooner").get("ROBLOX_SERVER_LINK", "")
            url = roblox.deep_link_private(link) if link else None
            if url:
                self.status.activity("Opening your private server")
                roblox.open_url(url)
                end = time.time() + 60
                while not roblox.is_running() and time.time() < end and not self.ctl.stopped.is_set():
                    time.sleep(1)
        return super().preflight()

    # ----------------------------------------------------------------- run
    def step(self):
        try:
            self._round()
        except Stuck as e:
            self._stop_stuck(str(e))
        except Exception:                        # a pause, a dialog, lost: the view may be another one now
            self.lost = bool(self.left)
            raise

    def _round(self):
        g = self.game
        if getattr(self.args, "zoom_test", False) or getattr(self.args, "tilt_test", False):
            try:
                (g.zoom_test if getattr(self.args, "zoom_test", False) else g.tilt_test)()
            except (Paused, Stopped, ScreenBlocked):
                raise
            except Exception as e:               # (no recovery either: this check only zooms)
                log.warning("the zoom check ended early: %s", e)
            finally:                             # whatever happened: once is all
                self.ctl.stop("done")
            return
        g.trace = bool(self.args.rolls)
        if not g.squared:
            if not g.turn_known:
                self.status.activity("Checking the camera's sensitivity")
            sure = g.check_turn()
            self.status.activity("Finding the Roll button")
            g.zoom_out()
            if not sure and g.check_turn():      # (from here there is more to see)
                g.zoom_out()
            if not g.at_button():
                g.find_button()
            g.square()
            if g.stand():                        # (the boards are nearer now)
                g.square()
            self.started_up = True
            self.status.set(state="running")
            if self.args.rolls:
                g.picture("camera")
        if self.left is None:                    # just started, or interrupted: what is up already?
            self._see()
        walked, walked_once = bool(self.left), False
        while self.left:
            w = self.left[0]                     # (it stays on the list until it is known what became of it)
            if self.lost and not g._until(lambda k: g._nearest(k, w.troop, w.x), 0.4):
                self.left.pop(0)
                continue
            if walked_once:                      # from where the walk was measured, not from wherever the last one ended
                g.stand()
            walked_once = True
            self._buy(w)
        self.lost = False
        if walked:                               # back at the button, but maybe on its far side
            t0 = time.time()
            g.stand()
            log.info("into place %.1f s", time.time() - t0)
        if self.args.rolls and g.rolls >= self.args.rolls:
            self.ctl.stop("done")
            return
        self.left = None                         # (a pause from here on: look again what is up)
        self.status.activity("Rolling")
        rolled = g.roll()
        self._see(rolled=True)
        if not rolled and not self.left:
            raise Stuck("the game asks before it rolls past a rare troop. Buy it, or press Roll in its window, "
                        "then press Start")
        if self.args.rolls and g.rolls >= self.args.rolls and not self.left:
            self.ctl.stop("done")

    def _see(self, rolled: bool = False):
        g = self.game
        if not rolled and not g.rolls:           # nothing rolled in this run: the stands may well be empty
            lk = g.look()
            up = lk.wanted or any(c.kinds - {"name"} or c.y < 0.42 for c in lk.columns)
            self.left = g.read_names()[0] if up else []
            return
        try:
            self.left, read = g.read_names()
            if self.args.rolls:                  # a short test run
                g.picture("roll")
        except NeedRecovery:
            if rolled:
                raise
            self.left, read = [], 3              # interrupted, and the stands are empty now
        if read >= 3:
            self.unread = 0
        else:
            self.unread += 1
            self.sched.count("unread")
            if self.unread >= self.cfg["max_unread"]:
                raise Stuck(f"it couldn't read all three names in {self.unread} rolls in a row")
        self.sched.save()

    def _buy(self, w):
        g, name = self.game, full_name(w.troop, w.variant)
        for k in range(2):
            t0 = time.time()
            self.status.activity(f"Buying {name}")
            version = g.buy(w)
            w = self._met(g.want or w)           # (guessed by its price, and its name showed on the way)
            sure = version is not None and g.confirmed == "message"
            if sure:
                self._count(w, version, "its message")
            self.status.activity("Walking back to the Roll button")
            t1 = time.time()
            g.go_back()
            log.info("walk and buy %.1f s, back %.1f s", t1 - t0, time.time() - t1)
            if not sure and w.troop in g.words:          # the message came a little later
                version = g.words[w.troop]
                self._count(w, version, "its message")
            elif g.pressed and not sure:                 # E on its Buy!, but was it bought?
                g.stand()                            # (from where the stands' places are known)
                up = g.still_up(w)
                if w.troop in g.words:
                    version = g.words[w.troop]
                    self._count(w, version, "its message")
                elif g.rerolled and not w.guess:         # (a guess: only its price was the same)
                    log.warning("%s is gone and another troop is there: E rolled instead. Looking at the new ones", full_name(w.troop, w.variant))
                    self.left = None                     # (should this look be interrupted)
                    self._missed(w)
                    self._see(rolled=True)               # (unreadable is not empty: there are new ones)
                    return
                elif up is False and w.guess:            # bought, and its message named no wanted troop
                    self.left.pop(0)
                    log.info("not a wanted troop after all: only its price was the same")
                    return
                elif up is False:
                    version = version or w.variant
                    self._count(w, version, "its empty stand")
                else:
                    log.info("%s %s", full_name(w.troop, w.variant),
                             "is still on its stand" if up else "may have been bought: its stand could not be read")
                    version = None
            if version is not None:
                return
            if w.guess and k:                    # twice no wanted name came up there: it was some other troop's price
                self.left.pop(0)
                log.info("not a wanted troop after all")
                return
        self.left.pop(0)
        log.warning("could not buy %s", name)
        self._missed(w)

    def _missed(self, w):
        self.failed_buys += 1
        self.sched.count("missed")
        self.sched.save()
        self.status.event("missed", troop=w.troop, version=w.variant)
        if self.failed_buys >= self.cfg["max_failed_buys"]:
            raise Stuck(f"{self.failed_buys} purchases in a row didn't go through")

    def _met(self, w):
        """On the way to a guess it may have come to another troop of this roll. That one is then the one being bought,
        and the guess stays to do (live: a Medevac bought so struck a Titan off the list)."""
        if self.left[0].guess and w.troop != self.left[0].troop:
            i = next((i for i, o in enumerate(self.left) if i and o.troop == w.troop), None)
            if i is not None:
                self.left.insert(0, self.left.pop(i))
                return self.left[0]
            if "medevac" in (w.troop, self.left[0].troop):       # one nobody had read. (A Titan's price can be a badly read
                self.left.insert(0, w)                           # Atlas Walker's, the same stand; a Medevac's is neither's)
        return w

    def _count(self, w, version: str, by: str):
        self.left.pop(0)
        self.failed_buys = 0
        self.sched.bought(w.troop, version)
        self.status.event("bought", troop=w.troop, version=version)
        log.info("bought %s (by %s)", full_name(w.troop, version), by)

    # --------------------------------------------------------------- lost
    def _recover(self, why: str):
        if roblox.screen_locked():
            return
        owner = roblox.blocking_dialog()
        if owner:
            raise ScreenBlocked(owner)
        self.failures += 1
        self.inp.release_all()
        log.warning("lost: %s", why)
        if self.failures >= self.cfg["max_lost"]:
            self._stop_stuck(f"it got lost {self.failures} times in a row ({why})")
            return
        self.status.activity("Finding the Roll button", detail=why)
        self.status.event("recover", text=why)
        try:
            self.game.ensure_focus()
            self.game.find_button()
        except Stuck as e:
            self._stop_stuck(str(e))
        except (NeedRecovery, NotFocused) as e:
            log.warning("not found yet: %s", e)

    # ------------------------------------------------------------- dry run
    def dry_run(self):
        """Press nothing. Say what is read, and what would be bought, while the user rolls."""
        self.status.set(state="running", activity="Watching. It presses nothing")
        seen, shots, last, since, again = [], 0, "", time.monotonic(), 0.0
        try:
            while not self.ctl.stopped.is_set() and time.monotonic() - since < WATCH_S:
                if self.ctl.paused.is_set():
                    time.sleep(0.3)
                    continue
                try:
                    lk = self.game.look(safe=False)
                except (NotFocused, ScreenBlocked):
                    time.sleep(1.0)
                    continue
                if lk.marks < SURE_MARKS:                    # not the game: nothing of it is written down
                    if last != "away":
                        last = "away"
                        log.info("the game isn't on the screen")
                    continue
                names = stand_names(lk.frame.text, lk.frame.W, lk.frame.H)
                want = [full_name(w.troop, w.variant) for w in lk.wanted]
                line = (f"roll {_at(lk.roll)} buy {_at(lk.buy)} button {_at(lk.button)} board {_at(lk.board)} "
                        f"names {names} labels {[(c.names[:1], _at((c.x, c.y))) for c in lk.columns if c.whole]} "
                        f"wanted {want} bought {lk.bought}"
                        f"{' ALERT ' + lk.alert if lk.alert else ''}")
                if line != last:
                    last = line
                    log.info("%.2f %s", lk.t % 1000, line)
                if again and time.monotonic() >= again:      # once more, with every name there
                    again = 0.0
                    self.game.save_debug(lk, "names", full=True)
                    if self.args.rolls and shots >= self.args.rolls:
                        break
                if len(names) >= 2 and not (seen and same_roll(names, seen)):
                    seen, shots, since = names, shots + 1, time.monotonic()
                    again = since + 1.0
                    log.info("--- roll %d: %s", shots, names)
                    self.sched.last = [{"name": c["name"], "want": c["want"]} for c in stands(lk)]
                    self.status.activity(f"Would buy {want[0]}" if want else "Nothing to buy in this roll")
                    self.game.save_debug(lk, "names", full=True)
        except (Stopped, Paused):
            pass
        self.status.set(state="stopped", activity="Stopped")
        notify(f"Done watching. Platooner saw {shots} roll{'' if shots == 1 else 's'} and pressed nothing.")


def _at(p) -> str:
    return f"({p[0]:.3f},{p[1]:.3f})" if p else "-"


def main(argv=None):
    ap = argparse.ArgumentParser(description="Platooner: rolls for troops in Build an Army!")
    ap.add_argument("--dry-run", action="store_true", help="press nothing, only read the screen")
    ap.add_argument("--rolls", type=int, default=0, help="stop after this many rolls")
    ap.add_argument("--tilt-test", action="store_true", help="only tilt the camera, in steps, with a picture of each")
    ap.add_argument("--zoom-test", action="store_true", help="only zoom, in steps, with a picture of each")
    ap.add_argument("--no-auto-pause", action="store_true", help="only the hotkeys pause it")
    ap.add_argument("--no-monitor-ok", action="store_true", help="run even if the input monitor cannot start")
    ap.add_argument("-v", "--verbose", action="store_true")
    ap.add_argument("--app", action="store_true", help="run by the app (status pipe, its settings)")
    args = ap.parse_args(argv)
    if args.app:
        try:
            sys.stdout.reconfigure(line_buffering=True)
        except (AttributeError, ValueError):
            pass
    os.makedirs(config.DATA, exist_ok=True)
    setup_logging(args.verbose, config.DATA)
    try:
        sys.exit(Bot(args).run())
    except KeyboardInterrupt:
        log.info("stopped")
        sys.exit(0)


if __name__ == "__main__":
    main()
