"""Roblox's own dialogs, the same in every game: the Robux purchase window and the
Disconnected box."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass

import cv2
import numpy as np

from .capture import Frame
from .ocr import TextBox

_ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
_X_BTN = cv2.cvtColor(cv2.imread(os.path.join(_ASSETS, "purchase_x.png")), cv2.COLOR_BGR2GRAY)
X_BTN_MIN = 0.85


def _gray(img: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


def _match(gray: np.ndarray, tmpl: np.ndarray, roi=None):
    """Best template match -> (score, (cx, cy)) in full-image pixels."""
    ox = oy = 0
    g = gray
    if roi is not None:
        x0, y0, x1, y1 = (max(0, int(v)) for v in roi)
        g = gray[y0:y1, x0:x1]
        ox, oy = x0, y0
    if g.shape[0] < tmpl.shape[0] or g.shape[1] < tmpl.shape[1]:
        return 0.0, (0, 0)
    r = cv2.matchTemplate(g, tmpl, cv2.TM_CCOEFF_NORMED)
    _, mx, _, loc = cv2.minMaxLoc(r)
    return float(mx), (ox + loc[0] + tmpl.shape[1] // 2, oy + loc[1] + tmpl.shape[0] // 2)


def find_text(boxes: list[TextBox], pattern: str) -> list[TextBox]:
    rx = re.compile(pattern, re.I)
    return [b for b in boxes if rx.search(b.text)]


@dataclass
class PurchaseWindow:
    title: TextBox | None
    buy: TextBox | None
    x_point: tuple[int, int] | None   # px of the close X (validated), else None
    x_score: float


_PURCHASE_CUES = r"buy robux|robux and item|payment method|will be charged|terms of use|purchase|buy item|confirm purchase"


def purchase_window(frame: Frame, cues: str = _PURCHASE_CUES) -> PurchaseWindow | None:
    """Detect a Roblox purchase dialog and locate its close X safely. ``cues``: for a game
    whose own messages use some of the usual words."""
    cues = find_text(frame.text, cues)
    if not cues:
        return None
    title = next((b for b in cues if re.search(r"buy robux|robux and item|buy item|purchase", b.text, re.I)), cues[0])
    buys = [b for b in frame.text if b.text.strip().lower() == "buy"]
    buy = max(buys, key=lambda b: b.h) if buys else None
    # X: template match on the title's row, to the right of the title
    g = _gray(frame.img)
    row = (title.x1, title.y0 - 70, min(frame.W, title.x1 + 0.30 * frame.W), title.y1 + 70)
    score, (xx, xy) = _match(g, _X_BTN, row)
    x_point = None
    if score >= X_BTN_MIN:
        ok = True
        if buy is not None:
            if np.hypot(xx - buy.cx, xy - buy.cy) < 150 or xy > buy.y0:
                ok = False
        if abs(xy - title.cy) > 80:
            ok = False
        if ok:
            x_point = (xx, xy)
    return PurchaseWindow(title, buy, x_point, score)


@dataclass
class Disconnect:
    reconnect: TextBox | None
    text: str


def disconnected(frame: Frame) -> Disconnect | None:
    # the word itself ('Connected' alone scores 0.86 against it, so no fuzzy ratio)
    d = [b for b in frame.text if "isconnect" in re.sub(r"[^a-z0-9]", "", b.text.lower()) or "error code" in b.text.lower()]
    if not d:
        return None
    rec = [b for b in frame.text if re.match(r"^rec\w{2,6}t$", b.text.strip().lower())]
    return Disconnect(rec[0] if rec else None, " | ".join(b.text for b in d))
