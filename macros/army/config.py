"""Platooner's tunable numbers in one place. Any of them can be overridden by a
``config.json`` in its data folder. Positions are normalised (0..1 of the screen).

Marked LIVE: a first guess from the recording (made on another computer), to be measured
in the first live session on this Mac."""
from __future__ import annotations

import copy
import json
import os

from .. import paths

DATA = paths.macro_dir("platooner")           # state.json, logs/, debug/, config.json

DEFAULTS: dict = {
    "memory_limit_mb": 1500,
    "debug_keep": 40,
    # never click in these: everything but the middle, where a purchase window's X is
    "no_click": [[0.80, 0.0, 1.0, 1.0], [0.0, 0.0, 0.20, 1.0], [0.0, 0.0, 1.0, 0.10], [0.0, 0.86, 1.0, 1.0]],
    "drag_from": [0.62, 0.72],                # open 3D view
    "press_s": 0.08,                          # how long E is held
    # ---------------------------------------------------------------- a roll
    "prompt_wait_s": 3.0,                     # no "Roll!" for this long: lost
    "roll_tries": 3,                          # presses while the prompt stays
    "quiet_s": 2.6,                           # after E nothing can be read this soon
    "reveal_max_s": 9.0,                      # no names by then: something is wrong
    "names_wait_s": 1.2,                      # from the first name: time for all three
    "peek_pts": 130,                          # tilt for a name hidden behind the game's buttons: 0.10 of the height
    "peek_wait_s": 0.35,
    # -------------------------------------------------------------- walking
    "me": [0.50, 0.53],                       # LIVE: the character on the screen
    "tol_x": 0.035,                           # a name this close to straight ahead
    "walk_max_s": 4.0,                        # to a stand
    "home_max_s": 7.0,                        # back to the button
    "blind_s": 1.2,                           # keep walking this long without seeing the name
    "button_at": [0.475, 0.505],              # where "Roll Troops" is from the Roll spot (x measured 2026-12-31: 0.45-0.48)
    "aside_x": 0.06,                          # further off than this and it stands too far to the side
    "x_per_s": 0.75,                          # LIVE: how fast it moves across the screen while walking sideways,
    "y_per_s": 0.50,                          # LIVE: ...and up or down while walking to or from it
    "confirm_s": 2.0,                         # a purchase shows within this
    # --------------------------------------------------------------- camera
    "drag_per_x": 1100,                       # LIVE: drag points that move the view by one screen width
    "turn_pts": 460,                          # one step of looking round (a full turn is ~4600)
    "square_tol": 0.04,
    "span": [0.295, 0.25],                    # LIVE: the outer boards this far apart (0.32 by hand, 2026-12-31): zoom out above, in below
    "span_ok": [0.23, 0.345],                 # outside this it doesn't start: names cover each other, or don't fit
    "zoom_tap_s": 0.06,                       # LIVE: one tap of O or I
    "zoom_taps": 20,
    "board_y": 0.28,                          # the boards this far down: from high up. At 0.33 the army hid the stands (live)
    "board_tol": 0.03,
    "board_far": 0.08,                        # further off than this and it doesn't start
    "y_per_pt": 0.0008,                       # (0.0007-0.0008 live) how far a point of drag moves the boards; measured again each time
    # ---------------------------------------------------------------- limits
    "max_unread": 10,                         # rolls in a row
    "max_failed_buys": 3,                     # in a row
    "max_lost": 3,                            # in a row
    "max_purchase_windows": 2,                # in one run
}


def load(path: str | None = None) -> dict:
    cfg = copy.deepcopy(DEFAULTS)
    try:
        with open(path or os.path.join(DATA, "config.json")) as f:
            over = json.load(f)
    except (OSError, ValueError):
        return cfg
    cfg.update({k: v for k, v in over.items() if k in cfg} if isinstance(over, dict) else {})
    return cfg
