"""The app's settings (``settings.json`` in the data folder): shared ones, and one
block per macro under ``macros``.

Written by the app's Settings page, read by the app and the bot. Pure Python
(no AppKit), and always valid: unknown keys are dropped, bad values fall back
to the defaults. The file is private (mode 600): it can hold a Claude API key.
"""
from __future__ import annotations

import copy
import json
import os

from . import keys
from .paths import HOME as DATA, ROOT
from .registry import MACROS

DEFAULTS: dict = {
    "onboarded": False,
    "hotkeys": copy.deepcopy(keys.DEFAULT),
    "countdown_s": 3,                 # hands-off countdown before starting / resuming
    "auto_pause": True,               # touching the keyboard or trackpad pauses the bot
    "overlay": {"enabled": True, "collapsed": False, "x": None, "y": None},
    "notifications": True,            # Mac notifications when the bot stops or needs help
    "sounds": True,
    "rescue": {"enabled": False, "api_key": ""},
    "auto_restart": True,             # restart the bot if it ever quits unexpectedly
    "verbose": False,
    "theme": "ocean",                # the colour of the window's glass (THEMES)
    "look": "auto",                   # auto (as the Mac), light or dark
    "macro": "sandwicher",            # the one chosen in the sidebar
    "macros": {                       # each macro's own; server_link: a private server's share link
        "sandwicher": {"server_link": "",
                       "collect_below": 1e15},      # walk to the Collect pad only below this balance (1 Qa)
        "platooner": {"server_link": ""},
    },
}

THEMES = ("ocean", "beach", "blossom", "forest", "midnight", "graphite", "kanji", "samurai",
          "crane", "koi", "fuji", "china", "korea", "sashiko", "frieren", "overlook")   # drawn in app/web/themes.css
COLLECT_CHOICES = (0.0, 1e12, 1e15, 1e18, 1e300)   # never, 1 T, 1 Qa, 1 Qi, always (JSON has no inf)


def path() -> str:
    return os.path.join(DATA, "settings.json")


def _valid_hotkey(v) -> bool:
    return (isinstance(v, dict) and isinstance(v.get("code"), int) and isinstance(v.get("mods"), list)
            and all(m in keys.FLAG for m in v["mods"]) and keys.combo_problem(v["code"], v["mods"]) is None)


def clean(d: dict) -> dict:
    """Defaults merged with the valid parts of ``d``."""
    out = copy.deepcopy(DEFAULTS)
    if not isinstance(d, dict):
        return out
    for k in ("onboarded", "auto_pause", "notifications", "sounds", "auto_restart", "verbose"):
        if isinstance(d.get(k), bool):
            out[k] = d[k]
    if isinstance(d.get("countdown_s"), (int, float)) and not isinstance(d.get("countdown_s"), bool):
        out["countdown_s"] = int(max(0, min(10, d["countdown_s"])))
    if d.get("theme") in THEMES:
        out["theme"] = d["theme"]
    if d.get("look") in ("auto", "light", "dark"):
        out["look"] = d["look"]
    if d.get("macro") in MACROS:
        out["macro"] = d["macro"]
    per = d.get("macros") if isinstance(d.get("macros"), dict) else {}
    # Sandwicher 1.x kept its own two at the top level
    old = {k: d[k] for k in ("server_link", "collect_below") if k in d}
    for key, dst in out["macros"].items():
        src = per.get(key) if isinstance(per.get(key), dict) else {}
        if key == "sandwicher":
            src = {**old, **src}
        if isinstance(src.get("server_link"), str):
            dst["server_link"] = src["server_link"].strip()[:500]
        cb = src.get("collect_below")
        if "collect_below" in dst and isinstance(cb, (int, float)) and not isinstance(cb, bool) and cb >= 0:
            dst["collect_below"] = float(cb)
    hk = d.get("hotkeys")
    if isinstance(hk, dict):
        for slot in ("toggle", "stop"):
            if _valid_hotkey(hk.get(slot)):
                out["hotkeys"][slot] = {"code": hk[slot]["code"],
                                        "mods": [m for m in keys.MOD_ORDER if m in hk[slot]["mods"]]}
        if keys.same(out["hotkeys"]["toggle"], out["hotkeys"]["stop"]):
            out["hotkeys"] = copy.deepcopy(keys.DEFAULT)
    ov = d.get("overlay")
    if isinstance(ov, dict):
        for k in ("enabled", "collapsed"):
            if isinstance(ov.get(k), bool):
                out["overlay"][k] = ov[k]
        for k in ("x", "y"):
            if isinstance(ov.get(k), (int, float)) and not isinstance(ov.get(k), bool):
                out["overlay"][k] = float(ov[k])
    rs = d.get("rescue")
    if isinstance(rs, dict):
        if isinstance(rs.get("enabled"), bool):
            out["rescue"]["enabled"] = rs["enabled"]
        if isinstance(rs.get("api_key"), str):
            out["rescue"]["api_key"] = rs["api_key"].strip()[:300]
    return out


def load(p: str | None = None) -> dict:
    try:
        with open(p or path()) as f:
            return clean(json.load(f))
    except (OSError, ValueError):
        return copy.deepcopy(DEFAULTS)


def save(d: dict, p: str | None = None) -> dict:
    d = clean(d)
    p = p or path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(d, f, indent=1)
    os.chmod(tmp, 0o600)
    os.replace(tmp, p)
    return d


def public(d: dict) -> dict:
    """The settings as shown in the app: never the API key itself."""
    out = copy.deepcopy(d)
    out["rescue"] = {"enabled": d["rescue"]["enabled"], "has_key": bool(d["rescue"]["api_key"])}
    return out


# ------------------------------------------------- secrets and links, never logged
def _env_link(env, macro: str) -> str:
    """A macro's server link among environment-style names: its own names first, then
    any name that mentions both the game and a link (PLATOONER_SERVER_LINK,
    SANDWICH_LINK, ...). One macro never gets another's."""
    m = MACROS[macro]
    for k in m.link_names:
        if env.get(k):
            return env[k]
    for k in sorted(env):
        u = k.upper()
        if "LINK" in u and any(w in u for w in m.link_words) and "roblox.com" in str(env[k]):
            return env[k]
    return ""


def _env_file(p: str) -> dict[str, str]:
    env: dict[str, str] = {}
    try:
        with open(p) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    env[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    return env


def load_env(macro: str) -> dict[str, str]:
    """{ROBLOX_SERVER_LINK, ANTHROPIC_API_KEY} for one macro, without exporting them:
    from .env (in the data folder, or the project when running from source), then the
    app's settings, then the process environment."""
    st = load()
    out = {}
    files = {**_env_file(os.path.join(ROOT, ".env")), **_env_file(os.path.join(DATA, ".env"))}
    link = _env_link(os.environ, macro) or st["macros"][macro]["server_link"] or _env_link(files, macro)
    key = os.environ.get("ANTHROPIC_API_KEY") or st["rescue"]["api_key"] or files.get("ANTHROPIC_API_KEY")
    if link:
        out["ROBLOX_SERVER_LINK"] = link
    if key:
        out["ANTHROPIC_API_KEY"] = key
    return out
