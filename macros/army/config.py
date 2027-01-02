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
    "steady_s": 0.25,                         # LIVE: a prompt fades out while the next one is already the one E is for:
                                              # "Buy!" must stay this long, or E rolls (an Atlas Walker and a Medevac, gone)
    "press_s": 0.08,                          # how long E is held
    # ---------------------------------------------------------------- a roll
    "prompt_wait_s": 3.0,                     # no "Roll!" for this long: lost
    "roll_tries": 3,                          # presses while the prompt stays
    "switch_s": 1.2,                          # after Roblox comes to the front: its own screen shows by then
    "quiet_s": 2.6,                           # after E nothing can be read this soon
    "reveal_max_s": 9.0,                      # no names by then: something is wrong
    "names_wait_s": 1.2,                      # from the first name: time for all three
    "told_s": 7.0,                            # the "You rolled a ...!" message is gone by then
    "peek_pts": 225,                          # LIVE: a Titan's name is behind FIGHT or the game's green line: from lower down it is lower.
                                              # 125 put it right behind the line (8 Titans rolled past in 150 rolls); over 250 the army is in the way
    "peek_back": 100,                         # the second try, this much back
    "peek_wait_s": 0.35,
    # -------------------------------------------------------------- walking
    "me": [0.50, 0.53],                       # LIVE: the character on the screen
    "tol_x": 0.035,                           # a name this close to straight ahead
    "side_walk_s": 0.5,                       # LIVE: with the name hidden, a "Buy!" sooner than this is the middle stand's
    "walk_max_s": 4.0,                        # to a stand
    "blocked_s": 0.4,                         # walking, but the button stays where it is on the screen: something is in the way
    "level_y": 0.68,                          # LIVE: "Roll Troops" this low: level with the stands, forward goes past them
    "round_s": 0.3,                           # LIVE: sideways this long gets it past the button
    "round_more_s": 1.5,                      # more time for the walk after each of the first two times round the button
    "home_max_s": 14.0,                       # back to the button
    "button_at": [0.56, 0.47],                # LIVE: "Roll Troops" from beside the button, where the way to the stands is free
    "stand_at": [0.50, 0.53],                 # where "Roll!" shows from beside the button. From behind it the stands are further
    "stand_ok": [0.42, 0.45, 0.60, 0.64],     # away, and the names small, high up or not drawn (live: 15 of 20 rolls unread).
                                              # Anywhere in this box (x0, y0, x1, y1) all names were in view (live)
    "stand_max_s": 6.0,
    "near_boards_y": 0.29,                    # LIVE: the boards this high up: level with the stands (from Roll 0.31 to 0.36)
    "passed_y": 0.60,                         # LIVE: with its words this low it is beside or behind (nearly all of 30 bumps were above 0.58)
    "button_w": 0.085,                        # LIVE: this far to one side of the button, it walks past it
    "x_per_s": 0.21,                          # LIVE: how fast it moves across the screen while walking sideways,
    "y_per_s": 0.15,                          # LIVE: ...and up or down while walking to or from it
    "confirm_s": 2.0,                         # a purchase shows within this
    # --------------------------------------------------------------- camera
    "drag_per_x": 2750,                       # LIVE: drag points (standard ones, see turning.py) that move the view by one screen width
    "turn_pts": 330,                          # one step of looking round (a full turn is 3600)
    "slope_tol": 0.015,                       # the outer boards this level: seen straight on, the names stand apart
    "slope_per_pt": 0.00034,                  # (live) how much one point of drag tilts their line
    "zoom_in_s": 1.5,                         # at startup and after a pause: hold I until the game stops,
    "zoom_out": [0.1] * 10 + [0.05],          # then O in these steps. After 11 of 0.1 all names showed, after 12 none (live)
    "tilt_up": 555,                           # LIVE: drag points up from looking straight down. All names show, over the army's heads
                                              # (from 700 up the soldiers behind stand in the way; --tilt-test shows each step)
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
