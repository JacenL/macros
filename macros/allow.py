"""What a macro may press: an allow list, checked in ``inputs.Inputs`` for every key
and click. Anything not listed is refused, whatever the game code asks for."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Allow:
    keys: frozenset              # key names (inputs.KEY) it may tap or hold; E is never one of them
    prompts: frozenset           # prompts it may press E on (Inputs.press_prompt)
    clicks: frozenset            # things it may click (the ``what`` of a click)
    # ...of those, the ones inside a no-click area: name -> the only rectangle (normalised)
    # where that area does not count
    masked: dict = field(default_factory=dict)
    jump: bool = False           # may it jump (Space, only through Inputs.jump)
    scroll: bool = False         # may it turn the scroll wheel
