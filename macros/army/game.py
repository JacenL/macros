"""Everything Platooner does in Build an Army!. Each press is decided on a frame taken
just before it, with Roblox in front and the game's own screen showing."""
from __future__ import annotations

import logging
import os
import time

import cv2

from .. import dialogs, roblox, status
from ..capture import Frame, snap
from ..errors import NeedRecovery, ScreenBlocked
from ..inputs import NotFocused
from ..notify import notify
from . import reading as R

log = logging.getLogger("bot.game")

FRESH_S = 0.6                    # a prompt read longer ago than this is read again before E


class Stuck(Exception):
    """A person should look: the run ends with this message."""


class Game:
    def __init__(self, cfg: dict, inp, ctl, tally, debug_dir: str | None = None):
        self.cfg, self.inp, self.ctl, self.tally, self.debug_dir = cfg, inp, ctl, tally, debug_dir
        self.last_input_time = time.time()
        self.windows = 0                 # purchase windows closed in this run
        self.squared = False             # the camera looks straight at the stands
        self.home: tuple[float, float] | None = None     # "Roll Troops" on the screen, from the Roll spot
        self._blocked_checked = 0.0

    # --------------------------------------------------------------- basics
    def invalidate_home(self) -> None:
        """The user may have moved the character or the camera (after a pause)."""
        self.squared = False
        self.home = None

    def ensure_focus(self) -> None:
        if not roblox.frontmost_is_roblox():
            roblox.focus()
            if not roblox.frontmost_is_roblox() and not self.inp.dry:      # (a dry run just waits for it)
                raise NotFocused("could not bring Roblox to the front")

    def sleep(self, s: float) -> None:
        end = time.time() + s
        while True:
            self.ctl.check()
            left = end - time.time()
            if left <= 0:
                return
            time.sleep(min(0.05, left))

    def snap(self) -> Frame:
        """A capture, flagged ``roblox=False`` unless Roblox was in front before and after."""
        before = roblox.frontmost_is_roblox()
        fr = snap()
        fr.roblox = before and roblox.frontmost_is_roblox()
        return fr

    def look(self, safe: bool = True) -> R.Look:
        """A fresh frame, read. Every look also checks for what must stop the macro."""
        self.ctl.check()
        now = time.time()
        if now - self._blocked_checked > 2.0:
            self._blocked_checked = now
            owner = roblox.blocking_dialog()
            if owner:
                raise ScreenBlocked(owner)
        fr = self.snap()
        if not fr.roblox:
            raise NotFocused("Roblox was not in front for that capture")
        lk = R.read(fr.text, fr.W, fr.H)
        lk.frame, lk.t = fr, fr.ts
        if safe:
            self._check(lk)
        return lk

    def _check(self, lk) -> None:
        if dialogs.purchase_window(lk.frame, cues=R.PURCHASE):
            self.inp.release_all()
            self._close_purchase(lk.frame)
            raise NeedRecovery("a purchase window was open (closed with its X)")
        if lk.alert:
            # said once more a second later, or it was a passing misreading
            self.inp.release_all()
            self.sleep(1.0)
            again = self.look(safe=False)
            if again.alert:
                self.save_debug(again, "alert")
                raise Stuck(f'Roblox or the game says "{again.alert[:80]}"')

    def _close_purchase(self, fr: Frame) -> None:
        """The only thing ever done with a purchase window: its X."""
        self.windows += 1
        status.activity("Closing a Robux purchase window")
        for _attempt in range(3):
            pw = dialogs.purchase_window(fr, cues=R.PURCHASE)
            if pw is None or pw.x_point is None:
                break
            xp, yp = self.inp.to_points(*pw.x_point, fr.W, fr.H)
            log.warning("closing a purchase window with its X at %s", pw.x_point)
            self.inp.click(xp, yp, what="purchase window X")
            for _ in range(5):
                self.sleep(0.5)
                fr = self.snap()
                if not fr.roblox:
                    raise NotFocused("Roblox left the front while closing a purchase window")
                if dialogs.purchase_window(fr, cues=R.PURCHASE) is None and R.read(fr.text, fr.W, fr.H).hud:
                    notify("A Robux purchase window opened and was closed with its X. Nothing was bought.")
                    if self.windows > self.cfg["max_purchase_windows"]:
                        raise Stuck("purchase windows keep opening")
                    return
        raise Stuck("a Robux purchase window is open and couldn't be closed. Close it yourself with the X, never Buy")

    def save_debug(self, lk, tag: str) -> None:
        """A half-size picture of the game (only when the game's own screen shows)."""
        if not self.debug_dir or not lk.frame.roblox or not (lk.hud or lk.alert):
            return
        os.makedirs(self.debug_dir, exist_ok=True)
        fr = lk.frame
        p = os.path.join(self.debug_dir, f"{time.strftime('%Y%m%d-%H%M%S')}_{tag}.jpg")
        cv2.imwrite(p, cv2.resize(fr.img, (fr.W // 2, fr.H // 2)), [cv2.IMWRITE_JPEG_QUALITY, 70])
        mine = sorted(n for n in os.listdir(self.debug_dir) if n.endswith(".jpg"))
        for n in mine[:-self.cfg["debug_keep"]]:
            os.remove(os.path.join(self.debug_dir, n))

    # -------------------------------------------------------------- pressing
    def _press(self, lk, prompt: str) -> None:
        """E on a prompt that ``lk``, a fresh look, shows."""
        shown = lk.roll if prompt == "Roll!" else lk.buy
        if shown is None or not lk.hud or time.time() - lk.t > FRESH_S:
            raise NeedRecovery(f"{prompt} was not on the screen any more")
        self.inp.press_prompt(prompt, self.cfg["press_s"])
        self.last_input_time = time.time()

    def _until(self, test, wait_s: float, each=None):
        """Look until ``test(look)`` is true; that look, or None after ``wait_s``."""
        end = time.time() + wait_s
        while True:
            lk = self.look()
            if test(lk):
                return lk
            if each is not None:
                each(lk)
            if time.time() >= end:
                return None

    # --------------------------------------------------------------- rolling
    def roll(self) -> None:
        """Press E on "Roll!" and wait until the new troops are about to show."""
        for _ in range(self.cfg["roll_tries"]):
            lk = self._until(lambda k: k.roll and k.hud, self.cfg["prompt_wait_s"])
            if lk is None:
                raise NeedRecovery("the Roll! prompt isn't there")
            if lk.button and self.home is None:          # how high the button is from here: the way back goes by it
                self.home = (self.cfg["button_at"][0], lk.button[1])
            self._press(lk, "Roll!")
            t0, gone = time.time(), 0
            while time.time() - t0 < 1.0:
                gone = gone + 1 if self.look().roll is None else 0
                if gone >= 2:                            # (one look can miss it)
                    self.tally.count("rolls")
                    self.sleep(max(0.0, self.cfg["quiet_s"] - (time.time() - t0)))
                    return
        raise NeedRecovery("E on Roll! did nothing")

    def read_names(self) -> tuple[list[R.Name], int]:
        """The wanted troops on the stands and how many stands were read. A name counts when
        read with its price, odds or rarity, or in two looks."""
        first, seen, sure, best, names = None, [], [], 0, []
        t0, peeked = time.time(), False
        while True:
            lk = self.look()
            whole = [c for c in lk.columns if c.whole]
            if whole or lk.wanted or lk.roll:
                first = first or time.time()
            if len(whole) > best:
                best, names = len(whole), [c.names[0] for c in whole]
            for i, w in enumerate(lk.wanted):
                before = any(p.troop == w.troop and abs(p.x - w.x) < 0.08 for p in seen)
                known = next((k for k, s in enumerate(sure) if s.troop == w.troop and abs(s.x - w.x) < 0.08), None)
                if known is not None:
                    sure[known] = w if w.variant or not sure[known].variant else sure[known]
                elif i in lk.sure or before:
                    sure.append(w)
            seen = list(lk.wanted)
            maybe = any(not any(s.troop == w.troop and abs(s.x - w.x) < 0.08 for s in sure) for w in seen)
            if best >= 3 and not maybe:
                break
            now = time.time()
            if first is None:
                if now - t0 > self.cfg["reveal_max_s"]:
                    raise NeedRecovery("no troops came up")
                continue
            if now - first < self.cfg["names_wait_s"]:
                continue
            if peeked or best >= 3 or sure:
                break
            # a name is missing: a tall troop's hides behind the game's buttons at the top
            peeked = True
            self._tilt(-self.cfg["peek_pts"])
            try:
                self.sleep(self.cfg["peek_wait_s"])
                seen, up = [], []
                for _ in range(2):
                    lk = self.look()
                    whole = [c for c in lk.columns if c.whole]
                    if len(whole) > best:
                        best, names = len(whole), [c.names[0] for c in whole]
                    up = [w for i, w in enumerate(lk.wanted) if i in lk.sure or any(p.troop == w.troop for p in seen)] or up
                    seen = list(lk.wanted)
                sure += up
            finally:
                self._tilt(self.cfg["peek_pts"])
            break
        self.tally.last = names
        log.info("names: %s%s", names, f", wanted: {[(w.variant, w.troop) for w in sure]}" if sure else "")
        return sorted(sure, key=lambda w: abs(w.x - self.cfg["me"][0])), best

    def _tilt(self, pts: float) -> None:
        self.inp.right_drag(0, pts, at=tuple(self.cfg["drag_from"]))

    # --------------------------------------------------------------- walking
    def buy(self, want: R.Name) -> str | None:
        """Walk to the stand with ``want``'s name over it and buy it. Its version ("" for the
        normal one), or None when that didn't work."""
        me_x, tol = self.cfg["me"][0], self.cfg["tol_x"]
        x, end, last_seen, tried = want.x, time.time() + self.cfg["walk_max_s"], time.time(), 0
        while time.time() < end:
            keys = ["w"] + (["d"] if x - me_x > tol else ["a"] if me_x - x > tol else [])
            stop = None
            with self.inp.keys_down(keys):
                while time.time() < end:
                    lk = self.look()
                    mine = self._nearest(lk, want.troop, x)
                    if mine is not None:
                        x, last_seen = mine.x, time.time()
                    if lk.buy and self._is_at(lk, want.troop):
                        stop = "buy"
                        break
                    if time.time() - last_seen > self.cfg["blind_s"]:
                        stop = "blind"
                        break
                    now = ["w"] + (["d"] if x - me_x > tol else ["a"] if me_x - x > tol else [])
                    if now != keys:
                        break
            if stop == "blind":
                log.info("lost sight of %s", want.troop)
                return None
            if stop == "buy":
                lk = self.look()                         # at rest: is it still the wanted one?
                if not (lk.buy and self._is_at(lk, want.troop)):
                    continue
                told = want.troop in lk.bought           # an earlier purchase's message still shows
                before = self._nearest(lk, want.troop, lk.buy[0])
                self._press(lk, "Buy!")
                got = self._bought(want.troop, told, before)
                if got is not None:
                    return got or want.variant
                tried += 1
                if tried >= 2:
                    return None
                end = time.time() + 1.0
        return None

    @staticmethod
    def _nearest(lk, troop: str, x: float):
        near = [w for w in lk.wanted if w.troop == troop and abs(w.x - x) < 0.14]
        return min(near, key=lambda w: abs(w.x - x)) if near else None

    @staticmethod
    def _is_at(lk, troop: str) -> bool:
        """Is the "Buy!" prompt the wanted troop's? Its name must be the closest one to it.
        (Lines without a price or the like beside them may be the boards behind.)"""
        names = [(abs(w.x - lk.buy[0]), True) for w in lk.wanted if w.troop == troop]
        names += [(abs(c.x - lk.buy[0]), False) for c in lk.columns
                  if c.whole and not any(abs(w.x - c.x) < 0.045 and w.troop == troop for w in lk.wanted)]
        return bool(names) and min(names)[1] and min(names)[0] < 0.10

    def _bought(self, troop: str, told: bool, before) -> str | None:
        """Did the purchase go through? The version its message names ("" for none), or None."""
        end, gone = time.time() + self.cfg["confirm_s"], 0
        while time.time() < end:
            lk = self.look()
            if troop in lk.bought and not told:
                return lk.bought[troop]
            there = before is not None and self._nearest(lk, troop, before.x) is not None
            gone = 0 if there or lk.buy else gone + 1
            if gone >= 3 and lk.hud:
                return ""
        return None

    def at_button(self) -> bool:
        return self._until(lambda k: k.roll and k.hud, 0.5) is not None

    def aside(self, lk) -> bool:
        return bool(lk.button) and abs(lk.button[0] - self.cfg["button_at"][0]) > self.cfg["aside_x"]

    def go_back(self) -> None:
        """Walk to the Roll button by the words over it: a step as long as it still looks,
        a look, the next step. It is there when the prompt shows and it stands about straight
        behind the button: from the side, the far stand's name is off to the edge."""
        bx, by = self.home or self.cfg["button_at"]
        end, last_seen, nudge = time.time() + self.cfg["home_max_s"], time.time(), "w"
        while time.time() < end:
            lk = self.look()
            if lk.roll and not self.aside(lk) and self.at_button():
                return
            if not lk.button:
                if time.time() - last_seen > 1.5:
                    raise NeedRecovery("lost sight of the Roll button")
                self.inp.hold(["s"], 0.15)
                continue
            last_seen = time.time()
            dx, dy = lk.button[0] - bx, lk.button[1] - by
            side = abs(dx) / self.cfg["x_per_s"] if abs(dx) > 0.02 else 0.0
            ahead = abs(dy) / self.cfg["y_per_s"] if abs(dy) > 0.02 else 0.0
            keys = (["s" if dy > 0 else "w"] if ahead else []) + (["d" if dx > 0 else "a"] if side else [])
            if keys:                                     # (both together, until the shorter one is done)
                self.inp.hold(keys, max(0.05, min(0.5, 0.85 * min(t for t in (side, ahead) if t))))
            else:                                        # there, by the words, but no prompt
                nudge = "w" if nudge == "s" else "s"
                self.inp.hold([nudge], 0.12)
        raise NeedRecovery("could not walk back to the Roll button")

    # ---------------------------------------------------------------- camera
    def square(self) -> None:
        """Turn the camera so that the "Top Distance" board, behind the middle stand, is in the middle."""
        for _ in range(5):
            lk = self._until(lambda k: k.board, 0.8)
            if lk is None:
                break
            off = lk.board[0] - 0.5
            if abs(off) <= self.cfg["square_tol"]:
                self.squared = True
                return
            self.inp.right_drag(max(-500, min(500, off * self.cfg["drag_per_x"])), 0, at=tuple(self.cfg["drag_from"]))
            self.sleep(0.15)
        if not self._look_round(lambda k: k.board):
            raise Stuck("it can't find the three stands. Stand at the Roll button in Build an Army! and press Start")

    def _look_round(self, test) -> bool:
        """Turn in steps, at most once round, until a look passes."""
        for _ in range(11):
            if self._until(test, 0.3) is not None:
                return True
            self.inp.right_drag(self.cfg["turn_pts"], 0, at=tuple(self.cfg["drag_from"]))
            self.sleep(0.15)
        return False

    def find_button(self) -> None:
        """Lost: find the Roll button again, or say so."""
        lk = self._until(lambda k: k.hud, 10.0)
        if lk is None:
            raise Stuck("Build an Army! isn't on the screen. Join it, stand at the Roll button and press Start")
        self.squared = False
        if self.at_button():
            return
        if not self._look_round(lambda k: k.button or k.roll):
            raise Stuck("it can't find the Roll button. Walk to it and press Start")
        self.go_back()
