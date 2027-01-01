# Status

Updated 2027-01-01.

## Phases

| Phase | State |
| --- | --- |
| 1. Shared core, nothing visible changes | Done and reviewed. The owner called off the live check, so the new input code has not run live yet |
| 2. The Macros window: rename, macro switch, a page per macro | Done. Window redesigned on 2026-12-31 (docs/DESIGN.md) |
| 3. Platooner, the Build an Army! macro: rolls, and buys only Medevac, Titan and Atlas Walker in any variant | Built and tested live, waiting for the owner's OK. On 2027-01-01 it ran 250 rolls: 25 (5 wanted bought, one Gold Leviathan bought by mistake, lost for 90 s), 100 (34 of 35 wanted bought), 100 (28 of 28) and 25 on the final version (6 of 6). Every purchase counted was confirmed by the game's own message; the cause of each miss is fixed and has a test |
| 4. Release: `Macros.app`, disk image, README, repo rename | A test build and a README draft are done. Nothing pushed or installed |

The owner says OK after each phase, and before each live session, push, merge into `main`, install or release.

## Agents running

| Agent | Doing | Where |
| --- | --- | --- |
| Claude (lead) | Phase 3: Platooner, waiting for the OK | branch `JacenL/macros-app` |

Finished and merged: camera, packaging, readme. Codex reviews each change to Platooner, read-only.

## Decisions

- The army macro is called Platooner (`registry.py`, one place to change it).
- Kicks: Platooner stops and says so. Sandwicher keeps reconnecting as before.
- One live test at a time, through `tools/runner.py`.
- Codex checked Platooner's key-pressing code twice (12 findings, then 6 smaller ones). All fixed but one: the E beside a prompt can't be read as text, so its picture is checked against the game in the first live session. It then checked the changes made after the watching sessions: 8 findings, then 5 more in the fixes. All fixed but one. The one left is in the shared input code: while the camera is being dragged (up to about 0.25 s), your own mouse is noticed only when the drag ends.
- A purchase counts only by its "Purchased" message or its stand seen empty. Totals from 2026-12-31 (654 rolls) used a weaker check and may be a few too high.
- Known and left as is: a troop recognised only by its price, bought without its message being read, is not counted.
