"""The camera's sensitivity: measured by turning all the way round, in a pretend room seen by a
camera that circles the character like Roblox's."""
import math

import cv2
import numpy as np
import pytest

from macros import turning
from macros.allow import Allow
from macros.inputs import Controller, Inputs

W, H = 232, 150
NOTHING = Allow(frozenset(), frozenset(), frozenset())


class Room:
    """A box of 90 x 60 studs with different walls; the character is off its middle."""

    def __init__(self, gain=1.0, pitch=18.0, away=14.0, seed=3, people=0, same_walls=False):
        rng = np.random.default_rng(seed)

        def wall(k):
            g = np.random.default_rng(seed + (0 if same_walls else k))
            t = cv2.resize(g.integers(30, 225, (10, 14)).astype(np.float32), (420, 300), interpolation=cv2.INTER_NEAREST)
            return cv2.GaussianBlur(t, (0, 0), 1.5)
        self.walls = [wall(k) for k in range(6)]
        self.gain, self.pitch, self.away, self.people, self.rng = gain, math.radians(pitch), away, people, rng
        self.yaw = 0.7
        self.looks = 0

    def turn(self, real):
        self.yaw += real * self.gain * 2 * math.pi / turning.TURN

    def img(self):
        self.looks += 1
        cy, sy, cp, sp = math.cos(self.yaw), math.sin(self.yaw), math.cos(self.pitch), math.sin(self.pitch)
        f = np.array([sy * cp, -sp, cy * cp])
        r = np.array([cy, 0.0, -sy])
        u = np.cross(f, r)
        at = np.array([9.0, 6.0, -5.0]) - f * self.away
        at[1] = min(at[1], 24.0)
        half = math.tan(math.radians(35))
        y, x = np.mgrid[0:H, 0:W]
        px, py = (x / W - 0.5) * 2 * half * 1.54, (0.5 - y / H) * 2 * half
        d = f + px[..., None] * r + py[..., None] * u
        lo, hi = np.array([-45.0, 0.0, -30.0]), np.array([45.0, 25.0, 30.0])
        with np.errstate(divide="ignore", invalid="ignore"):
            t = np.where(d > 0, (hi - at) / d, (lo - at) / d)
        t[~np.isfinite(t) | (t <= 0)] = 1e9
        k = t.argmin(-1)
        p = at + d * t.min(-1)[..., None]
        out = np.zeros((H, W), np.float32)
        for axis in range(3):
            a, b = [i for i in range(3) if i != axis]
            for side in (0, 1):
                m = (k == axis) & ((d[..., axis] > 0) == bool(side))
                ua = np.clip((p[..., a] - lo[a]) / (hi[a] - lo[a]), 0, 0.999)
                ub = np.clip((p[..., b] - lo[b]) / (hi[b] - lo[b]), 0, 0.999)
                out[m] = self.walls[axis * 2 + side][(ub * 300).astype(int), (ua * 420).astype(int)][m]
        im = cv2.cvtColor(np.clip(out, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)
        im[70:95, 108:124] = (40, 60, 200)               # the character, always in the middle
        for _ in range(self.people):                     # others walk about
            q, w = self.rng.integers(0, W - 14), self.rng.integers(40, H - 40)
            im[w:w + 26, q:q + 12] = 20
        return im


@pytest.fixture
def rig(tmp_path, monkeypatch):
    monkeypatch.setattr(turning.paths, "HOME", str(tmp_path))

    def make(scale=1.0, **kw):
        room = Room(**kw)
        inp = Inputs(Controller(), (1512, 982), [], allow=NOTHING, dry=True)
        inp.drag_scale = scale

        def drag(pts):
            inp.posted.clear()
            inp.right_drag(pts, 0)
            room.turn(sum(e[1] for e in inp.posted if e[0] == "rdrag"))
        monkeypatch.setattr(inp, "_sleep", lambda s: None)
        return room, inp, lambda **k: turning.measure(inp, room.img, drag, lambda s: None, **k)
    return make


def test_unchanged_sensitivity_takes_one_turn_and_changes_nothing(rig):
    room, inp, go = rig()
    assert go() == "same" and inp.drag_scale == 1.0 and room.looks <= 13


@pytest.mark.parametrize("pitch,away", [(18, 14), (46, 30)])
@pytest.mark.parametrize("gain", [0.25, 0.3, 0.5, 0.58, 1.15, 1.73, 2.0, 3.0, 4.0, 5.0, 6.0, 7.5, 8.0, 10.0, 12.5, 13.0, 15.0, 16.0, 17.0, 18.5, 19.0, 20.0])
def test_another_sensitivity_is_measured(rig, gain, pitch, away):
    room, inp, go = rig(gain=gain, pitch=pitch, away=away)
    assert go() == "changed"
    assert inp.drag_scale == pytest.approx(1 / gain, rel=0.012)
    assert turning.load() == pytest.approx(inp.drag_scale, abs=1e-3)


@pytest.mark.parametrize("gain", [1.0, 0.5, 1.73, 2.0])
@pytest.mark.parametrize("seed", [3, 4, 5, 6, 7])
def test_people_walking_by_do_not_matter(rig, gain, seed):
    room, inp, go = rig(gain=gain, people=4, seed=seed)
    go()
    assert inp.drag_scale == pytest.approx(1 / gain, rel=0.012)


def test_back_to_the_usual_sensitivity(rig):
    room, inp, go = rig(scale=0.5, gain=1.0)
    assert go() == "changed" and inp.drag_scale == pytest.approx(1.0, rel=0.012)


def test_unwound_the_camera_looks_where_it_did(rig):
    room, inp, go = rig()
    was = room.yaw
    assert go(unwind=True) == "same" and abs(room.yaw - was) < math.radians(0.05)


def test_a_search_that_finds_nothing_ends_in_time(rig, monkeypatch):
    """Every picture another one: it gives up, and does not turn all that way back."""
    room, inp, go = rig(scale=0.8)
    now, g = [1000.0], np.random.default_rng(1)
    monkeypatch.setattr(turning.time, "time", lambda: now[0])
    turns = []

    def view():
        now[0] += 0.2
        return cv2.resize(g.integers(0, 255, (9, 12, 3)).astype(np.uint8), (W, H))
    assert turning.measure(inp, view, turns.append, lambda s: None, unwind=True) == "unsure"
    assert now[0] - 1000 < 150 and inp.drag_scale == 0.8 and max(turns) * 0.8 < 7000


def test_nothing_to_see_keeps_the_scale(rig):
    room, inp, go = rig(scale=0.8, gain=2.0)
    room.img = lambda: np.full((H, W, 3), 128, np.uint8)
    go2 = turning.measure(inp, room.img, lambda p: None, lambda s: None)
    assert go2 == "unsure" and inp.drag_scale == 0.8


def test_a_pause_half_way_leaves_the_scale(rig):
    from macros.inputs import Paused
    room, inp, go = rig(scale=0.8, gain=2.0)
    n = [0]

    def view():
        n[0] += 1
        if n[0] > 9:
            raise Paused("you")
        return room.img()
    with pytest.raises(Paused):
        turning.measure(inp, view, lambda p: room.turn(p * inp.drag_scale), lambda s: None)
    assert inp.drag_scale == 0.8


@pytest.mark.parametrize("text", ["", "{}", '{"drag_scale": "x"}', '{"drag_scale": 99}', '{"drag_scale": NaN}', "[1]"])
def test_an_unreadable_file_means_the_usual_sensitivity(tmp_path, monkeypatch, text):
    monkeypatch.setattr(turning.paths, "HOME", str(tmp_path))
    (tmp_path / "camera.json").write_text(text)
    assert turning.load() == 1.0


def test_drags_are_scaled():
    inp = Inputs(Controller(), (1512, 982), [], allow=NOTHING, dry=True)
    inp.drag_scale = 0.5
    inp.right_drag(300, -100)
    assert [sum(e[k] for e in inp.posted if e[0] == "rdrag") for k in (1, 2)] == [150, -50]


@pytest.mark.parametrize("gain", [0.2, 0.3, 0.5, 2.0, 8.0, 20.0])
def test_measured_within_its_time_limit(monkeypatch, tmp_path, gain):
    """With every wait counted, and a tenth of a second for each picture."""
    monkeypatch.setattr(turning.paths, "HOME", str(tmp_path))
    now, room = [1000.0], Room(gain=gain)
    inp = Inputs(Controller(), (1512, 982), [], allow=NOTHING, dry=True)
    monkeypatch.setattr(turning.time, "time", lambda: now[0])

    def wait(s):
        now[0] += s
    monkeypatch.setattr(inp, "_sleep", wait)

    def view():
        now[0] += 0.1
        return room.img()

    def drag(pts):
        inp.posted.clear()
        inp.right_drag(pts, 0, step_pts=120)             # (the record of events is short)
        now[0] += 0.015 * abs(pts * inp.drag_scale) / 120
        room.turn(round(pts * inp.drag_scale))
    assert turning.measure(inp, view, drag, wait) == "changed"
    assert inp.drag_scale == pytest.approx(1 / gain, rel=0.012) and now[0] - 1000 < 75
    print(f"gain {gain}: {now[0] - 1000:.0f} s")


@pytest.mark.parametrize("was,gain", [(2.0, 5.5), (2.0, 14.5), (2.0, 16.0), (2.0, 20.0), (1.0, 19.0), (0.05, 0.5), (0.05, 1.0)])
def test_a_whole_number_of_turns_is_noticed(rig, was, gain):
    room, inp, go = rig(scale=was, gain=gain)
    assert go() == "changed" and inp.drag_scale == pytest.approx(1 / gain, rel=0.012)


@pytest.mark.parametrize("gain", [1.71, 3.58, 12.23])
def test_looking_steeply_down_it_is_exact_too(rig, gain):
    """There a few degrees hardly move the picture sideways."""
    room, inp, go = rig(scale=0.4, gain=gain, seed=31, pitch=46, away=30)
    assert go() == "changed" and inp.drag_scale == pytest.approx(1 / gain, rel=0.012)


@pytest.mark.parametrize("gain,seed,people", [(19.0, 73, 10), (1.0, 36, 4)])
def test_a_crowd_never_makes_it_wrong(rig, gain, seed, people):
    """19 times round taken for once; a good aim moved on by 10 degrees. (Unsure is fine: the scale stays.)"""
    room, inp, go = rig(gain=gain, seed=seed, people=people)
    got = go()
    assert got == "unsure" or inp.drag_scale == pytest.approx(1 / gain, rel=0.012)


def test_every_reset_of_the_tilt_is_the_same():
    """Down to the game's own limit, then up: what rounding left before the limit must not count."""
    inp = Inputs(Controller(), (1512, 982), [], allow=NOTHING, dry=True)
    inp.drag_scale, ups = 0.05, set()
    inp._sleep = lambda s: None
    for _ in range(6):
        inp.right_drag(0, 3000)
        inp.posted.clear()
        inp.right_drag(0, -555)
        ups.add(sum(e[2] for e in inp.posted if e[0] == "rdrag"))
    assert len(ups) == 1


@pytest.mark.parametrize("scale", [1.0, 0.4, 0.137, 0.05])
def test_many_small_turns_do_not_drift(scale):
    """One real point can be 20 standard ones: what rounding leaves goes into the next drag."""
    inp = Inputs(Controller(), (1512, 982), [], allow=NOTHING, dry=True)
    inp.drag_scale, rng, real, asked = scale, np.random.default_rng(5), 0, 0
    inp._sleep = lambda s: None
    for pts in [*rng.integers(-40, 60, 200), None]:
        pts = -asked if pts is None else int(pts)        # (and at last all the way back)
        inp.posted.clear()
        inp.right_drag(pts, 0)
        real += sum(e[1] for e in inp.posted if e[0] == "rdrag")
        asked += pts
        assert abs(real - asked * scale) <= 0.51
    assert asked == 0 and real == 0


@pytest.mark.parametrize("gain", [0.5, 0.7, 2.0, 5.0])
@pytest.mark.parametrize("seed", [31, 33])
def test_as_steep_as_live(rig, gain, seed):
    """Live at setting 0.1: 16 degrees short of round, the view was 0.76 alike and hardly to one side."""
    room, inp, go = rig(gain=gain, seed=seed, pitch=70, away=20)
    assert go() == "changed" and inp.drag_scale == pytest.approx(1 / gain, rel=0.012)


@pytest.mark.parametrize("gain", [0.5, 1.3, 3.0])
def test_measured_it_looks_where_it_did(rig, gain):
    """Live it looked anywhere afterwards, and squaring the camera took a minute."""
    room, inp, go = rig(gain=gain)
    was = room.yaw
    assert go() == "changed"
    assert abs(math.remainder(room.yaw - was, 2 * math.pi)) < math.radians(25)
