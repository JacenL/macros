"""Everything Platooner does in Build an Army!. Each press is decided on a frame taken
just before it, with Roblox in front and the game's own screen showing."""
from __future__ import annotations

import logging
import os
import re
import time
from collections import deque
from contextlib import contextmanager
from dataclasses import replace

import cv2

from .. import dialogs, roblox, status, turning
from ..capture import Frame, snap
from ..errors import NeedRecovery, ScreenBlocked
from ..inputs import NotFocused
from ..notify import notify
from . import reading as R

log = logging.getLogger("bot.game")

TILT_ALL = 3000                  # drag points: more than the whole range (~2100), so it ends at the game's own limit, looking down
FRESH_S = 0.6                    # a prompt read longer ago than this is read again before E


def stands(lk) -> list[dict]:
    """The names on the stands, left to right, and which of them are wanted."""
    return [{"name": c.names[0], "x": c.x, "want": next((w.troop for w in lk.wanted if abs(w.x - c.x) < 0.05), "")}
            for c in sorted(lk.columns, key=lambda c: c.x) if c.whole]


def in_front() -> bool:
    """Asked before every key, click and step of a drag, and around every capture: Roblox is the active
    app, its window is the one on the screen, and no dialog floats over it (about 1 ms in all)."""
    return roblox.frontmost_is_roblox() and roblox.on_top() and not roblox.blocking_dialog()


def x_shaped(white) -> bool:
    """The white in the middle of a button is an X: both diagonals, and nothing halfway along its four sides."""
    m = white[int(0.1 * white.shape[0]):int(0.9 * white.shape[0]), int(0.1 * white.shape[1]):int(0.9 * white.shape[1])]
    c = max(cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0], key=cv2.contourArea, default=None)
    if c is None:
        return False
    x, y, w, h = cv2.boundingRect(c)
    m = cv2.resize(m[y:y + h, x:x + w], (40, 40), interpolation=cv2.INTER_AREA) > 127
    at = lambda u, v: m[int(v * 40) - 2:int(v * 40) + 3, int(u * 40) - 2:int(u * 40) + 3].mean()                 # noqa: E731
    return (all(at(u, v) > 0.5 for d in (0.2, 0.35, 0.5, 0.65, 0.8) for u, v in ((d, d), (d, 1 - d)))
            and all(at(u, v) < 0.3 for u, v in ((0.5, 0.1), (0.5, 0.9), (0.1, 0.5), (0.9, 0.5))))


def event_x(fr, x1: float, y: float) -> tuple | None:
    """The X button at the right end of the event window's title bar: pink fading to red in a dark frame, by its
    colours, size and white X."""
    if fr.img is None:
        return None
    ax, ay, bx, by = int(x1 * fr.W), int((y - 0.045) * fr.H), int(0.785 * fr.W), int((y + 0.045) * fr.H)
    hsv = cv2.cvtColor(fr.img[ay:by, ax:bx, :3], cv2.COLOR_BGR2HSV)
    pink = cv2.inRange(hsv, (155, 110, 120), (174, 255, 255))
    body = pink | cv2.inRange(hsv, (174, 110, 120), (179, 255, 255)) | cv2.inRange(hsv, (0, 110, 120), (5, 255, 255))
    found = []
    for x, y0, w, h, _area in cv2.connectedComponentsWithStats(body, connectivity=4)[2][1:]:      # (1:, without the background)
        if 0.025 * fr.W < w < 0.055 * fr.W and 0.7 < w / h < 1.4 and pink[y0:y0 + h // 2, x:x + w].mean() > 0.4 * 255:
            white = cv2.inRange(hsv[y0:y0 + h, x:x + w], (0, 0, 220), (179, 60, 255))
            if 0.05 < white.mean() / 255 < 0.5 and x_shaped(white):
                found.append(((ax + x + w / 2) / fr.W, (ay + y0 + h / 2) / fr.H))
    return found[0] if len(found) == 1 else None


def by_order(lk, stand: int | None) -> float | None:
    """Where the label of stand -1, 0 or 1 is, by its place among the three, when all three are in view: whatever it
    says (live: a Medevac's own name, badly read, was taken for another troop's, and it walked on past it)."""
    if stand is None:
        return None
    groups: list[list] = []
    for x, y, *_ in sorted([(w.x, w.y) for w in lk.wanted] + [(r[0], r[1]) for r in lk.rivals]):
        if groups and x - groups[-1][-1][0] < 0.06:
            groups[-1].append((x, y))
        else:
            groups.append([(x, y)])
    at = [min(g, key=lambda p: p[1])[0] for g in groups]         # (the name is the highest line)
    gaps = [b - a for a, b in zip(at, at[1:])]                   # (about even, or one name was read in two pieces)
    if len(at) != 3 or not (min(gaps) > 0.09 and max(gaps) < 0.25 and min(gaps) > 0.65 * max(gaps)):
        return None
    return at[stand + 1]


class Stuck(Exception):
    """A person should look: the run ends with this message."""

KNOWN = ("fight", "auto", "wave", "victory", "defeat", "retreat", "speed", "skip", "revive", "claim", "continue", "resume",
         "leave", "respawn", "settings", "loading", "reconnect", "disconnected", "shop", "index", "upgrades", "saves", "build",
         "daily", "rewards", "roll", "distance", "offline")
PROMPT = (0.40, 0.44, 0.68, 0.62)         # where "Roll!" and "Buy!" show
NAMES = (0.28, 0.10, 0.80, 0.46)         # where the names over the stands show, seen from Roll
BOARDS = (0.15, 0.2, 0.785, 0.48)        # where the boards behind the stands can be (not the player list)


def prices_only(fr: Frame) -> list:
    """The prices over the stands, read from their green alone: names and the boards behind are not in the way then."""
    x0, y0, x1, y1 = NAMES
    top, left = int((y0 + 0.095) * fr.H), int(x0 * fr.W)         # (from under the game's own green line)
    part = fr.img[top:int(y1 * fr.H), left:int(x1 * fr.W)]
    ink = cv2.inRange(cv2.cvtColor(part, cv2.COLOR_BGR2HSV), (42, 110, 150), (72, 255, 255))
    boxes = Frame(cv2.cvtColor(255 - ink, cv2.COLOR_GRAY2BGR), fr.ts).ocr(scale=1.5)
    return [replace(b, x0=b.x0 + left, x1=b.x1 + left, y0=b.y0 + top, y1=b.y1 + top) for b in boxes]


CASH = (0.05, 0.90, 0.17, 0.975)        # the player's money, at the bottom left


class Game:
    def __init__(self, cfg: dict, inp, ctl, tally, debug_dir: str | None = None):
        self.cfg, self.inp, self.ctl, self.tally, self.debug_dir = cfg, inp, ctl, tally, debug_dir
        self.last_input_time = time.time()
        self.windows = 0                 # purchase windows closed in this run
        self.answered: list[float] = []  # when the game's own windows (skip, event) were clicked away
        self.turn_known = False          # a drag turns the camera as far as it should (Roblox's sensitivity)
        self.squared = False             # the camera looks straight at the stands
        self.sure = False                # ...by the boards' own line, not by what troops left in view of it
        self.home: tuple[float, float] | None = None     # "Roll Troops" on the screen, from the Roll spot
        self.want = None                 # what the last walk was for: a guess gets its name on the way
        self.rolls = 0                   # E pressed on Roll! in this run
        self.trace = False               # keep a picture of what went wrong (short test runs only)
        self.rerolled = False            # ``still_up`` saw another troop where the wanted one was
        self.asked = False               # the game asked before rolling past a rare troop, and was told No
        self.middle = False              # this walk is to the stand straight ahead
        self.past = False                # on the way back from the stands (see go_back)
        self.mid = 0.5                   # where the middle board is on the screen
        self.nearer = 0                  # small steps back in since the last zoom
        self.tilted = 0.0                # drag points the camera still has to be tilted back
        self.words: dict[str, str] = {}  # troop -> version, from "Purchased ...!" messages since the last E on Buy!
        self._word_at: dict[str, float] = {}             # when such a message was last on the screen
        self.pressed = False             # the last walk ended with E on "Buy!"
        self.confirmed = ""              # how the last purchase is known: "message", "stand", or "" (to be checked)
        self.path = []                  # keys and seconds from Roll to the stand
        self._blocked_checked = 0.0
        self.switched = True             # Roblox may have come to the front only just now
        self.seen: R.Look | None = None                  # the last look

    # --------------------------------------------------------------- basics
    def invalidate_home(self) -> None:
        """The user may have moved the character or the camera (after a pause)."""
        self.squared = self.turn_known = False
        self.home = None
        self.switched = True
        self.path.clear()

    def ensure_focus(self) -> None:
        if not roblox.frontmost_is_roblox():
            roblox.focus()
            self.switched = True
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
        if self.switched:
            # Right after the switch a capture can still show the app before it (live: its text said "purchase",
            # and that stopped the run as a purchase window).
            self.sleep(self.cfg["switch_s"])
            self.switched = False
        fr = self.snap()
        if not fr.roblox:
            self.switched = True
            raise NotFocused("Roblox was not in front for that capture")
        lk = R.read(fr.text, fr.W, fr.H)
        lk.frame, lk.t = fr, fr.ts
        if lk.hud and not lk.roll and not lk.buy and fr.img is not None:     # the prompt is small: once more, sharper
            near = R.read(fr.ocr(PROMPT), fr.W, fr.H)
            lk.buy = near.buy
            # "Roll" of "Roll Troops" or "Auto Roll" with the rest cut off is no prompt: not on that line, nor near an edge
            if near.roll and PROMPT[0] + 0.05 < near.roll[0] < PROMPT[2] - 0.09 and (
                    PROMPT[1] + 0.025 < near.roll[1] < PROMPT[3] - 0.025) and not (
                    lk.button and abs(lk.button[1] - near.roll[1]) < 0.02):
                lk.roll = near.roll
        if safe:
            lk = self._check(lk)
            self.seen = lk
            for troop, version in lk.bought.items():     # (one that is still up from before is not a new one)
                if time.time() - self._word_at.get(troop, 0.0) > 4.0:       # (or it was only misread for a moment)
                    self.words[troop] = version
                self._word_at[troop] = time.time()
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
        if lk.skip_no:
            return self._check(self._not_skipped(lk))
        if lk.event:
            return self._check(self._close_event(lk))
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

    def _not_skipped(self, lk) -> R.Look:
        """The game asks whether to roll past a rare troop: No, and the names are read again."""
        self._not_again()
        self.inp.release_all()
        for _ in range(3):
            self._no_dialog()
            log.info('"Skip troop?": No')
            x, y = self.inp.to_points(lk.skip_no[0] * lk.frame.W, lk.skip_no[1] * lk.frame.H, lk.frame.W, lk.frame.H)
            self.inp.click(x, y, what="No to Skip troop?")
            self.asked = True
            self.sleep(0.6)
            lk = self.look(safe=False)
            if not lk.skip_no or dialogs.purchase_window(lk.frame, cues=R.PURCHASE):
                return lk                                # (_check deals with a purchase window first)
        raise Stuck('the game\'s "Skip troop?" window doesn\'t close')

    def _not_again(self) -> None:
        """Windows that keep coming back, one behind the other, are for a person."""
        now = time.time()
        self.answered = [t for t in self.answered if now - t < 60.0] + [now]
        if len(self.answered) > 5:
            raise Stuck("the game's own windows keep opening")

    def _close_event(self, lk) -> R.Look:
        """The game's event window opened over everything: its X, never its PLAY."""
        self._not_again()
        self.inp.release_all()
        for _ in range(3):
            self._no_dialog()
            lk = self.look(safe=False)                   # (as it is now, right before the click)
            if not lk.event or dialogs.purchase_window(lk.frame, cues=R.PURCHASE):
                return lk
            at = event_x(lk.frame, *lk.event)
            if at is None:
                break
            log.info("the game's event window: closing it with its X at (%.3f, %.3f)", *at)
            x, y = self.inp.to_points(at[0] * lk.frame.W, at[1] * lk.frame.H, lk.frame.W, lk.frame.H)
            self.inp.click(x, y, what="event window X")
            self.sleep(0.8)
            lk = self.look(safe=False)
            if not lk.event or dialogs.purchase_window(lk.frame, cues=R.PURCHASE):
                return lk                                # (_check deals with a purchase window first)
        raise Stuck("the game's event window is open and couldn't be closed. Close it with its X, then press Start")

    def _close_purchase(self, fr: Frame) -> None:
        """The only thing ever done with a purchase window: its X."""
        self.windows += 1
        said = sorted({m.group(0).lower() for b in fr.text for m in [re.search(R.PURCHASE, b.text, re.I)] if m})
        log.warning("a purchase window: it says %s", said)               # (only the words that gave it away)
        status.activity("Closing a Robux purchase window")
        lk = R.read(fr.text, fr.W, fr.H)
        log.warning("it is at %s; the game's own screen: %d marks", [(round(b.cx / fr.W, 3), round(b.cy / fr.H, 3))
                    for b in fr.text if re.search(R.PURCHASE, b.text, re.I)][:3], lk.marks)
        lk.frame, lk.t = fr, fr.ts
        try:
            self.save_debug(lk, "purchase")              # (only kept when it is certainly the game)
        except Exception as e:                           # (a full disk must not keep it open)
            log.warning("could not save the picture: %s", e)
        for _attempt in range(3):
            pw = dialogs.purchase_window(fr, cues=R.PURCHASE)
            if pw is None or pw.x_point is None:
                break
            xp, yp = self.inp.to_points(*pw.x_point, fr.W, fr.H)
            self._no_dialog()
            log.warning("closing a purchase window with its X at %s", pw.x_point)
            self.inp.click(xp, yp, what="purchase window X")
            clean = 0
            for _ in range(6):
                self.sleep(0.5)
                fr = self.snap()
                if not fr.roblox:
                    raise NotFocused("Roblox left the front while closing a purchase window")
                clean = clean + 1 if dialogs.purchase_window(fr, cues=R.PURCHASE) is None and R.read(fr.text, fr.W, fr.H).hud else 0
                if clean >= 2:                           # (one look can miss its words)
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
    @staticmethod
    def broke(lk) -> bool | None:
        """Is there no cash at the bottom left? The owner (2027-01-01): it is 0 or plenty. A lone "0" is one big digit, which the
        text reader never reads; an amount has four characters or more (403 of 404 pictures). None: neither is in view."""
        fr = lk.frame
        x0, y0, x1, y1 = CASH
        if fr.img is None:
            text = next((b.text for b in fr.text if x0 < b.cx / fr.W < x1 and y0 < b.cy / fr.H < y1), None)
            return None if text is None else R.little_cash(text) or len(text) < 3
        part = fr.img[int(y0 * fr.H):int(y1 * fr.H), int(x0 * fr.W):int(x1 * fr.W)]
        ink = cv2.inRange(cv2.cvtColor(part, cv2.COLOR_BGR2HSV), (35, 90, 150), (75, 255, 255))
        _n, _marks, boxes, _mid = cv2.connectedComponentsWithStats(ink)
        page = cv2.copyMakeBorder(255 - ink, 50, 50, 50, 50, cv2.BORDER_CONSTANT, value=255)
        read = [b.text for b in Frame(cv2.cvtColor(page, cv2.COLOR_GRAY2BGR), fr.ts).ocr() if R.cash(b.text) is not None]
        if read:
            return any(R.little_cash(t) for t in read)
        marks = [(y + h, h) for _x, y, _w, h, _a in boxes[1:] if 0.018 * fr.H <= h <= 0.051 * fr.H]
        foot, tall = max(marks, key=lambda m: m[1], default=(0, 0))
        # (only what stands in one line with the tallest and is about as tall: a soldier's green behind a "0" is no digit)
        digits = sum(h >= 0.65 * tall and abs(y1 - foot) < 0.008 * fr.H for y1, h in marks)
        return bool(digits < 3) if digits else None

    def _can_pay(self) -> None:
        """Before every walk to a stand. (Live, 2027-01-01: with $0, E on "Buy!" opened a Robux window for the troop.)"""
        end, none = time.time() + 2.5, None
        while none is None and time.time() < end:
            none = self.broke(self.look())
        if none is not False:
            raise Stuck("there isn't enough cash. A troop you can't afford opens a Robux window. Earn some, then press Start" if none
                        else "the cash at the bottom left isn't in view, and a troop you can't afford opens a Robux window")

    def _press(self, lk, prompt: str) -> None:
        """E on a prompt that ``lk``, a fresh look, shows."""
        shown = lk.roll if prompt == "Roll!" else lk.buy
        if shown is None or not lk.hud or time.time() - lk.t > FRESH_S:
            raise NeedRecovery(f"{prompt} was not on the screen any more")
        if prompt == "Buy!" and self.broke(lk):
            raise Stuck("the cash is running out. Earn some, then press Start")
        self._ready()
        if self.seen is not lk and (self.seen.roll if prompt == "Roll!" else self.seen.buy) is None:
            raise NeedRecovery(f"{prompt} was not on the screen any more")       # (_ready looked again)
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
    def roll(self) -> bool:
        """Press E on "Roll!" and wait until the new troops are about to show. False when the game asked
        whether to skip a rare troop: the same ones are still up."""
        self.asked = False
        for k in range(self.cfg["roll_tries"]):
            lk = self._until(lambda k: k.roll and k.hud, self.cfg["prompt_wait_s"])
            if lk is None:
                raise NeedRecovery("the Roll! prompt isn't there")
            if lk.button and self.home is None:          # how high the button is from here: the way back goes by it
                self.home = lk.button
            self.rolls += k == 0                         # (first: a pause may come while E is down)
            try:
                self._press(lk, "Roll!")
            except (NeedRecovery, ScreenBlocked, NotFocused):
                self.rolls -= k == 0
                raise
            t0, gone = time.time(), 0
            while time.time() - t0 < 1.0:
                gone = gone + 1 if self.look().roll is None else 0
                if self.asked:
                    self.rolls -= 1
                    return False
                if gone >= 2:                            # (one look can miss it)
                    self.path.clear()
                    self.tally.count("rolls")
                    self._straighten()
                    self.sleep(max(0.0, self.cfg["quiet_s"] - (time.time() - t0)))
                    return True
        self.rolls -= 1
        raise NeedRecovery("E on Roll! did nothing")

    def read_names(self) -> tuple[list[R.Name], int]:
        """The wanted troops on the stands and how many stands were read. A name counts when
        read with its price, odds or rarity, or in two looks."""
        first, seen, sure, up, settled, likely, odds, told = None, [], [], [], [], [], [], 0.0
        t0, looks_up, peeked, labels, known = time.time(), 0, 0, False, 0

        def clear(lk) -> bool:                           # three troops known by name, none with its name missing
            return all_known(lk) and not lk.unclear and not covered(lk)

        def all_known(lk) -> bool:
            return lk.known >= 3 or len(settled) >= 3

        def covered(lk) -> list:                         # high up, by the game's own lines: a price and no real name
            return [c for c in lk.columns if c.y < 0.26 and not any(abs(c.x - x) < 0.05 for x in settled) and c.kinds & {"price", "odds", "rarity"}
                    and not c.kinds & {"facts", "other"} and not any(R.troops_in(n) for n in c.names)]

        def named(lk, x) -> bool:
            return any(abs(c.x - x) < 0.05 and any(R.troops_in(n) for n in c.names) for c in lk.columns)

        def same(a, b) -> bool:
            return a.troop == b.troop and abs(a.x - b.x) < 0.08

        def take(*looks) -> None:                        # (one frame, read once or twice)
            nonlocal seen
            if looks[0].marks < R.SURE_MARKS:            # not certainly the game: nothing of it counts or is logged
                return
            before, seen = seen, [w for lk in looks for w in lk.wanted]
            for lk in looks:
                keep(lk, before)
                settle(lk)

        def settle(lk) -> None:                          # (the stands stay where they are across the screen, look after look)
            if lk.marks >= R.SURE_MARKS:
                for x in lk.settled + [w.x for w in sure]:
                    if not any(abs(x - o) < 0.065 for o in settled):
                        settled.append(x)

        def theirs(w) -> bool:                           # its odds, read in two looks or more, are another troop's
            return sum(abs(x - w.x) < 0.05 and R.other_odds(o, w) for o, x in odds) >= 2

        def open_() -> list:                             # a wanted troop's price, twice, over a stand that nothing else settles
            return [w for i, w in enumerate(likely) if sum(abs(w.x - o.x) < 0.065 for o in likely[:i]) == 1
                    and not any(abs(w.x - x) < 0.065 for x in settled) and not theirs(w)]

        def keep(lk, before) -> None:
            for c in stands(lk):                         # the stands read so far, each once
                if not R.cut_off(c["name"]) and not any(abs(c["x"] - o["x"]) < 0.06 for o in up):
                    up.append(c)
            for i, w in enumerate(lk.wanted):
                k = next((k for k, s in enumerate(sure) if same(s, w)), None)
                if k is not None:
                    sure[k] = w if w.variant or not sure[k].variant else sure[k]
                elif i in lk.sure or any(same(p, w) for p in before):
                    sure.append(w)

        votes: list = []                                 # (price, x, which look) in every reading of every look

        def by_prices(*looks) -> None:
            """A whole price of another troop read in two looks settles its stand, whatever its name looks like.
            (Not twice in one look: something passing in front could turn a Gold Atlas Walker's $12T into $2T in both.)"""
            for lk in looks:
                for p, x, _y in [p for c in lk.columns for p in c.price]:
                    votes.append((p, x, looks[0].t))
                    if (R.price_of_other(p) and len({t for q, o, t in votes if R.price_of_other(q) and abs(x - o) < 0.04}) >= 2
                            and not any(R.by_price(q) and abs(x - o) < 0.05 for q, o, _t in votes)
                            and not any(abs(x - o) < 0.065 for o in settled)):
                        settled.append(x)

        while True:
            lk = near = self.look()
            settle(lk)
            done = clear(lk)
            if not done and (lk.columns or lk.wanted) and lk.frame.img is not None:      # in doubt: once more, sharper
                near = R.read(lk.frame.ocr(NAMES), lk.frame.W, lk.frame.H)
                done = clear(near) and not covered(lk)
            green = None
            if not done and near is not lk and lk.marks >= R.SURE_MARKS:
                green = R.read(prices_only(lk.frame), lk.frame.W, lk.frame.H)
                by_prices(lk, near, green)
                near.likely += [w for w in green.likely if not any(abs(w.x - o.x) < 0.065 for o in near.likely + lk.likely)]
            done = done and lk.marks >= R.SURE_MARKS     # (else nothing of it was taken)
            take(*((lk,) if near is lk else (lk, near)))
            if lk.marks >= R.SURE_MARKS:
                known = max(known, lk.known, near.known)
            labels = labels or any(c.kinds - {"name"} for c in lk.columns + near.columns)
            if first is None and (up or lk.wanted or lk.roll):
                first = time.time()
            if lk.marks >= R.SURE_MARKS:                 # (each look once, however often it was read)
                mine = []                                # (one for each place in a look)
                for o, x, _y in [o for k in (near, lk) for c in k.columns for o in c.odds]:
                    if not any(abs(x - m) < 0.05 for _o, m in mine):
                        mine.append((o, x))
                odds += mine
                likely += near.likely + [w for w in lk.likely if not any(abs(w.x - o.x) < 0.065 for o in near.likely)] * (near is not lk)
            maybe = bool(open_()) or any(not any(same(s, w) for s in sure) for w in seen)
            now = time.time()
            # all three are decided: another troop's, a wanted one's, or a wanted price read in two looks (its name shows on the way)
            if len(settled) + len([w for w in open_() if not any(k.named and abs(k.x - w.x) < 0.065 for k in likely)]) >= 3 and all(any(same(s, w) for s in sure) for w in seen):
                break
            told = now if lk.told else told
            if (first and now - first < self.cfg["told_s"] and (
                    lk.told and any(abs(c.y - lk.told) < 0.06 for c in lk.columns) or now - told < 0.5 and open_())):
                continue                                 # a tall troop's name is under that message: it goes away
            if done and not maybe:
                break
            if first is None:
                if now - t0 > self.cfg["reveal_max_s"]:
                    raise NeedRecovery("no troops came up")
            elif peeked:                                 # two looks from there
                looks_up += 1
                if looks_up >= (3 if maybe else 2):
                    if peeked > 1 or maybe or all_known(lk) and not covered(lk):
                        break
                    peeked, looks_up = 2, 0              # still behind one of the lines: once more, a little lower
                    self._tilt(self.cfg["peek_back"])
                    self.sleep(self.cfg["peek_wait_s"])
            elif now - first >= self.cfg["names_wait_s"] + (1.0 if maybe else 0.0):      # (a wanted name just seen: confirm it)
                # a name is missing: a tall troop's hides behind the game's buttons at the top
                # (not when three whole labels show, one of them a troop it doesn't know: nothing is hidden then. Without
                # its price it is no whole label: live, "GOLu vucun" was a Gold Titan, its price behind the green line)
                bare = any(not any(abs(c["x"] - x) < 0.065 for x in settled) and not any(
                    abs(c["x"] - p[1]) < 0.065 for k in (lk, near) for col in k.columns for p in col.price) for c in up)
                hidden = any(not named(near, c.x) for c in covered(lk)) or near.unclear or not all_known(lk) and (len(up) < 3 or bare)
                if not hidden or not self.cfg["peek_pts"]:
                    break
                peeked = 1
                if self.trace:                           # (test runs: what was missing, and how it looked from here)
                    log.info("tilting up after %.1f s: known %d, settled %s, unclear %s, covered %s, up %s", now - first, max(lk.known, near.known),
                             [round(x, 2) for x in sorted(settled)], near.unclear, [(round(c.x, 2), round(c.y, 2), sorted(c.kinds)) for c in covered(lk)],
                             [(c["name"], round(c["x"], 2)) for c in up])
                    self.picture("peek")
                self._tilt(-self.cfg["peek_pts"])
                self.sleep(self.cfg["peek_wait_s"])
        for w in open_():                                # still covered: by its price, then (a wrong one costs only the game's money)
            if not any(abs(s.x - w.x) < 0.065 for s in sure):
                log.info("%s by its price alone", w.troop)
                sure.append(w)
        if self.tilted:                                  # (after a safe look: an interruption leaves it to _level)
            self._tilt(self.tilted)
        if self.rolls and not up and not labels and self.nearer < 2:                   # no names at all: a bit too far out for the game to draw them
            self.nearer += 1
            self._ready()
            self.inp.tap("i", 0.05)
        up.sort(key=lambda c: c["x"])
        for c in up:                                     # (a name can be read in two looks and its price in a third)
            c["want"] = c["want"] or next((w.troop for w in sure if abs(w.x - c["x"]) < 0.05), "")
        self.tally.last = [{"name": c["name"], "want": c["want"]} for c in up[:3]]
        log.info("names: %s, %d settled, %.1f s%s", [c["name"] for c in up], len(settled), time.time() - t0,
                 f", wanted: {[(w.variant, w.troop) for w in sure]}" if sure else "")
        return self.targets(sure, up, settled), min(3, max(len(up), known, len(settled)))

    def targets(self, wanted, row, settled=()):
        """Keep each stand fixed for this roll, even after its neighbour is bought."""
        if len(row) != 3:                                # (not three names: three places tell it too. Live, a Titan's on the
            places = []                                  # right was taken for the middle one, its neighbours' known by price)
            for x in [*(w.x for w in wanted), *settled, *(c["x"] for c in row)]:
                if not any(abs(x - p) < 0.05 for p in places):
                    places.append(x)
            row = [{"x": x} for x in sorted(places)]
        targets = []
        for w in wanted:
            if len(row) == 3:
                i = min(range(3), key=lambda i: abs(row[i]["x"] - w.x))
                if abs(row[i]["x"] - w.x) < 0.05:
                    w = replace(w, stand=i - 1)
            if w.stand is None:                          # not all three were read: by where it is between the boards
                w = replace(w, stand=-1 if w.x < self.mid - 0.045 else 1 if w.x > self.mid + 0.045 else 0)
            targets.append(w)
        return sorted(targets, key=lambda w: abs(w.x - 0.5))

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
            self.path.append((keys, time.time() - t0))

    def _step(self, keys: list[str], seconds: float) -> None:
        with self._walk(keys):
            self.sleep(seconds)

    def _steer(self, x: float, level: bool = False, stand: int | None = None) -> list[str]:
        """Towards ``x``. ``level`` with the stands only sideways: further forward goes past them."""
        off = x - self.cfg["me"][0]
        side = ["d"] if off > self.cfg["tol_x"] else ["a"] if off < -self.cfg["tol_x"] else []
        if not level:
            return ["w"] + side
        # (a name is nearer the middle of the screen than its stand: for a side one, on outwards)
        return side or (["a"] if stand == -1 else ["d"] if stand == 1 else ["s"])

    def _round_button(self, keys: list[str], lk) -> list[str]:
        """Straight ahead with the button right in front: past it on its nearer side from the start. (Live: on the way to the
        middle stand it walked into the button nearly every time, and then round it: two seconds.)"""
        if keys[0] != "w" or not lk.button or lk.button[1] >= self.cfg["passed_y"]:
            return keys
        off = lk.button[0] - self.cfg["me"][0]
        away, towards = ("a", "d") if off >= 0 else ("d", "a")
        if keys == ["w"] and abs(off) < self.cfg["button_w"]:
            return ["w", away]
        if keys == ["w", towards] and self.cfg["button_w"] <= abs(off) < self.cfg["button_w"] + 0.03 and self.middle:
            return ["w"]                                 # (just clear of it: not back in front of it)
        return keys

    def buy(self, want: R.Name) -> str | None:
        """Walk to the stand with ``want``'s name over it and buy it. Its version ("" for the
        normal one), or None when that didn't work."""
        self._can_pay()
        self.want, self.confirmed, self.pressed = want, "", False
        self.words.clear()                               # (a message about the one before is not about this one)
        lk = self._until(lambda k: k.hud and k.roll, 0.5)
        if not lk:
            return None
        self.path.clear()
        self.past = True                                 # (from here on: with nothing in view it is among or behind the stands)
        end = time.time() + self.cfg["walk_max_s"]
        mine = self._nearest(lk, want.troop, want.x)
        x = mine.x if mine else want.x
        self.middle = self._steer(x) == ["w"]            # the stand straight ahead
        keys = self._round_button(self._steer(x), lk)
        began = time.time()
        rounds = backs = lost = 0
        by = lk.button[1] if lk.button else self.cfg["button_at"][1]         # how low the button's words are: how far forward it is
        still, since = lk, time.time()                   # where the button is: it moves on the screen as the walk goes

        refused = []
        trail: deque = deque(maxlen=14)                  # (test runs: what each look of a walk saw)

        def there(k) -> bool:
            """Its "Buy!". With the name hidden: far enough along to be past the middle stand, for a side one."""
            if self.trace:
                trail.append((f"{time.time() - began:.1f} {'+'.join(keys)}", k, x))
            on_the_way = want.stand is None or want.stand and time.time() - began < self.cfg["side_walk_s"]
            if not k.buy or k.roll:                      # (with both on the screen, whose E is it?)
                return False
            own = by_order(k, want.stand) if self._nearest(k, want.troop, x) is None else None
            clash = own is not None and (any(r[3] and abs(r[0] - own) < 0.05 for r in k.rivals) or any(
                    w.troop != want.troop and abs(w.x - own) < 0.05 for w in k.wanted))
            ok = not clash and abs(own - k.buy[0]) < 0.05 if own is not None else self._is_at(k, want.troop, not on_the_way)
            if not ok:
                refused.append((round(time.time() - began, 1), round(k.buy[0], 2), [(round(r[0], 2), round(r[1], 2), "known" if r[3] else "") for r in k.rivals]))
                if self.trace and len(refused) <= 3:
                    self.picture(f"refused{len(refused)}")
            return ok

        while time.time() < end:
            # If the banner hides the name, stay on the same heading.
            blocked = False
            with self._walk(keys):
                t = at_t = time.time()
                while time.time() < end:
                    lk = self.look()
                    now = time.time()
                    by = lk.button[1] if lk.button else by + self.cfg["y_per_s"] * (now - at_t) * (("w" in keys) - ("s" in keys))
                    at_t = now
                    if not lk.hud or there(lk):          # (another stand's Buy! on the way: walk on)
                        break
                    lost = 0 if lk.button or lk.roll or lk.buy or lk.wanted or lk.columns else lost + 1
                    if lost >= 2 and by >= self.cfg["level_y"] - 0.03 and backs < 3:
                        break                            # past the stands: the camera is close behind it and shows nothing
                    if still is None or not self._stood(still, lk, keys):
                        still, since = lk if self._mark(lk) else None, time.time()
                    elif time.time() - since > self.cfg["blocked_s"]:
                        blocked = True
                        break
                    mine = self._nearest(lk, want.troop, x)
                    if want.guess and (named := min((w for w in lk.wanted if abs(w.x - x) < 0.06), key=lambda w: abs(w.x - x), default=None)):
                        mine = named                     # now its name shows
                        self.want = want = replace(want, troop=named.troop, variant=named.variant, guess=False)
                    if mine:
                        x = mine.x
                    elif (own := by_order(lk, want.stand)) is not None:
                        x = own
                    else:                                # hidden behind the banner: by how far it has gone sideways
                        x += self.cfg["x_per_s"] * (time.time() - t) * (("a" in keys) - ("d" in keys))
                    t = time.time()
                    heading = self._round_button(self._steer(x, by >= self.cfg["level_y"], want.stand), lk)
                    if heading != keys:
                        keys = heading
                        break
            if not lk.hud:
                raise NeedRecovery("the game's own screen is gone")
            if lost >= 2 and by >= self.cfg["level_y"] - 0.03 and not there(lk) and backs < 3:
                log.info("walked past the stands: back a little")
                backs, lost = backs + 1, 0
                self._step(["s"], 0.35)
                by -= self.cfg["y_per_s"] * 0.35
                end = max(end, time.time() + 1.2)
                keys = self._steer(x, True, want.stand)
                still, since = None, time.time()
                continue
            if blocked:                                  # against the button: back a little, and round it
                still = self._mark(still)
                way, took = self.path[-1]
                self.path[-1] = (way, max(0.0, took - self.cfg["blocked_s"]))
                beside = "a" if want.stand == -1 or want.stand == 0 and still[0] > self.cfg["me"][0] else "d"
                log.info("walking %s: in the way at (%.3f, %.3f), round it by %s", "+".join(way), *still, beside)
                self._step(["s"], 0.1)
                self._step([beside], self.cfg["round_s"])
                rounds += 1
                if rounds <= 2:                          # (live: a Medevac behind the button, given up one step away)
                    end += self.cfg["round_more_s"]
                still, since = None, time.time()
                continue
            if there(lk):
                # At rest, look again, always. (Live, 2027-01-01: E straight after the look taken while walking went to
                # "Roll!" instead, and rolled a Gold Titan away.)
                lk = self.look()
                back = [{"w": "s", "s": "w", "a": "d", "d": "a"}[k] for k in keys]
                stepped = False
                while not there(lk) and not lk.buy and backs < 3:
                    # A step too far: back the way it came, until "Buy!" shows again. (Live: a slide past an Atlas Walker left
                    # the camera stuck behind it with nothing in view; on forward from there, it ended up behind the stands.)
                    backs, stepped = backs + 1, True
                    self._step(back, 0.1 if self._anything(lk) else 0.2)
                    lk = self.look()
                # (after a step back a "Buy!" under hidden names can be the stand's before this one: then only with its name)
                if not there(lk) or stepped and not self._nearest(lk, want.troop, lk.buy[0]):
                    still, since = None, time.time()
                    continue
                lk, stays = self._steady(lk)
                if not stays or not there(lk) or stepped and not self._nearest(lk, want.troop, lk.buy[0]):
                    # it was fading, or another stand's after all: walk on
                    still, since = None, time.time()
                    continue
                before = self._nearest(lk, want.troop, lk.buy[0])
                if want.guess and (named := min(lk.wanted, key=lambda w: abs(w.x - lk.buy[0]), default=None)) and abs(named.x - lk.buy[0]) < 0.06:
                    self.want = want = replace(want, troop=named.troop, variant=named.variant, guess=False)
                self.words.clear()
                self._press(lk, "Buy!")
                self.pressed = True
                got = self._bought(want.troop, before)
                if got is None:
                    log.info("E on Buy! for %s: no word of a purchase", want.troop)
                return None if got is None else got or want.variant
        log.info("no Buy! for %s: button %s, roll %s, buy %s, name %s, walked %s", want.troop, lk.button, lk.roll, lk.buy,
                 self._nearest(lk, want.troop, x), [("+".join(k), round(s, 2)) for k, s in self.path])
        if refused:
            log.info("a Buy! that seemed another stand's: %s", refused[-4:])
        if self.trace:
            for t, k, to in trail:
                log.info("  %s to %.2f: button %s, Buy! %s, %s, others %s", t, to, k.button and tuple(round(v, 2) for v in k.button),
                         k.buy and tuple(round(v, 2) for v in k.buy), [(w.troop, round(w.x, 2)) for w in k.wanted],
                         [(round(r[0], 2), round(r[1], 2)) for r in k.rivals])
            for i, (_t, k, _to) in enumerate(list(trail)[:12]):
                try:
                    self.save_debug(k, f"walk{i:02d}")
                except Exception as e:                   # (a full disk must not stop a round)
                    log.warning("could not save the picture: %s", e)
            self.picture("missed")
        return None

    def _steady(self, lk):
        """(The last look, is the same "Buy!" still there ``steady_s`` later?)"""
        at, since = lk.buy, lk.t
        while lk.t - since < self.cfg["steady_s"]:
            lk = self.look()
            if not lk.hud or lk.roll or not lk.buy or abs(lk.buy[0] - at[0]) > 0.02 or abs(lk.buy[1] - at[1]) > 0.02:
                log.info("that Buy! did not stay")
                return lk, False
        return lk, True

    @staticmethod
    def _mark(lk):
        """Something that stands still in the world: the Roll button, by its prompt or its words."""
        return lk.roll or lk.button

    @staticmethod
    def _anything(lk) -> bool:
        """Something of the button or the stands is in view."""
        return bool(lk.button or lk.roll or lk.buy or lk.wanted or lk.columns)

    def _stood(self, a, b, keys) -> bool:
        """Between two looks of a walk, did the button stay where it was? Its words with its words, its prompt with its
        prompt, and straight ahead by the height alone. (Live: 4 s against the button, the words read 0.02 to and fro.)"""
        pairs = [(p, q) for p, q in ((a.button, b.button), (a.roll, b.roll)) if p and q]
        if keys in (["w"], ["s"]):
            return any(abs(p[1] - q[1]) < 0.01 for p, q in pairs)
        return any(not self._moved(p, q) for p, q in pairs)

    @staticmethod
    def _moved(a, b) -> bool:
        return abs(a[0] - b[0]) > 0.006 or abs(a[1] - b[1]) > 0.006

    @staticmethod
    def _nearest(lk, troop: str, x: float):
        near = [w for w in lk.wanted if w.troop == troop and abs(w.x - x) < 0.17]
        return min(near, key=lambda w: abs(w.x - x)) if near else None

    @staticmethod
    def _is_at(lk, troop: str, walked_to_stand: bool = False) -> bool:
        """A hidden name needs a known walk and no other name near Buy!."""
        x = lk.buy[0]
        mine = min((w for w in lk.wanted if w.troop == troop), key=lambda w: abs(w.x - x), default=None)
        others = [abs(w.x - x) for w in lk.wanted if w is not mine]
        for rx, ry, clear, _known in lk.rivals:
            if clear or mine is None or abs(rx - mine.x) >= 0.02 or abs(ry - mine.y) >= 0.07:
                others.append(abs(rx - x))
        nearest = min(others, default=1.0)
        # Right at it, and no name that is certainly another troop's near: badly read lines don't count (live: it ran past
        # a Medevac and two Titans because of their own odds and prices). A needless purchase costs only the game's money.
        alone = not any(known and abs(rx - x) < 0.08 for rx, _y, _c, known in lk.rivals) and not any(
            w is not mine and abs(w.x - x) < 0.08 for w in lk.wanted)
        if mine is None:
            return walked_to_stand and (nearest > 0.08 or alone)
        if alone and abs(mine.x - x) < 0.035:
            return True
        return abs(mine.x - x) < 0.08 and abs(mine.x - x) + 0.012 <= nearest

    def _bought(self, troop: str, before) -> str | None:
        """Did the purchase go through? The version its message names ("" for none), or None. Without the message
        ``confirmed`` stays "": its name can be gone because the camera moved, so ``still_up`` has to look."""
        self.confirmed = ""
        end, gone = time.time() + self.cfg["confirm_s"], 0
        while time.time() < end:
            lk = self.look()
            if troop in self.words:
                self.confirmed = "message"
                return self.words[troop]
            there = before is not None and self._nearest(lk, troop, before.x) is not None
            gone = 0 if there or lk.buy else gone + 1
            if gone >= 3 and lk.hud:
                return ""
        return None

    def still_up(self, want: R.Name) -> bool | None:
        """From the Roll spot: is ``want`` still on its stand? None when nothing there can be read. ``rerolled`` when another
        troop is on it: then E rolled instead, and there are new ones on all the stands."""
        empty, since, end = 0, 0.0, time.time() + 2.0
        other, began, self.rerolled = 0, 0.0, False
        while time.time() < end:
            lk = self.look()
            if not lk.hud or lk.marks < R.SURE_MARKS:
                continue
            rows = [c for c in lk.columns if c.kinds - {"name"}]
            if not any(w.troop == want.troop and abs(w.x - want.x) < 0.07 for w in lk.wanted) and (
                    any(r[3] and abs(r[0] - want.x) < 0.05 for r in lk.rivals) or any(abs(w.x - want.x) < 0.05 for w in lk.wanted)):
                other, began, empty = other + 1, began if other else time.time(), 0
                if other >= 3 and time.time() - began >= 0.5:
                    self.rerolled = True
                    return None
                continue
            other = 0
            # (close to its own place: the same troop can be on the next stand too)
            if any(w.troop == want.troop and abs(w.x - want.x) < 0.07 for w in lk.wanted) or any(abs(c.x - want.x) < 0.06 for c in rows):
                return True
            if lk.told or not (rows or lk.wanted):       # a message may cover it, or no names show at all
                empty = 0
                continue
            empty, since = empty + 1, since if empty else time.time()
            if empty >= 3 and time.time() - since >= 0.5:
                return False
        return None

    def at_button(self) -> bool:
        return self._until(lambda k: k.roll and k.hud, 0.5) is not None

    def stand(self) -> bool:
        """Walk to beside the button or its stands' side, where the names are near and low enough to read. True if it moved."""
        if not self.cfg["stand_at"]:
            return False
        (sx, sy), (x0, y0, x1, y1), (mx, my) = self.cfg["stand_at"], self.cfg["stand_ok"], self.cfg["me"]
        end, moved, before, against = time.time() + self.cfg["stand_max_s"], False, None, 0
        while time.time() < end:
            lk = self.look()
            at = lk.roll or lk.button and (lk.button[0] + 0.015, lk.button[1] + 0.04)      # (the prompt is just under the words)
            if not at or not lk.hud:
                continue
            dx, dy, off = at[0] - sx, at[1] - sy, at[0] - 0.02 - mx
            if lk.roll and x0 <= at[0] <= x1 and y0 <= at[1] <= y1:
                break
            stuck = before and not self._moved(before[1], at)
            against += bool(stuck)
            if stuck and lk.roll and (against >= 3 or before[0] in "ad" and y0 <= at[1] <= y1):
                break                                    # (against the button's side: near enough)
            if stuck and before[0] in "ws":              # the button is in the way: round it
                key, seconds = "a" if off >= 0 else "d", self.cfg["round_s"]
            elif at[1] < y0:                               # behind it: past it on its nearer side, then on
                clear = self.cfg["button_w"] - abs(off)
                key, seconds = (("a" if off >= 0 else "d", clear / self.cfg["x_per_s"]) if at[1] < my + 0.02 and clear > 0.01
                                else ("w", -dy / self.cfg["y_per_s"]))
            elif at[1] > y1:
                key, seconds = "s", dy / self.cfg["y_per_s"]
            else:
                key, seconds = "d" if dx > 0 else "a", abs(dx) / self.cfg["x_per_s"]
            seconds = max(0.08, min(0.4, seconds))
            log.info("to the stands' side: Roll at (%.3f, %.3f), %s %.2f s", *at, key, seconds)
            before, moved = (key, at), True
            self._ready()
            self.inp.hold([key], seconds)
        else:
            log.info("it did not get to the stands' side in %.0f s: from here, then", self.cfg["stand_max_s"])
        if not (self.seen and self.seen.roll and time.time() - self.seen.t < 0.3) and not self.at_button():
            # (the prompt reaches a little further than this)
            self.go_back()
        if moved:
            self.home = None                             # (the button is somewhere else on the screen now)
        return moved

    def go_back(self) -> None:
        """Retrace the walk, then by the button's words until its "Roll!" shows. The button is solid:
        from the stands' side of it, first to one side and then back past it."""
        (bx, by), (mx, my) = self.home or self.cfg["button_at"], self.cfg["me"]
        end, nudge = time.time() + self.cfg["home_max_s"], "w"
        reverse = {"w": "s", "s": "w", "a": "d", "d": "a"}
        if len(self.path) > 6:                           # a zigzag: only what it comes to (live: 8 s of steps to and fro)
            far = {k: sum(s / len(ks) ** 0.5 for ks, s in self.path if k in ks) for k in reverse}
            self.path = [([k], far[k] - far[reverse[k]]) for k in "wsad" if far[k] - far[reverse[k]] > 0.05]
        while self.path and time.time() < end:           # (looking all the way: it is quicker back than it was there)
            keys, seconds = self.path.pop()
            self._ready()
            until = min(end, time.time() + seconds)
            with self.inp.keys_down([reverse[k] for k in keys]):
                while (left := until - time.time()) > 0:
                    if left < 0.3:
                        self.sleep(left)
                    elif (lk := self.look()).roll or not lk.hud:
                        break
            if self.seen is not None and self.seen.roll:
                break
        self.path.clear()
        out = 8 if self.past else 0                      # (behind the stands the boards are no way home: back out first)
        self.past = False
        before = blind = None                            # (the step before this look, and where the button was)
        unseen = hidden = 0                              # steps since it was last seen; and by the boards alone, in all
        beside, stops = False, 0                         # something stood in the way sideways: first all the way past it
        while time.time() < end:
            lk = self.look()
            if not lk.hud:
                continue
            if lk.roll:
                return
            if out and not self._anything(lk):
                out -= 1
                self._ready()
                self.inp.hold(["s"] if out % 3 else ["s", "a"] if out % 2 else ["s", "d"], 0.3)     # (a stand can be in the way)
                continue
            out = 0
            if not lk.button:
                if blind is None:
                    blind = time.time()
                    continue
                if before and unseen < 4:                # covered (live: by the army): on from where it must be by now
                    if time.time() - blind < 0.25:
                        continue
                    (keys, at, seconds), unseen = before, unseen + 1
                    at = (at[0] + self.cfg["x_per_s"] * seconds * (("a" in keys) - ("d" in keys)),
                          at[1] + self.cfg["y_per_s"] * seconds * (("w" in keys) - ("s" in keys)))
                    before = None
                else:
                    if time.time() - blind > 0.8:        # not seen for long: towards the boards, it is on the way
                        self._towards_button(lk, hidden)
                        before, hidden = None, hidden + 1
                    continue
            else:
                blind, unseen, at = None, 0, lk.button
            dx, dy, off = at[0] - bx, at[1] - by, at[0] - mx
            side = "a" if off >= 0 else "d"              # past it on the nearer side (live: the far one took too long)
            clear = self.cfg["button_w"] - (off if side == "a" else -off)
            sideways = bool(before) and before[0][0] in "ad"
            blocked = bool(before) and not self._moved(before[1], at)
            if before and not unseen and before[2] >= 0.2:            # (live: a slide of a tenth of the way counted as going)
                i, per = (0, "x_per_s") if sideways else (1, "y_per_s")
                blocked |= abs(at[i] - before[1][i]) < 0.3 * before[2] * self.cfg[per]
            stops += blocked and sideways
            beside = abs(dx) > 0.02 and (beside or blocked and sideways)
            if blocked:                                  # a stand, the button or the sign is in the way
                # (back a little, and sideways again; from the third time on forward: behind the sign, that is the way out)
                key, seconds = ("s", 0.25) if sideways and stops % 4 in (1, 2) else ("w", 0.4) if sideways else ("a" if off >= 0 else "d", self.cfg["round_s"])
                keys = [key]
            elif beside:                                 # (live: forward again at once led back into the same corner)
                keys, seconds = ["d" if dx > 0 else "a"], abs(dx) / self.cfg["x_per_s"]
            elif at[1] > my + 0.04 and clear > 0.01:
                keys, seconds = [side], clear / self.cfg["x_per_s"]
            elif at[1] > my + 0.04:
                keys, seconds = ["s"], dy / self.cfg["y_per_s"]
            elif abs(dx) > 0.02 or abs(dy) > 0.02:
                keys, seconds = ((["s" if dy > 0 else "w"], abs(dy) / self.cfg["y_per_s"]) if abs(dy) > 0.02 else
                                 (["d" if dx > 0 else "a"], abs(dx) / self.cfg["x_per_s"]))
            else:                                        # there, by the words, but no prompt
                nudge = "w" if nudge == "s" else "s"
                keys, seconds = [nudge], 0.12
            seconds = max(0.08, min(0.5, seconds))
            log.info("going back: button %s (%.3f, %.3f), %s %.2f s", "about at" if unseen else "at", *at, "+".join(keys), seconds)
            before = (keys, at, seconds)
            self._ready()
            self.inp.hold(keys, seconds)
        if self.trace:
            self.picture("lost")
        raise NeedRecovery("could not walk back to the Roll button")

    def _towards_button(self, lk, n: int) -> None:
        """The button is out of sight, for the ``n``th look: one step to where it must be, by the boards behind the stands. How high
        they show says how far forward it is, and their middle how far to one side.

        With the camera known to be straight it is not turned. (Live, 2027-01-01, three times in 62 rolls: turned to the boards from
        beside a stand it looked along them, and "forward" led behind the stands.)"""
        at = (lk.board[0] if lk.board else lk.board_side) if self._boards(lk) else None
        keys = ["w"]
        if at is not None and abs(at - 0.5) > 0.12:
            if self.squared:
                keys = ["d" if at > 0.5 else "a"]
            else:
                self._drag(max(-1000, min(1000, (at - 0.5) * self.cfg["drag_per_x"])), 0)
                self.sleep(0.15)
        if self.squared and keys == ["w"] and (lk.board_y < self.cfg["near_boards_y"] if at is not None else n % 8 < 3):
            keys = ["s"]                                 # level with the stands or further (nothing in view: most likely so, at first)
        log.info("the button is out of sight, the boards at (%s, %s): %s", at and round(at, 2), lk.board_y and round(lk.board_y, 3), keys[0])
        if self.trace:
            self.picture(f"unseen{n}")
        self._ready()
        self.inp.hold(keys, 0.3)

    # ---------------------------------------------------------------- camera
    def check_turn(self) -> bool:
        """Does a drag still turn the camera as far as everything here expects? One full turn shows it. False if it didn't."""
        def view():
            return self.look().frame.img
        if self.turn_known or self.inp.dry or view() is None:
            return True
        self.turn_known = turning.measure(self.inp, view, lambda pts: self._drag(pts, 0), self.sleep) != "unsure"
        return self.turn_known

    def zoom_out(self) -> None:
        """The same zoom and tilt from any start: all the way in, where the game stops, then out for a set time.
        (All the way out the game no longer draws the names: live, 2026-12-31.)"""
        self._ready()
        self.inp.tap("i", self.cfg["zoom_in_s"])
        for s in self.cfg["zoom_out"]:                   # the same short steps it was measured with
            self._ready()
            self.inp.tap("o", s)
            self.sleep(0.1)
        # the same tilt from any start too: down to the game's own limit, then up again. (By how high the boards
        # show it came out looking steeply down when it started in front of the button: live, 2026-12-31.)
        self._ready()
        self._drag(0, TILT_ALL)
        self._drag(0, -self.cfg["tilt_up"])
        self.tilted = 0.0
        self.sleep(0.2)
        self.nearer = 0

    def zoom_test(self, steps: int = 14, each: float = 0.1) -> None:
        """A picture after every short step out, to choose ``zoom_out`` by."""
        self._ready()
        self.inp.tap("i", self.cfg["zoom_in_s"])
        for k in range(1, steps + 1):
            self._ready()
            self.inp.tap("o", each)
            self.sleep(0.3)
            lk = self.look()
            names = R.stand_names(lk.frame.text, lk.frame.W, lk.frame.H) if lk.marks >= R.SURE_MARKS else []
            log.info("zoom %.1f s out: board %s names %s", k * each, lk.board, names)
            self.picture(f"zoom{k:02d}")
        self.zoom_out()

    def tilt_test(self, steps: int = 8, each: int = 50, first: int = 555) -> None:
        """From looking straight down, a picture after every step up, to choose ``tilt_up`` by."""
        self.check_turn()
        self.zoom_out()
        if not self.at_button():
            self.find_button()
        self.square()
        self.stand()
        self.square()
        self._drag(0, TILT_ALL)
        self._drag(0, -first)
        for k in range(steps + 1):
            self.sleep(0.25)
            lk = self._until(self._boards, 0.6) or self.look()
            log.info("tilt %d up: boards %s slope %s, roll %s, words %s", first + k * each, lk.board_y, lk.slope, lk.roll, lk.button)
            self.picture(f"tilt{first + k * each}")
            self._drag(0, -each)

    def _boards(self, lk) -> bool:
        """Are the boards behind the stands readable? Their titles are small from here: enlarged if need be."""
        if lk.slope is None and lk.hud and lk.frame.img is not None:
            near = R.read(lk.frame.ocr(BOARDS, scale=2.0), lk.frame.W, lk.frame.H)
            if near.board_y is not None:
                lk.board, lk.board_y, lk.board_side = near.board or lk.board, near.board_y, near.board_side
                lk.slope = near.slope
        return lk.board_y is not None

    def square(self) -> None:
        """Centre the stands and face them squarely, when the boards are readable."""
        self._level()
        self.home = None
        if self._until(self._boards, 0.8) is None and not self._look_round(self._boards):
            self._drag(-11 * self.cfg["turn_pts"], 0)    # nowhere: as it was
            log.info("camera: no board is readable")
        per = self.cfg["slope_per_pt"]
        for _ in range(8):
            lk = self._until(self._boards, 0.8)
            if lk is None:
                self.sure = False
                if not (pts := self._by_stands()):
                    break
                log.info("camera: troops hide all the boards; by the stands, %d", pts)
                self._drag(pts, 0)
                self.sleep(0.15)
                continue
            log.info("camera: the boards are at %s, %.3f, slope %s", lk.board and round(lk.board[0], 3), lk.board_y,
                     lk.slope and round(lk.slope, 3))
            at = lk.board[0] if lk.board else lk.board_side
            if abs(at - 0.5) > 0.2 or lk.slope is None and abs(at - 0.5) > 0.15:       # far off: first into the middle
                pts = (at - 0.5) * self.cfg["drag_per_x"]
            elif lk.slope is not None and abs(lk.slope) > self.cfg["slope_tol"]:       # then straight on
                pts = -lk.slope / per
            elif lk.slope is None and (pts := self._by_stands()):
                log.info("camera: troops hide the boards; by the stands, %d", pts)
            else:
                self.mid, self.sure = at, lk.slope is not None
                break
            self._drag(max(-1000, min(1000, pts)), 0)
            self.sleep(0.15)
        self.squared = True

    def _by_stands(self) -> float:
        """Troops hide the boards (live: taken for straight so, it was turned some 20 degrees and every walk went askew): a step
        towards seeing the three stands evenly spaced. The nearer side is the wider one. 0 when they are, or can't be seen."""
        odd = []
        for _ in range(4):
            xs = sorted(c.x for c in self.look().columns if c.kinds & {"price", "odds", "rarity"} and c.y < 0.42)
            if len(xs) == 3 and all(0.04 < b - a < 0.2 for a, b in zip(xs, xs[1:])):
                odd.append(xs[2] - 2 * xs[1] + xs[0])
        odd.sort()
        uneven = odd[len(odd) // 2] if len(odd) >= 2 else 0.0
        return 0.0 if abs(uneven) < 0.022 else 200.0 if uneven > 0 else -200.0

    def _straighten(self) -> None:
        """Just after E on Roll!: the stands are empty and the boards in full view. Is the camera still straight? Whatever
        turned it, it is put right here, roll after roll, in the time the game takes to show the new troops."""
        for _ in range(3):
            lk = self._until(lambda k: self._boards(k) and k.slope is not None, 0.0 if self.sure else 0.5)
            if lk is None:
                return
            if abs(lk.slope) <= 2 * self.cfg["slope_tol"]:
                self.sure = True
                return
            again = self._until(lambda k: self._boards(k) and k.slope is not None, 0.3)
            if again is None or abs(again.slope - lk.slope) > self.cfg["slope_tol"]:
                return                                   # (one misread title must not turn it: the next roll looks again)
            self.sure = True
            log.info("camera: turned (slope %.3f), straight again", lk.slope)
            self._drag(max(-1000, min(1000, -lk.slope / self.cfg["slope_per_pt"])), 0)
            self.home = None
            self.sleep(0.15)

    def _look_round(self, test) -> bool:
        """Turn in steps, about once round, until a look passes."""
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
            if self.seen is not None:                    # (only words of a fixed list: another screen's text is never logged)
                said = " ".join(b.text.lower() for b in self.seen.frame.text)
                log.info("%d of the game's own words, and of the others: %s", self.seen.marks,
                         [w for w in KNOWN if re.search(rf"\b{w}\b", said)])
            raise Stuck("Build an Army! isn't on the screen. Join it, stand at the Roll button and press Start")
        self.squared = False
        if self.at_button():
            return
        for key in ("s", "a", "w", None):                # (live: it stood hidden behind the sign, and no turn helped)
            if self._look_round(lambda k: k.button or k.roll or self._boards(k)):
                break
            if key:
                log.info("nothing to go by all the way round: a few steps (%s), and again", key)
                self._ready()
                self.inp.hold([key], 0.6)
        else:
            raise Stuck("it can't find the Roll button. Walk to it and press Start")
        self.go_back()
