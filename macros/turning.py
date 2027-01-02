"""How far a camera drag turns the view.

Roblox's own "Camera Sensitivity" setting decides that, and it can change between two runs (live, 2027-01-01: every
camera position was off after it had). So every drag in the macros is written in standard points, ``TURN`` of them to a
full turn, and ``Inputs.drag_scale`` makes real ones of them. Here that scale is checked and measured, by turning the
camera all the way round until the view is the same again. That needs nothing known about the game.
"""
from __future__ import annotations

import json
import logging
import os
import time

import cv2
import numpy as np

from . import paths

log = logging.getLogger("bot.camera")

TURN = 3600                      # LIVE: standard drag points in a full turn (3602 measured, 2027-01-01)
SAME = 0.72                      # two views this alike are the same one, perhaps a little to one side...
LEFT = 0.55                      # ...and below this the camera has certainly turned away
PER_WIDTH = 1500                 # standard points that move the far background by one screen width
SCALES = (0.04, 8.0)             # what is believed. Roblox's setting goes from 0 to 4, and 0.2 is the usual one here: up to 20 times as far
STEPS = 6                        # a check turns once round in this many steps
NUDGE = 50                       # standard points: 5 degrees...
NUDGED = 0.8                     # ...on, the view is still this much alike; 25 degrees on it never is
SEARCH_S = 70.0                  # the search gives up after this long...
LOOKS = 170                      # ...or this many views
VIEW = (0.20, 0.13, 0.78, 0.80)  # the middle of the screen, without the game's own buttons


def _path() -> str:
    return os.path.join(paths.HOME, "camera.json")


def load() -> float:
    """The scale found last time (one for all macros: it is Roblox's setting). 1.0 if there is none."""
    try:
        with open(_path()) as f:
            s = float(json.load(f)["drag_scale"])
        return s if SCALES[0] <= s <= SCALES[1] else 1.0
    except (OSError, ValueError, KeyError, TypeError):
        return 1.0


def save(scale: float) -> None:
    try:
        os.makedirs(paths.HOME, exist_ok=True)
        tmp = _path() + ".tmp"
        with open(tmp, "w") as f:
            json.dump({"drag_scale": round(scale, 4)}, f)
        os.replace(tmp, _path())
    except OSError as e:
        log.warning("could not save the camera's scale: %s", e)


def small(img: np.ndarray) -> np.ndarray:
    """The middle of the screen, small and soft: people walking by and a degree or two matter little then."""
    h, w = img.shape[:2]
    x0, y0, x1, y1 = VIEW
    part = img[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)]
    g = cv2.resize(cv2.cvtColor(part, cv2.COLOR_BGR2GRAY), (232, 172), interpolation=cv2.INTER_AREA)
    return cv2.GaussianBlur(g, (0, 0), 2.0)


def flat(a: np.ndarray) -> bool:
    """The sky, or a wall: every view is like it."""
    return bool(min(a.std(), a[6:-6, 46:-46].std()) < 4)          # (the part that is compared, too)


def tiles(a: np.ndarray, b: np.ndarray) -> float:
    """How alike two aligned pictures are in most places: somebody walking by spoils only a few of them."""
    h, w, got = a.shape[0] // 4, a.shape[1] // 4, []
    for i in range(16):
        y, x = i // 4 * h, i % 4 * w
        p, q = a[y:y + h, x:x + w].astype(np.float32), b[y:y + h, x:x + w].astype(np.float32)
        if p.std() >= 3:
            got.append(float(((p - p.mean()) * (q - q.mean())).mean() / (p.std() * max(float(q.std()), 1.0))))
    return float(np.median(got)) if len(got) >= 8 else 0.0


def alike(a: np.ndarray, b: np.ndarray) -> tuple[float, float]:
    """(how alike, how far to the right ``b`` shows it, in screen widths)."""
    m = 46                                               # up to a fifth of the picture to either side
    if flat(a):
        return 0.0, 0.0
    part = a[6:-6, m:-m]
    r = np.nan_to_num(cv2.matchTemplate(b, part, cv2.TM_CCOEFF_NORMED), nan=0.0, posinf=0.0, neginf=0.0)
    _, score, _, (x, y) = cv2.minMaxLoc(r)
    score = max(score, tiles(part, b[y:y + part.shape[0], x:x + part.shape[1]]))
    return float(score), (x - m) / a.shape[1] * (VIEW[2] - VIEW[0])


def plain(a: np.ndarray) -> np.ndarray:
    """A view as a list of numbers, so that two of them multiplied say how alike they are (1 = the same)."""
    v = cv2.resize(a, (58, 43), interpolation=cv2.INTER_AREA).astype(np.float32).ravel()
    v -= v.mean()
    return v / max(float(np.linalg.norm(v)), 1e-3)


def period(views: list[np.ndarray]) -> float | None:
    """Views taken in even steps: after how many steps do they come back? All pairs that far apart are compared, so
    somebody in one or two of them does not matter. None if not seen yet (six pairs at least)."""
    n = len(views)
    if n < 14:
        return None
    x = np.stack(views)
    m = x @ x.T
    s = [float(np.median(np.diagonal(m, k))) for k in range(n - 5)]
    gone = next((k for k, v in enumerate(s) if v < 0.5), None)           # from here on the camera looks elsewhere
    if gone is None or len(s) - gone < 4:
        return None
    k = gone + int(np.argmax(s[gone:]))
    if k + 1 >= len(s) or s[k] < 0.6 or s[k] - min(s[gone:k + 1]) < 0.25:
        return None
    for j in range(gone + 1, k - 1):                                     # the first time it comes back, not the second
        if s[j] >= s[k] - 0.12 and s[j] >= s[j - 1] and s[j] >= s[j + 1]:
            k = j
            break
    a, b, c = s[k - 1], s[k], s[k + 1]
    return k + (0.5 * (a - c) / (a - 2 * b + c) if a - 2 * b + c < -1e-6 else 0.0)


SOONER = 0.55                    # views a half or a third of a turn apart are less alike than this


class Turner:
    """``view()`` gives a picture of the game, ``inp`` turns the camera, ``drag(points)`` does it safely."""

    def __init__(self, inp, view, drag, sleep):
        self.inp, self._view, self._drag, self.sleep = inp, view, drag, sleep
        self.turned = 0.0                                # real points, since the start

    def view(self) -> np.ndarray:
        self.sleep(0.12)
        return small(self._view())

    def drag(self, pts: float) -> None:
        """Real points, whatever the scale is."""
        if round(pts):
            self._drag(round(pts) / self.inp.drag_scale)
            self.turned += round(pts)

    @staticmethod
    def near(scale: float) -> float:
        """How far off the same view may be: at a high sensitivity one real point is a big step."""
        return max(0.01, min(0.016, 0.6 / (PER_WIDTH * max(scale, 1e-3))))

    def settle(self, first: np.ndarray, scale: float) -> tuple[float, float]:
        """Nearly the same view again: turn until it is the same. (how alike, how far off still)."""
        score, off = alike(first, self.view())
        for _ in range(4):
            if score < LEFT or abs(off) <= 0.003:
                break
            self.drag(off * PER_WIDTH * scale)
            now, off = alike(first, self.view())
            score = max(score, now) if now >= LEFT else now          # (somebody may walk by in the last look)
        return score, off

    def sharpen(self, first: np.ndarray, scale: float, best: float, at: float) -> tuple[float, float]:
        """Looking steeply down, a turn hardly moves the picture sideways, only how alike it is tells: step to the best.
        (Live at half the usual sensitivity it was 16 degrees short, alike 0.76, and not a bit to one side.)"""
        start, was = self.turned, (best, at)
        for step in (100, 50, 25, 12):                   # standard points: 10 degrees to 1
            pts = max(1, round(step * scale))
            for way in (pts, -pts):
                went = 0
                while went < 2:
                    self.drag(way)
                    score, off = alike(first, self.view())
                    if score < best + 0.01:
                        self.drag(-way)
                        break
                    best, at, went = score, off, went + 1
                if went:
                    break
        if self.turned != start and abs(at) > self.near(scale):       # to one side: somebody had only walked by before
            self.drag(start - self.turned)
            return was
        return best, at

    def check(self, scale: float) -> float | None:
        """One full turn at ``scale``: the exact scale, if the view is the same again, and was not any sooner."""
        first, start = self.view(), self.turned
        if flat(first):
            return None
        seen = [plain(first)]
        for i in range(1, STEPS + 1):
            self.drag(start + i * TURN * scale / STEPS - self.turned)
            now = self.view()
            seen.append(plain(now))
        m = np.stack(seen) @ np.stack(seen).T
        # turning two or three times as far, the views come back after half or a third of the way, and hardly turning, always
        sooner = [float(np.median(np.diagonal(m, k))) for k in (STEPS // 3, STEPS // 2)]
        score, off = alike(first, now)
        said = f"alike {score:.2f}, half-way {sooner[1]:.2f}, a third {sooner[0]:.2f}"
        if max(sooner) < SOONER and score >= LEFT:
            score, off = self.settle(first, scale)
            if LEFT <= score < 0.93:
                score, off = self.sharpen(first, scale, score, off)
        got = (self.turned - start) / TURN
        good = max(sooner) < SOONER and score >= SAME and abs(off) <= self.near(scale) and abs(got / scale - 1) < 0.15
        good = good and self.once(first, scale)
        log.info("camera: a full turn at scale %.3f: %s, then %.2f, off %.3f -> %.3f%s", scale, said, score, off, got, "" if good else " (no)")
        return got if good else None

    def once(self, first: np.ndarray, scale: float) -> bool:
        """At the same view again: a few degrees on it must still be much the same. If it went round four times or more,
        the camera turns that many times as far as it should, and this is another view."""
        pts = max(1, round(NUDGE * scale))
        self.drag(pts)
        ok = False
        for _ in range(4):
            if ok := alike(first, self.view())[0] >= NUDGED:
                break
            self.sleep(0.25)                             # (somebody may be walking by)
        if ok:                                           # (five times as far, a fifth of a turn is a whole one)
            self.drag(TURN * scale / 5 - pts)
            ok = float(plain(first) @ plain(self.view())) < SOONER
            pts = round(TURN * scale / 5 - pts) + pts
        self.drag(-pts)
        return ok

    def search(self) -> float | None:
        """Nothing known: how far until the view has changed, then on in even steps until the views come back."""
        first, end = self.view(), time.time() + SEARCH_S
        if flat(first):
            return None
        ref, step, went = plain(first), 1, 0
        while went < TURN * SCALES[1] / 4:
            self.drag(step)
            went += step
            if float(ref @ plain(self.view())) < 0.6 and float(ref @ plain(self.view())) < 0.6:    # (twice: not just somebody)
                break
            step = max(1, round(went * 0.35))
        step, views = max(1, round(went * 0.8)), []
        while len(views) < LOOKS and time.time() < end:
            views.append(plain(self.view()))
            if (n := period(views)) is not None:
                log.info("camera: %d steps of %d points make a turn (%d views)", round(n), step, len(views))
                return n * step / TURN
            self.drag(step)
        return None


def measure(inp, view, drag, sleep, unwind: bool = False) -> str:
    """Make ``inp.drag_scale`` right for Roblox's setting as it is now.

    Usually one turn, to see that it still is: "same", and with ``unwind`` the camera ends up exactly as it was.
    Otherwise a search, and a turn to make sure of it: "changed". If nothing certain comes out, the scale stays what
    it was: "unsure", and the camera looks anywhere. Otherwise it ends up looking about where it did
    (less so the more often it went round)."""
    t, was = Turner(inp, view, drag, sleep), inp.drag_scale
    found = t.check(was)
    first_try = found is not None
    for _ in range(2):
        if found is not None:
            break
        log.info("camera: the sensitivity is another one; measuring it")
        guess = t.search()
        if guess is not None and SCALES[0] * 0.9 <= guess <= SCALES[1] * 1.1:
            found = t.check(guess)
    if found is None:
        log.warning("camera: could not measure the sensitivity, staying at %.3f", was)
        return "unsure"
    if first_try and abs(found / was - 1) < 0.01:        # (as exact as it can be measured)
        if unwind:
            t.drag(-t.turned)
        return "same"
    inp.drag_scale = min(SCALES[1], max(SCALES[0], found))
    full = TURN * found
    t.drag(-(t.turned - round(t.turned / full) * full))  # (the whole turns need no turning back)
    save(inp.drag_scale)
    log.info("camera: a drag turns the view %.2f times as far as usual: scale %.3f (was %.3f)", 1 / found, found, was)
    return "changed"
