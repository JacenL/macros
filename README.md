# Macros

A macOS app that houses Roblox macros (I cannot believe I'm draining rivers worth of tokens for this). Pick a macro in the sidebar. Only one runs at a time.

It includes two macros:

- **Sandwicher** plays *My Giant Sandwich*. It keeps all 15 machines cooking: Toaster Strudel in the 5 toasters (90 min), Raspberry in the 5 pans (120 min), and Kiwi in the 5 cutting boards upstairs (105 min).
- **Platooner** plays *Build an Army!*. It rolls for troops and buys only Medevac, Titan and Atlas Walker, in any version.

Macros only reads the screen (screenshots kept in memory, Apple's built-in text recognition, colour detection) and sends key presses and clicks like a player. Nothing is injected into Roblox.

## Install

1. Download the disk image (`Macros-<version>.dmg`) from the latest release.
2. Open it and drag **Macros** into **Applications**.
3. Open **Macros**. The first time, macOS says it cannot verify the app because it is not from the App Store. Go to **System Settings -> Privacy & Security**, scroll down and click **Open Anyway**.
4. Follow the setup window: allow **Screen Recording**, **Accessibility** and **Input Monitoring**, then press **Relaunch**.
5. Open Roblox and join the game (a private server is best). Pick the macro in the sidebar and press **Start**.

**Requirements:** a Mac with Apple silicon, macOS 15 Sequoia or newer, and Roblox. Both macros were calibrated on a 14-inch MacBook Pro screen; screens with a similar shape work best.

## Using it

- **Sidebar:** switch between Sandwicher and Platooner. If one is running, the app asks before stopping it and switching.
- **Start, pause, stop:** use the button on the dashboard, or the hotkeys **⌃⌥P** (start / pause / resume) and **⌃⌥Q** (stop). Both work inside full-screen Roblox. You can change them in Settings. A short hands-off countdown runs before the bot starts or resumes.
- **Taking over:** touching the mouse or keyboard pauses the bot at once. You can turn this off in Settings.
- **In-game overlay:** while a bot runs, a small panel sits at the right edge of the game. It shows the status, running time, current activity, and Pause and Stop buttons (plus held food and machine states for Sandwicher). Drag it by its title or shrink it to a slim bar. The bot can never see or click it.
- **Themes:** the app supports switchable themes, including a fan-made Frieren theme.
- **Pages:** each macro keeps its own dashboard, timeline, full log and settings.
- **User guide:** press **⌘?** in the app.
- **Your data:** settings, logs and saved state live in `~/Library/Application Support/Macros`. Each macro has its own folder inside it.

## Sandwicher

- **Standard camera:** at startup, after a pause, and when the view looks off, it zooms all the way in with I, resets the tilt, and squares the yaw on the plate. All screen positions are measured in this view. Any Camera Sensitivity works: it turns once all the way round to see how far a drag goes. If Roblox is in a window, the bot switches it to full screen.
- **Machines:** numbered 1–5 left to right. Toasters and pans are read from fixed spots beside the sandwich; boards are read in three looks upstairs. Because the board knife sweeps over the screen, it takes several looks and checks readings against the progress bar.
- **Routes:** learned while idle by walking up to a running machine in small steps. A route is kept only after two replay checks end at that machine's own prompt. Without a route, or after a miss, it finds a free machine by its green glow.
- **Starting machines:** after inserting food, it clicks the green pulsing part (lever, knob or knife) and confirms the new timer.
- **Busy machines:** when every machine is busy, it rolls and buys the food whose machine frees first.
- **Wrong food:** it trashes held food only when another machine frees clearly sooner than the food's own machines.
- **Money:** it collects only when the balance is below the amount set in Settings (1 Qa by default).

## Platooner

- **One round:** stands at the Roll button, presses E to roll, waits for the three names, and reads them. If a wanted troop shows up (Medevac, Titan or Atlas Walker, with any version word in front such as Gold, Golden, Rainbow, Frozen or Inverted), it walks over, presses E to buy when the wanted name is clearly nearest, checks the purchase, and walks back to Roll.
- **Filtering:** ignores small player names on the boards behind the stands, and ignores look-alikes such as "Titan Pack", "Purchased Titan!", "You rolled a ... Titan!", "New troop! ... added to your Index" and "Auto Roll" (R key).
- **Modes:** normal running, a one-roll test, and a watch-only mode that presses nothing.
- **Camera:** it straightens the camera from any starting angle and checks it again after every roll. Any Camera Sensitivity works.
- **Money:** it does not compare prices. At $0 it stops, because the game then offers the troop for Robux. It does not use Claude help.
- **Stops when stuck:** it stops and notifies you if it loses the Roll button, disconnects, gets kicked, sees a warning or "are you there" check, cannot find a purchase window's X, cannot read one of the three names in 10 rolls in a row, or misses 3 buys in a row.

## Safety rules

- **Allowed keys:** each macro has a fixed allow list enforced in code.
  - Sandwicher: W, A, S, D, Left, Right, I, period, and E only on "Pull Lever", "Buy Food" (correct food, empty-handed) or "Insert" (glowing machine). Never "Finish Food" or "Sandwich Info".
  - Platooner: W, A, S, D, I, O, and E only on "Roll!" or "Buy!". Never R, Clear Army, Rebirth or shop buttons.
- **Forbidden keys:** Enter, Return, Space, Escape and modifier keys are never sent.
- **Mouse clicks:**
  - Sandwicher clicks only allowed in-game targets (Home button, floor button, start part, Reconnect, purchase window X, and Trash on its own label when dropping useless food).
  - Platooner clicks only the X of a purchase window, the X of the game's own event window (never its PLAY), and "No" when the game asks "Skip troop?".
- **Purchase windows:** if one appears, the bot only clicks its X, found by image matching and away from Buy. If the X cannot be found or the window will not close, input stops and you get a notification.
- **Focus:** keys only go to Roblox. Captures taken while another app or system alert is in front are ignored and never saved.
- **Locked Mac:** the bot waits for unlock instead of trying to recover.
- **macOS dialogs:** the bot never clicks system dialogs (such as screen-recording re-confirmation). It waits, notifies you, and continues once you answer.
- **Runaway protection:**
  - Slows down and stops if the same steps repeat too quickly.
  - Stops itself if memory use passes 1.5 GB.
  - The app restarts a crashed bot at most 3 times in 30 minutes, and never while the Mac is short of memory.
  - Whenever a bot stops itself, you get a notification saying why.

## Recovery

- **Sandwicher:** clicks **Reconnect** if disconnected, and rejoins the private server link if Roblox closes or gets stuck (falls back to a public server after 3 failed tries, up to 4 rejoins an hour). It stops after 15 failed recoveries in a row. Optional Claude help (off by default) can look at a screenshot after 3 failures in a row using your own Anthropic API key, capped at $1/day.
- **Platooner:** stops and notifies you on disconnect or kick. It does not rejoin automatically and does not use Claude help.

## Running from source

Requires Python 3.11 with pyobjc in `.venv/` (`requirements.txt`; packaging tools in `requirements-build.txt`).

```zsh
.venv/bin/python -m macros.app              # run the app from source (or double-click Macros.command)
./run.sh [--dry-run [--pulls N]] [--once]   # run Sandwicher alone in a terminal (r / p / q + Return)
.venv/bin/python -m pytest -q               # run tests
packaging/build.sh                          # build build/dist/Macros.app and build/Macros-<version>.dmg
```

- **Permissions:** when run from source, the app and bot use the permissions of Terminal or your editor.
- **Data folder:** `runtime/` in the project (git-ignored), unless `MACROS_HOME` is set. `settings.json` lives there, and each macro has its own subfolder (for example `runtime/sandwicher/`).
- **Sandwicher config overrides:** any key in `macros/sandwich/config.py` can be overridden in `runtime/sandwicher/config.json`.
- **Sandwicher live checks** (Roblox open, full screen, at the lever):

  ```zsh
  .venv/bin/python -m macros.sandwich.calibrate test
  .venv/bin/python -m macros.sandwich.calibrate input
  .venv/bin/python -m macros.sandwich.calibrate home
  .venv/bin/python -m macros.sandwich.calibrate lever
  ```

- **Test fixtures:** `tools/extract_fixtures.py` extracts test frames from recordings in `data/*.mov` (git-ignored).

## Credits and disclaimer

The Frieren theme is inspired by *Frieren: Beyond Journey's End*. It is fan-made and unaffiliated with the creators or rights holders.

Macros is not affiliated with, endorsed by, or sponsored by Roblox, *My Giant Sandwich*, or *Build an Army!*.
