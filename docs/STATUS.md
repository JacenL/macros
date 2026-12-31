# Status

Updated 2026-12-31.

## Phases

| Phase | State |
| --- | --- |
| 1. Shared core, nothing visible changes | Done and reviewed. The owner called off the live check, so the new input code has not run live yet |
| 2. The Macros window: rename, macro switch, a page per macro | Done. Window redesigned on 2026-12-31 (docs/DESIGN.md) |
| 3. Platooner, the Build an Army! macro: rolls, and buys only Medevac, Titan and Atlas Walker in any variant | Built with its own page in the app. Live on 2026-12-31: 46 rolls, bought 5 Atlas Walker and 2 Titan. The last run (20 rolls) left 15 rolls unread and may have passed wanted troops: it stood behind the button and the camera was too steep. Changed since, not run live yet: it walks to the stands' side first. Next: 5 rolls, then a longer run |
| 4. Release: `Macros.app`, disk image, README, repo rename | A test build and a README draft are done. Nothing pushed or installed |

The owner says OK after each phase, and before each live session, push, merge into `main`, install or release.

## Agents running

| Agent | Doing | Where |
| --- | --- | --- |
| Claude (lead) | Phase 3: Platooner, next a longer live run | branch `JacenL/macros-app` |

Finished and merged: camera, packaging, readme. Codex reviews each change to Platooner, read-only.

## Decisions

- The army macro is called Platooner (`registry.py`, one place to change it).
- Kicks: Platooner stops and says so. Sandwicher keeps reconnecting as before.
- One live test at a time, through `tools/runner.py`.
- Codex checked Platooner's key-pressing code twice (12 findings, then 6 smaller ones). All fixed but one: the E beside a prompt can't be read as text, so its picture is checked against the game in the first live session. It then checked the changes made after the watching sessions: 8 findings, then 5 more in the fixes. All fixed but one. The one left is in the shared input code: while the camera is being dragged (up to about 0.25 s), your own mouse is noticed only when the drag ends.
