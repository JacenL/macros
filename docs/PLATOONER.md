# Platooner: rolling for troops in Build an Army!

What it does, what it looks at, and what it does when something goes wrong. Built, and tested against a pretend game and
the recording. It has played one live round (2026-12-31): one roll, one Gold Atlas Walker bought.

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
| 3. Read | About 4 s after E, the names and "E Roll!" come up together | Reads all three names | Fewer than three after 1.2 s: tilts the camera up once, since a tall troop's name can hide behind the game's buttons. None at all: counts the roll as unread and goes on |
| 4. Decide | Rarity, name, "1 in ..." and price over each troop | Nothing wanted: rolls at once | |
| 5. Walk | The wanted name gets closer | Walks to it, checking on the way | Name gone for 1.2 s, or 4 s without "E Buy!": walks back |
| 6. Buy | "E Buy!", and the wanted name is clearly the nearest | Presses E once | Another name is as near, even a badly read one: moves on, doesn't press |
| 7. Check | "Purchased Titan!" at the top, or the name is gone | Counts it. A second wanted troop: back to step 5 | No sign of it in 2 s: one more try, then skips it |
| 8. Return | "E Roll!" again | Back to step 1 | Not there: go to "Lost" |

The game's reveal takes most of a round, so about 15 rolls a minute is the ceiling, less when it buys. The
time it can save is between the names coming up and the next E.

## The camera

It turns until the boards behind the stands are in the middle, zooms out a little (O, or I if it is too far), and sets a
high view over the army. The zoom is measured by how far apart the outer two boards are. Names keep their size when
zoomed out while the stands move together, so too far out they cover each other.

With a name missing it tilts up briefly and back. The first live round (2026-12-31) kept the camera low instead: the
army hid the stands, and setting it up took 20 s. With a troop on the middle stand its board is covered, so the middle is
worked out from the other two boards.

## Reading the names

- A version is a word in front: Gold, Golden, Rainbow, Frozen, Inverted. Any word is accepted, so new versions work too.
- The reader makes mistakes, such as "Atlar Walker", "Titen" and "Madevac". One wrong letter is allowed in Titan and Medevac, two in each half of Atlas Walker.
- Names can run together ("OrbitalMech Atlas Walker"). The walk aims at the right part of the line.
- A name counts with its price or odds beside it, or when it is read twice in a row.
- The boards behind the stands are full of players' names, in letters half as big. Those are ignored by size.
- Half a name ("Gold uu", "Atlas'") doesn't count as read: it looks again.

Things that look like a match and aren't:

- "Titan Pack", a Robux pack at the right edge
- "Purchased Titan!", "You rolled a ... Titan!" and "New troop! ... added to your Index"
- "Auto Roll", right under "Roll!", which is a paid offer on the R key

## What it may press

- E, on "Roll!" and "Buy!" only
- W, A, S, D to move
- Dragging the camera, and I and O to zoom
- The X of a purchase window, and nothing else with the mouse

Everything else is refused, including R, Clear Army, Rebirth and all shop buttons.

## Lost

Walking back it goes by the words "Roll Troops", and by the way it came while it can't see them. If it still loses the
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

## Not known yet

- How far a camera drag and a step move things: the values marked LIVE in `config.py`.
- What the disconnect screen looks like in this game.
- Whether the walk to each stand is the same every time. If it is, it can walk without looking on the way.
