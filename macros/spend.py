"""What Claude help cost today, for all macros together: they share one daily cap.
``spend.json`` in the app's data folder holds {day: dollars}."""
from __future__ import annotations

import json
import logging
import math
import os
from datetime import date

from . import paths

log = logging.getLogger("bot.rescue")


class Spend:
    def __init__(self, path: str | None = None):
        self.path = path or os.path.join(paths.HOME, "spend.json")

    def today(self) -> float:
        """Dollars spent today. A file that cannot be read counts as the cap being
        reached: better no help than help without a limit."""
        try:
            with open(self.path) as f:
                v = json.load(f).get(date.today().isoformat(), 0.0)
            v = float(v)
            return v if math.isfinite(v) and v >= 0 else math.inf
        except FileNotFoundError:
            return 0.0
        except (OSError, ValueError, TypeError, AttributeError):
            log.warning("spend.json cannot be read: no Claude help until it is fixed or removed")
            return math.inf

    def add(self, usd: float) -> None:
        total = self.today() + usd
        if not math.isfinite(total):
            return
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w") as f:
            json.dump({date.today().isoformat(): round(total, 6)}, f)
        os.replace(tmp, self.path)
