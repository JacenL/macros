"""The macros the app offers. To add one: a package with a ``bot.py`` (a
``runner.BaseBot``), an entry here, its block in ``settings.DEFAULTS["macros"]``, and
its parts of the pages (``data-for="<key>"`` in ``app/web``)."""
from __future__ import annotations

from dataclasses import dataclass

from .allow import Allow


@dataclass(frozen=True)
class Macro:
    key: str                     # settings, data folder, pages
    name: str                    # shown in the app
    game: str                    # the Roblox game's name
    place_id: int
    module: str                  # its bot: python -m <module>, or --bot <key> in the packaged app;
                                 # empty: not built yet, the app says so and never starts it
    modes: dict                  # start mode -> (flags, what the timeline says)
    allow: Allow                 # every key, prompt and click it may use
    link_names: tuple            # environment names of its private server link
    link_words: tuple            # ...or any *LINK* name with one of these
    hands_off: tuple = ()        # modes that press nothing at all

    @property
    def ready(self) -> bool:
        return bool(self.module)


MACROS: dict[str, Macro] = {m.key: m for m in (
    Macro("sandwicher", "Sandwicher", "My Giant Sandwich", 139546619723000, "macros.sandwich.bot",
          {"normal": ((), "Started"),
           "once": (("--once",), "Started a test run (one of each food)"),
           "dry": (("--dry-run", "--pulls", "30"), "Started a lever test (nothing is bought)")},
          Allow(keys=frozenset({"w", "a", "s", "d", "left", "right", "i", "period"}),
                prompts=frozenset({"Pull Lever", "Buy Food", "Insert"}),
                clicks=frozenset({"Home button", "floor button", "start part", "Trash",
                                  "purchase window X", "Reconnect"}),
                masked={"Trash": (0.42, 0.90, 0.58, 1.00)}),
          ("SANDWICHER_SERVER_LINK", "ROBLOX_SERVER_LINK"), ("SANDWICH",)),
    Macro("platooner", "Platooner", "Build an Army!", 85665362410523, "macros.army.bot",
          {"normal": ((), "Started"),
           "once": (("--rolls", "1"), "Started a test run (one roll)"),
           "dry": (("--dry-run",), "Started watching (it presses nothing)")},
          Allow(keys=frozenset({"w", "a", "s", "d", "i", "o"}),       # walking, and the camera's zoom
                prompts=frozenset({"Roll!", "Buy!"}),
                # (the event window opens by itself when an event starts: free, and closed, never played)
                # "Skip troop?" is the game's own free question before rolling past a rare one
                clicks=frozenset({"purchase window X", "No to Skip troop?", "event window X"}),
                jump=True),                                          # onto a stand (the owner's OK, 2027-01-01)
          ("PLATOONER_SERVER_LINK", "BUILD_AN_ARMY_SERVER_LINK"),
          ("PLATOON", "ARMY"), hands_off=("dry",)),
)}
