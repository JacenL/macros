"""Start any loaded-but-unstarted ground machines (walk to the CLICK sign, click the part)."""
import logging, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from macros import roblox
from macros.sandwich import config
from macros.capture import screen_points
from macros.sandwich.game import Game
from macros.inputs import Controller, Inputs
from macros.registry import MACROS
from macros.sandwich.scheduler import Scheduler
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s: %(message)s", datefmt="%H:%M:%S")
cfg = config.load(); ctl = Controller()
inp = Inputs(ctl, screen_points(), cfg["screen"]["no_click"], allow=MACROS["sandwicher"].allow); inp.focus_check = roblox.frontmost_is_roblox
g = Game(cfg, inp, ctl, Scheduler(os.path.join(config.DATA, "state.json")), config.load_env())
roblox.focus(wait_visible=8)
for i in range(3):
    fr = g.home()
    try:
        done = g.finish_pending(fr, floor="ground")
    except Exception as e:
        print("error:", e); done = False
    print("pending started:", done)
    if not done:
        break
g.home()
print("machines:", g.sched.summary(), "| learned:", g.sched.learned)
roblox.leave()
