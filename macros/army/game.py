"""Everything Platooner does in Build an Army!. Each press is decided on a frame taken
just before it, with Roblox in front and the game's own screen showing."""
from __future__ import annotations

import logging
import os
import time
from contextlib import contextmanager

import cv2

from .. import dialogs, roblox, status
from ..capture import Frame, snap
from ..errors import NeedRecovery, ScreenBlocked
from ..inputs import NotFocused
from ..notify import notify
from . import reading as R

log = logging.getLogger("bot.game")

FRESH_S = 0.6                    # a prompt read longer ago than this is read again before E


def stands(lk) -> list[dict]:
    """The names on the stands, left to right, and which of them are wanted."""
    return [{"name": c.names[0], "x": c.x, "want": next((w.troop for w in lk.wanted if abs(w.x - c.x) < 0.05), "")}
            for c in sorted(lk.columns, key=lambda c: c.x) if c.whole]


def in_front() -> bool:
    """Asked before every key, click and step of a drag, and around every capture: Roblox is the active
    app, its window is the one on the screen, and no dialog floats over it (about 1 ms in all)."""
    return roblox.frontmost_is_roblox() and roblox.on_top() and not roblox.blocking_dialog()


class Stuck(Exception):
    """A person should look: the run ends with this message."""


class Game:
    def __init__(self, cfg: dict, inp, ctl, tally, debug_dir: str | None = None):
        self.cfg, self.inp, self.ctl, self.tally, self.debug_dir = cfg, inp, ctl, tally, debug_dir
        self.last_input_time = time.time()
        self.windows = 0                 # purchase windows closed in this run
        self.squared = False             # the camera looks straight at the stands
        self.zoom_unsure = False         # it zoomed, and hasn't seen yet that the result is good
        self.home: tuple[float, float] | None = None     # "Roll Troops" on the screen, from the Roll spot
        self.rolls = 0                   # E pressed on Roll! in this run
        self.tilted = 0.0                # drag points the camera still has to be tilted back
        self.away = {"w": 0.0, "d": 0.0}  # seconds walked ahead and to the right since the last roll
        self._blocked_checked = 0.0
        self.seen: R.Look | None = None                  # the last look

    # --------------------------------------------------------------- basics
    def invalidate_home(self) -> None:
        """The user may have moved the character or the camera (after a pause)."""
        self.squared = False
        self.home = None
        self.away = {"w": 0.0, "d": 0.0}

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
        before = in_front()
        fr = snap()
        fr.roblox = before and in_front()
        return fr

    def look(self, safe: bool = True) -> R.Look:
        """A fresh frame, read. Every look also checks for what must stop the macro."""
        self.ctl.check()
        now = time.time()
        if now - self._blocked_checked > 0.5:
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
            lk = self._check(lk)
            self.seen = lk
        return lk

    def _ready(self) -> None:
        """Before a key goes down to walk or the camera is dragged: a safe look, not older than FRESH_S,
        shows the game's own screen."""
        self._no_dialog()
        if self.seen is None or not self.seen.hud or time.time() - self.seen.t > FRESH_S:
            if self._until(lambda k: k.hud and time.time() - k.t <= FRESH_S, 1.5) is None:
                raise NeedRecovery("the game's own screen is gone")

    def picture(self, tag: str) -> None:
        """The last look, kept as a picture (short test runs only)."""
        try:
            if self.seen is not None:
                self.save_debug(self.seen, tag, full=True)
        except Exception as e:                           # (a full disk must not stop a round)
            log.warning("could not save the picture: %s", e)

    def _check(self, lk) -> R.Look:
        """The look, if it is safe to act on: a fresh one after a doubtful message."""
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
                try:
                    self.save_debug(again, "alert")
                except Exception as e:                   # (a full disk must not hide the message)
                    log.warning("could not save the picture: %s", e)
                raise Stuck(f'Roblox or the game says "{again.alert[:80]}"' if again.marks >= R.SURE_MARKS
                            else "something else covers the game, maybe a message from Roblox")
            return self._check(again)
        return lk

    @staticmethod
    def _no_dialog() -> None:
        """A macOS dialog can float over the game while Roblox stays in front."""
        owner = roblox.blocking_dialog()
        if owner:
            raise ScreenBlocked(owner)

    def _close_purchase(self, fr: Frame) -> None:
        """The only thing ever done with a purchase window: its X."""
        self.windows += 1
        status.activity("Closing a Robux purchase window")
        for _attempt in range(3):
            pw = dialogs.purchase_window(fr, cues=R.PURCHASE)
            if pw is None or pw.x_point is None:
                break
            xp, yp = self.inp.to_points(*pw.x_point, fr.W, fr.H)
            self._no_dialog()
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

    def save_debug(self, lk, tag: str, full: bool = False) -> None:
        """A picture of the game, half size unless ``full``. Only of a screen that is certainly the
        game: for a moment after a swipe to another Space, macOS still says Roblox is in front."""
        if not self.debug_dir or not lk.frame.roblox or lk.marks < R.SURE_MARKS:
            return
        os.makedirs(self.debug_dir, exist_ok=True)
        fr, notes = lk.frame, int(0.785 * lk.frame.W)    # (notifications slide in at the right: never kept)
        p = os.path.join(self.debug_dir, f"{time.strftime('%Y%m%d-%H%M%S')}_{tag}.jpg")
        img = fr.img[:, :notes] if full else cv2.resize(fr.img[:, :notes], (notes // 2, fr.H // 2))
        cv2.imwrite(p, img, [cv2.IMWRITE_JPEG_QUALITY, 92 if full else 70])
        mine = sorted(n for n in os.listdir(self.debug_dir) if n.endswith(".jpg"))
        for n in mine[:-self.cfg["debug_keep"]]:
            os.remove(os.path.join(self.debug_dir, n))

    # -------------------------------------------------------------- pressing
    def _press(self, lk, prompt: str) -> None:
        """E on a prompt that ``lk``, a fresh look, shows."""
        shown = lk.roll if prompt == "Roll!" else lk.buy
        if shown is None or not lk.hud or time.time() - lk.t > FRESH_S:
            raise NeedRecovery(f"{prompt} was not on the screen any more")
        self._no_dialog()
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
        for k in range(self.cfg["roll_tries"]):
            lk = self._until(lambda k: k.roll and k.hud, self.cfg["prompt_wait_s"])
            if lk is None:
                raise NeedRecovery("the Roll! prompt isn't there")
            if lk.button and self.home is None:          # how high the button is from here: the way back goes by it
                self.home = (self.cfg["button_at"][0], lk.button[1])
            self.rolls += k == 0                         # (first: a pause may come while E is down)
            try:
                self._press(lk, "Roll!")
            except (NeedRecovery, ScreenBlocked, NotFocused):
                self.rolls -= k == 0
                raise
            t0, gone = time.time(), 0
            while time.time() - t0 < 1.0:
                gone = gone + 1 if self.look().roll is None else 0
                if gone >= 2:                            # (one look can miss it)
                    self.away = {"w": 0.0, "d": 0.0}
                    self.tally.count("rolls")
                    self.sleep(max(0.0, self.cfg["quiet_s"] - (time.time() - t0)))
                    return
        self.rolls -= 1
        raise NeedRecovery("E on Roll! did nothing")

    def read_names(self) -> tuple[list[R.Name], int]:
        """The wanted troops on the stands and how many stands were read. A name counts when
        read with its price, odds or rarity, or in two looks."""
        first, seen, sure, up = None, [], [], []
        t0, looks_up, peeked = time.time(), 0, False

        def same(a, b) -> bool:
            return a.troop == b.troop and abs(a.x - b.x) < 0.08

        def take(lk) -> None:
            nonlocal seen
            if lk.marks < R.SURE_MARKS:                  # not certainly the game: nothing of it counts or is logged
                return
            for c in stands(lk):                         # the stands read so far, each once
                if not R.cut_off(c["name"]) and not any(abs(c["x"] - o["x"]) < 0.06 for o in up):
                    up.append(c)
            for i, w in enumerate(lk.wanted):
                k = next((k for k, s in enumerate(sure) if same(s, w)), None)
                if k is not None:
                    sure[k] = w if w.variant or not sure[k].variant else sure[k]
                elif i in lk.sure or any(same(p, w) for p in seen):
                    sure.append(w)
            seen = list(lk.wanted)

        while True:
            lk = self.look()
            take(lk)
            if first is None and (up or lk.wanted or lk.roll):
                first = time.time()
            maybe = any(not any(same(s, w) for s in sure) for w in seen)
            if len(up) >= 3 and not maybe:
                break
            now = time.time()
            if first is None:
                if now - t0 > self.cfg["reveal_max_s"]:
                    raise NeedRecovery("no troops came up")
            elif peeked:                                 # two looks from there
                looks_up += 1
                if looks_up >= 2:
                    break
            elif now - first >= self.cfg["names_wait_s"]:
                # a name is missing: a tall troop's hides behind the game's buttons at the top
                peeked = True
                self._tilt(-self.cfg["peek_pts"])
                self.sleep(self.cfg["peek_wait_s"])
        if self.tilted:                                  # (after a safe look: an interruption leaves it to _level)
            self._tilt(self.tilted)
        up.sort(key=lambda c: c["x"])
        for c in up:                                     # (a name can be read in two looks and its price in a third)
            c["want"] = c["want"] or next((w.troop for w in sure if abs(w.x - c["x"]) < 0.05), "")
        self.tally.last = [{"name": c["name"], "want": c["want"]} for c in up[:3]]
        log.info("names: %s%s", [c["name"] for c in up],
                 f", wanted: {[(w.variant, w.troop) for w in sure]}" if sure else "")
        return sorted(sure, key=lambda w: abs(w.x - self.cfg["me"][0])), min(3, len(up))

    def _tilt(self, pts: float) -> None:
        self._ready()
        self.tilted -= pts                               # (owed even if the drag is cut short)
        self._drag(0, pts)

    def _drag(self, dx: float, dy: float) -> None:
        self._ready()
        self.inp.right_drag(dx, dy, at=tuple(self.cfg["drag_from"]))

    def _level(self) -> None:
        """Undo a tilt that something interrupted. Only after a look that was safe."""
        if self.tilted:
            self.look()
            self._tilt(self.tilted)

    # --------------------------------------------------------------- walking
    @contextmanager
    def _walk(self, keys: list[str]):
        """Hold keys while the caller looks, and keep count of how far that goes."""
        self._ready()
        t0 = time.time()
        try:
            with self.inp.keys_down(keys):
                yield
        finally:
            took = time.time() - t0
            for k in keys:
                self.away["w" if k in "ws" else "d"] += took if k in "wd" else -took

    def _step(self, keys: list[str], seconds: float) -> None:
        with self._walk(keys):
            self.sleep(seconds)

    def _steer(self, x: float) -> list[str]:
        off = x - self.cfg["me"][0]
        return ["w"] + (["d"] if off > self.cfg["tol_x"] else ["a"] if off < -self.cfg["tol_x"] else [])

    def buy(self, want: R.Name) -> str | None:
        """Walk to the stand with ``want``'s name over it and buy it. Its version ("" for the
        normal one), or None when that didn't work."""
        lk = self.look()                                 # keys go down only while the game's own screen shows
        now = self._nearest(lk, want.troop, want.x)
        if not lk.hud:
            raise NeedRecovery("the game isn't on the screen")
        want = now or want
        x, end, last_seen, tried = want.x, time.time() + self.cfg["walk_max_s"], time.time(), 0
        while time.time() < end:
            keys, stop = self._steer(x), None
            with self._walk(keys):
                t = time.time()
                while time.time() < end:
                    lk = self.look()
                    mine = self._nearest(lk, want.troop, x)
                    if mine is not None:
                        x, last_seen = mine.x, time.time()
                    elif len(keys) > 1:      # not seen in this look: it moves across as it walks sideways
                        x += self.cfg["x_per_s"] * (time.time() - t) * (-1 if keys[1] == "d" else 1)
                    t = time.time()
                    if lk.buy and self._is_at(lk, want.troop):
                        stop = "buy"
                        break
                    if not lk.hud:                       # let go, and look again before the next step
                        stop = "hidden"
                        break
                    if time.time() - last_seen > self.cfg["blind_s"]:
                        stop = "blind"
                        break
                    now = self._steer(x)
                    if now != keys:
                        break
            if stop == "hidden" and self._until(lambda k: k.hud, 1.0) is None:
                raise NeedRecovery("the game's own screen is gone")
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
        near = [w for w in lk.wanted if w.troop == troop and abs(w.x - x) < 0.17]
        return min(near, key=lambda w: abs(w.x - x)) if near else None

    @staticmethod
    def _is_at(lk, troop: str) -> bool:
        """Is the "Buy!" prompt the wanted troop's? Its name must be the closest one to it,
        whatever other name is there, with or without its price."""
        mine = min((w for w in lk.wanted if w.troop == troop), key=lambda w: abs(w.x - lk.buy[0]), default=None)
        if mine is None or abs(mine.x - lk.buy[0]) >= 0.08:
            return False
        # A badly read line right over or under the name is its own label's (its price, its odds).
        others = [x for x, y, clear in lk.rivals if clear or not (abs(x - mine.x) < 0.02 and abs(y - mine.y) < 0.07)]
        # clearly the closest: 0.012 is the reader's own spread
        return all(abs(mine.x - lk.buy[0]) + 0.012 <= abs(x - lk.buy[0]) for x in others)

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
            if not lk.hud:                               # something else is on the screen: no keys
                if time.time() - last_seen > 3.0:
                    raise NeedRecovery("the game's own screen is gone")
                continue
            if not lk.button:
                if time.time() - last_seen > 3.0:
                    raise NeedRecovery("lost sight of the Roll button")
                back = [("s" if v > 0 else "w") if k == "w" else ("a" if v > 0 else "d")
                        for k, v in self.away.items() if abs(v) > 0.1]      # the way it came
                left = [abs(v) for v in self.away.values() if abs(v) > 0.1]
                self._step(back or ["s"], min(0.4, *left) if left else 0.15)
                continue
            last_seen = time.time()
            dx, dy = lk.button[0] - bx, lk.button[1] - by
            side = abs(dx) / self.cfg["x_per_s"] if abs(dx) > 0.02 else 0.0
            ahead = abs(dy) / self.cfg["y_per_s"] if abs(dy) > 0.02 else 0.0
            keys = (["s" if dy > 0 else "w"] if ahead else []) + (["d" if dx > 0 else "a"] if side else [])
            if keys:                                     # (both together, until the shorter one is done)
                self._step(keys, max(0.05, min(0.5, 0.85 * min(t for t in (side, ahead) if t))))
            else:                                        # there, by the words, but no prompt
                nudge = "w" if nudge == "s" else "s"
                self._step([nudge], 0.12)
        raise NeedRecovery("could not walk back to the Roll button")

    # ---------------------------------------------------------------- camera
    def square(self) -> None:
        """Turn the camera so that the "Top Distance" board, behind the middle stand, is in the middle,
        and set its height."""
        self._level()
        for turn in range(2):
            for _ in range(5):
                lk = self._until(lambda k: k.board, 0.8)
                if lk is None:
                    break
                off = lk.board[0] - 0.5
                if abs(off) <= self.cfg["square_tol"]:
                    self._zoom()
                    lk = self._until(lambda k: k.board, 0.8)
                    if lk is None:
                        raise NeedRecovery("lost sight of the stands while zooming")
                    self._set_height(lk)
                    self.squared = True
                    return
                self._drag(max(-500, min(500, off * self.cfg["drag_per_x"])), 0)
                self.sleep(0.15)
            if turn == 0 and not self._look_round(lambda k: k.board):
                raise Stuck("it can't find the three stands. Stand at the Roll button in Build an Army! and press Start")
        raise NeedRecovery("could not turn the camera to the stands")

    def _zoom(self) -> None:
        """Back off to where the army stays below the stands and a tall troop fits, and no further: the
        names keep their size while the stands move together, so from far off they cover each other."""
        near, far = self.cfg["span"]
        last, tap = None, self.cfg["zoom_tap_s"]
        for _ in range(self.cfg["zoom_taps"]):
            lk = self._until(lambda k: k.span, 0.8)
            if lk is None:                               # a board is hidden: this last tap was one too many
                if last:
                    self._tap_zoom("i" if last == "o" else "o", tap)
                break
            log.info("camera: the boards are %.3f apart", lk.span)
            key = "o" if lk.span > near else "i" if lk.span < far else None
            if key is None:
                self.zoom_unsure = False
                return
            if last and key != last:                     # past it: back, by less
                tap = max(0.015, tap / 2)
            self._tap_zoom(key, tap)
            last = key
        if last is None and not self.zoom_unsure:        # troops cover the boards: the zoom stays as it was found
            return
        lk = self._until(lambda k: k.span, 1.5)          # what the last tap really did
        least, most = self.cfg["span_ok"]
        if lk is None or not least <= lk.span <= most:
            raise NeedRecovery("the zoom can't be set so that the names show")
        self.zoom_unsure = False

    def _tap_zoom(self, key: str, seconds: float) -> None:
        self._ready()
        self.zoom_unsure = True
        self.inp.tap(key, seconds)
        self.sleep(0.2)

    def _set_height(self, lk) -> None:
        """Tilt until the boards are where they are from high up, looking over the army. How far a drag
        moves them is measured on the way. The board is in view at the end, or NeedRecovery."""
        want, least = self.cfg["board_y"], 0.2 * max(1e-5, self.cfg["y_per_pt"])
        per = 5 * least
        for _ in range(4):
            off = want - lk.board[1]
            if abs(off) <= self.cfg["board_tol"]:
                break
            pts = max(-400.0, min(400.0, off / per))
            self._drag(0, -pts)                          # (up: everything moves down the screen)
            self.sleep(0.15)
            now = self._until(lambda k: k.board, 0.8)
            moved = (now.board[1] - lk.board[1]) / pts if now else None
            log.info("camera: %.0f points moved the board from %.3f to %s", -pts, lk.board[1],
                     f"{now.board[1]:.3f}" if now else "out of view")
            if moved is None or moved < 0:               # too far, or the wrong way: as it was
                self._drag(0, pts)
                self.sleep(0.15)
                lk = self._until(lambda k: k.board, 0.8)
                if lk is None:
                    raise NeedRecovery("lost sight of the stands while setting the camera")
                if moved is not None:
                    break
                per *= 2.5                               # (smaller steps from here)
                continue
            lk = now
            if moved < least:                            # it doesn't go any further
                break
            per = moved
        if abs(want - lk.board[1]) > self.cfg["board_far"]:          # names would stay hidden: say so, don't miss them
            raise NeedRecovery("the camera can't be set so that the names show")
        self.home = None                                 # (the button is somewhere else on the screen now)

    def _look_round(self, test) -> bool:
        """Turn in steps, at most once round, until a look passes."""
        for _ in range(11):
            if self._until(test, 0.3) is not None:
                return True
            self._drag(self.cfg["turn_pts"], 0)
            self.sleep(0.15)
        return False

    def find_button(self) -> None:
        """Lost: find the Roll button again, or say so."""
        self._level()
        lk = self._until(lambda k: k.hud, 10.0)
        if lk is None:
            raise Stuck("Build an Army! isn't on the screen. Join it, stand at the Roll button and press Start")
        self.squared = False
        if self.at_button():
            return
        if not self._look_round(lambda k: k.button or k.roll):
            raise Stuck("it can't find the Roll button. Walk to it and press Start")
        self.go_back()
