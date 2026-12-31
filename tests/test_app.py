"""The Sandwicher app without windows: hotkeys, settings, the status pipe, the
bot's life cycle in the controller, and the input monitor ignoring app hotkeys."""
import dataclasses
import json
import os
import re
import stat

import pytest
import Quartz

from macros import keys, status
from macros import settings as S
from macros.inputs import Controller as Ctl, InputMonitor, Inputs
from macros.registry import MACROS

ALLOW = MACROS["sandwicher"].allow


# ------------------------------------------------------------------ hotkeys
def test_hotkey_rules():
    assert keys.combo_problem(35, ["ctrl", "alt"]) is None            # default ⌃⌥P
    assert keys.combo_problem(97, []) is None                         # F6 alone
    assert keys.combo_problem(11, []) is not None                     # plain B fires while typing
    assert keys.combo_problem(13, ["shift"]) is not None              # W is a game key
    assert keys.combo_problem(53, ["ctrl"]) is not None               # Esc cancels recording
    assert keys.combo_problem(59, ["ctrl"]) is not None               # a modifier alone
    assert keys.combo_problem(12, ["cmd"]) is not None                # ⌘Q
    assert keys.combo_name(35, ["alt", "ctrl"]) == "⌃⌥P"
    assert keys.from_js("KeyP", ["alt", "ctrl"]) == (35, ["ctrl", "alt"])
    assert keys.from_js("F6", []) == (97, [])
    assert keys.from_js("NumpadEnter", []) is None
    assert keys.flags_of(["ctrl", "alt"]) == Quartz.kCGEventFlagMaskControl | Quartz.kCGEventFlagMaskAlternate


# ----------------------------------------------------------------- settings
def test_settings_clean_and_private(tmp_path):
    p = str(tmp_path / "settings.json")
    st = S.clean({"countdown_s": 99, "auto_pause": "yes", "junk": 1, "collect_below": -5,
                  "hotkeys": {"toggle": {"code": 11, "mods": []}, "stop": {"code": 12, "mods": ["ctrl", "alt"]}},
                  "rescue": {"enabled": True, "api_key": " sk-ant-x "}})
    assert st["countdown_s"] == 10 and st["auto_pause"] is True and "junk" not in st
    assert st["macros"]["sandwicher"]["collect_below"] == 1e15
    assert st["hotkeys"]["toggle"] == keys.DEFAULT["toggle"]          # plain B refused
    assert st["rescue"]["api_key"] == "sk-ant-x"
    S.save(st, p)
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o600                  # it can hold an API key
    assert S.load(p)["rescue"]["api_key"] == "sk-ant-x"
    pub = S.public(st)
    assert pub["rescue"] == {"enabled": True, "has_key": True} and "sk-ant" not in json.dumps(pub)


def test_settings_same_hotkey_twice_resets():
    hk = {"code": 35, "mods": ["ctrl", "alt"]}
    assert S.clean({"hotkeys": {"toggle": hk, "stop": hk}})["hotkeys"] == keys.DEFAULT


def test_settings_json_safe():
    for v in S.COLLECT_CHOICES:
        got = S.clean({"macros": {"sandwicher": {"collect_below": v}}})
        assert got["macros"]["sandwicher"]["collect_below"] == v
        json.dumps(got, allow_nan=False)


# ------------------------------------------------------------------- status
def test_status_pipe_lines(tmp_path):
    from macros.sandwich.scheduler import Scheduler
    r, w = os.pipe()
    st = status.Status(fd=w)
    sched = Scheduler(str(tmp_path / "s.json"))
    st.bind(sched)
    sched.set_machine("pan", 2, 12345.0)                 # a save sends a snapshot
    st.activity("Taking Raspberry to Pan 3", target=("pan", 2))
    st.event("delivered", food="raspberry", machine="pan", k=2, ready_at=float("inf"))
    import time
    deadline = time.time() + 3
    buf = b""
    while buf.count(b"\n") < 4 and time.time() < deadline:
        buf += os.read(r, 65536)
    lines = [json.loads(x) for x in buf.decode().splitlines()]
    snaps = [x for x in lines if "event" not in x]
    assert any(x["slots"]["pan"][2] == 12345.0 for x in snaps)
    assert snaps[-1]["activity"] == "Taking Raspberry to Pan 3" and snaps[-1]["target"] == {"machine": "pan", "k": 2}
    ev = [x for x in lines if x.get("event") == "delivered"][0]
    assert ev["ready_at"] is None                          # never Infinity (JSON for the page)


def test_status_is_a_no_op_without_the_app(monkeypatch):
    monkeypatch.delenv("MACROS_STATUS_FD", raising=False)
    st = status.Status()
    assert not st.enabled
    st.activity("x")
    st.event("y")


# ------------------------------------------------------------ input monitor
def _key(code, flags):
    ev = Quartz.CGEventCreateKeyboardEvent(None, code, True)
    Quartz.CGEventSetFlags(ev, flags)
    return ev


def test_monitor_ignores_the_apps_hotkeys():
    ctl = Ctl()
    inp = Inputs(ctl, (1512.0, 982.0), [], allow=ALLOW, dry=True)
    inp.last_post = 0.0
    ctrl_alt = keys.flags_of(["ctrl", "alt"])
    mon = InputMonitor(ctl, inp, own_hotkeys=False, ignore=[(35, ctrl_alt), (12, ctrl_alt)])
    mon._cb(None, Quartz.kCGEventKeyDown, _key(35, ctrl_alt), None)
    mon._cb(None, Quartz.kCGEventKeyDown, _key(12, ctrl_alt | 0x100), None)     # (device bits don't matter)
    assert not ctl.paused.is_set() and not ctl.stopped.is_set()
    mon._cb(None, Quartz.kCGEventKeyDown, _key(0, 0), None)                       # a real 'A'
    assert ctl.paused.is_set() and not ctl.stopped.is_set()


def test_keys_and_clicks_pause_even_right_after_the_bots_own_input():
    import time
    for etype, pauses in ((Quartz.kCGEventKeyDown, True), (Quartz.kCGEventLeftMouseDown, True),
                          (Quartz.kCGEventMouseMoved, False)):            # (a move can be an echo)
        ctl = Ctl()
        inp = Inputs(ctl, (1512.0, 982.0), [], allow=ALLOW, dry=True)
        inp.last_post = time.time() + 1
        ev = _key(0, 0) if etype == Quartz.kCGEventKeyDown else \
            Quartz.CGEventCreateMouseEvent(None, etype, (5, 5), Quartz.kCGMouseButtonLeft)
        InputMonitor(ctl, inp)._cb(None, etype, ev, None)
        assert ctl.paused.is_set() is pauses


def test_monitor_own_hotkeys_still_work_from_a_terminal():
    ctl = Ctl()
    inp = Inputs(ctl, (1512.0, 982.0), [], allow=ALLOW, dry=True)
    mon = InputMonitor(ctl, inp)
    mon._cb(None, Quartz.kCGEventKeyDown, _key(12, keys.flags_of(["ctrl", "alt"])), None)
    assert ctl.stopped.is_set()


# --------------------------------------------------------------- controller
class FakeProc:
    def __init__(self, on_log, on_status, on_exit):
        self.on_log, self.on_status, self.on_exit = on_log, on_status, on_exit
        self.running = False
        self.started, self.sent, self.stopped = [], [], 0

    def start(self, macro, flags):
        assert macro == "sandwicher"
        self.running = True
        self.started.append(flags)
        return True

    def send(self, c):
        self.sent.append(c)

    def stop(self, grace_s=12):
        self.stopped += 1

    def kill_now(self):
        pass

    @property
    def pid(self):
        return 4242 if self.running else None


class FakeUI:
    def __init__(self):
        self.sent, self.toasts, self.overlay, self.notes, self.roblox = [], [], [], [], 0

    def send(self, kind, data, overlay=True):
        self.sent.append(kind)

    def macro_changed(self):
        self.sent.append("init")

    def toast(self, text, kind="info"):
        self.toasts.append((text, kind))

    def play(self, name):
        pass

    def dock_badge(self, t):
        pass

    def activate_roblox(self):
        self.roblox += 1

    def set_overlay(self, v):
        self.overlay.append(v)

    def release_keys(self):
        self.released = getattr(self, "released", 0) + 1

    def mac_notify(self, title, text):
        self.notes.append(text)


@pytest.fixture
def ctl(tmp_path, monkeypatch):
    from macros.app import controller as C
    monkeypatch.setattr(C, "macro_dir", lambda key: str(tmp_path))
    monkeypatch.setattr(S, "DATA", str(tmp_path))
    monkeypatch.setattr(C.perms, "status", lambda: {"screen": True, "accessibility": True, "input": True})
    monkeypatch.setattr(C.roblox, "is_running", lambda: True)
    monkeypatch.setattr(C.roblox, "window_info", lambda: {"running": True, "front": False, "fullscreen": True})
    monkeypatch.setattr(C.sysmon, "mac_is_short_of_memory", lambda: None)
    clock = {"t": 1000.0}
    c = C.Controller(FakeUI(), proc_factory=FakeProc, clock=lambda: clock["t"])
    c._clock = clock
    return c


def _advance(c, s):
    c._clock["t"] += s
    c.tick()


def test_start_counts_down_then_launches(ctl):
    ctl.start()
    assert ctl.phase == "countdown" and ctl.ui.roblox == 1 and not ctl.proc.started
    _advance(ctl, 3.1)
    assert ctl.phase == "starting" and ctl.proc.started[0][-1] == "--no-rescue"
    assert True in ctl.ui.overlay
    ctl.proc.on_status({"state": "running", "stats": {"delivered": {"kiwi": 7}, "pulls": 40}})
    ctl.tick()
    assert ctl.phase == "running" and ctl.session["stats0"] == {"delivered": {"kiwi": 7}, "pulls": 40}


def test_pause_resume_and_stop(ctl):
    ctl.settings["countdown_s"] = 0
    ctl.start()
    ctl.proc.on_status({"state": "running"})
    ctl.tick()
    ctl.toggle()                                   # the hotkey while running: pause
    assert ctl.proc.sent == ["p"]
    ctl.proc.on_status({"state": "paused", "pause_reason": "you used the mouse or keyboard"})
    ctl.tick()
    assert ctl.phase == "paused"
    ctl.toggle()                                   # resume (no countdown)
    assert ctl.proc.sent == ["p", "r"] and ctl.phase == "running"
    ctl.stop()
    assert ctl.phase == "stopping" and ctl.proc.stopped == 1
    ctl.proc.running = False
    ctl.proc.on_exit(0)
    ctl.tick()
    assert ctl.phase == "idle" and not ctl.ui.notes      # the user stopped it: no notification


def _crash(c, code=1, after=600):
    c._clock["t"] += after                      # how long it ran before quitting
    c.proc.running = False
    c.proc.on_exit(code)
    c.tick()


def test_crash_restarts_but_permission_errors_do_not(ctl):
    ctl.settings["countdown_s"] = 0
    ctl.start()
    _crash(ctl)
    assert ctl.phase == "countdown" and ctl.countdown["action"] == "restart"
    assert ctl.ui.released == 1                 # keys let go of after an unexpected exit
    _advance(ctl, 11)
    assert ctl.phase == "starting" and len(ctl.proc.started) == 2
    ctl.proc.on_status({"event": "error", "code": "screen_recording", "text": "can't see the screen"})
    ctl.proc.running = False
    ctl.proc.on_exit(2)
    ctl.tick()
    assert ctl.phase == "idle" and ctl.exit_info["error"] == "screen_recording"


def test_hotkeys_and_recording(ctl):
    ctl.settings["countdown_s"] = 0
    ca = keys.flags_of(["ctrl", "alt"])
    ctl.recording = True
    ctl.inbox.put(("key", 35, ca))
    ctl.tick()
    assert ctl.phase == "idle"                     # recording a new hotkey: not an action
    ctl.recording = False
    ctl.inbox.put(("key", 35, ca))
    ctl.tick()
    assert ctl.phase == "starting"
    ctl.inbox.put(("key", 12, ca))
    ctl.tick()
    assert ctl.phase == "stopping"


def test_set_hotkey_validation(ctl):
    assert ctl.set_hotkey("stop", "KeyP", ["ctrl", "alt"])            # the other hotkey already
    assert ctl.set_hotkey("toggle", "KeyW", [])                       # a game key
    assert ctl.set_hotkey("toggle", "F6", []) is None
    assert ctl.settings["hotkeys"]["toggle"] == {"code": 97, "mods": []}
    assert S.load()["hotkeys"]["toggle"]["code"] == 97


def test_settings_patch_keeps_the_api_key(ctl):
    ctl.update_settings({"rescue": {"api_key": "sk-ant-1"}})
    ctl.update_settings({"rescue": {"enabled": True}})
    assert ctl.settings["rescue"] == {"enabled": True, "api_key": "sk-ant-1"}
    ctl.update_settings({"overlay": {"enabled": False}})
    assert ctl.ui.overlay[-1] is False


def test_reset_routes_keeps_timers(ctl, tmp_path):
    st = {"slots": {"toaster": [5.0] * 5}, "learned": {"routes": {"pan": {"1": {}}}, "yaw_pts_per_x": 1800, "holding": "kiwi"}}
    (tmp_path / "state.json").write_text(json.dumps(st))
    ctl.reset("routes")
    got = json.loads((tmp_path / "state.json").read_text())
    assert "routes" not in got["learned"] and "yaw_pts_per_x" not in got["learned"]
    assert got["slots"]["toaster"] == [5.0] * 5 and got["learned"]["holding"] == "kiwi"


def test_bot_flags():
    from macros.app.botproc import bot_flags
    st = S.clean({})
    assert bot_flags(st) == ["--no-rescue"]
    st = S.clean({"auto_pause": False, "verbose": True, "rescue": {"enabled": True, "api_key": "k"}})
    assert bot_flags(st, "once") == ["--no-auto-pause", "-v", "--once"]
    assert bot_flags(S.clean({}), "dry")[-3:] == ["--dry-run", "--pulls", "30"]


def test_parse_log():
    from macros.app.controller import parse_log
    e = parse_log("2026-12-10 02:30:00 WARNING bot.input: PAUSED: you used the mouse or keyboard")
    assert e == {"t": "02:30:00", "lvl": "warning", "src": "input", "msg": "PAUSED: you used the mouse or keyboard"}
    assert parse_log("2026-12-10 02:30:00 INFO    bot.game: saved debug frame x.jpg")["lvl"] == "debug"
    assert parse_log("Traceback (most recent call last):")["lvl"] == "plain"


def test_runner_bot_job_uses_the_usual_flags():
    from macros import jobs
    name, argv, out = jobs.bot_job()
    assert name == "bot" and out == "bot" and argv[-1].startswith("--")



# ------------------------------------------------------- never a restart loop
def test_crash_restarts_back_off_and_end(ctl):
    ctl.settings["countdown_s"] = 0
    ctl.start()
    delays = []
    for _ in range(4):
        _crash(ctl, after=300)
        if ctl.phase != "countdown":
            break
        delays.append(ctl.countdown["total"])
        _advance(ctl, ctl.countdown["total"] + 1)
    assert delays == [10, 60, 300]              # slower each time...
    assert ctl.phase == "idle" and ctl.exit_info["error"] == "crash"       # ...then it stays stopped
    assert len(ctl.proc.started) == 4 and ctl.ui.notes


def test_two_quick_crashes_stop_it(ctl):
    ctl.settings["countdown_s"] = 0
    ctl.start()
    _crash(ctl, after=20)
    assert ctl.phase == "countdown"
    _advance(ctl, 11)
    _crash(ctl, after=20)
    assert ctl.phase == "idle" and "right after starting" in ctl.exit_info["text"]


def test_memory_exit_restarts_once_an_hour(ctl):
    ctl.settings["countdown_s"] = 0
    ctl.start()
    _crash(ctl, code=3, after=3000)
    assert ctl.phase == "countdown" and ctl.countdown["total"] == 15
    _advance(ctl, 16)
    _crash(ctl, code=3, after=1200)
    assert ctl.phase == "idle" and ctl.exit_info["error"] == "memory"


def test_stuck_bot_is_never_restarted(ctl):
    ctl.settings["countdown_s"] = 0
    ctl.start()
    ctl.proc.on_log("2026-12-10 18:00:00 WARNING bot.input: STOPPED: it kept repeating the same steps")
    _crash(ctl, code=4)
    assert ctl.phase == "idle" and ctl.exit_info["error"] == "stuck"
    assert "repeating" in ctl.exit_info["text"] and len(ctl.proc.started) == 1


def test_app_ends_a_bot_past_the_memory_cap(ctl):
    from macros.app import controller as C
    ctl.settings["countdown_s"] = 0
    ctl.start()
    ctl.inbox.put(("memkill", C.HARD_CAP_MB + 300))
    ctl.tick()
    assert ctl.proc.stopped == 1 and ctl.phase == "stopping"
    _crash(ctl, code=-15)                       # ended by the app: counts as memory, not a crash
    assert ctl.phase == "countdown" and ctl.countdown["total"] == 15


def test_no_start_or_restart_when_the_mac_is_short_of_memory(ctl, monkeypatch):
    from macros.app import controller as C
    monkeypatch.setattr(C.sysmon, "mac_is_short_of_memory", lambda: "only 4% of the Mac's memory is free")
    ctl.start()
    assert ctl.phase == "idle" and not ctl.proc.started and "4%" in ctl.exit_info["text"]
    monkeypatch.setattr(C.sysmon, "mac_is_short_of_memory", lambda: None)
    ctl.settings["countdown_s"] = 0
    ctl.start()
    monkeypatch.setattr(C.sysmon, "mac_is_short_of_memory", lambda: "the Mac is using 7.3 GB of swap")
    _crash(ctl)
    assert ctl.phase == "idle" and "swap" in ctl.exit_info["text"]


def test_health_reaches_the_page(ctl, monkeypatch):
    from macros.app import controller as C
    monkeypatch.setattr(C.sysmon, "footprint_mb", lambda pid=None: 312.4)
    monkeypatch.setattr(C.sysmon, "free_memory_percent", lambda: 71)
    monkeypatch.setattr(C.sysmon, "swap_used_mb", lambda: 0.0)
    ctl.settings["countdown_s"] = 0
    ctl.start()
    ctl._look(4242)
    ctl.tick()
    assert ctl.health == {"bot_mb": 310, "free_pct": 71, "swap_mb": 0}
    assert "health" in ctl.ui.sent


def test_a_flood_of_messages_never_holds_the_window(ctl):
    for i in range(5000):
        ctl.inbox.put(("log", f"2026-12-10 18:00:00 INFO    bot.game: line {i}"))
    ctl.tick()
    assert ctl.inbox.qsize() >= 4600                    # the rest waits for the next ticks (+ a health look)
    logs = [d for k, d in [(k, None) for k in ctl.ui.sent] if k == "logs"]
    assert logs


# ------------------------------------------------------------- choosing a macro
def test_switching_macros_when_nothing_runs(ctl):
    ctl.timeline.append({"t": 1, "kind": "session", "text": "Started"})
    ctl.select_macro("platooner")
    assert ctl.macro == "platooner" and "init" in ctl.ui.sent and not ctl.timeline
    assert S.load()["macro"] == "platooner"                            # remembered
    assert ctl.init_payload()["macro"] == "platooner"
    ctl.select_macro("nosuch")
    assert ctl.macro == "platooner"
    ctl.select_macro("sandwicher")
    assert [e["text"] for e in ctl.timeline] == ["Started"]           # its own timeline is back


def test_keys_are_let_go_after_a_kill_but_not_after_only_watching(ctl, monkeypatch):
    let_go = []
    monkeypatch.setattr(ctl.ui, "release_keys", lambda: let_go.append(ctl.mode), raising=False)
    ctl.user_stop = True
    ctl._on_exit(-9)                                                  # stopped by the user, ended by force
    assert let_go == ["normal"]
    ctl.select_macro("platooner")
    ctl.mode, ctl.user_stop = "dry", False
    ctl._on_exit(2)
    assert let_go == ["normal"]


def test_a_macro_that_is_not_built_never_starts(ctl, monkeypatch):
    monkeypatch.setitem(MACROS, "platooner", dataclasses.replace(MACROS["platooner"], module=""))
    ctl.select_macro("platooner")
    ctl.start()
    ctl.toggle()                                                      # (the hotkey)
    _advance(ctl, 10)
    assert ctl.phase == "idle" and not ctl.proc.started and ctl.ui.toasts


def test_switching_asks_to_stop_the_running_macro_first(ctl):
    ctl.start()
    _advance(ctl, 3.1)
    ctl.proc.on_status({"state": "running"})
    ctl.tick()
    ctl.select_macro("platooner")                                      # not agreed to: only told
    assert ctl.macro == "sandwicher" and ctl.phase == "running" and not ctl.proc.stopped
    ctl.select_macro("platooner", stop=True)
    assert ctl.proc.stopped == 1 and ctl.macro == "sandwicher"        # it is still ending
    ctl.tick()
    assert ctl.macro == "sandwicher"
    ctl.proc.running = False
    ctl.proc.on_exit(0)
    ctl.tick()
    ctl.tick()
    assert ctl.phase == "idle" and ctl.macro == "platooner"


def test_the_macro_is_not_changed_through_a_settings_patch(ctl):
    ctl.update_settings({"macro": "platooner", "macros": {"platooner": {"server_link": "x"}}})
    assert ctl.macro == "sandwicher"
    assert ctl.settings["macros"]["platooner"]["server_link"] == "x"
    assert ctl.settings["macros"]["sandwicher"]["server_link"] == ""


def test_the_apps_own_window_is_never_taken_for_a_dialog():
    from macros import paths, roblox
    assert paths.TITLE in roblox._NEVER_BLOCKERS


def test_the_exit_always_comes_after_the_bots_last_status(monkeypatch):
    """A status read late would show up under the macro switched to meanwhile."""
    import sys
    import time

    from macros.app import botproc
    code = ("import os,sys;fd=int(os.environ['MACROS_STATUS_FD']);"
            "os.write(fd, b'{\"n\": 1}\\n' * 2000)")
    monkeypatch.setattr(botproc, "command", lambda macro, flags: [sys.executable, "-c", code])
    monkeypatch.setattr(botproc, "HOME", "/tmp")
    got = []

    def slow_status(obj):
        time.sleep(0.0001)
        got.append("status")
    p = botproc.BotProcess(on_log=lambda line: None, on_status=slow_status, on_exit=lambda c: got.append("exit"))
    assert p.start("sandwicher", [])
    end = time.time() + 10
    while "exit" not in got and time.time() < end:
        time.sleep(0.02)
    time.sleep(0.1)
    assert got[-1] == "exit" and got.count("status") == 2000


def test_the_theme_and_the_look_are_kept_and_wrong_ones_are_not(ctl):
    ctl.update_settings({"theme": "samurai", "look": "dark"})
    assert (S.load()["theme"], S.load()["look"]) == ("samurai", "dark")
    ctl.update_settings({"theme": "plaid", "look": "neon"})
    assert (S.load()["theme"], S.load()["look"]) == (S.DEFAULTS["theme"], "auto")


def test_every_theme_has_its_colours_scene_name_and_drawing():
    web = os.path.join(os.path.dirname(S.__file__), "app", "web")
    css, scene, js = (open(os.path.join(web, f)).read() for f in ("themes.css", "scene.js", "app.js"))
    for t in S.THEMES:
        assert f'[data-theme="{t}"]' in css and re.search(rf"^    {t}\(\) {{", scene, re.M) and f"{t}: [" in js, t
        assert os.path.exists(os.path.join(web, "art", f"{t}.svg")), t
