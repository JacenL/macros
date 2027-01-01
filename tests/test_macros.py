"""The shared part: bringing Sandwicher 1.x's data over, each macro's own server
link, one macro at a time, and the chosen macro in the controller."""
import json
import os
import stat

from macros import paths, runner
from macros import settings as S
from macros.registry import MACROS

LINK = "https://www.roblox.com/share?code=0123456789abcdef0123456789abcdef&type=Server"


def _tree(d):
    return {os.path.relpath(os.path.join(r, f), d): open(os.path.join(r, f), "rb").read()
            for r, _, fs in os.walk(d) for f in fs}


def test_old_data_is_copied_once_and_left_alone(tmp_path):
    old, home = tmp_path / "old", tmp_path / "home"
    old.mkdir()
    (old / "settings.json").write_text(json.dumps({"server_link": LINK, "collect_below": 0.0, "countdown_s": 5,
                                                   "rescue": {"enabled": False, "api_key": "sk-ant-x"}}))
    (old / "state.json").write_text(json.dumps({"learned": {"routes": {"pan": {"1": {}}}}}))
    (old / ".env").write_text("ANTHROPIC_API_KEY=x\n")
    before = _tree(old)
    assert paths.bring_over(str(old), str(home)) == ["settings.json", "state.json", ".env"]
    assert stat.S_IMODE(os.stat(home / ".env").st_mode) == 0o600
    assert _tree(old) == before                                       # the old folder is untouched
    st = S.load(str(home / "settings.json"))
    assert st["macros"]["sandwicher"] == {"server_link": LINK, "collect_below": 0.0}
    assert st["countdown_s"] == 5 and st["rescue"]["api_key"] == "sk-ant-x"
    assert stat.S_IMODE(os.stat(home / "settings.json").st_mode) == 0o600
    assert (home / "sandwicher" / "state.json").read_bytes() == before["state.json"]
    # later changes here are never written over, nor by a newer old file
    (home / "sandwicher" / "state.json").write_text("{}")
    assert paths.bring_over(str(old), str(home)) == []
    assert (home / "sandwicher" / "state.json").read_text() == "{}"


def test_nothing_in_the_new_place_is_written_over(tmp_path):
    old, home = tmp_path / "old", tmp_path / "home"
    old.mkdir()
    home.mkdir()
    (old / "settings.json").write_text("{}")
    assert paths.bring_over(str(old), str(home)) == ["settings.json"]
    assert sorted(os.listdir(home)) == ["settings.json"]              # nothing left over for missing files
    (home / "settings.json").unlink()
    (home / ".env").write_text("mine")
    (old / ".env").write_text("old")
    assert ".env" not in paths.bring_over(str(old), str(home))
    assert (home / ".env").read_text() == "mine"


def test_a_damaged_old_file_is_not_brought_over(tmp_path):
    old, home = tmp_path / "old", tmp_path / "home"
    old.mkdir()
    (old / "settings.json").write_text("{broken")
    (old / "state.json").write_text("{}")
    assert paths.bring_over(str(old), str(home)) == ["state.json"]


def test_saved_settings_survive_a_round_trip(tmp_path):
    p = str(tmp_path / "s.json")
    S.save({"server_link": LINK}, p)                                  # the old shape
    assert S.save(S.load(p), p)["macros"]["sandwicher"]["server_link"] == LINK
    st = S.load(p)
    st["macros"]["sandwicher"]["server_link"] = ""                    # removed: it stays removed
    assert S.save(st, p)["macros"]["sandwicher"]["server_link"] == ""


def test_a_macro_never_gets_another_games_link():
    link = S._env_link
    assert link({"ROBLOX_SERVER_LINK": LINK}, "sandwicher") == LINK   # the old name still works
    assert link({"MY_GIANT_SANDWICH_LINK": LINK}, "sandwicher") == LINK
    assert link({"PLATOONER_SERVER_LINK": LINK}, "sandwicher") == ""
    assert link({"SANDWICH_LINK": "not a link"}, "sandwicher") == ""


def test_only_one_macro_runs_at_a_time(tmp_path, monkeypatch):
    assert runner._lock_path().endswith("macros-bot.lock")
    monkeypatch.setattr(runner, "_lock_path", lambda: str(tmp_path / "lock"))
    first = runner.only_one()
    assert first is not None and runner.only_one() is None
    first.close()
    again = runner.only_one()
    assert again is not None
    again.close()


def test_the_lock_is_the_same_whatever_tmpdir_says(monkeypatch):
    p = runner._lock_path()
    monkeypatch.setenv("TMPDIR", "/tmp/elsewhere")
    assert runner._lock_path() == p


def test_every_macro_has_a_bot_and_settings():
    import importlib
    for key, m in MACROS.items():
        if m.ready:
            assert callable(importlib.import_module(m.module).main)
        else:                                                         # nothing to run, nothing allowed
            assert not (m.allow.keys or m.allow.prompts or m.allow.clicks)
        assert "server_link" in S.DEFAULTS["macros"][key] and "normal" in m.modes


def test_claude_help_has_one_daily_cap_for_all_macros(tmp_path, monkeypatch):
    import math

    from macros.sandwich.rescue import Rescue
    from macros.sandwich.scheduler import Scheduler
    from macros.spend import Spend
    monkeypatch.setattr(paths, "HOME", str(tmp_path))
    r = Rescue(None, Scheduler(str(tmp_path / "a.json")), 1.0)
    r.client = object()
    assert r.available
    Spend().add(0.6)
    assert r.available and r.spent_today() == 0.6
    Spend().add(0.5)                                                  # another macro's help
    assert not r.available
    (tmp_path / "spend.json").write_text("{broken")                   # unreadable: no help, not free help
    assert Spend().today() == math.inf and not r.available
    (tmp_path / "spend.json").unlink()
    assert r.available
    r.sched.add_spend(1.0)                                            # spent today by the 1.x app
    assert not r.available
