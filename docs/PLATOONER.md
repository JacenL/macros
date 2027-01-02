# Platooner: rolling for troops in Build an Army!

What it does, what it looks at, and what it does when something goes wrong. Built, and tested against a pretend game and
the recording, and played live on 2026-12-31 (results: `docs/STATUS.md`).

Code, in `macros/army/`: `reading.py` (the texts), `game.py` (rolling, walking, buying, the camera), `bot.py` (the round),
`tally.py` (counts and finds), `config.py` (every number, those marked LIVE to be measured in the first live session).

Times and texts are from one 6-minute recording, read 4 times a second. The recording is from another computer, so
positions have to be measured again on this Mac. "Not seen" means the recording doesn't show it.

## The job

Stand at the Roll button. Roll. Read the three names. Buy Medevac, Titan and Atlas Walker in any version. Roll again.

Money isn't checked. It runs until you stop it or it gets stuck. Runs and events can become modes of their own later. They aren't part of this.

## One round

| Step | What the screen shows | What it does | If not |
| --- | --- | --- | --- |
| 1. Roll | "E Roll!" near the middle | Presses E once | No prompt for 3 s: go to "Lost" |
| 2. Wait | The prompt goes, three black shapes appear | Looks a few times a second | Prompt still there after 1 s: press again, 3 times at most |
| 3. Read | About 4 s after E, the names and "E Roll!" come up together | Reads all three names | A stand with neither a name nor a price it can go by after 1.2 s: tilts the camera up once, since a tall troop's name can hide behind the game's buttons. None at all: counts the roll as unread and goes on |
| 4. Decide | Rarity, name, "1 in ..." and price over each troop | Nothing wanted: rolls at once | |
| 5. Walk | A wanted troop on the left, middle or right stand | Steers by its name and keeps heading to that stand if the banner hides it | No "Buy!" within 4 s: walks back |
| 6. Buy | "E Buy!" | Looks again at rest, always (live, an E pressed straight after a look on the move went to "Roll!" and rolled a Gold Titan away). "Buy!" must then stay a quarter of a second longer (`steady_s`): it fades out while E is already for "Roll!". Presses E if the wanted name is clearly nearest, or if it walked to the known stand and the name is hidden | Another name near the prompt when the wanted name is hidden: leaves it alone |
| 7. Check | "Purchased Titan!" at the top | Counts it | Without the message: back at the button it looks at that stand again, and counts it only when the stand is empty. Still there: one more try |
| 8. Return | "Roll Troops" and "E Roll!" | Retraces the walk after every buy or miss. From Roll, retries a miss once before going for another troop | Can't find Roll: go to "Lost" |

The game's reveal takes most of a round, so about 15 rolls a minute is the ceiling, less when it buys. The
time it can save is between the names coming up and the next E.

## The camera

First it turns once all the way round, about 2 seconds: if the view is the same again, a drag turns the camera as far as it should.
Roblox's "Camera Sensitivity" setting changes that. If the view isn't the same, it turns on until it is, and scales every drag to
match (`macros/turning.py`, shared with Sandwicher). The usual setting is 0.2; 0.1 to 4 work in the tests.

At startup and after a pause it holds I until the game stops zooming in, then O in a fixed number of short steps (`zoom_out`), so the zoom is always the same. All the way out, the game no longer draws the names (live, 2026-12-31). `--zoom-test` only zooms, in steps, with a picture of each, to choose that time. The tilt is always the same too: down to the game's own limit, then up by `tilt_up` (`--tilt-test` shows each step). It uses the boards to face the stands.
If the boards are covered, it carries on. Only if a name is still missing at Roll does it tilt up briefly.
It tilts back before walking.

The tilt used to be set by how high the boards showed. That depends on where the character stands: started in front of the
button, it ended up looking steeply down, and lost a Medevac and a Titan (live, 2026-12-31). About 555 points up from the limit
is right; from 700 up, the army's tall soldiers behind the camera stand in the view.

On the way back the army can hide the button. It then goes on from where the button must be by now, for up to 4 steps,
before it heads for the boards.

At the start, between two purchases and after every buy it walks to beside the button (`stand_at`), not behind it. Live, 2026-12-31: from there nearly
every name was read; from behind the button 15 of 20 rolls weren't, because the names sat under the FIGHT button.

## Reading the names

- A version is a word in front: Gold, Golden, Rainbow, Frozen, Inverted. Any word is accepted, so new versions work too.
- The reader makes mistakes, such as "Atlar Walker", "Titen" and "Madevac". One wrong letter is allowed in Titan and Medevac, two in each half of Atlas Walker.
- Names can run together ("OrbitalMech Atlas Walker"). The walk aims at the right part of the line.
- A name counts with its price or odds beside it, or when it is read twice in a row.
- The boards behind the stands are full of players' names, in letters half as big. Those are ignored by size.
- Half a name ("Gold uu", "Atlas'") doesn't count as read: it looks again.
- It rolls at once only when all three names are troops it knows (`reading._SEEN`). Otherwise it reads the same picture
  again, sharper (0.09 s), and then takes more looks for up to 1.2 s. Live, a Gold Titan half behind a message was read as
  "GolaT", counted as a name, and rolled past; only the game's "Skip troop?" saved it. A troop the game adds later costs that
  second of looking until it is put on the list.

When a name is covered, the odds and price under it say who it is, and both must fit (`reading.by_facts`): Titan 1 in 60M and
$3T, Atlas Walker 1 in 51.1M and $4T, Medevac 1 in 68.8K and $15M. Gold is 8 times the odds and 3 times the price, Rainbow 50 and
10, Inverted 500 and 50. If the game changes these numbers, only this backup stops working.
The same numbers also rule a troop out, so storms and boosts that write over the names don't hold it up: odds and price that
both fit no wanted troop, or a price in thousands or billions alone (`not_wanted`, `other_price`). Stands settled in different
looks of one roll add up.

A price alone often decides. Names run into each other ("Gold GenSeraph"), but the prices under them stand apart. When the
names don't settle a roll, the prices are read once more from their green alone (`prices_only`, about 0.07 s). A price that no
wanted troop has in any version, nor one a misread digit away from it, settles its stand when it was read in two looks
(`price_of_other`): one look isn't enough, since something passing in front could turn a Gold Atlas Walker's $12T into $2T.
Live, 2027-01-01: of 10 camera tilts in 42 rolls (about 3 s each), all had their three prices in plain view.

Sometimes only the price shows, for example behind "You rolled a ...!". It waits up to 7 s for the message to go. If the
price still fits a wanted troop, it walks there, and the name it then sees decides. Odds that are far above that troop's own rule the guess out: a Gold Leviathan costs $3T, as a Titan does (live, 2027-01-01). A wrong purchase costs only the game's money.

"Buy!" is refused only when a troop it knows by name stands clearly nearer. Its own badly read lines ("SISM" for $15M,
"Mythicance" for Mythic in front of Top Distance) don't count. Live, they made it walk past a Medevac and two Titans.

Things that look like a match and aren't:

- "Titan Pack", a Robux pack at the right edge
- "Purchased Titan!", "You rolled a ... Titan!" and "New troop! ... added to your Index"
- "Auto Roll", right under "Roll!", which is a paid offer on the R key

## What it may press

- E, on "Roll!" and "Buy!" only
- W, A, S, D to move
- Dragging the camera and holding I and O to zoom
- The X of a purchase window, and nothing else with the mouse

Everything else is refused, including R, Clear Army, Rebirth and all shop buttons.

## Lost

After retracing its steps it lines up by the words "Roll Troops" and checks for "Roll!". If it still loses the
button it turns the camera to find it, up to one full circle.
If that fails it stops and tells you.

It also stops and tells you when:

- the game disconnects, kicks, or shows a warning or an "are you there" check
- a purchase window's X can't be found
- one of the three names can't be read in 10 rolls in a row
- 3 buys in a row don't go through

You touch the mouse or keyboard: it pauses at once. Claude help isn't used.

## Testing

1. The reading, on frames from the recording: every purchase in it has to be found, and none of the look-alikes.
2. The rounds against a pretend game, with missing prompts, wrong names and purchase windows.
3. The safety tests, then a review of everything that presses keys by a model that didn't write it.
4. On your private server, asking you before each session: only looking, then a run that presses nothing, then one full round while you watch, then longer. Speed comes last.

## Measured on this Mac (watching, 2026-12-31: 9 rolls by hand)

- The names come up 3.5 to 3.7 s after E, together with "E Roll!". A look takes about 0.28 s.
- Letters: names 0.018 to 0.035 of the screen's height, the boards 0.007 to 0.016.
- At the Roll button: character at (0.50, 0.52), "Roll Troops" at x 0.45 to 0.48.
- At a stand: "Buy!" at (0.50 to 0.54, 0.53 to 0.58), and the name still in view (Atlas Walker, Gold Titan).
- "Purchased ...!" was read for all three purchases made by hand.
- "Your army earns ... offline!" stays across the middle at 0.18 and covers names there.
- After a swipe to another Space, macOS says Roblox is in front for up to a second. So before every key, click and camera
  step it also asks whose window is really on top and whether a dialog floats over it (1 ms in all). A picture is saved,
  or a text logged, only when at least four of the game's own words are in their places. The right edge of a picture,
  where notifications slide in, is cut off.

## The daily rewards window

The game can open its daily rewards over everything (live, 2027-01-01). Platooner doesn't know that window's X yet, so it stops
and says that the game isn't on the screen.

## Not known yet

- How far a camera drag and a step move things: the values marked LIVE in `config.py`.
- What the disconnect screen looks like in this game.
- Whether the walk to each stand is the same every time. If it is, it can walk without looking on the way.

## Whose "Buy!" is it

Up close a name is often badly read. With the three labels in view, evenly apart, their order tells: the right stand's "Buy!" is under the rightmost label, whatever it says. That also steers the walk. With fewer in view, it goes by the names near "Buy!", as before.

## The event window

With $0, E on "Buy!" makes the game open a Robux window for the troop (seen live). So before every walk to a stand Platooner looks at the cash at the bottom left. At $0 it presses nothing and stops.

The camera is straightened at the start from any angle, and checked again after every roll, while the stands are empty and the boards behind them are in full view.

When an event starts, the game opens its own window over everything (seen live: "Christmas Event", with PLAY and a unit to earn). It is free. Platooner knows it by its title, PLAY and the unit to earn together, with nothing of Robux near, and closes it with its X: pink fading to red, with a white X. It looks again right before the click. It never presses PLAY. If the X isn't found or the window stays after three tries, it stops and says so. More than five such windows within a minute also stop it.

## "Skip troop?"

Before some rare troops (seen live: an Inverted Seraph) are rolled past, the game asks "Skip troop? Are you sure to skip this ...?" with Roll and No. It is free. Platooner presses **No** and reads the names again. If one of them is wanted, it buys it. If none is, it stops and says so: pressing Roll there is not on its list. The question can be turned off in the game; then it never comes up.
