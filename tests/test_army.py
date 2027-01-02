"""Platooner: reading the names, and whole rounds against a pretend game."""
import inspect
import os
from dataclasses import replace
import random
import types

import cv2
import numpy as np
import pytest

from macros import dialogs, registry, roblox
from macros.army import bot as B
from macros.army import game as G
from macros.army import reading as R
from macros.army.tally import Tally
from macros import inputs
from macros.errors import NeedRecovery
from macros.inputs import KEY
from macros.ocr import TextBox


def box(text, x, y, w=None, h=0.024):
    w = w or 0.0065 * len(text)
    return TextBox(text, 1.0, x - w / 2, y - h / 2, x + w / 2, y + h / 2)


def names(text):
    return [(n.troop, n.variant) for n in R.wanted_in(box(text, 0.5, 0.3))]


# ------------------------------------------------------------------ the names
@pytest.mark.parametrize("text, troop, version", [
    ("Titan", "titan", ""), ("Titen", "titan", ""), ("Tikan", "titan", ""), ("Gold Titan", "titan", "Gold"),
    ("GoldTitan", "titan", "Gold"), ("Frözen Titan", "titan", "Frozen"), ("Inverted Titan", "titan", "Inverted"),
    ("Medevac", "medevac", ""), ("Madevac", "medevac", ""), ("Medewac", "medevac", ""), ("Rainbow Medevac", "medevac", "Rainbow"),
    ("Atlas Walker", "atlas", ""), ("Atlar Walker", "atlas", ""), ("Allas Walkor", "atlas", ""), ("Atlas Wallier", "atlas", ""),
    ("AtlasWalker", "atlas", ""), ("Gald Atlas Walker", "atlas", "Gold"), ("Frozan Allas Walker", "atlas", "Frozen"),
    ("Cosmic Atlas Walker", "atlas", ""),                                  # a version not known yet is still bought
    ("OrbitalMech Atlas Walker", "atlas", ""),                             # two labels run together
    ("THUNDERSTORM! x1.5 march speed 02:50 Atlar Walker", "atlas", ""),    # ...a label and the game's own line
])
def test_wanted_names_are_found_with_every_misreading_seen(text, troop, version):
    assert names(text) == [(troop, version)]


@pytest.mark.parametrize("text", [
    "Titan Pack", "TITAN PACK", "Purchased Titan!", "Purdhased Atlas Walker!", "Pürchased Titan!", "Titan!",
    "You rolled a Gold Titan", "New troop! Frozen Titan added to your Index", "Auto Roll", "Roll Troops",
    "Orbital Mech", "Tesla Tank", "Gold Tesla Tank", "Cat Walker", "Sky Fortress", "Behemoth Phantom Tank", "Dawnstar",
    "War Mammoth", "Atlas", "Walker", "Top Distance", "Your army earns $320Sx/day offline!"])
def test_lookalikes_are_not_wanted(text):
    assert names(text) == []


def test_the_place_is_that_of_the_name_in_a_run_together_line():
    b = TextBox("OrbitalMech Atlas Walker", 1.0, 0.40, 0.2, 0.64, 0.22)
    n = R.wanted_in(b)[0]
    assert 0.55 < n.x < 0.62                                               # over the right half, not the middle


def test_the_games_own_buttons_are_no_names():
    lk = R.read([box("FIGHT", 0.5, 0.09), box("Gold Titan", 0.52, 0.3), box("Buy!", 0.5, 0.52)])
    assert [c.names for c in lk.columns] == [["Gold Titan"]] and lk.wanted[0].x == pytest.approx(0.52)
    assert G.Game._is_at(lk, "titan")


def test_a_name_at_the_paid_buttons_is_never_a_troop():
    assert not R.read([box("Titan", 0.9, 0.3), box("$4.99", 0.9, 0.33)]).wanted


def test_prompts():
    lk = R.read([box("Roll Troops", 0.51, 0.50), box("Roll!", 0.51, 0.545), box("Auto Roll", 0.51, 0.59)])
    assert lk.roll == pytest.approx((0.51, 0.545)) and lk.button and not lk.buy
    assert R.read([box("Auto Roll", 0.51, 0.59)]).roll is None
    assert R.read([box("Auto", 0.48, 0.59), box("Roll!", 0.515, 0.59)]).roll is None      # split in two by the reader
    assert R.read([box("Roll", 0.47, 0.50), box("Troops", 0.505, 0.50)]).roll is None
    assert R.read([box("Buy!", 0.5, 0.52)]).buy and R.read([box("Duy!", 0.5, 0.52)]).buy
    assert not R.read([box("Buy!", 0.9, 0.52)]).buy                        # a shop button
    assert not R.read([box("Boy", 0.5, 0.52)]).buy
    both = R.read([box("Buy!", 0.5, 0.52), box("Roll!", 0.5, 0.56)])
    assert not both.buy and not both.roll                                  # one of them is something else


def test_messages():
    lk = R.read([box("THUND & Purchased Rainbow Titan! 02:21", 0.5, 0.19)])
    assert lk.bought == {"titan": "Rainbow"} and not lk.wanted
    assert R.read([box("Purchased Cosmic Atlas Walker!", 0.5, 0.19)]).bought == {"atlas": "Cosmic"}
    assert R.read([box("Disconnected", 0.5, 0.4)]).alert
    assert R.read([box("Are you still there?", 0.5, 0.4)]).alert
    assert R.read([box("Warning: suspicious activity", 0.5, 0.4)]).alert
    assert R.read([box("Are you still", 0.5, 0.40), box("there?", 0.5, 0.43)]).alert           # over two lines
    assert R.read([box("Kicked", 0.5, 0.4)]).alert
    assert R.read([box("Suspicious activity", 0.5, 0.4), box("detected", 0.5, 0.43)]).alert
    assert not R.read([box("xx_afk_macro", 0.5, 0.3)]).alert               # a name on the boards
    assert not R.read([box("are you there", 0.1, 0.2)]).alert              # the chat


def test_the_games_own_purchase_message_is_no_purchase_window():
    fr = types.SimpleNamespace(text=[box("Purchased Titan!", 0.5, 0.19)], W=1, H=1)
    assert dialogs.purchase_window(fr, cues=R.PURCHASE) is None


# --------------------------------------------------------------- a pretend game
class Clock:
    """time.*, moved on by the sleeps and by each look; the world moves with it."""
    def __init__(self):
        self.now, self.world = 1000.0, None

    def time(self):
        return self.now

    perf_counter = monotonic = time

    def sleep(self, s):
        while s > 0:
            d = max(1e-4, min(0.02, s))
            self.now += d
            s -= d
            if self.world:
                self.world.move(d)

    def strftime(self, _f):
        return "x"


FILLER = ["Tesla Tank", "Orbital Mech", "Dawnstar", "Sky Fortress", "Behemoth"]


class World:
    """The Roll button at (0, 0), the stands 9 studs ahead at x = -7, 0, 7."""
    STANDS = [(-7.0, 9.0), (0.0, 9.0), (7.0, 9.0)]

    def __init__(self, clock, rolls, flake=0.0, tall=(), seed=1):
        self.clock, self.rolls, self.flake, self.tall = clock, list(rolls), flake, tall
        self.rng = random.Random(seed)
        self.x = self.z = self.tilt = 0.0
        self.yaw, self.zoom = 0.0, 1.0
        self.covered = set()
        self.facts = {}                  # troop -> (odds, price), for tests about those
        self.banner = False
        self.look_s = 0.1
        self.follow = False              # "Roll!" moves on the screen with the button, as in the game
        self.solid = None                # (x, z, radius) of a button nobody can walk through
        self.speed = 14.0
        self.held, self.troops, self.up_at, self.toast = set(), [None] * 3, None, None
        self.got, self.wasted, self.rolled, self.extra = [], 0, 0, []
        self.cash = "289Sx"
        clock.world = self

    # what the character does
    def move(self, dt):
        if KEY["o"] in self.held:
            self.zoom = max(0.85, self.zoom - dt)
        if KEY["i"] in self.held:
            self.zoom = min(1.9, self.zoom + dt)
        v = self.speed * dt
        z = self.z + v * ((KEY["w"] in self.held) - (KEY["s"] in self.held))
        x = self.x + v * ((KEY["d"] in self.held) - (KEY["a"] in self.held))
        if not self.solid or (x - self.solid[0]) ** 2 + (z - self.solid[1]) ** 2 >= self.solid[2] ** 2:
            self.x, self.z = x, z
        if self.up_at and self.clock.now >= self.up_at:
            self.up_at, self.troops = None, list(self.rolls.pop(0) if self.rolls else FILLER[:3])

    def post(self, desc):
        kind = desc[0]
        if kind == "key":
            (self.held.add if desc[2] else self.held.discard)(desc[1])
            if desc[1] == KEY["e"] and desc[2]:
                self.press_e()
        elif kind == "rdrag":
            self.yaw += desc[1] / 2750.0
            self.tilt = min(555, self.tilt + desc[2])         # (the game's own limit, looking down)

    def near_button(self):
        return abs(self.x) < 2.5 and abs(self.z) < 2.5

    def near_stand(self):
        best = min(range(3), key=lambda i: (self.x - self.STANDS[i][0]) ** 2 + (self.z - self.STANDS[i][1]) ** 2)
        sx, sz = self.STANDS[best]
        return best if self.troops[best] and (self.x - sx) ** 2 + (self.z - sz) ** 2 < 25 else None

    def press_e(self):
        i = self.near_stand()
        if i is not None:
            self.got.append(self.troops[i])
            self.toast, self.troops[i] = (self.troops[i], self.clock.now + 2.0), None
        elif self.near_button() and not self.up_at:
            self.rolled += 1
            self.troops, self.up_at = [None] * 3, self.clock.now + 3.7
        else:
            self.wasted += 1

    # what the screen says
    def text(self):
        out = [box("FIGHT", 0.5, 0.06), box("AUTO: OFF", 0.67, 0.07), box("Your army earns $320Sx/day offline!", 0.5, 0.18, w=0.32),
               box("Titan Pack", 0.9, 0.4), box("Rebirth", 0.05, 0.5), *([box(self.cash, 0.07, 0.94)] if self.cash else [])]

        def put(t, wx, wz, y, always=False):
            if t in self.covered:
                return
            depth = wz - self.z + 14.0
            if depth > 2:
                x = 0.5 + 0.75 * self.zoom * (wx - self.x) / depth - self.yaw
                y = y - 0.012 * self.z - self.tilt * 0.00015
                if t.startswith("Top"):
                    y -= self.yaw * wx / 13.5         # (measured live: turned right, the left board is lower)
                if self.banner and t == "Atlas Walker" and 0.34 <= x <= 0.66 and y < 0.195:
                    return
                if 0 < x < 1 and 0.1 < y < 0.95 and (always or self.rng.random() >= self.flake):
                    out.append(box(t, x, y))
        put("Top Distance", 0, 16, 0.27)
        put("Top Spent", -6.4, 16, 0.305)
        put("Top Time Played", 6.4, 16, 0.305)
        put("Roll Troops", 0.2, 0, 0.505 + 0.05 * self.z)
        for i, t in enumerate(self.troops):
            if t:
                sx, sz = self.STANDS[i]
                top = 0.09 if i in self.tall and self.z < 3 else 0.33
                if self.banner and t == "Atlas Walker":
                    top = 0.175
                for k, line in enumerate(("Divine", t, *self.facts.get(t, ("1 in", "$4.5Qa")))):     # (odds unread: they settle nothing)
                    if top + 0.025 * k - self.tilt * 0.00015 > 0.12:         # else behind the game's buttons
                        put(line, sx, sz, top + 0.025 * k)
        if self.near_stand() is not None:
            out.append(box("Buy!", 0.5 + 0.75 * (self.STANDS[self.near_stand()][0] - self.x) / 14, 0.52))
        elif self.near_button() and not self.up_at and self.rng.random() >= self.flake:
            x, y = (0.52 - 0.75 * self.x / 14 - self.yaw, 0.545 + 0.038 * self.z) if self.follow else (0.507, 0.545)
            out += [box("Roll!", x, y), box("Auto Roll", x - 0.007, y + 0.045)]
        if self.toast and self.clock.now < self.toast[1]:
            out.append(box(f"Purchased {self.toast[0]}!", 0.5, 0.19))
        return out + self.extra


@pytest.fixture
def play(tmp_path, monkeypatch):
    def make(rolls, stop_after=None, args=(), **kw):
        clock = Clock()
        w = World(clock, rolls, **kw)
        for mod in (G, B, inputs):
            monkeypatch.setattr(mod, "time", clock)
        monkeypatch.setattr(inputs, "precise_sleep", lambda s, check=None: (check and check(), clock.sleep(s)))
        monkeypatch.setattr(B.config, "DATA", str(tmp_path))
        monkeypatch.setattr(B.turning, "load", lambda: 1.0)           # (not the sensitivity of the last real run)
        monkeypatch.setattr(roblox, "frontmost_is_roblox", lambda: True)
        monkeypatch.setattr(roblox, "is_running", lambda: True)
        monkeypatch.setattr(roblox, "on_top", lambda: True)
        monkeypatch.setattr(roblox, "blocking_dialog", lambda **k: None)
        monkeypatch.setattr(B, "screen_points", lambda: (1512.0, 982.0))

        def snap():
            clock.sleep(w.look_s)
            return types.SimpleNamespace(text=w.text(), W=1, H=1, ts=clock.now, img=None, roblox=True)
        monkeypatch.setattr(G, "snap", snap)
        monkeypatch.setattr(G.Game, "save_debug", lambda *a, **k: None)
        monkeypatch.setattr(G, "notify", lambda *a, **k: None)
        monkeypatch.setattr(B, "notify", lambda text, **k: w.said.append(text))
        w.said = []
        monkeypatch.setattr("macros.runner.notify", lambda *a, **k: None)
        ns = types.SimpleNamespace(app=False, dry_run="dry" in args, rolls=stop_after or len(rolls), no_auto_pause=True,
                                   no_monitor_ok=True, verbose=False)
        b = B.Bot(ns)
        b.cfg["button_at"], b.cfg["stand_at"] = [0.505, 0.505], None
        b.cfg["x_per_s"], b.cfg["y_per_s"], b.cfg["peek_pts"] = 0.75, 0.5, 260
        b.cfg["level_y"] = 0.84      # the pretend game's own
        b.inp.focus_check = lambda: True
        post = b.inp._post
        b.inp.dry = True                           # nothing real is ever sent from a test

        def sent(ev, desc):
            post(ev, desc)
            w.post(desc)
        b.inp._post = sent

        def run(limit=400):
            for _ in range(limit):
                if b.ctl.stopped.is_set():
                    break
                try:
                    b.step()
                    b.failures = 0
                except G.NeedRecovery as e:
                    b._recover(str(e))
            return b, w
        return run
    return make


def test_only_the_wanted_troops_are_bought(play):
    b, w = play([["Tesla Tank", "Titan", "Dawnstar"], ["Orbital Mech", "Dawnstar", "Sky Fortress"],
                 ["Gold Atlas Walker", "Tesla Tank", "Behemoth"], ["Dawnstar", "Tesla Tank", "Rainbow Medevac"]])()
    assert w.got == ["Titan", "Gold Atlas Walker", "Rainbow Medevac"] and w.rolled == 4 and not w.wasted
    assert b.sched.stats["bought"] == {"medevac": 1, "titan": 1, "atlas": 1}
    assert b.sched.stats["versions"] == {"medevac": {"Rainbow": 1}, "titan": {}, "atlas": {"Gold": 1}} and b.sched.stats["rolls"] == 4
    assert b.exit_code == 0 and not b.inp._held


def test_two_wanted_troops_in_one_roll(play):
    _b, w = play([["Titan", "Tesla Tank", "Frozen Titan"], ["Medevac", "Atlas Walker", "Titan"]])()
    assert sorted(w.got) == ["Atlas Walker", "Frozen Titan", "Medevac", "Titan", "Titan"]


def test_a_roll_with_nothing_wanted_takes_no_time_to_decide(play):
    _b, w = play([FILLER[:3]] * 10)()
    assert w.rolled == 10 and not w.got
    assert (w.clock.now - 1000) / 10 < 4.7            # the game's own reveal is 3.7 of it


@pytest.mark.parametrize("seed", range(6))
def test_text_missing_now_and_then(play, seed):
    want = [["Titan", "Tesla Tank", "Dawnstar"], ["Tesla Tank", "Dawnstar", "Medevac"], ["Dawnstar", "Gold Atlas Walker", "Behemoth"]] * 2
    b, w = play(want, flake=0.25, seed=seed)()
    assert w.rolled == 6 and set(w.got) <= {"Titan", "Medevac", "Gold Atlas Walker"} and len(w.got) >= 5, w.got


def test_a_name_hidden_behind_the_games_buttons_is_looked_for(play):
    _b, w = play([["Tesla Tank", "Dawnstar", "Titan"], FILLER[:3]], tall=(2,))()
    assert w.got == ["Titan"]
    assert w.tilt == 0                                # the camera is back where it was


@pytest.mark.parametrize("tilt", [0, 250, -700])
def test_the_camera_is_set_so_that_a_tall_troops_name_shows(play, tilt):
    run = play([["Tesla Tank", "Titan", "Dawnstar"], FILLER[:3]], tall=(1,))
    b, w = run(0)
    w.tilt = tilt
    run()
    assert w.got == ["Titan"] and w.tilt == 0


def test_zoom_once_at_start_and_after_a_pause_even_without_boards(play):
    run = play([FILLER[:3]] * 3)
    b, w = run(0)
    w.covered.update(["Top Spent", "Top Distance", "Top Time Played"])
    holds = []
    tap = b.inp.tap

    def record(key, seconds):
        if key in ("o", "i"):
            holds.append((key, seconds))
        tap(key, seconds)

    b.inp.tap = record
    run(1)
    b.game.invalidate_home()
    b.cfg["zoom_out"] = [0.4]
    run()
    assert w.rolled == 3 and holds == [("i", 1.5)] + [("o", 0.1)] * 10 + [("o", 0.05), ("i", 1.5), ("o", 0.4)]


def test_a_board_out_of_view_while_the_camera_goes_up(play):
    run = play([["Tesla Tank", "Titan", "Dawnstar"]], tall=(1,))
    b, w = run(0)
    real = w.text
    w.text = lambda: [t for t in real() if not (t.text.startswith("Top") and w.tilt < -300)]    # gone past there
    run()
    assert b.game.squared and w.got == ["Titan"] and w.tilt >= -300


def test_no_drag_or_key_while_another_window_shows(play):
    """The game goes away at any one look: nothing is sent until it is back."""
    for gone_at in range(1, 60, 3):
        run = play([["Tesla Tank", "Titan", "Dawnstar"], FILLER[:3]], tall=(1,))
        b, w = run(0)
        w.x, w.tilt, n = 1.5, 200, [0]
        real, post = w.text, w.post

        def text():
            n[0] += 1
            return [] if gone_at <= n[0] < gone_at + 5 else real()

        def sent(d):
            assert not (d[0] in ("rdown", "down") or d[0] == "key" and d[2]) or not gone_at < n[0] < gone_at + 5, (gone_at, d)
            post(d)
        w.text, w.post = text, sent
        run()
        assert w.got in (["Titan"], []) and not w.wasted


def test_a_doubtful_name_nearer_to_the_prompt_is_not_bought_past():
    def at(text, h=0.024):
        lk = R.read([box(text, 0.50, 0.30, h=h), box("$6B", 0.50, 0.35), box("Titan", 0.56, 0.30), box("$4T", 0.56, 0.35), box("Buy!", 0.50, 0.52)])
        return G.Game._is_at(lk, "titan")
    assert not at("Top Tesla Tank") and not at("Tesla Tank", h=0.016) and not at("Tes1a Tank") and not at("Tesla Tank")
    assert at("Top Spent") and at("Top Time Played")         # only a board's title


def test_started_facing_away_it_turns_to_the_stands(play):
    run = play([["Tesla Tank", "Dawnstar", "Titan"]])
    b, w = run(0)
    w.yaw = -1.3                                      # the prompt shows, the boards don't (live, 2026-12-31)
    run()
    assert abs(w.yaw) < 0.04 and w.got == ["Titan"]


def test_without_any_board_the_camera_ends_as_it_was(play):
    run = play([FILLER[:3]])
    b, w = run(0)
    w.covered.update(["Top Spent", "Top Distance", "Top Time Played"])
    run()
    assert w.yaw == pytest.approx(0) and w.rolled == 1


def test_no_names_at_all_zooms_in_a_little_and_only_twice(play):
    run = play([["", "", ""]] * 4)
    b, w = run(0)
    b.cfg["reveal_max_s"] = 60
    taps, tap = [], b.inp.tap
    b.inp.tap = lambda key, s: (taps.append((key, s)), tap(key, s))
    run()
    assert w.rolled == 4 and taps.count(("i", 0.05)) == 2


def test_small_board_titles_are_read_enlarged(play):
    b, w = play([FILLER[:3]])(0)
    asked = []

    def ocr(r, scale):
        asked.append((r, scale))
        return [box("Top Spent", 0.454, 0.342), box("Top Time Played", 0.715, 0.343)]

    lk = R.read([box("FIGHT", 0.5, 0.06), box("Rebirth", 0.05, 0.5)])
    lk.hud, lk.frame = True, types.SimpleNamespace(img=1, W=1, H=1, ocr=ocr)
    assert b.game._boards(lk) and lk.board[0] == pytest.approx(0.5845) and asked == [(G.BOARDS, 2.0)]


def test_started_to_one_side_with_the_buttons_words_covered(play):
    run = play([["Tesla Tank", "Dawnstar", "Titan"]])
    b, w = run(0)
    w.x = -2.0
    w.covered.add("Roll Troops")                      # a tank stood in front of them (live, 2026-12-31)
    real = w.text
    w.text = lambda: [box("Roll!", 0.475 - 0.75 * w.x / 14 - w.yaw, 0.545) if t.text == "Roll!" else t for t in real()]
    run()
    assert w.got == ["Titan"] and abs(w.yaw) < 0.04


@pytest.mark.parametrize("stand", [0, 1, 2])
def test_the_button_is_in_the_way(play, stand):
    roll = ["Tesla Tank", "Dawnstar", "Pyro"]
    roll[stand] = "Titan"
    run = play([roll, roll])
    b, w = run(0)
    w.solid = (0.0, 2.2, 1.6)
    run()
    assert w.got == ["Titan", "Titan"] and w.rolled == 2 and w.wasted == 0


def test_beside_the_button_it_steps_back_first(play):
    run = play([["Tesla Tank", "Dawnstar", "Titan"]])
    b, w = run(0)
    w.x, w.z, w.solid = -2.0, 0.0, (0.2, 0.0, 1.9)
    real = w.text
    w.text = lambda: [box("Roll!", 0.475 - 0.75 * w.x / 14 - w.yaw, 0.545) if t.text == "Roll!" else t for t in real()]
    run()
    assert w.got == ["Titan"]


def test_started_at_a_stand_with_the_button_behind(play):
    run = play([["Tesla Tank", "Dawnstar", "Titan"]])
    b, w = run(0)
    w.troops = ["Dawnstar", "Titan", "Gold Tesla Tank"]           # what was up there already (live, 2026-12-31)
    w.z, w.solid = 4.6, (0.0, 2.2, 1.6)
    run()
    assert w.got == ["Titan", "Titan"] and w.wasted == 0


@pytest.mark.parametrize("said", ["Buy!", "Buya", "BUYa", "Duy!", "Duy?", "Buyd", "EBuy!", "E Buy!", "9 Doy."])
def test_the_buy_prompt_as_it_was_read_live(said):
    assert R.read([box(said, 0.54, 0.54)]).buy


@pytest.mark.parametrize("said", ["Build", "Body", "Buy Robux", "Buying", "99x luck", "Roll!"])
def test_what_is_not_the_buy_prompt(said):
    assert R.read([box(said, 0.54, 0.54)]).buy is None


@pytest.mark.parametrize("x, y, words, ok", [
    (0.55, 0.545, None, True), (0.62, 0.545, None, False), (0.42, 0.545, None, False), (0.55, 0.545, 0.545, False),
    (0.55, 0.45, None, False), (0.55, 0.61, None, False)])
def test_a_roll_cut_out_of_other_words_is_no_prompt(play, monkeypatch, x, y, words, ok):
    b, w = play([FILLER[:3]])(0)
    w.text = lambda: [box("FIGHT", 0.5, 0.06), box("AUTO: OFF", 0.67, 0.07), box("Your army earns $1/day offline!", 0.5, 0.18, w=0.32),
                      box("Rebirth", 0.05, 0.5)] + ([box("Roll Troops", 0.6, words)] if words else [])
    snap = G.snap

    def sharp():
        fr = snap()
        fr.img, fr.ocr = 1, lambda r, **k: [box("Roll", x, y)]
        return fr
    monkeypatch.setattr(G, "snap", sharp)
    monkeypatch.setattr(b.game, "_check", lambda lk: lk)
    assert bool(b.game.look().roll) is ok


def test_the_way_back_stops_at_the_button(play):
    """The recorded walk was longer than the way: it was held up at the stand (live, 2026-12-31)."""
    b, w = play([FILLER[:3]])(0)
    w.look_s = 0.1
    w.covered.add("Roll Troops")
    b.game._step(["w", "d"], 0.4)
    b.game.path = [(["w", "d"], 0.4), (["w"], 1.5)]
    b.game.go_back()
    assert w.near_button() or w.z > -8


def test_lost_in_the_army_it_walks_towards_the_boards(play):
    b, w = play([FILLER[:3]])(0)
    w.z = -14.0
    w.covered.add("Roll Troops")
    b.game.go_back()
    assert w.near_button() and not w.held


SKIP = [("Skip troop!", 0.408, 0.341), ("Are you sure to skip this", 0.5, 0.479), ("Divine Inverted Seraph?", 0.488, 0.545),
        ("Roll!", 0.525, 0.613), ("Roll", 0.411, 0.683), ("No", 0.589, 0.686)]


def test_the_skip_window_is_answered_with_no_and_the_gold_titan_bought(play):
    run = play([FILLER[:3]])
    b, w = run(0)
    w.troops, w.window = ["Orbital Uplink", "Gold Titan", "Inverted Seraph"], False
    b.game.rolls, b.args.rolls = 1, 9
    read, real, post, clicks = b.game.read_names, w.text, w.post, []
    first = [([], 3)]                                 # the first time, a message covers the name
    b.game.read_names = lambda: first.pop() if first else read()

    def sent(d):
        if d[0] == "key" and d[1] == KEY["e"] and d[2] and w.near_button() and w.troops[2]:
            w.window = True
            return
        if d[0] == "down":
            clicks.append((d[1] / 1512, d[2] / 982))
            w.window = False
        post(d)
    w.post = sent
    w.text = lambda: [box(*t) for t in SKIP] if w.window else real()
    run(12)
    assert w.got == ["Gold Titan"] and all(abs(x - 0.589) < 0.01 and abs(y - 0.686) < 0.01 for x, y in clicks)
    assert w.rolled == 0 and b.exit_code == 4 and "rare" in b.ctl.reason          # Seraph: the user decides


def test_a_purchase_window_over_the_skip_window_is_never_clicked_through(play, monkeypatch):
    b, w = play([FILLER[:3]])(0)
    clicks, closed = [], []

    def click(x, y, *, what):
        clicks.append(what)
        w.text = lambda: [box(*t) for t in SKIP] + [box("Buy item", 0.45, 0.3)]
    b.inp.click = click
    monkeypatch.setattr(G.dialogs, "purchase_window", lambda fr, cues="": types.SimpleNamespace(x_point=None) if any(
        t.text == "Buy item" for t in fr.text) else None)
    monkeypatch.setattr(b.game, "_close_purchase", closed.append)
    w.text = lambda: [box(*t) for t in SKIP]
    with pytest.raises(G.NeedRecovery):
        b.game.look()
    assert clicks == ["No to Skip troop?"] and len(closed) == 1


@pytest.mark.parametrize("gone", ["Skip troop!", "Are you sure to skip this", "Roll", "No"])
def test_not_quite_the_skip_window(gone):
    assert R.read([box(*t) for t in SKIP]).skip_no == pytest.approx((0.589, 0.686))
    assert R.read([box(*t) for t in SKIP if t[0] != gone]).skip_no is None
    assert R.read([box(*t) for t in SKIP] + [box("49 Robux", 0.5, 0.6)]).skip_no is None


def test_a_name_under_the_you_rolled_message_is_waited_for(play):
    run = play([["Orbital Uplink", "Gold Titan", "Seraph"]])
    b, w = run(0)
    real = w.text

    def text():
        lines, up = real(), w.troops[1]
        if up and not hasattr(w, "since"):
            w.since = w.clock.now
        if up and w.clock.now - w.since < 3:
            lines = [t for t in lines if t.text != "Gold Titan"] + [box("You rolled a Divine Inverted Seraph!", 0.51, 0.34), box("GolATR", 0.5, 0.33)]
        return lines
    w.text = text
    run()
    assert w.got == ["Gold Titan"]


def test_the_buttons_words_half_covered():
    lk = R.read([box("all Troops", 0.565, 0.465)])
    assert lk.button and R.read([box("Shieldbearer Cryo Trooper", 0.5, 0.3)]).button is None


def test_the_zoom_check_only_zooms(play):
    b, w = play([FILLER[:3]])(0)
    b.args.zoom_test = True
    b.step()
    assert b.ctl.stopped.is_set() and not w.rolled
    assert {e[1] for e in b.inp.posted if e[0] == "key"} == {KEY["i"], KEY["o"]} and not any(e[0] == "down" for e in b.inp.posted)


def test_the_zoom_check_ends_after_an_error_too(play):
    b, w = play([FILLER[:3]])(0)
    b.args.zoom_test = True

    def fail(*a):
        raise G.NeedRecovery("the game isn't on the screen")

    b.game.look = fail
    b.step()                                          # nothing gets out, so nothing is "recovered"
    assert b.ctl.stopped.is_set() and not w.rolled


def test_another_stands_buy_prompt_on_the_way_is_walked_past(play):
    b, w = play([["Tesla Tank", "Dawnstar", "Titan"], FILLER[:3]])(0)
    near = w.near_stand
    w.near_stand = lambda: 1 if w.troops[1] and 1.0 < w.z < 4.0 and w.x < 3.5 else near()     # the middle one reaches far
    for _ in range(4):
        if not b.ctl.stopped.is_set():
            b.step()
    assert w.got == ["Titan"]


def test_whose_buy_prompt_it_is_must_be_clear():
    buy = box("Buy!", 0.50, 0.52)
    is_at = lambda *b: G.Game._is_at(R.read([buy, *b]), "titan")                                                # noqa: E731
    assert not is_at(box("Tesla Tank Titan", 0.52, 0.30, w=0.13))                # two names read as one line
    assert not is_at(box("Tesla Tank Titan", 0.56, 0.30, w=0.30))                # ...and a wide one
    assert not is_at(box("SniperTitan", 0.52, 0.30, w=0.09))                     # ...and without the space
    assert is_at(box("GoldTitan", 0.51, 0.30))
    assert not is_at(box("Tesla Tank", 0.545, 0.30), box("Titan", 0.555, 0.33))  # nearly the same distance
    assert is_at(box("Titan", 0.51, 0.30), box("Tesla Tank", 0.63, 0.30))
    assert is_at(box("Gold Titan", 0.51, 0.30), box("Tes1a 4SB", 0.512, 0.35), box("$9T", 0.51, 0.36))          # its own price, badly read
    assert G.Game._is_at(R.read([buy, box("Cosmic Atlas Walker", 0.50, 0.30, w=0.15)]), "atlas")                # a version not known yet


def test_a_slow_look_is_not_a_fresh_one(play):
    b, w = play([FILLER[:3]])(0)
    real = G.snap
    old = lambda: types.SimpleNamespace(**{**vars(real()), "ts": w.clock.now - 0.8})                            # noqa: E731
    G.snap = old
    try:
        with pytest.raises(G.NeedRecovery):
            b.game._drag(100, 0)
    finally:
        G.snap = real
    assert not b.inp.posted


@pytest.mark.parametrize("wins, ok", [
    ([(26, 1.0, 9, 1512, 33), (0, 0.0, 7, 1512, 32), (0, 1.0, 7, 1512, 949), (0, 1.0, 8, 1512, 949)], True),     # as seen live
    ([(0, 1.0, 8, 1512, 949), (0, 1.0, 7, 1512, 949)], False),                   # another window in front
    ([(0, 1.0, 7, 1200, 800), (0, 1.0, 8, 1512, 949)], False),                   # Roblox in a window
    ([], False)])
def test_roblox_on_top_means_its_window_fills_the_screen(monkeypatch, wins, ok):
    q = roblox.Quartz
    fake = types.SimpleNamespace(
        CGDisplayBounds=lambda d: types.SimpleNamespace(size=types.SimpleNamespace(width=1512.0, height=982.0)), CGMainDisplayID=lambda: 1,
        CGWindowListCopyWindowInfo=lambda *a: [{"kCGWindowLayer": la, "kCGWindowAlpha": al, "kCGWindowOwnerPID": p,
                                                "kCGWindowBounds": {"Width": bw, "Height": bh}} for la, al, p, bw, bh in wins],
        kCGWindowListOptionOnScreenOnly=q.kCGWindowListOptionOnScreenOnly, kCGNullWindowID=q.kCGNullWindowID,
        kCGWindowListExcludeDesktopElements=q.kCGWindowListExcludeDesktopElements)
    monkeypatch.setattr(roblox, "Quartz", fake)
    monkeypatch.setattr(roblox, "_pid", lambda: 7)
    assert roblox.on_top() is ok


def test_a_camera_that_does_not_move_does_not_stop_it(play):
    run = play([FILLER[:3]])
    b, w = run(0)
    real = w.post
    w.post = lambda d: real((d[0], d[1], 0) if d[0] == "rdrag" else d)
    w.tilt = 400                                      # too low to begin with
    run()
    assert w.rolled == 1 and b.exit_code == 0


def test_starting_with_the_camera_turned(play):
    run = play([["Titan", "Tesla Tank", "Dawnstar"]])
    _b, w = run(0)
    w.yaw = 0.3
    run()
    assert abs(w.yaw) < 0.05 and w.got == ["Titan"]


def test_it_walks_back_when_moved_away(play):
    run = play([["Titan", "Tesla Tank", "Dawnstar"]])
    b, w = run(0)
    w.x, w.z = 5.0, 6.0
    run()
    assert w.got == ["Titan"] and b.exit_code == 0


def test_starting_off_to_one_side(play):
    run = play([["Tesla Tank", "Dawnstar", "Titan"]])
    _b, w = run(0)
    w.x = -2.3                                        # at the edge of the prompt's reach
    run()
    assert w.got == ["Titan"]


def test_a_second_wanted_troop_hidden_behind_the_games_buttons(play):
    _b, w = play([["Titan", "Tesla Tank", "Medevac"], FILLER[:3]], tall=(2,))()
    assert sorted(w.got) == ["Medevac", "Titan"] and w.tilt == 0


def test_a_buy_prompt_under_another_name_is_left_alone():
    lk = R.read([box("Tesla Tank", 0.50, 0.33), box("Titan", 0.58, 0.33), box("Buy!", 0.50, 0.52)])
    assert lk.buy and lk.wanted and not G.Game._is_at(lk, "titan")
    lk = R.read([box("Tesla Tank", 0.50, 0.33), box("Titan", 0.54, 0.35), box("Buy!", 0.50, 0.52)])
    assert lk.buy and lk.wanted and not G.Game._is_at(lk, "titan")
    assert G.Game._is_at(R.read([box("Titan", 0.51, 0.33), box("Tesla Tank", 0.7, 0.33), box("Buy!", 0.50, 0.52)]), "titan")


@pytest.mark.parametrize("at", ["buying", "reading"])
def test_a_pause_loses_nothing_and_rolls_no_more(play, at):
    run = play([["Tesla Tank", "Dawnstar", "Titan"], FILLER[:3]], stop_after=1)
    b, w = run(0)
    name = {"buying": "buy", "reading": "read_names"}[at]
    real, hit = getattr(b.game, name), []

    def once(*a):
        if not hit:
            hit.append(1)
            b.game.invalidate_home()
            raise inputs.Paused("mouse")
        return real(*a)
    setattr(b.game, name, once)
    with pytest.raises(inputs.Paused):
        b.step()
        b.step()
    run()
    assert w.got == ["Titan"] and w.rolled == 1 and b.exit_code == 0


# ----------------------------------------------------------------- when it stops
def test_a_kick_or_a_check_stops_it(play):
    run = play([FILLER[:3]] * 5)
    b, w = run(2)
    w.extra = [box("Are you still there?", 0.5, 0.42)]
    n = len(b.inp.posted)
    run()
    assert b.exit_code == 4 and "still there" in b.ctl.reason and w.rolled == 2
    assert not [e for e in b.inp.posted[n:] if e[0] == "key" and e[2]]        # nothing pressed at it


def test_rolls_it_cannot_read_stop_it(play):
    b, w = play([["zz", "zz", "zz"]] * 30)()
    assert b.exit_code == 4 and "couldn't read" in b.ctl.reason and w.rolled == 10


def test_a_name_that_never_can_be_read_stops_it(play):
    b, w = play([["Tesla Tank", "zz", "Dawnstar"]] * 30)()
    assert b.exit_code == 4 and "all three names" in b.ctl.reason and w.rolled == 10


def test_a_message_seen_once_is_looked_at_again(play):
    run = play([FILLER[:3]] * 3)
    b, w = run(1)
    n, real = [0], w.text

    def text():
        n[0] += 1
        return real() + ([box("Kicked", 0.5, 0.42)] if n[0] == 3 else [])
    w.text = text
    run()
    assert b.exit_code == 0 and w.rolled == 3


def test_no_click_and_no_key_under_a_macos_dialog(play, monkeypatch):
    run = play([FILLER[:3]] * 3)
    b, w = run(1)
    lk = b.game.look()
    monkeypatch.setattr(roblox, "blocking_dialog", lambda **k: "UserNotificationCenter")
    n = len(b.inp.posted)
    with pytest.raises(G.ScreenBlocked):
        b.game._press(lk, "Roll!")
    monkeypatch.setattr(dialogs, "purchase_window", lambda fr, cues="": types.SimpleNamespace(x_point=(0.62, 0.3)))
    with pytest.raises(G.ScreenBlocked):
        b.game._close_purchase(lk.frame)
    assert len(b.inp.posted) == n


def test_a_look_interrupted_while_tilted_leaves_the_mouse_alone(play):
    run = play([["Tesla Tank", "Dawnstar", "Titan"], FILLER[:3]], tall=(2,))
    b, w = run(0)
    real, seen = b.game.look, []

    def look(safe=True):
        if b.game.tilted and not seen:
            seen.append(len(b.inp.posted))
            raise G.ScreenBlocked("UserNotificationCenter")
        return real(safe)
    b.game.look = look
    with pytest.raises(G.ScreenBlocked):
        b.step()
    assert len(b.inp.posted) == seen[0] and w.tilt != 0
    b.game.invalidate_home()
    run()
    assert w.tilt == 0 and w.got == ["Titan"]


def test_buys_that_do_not_go_through_stop_it(play):
    run = play([["Titan", "Tesla Tank", "Dawnstar"]] * 10)
    b, w = run(0)
    w.press_e, real = (lambda: real() if w.near_stand() is None else None), w.press_e
    run()
    assert b.exit_code == 4 and "didn't go through" in b.ctl.reason and not w.got


def test_a_game_that_is_not_there_stops_it(play):
    run = play([FILLER[:3]])
    b, w = run(0)
    w.text = lambda: [box("Loading", 0.5, 0.5)]
    run()
    assert b.exit_code == 4 and not b.inp.posted


def test_a_purchase_window_is_closed_with_its_x_and_nothing_else(play, monkeypatch):
    run = play([FILLER[:3]] * 3)
    b, w = run(1)
    w.extra = [box("Buy Robux", 0.45, 0.3), box("Buy", 0.5, 0.6)]
    monkeypatch.setattr(dialogs, "purchase_window", lambda fr, cues="": types.SimpleNamespace(x_point=(0.62, 0.3))
                        if any("Robux" in t.text for t in fr.text) else None)
    real = b.inp._post

    def post(ev, desc):
        real(ev, desc)
        if desc[0] == "down":
            w.extra = []
    b.inp._post = post
    run()
    clicks = [e for e in b.inp.posted if e[0] == "down"]
    assert clicks == [("down", round(0.62 * 1512), round(0.3 * 982))] and w.rolled == 3


def test_a_purchase_window_without_an_x_stops_it(play, monkeypatch):
    run = play([FILLER[:3]] * 3)
    b, w = run(1)
    monkeypatch.setattr(dialogs, "purchase_window", lambda fr, cues="": types.SimpleNamespace(x_point=None))
    n = len(b.inp.posted)
    run()
    assert b.exit_code == 4 and "never Buy" in b.ctl.reason and len(b.inp.posted) == n


def test_reading_ends_even_without_a_tilt(play):
    run = play([["Tesla Tank", "zz", "Dawnstar"]] * 2)
    b, w = run(0)
    b.cfg["peek_pts"] = 0
    run()
    assert w.rolled == 2


def test_no_key_goes_down_while_the_games_own_screen_is_hidden(play):
    run = play([["Tesla Tank", "Dawnstar", "Titan"]])
    b, w = run(0)
    real, seen = w.text, []

    def text():
        if w.held and not seen:
            seen.append(w.clock.now)
        if seen and w.clock.now - seen[0] < 0.5:
            assert len(w.held) == 0 or w.clock.now - seen[0] < 0.15
            return []
        return real()
    w.text = text
    run()
    assert w.got == ["Titan"]


# ----------------------------------------------------------------------- safety
def test_the_allow_list():
    a = registry.MACROS["platooner"].allow
    assert a.keys == {"w", "a", "s", "d", "i", "o"} and a.prompts == {"Roll!", "Buy!"} and a.clicks == {"purchase window X", "No to Skip troop?", "event window X"}
    assert not a.scroll and not a.masked


def test_e_needs_a_fresh_look_that_shows_the_prompt(play):
    run = play([FILLER[:3]])
    b, w = run(0)
    lk = b.game.look()
    with pytest.raises(G.NeedRecovery):
        b.game._press(lk, "Buy!")                     # not on the screen
    w.clock.sleep(1.0)
    with pytest.raises(G.NeedRecovery):
        b.game._press(lk, "Roll!")                    # was, a second ago
    assert not b.inp.posted


def test_a_dry_run_presses_nothing(play):
    run = play([], stop_after=1, args=("dry",))
    b, w = run(0)
    w.troops = ["Gold Titan", "Tesla Tank", "Dawnstar"]
    b.dry_run()
    assert not b.inp.posted and b.sched.last == [{"name": "Gold Titan", "want": "titan"}, {"name": "Tesla Tank", "want": ""},
                                                   {"name": "Dawnstar", "want": ""}]


CHAT = [box("do the fight before you say go", 0.5, 0.4), box("Roll Troops", 0.4, 0.5), box("Build", 0.5, 0.6), box("Rebirth", 0.5, 0.7),
        box("it was kicked for a warning", 0.5, 0.45), box("private words", 0.5, 0.2, h=0.03), box("Gunner", 0.4, 0.2, h=0.03)]


def test_a_window_that_talks_about_the_game_is_never_written_down(play, caplog):
    b, w = play([], stop_after=10, args=("dry",))(0)
    w.text = lambda: CHAT
    with caplog.at_level("INFO"):
        b.dry_run()                                    # macOS says Roblox is in front all the while
    assert "private" not in caplog.text and "Gunner" not in caplog.text and "0 rolls" in w.said[0]


@pytest.mark.parametrize("active, top, dialog, ok", [(True, True, None, True), (False, True, None, False), (True, False, None, False),
                                                    (True, True, "UserNotificationCenter", False)])
def test_input_goes_out_only_with_roblox_really_in_front(monkeypatch, active, top, dialog, ok):
    monkeypatch.setattr(roblox, "frontmost_is_roblox", lambda: active)
    monkeypatch.setattr(roblox, "on_top", lambda: top)
    monkeypatch.setattr(roblox, "blocking_dialog", lambda **k: dialog)
    assert G.in_front() is ok and "focus_check = in_front" in inspect.getsource(B.Bot.__init__)


def test_only_the_game_is_ever_saved(tmp_path):
    g = G.Game({"debug_keep": 5}, None, None, None, str(tmp_path / "d"))
    chat = R.read(CHAT)
    chat.frame = types.SimpleNamespace(roblox=True, img=np.zeros((40, 60, 3), np.uint8), W=60, H=40)
    assert chat.alert and not chat.hud
    g.save_debug(chat, "alert")
    assert not (tmp_path / "d").exists()
    game = R.read([box("FIGHT", 0.5, 0.1), box("AUTO: OFF", 0.67, 0.1), box("Rebirth", 0.14, 0.59), box("Build", 0.5, 0.96)])
    game.frame = chat.frame
    g.save_debug(game, "names")
    kept = list((tmp_path / "d").iterdir())
    assert len(kept) == 1 and G.cv2.imread(str(kept[0])).shape[1] <= 0.79 * 60 / 2      # without the right edge, where notifications are


@pytest.mark.parametrize("text, cut", [("Gold uu", True), ("Gold Tit", True), ("Atlas'", True), ("alker", True), ("Medev", True), ("Gold", True), ("Rainbow", True), ("Golden General", False), ("Titan", False),
                                       ("Gold Titan", False), ("Atlas Walker", False), ("Gunner", False), ("Gold Phantom Tank", False),
                                       ("eviathan", False), ("Rainbow Dawnstar", False)])
def test_half_a_name_is_no_name(text, cut):
    assert R.cut_off(text) is cut


def test_a_boards_title_in_a_label_does_not_hide_a_wanted_troop():
    assert names("Top Titan") == [("titan", "")]
    lk = R.read([box("$500Be Played", 0.64, 0.3), box("ToStealth Bomber", 0.4, 0.3), box("Tor Js$6B", 0.5, 0.25), box("Top Time Played", 0.664, 0.276),
                 box("Top Spent", 0.342, 0.289)])
    assert not [c for c in lk.columns if c.whole] and lk.board == pytest.approx((0.503, 0.2475))


def test_the_games_line_across_the_middle_is_never_a_name():
    lk = R.read([box("onhty carng afaldy oflines", 0.499, 0.178, w=0.32), box("1 in 1.21M", 0.51, 0.218)])
    assert not lk.columns or not any(c.whole for c in lk.columns) and not lk.rivals


def test_the_boards_behind_the_stands_are_not_a_roll():
    big = lambda t, x: TextBox(t, 1.0, x - .04, .225, x + .04, .255)                                           # noqa: E731
    board = [TextBox(f"player{i}", 1.0, .5, .20 + i * .02, .54, .212 + i * .02) for i in range(5)]
    assert R.stand_names(board + [big("Dawnstar", .53), big("Seraph", .41)]) == ["Seraph", "Dawnstar"]
    assert R.same_roll(["Seraph", "Dawnstar"], ["Serach", "Dawnstar", "Warden"]) and not R.same_roll(["Seraph", "Dawnstar"], ["Sovereign", "Stealth Bomber"])


def test_a_dry_run_ends_by_itself_when_nobody_rolls(play):
    b, w = play([], stop_after=10, args=("dry",))(0)
    w.troops = ["Dawnstar", "Tesla Tank", "Behemoth"]
    b.dry_run()                                    # ten rolls were asked for, one came
    assert not b.inp.posted and w.said == ["Done watching. Platooner saw 1 roll and pressed nothing."]


def test_the_tally_survives_a_restart(tmp_path):
    t = Tally(str(tmp_path / "state.json"))
    t.bought("titan", "Gold")
    t2 = Tally(str(tmp_path / "state.json"))
    assert t2.stats["bought"]["titan"] == 1 and t2.stats["versions"]["titan"] == {"Gold": 1} and t2.finds[0]["version"] == "Gold"
    (tmp_path / "state.json").write_text("[1")
    assert Tally(str(tmp_path / "state.json")).stats["rolls"] == 0


@pytest.mark.parametrize("hidden", ["Top Spent", "Top Distance", "Top Time Played"])
def test_slanted_boards_with_one_title_covered(play, hidden):
    run = play([FILLER[:3]])
    b, w = run(0)
    w.yaw, w.zoom = -0.15, 1.7
    w.covered.add(hidden)
    run()
    assert w.rolled == 1 and abs(w.yaw) < 0.01
    assert w.zoom == pytest.approx(0.85, abs=0.02) and w.tilt == 0      # the same zoom from any start


@pytest.mark.parametrize("rival", [None, "Tesla Tank", "Titan"])
def test_atlas_under_banner_then_medevac_from_roll(play, rival):
    run = play([["Gold Sovereign", "Atlas Walker", "Medevac"]])
    b, w = run(0)
    w.banner = True
    w.speed = 2.6  # the name stays hidden for longer than 1.2 s before Buy!
    real, buy, starts = w.text, b.game.buy, []

    def text():
        lines = real()
        if w.near_stand() == 1:
            assert w.tilt == 0 and all(line.text != "Atlas Walker" for line in lines)
            if rival and not w.held:  # only the fresh look at rest sees it
                lines.append(box(rival, 0.50, 0.32))
        return lines

    def attempt(want):
        assert w.near_button()
        starts.append((want.troop, want.stand))
        return buy(want)

    w.text, b.game.buy = text, attempt
    run()
    assert starts == [("atlas", 0)] * (2 if rival else 1) + [("medevac", 1)]
    assert w.got == (["Medevac"] if rival else ["Atlas Walker", "Medevac"])
    assert w.near_button() and not w.wasted and b.exit_code == 0


def test_the_tilt_is_right_with_only_one_board_in_view(play):
    run = play([FILLER[:3]])
    b, w = run(0)
    w.covered.update(["Top Distance", "Top Spent"])
    w.tilt = -500
    run()
    assert w.rolled == 1 and w.tilt == 0


def test_hidden_name_needs_a_known_stand_and_visible_names_must_win_clearly():
    buy = box("Buy!", 0.5, 0.52)
    assert not G.Game._is_at(R.read([buy]), "atlas")
    for x in (0.5, 0.54):
        lk = R.read([buy, box("Titan", x, 0.3), box("Atlas Walker", 0.55, 0.3)])
        assert not G.Game._is_at(lk, "atlas", walked_to_stand=True)


def test_roll_at_the_side_is_not_the_start_for_the_next_walk(play):
    run = play([["Titan", "Tesla Tank", "Medevac"]])
    b, w = run(0)
    b.step()
    buy = b.game.buy

    def attempt(want):
        if want.troop == "titan":
            w.x = -2.3       # missed the first stand, Roll! still in reach
            return None
        assert w.near_button()
        return buy(want)

    b.game.buy = attempt
    run()
    assert w.got == ["Medevac"]


def test_return_when_the_button_and_boards_disappear_on_a_long_walk(play):
    b, w = play([FILLER[:3]])(0)
    w.look_s = 0.28
    w.covered.update(["Roll Troops", "Top Spent", "Top Distance", "Top Time Played"])
    b.game._step(["w", "d"], 0.5)
    b.game._step(["w"], 1.7)
    b.game.go_back()
    assert w.near_button() and not w.held


@pytest.mark.parametrize("text,n", [
    ("crapper", 1), ("War Meckky Fortress", 2), ("Orbital Mechold Atlas Walker", 2), ("loverted Sergph", 1), ("Railgunner", 1),
    ("GolaT", 0), ("Gold Tit", 0), ("STOT", 0), ("TopSecret.", 0), ("erted Seraph!", 0), ("New Updotel", 0), ("bilities", 0)])
def test_only_a_real_troops_name_counts_as_known(text, n):
    assert R.troops_in(text) == n


def test_a_badly_read_name_is_looked_at_again_before_rolling(play):
    """Live: the Gold Titan was read as "GolaT" beside two good names, and the macro rolled."""
    run = play([["Orbital Uplink", "Gold Titan", "Seraph"]])
    _b, w = run(0)
    real, looks = w.text, []

    def text():
        out = real()
        if any(t.text == "Gold Titan" for t in out) and w.near_button():
            looks.append(1)
            if len(looks) <= 3:
                return [box("GolaT", t.cx, t.cy) if t.text == "Gold Titan" else t for t in out]
        return out
    w.text = text
    run()
    assert w.got == ["Gold Titan"] and len(looks) > 3


def test_a_new_troop_only_costs_a_second_look(play):
    _b, w = play([["Tesla Tank", "Snow Golem", "Seraph"]] * 4)()
    assert w.rolled == 4 and not w.got and (w.clock.now - 1000) / 4 < 7


def test_the_sharper_read_finds_the_name(play, monkeypatch):
    monkeypatch.setattr(G.Game, "broke", staticmethod(lambda lk: False))      # (the picture is a pretend one)
    run = play([["Orbital Uplink", "Titan", "Seraph"]])
    _b, w = run(0)
    real, snap = w.text, G.snap
    w.text = lambda: [box("GolaT", t.cx, t.cy) if t.text == "Titan" and w.near_button() else t for t in real()]

    def sharp():
        fr = snap()
        fr.img, fr.ocr = object(), lambda r=None, **k: real()
        return fr
    monkeypatch.setattr(G, "snap", sharp)
    monkeypatch.setattr(G.dialogs, "purchase_window", lambda *a, **k: None)
    run()
    assert w.got == ["Titan"]


def test_a_name_glued_to_its_version_in_small_letters_is_wanted():
    assert [(n.troop, n.variant) for n in R.wanted_in(box("Goldtitan", 0.5, 0.3))] == [("titan", "Gold")]
    assert [n.troop for n in R.wanted_in(box("rainbowmedevac", 0.5, 0.3))] == ["medevac"]


def _garbled(w, looks, *, extra=None):
    """The Gold Titan reads "GolaT" for the first looks from the button."""
    real, seen = w.text, []

    def text():
        out = real()
        if any(t.text == "Gold Titan" for t in out) and w.near_button():
            seen.append(1)
            if len(seen) <= looks:
                return [box("GolaT", t.cx, t.cy) if t.text == "Gold Titan" else t for t in out]
            if extra:
                return extra(len(seen), out)
        return out
    w.text = text


def test_a_badly_read_name_at_the_start_is_looked_at_again_too(play):
    b, w = play([FILLER[:3]])(0)
    w.troops = ["Orbital Uplink", "Gold Titan", "Seraph"]
    _garbled(w, 4)
    for _ in range(6):
        if b.ctl.stopped.is_set():
            break
        b.step()
    assert w.got == ["Gold Titan"]


def test_a_look_that_may_not_be_the_game_ends_nothing(play):
    b, w = play([FILLER[:3]])(0)
    w.troops = ["Orbital Uplink", "Titan", "Seraph"]
    real, n = w.text, []

    def text():
        n.append(1)
        return [t for t in real() if len(n) > 2 or t.text not in ("Rebirth", "AUTO: OFF", "FIGHT", "Roll Troops")]
    w.text = text
    assert b.game.look().marks < R.SURE_MARKS
    assert [x.troop for x in b.game.read_names()[0]] == ["titan"]


def test_a_wanted_name_first_seen_late_gets_its_second_look(play):
    b, w = play([FILLER[:3]])(0)
    w.troops = ["Orbital Uplink", "Gold Titan", "Seraph"]
    # no price, odds or rarity over it: only a second look can confirm it
    _garbled(w, 12, extra=lambda k, out: [t for t in out if t.text not in ("Divine", "1 in", "$4.5Qa") or abs(t.cx - 0.5) > 0.05])
    b.cfg["names_wait_s"] = 1.15                      # (looks take 0.1 s: the name shows as this ends)
    assert [x.troop for x in b.game.read_names()[0]] == ["titan"]


@pytest.mark.parametrize("x,z", [(0.0, -2.0), (0.8, -1.8), (-0.8, -1.8), (0.0, 0.9), (0.0, 2.3)])
def test_it_rolls_from_the_stands_side_of_the_button(play, x, z):
    """Live: from behind the button 15 of 20 rolls were unread, the names were under the FIGHT button."""
    b, w = play([FILLER[:3]] * 2)(0)
    w.follow, w.x, w.z, w.solid = True, x, z, (0.0, 0.0, 0.8)
    b.cfg["stand_at"], b.cfg["button_w"], b.cfg["stand_ok"] = [0.52, 0.585], 0.075, [0.44, 0.55, 0.60, 0.63]
    b.game.look()
    b.game.stand()
    roll = b.game.look().roll
    assert roll and abs(roll[1] - 0.585) < 0.05 and w.z > 0 and not w.held


def test_it_does_not_walk_when_it_stands_well(play):
    b, w = play([FILLER[:3]])(0)
    w.follow, w.z = True, 1.0
    b.cfg["stand_at"], b.cfg["stand_ok"] = [0.52, 0.585], [0.44, 0.55, 0.60, 0.63]
    assert b.game.stand() is False and w.z == 1.0


def test_walking_to_the_good_spot_gives_up_in_time(play):
    b, w = play([FILLER[:3]])(0)
    w.follow, w.speed = True, 0.0                      # it can't move at all
    w.z = -2.0
    b.cfg["stand_at"], b.cfg["stand_ok"] = [0.52, 0.585], [0.44, 0.55, 0.60, 0.63]
    t = w.clock.now
    b.game.stand()
    assert w.clock.now - t < 8 and not w.held


def test_it_goes_back_to_the_good_spot_after_buying(play):
    run = play([["Tesla Tank", "Titan", "Dawnstar"], FILLER[:3]])
    b, w = run(0)
    w.follow, w.z = True, 1.0
    b.cfg["stand_at"], b.cfg["stand_ok"] = [0.52, 0.585], [0.44, 0.55, 0.60, 0.63]
    run()
    assert w.got == ["Titan"] and w.rolled == 2 and abs(w.z - 1.0) < 1.3 and w.z > 0


def test_no_step_nearer_when_the_stands_are_just_empty_or_badly_read(play):
    b, w = play([FILLER[:3]])(0)
    w.extra = [box("fearn", 0.5, 0.4)]
    b._see()
    assert b.game.nearer == 0 and b.left == []


def test_three_names_run_into_one_line_are_all_read(play):
    """Live: "Battle Tank Breacher Field Medic" was dropped as too wide to be a name, and the roll counted as unread."""
    def look(names):
        return [box("FIGHT", 0.5, 0.06), box("AUTO: OFF", 0.67, 0.07), box("Your army earns $320Sx/day offline!", 0.5, 0.18, w=0.32),
                box("Rebirth", 0.05, 0.5), box("Roll!", 0.5, 0.52), box(names, 0.524, 0.32, w=0.3)]
    b, w = play([FILLER[:3]])(0)
    w.text = lambda: look("Battle Tank Breacher Field Medic")
    b.game.switched = False                              # (the wait after a switch to Roblox is over)
    t = w.clock.now
    assert b.game.read_names() == ([], 3) and w.clock.now - t < 0.5
    w.text = lambda: look("Battle Tank Gold Titan Field Medic")
    got, read = b.game.read_names()
    assert [(n.troop, n.variant) for n in got] == [("titan", "Gold")] and read == 3


def test_pushed_against_the_side_of_the_button_is_near_enough(play, monkeypatch):
    b, w = play([FILLER[:3]])(0)
    w.follow, w.speed, w.x, w.z = True, 0.0, 2.4, 1.0  # (live: 6 s of steps to the left that went nowhere)
    b.cfg["stand_at"], b.cfg["stand_ok"] = [0.52, 0.585], [0.44, 0.55, 0.60, 0.63]
    t = w.clock.now
    b.game.stand()
    assert w.clock.now - t < 2


def test_a_wanted_name_glued_to_the_next_label():
    for text, troop in (("TitanRecruit Gunner", "titan"), ("Seraph MedevacGunner", "medevac"), ("Atlas WalkerSeraph", "atlas")):
        lk = R.read([box(text, 0.5, 0.3, w=0.2)])
        assert [n.troop for n in lk.wanted] == [troop] and not lk.unclear
    lk = R.read([box("titanrecruit Gunner", 0.5, 0.3, w=0.2)])         # no capital to split at: looked at again
    assert lk.unclear and not lk.wanted


@pytest.mark.parametrize("odds,price,who", [
    ("- 1 in 60M -", "$3T", ("titan", "")), ("-Tin GOM-", "$3T", ("titan", "")), ("- 1 in 3B -", "$30T", ("titan", "Rainbow")),
    ("1 in 51.1M", "$4T", ("atlas", "")), ("- 1 in 68.8K -", "$15M", ("medevac", "")), ("1 in 480M", "$9T", ("titan", "Gold")),
    ("- 1 in 46.6M -", "$2T", None), ("- 1 in 60M -", "$4T", None), ("- 1 in 42.3M -", "$200B", None), ("1 in 361K", "$15M", None),
    ("- 1 in 60 -", "$3T", None), ("1 in", "$3T", None), ("- 1 in 30M -", "$40B", None)])
def test_who_it_is_by_odds_and_price(odds, price, who):
    assert R.by_facts(odds, price) == who


def test_a_titan_behind_the_green_line_is_bought(play):
    """Live: "Titan" stood exactly behind "Your army earns ..." and the macro rolled on."""
    run = play([["Tesla Tank", "Titan", "Seraph"]])
    b, w = run(0)
    w.covered.add("Titan")
    real, facts = w.text, {"1 in": "- 1 in 60M -", "$4.5Qa": "$3T"}

    def text():
        out = real()
        at = 0.5 + 0.75 * w.zoom * (0 - w.x) / (9 - w.z + 14.0) - w.yaw
        return [box(facts[t.text], t.cx, t.cy) if t.text in facts and abs(t.cx - at) < 0.03 else t for t in out]
    w.text = text
    run()
    assert w.got == ["Titan"] and w.wasted == 0


def test_a_read_name_goes_before_odds_and_price():
    lk = R.read([box("Seraph", 0.5, 0.3), box("- 1 in 60M -", 0.5, 0.325), box("$3T", 0.5, 0.35)])
    assert not lk.wanted


def test_glued_names_are_told_apart_by_odds_and_price():
    lk = R.read([box("titanrecruit", 0.5, 0.3), box("- 1 in 60M -", 0.5, 0.325), box("$3T", 0.5, 0.35)])
    assert [n.troop for n in lk.wanted] == ["titan"] and lk.sure


REAL = {"Tesla Tank": ("- 1 in 1.21M -", "$6B"), "Seraph": ("- 1 in 42.3M -", "$200B"), "Golden General": ("- 1 in 869K -", "$400M"),
        "Titan": ("- 1 in 60M -", "$3T"), "Medevac": ("- 1 in 68.8K -", "$15M"), "Atlas Walker": ("- 1 in 51.1M -", "$4T"),
        "Leviathan": ("- 1 in 42.2M -", "$1T")}


@pytest.mark.parametrize("odds,price,other", [
    ("- 1 in 42.3M -", "$200B", True), ("- 1 in 42.2M -", "$1T", True), ("- 1 in 60M -", "$8T", False), ("- 1 in 66M -", "$3T", False),
    ("1 in", "$1T", False), ("- 1 in 480M -", "$1T", False), ("- 1 in 869K -", "$400M", True), ("- 1 in 869K -", "$45M", False)])
def test_odds_and_price_rule_a_wanted_troop_out(odds, price, other):
    """One misread number in a wanted troop's label never rules it out."""
    assert R.not_wanted(odds, price) is other


@pytest.mark.parametrize("price,other", [("$200B", True), ("$5K", True), ("$3T", False), ("$3B", False), ("$15M", False), ("$150", False), ("$8", False)])
def test_a_price_in_billions_is_no_wanted_troops(price, other):
    assert R.other_price(price) is other


def test_in_a_storm_with_every_name_covered_it_keeps_rolling(play):
    """Live: a storm and boosts put three more lines over the names, and 12 of 20 rolls counted as unread."""
    run = play([["Tesla Tank", "Seraph", "Golden General"]] * 14 + [["Seraph", "Titan", "Leviathan"]])
    b, w = run(0)
    w.facts = REAL
    w.covered |= set(REAL)
    run()
    assert w.got == ["Titan"] and w.wasted == 0
    assert b.sched.stats["unread"] == 0


@pytest.mark.parametrize("name", ["Titan", "Medevac", "Atlas Walker"])
def test_with_real_prices_a_covered_troop_is_bought(play, name):
    run = play([["Tesla Tank", "Seraph", name], [name, "Leviathan", "Seraph"]])
    b, w = run(0)
    w.facts = REAL
    w.covered.add(name)
    run(4)
    assert w.got == [name, name] and w.wasted == 0


@pytest.mark.parametrize("lines,settled,wanted", [
    ([("- 1 in 60M -", .20), ("$3B", .225)], 0, []),                                       # its price misread, its odds not
    ([("1 in 10K", .18), ("- 1 in 60M -", .195), ("$5K", .21), ("$3T", .225)], 0, ["titan"]),
    ([("- 1 in 42.3M -", .20), ("$200B", .225)], 1, []), ([("$200B", .225)], 1, []), ([("$400M", .225)], 0, []),
    ([("-1in 1.05Mo", .20), ("O $1.5B", .225)], 1, []), ([("-1in5h1Mo", .20), ("2$250B", .225)], 1, []), ([("-1in 51.1Mo", .20), ("O $4T", .225)], 0, ["atlas"]),
    ([("- 1 in 45K -", .20), ("$5M", .225)], 1, []), ([("- 1 in 68.8Ko", .20), ("$15M", .225)], 0, ["medevac"])])
def test_what_settles_a_stand(lines, settled, wanted):
    lk = R.read([box(t, 0.5, y) for t, y in lines])
    assert len(lk.settled) == settled and [n.troop for n in lk.wanted] == wanted


def test_its_own_rarity_run_into_the_board_is_no_other_troop():
    """Live: it stood at a Medevac's Buy! and took "Mythicance" above the name for a neighbour's."""
    lk = R.read([box("Mythicance", 0.488, 0.405), box("Medevac", 0.474, 0.43), box("$15M", 0.489, 0.481), box("Buy!", 0.497, 0.565),
                 box("Tesla Tank", 0.605, 0.361)])
    assert G.Game._is_at(lk, "medevac")
    lk = R.read([box("Mythicance", 0.488, 0.405), box("Medevac", 0.474, 0.43), box("Tesla Tank", 0.54, 0.40), box("Buy!", 0.535, 0.565)])
    assert not G.Game._is_at(lk, "medevac")


@pytest.mark.parametrize("text,amount", [("SISM", 15e6), ("O SZOT", 20e12), ("SAOB", 40e9), ("$15M", 15e6), ("2$250B", 250e9), ("S250B", 250e9)])
def test_a_price_read_as_letters(text, amount):
    assert R._kind(text) == "price" and R._facts("", text)[1] == amount


def test_a_price_read_as_a_word_is_no_neighbour():
    """Live: it ran past a Medevac whose own price was read "SISM"."""
    lk = R.read([box("Medevac", 0.47, 0.44), box("SISM", 0.5, 0.50), box("Dawnstar", 0.61, 0.44), box("Buy!", 0.49, 0.565)])
    assert G.Game._is_at(lk, "medevac")


def test_a_troop_behind_the_games_message_is_bought_by_its_price(play):
    """Live: "You rolled a Divine Frozen Leviathan!" stood over an Atlas Walker; only its $4T showed."""
    run = play([["Seraph", "Atlas Walker", "Leviathan"]])
    b, w = run(0)
    w.facts = dict(REAL, **{"Atlas Walker": ("x", "$4T")})
    w.covered.add("Atlas Walker")
    run()
    assert w.got == ["Atlas Walker"] and w.wasted == 0


def test_another_troop_with_such_a_price_is_left_alone():
    assert not R.read([box("Seraph", 0.5, 0.30), box("$4T", 0.5, 0.35)]).likely
    assert not R.read([box("- 1 in 42.2M -", 0.5, 0.325), box("$4T", 0.5, 0.35)]).likely
    assert R.read([box("$4T", 0.5, 0.35)]).likely[0].troop == "atlas"


def _message_over(w, name, price):
    """The game's message stands over a troop's name: its price shows, badly read. Close up the name is free."""
    w.facts = dict(REAL, **{name: ("x", price)})
    real = w.text

    def text():
        w.covered.discard(name) if abs(w.z) > 2 or abs(w.x) > 2 else w.covered.add(name)
        return real()
    w.text = text


def test_a_price_misread_for_another_wanted_troops(play):
    """"$4T" read "$3T": it goes for a Titan, and the name on the way says Atlas Walker."""
    run = play([["Seraph", "Leviathan", "Atlas Walker"]])
    b, w = run(0)
    _message_over(w, "Atlas Walker", "$3T")
    run()
    assert w.got == ["Atlas Walker"] and b.sched.stats["bought"]["atlas"] == 1 and b.sched.stats["missed"] == 0


def test_another_troop_with_a_wanted_ones_price_is_not_bought(play):
    run = play([["Seraph", "Leviathan", "Golden General"]] * 5)
    b, w = run(0)
    _message_over(w, "Golden General", "$3T")
    run()
    assert w.got == [] and b.sched.stats["missed"] == 0 and b.sched.stats["rolls"] == 5


def test_its_own_badly_read_lines_do_not_keep_it_from_buying():
    """Live: "1 in 60M" of the Titan it stood at came out as a word, and it walked on."""
    buy = box("Buy!", 0.56, 0.635)
    near = [box("Titan", 0.561, 0.556), box("olinGOMo", 0.56, 0.58), box("SP Howitzer", 0.44, 0.52)]
    assert G.Game._is_at(R.read([buy, *near]), "titan")
    assert G.Game._is_at(R.read([buy, *near[1:]]), "titan", walked_to_stand=True)            # its name not read at all
    assert not G.Game._is_at(R.read([buy, *near[1:], box("Sky Fortress", 0.60, 0.55)]), "titan", walked_to_stand=True)


def test_a_wanted_name_run_into_the_next_does_not_settle_its_stand():
    """Live: "Atlas Wallorbital Mech" was taken for an Orbital Mech on both stands, and the Atlas Walker rolled past."""
    lk = R.read([box("Atlas Wallorbital Mech", 0.44, 0.229, w=0.14), box("-1th511Mo", 0.4, 0.251), box("S4T", 0.411, 0.279),
                 box("oTin 46.6Mo", 0.48, 0.259), box("$2T", 0.49, 0.285)])
    assert [n.troop for n in lk.likely] == ["atlas"] and not any(abs(x - 0.41) < 0.06 for x in lk.settled)
    assert R.one_troop("Gold Orbital Mech") and R.one_troop("Seraph.") and not R.one_troop("Atlas Walorbital Mech")


EVENT = [("Christmas Event", 0.461, 0.313), ("EARN THIS UNIT", 0.363, 0.657), ("32/ 100 wins", 0.365, 0.705),
         ("Defeat Rimebell in Zone 14", 0.593, 0.523), ("PLAY", 0.593, 0.696)]


def test_the_event_window_is_known_by_all_its_parts():
    event = lambda said: R.read([box(*t, h=0.03) for t in said]).event                                         # noqa: E731
    assert event(EVENT)[1] == pytest.approx(0.313)
    for gone in ("Christmas Event", "PLAY"):
        assert event([t for t in EVENT if t[0] != gone]) is None
    assert event(EVENT + [("49 Robux", 0.5, 0.6)]) is None and event(EVENT + [("Buy", 0.5, 0.6)]) is None


@pytest.mark.parametrize("closes", [True, False])
def test_the_event_window_is_closed_with_its_x(play, closes):
    """Live: it opened by itself and the macro stopped."""
    run = play([["Titan", "Tesla Tank", "Seraph"]])
    b, w = run(0)
    clicks, real = [], w.text
    w.text = lambda: [box(*t, h=0.03) for t in EVENT] if not (clicks and closes) else real()
    G.event_x, keep = (lambda fr, x, y: (0.708, 0.317)), G.event_x
    b.inp.to_points = lambda x, y, W, H: (x * 1512, y * 982)
    b.inp.click = lambda x, y, what="", **k: clicks.append(what)
    try:
        run(30)
    finally:
        G.event_x = keep
    assert set(clicks) == {"event window X"} and len(clicks) == (1 if closes else 3)
    assert w.got == (["Titan"] if closes else []) and (closes or b.ctl.stopped.is_set())


def test_the_event_windows_x_is_found_by_its_looks():
    img = np.full((1964, 3024, 3), 60, np.uint8)
    img[560:690, 1000:2230] = (40, 35, 130)                                                                     # the title bar
    assert G.event_x(types.SimpleNamespace(img=img, W=3024, H=1964), 0.6, 0.317) is None
    img[562:694, 2076:2208] = (28, 20, 17)                                                                       # a dark frame around it
    img[566:690, 2080:2204] = (142, 77, 200)
    for sign in ("R$", "S", "+"):                                                                               # (never anything but an X)
        other = img.copy()
        cv2.putText(other, sign, (2100, 660), cv2.FONT_HERSHEY_SIMPLEX, 2.4 if len(sign) < 2 else 1.6, (255, 255, 255), 14)
        assert G.event_x(types.SimpleNamespace(img=other, W=3024, H=1964), 0.6, 0.317) is None
    cv2.putText(img, "X", (2105, 665), cv2.FONT_HERSHEY_SIMPLEX, 3, (255, 255, 255), 14)
    assert G.event_x(types.SimpleNamespace(img=img, W=3024, H=1964), 0.6, 0.317) == pytest.approx((0.708, 0.32), abs=0.01)


def test_windows_that_keep_coming_back_stop_it(play):
    b, _w = play([["Titan", "Tesla Tank", "Seraph"]])(0)
    for _ in range(5):
        b.game._not_again()
    with pytest.raises(G.Stuck):
        b.game._not_again()


def test_the_event_windows_real_x_is_found():
    """Live, at full size: pink at the top, red at the bottom (the pink part alone looked too flat)."""
    f = os.path.join(os.path.dirname(__file__), "fixtures", "army_event_x.png")
    if not os.path.exists(f):
        pytest.skip("no fixture")
    img, cut = np.zeros((1964, 3024, 3), np.uint8), cv2.imread(f)
    img[526:526 + cut.shape[0], 1819:1819 + cut.shape[1]] = cut
    assert G.event_x(types.SimpleNamespace(img=img, W=3024, H=1964), 0.6017, 0.3131) == pytest.approx((0.708, 0.32), abs=0.01)


def test_a_medevac_run_into_its_neighbour_is_bought_by_its_odds():
    """Live: "Medevatleavy Gunship" counted as two troops it knows, and the Medevac rolled past."""
    line = [box("Leviathan", 0.491, 0.24), box("Medevatleavy Gunship", 0.64, 0.316, w=0.16)]
    lk = R.read(line)
    assert lk.unclear and not lk.wanted
    lk = R.read(line + [box("Mythic", 0.583, 0.295), box("1 in 68.8K-", 0.585, 0.349), box("-1in 5.84K.= tayed", 0.678, 0.34)])
    assert [(n.troop, round(n.x, 3)) for n in lk.wanted] == [("medevac", 0.585)] and lk.sure == {0}
    lk = R.read([box("Phantom Tank Heavy Gunship", 0.64, 0.316, w=0.16), box("1 in 68.8K-", 0.585, 0.349)])
    assert not lk.wanted and not lk.unclear


@pytest.mark.parametrize("xs, buy, right, middle", [      # live, 2026-12-31: a Medevac on the right, its name unread
    ((0.43, 0.53, 0.53, 0.54, 0.65, 0.65), 0.55, False, True), ((0.33, 0.45, 0.59), 0.47, False, True),
    ((0.30, 0.30, 0.42, 0.59), 0.56, True, False)])
def test_whose_buy_it_is_by_the_order_of_the_three(xs, buy, right, middle):
    lk = types.SimpleNamespace(wanted=[], rivals=[(x, 0.44, False, False) for x in xs])
    assert (abs(G.by_order(lk, 1) - buy) < 0.05) is right and (abs(G.by_order(lk, 0) - buy) < 0.05) is middle


def test_two_labels_do_not_tell_the_order():
    lk = types.SimpleNamespace(wanted=[], rivals=[(x, 0.38, False, False) for x in (0.3, 0.27, 0.27, 0.44)])
    assert G.by_order(lk, 1) is None and G.by_order(lk, None) is None


def test_a_name_read_in_two_pieces_is_not_two_stands():
    lk = types.SimpleNamespace(wanted=[], rivals=[(x, 0.4, False, False) for x in (0.34, 0.42, 0.55)])
    assert G.by_order(lk, 0) is None


def test_a_titan_run_into_a_cut_off_neighbour_is_bought_by_its_odds():
    lk = R.read([box("Titanrecr", 0.5, 0.25, w=0.1), box("- 1 in 60M -", 0.49, 0.28)])
    assert [n.troop for n in lk.wanted] == ["titan"]


@pytest.mark.parametrize("x,y", [(0.615, 0.568), (0.633, 0.56), (0.675, 0.56), (0.602, 0.508)])
def test_it_gets_back_round_a_stand_in_its_way(play, x, y):
    """Live: behind the left stand it went right, against the stand, a step back, and forward into the same spot, until
    it gave up. (x, y): where "Roll Troops" shows; going right moves it left, going back moves it up."""
    b, w = play([FILLER[:3]])(0)
    g, at = b.game, [x, y]
    stand = lambda u, v: 0.54 < u < 0.60 and 0.53 < v < 0.75                                                    # noqa: E731

    def hold(keys, seconds):
        for _ in range(int(seconds / 0.01)):
            u = at[0] + 0.0021 * (("a" in keys) - ("d" in keys))
            v = at[1] + 0.0015 * (("w" in keys) - ("s" in keys))
            if not stand(u, v):
                at[:] = u, v
        w.clock.now += seconds

    def look(safe=True):
        w.clock.now += 0.1
        roll = tuple(at) if abs(at[0] - 0.52) < 0.04 and abs(at[1] - 0.5635) < 0.08 else None
        return types.SimpleNamespace(hud=True, roll=roll, button=tuple(at))

    b.cfg.update(x_per_s=0.21, y_per_s=0.15, me=[0.50, 0.53], button_w=0.085)
    g.path.clear()
    g.home, g._ready, g.look, g.inp.hold = (0.52, 0.5635), lambda: None, look, hold
    t = w.clock.now
    g.go_back()
    assert w.clock.now - t < 8


def test_it_gets_out_from_behind_the_sign(play):
    """Live: hidden behind the sign, steps back never got it past: forward round it did."""
    b, w = play([FILLER[:3]])(0)
    g, at = b.game, [0.70, 0.50]
    b.cfg.update(x_per_s=0.21, y_per_s=0.15, me=[0.50, 0.53], button_w=0.085)

    def hold(keys, seconds):
        for _ in range(int(seconds / 0.01)):
            u = at[0] + 0.0021 * (("a" in keys) - ("d" in keys))
            v = at[1] + 0.0015 * (("w" in keys) - ("s" in keys))
            if not (0.64 < u < 0.69 and 0.30 < v < 0.55):
                at[:] = u, v
        w.clock.now += seconds

    def look(safe=True):
        w.clock.now += 0.1
        roll = tuple(at) if abs(at[0] - 0.56) < 0.04 and abs(at[1] - 0.47) < 0.06 else None
        return types.SimpleNamespace(hud=True, roll=roll, button=tuple(at))

    g.path.clear()
    g.home, g._ready, g.look, g.inp.hold = (0.56, 0.47), lambda: None, look, hold
    g.go_back()


def test_a_purchase_without_its_message_counts_by_its_empty_stand(play):
    run = play([["Titan", "Sniper", "Tank"], FILLER[:3]])
    run(0)[1].covered = {"Purchased Titan!"}
    b, w = run(0)
    text = w.text
    w.text = lambda: [t for t in text() if not t.text.startswith("Purchased")]
    run()
    assert w.got == ["Titan"] and b.sched.stats["bought"]["titan"] == 1


def test_an_e_that_bought_nothing_is_not_counted(play):
    """Live, 2026-12-31: its name and Buy! went out of view, that was counted, and the same troops were still up."""
    run = play([["Titan", "Sniper", "Tank"], FILLER[:3]])
    b, w = run(0)
    press, text, tries = w.press_e, w.text, []

    def deaf():
        if w.near_stand() is None:
            return press()
        tries.append(w.clock.now)
    w.press_e = deaf
    w.text = lambda: [t for t in text() if not (tries and w.clock.now - tries[-1] < 1.5 and t.text in ("Titan", "Buy!"))]
    run()
    assert len(tries) == 2 and not w.got and b.sched.stats["bought"]["titan"] == 0


@pytest.mark.parametrize("stand", [-1, 0, 1])
def test_level_with_the_stands_it_only_goes_sideways(play, stand):
    b, _ = play([FILLER[:3]])(0)
    for x in (0.2, 0.5, 0.8):
        assert "w" in b.game._steer(x, False, stand) and "w" not in b.game._steer(x, True, stand)
        assert b.game._steer(x, True, stand)


def test_a_message_still_up_is_not_a_new_purchase(play):
    b, w = play([FILLER[:3]])(0)
    w.extra = [box("Purchased Titan!", 0.5, 0.19)]
    b.game.look()
    assert "titan" in b.game.words
    b.game.words.clear()
    b.game.look()
    assert not b.game.words


def test_a_message_that_comes_late_still_counts(play):
    run = play([["Titan", "Sniper", "Tank"], FILLER[:3]])
    b, w = run(0)
    b.game._bought = lambda *a: None
    run()
    assert w.got == ["Titan"] and b.sched.stats["bought"]["titan"] == 1


def test_the_same_troop_on_the_next_stand_is_not_the_bought_one(play):
    b, w = play([FILLER[:3]])(0)
    w.troops = [None, "Titan", "Sniper"]
    lk = b.game.look()
    assert b.game.still_up(next(n for n in lk.wanted)) is True
    from dataclasses import replace
    assert b.game.still_up(replace(lk.wanted[0], x=lk.wanted[0].x - 0.14)) is False


def test_the_message_of_one_titan_does_not_count_for_the_next(play):
    run = play([["Titan", "Sniper", "Titan"], FILLER[:3]])
    b, w = run(0)
    press = w.press_e
    w.press_e = lambda: None if w.near_stand() is not None and w.got else press()
    run()
    assert w.got == ["Titan"] and b.sched.stats["bought"]["titan"] == 1


def test_a_gold_leviathan_with_a_titans_price_is_not_guessed():
    """Live, 2027-01-01: its name had run into the next one, and it costs $3T too."""
    w = R.Name("titan", "", 0.45, 0.2, guess=True)
    assert R.other_odds("-1 in 338M-", w)
    for own in ("- 1 in 60M -", "Tin GOM", "oTin SOMO", "-1 in 50M-", "1 in", "-1 in 6"):
        assert not R.other_odds(own, w), own


def test_a_covered_troop_with_a_titans_price_and_other_odds_is_rolled_past(play):
    run = play([["Gold Leviathan", "Sniper", "Tank"], FILLER[:3]])
    b, w = run(0)
    w.facts = {"Gold Leviathan": ("- 1 in 338M -", "$3T")}
    w.covered = {"Gold Leviathan"}
    run()
    assert not w.got and w.rolled == 2


def test_a_wrong_guess_is_bought_once_and_not_counted(play):
    run = play([["Gold Leviathan", "Sniper", "Tank"], FILLER[:3]])
    b, w = run(0)
    w.facts, w.covered = {"Gold Leviathan": ("1 in", "$3T")}, {"Gold Leviathan"}
    run()
    assert len(w.got) <= 1 and w.wasted == 0 and w.rolled == 2
    assert b.sched.stats["bought"]["titan"] == 0


def test_a_zigzag_is_walked_back_straight(play):
    b, w = play([FILLER[:3]])(0)
    g = b.game
    w.z, w.x = 6.0, 3.0
    g.path[:] = [(["w"], 0.43)] + [(["a"], 0.3), (["d"], 0.35)] * 4
    t = w.clock.now
    g.go_back()
    assert w.near_button() and w.clock.now - t < 3.0


def test_a_lost_dot_in_the_odds_does_not_rule_a_medevac_out():
    w = R.Name("medevac", "", 0.45, 0.2, guess=True)
    assert not R.other_odds("- 1 in 688K -", w) and not R.other_odds("- 1 in 8.8K -", w)


def test_any_sign_of_a_purchase_window_counts_as_one(play, monkeypatch):
    """Even on a capture with nothing of the game, at the very first look."""
    b, w = play([FILLER[:3]])(0)
    closed = []
    w.text = lambda: [box("no purchase window here", 0.5, 0.5)]
    monkeypatch.setattr(G.dialogs, "purchase_window", lambda fr, cues=None: types.SimpleNamespace(x_point=None))
    monkeypatch.setattr(b.game, "_close_purchase", closed.append)
    with pytest.raises(G.NeedRecovery):
        b.game.look()
    assert len(closed) == 1 and not w.held


def test_it_waits_for_robloxs_own_screen_after_the_switch(play, monkeypatch):
    b, w = play([FILLER[:3]])(0)
    for again in (lambda: None, b.game.invalidate_home):         # at the start, and after a pause or an unlock
        again()
        t = w.clock.now
        b.game.look()
        assert w.clock.now - t >= 1.0
        t = w.clock.now
        b.game.look()
        assert w.clock.now - t < 0.5


def test_a_price_without_its_letter_rules_no_troop_out():
    """Live, 2027-01-01: an Atlas Walker fading in, its name unread, "1 in 54M" and "$4" | "T": rolled past."""
    assert not R.not_wanted("•1in 54M-", "S4") and not R.not_wanted("-1 in 54M-", "$4")
    assert R.not_wanted("- 1 in 3 -", "$120") and R.not_wanted("- 1 in 54.2K -", "$2.5M")


def test_a_purchase_window_missed_in_one_look_is_not_closed(play, monkeypatch):
    b, w = play([FILLER[:3]])(0)
    clicks, looks = [], iter([1, None, 1, 1, 1, 1, 1] + [1] * 40)
    monkeypatch.setattr(dialogs, "purchase_window",
                        lambda fr, cues="": types.SimpleNamespace(x_point=(0.62, 0.3)) if next(looks) else None)
    monkeypatch.setattr(b.inp, "click", lambda x, y, what="": clicks.append(what))
    fr = types.SimpleNamespace(text=[], W=1, H=1, ts=0.0, roblox=True, img=None)
    with pytest.raises(G.Stuck):
        b.game._close_purchase(fr)
    assert set(clicks) == {"purchase window X"}


@pytest.mark.parametrize("read, is_", [
    ("$1.5B:Ployad", "$1.5B"), ("$1.5BPloyad", "$1.5B"), ("1.5B: Ployed", "1.5B: Ployed"), ("-$1.2\u0e3f", "$1.2B"), ("$1:5B.=", "$1.5B"),
    (".$200B", "$200B"), ("$240M.", "$240M"), ("-Tin G\u043eM-", "-Tin GoM-"), ("Atlas Walker", "Atlas Walker"), ("$4.5Qa", "$4.5Qa"),
    ("Your army earns $1.72Sp/day offline!", "Your army earns $1.72Sp/day offline!")])
def test_lines_as_they_were_read_live_are_put_right(read, is_):
    assert R.tidy(read) == is_


def test_a_clean_price_of_another_troop_settles_it():
    """Live: a Gold Railgun Tank, 1 in 570K and $240M, made the camera tilt each time: a Gold Medevac is 1 in 550K."""
    assert R.not_wanted("o1in 570Ko", "$240M") and not R.not_wanted("-1 in 550K-", "$240M") and not R.not_wanted("-1 in 570K-", "$45M")


def test_with_its_name_right_over_buy_it_does_not_look_twice(play):
    run = play([["Titan", "Sniper", "Tank"], FILLER[:3]])
    b, w = run(0)
    seen, press, look = [], b.game._press, b.game.look

    def counted(*a, **k):
        seen.append("look")
        return look(*a, **k)
    b.game.look = counted
    b.game._press = lambda lk, prompt: (seen.append((prompt, lk is b.game.seen)), press(lk, prompt))
    run()
    assert w.got == ["Titan"] and ("Buy!", True) in seen


def test_which_prices_settle_a_stand():
    for p in ("$1.5B", "$400M", "$600M", "$240M", "$2T", "$1T", "$2.5T", "$800", "$300K", "$20T", "$8M", "$36M"):
        assert R.price_of_other(p) is (p != "$800"), p       # (without its letter it may be half a price)
    for p in ("$3T", "$4T", "$6T", "$5T", "$9T", "$12T", "$30T", "$15M", "$18M", "$45M", "$65M", "$150M", "$3B", "$4B", "$12B", "$4", "S3T", "$40T"):
        assert not R.price_of_other(p), p


def test_prices_settle_a_roll_whose_names_ran_into_each_other(play):
    """Live: three names in one unreadable line, and every price clear. It tilted the camera for 3 s each time."""
    b, w = play([FILLER[:3]])(0)
    w.text = lambda: [box("FIGHT", 0.5, 0.06), box("AUTO: OFF", 0.67, 0.07), box("Your army earns $320Sx/day offline!", 0.5, 0.18, w=0.32),
                      box("Rebirth", 0.05, 0.5), box("Roll!", 0.5, 0.52), box("Dawnstarld Gomoldm Tk", 0.53, 0.30, w=0.2),
                      box("$250B", 0.44, 0.35), box("$1.2B", 0.53, 0.35), box("$1.5B", 0.62, 0.35)]
    b.game.switched, t = False, w.clock.now
    assert b.game.read_names()[0] == [] and w.clock.now - t < 0.8 and b.game.tilted == 0


def test_a_wanted_price_under_a_readable_name_is_no_quick_guess():
    """Live: "Gold LevfathAffas Walker" over a Gold Leviathan's $3T and an Atlas Walker."""
    near = R.read([box("Gold Levfath Sky", 0.46, 0.25, w=0.12), box("$3T", 0.44, 0.31)])
    bare = R.read([box("$3T", 0.44, 0.24)])
    assert [w.named for w in near.likely] == [True] and [w.named for w in bare.likely] == [False]


def test_odds_a_digit_off_do_not_hide_a_titan():
    t = R.Name("titan", "", 0.45, 0.2, guess=True)
    assert R.misread_odds("-1 in 50M-", t) and R.misread_odds("-Tin GoM-", t) and not R.misread_odds("-1 in 42.2M-", t) and not R.misread_odds("-1 in 338M-", t)


def test_one_look_at_a_price_settles_nothing(play):
    """A Gold Atlas Walker's $12T with its 1 covered for a moment reads $2T, in every reading of that look."""
    b, w = play([FILLER[:3]])(0)
    looks = []

    def text():
        looks.append(1)
        return [box("FIGHT", 0.5, 0.06), box("AUTO: OFF", 0.67, 0.07), box("Your army earns $320Sx/day offline!", 0.5, 0.18, w=0.32),
                box("Rebirth", 0.05, 0.5), box("Roll!", 0.5, 0.52), box("Dawnstarld Gomoldm Tk", 0.53, 0.30, w=0.2),
                box("$250B", 0.44, 0.35), box("$2T" if len(looks) == 1 else "$12T", 0.53, 0.35), box("$1.5B", 0.62, 0.35)]
    w.text = text
    b.game.switched = False
    assert [x.troop for x in b.game.read_names()[0]] == ["atlas"]


def test_no_e_when_the_prompt_went_while_it_looked_again(play, monkeypatch):
    b, w = play([FILLER[:3]])(0)
    b.game.switched = False
    lk = b.game.look()
    assert lk.roll
    monkeypatch.setattr(b.game, "_ready", lambda: setattr(b.game, "seen", replace(lk, roll=None)))
    sent = []
    monkeypatch.setattr(b.game.inp, "press_prompt", lambda *a: sent.append(a))
    with pytest.raises(NeedRecovery):
        b.game._press(lk, "Roll!")
    assert not sent


def test_a_one_read_as_a_letter_in_a_price():
    assert [R.tidy(t) for t in ("$IT", "$lT", '"$IT', "$I.5B", "$1T")] == ["$1T", "$1T", "$1T", "$1.5B", "$1T"]
    assert R.price_of_other(R.tidy("$IT"))
    assert R.by_price(R.tidy("$I2T")) == ("atlas", "Gold") and not R.price_of_other(R.tidy("$I2T"))
    assert R.tidy("Infantry IT") == "Infantry IT"


def test_a_garbled_name_without_a_price_gets_a_look_from_higher_up(play):
    """Live: a Gold Titan read "GOLu vucun", its price behind the game's green line, was rolled past."""
    b, w = play([FILLER[:3]])(0)
    looks = []

    def text():
        looks.append(1)
        base = [box("FIGHT", 0.5, 0.06), box("AUTO: OFF", 0.67, 0.07), box("Your army earns $320Sx/day offline!", 0.5, 0.18, w=0.32),
                box("Rebirth", 0.05, 0.5), box("Roll!", 0.5, 0.52), box("Armored Train", 0.53, 0.27), box("$25B", 0.53, 0.33),
                box("Sovereign", 0.64, 0.25), box("$500B", 0.64, 0.31)]
        return base + ([box("Gold Titan", 0.42, 0.24), box("- 1 in 480M -", 0.42, 0.27), box("$9T", 0.42, 0.30)] if b.game.tilted
                       else [box("GOLu vucun", 0.42, 0.14), box("Divine", 0.42, 0.115)] if len(looks) < 3 else [box("Gol", 0.38, 0.136, w=0.03)])
    w.text = text
    b.game.switched = False
    assert [(x.variant, x.troop) for x in b.game.read_names()[0]] == [("Gold", "titan")] and b.game.tilted == 0


def test_a_troop_met_on_the_way_to_a_guess_leaves_the_guess_to_do(play, monkeypatch):
    """Live: bound for a $3T (a Titan) it came to the Medevac beside it, bought that, and then looked for the Medevac again."""
    b, w = play([FILLER[:3]])(0)
    titan = R.Name("titan", "", 0.54, 0.2, stand=0, guess=True)
    medevac = R.Name("medevac", "", 0.45, 0.3, stand=-1)
    b.left, tried = [titan, medevac], []

    def buy(want):
        tried.append(want.troop)
        b.game.want = replace(want, troop="medevac", guess=False) if len(tried) == 1 else replace(want, guess=False)
        b.game.confirmed, b.game.pressed = "message", True
        return ""
    monkeypatch.setattr(b.game, "buy", buy)
    monkeypatch.setattr(b.game, "go_back", lambda: None)
    b._buy(b.left[0])
    assert [x.troop for x in b.left] == ["titan"]
    b._buy(b.left[0])
    assert tried == ["titan", "titan"] and b.left == []


@pytest.mark.parametrize("met, still", [("medevac", ["titan"]), ("atlas", [])])
def test_an_unlisted_troop_met_on_the_way_to_a_guess(play, met, still):
    """A Medevac is never the stand with $3T on it. An Atlas Walker can be: its $4T was read as $3T (live)."""
    b, _w = play([FILLER[:3]])(0)
    b.left = [R.Name("titan", "", 0.54, 0.2, stand=0, guess=True)]
    b._count(b._met(R.Name(met, "", 0.45, 0.3, stand=-1)), "", "its message")
    assert [x.troop for x in b.left] == still


def test_a_buy_seen_only_on_the_move_gets_no_e(play):
    """Live: "Buy!" was read while walking, and the E after it landed on "Roll!". A Gold Titan was rolled away."""
    b, w = play([["Dawnstar", "Titan", "Seraph"]])(0)
    real = w.text
    rolled = []

    def text():
        out = real()
        if not w.held & {KEY[k] for k in "wasd"}:        # standing still: the prompt is the Roll button's
            out = [t for t in out if t.text != "Buy!"] + ([] if any(t.text == "Roll!" for t in out) else [box("Roll!", 0.5, 0.52)])
        return out
    w.text, w.troops, w.up_at = text, ["Dawnstar", "Titan", "Seraph"], None
    w.press_e = lambda: rolled.append(1)
    b.game.switched = False
    assert b.game.buy(R.Name("titan", "", 0.5, 0.25, stand=0)) is None
    assert rolled == [] and not b.game.pressed


def test_three_places_tell_which_stand(play):
    """Live: only a Titan's name was read, the other two stands known by their prices; it walked to the middle one."""
    b, _w = play([FILLER[:3]])(0)
    b.game.mid = 0.53
    titan = R.Name("titan", "", 0.56, 0.2)
    assert [t.stand for t in b.game.targets([titan], [], [0.39, 0.48])] == [1]
    assert [t.stand for t in b.game.targets([titan], [{"x": 0.49}], [0.65])] == [0]
    assert [t.stand for t in b.game.targets([titan], [], [0.39])] == [0]           # two places: by the boards, as before


def test_pushing_at_the_button_is_noticed_while_its_words_jitter(play):
    b, _w = play([FILLER[:3]])(0)
    a = R.Look(button=(0.542, 0.524), roll=(0.541, 0.574))
    assert b.game._stood(a, R.Look(button=(0.562, 0.527)), ["w"])                  # the prompt unread, the words 0.02 to the side
    assert b.game._stood(R.Look(roll=(0.541, 0.574)), R.Look(button=(0.56, 0.5), roll=(0.55, 0.575)), ["w"])
    assert not b.game._stood(a, R.Look(button=(0.542, 0.56)), ["w"]) and not b.game._stood(a, R.Look(button=(0.562, 0.524)), ["a"])
    assert not b.game._stood(a, R.Look(), ["w"])


def test_a_slide_past_a_stand_is_walked_back(play):
    """Live: it slid past an Atlas Walker, the camera stuck behind it showed nothing, and it walked on forward, blind."""
    run = play([["Dawnstar", "Atlas Walker", "Seraph"]])
    b, w = run(0)
    real, post, slid = w.text, w.post, []

    def after(desc):
        before = set(w.held)
        post(desc)
        if before and not w.held and w.near_stand() == 1 and not slid:
            slid.append(1)
            w.z = 18.0                                   # past it

    def text():
        out = real()
        return [t for t in out if t.text in ("FIGHT", "AUTO: OFF", "Rebirth") or "offline" in t.text] if w.z > 11 else out
    w.post, w.text = after, text
    run()
    assert slid and w.got == ["Atlas Walker"] and w.near_button() and b.exit_code == 0


def test_behind_the_stands_it_backs_out_first(play):
    b, w = play([FILLER[:3]])(0)
    real = w.text
    w.text = lambda: [t for t in real() if t.text in ("FIGHT", "AUTO: OFF", "Rebirth") or "offline" in t.text] if w.z > 11 else real()
    w.z, b.game.past, b.game.switched, far = 16.0, True, False, []
    step = w.move
    w.move = lambda dt: (step(dt), far.append(w.z))
    b.game.go_back()
    assert w.near_button() and max(far) <= 16.0 and not b.game.past


@pytest.mark.parametrize("cash", ["0", None, "150T", "289T"])
def test_without_the_cash_for_it_buy_is_never_pressed(play, cash):
    """Live (2027-01-01): with $0, E on "Buy!" opened a Robux window for the troop."""
    run = play([["Dawnstar", "Atlas Walker", "Seraph"]])
    b, w = run(0)
    w.cash, pressed, press = cash, [], b.game.inp.press_prompt      # (the money, from here on)
    b.game.inp.press_prompt = lambda p, *a: (pressed.append(p), press(p, *a))
    run()
    assert w.got == [] and "Buy!" not in pressed and b.exit_code == 4 and "cash" in b.ctl.reason


def test_the_players_money():
    assert R.cash("289Sx") == 289e21 and R.cash("1.72Sp") == 1.72e24 and R.cash("$ 4T") == 4e12
    assert R.cash("76.55x") == 76.5e21 and R.cash("2895X") == 289e21 and R.cash("1.725p") == 1.72e24      # (the S read as a 5: live)
    assert all(R.cash(t) is None for t in ("0", "+", "289S", "B Build", "3.49K left"))


def test_a_turned_camera_is_put_right_at_every_roll(play):
    """The owner, 2027-01-01: the camera should keep moving to the right angle, wherever it starts."""
    b, w = play([FILLER[:3], ["Dawnstar", "Titan", "Seraph"], FILLER[:3]])(0)
    b.game.squared = True                                # (it takes the camera for straight)
    w.yaw = 0.06
    b.game.stand = lambda: False
    b.game.roll()
    assert abs(w.yaw) < 0.03


def test_hidden_boards_are_no_proof_of_a_straight_camera(play):
    b, _w = play([FILLER[:3]])(0)
    g, drags = b.game, []
    g._drag = lambda dx, dy: drags.append(dx)
    col = lambda x: types.SimpleNamespace(x=x, y=0.3, kinds={"price"})
    for xs, way in (((0.432, 0.517, 0.637), 1), ((0.387, 0.48, 0.545), -1), ((0.444, 0.547, 0.654), 0), ((0.44, 0.55), 0)):
        g.look = lambda xs=xs: types.SimpleNamespace(columns=[col(x) for x in xs])
        assert (g._by_stands() > 0) - (g._by_stands() < 0) == way


def test_it_goes_round_the_button_without_walking_into_it(play):
    g = play([FILLER[:3]])(0)[0].game
    at = lambda x, y: types.SimpleNamespace(button=(x, y))
    g.middle = True
    assert g._round_button(["w"], at(0.55, 0.53)) == ["w", "a"] and g._round_button(["w"], at(0.47, 0.53)) == ["w", "d"]
    assert g._round_button(["w"], at(0.60, 0.53)) == ["w"] and g._round_button(["w", "d"], at(0.60, 0.53)) == ["w"]
    assert g._round_button(["w"], at(0.55, 0.62)) == ["w"] and g._round_button(["w"], types.SimpleNamespace(button=None)) == ["w"]
    assert g._round_button(["d"], at(0.55, 0.53)) == ["d"]
    g.middle = False
    assert g._round_button(["w", "d"], at(0.60, 0.53)) == ["w", "d"]


def test_a_lone_zero_is_no_cash_and_a_misread_amount_is(play):
    """Live: "$76.5Sx" read as "76.55x" stopped a run for want of cash, with an Atlas Walker up."""
    import cv2
    import numpy as np
    from macros.capture import Frame
    for text, size, none in (("0", 3.4, True), ("76.5Sx", 2.3, False), ("289Sx", 2.3, False), ("", 1, None)):
        img = np.zeros((1964, 3024, 3), np.uint8)
        cv2.putText(img, text, (200, 1890), cv2.FONT_HERSHEY_SIMPLEX, size, (60, 230, 120), 14)
        if text == "0":                                  # (green soldiers behind it)
            cv2.rectangle(img, (330, 1775), (360, 1835), (60, 230, 120), -1)
            cv2.rectangle(img, (420, 1780), (440, 1830), (60, 230, 120), -1)
        assert G.Game.broke(types.SimpleNamespace(frame=Frame(img, 0.0))) is none, text


def test_one_misread_title_does_not_turn_the_camera(play):
    g, drags, slopes = play([FILLER[:3]])(0)[0].game, [], [0.10, 0.0, 0.0]
    g._drag, g._boards = lambda dx, dy: drags.append(dx), lambda k: True
    g.look = lambda *a: types.SimpleNamespace(slope=slopes.pop(0) if len(slopes) > 1 else slopes[0])
    g._straighten()
    assert not drags
    slopes[:] = [0.10, 0.10, 0.0]
    g._straighten()
    assert len(drags) == 1 and drags[0] < 0


def test_with_every_board_hidden_it_goes_by_the_stands(play):
    g, drags, steps = play([FILLER[:3]])(0)[0].game, [], [100.0, 100.0, 0.0]
    g._drag, g._by_stands, g._level = lambda dx, dy: drags.append(dx), lambda: steps.pop(0), lambda: None
    first = []
    g._until = lambda test, wait, each=None: first.append(1) or (object() if len(first) == 1 else None)
    g.square()
    assert drags == [100.0, 100.0] and g.squared and not g.sure


def test_from_beside_a_stand_the_camera_is_not_turned_to_the_boards(play):
    g, drags, held = play([FILLER[:3]])(0)[0].game, [], []
    g._drag, g._ready = lambda dx, dy: drags.append(dx), lambda: None
    g._boards = lambda k: k.board_y is not None
    g.inp.hold = lambda keys, s: held.append(keys[0])
    look = lambda x, y: types.SimpleNamespace(board=(x, y) if x else None, board_side=None, board_y=y)
    g.squared = True
    for lk, n in ((look(0.8, 0.25), 0), (look(0.2, 0.33), 0), (look(0.5, 0.25), 0), (look(0.5, 0.41), 0), (look(None, None), 0), (look(None, None), 4)):
        g._towards_button(lk, n)
    assert held == ["d", "a", "s", "w", "s", "w"] and not drags
    g.squared = False                                    # (lost for good: then it may)
    g._towards_button(look(0.8, 0.33), 0)
    assert held[-1] == "w" and len(drags) == 1


def test_the_board_behind_a_medevac_is_no_troop():
    """Live (2027-01-01 and 02): "MedevaC/ayed", the end of "Top Time Played". Two Medevacs passed by."""
    for text in ("MedevaC/ayed", "MedevaCroyed", "MedevaC/eyed"):
        lk = R.read([box("Golden General", 0.39, 0.42), box(text, 0.53, 0.44), box("Buy!", 0.53, 0.57)])
        assert [w.troop for w in lk.wanted] == ["medevac"] and len([r for r in lk.rivals if r[3]]) == 1, text
        assert G.Game._is_at(lk, "medevac")
    lk = R.read([box("Medevac Armored Train", 0.53, 0.44)])
    assert any(r[3] for r in lk.rivals)


def test_a_buy_prompt_that_fades_is_not_pressed(play):
    """Live (2027-01-02): "Buy!" was still readable while E was already for "Roll!"."""
    b, w = play([FILLER[:3]])(0)
    w.extra = [box("Buy!", 0.5, 0.56)]
    w.x = w.z = 6.0                                      # (no prompt of its own in reach)
    w.troops = [None] * 3
    lk = b.game.look()
    assert lk.buy and b.game._steady(lk)[1]
    gone = w.clock.now + 0.2
    real = w.text
    w.text = lambda: [t for t in real() if t.text != "Buy!" or w.clock.now < gone]
    lk = b.game.look()
    assert lk.buy and not b.game._steady(lk)[1]


@pytest.mark.parametrize("now,rerolled", [(["Dawnstar", "Sovereign", "Seraph"], True), (["Titan", "Sovereign", "Seraph"], True),
                                          (["Titan", "Sovereign", "Atlas Walker"], True),
                                          (["Atlas Walker", "Sovereign", "Seraph"], False), ([None, "Sovereign", "Seraph"], False)])
def test_another_troop_on_its_stand_means_rolled_away(play, now, rerolled):
    b, w = play([FILLER[:3]])(0)
    w.troops = ["Atlas Walker", "Golden General", "Medevac"]
    want = next(n for n in b.game.look().wanted if n.troop == "atlas")
    w.troops = now
    up = b.game.still_up(want)
    assert b.game.rerolled is rerolled and up is (None if rerolled else bool(now[0]))


def test_a_stand_is_not_empty_when_another_troop_shows_in_between(play):
    """Two empty looks, the new troop, an empty look: that is no purchase."""
    b, w = play([FILLER[:3]])(0)
    w.troops = ["Atlas Walker", "Golden General", "Medevac"]
    want = next(n for n in b.game.look().wanted if n.troop == "atlas")
    real, n = b.game.look, [0]

    def look():
        w.troops = ["Dawnstar" if n[0] % 3 == 2 else None, "Sovereign", "Seraph"]
        n[0] += 1
        w.clock.now += 0.2
        return real()
    b.game.look = look
    assert b.game.still_up(want) is None and not b.game.rerolled and n[0] > 4


def test_rolled_away_and_the_new_ones_unreadable_is_not_empty(play):
    b, w = play([FILLER[:3]])(0)
    w.troops, w.press_e, seen = ["Titan", "Sniper", "Tank"], lambda: None, []
    b.game.still_up = lambda want: setattr(b.game, "rerolled", True)
    b._see(rolled=True)
    b._see = lambda rolled=False: seen.append(rolled)
    b._buy(b.left[0])
    assert seen == [True] and b.left is None


def test_rolled_away_again_and_again_it_stops(play):
    run = play([FILLER[:3]])
    b, w = run(0)
    w.troops, w.press_e = ["Titan", "Sniper", "Tank"], lambda: None
    b.game.still_up = lambda want: setattr(b.game, "rerolled", True)
    run(40)
    assert b.exit_code == 4 and not w.got


def test_a_buy_prompt_that_never_stays_is_a_miss_and_no_crash(play):
    run = play([["Titan", "Sniper", "Tank"], FILLER[:3]])
    b, w = run(0)
    b.game._steady = lambda lk: (b.game.look(), False)
    run()
    assert not w.got and b.sched.stats["missed"] == 1


def test_rolled_away_it_looks_at_the_new_ones(play):
    """Live: E rolled an Atlas Walker and a Medevac away, and it looked for them for 50 seconds."""
    run = play([["Atlas Walker", "Golden General", "Medevac"], ["Dawnstar", "Sovereign", "Titan"], FILLER[:3]])
    b, w = run(0)
    press, slipped = w.press_e, []

    def slip():
        if w.near_stand() is not None and not slipped:
            slipped.append(1)
            w.rolled += 1
            w.troops, w.up_at = [None] * 3, w.clock.now + 0.7     # (the pretend button hides its prompt meanwhile)
        else:
            press()
    w.press_e = slip
    run()
    assert slipped and w.got == ["Titan"] and b.exit_code == 0
    assert b.sched.stats["bought"] == {"medevac": 0, "titan": 1, "atlas": 0}
