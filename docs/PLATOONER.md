# Platooner: rolling for troops in Build an Army!

What it will do, what it looks at, and what it does when something goes wrong. Nothing here is built yet.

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
| 3. Read | About 4 s after E, the names and "E Roll!" come up together | Reads all three names | Fewer than three: looks again for up to 1.2 s, then counts the roll as unread and goes on |
| 4. Decide | Rarity, name, "1 in ..." and price over each troop | Nothing wanted: rolls at once | |
| 5. Walk | The wanted name gets closer | Walks to it, checking on the way | 4 s without "E Buy!": walks back |
| 6. Buy | "E Buy!", and the nearest name is the wanted one | Presses E once | Another name is nearer: moves on, doesn't press |
| 7. Check | "Purchased Titan!" at the top, or the name is gone | Counts it. A second wanted troop: back to step 5 | No sign of it in 2 s: one more try, then skips it |
| 8. Return | "E Roll!" again | Back to step 1 | Not there: go to "Lost" |

The game's reveal takes most of a round, so about 15 rolls a minute is the ceiling, less when it buys. The
time it can save is between the names coming up and the next E.

## Reading the names

- A version is a word in front: Gold, Golden, Rainbow, Frozen, Inverted. Any word is accepted, so new versions work too.
- The reader makes mistakes, such as "Atlar Walker", "Titen" and "Madevac". One wrong letter is allowed in Titan and Medevac, two in each half of Atlas Walker.
- Names can run together ("OrbitalMech Atlas Walker"). The walk aims at the right part of the line.
- A name counts with its price or odds beside it, or when it is read twice in a row.

Things that look like a match and aren't:

- "Titan Pack", a Robux pack at the right edge
- "Purchased Titan!", "You rolled a ... Titan!" and "New troop! ... added to your Index"
- "Auto Roll", right under "Roll!", which is a paid offer on the R key

## What it may press

- E, on "Roll!" and "Buy!" only
- W, A, S, D and the left and right arrows to move
- Dragging the camera
- The X of a purchase window, and nothing else with the mouse

Everything else is refused, including R, Clear Army, Rebirth and all shop buttons.

## Lost

It turns the camera to find "Roll Troops" or the "Top Distance" board, up to one full circle, and walks back.
If that fails it stops and tells you.

It also stops and tells you when:

- the game disconnects, kicks, or shows a warning or an "are you there" check
- a purchase window's X can't be found
- 10 rolls in a row can't be read
- 3 buys in a row don't go through

You touch the mouse or keyboard: it pauses at once. Claude help isn't used.

## Testing

1. The reading, on frames from the recording: every purchase in it has to be found, and none of the look-alikes.
2. The rounds against a pretend game, with missing prompts, wrong names and purchase windows.
3. The safety tests, then a review of everything that presses keys by a model that didn't write it.
4. On your private server, asking you before each session: only looking, then a run that presses nothing, then one full round while you watch, then longer. Speed comes last.

## Not known yet

- What happens when an army is full, or whether it can be. The recording doesn't show it. Until we know, 3 failed buys stop it.
- What the disconnect screen looks like in this game.
- Whether the walk to each stand is the same every time. If it is, it can walk without looking on the way.
