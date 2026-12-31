# Status

Updated 2026-12-31.

## Phases

| Phase | State |
| --- | --- |
| 1. Shared core, nothing visible changes | Code done; reviews running; live check still to do |
| 2. The Macros window: rename, macro switch, a page per macro | Not started |
| 3. The Build an Army! macro: rolls, and buys only Medevac, Titan and Atlas Walker in any variant | Designed from the demo video, not built |
| 4. Release: `Macros.app`, disk image, README, repo rename | Not started |

The owner says OK after each phase, and before each live session, push, merge into `main`, install or release.

## Agents running

| Agent | Doing | Where |
| --- | --- | --- |
| Claude (lead) | Phase 1 | branch `JacenL/macros-app` |
| Codex | Review: input safety and purchase protection | read-only checkout |
| Gemini | Review: data move, settings, app, packaging | read-only checkout |

## Decisions

- Kicks: the army macro stops and says so. Sandwicher keeps reconnecting as before.
- Only the live check in phase 1 needs Roblox. One live test at a time, through `tools/runner.py`.
