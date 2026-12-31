# How Macros looks and sounds

Read this before changing a screen or a sentence. It comes from what the user said on 2026-12-31:

- The first window (glows, gradients, boxes in boxes, slogans) looked made by an AI.
- The second (a band of solid colour, keys with edges, time shown as strips) was worse: colours far too strong,
  strips hard to read as numbers, too little detail, old-fashioned.
- So: modern, see-through, quiet colours, exact numbers, plenty of detail, plain words.

## The idea

It looks like a current macOS app. The window is glass, and what is behind it shows through. Surfaces are thin tints of white
or black, never a solid colour. The page puts numbers first: a time is shown as a time, and any bar beside it only supports it.

## Colour

- Text and surfaces are neutral. The Start button is plain black or white.
- Each macro has one soft tint, for the chosen page's icon and links. Each food has one, for its progress line and the machine
  the macro is walking to. The pictures of the food are the only strong colours.
- No gradients, no glow, no coloured shadows. Red only for something wrong.
- Light and dark follow the Mac. The panel in the game is always dark.

## Layout

- The status and the buttons are at the top of every page, so Stop is always in reach.
- Now, from top to bottom: five figures in one strip, the 15 machines, what finishes next, what happened lately.
- A machine's tile has its number, time left to the second, finish time, percentage and progress line.
- Tiles are for the machines, because there really are 15 separate ones. Figures share one strip, settings one panel per group.
  Don't put a box inside a box.
- The type is the system font. Numbers have fixed-width digits.
- Nothing may be cut off at 920 x 640.

## Motion

- It answers a touch or shows a change. Nothing moves by itself.
- Buttons shrink a little when pressed and spring back. The selection slides between macros. New events drop in. Food that lands
  tints its tile for a moment.
- 150 to 450 ms, transitions where the user can reverse them. Reduce Motion shows the end state.

## Words

- Say what happened or what to do. Then stop.
- Write "Pause when I touch the mouse or keyboard", not "You stay in control".
- Name the macro, or say "it". Never "the bot" to the user.
- No slogans, no welcome, no cheering.
- No semicolons, no dashes to join thoughts, no small capitals above a heading, no status pills.
- One explanation per setting, and none where the name is enough.
- A button says what it does: "Forget them", not "OK".
- Say when something is unknown: "Not read".

## Checking

Take pictures of the app's own page in light, dark, paused, counting down, empty and at 920 x 640, with something colourful
behind it. Look at the real window as well: a picture of the page leaves out the glass.
