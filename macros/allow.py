"""What a macro may press: an allow list, checked in ``inputs.Inputs`` for every key
and click. Anything not listed is refused, whatever the game code asks for."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Allow:
    keys: frozenset              # key names (inputs.KEY) it may tap or hold; E is never one of them
    prompts: frozenset           # prompts it may press E on (Inputs.press_prompt)
    clicks: frozenset            # things it may click (the ``what`` of a click)
    masked: frozenset = frozenset()   # ...of those, the ones that lie inside a no-click area
    scroll: bool = False         # may it turn the scroll wheel
