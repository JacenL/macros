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
SCALES = (0.12, 8.0)             # what is believed
PARTS = (1 / 11, 1 / 7, 1 / 5, 1 / 3, 1 / 2, 1.0)     # the same view at one of these: it goes round more than once
SEARCH_S = 40.0                  # the search gives up after this long
GROW = 1.07                      # the search looks again each time it has come this much further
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

    def check(self, scale: float) -> tuple[float | None, float | None]:
        """One full turn at ``scale``: (the exact scale, if the view is the same again and was not any sooner;
        another one to try, if it was)."""
        first, start, said = self.view(), self.turned, []
        if flat(first):
            return None, None
        for part in PARTS:
            self.drag(start + part * TURN * scale - self.turned)
            score, off = alike(first, self.view())
            said.append(f"{score:.2f}")
            if part < 1 and score >= SAME and abs(off) < 0.02:     # (not just a small turn)
                log.info("camera: the same view after 1/%d of a turn (%s)", round(1 / part), " ".join(said))
                return None, part * scale
        if score >= LEFT:
            last, off = self.settle(first, scale)
            score = max(score, last) if last >= LEFT else last
        got = (self.turned - start) / TURN
        log.info("camera: a full turn at scale %.3f: alike %s, then %.2f, off %.3f -> %.3f", scale, " ".join(said), score, off, got)
        return (got if score >= SAME and abs(off) <= 0.01 and abs(got / scale - 1) < 0.08 else None), None

    def search(self) -> float | None:
        """Turn on and on, in steps that grow with the way, until the first view comes back."""
        first, start = self.view(), self.turned
        if flat(first):
            return None
        way, away, end = TURN * SCALES[0], False, time.time() + SEARCH_S
        while way < 1.1 * TURN * SCALES[1] and time.time() < end:
            self.drag(start + way - self.turned)
            score, off = alike(first, self.view())
            if score < LEFT:
                away = True
            elif away:                                   # perhaps: turned right to it, it must be the same
                score, off = self.settle(first, way / TURN)
                if score >= SAME and abs(off) <= 0.01:
                    return (self.turned - start) / TURN
            way = max(way, self.turned - start) * GROW
        return None


def measure(inp, view, drag, sleep, unwind: bool = False) -> str:
    """Make ``inp.drag_scale`` right for Roblox's setting as it is now.

    Usually one turn, to see that it still is: "same", and with ``unwind`` the camera ends up exactly as it was.
    Otherwise a search, and a turn to make sure of it: "changed". If nothing certain comes out, the scale stays what
    it was: "unsure". After these two the camera looks anywhere."""
    t, was = Turner(inp, view, drag, sleep), inp.drag_scale
    found, guess = t.check(was)
    first_try, searched = found is not None, False
    for _ in range(4):
        if found is not None:
            break
        if guess is None:
            if searched:
                break
            log.info("camera: the sensitivity is another one; measuring it")
            searched, guess = True, t.search()
            if guess is None:
                break
        found, guess = t.check(guess)
    if found is None:
        log.warning("camera: could not measure the sensitivity, staying at %.3f", was)
        return "unsure"
    if abs(found / was - 1) < 0.01:                      # (as exact as it can be measured)
        if unwind and first_try:
            t.drag(-t.turned)
        return "same" if first_try else "changed"
    inp.drag_scale = min(SCALES[1], max(SCALES[0], found))
    save(inp.drag_scale)
    log.info("camera: a drag turns the view %.2f times as far as usual: scale %.3f (was %.3f)", 1 / found, found, was)
    return "changed"
