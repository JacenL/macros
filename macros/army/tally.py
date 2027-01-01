"""What Platooner has done so far: counts and the latest finds, in ``state.json``."""
from __future__ import annotations

import json
import os
import time

from .reading import TROOPS

KEEP = 60


class Tally:
    def __init__(self, path: str):
        self.path = path
        self.stats = {"rolls": 0, "bought": {k: 0 for k in TROOPS}, "versions": {k: {} for k in TROOPS}, "unread": 0, "missed": 0}
        self.finds: list[dict] = []            # newest last: {t, troop, version}
        self.last: list[dict] = []             # the last roll, left to right: {name, want (a TROOPS key or "")}
        self.on_save = None                    # the app's live status
        self.load()

    def load(self) -> None:
        try:
            with open(self.path) as f:
                d = json.load(f)
        except (OSError, ValueError):
            return
        if not isinstance(d, dict):
            return
        st = d.get("stats") if isinstance(d.get("stats"), dict) else {}
        for k in ("rolls", "unread", "missed"):
            if isinstance(st.get(k), int):
                self.stats[k] = st[k]
        for k, v in (st.get("bought") or {}).items():
            if k in TROOPS and isinstance(v, int):
                self.stats["bought"][k] = v
        for k, by in (st.get("versions") or {}).items():
            if k in TROOPS and isinstance(by, dict):
                self.stats["versions"][k] = {str(v): n for v, n in by.items() if isinstance(n, int)}
        self.finds = [f for f in d.get("finds") or [] if isinstance(f, dict) and f.get("troop") in TROOPS][-KEEP:]

    def save(self) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w") as f:
            json.dump({"stats": self.stats, "finds": self.finds, "saved_at": time.time()}, f, indent=1)
        os.replace(tmp, self.path)
        if self.on_save is not None:
            self.on_save()

    def count(self, key: str) -> None:
        self.stats[key] = self.stats.get(key, 0) + 1

    def bought(self, troop: str, version: str) -> None:
        self.stats["bought"][troop] += 1
        if version:
            by = self.stats["versions"][troop]
            by[version] = by.get(version, 0) + 1
        self.finds = (self.finds + [{"t": time.time(), "troop": troop, "version": version}])[-KEEP:]
        self.save()

    def status_fields(self) -> dict:
        """For ``status.Status``."""
        return {"stats": json.loads(json.dumps(self.stats)), "finds": self.finds[-20:], "last": list(self.last)}
