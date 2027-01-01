"""What every macro's bot does around its own steps: permissions, the main loop,
pausing, waiting for the unlock or a system dialog, and the guards that keep it
from ever running away. A macro subclasses ``BaseBot`` and gives it ``step()``.

Each guard is here because the thing it stops was seen live (see CLAUDE.md).
"""
from __future__ import annotations

import collections
import fcntl
import logging
import logging.handlers
import os
import subprocess
import sys
import tempfile
import threading
import time
import traceback

import objc

from . import console, keys, roblox, status, sysmon
from . import settings as app_settings
from .capture import snap
from .errors import NeedRecovery, ScreenBlocked
from .inputs import NotFocused, Paused, Stopped
from .notify import notify

log = logging.getLogger("bot")

# exit codes (read by app/controller.py)
EXIT_OK = 0          # stopped by the user, or finished
EXIT_SETUP = 2       # a permission is missing (or another macro runs): nothing a restart would fix
EXIT_MEMORY = 3      # stopped itself, using too much memory: a fresh start fixes it
EXIT_STUCK = 4       # stopped itself, repeating or failing over and over: needs a person


class RunawayGuard:
    """Real steps take seconds to minutes (a trip, a wait, a row read). Twenty within
    a minute means something repeats without getting anywhere -- live, a re-read that
    could not succeed ran every 4 s, and route learning burned through every machine
    in 5 s. Each such burst slows the bot down for longer; the fifth stops it."""

    def __init__(self, window: int = 20, span_s: float = 60.0, max_spins: int = 5, calm_s: float = 900.0):
        self.recent: collections.deque = collections.deque(maxlen=window)
        self.span_s, self.max_spins, self.calm_s = span_s, max_spins, calm_s
        self.spins, self.last_spin = 0, 0.0

    def step(self, now: float) -> float:
        """Record a finished step: 0 (fine), seconds to slow down, or -1 (stop)."""
        self.recent.append(now)
        if len(self.recent) == self.recent.maxlen and now - self.recent[0] < self.span_s:
            self.recent.clear()
            self.spins, self.last_spin = self.spins + 1, now
            return -1 if self.spins >= self.max_spins else 15.0 * self.spins
        if self.spins and now - self.last_spin > self.calm_s:
            self.spins = 0
        return 0


def setup_logging(verbose: bool, data_dir: str) -> None:
    os.makedirs(os.path.join(data_dir, "logs"), exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s", "%Y-%m-%d %H:%M:%S")
    fh = logging.handlers.RotatingFileHandler(os.path.join(data_dir, "logs", "bot.log"),
                                              maxBytes=5_000_000, backupCount=5)
    fh.setFormatter(fmt)
    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    root = logging.getLogger()
    root.setLevel(logging.DEBUG if verbose else logging.INFO)
    root.addHandler(fh)
    root.addHandler(sh)


def app_hotkeys() -> list[tuple[int, int]]:
    """The app's hotkeys as (key code, modifier flags): handled by the app."""
    st = app_settings.load()
    return [(hk["code"], keys.flags_of(hk["mods"])) for hk in st["hotkeys"].values()]


def _lock_path() -> str:
    """In the user's own temp folder as macOS names it, not $TMPDIR: bots started from
    different places must meet at the same file."""
    try:
        d = os.confstr(65537)            # _CS_DARWIN_USER_TEMP_DIR
    except (ValueError, OSError):
        d = None
    return os.path.join(d or tempfile.gettempdir(), "macros-bot.lock")


def only_one():
    """The one lock every macro holds while it runs: there is one Roblox, one mouse
    and one keyboard. The open file (keep it), or None when another holds it. macOS
    lets go of it however the process ends."""
    f = open(_lock_path(), "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


class BaseBot:
    """Needs, set by the subclass: args, cfg, ctl, inp, monitor, game (last_input_time,
    invalidate_home()), sched (save(), stats), started_up, not_focused, failures,
    exit_code, _dialog_notified -- and step(), dry_run(), _recover(why)."""
    status = status.STATUS          # live status for the app (a no-op otherwise)
    name = "The macro"
    wait_errors: tuple = ()         # exceptions of the macro's own, handed to on_wait_error
    guard_args: dict = {}           # RunawayGuard's limits, if its steps are shorter
    watch_note = ""                 # said when a dry run starts, if it presses nothing

    def _on_state(self, msg: str):
        if self.args.app:
            # the app shows pauses and stops itself (window, overlay, notifications)
            if msg.startswith("paused"):
                self.status.set(state="paused", pause_reason=self.ctl.reason)
            elif msg == "resumed":
                self.status.set(state="running" if self.started_up else "starting", pause_reason="")
            elif msg.startswith("stopped"):
                self.status.set(state="stopping")
            return
        notify(f"Bot {msg}")

    def preflight(self) -> bool:
        self.monitor.start()
        self.monitor.ok.wait(3)
        if not self.monitor.ok.is_set():
            print("\n!! Could not watch the keyboard/trackpad (needed for F8/F9 and auto-pause).\n"
                  "   System Settings > Privacy & Security > Input Monitoring: enable Terminal, then restart Terminal.\n")
            self.status.event("error", code="input_monitoring",
                              text="Macros can't watch the keyboard and trackpad. Allow Input Monitoring "
                                   "in System Settings, then quit and reopen Macros.")
            if not self.args.no_monitor_ok:
                return False
        if not roblox.is_running():
            log.info("Roblox is not running; it will be launched")
            self.status.activity("Opening Roblox")
        else:
            self.status.activity("Switching to Roblox")
            roblox.focus()
        fr = snap()
        if roblox.frontmost_is_roblox() and fr.img.std() < 3:
            print("!! Screen capture returned a blank image. Grant Screen Recording to Terminal.")
            self.status.event("error", code="screen_recording",
                              text="Macros can't see the screen. Allow Screen Recording in System Settings, "
                                   "then quit and reopen Macros.")
            return False
        return True

    def run(self):
        if self.args.app:
            console.start(self.ctl, source="the app", on_status=self.status.emit)
        self._lock = only_one()
        if self._lock is None:
            text = "Another macro is already running: only one can play Roblox at a time. Stop it first."
            log.error(text)
            self.status.event("error", code="already_running", text=text)
            self.status.set(state="stopped")
            return EXIT_SETUP
        if not self.preflight():
            self.status.set(state="stopped")
            return EXIT_SETUP
        caf = subprocess.Popen(["caffeinate", "-dimsu", "-w", str(os.getpid())])
        threading.Thread(target=self._watch_memory, daemon=True, name="memory").start()
        if not self.args.app:
            console.start(self.ctl)
            print("\nRunning. " + console.HELP + "\n(also: Control+Option+P pause/resume, Control+Option+Q quit)\n")
            notify(self.args.dry_run and self.watch_note
                   or f"{self.name} started. Touching the trackpad pauses it; resume with Control+Option+P.", sound=False)
        if self.args.dry_run:
            try:
                self.game.ensure_focus()
                self.dry_run()
            finally:
                self.inp.release_all()
                caf.terminate()
            return 0
        guard = RunawayGuard(**self.guard_args)
        try:
            while True:
                if roblox.screen_locked() and not self._wait_unlocked():
                    break
                try:
                    with objc.autorelease_pool():  # nothing Cocoa hands back outlives a step
                        self.step()
                    self.failures = 0
                    self.not_focused = 0
                except Paused:
                    if not self._wait_while_paused():
                        break
                    continue                     # a pause is not a step
                except Stopped as e:
                    log.warning("stopping: %s", e)
                    break
                except ScreenBlocked as e:
                    if not self._wait_unblocked(str(e)):
                        break
                    continue                     # waiting on the user is not a step
                except NotFocused:
                    self.inp.release_all()
                    owner = roblox.blocking_dialog()
                    if owner:                    # a dialog took the focus: the same wait
                        if not self._wait_unblocked(owner):
                            break
                        continue
                    self.not_focused += 1
                    if self.not_focused >= 10:
                        # never looping on it: after ~a minute, the usual recovery
                        self.not_focused = 0
                        self._safe_recover("Roblox would not come to the front")
                    else:
                        roblox.focus()
                        time.sleep(1)
                except self.wait_errors as e:
                    self.on_wait_error(e)
                except NeedRecovery as e:
                    self._safe_recover(str(e))
                except Exception as e:  # never crash overnight; log, recover, continue
                    log.error("unexpected error: %s\n%s", e, traceback.format_exc())
                    self._safe_recover(f"error: {e}")
                if self.ctl.stopped.is_set():
                    break
                act = guard.step(time.time())
                if act < 0:
                    self._stop_stuck("it kept repeating the same steps without getting anywhere")
                    break
                if act > 0:
                    log.warning("runaway guard: 20 steps in under a minute; slowing down %ds", act)
                    self.status.activity("Slowing down: the same steps kept repeating")
                    self._nap(act)
        finally:
            self.inp.release_all()
            caf.terminate()
            self.sched.save()
            log.info("final stats: %s", self.sched.stats)
            if self.args.app:
                self.status.set(state="stopped", activity="Stopped", target=None, wait_until=None)
            else:
                notify(f"{self.name} stopped: {self.ctl.reason or 'exit'}")
        return self.exit_code

    def _watch_memory(self):
        """Every 10 s, the bot's own memory footprint. Over the limit it stops itself
        (the app starts a fresh one): a leak can never grow until macOS has to step in
        (live, before this: 2.3 GB in 80 s, killed by the system, the Mac struggling)."""
        limit = float(self.cfg.get("memory_limit_mb", 1500))
        while not self.ctl.stopped.is_set():
            mb = sysmon.footprint_mb()
            if mb is not None:
                self.status.set(mem_mb=int(round(mb / 10.0)) * 10)
                if mb > limit:
                    log.error("memory: %.0f MB is over the %.0f MB limit; stopping to start fresh", mb, limit)
                    self.exit_code = EXIT_MEMORY
                    self.ctl.stop(f"using too much memory ({mb:.0f} MB); starting fresh")
                    return
            time.sleep(10)

    def _stop_stuck(self, why: str):
        """Stop for good and say why: a person should look (never loops on)."""
        log.error("stopping to be safe: %s", why)
        self.exit_code = EXIT_STUCK
        self.ctl.stop(why)
        notify(f"{self.name} stopped to be safe: {why}. Check Roblox, then press Start.")

    def _nap(self, seconds: float):
        """Sleep that a stop cuts short."""
        end = time.time() + seconds
        while time.time() < end and not self.ctl.stopped.is_set():
            time.sleep(min(0.25, max(0.0, end - time.time())))

    def _wait_while_paused(self) -> bool:
        """Block while paused. Returns False if the bot was stopped meanwhile."""
        self.inp.release_all()
        while self.ctl.paused.is_set() and not self.ctl.stopped.is_set():
            time.sleep(0.3)
        if self.ctl.stopped.is_set():
            return False
        self.status.activity("Switching back to Roblox")
        roblox.focus()                      # back to Roblox's fullscreen space
        self.game.last_input_time = time.time()
        # the user may have scrolled or dragged the camera meanwhile: the next Home
        # checks the view and puts it back to the standard one
        self.game.invalidate_home()
        return True

    def _wait_unlocked(self) -> bool:
        """The Mac is locked: nothing can be seen or pressed, and 'recovering' would
        only quit and rejoin Roblox for nothing. Wait for the unlock, then carry on
        where it left off. False if the bot was stopped meanwhile."""
        self.inp.release_all()
        log.warning("the Mac is locked: waiting until it is unlocked")
        self.status.activity("Waiting for the Mac to be unlocked")
        while roblox.screen_locked():
            if self.ctl.stopped.is_set():
                return False
            time.sleep(2)
        log.info("unlocked: back to Roblox")
        time.sleep(1.5)
        if not self.ctl.paused.is_set():      # the user took over meanwhile: theirs until resumed
            roblox.focus()
        self.game.last_input_time = time.time()
        self.game.invalidate_home()          # the camera may have been moved meanwhile
        return True

    def _wait_unblocked(self, owner: str) -> bool:
        """A system dialog covers the game. It is the user's to answer (permissions,
        alerts): never click it, never 'recover' around it -- wait, say so once, and
        carry on when it is gone. False if the bot was stopped meanwhile."""
        self.inp.release_all()
        log.warning("a dialog (%s) covers Roblox: waiting until it is answered", owner)
        self.status.set(blocked=owner)
        self.status.activity("Waiting: a macOS dialog is covering Roblox",
                             detail="Answer the dialog. Clicking it doesn't pause anything.")
        if time.time() - self._dialog_notified > 600:
            # once in a while only: a notification puts up windows of its own
            self._dialog_notified = time.time()
            notify(f"A macOS dialog is covering Roblox. Answer it, and {self.name} carries on by itself.")
        try:
            told = False
            while True:
                found = roblox.blocking_dialog(with_rect=True)
                if not found:
                    break
                if not told:
                    told = True
                    log.info("the dialog: %s", found)
                # reaching for it and clicking it is not 'the user took over'
                # (live: clicking Allow paused the bot, which had promised to carry on)
                self.monitor.waiting_on_dialog(found[1] if isinstance(found, tuple) else None)
                if self.ctl.stopped.is_set():
                    return False
                time.sleep(1.5)
        finally:
            self.monitor.waiting_on_dialog(None)
            self.status.set(blocked=None)
        log.info("the dialog is gone: carrying on")
        time.sleep(1.0)
        if not self.ctl.paused.is_set():      # the user took over meanwhile: theirs until resumed
            roblox.focus()
        self.game.last_input_time = time.time()
        self.game.invalidate_home()
        return True

    def _safe_recover(self, why: str):
        """Recovery that tolerates being paused/stopped half-way."""
        try:
            self._recover(why)
        except Paused:
            self._wait_while_paused()
        except Stopped:
            pass
        except ScreenBlocked as e:
            self._wait_unblocked(str(e))

