# Status

Updated 2026-12-31.

## Phases

| Phase | State |
| --- | --- |
| 1. Shared core, nothing visible changes | Done and reviewed. The owner called off the live check, so the new input code has not run live yet |
| 2. The Macros window: rename, macro switch, a page per macro | Built; in review |
| 3. Rollcall, the Build an Army! macro: rolls, and buys only Medevac, Titan and Atlas Walker in any variant | Designed from the demo video, not built |
| 4. Release: `Macros.app`, disk image, README, repo rename | Not started |

The owner says OK after each phase, and before each live session, push, merge into `main`, install or release.

## Agents running

| Agent | Doing | Where |
| --- | --- | --- |
| Claude (lead) | Phase 2 | branch `JacenL/macros-app` |
| Gemini | Review of phase 2 | a copy, read-only |

## Decisions

- The army macro is called Rollcall (`registry.py`, one place to change it).
- Kicks: Rollcall stops and says so. Sandwicher keeps reconnecting as before.
- One live test at a time, through `tools/runner.py`.
