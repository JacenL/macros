# Status

Updated 2026-12-31.

## Phases

| Phase | State |
| --- | --- |
| 1. Shared core, nothing visible changes | Done and reviewed. The owner called off the live check, so the new input code has not run live yet |
| 2. The Macros window: rename, macro switch, a page per macro | Built and reviewed by Gemini; waiting for the OK |
| 3. Rollcall, the Build an Army! macro: rolls, and buys only Medevac, Titan and Atlas Walker in any variant | Designed from the demo video, not built |
| 4. Release: `Macros.app`, disk image, README, repo rename | Not started |

The owner says OK after each phase, and before each live session, push, merge into `main`, install or release.

## Agents running

| Agent | Doing | Where |
| --- | --- | --- |
| Claude (lead) | Waiting for the phase 2 OK | branch `JacenL/macros-app` |

## Decisions

- The army macro is called Rollcall (`registry.py`, one place to change it).
- Kicks: Rollcall stops and says so. Sandwicher keeps reconnecting as before.
- One live test at a time, through `tools/runner.py`.
