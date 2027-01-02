# Status

Updated 2027-01-01.

## Phases

| Phase | State |
| --- | --- |
| 1. Shared core, nothing visible changes | Done and reviewed. The owner called off the live check, so the new input code has not run live yet |
| 2. The Macros window: rename, macro switch, a page per macro | Done. Window redesigned on 2026-12-31 (docs/DESIGN.md) |
| 3. Platooner, the Build an Army! macro: rolls, and buys only Medevac, Titan and Atlas Walker in any variant | Done, OK'd by the owner on 2027-01-01, with a wish for more speed (below) |
| 4. Release: `Macros.app`, disk image, README, repo rename | Done: repo renamed to `macros`, merged, 2.0.0 published (the owner's OK, 2027-01-01, without a last live check) |

The owner says OK after each phase, and before each live session, push, merge into `main`, install or release.

## Agents running

| Agent | Doing | Where |
| --- | --- | --- |
| none | | |

Finished and merged: camera, packaging, readme. Codex reviews each change to Platooner, read-only.

## Platooner's speed (2027-01-01)

| Run | Rolls | A roll with nothing to buy | A roll with a purchase | Camera tilts | Wanted troops bought |
| --- | --- | --- | --- | --- | --- |
| Before | 40 | 5.4 s | 11.4 s | 5 | 10 of 11 |
| Prices decide | 101 | 5.4 s | 11.2 s | 18 | 26 of 27 (a Gold Titan rolled past) |
| The same, with what that run showed fixed | 101 | 5.0 s | 12.5 s | 9 | 34 of 35 (a Titan struck off by mistake) |
| Final version, E only after a look at rest | 34 | 5.2 s | 10.8 s | 1 | 9 of 10, then it got lost behind the stands and stopped |
| Camera straightened every roll, curving past the button | 50 | 4.7 s | 9.4 s | 0 | 11 of 11 |
| The same, longer | 62 | 5.7 s | 17 s | 9 | 16 of 16, but lost three times on the way back, and stopped |
| The way back without turning the camera (now) | 67 | 4.8 s | 12.3 s | 2 | 21 of 21, never lost |

- Two runs in between went worse, each for a cause that is now fixed with a test: E pressed straight after a look on the move went to
  "Roll!" and lost a Gold Titan (40 rolls, 7 of 9), and it pushed at the button or went to the wrong stand (49 rolls, 15 of 16).
- Both runs that got lost had started with troops hiding the boards, so the camera was never really straight. It is now put right
  at the start by the stands' spacing, and after every roll by the boards.
- Jumping onto a stand to buy (the owner's idea) was tried live: 4.3 s to buy and 3.9 s back, against 2.9 s and 0.8 s on foot.
  "Buy!" shows before the stand is reached, so the climb only costs time. Taken out again.
- Rolls a minute (8.5 before; 10.4 and 9.0 in the two good runs since) depend mostly on how many wanted troops come up. The game takes about 3.6 s of each roll to show it.
- Both misses in the table's long runs are fixed, each with a test.
- Zooming out further is no way round the tilts: one step more and the game stops drawing the names.
- The game's daily rewards window once opened by itself. Platooner stops then, since it doesn't know that window's X.

## Roblox's camera sensitivity (2.0.1, 2027-01-01)

Sandwicher got lost after the owner had changed "Camera Sensitivity" in Roblox: every drag turned the camera too far. Both macros now
check it at every start and after every pause, with one full turn (about 2 s), and measure it when it has changed (`macros/turning.py`).

- Live, at the usual sensitivity: the check said 1.000 every time. Sandwicher started 11 machines in 8 minutes, no failures, most in 7 to 8 s.
- Platooner's numbers had been measured at 2.5 times the usual sensitivity; they are converted. Live, 52 rolls in 6 minutes: 11 wanted
  troops bought, one Medevac missed (below), one tilt, names read in 1.5 s as before. One more came up just as the time ended.
- Roblox's setting goes from 0 to 4, and the macros' numbers belong to 0.2, the owner's usual one. In the tests (a pretend room, steep
  views, people walking by) 0.1 to 4 works: 1218 cases, none wrong, 26 unsure, all in a crowd. Unsure means the old value stays.
- Live at 0.1, Sandwicher (5 min): it noticed and measured the change, then started 3 machines, no failures. Two faults showed, both
  fixed since: the value was 5 % low (a steep view, 16 degrees short of round), and it lost a minute squaring the camera, tilted by the
  lever prompt as seen from another side. The search now takes views in even steps and compares them all (`turning.period`), and the
  camera ends up looking where it did.
- Live at 0.1 after that, Platooner (5 min, 26 rolls): measured 0.50 times as far, as it should be; 8 wanted troops bought.
- Sandwicher at 0.1 once more with both fixes (5 min): measured 0.50 in half a minute, squared at once, 7 machines started, no failures,
  6 to 8 s each.
- High up, one point of the mouse turns the camera by up to 2 degrees, so the aim is rougher there; what rounding leaves over goes into the
  next drag, so it never adds up (`Inputs._drag_rest`).
- Done on 2027-01-02, for the next version (not in 2.0.1): wanted troops lost at "Buy!".
  - An Atlas Walker and a Medevac up together were rolled away: "Buy!" was fading, and E was already for "Roll!". Now it must
    stay a moment before E, and when other troops are up instead, it looks at those and does not search for the old ones.
  - Medevacs on the right stand were passed by: the end of "Top Time Played" on the board behind was taken for another troop.
  - Live at sensitivity 0.1, 5 minutes: 17 rolls, 7 wanted troops seen, all 7 bought. Neither case came up in that run; the
    tests cover both.
- Open: that run measured the sensitivity anew at the start, although it had not changed (2.008, then 2.004). That took about
  two minutes. A first try at it still gives a wrong scale in a few simulated cases, so it is not in.

## Decisions

- The army macro is called Platooner (`registry.py`, one place to change it).
- Kicks: Platooner stops and says so. Sandwicher keeps reconnecting as before.
- One live test at a time, through `tools/runner.py`.
- Codex checked Platooner's key-pressing code twice (12 findings, then 6 smaller ones). All fixed but one: the E beside a prompt can't be read as text, so its picture is checked against the game in the first live session. It then checked the changes made after the watching sessions: 8 findings, then 5 more in the fixes. All fixed but one. The one left is in the shared input code: while the camera is being dragged (up to about 0.25 s), your own mouse is noticed only when the drag ends.
- A purchase counts only by its "Purchased" message or its stand seen empty. Totals from 2026-12-31 (654 rolls) used a weaker check and may be a few too high.
- Known and left as is: a troop recognised only by its price, bought without its message being read, is not counted.
