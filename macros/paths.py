"""Where things live: the code, and each macro's data.

``HOME`` is the app's data folder: $MACROS_HOME, else ~/Library/Application
Support/Macros for the packaged app, else ``runtime/`` in the project (running
from source). It holds settings.json and one folder per macro (state.json, logs/,
debug/, config.json).
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import sys

log = logging.getLogger("app")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_NAME = "Macros"          # the data folder
TITLE = "Sandwicher"         # what the app calls itself (phase 2 renames it)
FROZEN = bool(getattr(sys, "frozen", False))     # running inside the packaged app
_SUPPORT = os.path.join(os.path.expanduser("~/Library/Application Support"))


def _home() -> str:
    d = os.environ.get("MACROS_HOME")
    if d:
        return os.path.abspath(os.path.expanduser(d))
    return os.path.join(_SUPPORT, APP_NAME) if FROZEN else os.path.join(ROOT, "runtime")


HOME = _home()


def macro_dir(key: str) -> str:
    return os.path.join(HOME, key)


def legacy_dir() -> str:
    """Where Sandwicher 1.x kept its data (the packaged app; from source: the project folder)."""
    return os.path.join(_SUPPORT, "Sandwicher") if FROZEN else ROOT


def bring_over(old: str | None = None, home: str | None = None) -> list[str]:
    """First launch: copy Sandwicher 1.x's settings, timers and learned routes to the
    new place. Copies only -- the old folder is left exactly as it is -- and never
    over anything already here. Returns what was copied."""
    home = home or HOME
    if old is None:
        if os.environ.get("MACROS_HOME"):
            return []                                # a scratch folder starts empty
        old = legacy_dir()
    done = []
    pairs = (("settings.json", "settings.json"),
             ("state.json", os.path.join("sandwicher", "state.json")),
             ("config.json", os.path.join("sandwicher", "config.json")))
    if os.path.abspath(old) != ROOT:                 # (the project's own .env is read where it is)
        pairs += ((".env", ".env"),)
    if os.path.exists(os.path.join(home, "settings.json")) or os.path.exists(os.path.join(home, "sandwicher")):
        return []                                    # not the first launch
    for src, dst in pairs:
        s, d = os.path.join(old, src), os.path.join(home, dst)
        if os.path.exists(d) or not os.path.exists(s):
            continue
        try:
            if src != ".env":
                with open(s) as f:
                    json.load(f)                     # a damaged file is not brought along
            os.makedirs(os.path.dirname(d), exist_ok=True)
            tmp = d + ".tmp"
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)   # it can hold an API key
            with open(s, "rb") as a, os.fdopen(fd, "wb") as b:
                shutil.copyfileobj(a, b)
            os.replace(tmp, d)
            done.append(src)
        except FileNotFoundError:
            continue
        except (OSError, ValueError) as e:
            log.warning("could not bring over %s: %s", src, type(e).__name__)
    return done
