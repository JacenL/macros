# Status

Updated 2026-12-31.

## Phases

| Phase | State |
| --- | --- |
| 1. Shared core, nothing visible changes | Code done and reviewed (307 tests, none skipped); live check still to do |
| 2. The Macros window: rename, macro switch, a page per macro | Not started |
| 3. The Build an Army! macro: rolls, and buys only Medevac, Titan and Atlas Walker in any variant | Designed from the demo video, not built |
| 4. Release: `Macros.app`, disk image, README, repo rename | Not started |

The owner says OK after each phase, and before each live session, push, merge into `main`, install or release.

## Agents running

| Agent | Doing | Where |
| --- | --- | --- |
| Claude (lead) | Waiting for the phase 1 OK | branch `JacenL/macros-app` |

No others. Reviews of phase 1 are finished: Codex (input safety, two rounds) and Gemini (data move, settings, app).

## Decisions

- Kicks: the army macro stops and says so. Sandwicher keeps reconnecting as before.
- Only the live check in phase 1 needs Roblox. One live test at a time, through `tools/runner.py`.
