# How Macros looks and sounds

Read this before changing a screen or a sentence. It comes from what the user said on 2026-12-31:

- The first window (glows, gradients, boxes in boxes, slogans) looked made by an AI.
- The second (a band of solid colour, keys with edges, time shown as strips) was worse: colours far too strong,
  strips hard to read as numbers, too little detail, old-fashioned.
- The third (glass, but every section in a rounded box) had too many boxes. The user asked for liquid glass and other ways
  to set sections apart, keeping rounded boxes only where they fit.
- So: modern, see-through, open sections, quiet colours, exact numbers, plenty of detail, plain words.

## The idea

It looks like a current macOS app. The window is glass, and what is behind it shows through. The page puts numbers first: a time
is shown as a time, and any bar beside it only supports it.

## Glass and boxes

- Glass shapes (`--glass`, `--rim`) are for what you press or pick, and for the one thing it is working on: buttons, the chosen
  macro, the machine it is walking to, windows that float over the page. The light on a button follows the pointer.
- Sections are not boxes. They are set apart by space, a heading, and a hairline that fades out (`--rule`).
- A thing can have its own shape instead of a box: a machine is a time over a glass tube that fills, a rolled troop stands on a
  glass disc.
- The sidebar meets the page at an edge that catches the light. Pages fade out at the top and bottom.

## The scenes

- A theme is a scene that fills the whole window, behind the text (`scene.js`): a still picture painted once and what moves on
  it. The sidebar shows it clear; the page lays a veil over it so that numbers stay easy to read. Nothing in it may be brighter
  behind the numbers than the numbers. Six themes also have a figure at the foot of the sidebar (`art/*.svg`).
- Every scene does something of its own: it answers the pointer or a click on an empty place, and a delivery or a buy sets it
  off. The line under the themes says what.
- It moves only while the window is in use. Behind Roblox, and in the panel over the game, it stands still and costs nothing.
- A new theme spreads from the drop that was clicked. Pointing at a machine marks its line under Next to finish, and back.
- All drawings are our own: no game art, nothing traced or copied from a brand or a show. No characters: a figure
  drawn in code never looks right (the user had one taken out). Use the things, places and spells of a show instead, as close
  to the show as we can draw them. Credit *Frieren: Beyond Journey's End* in the README at release (the user's wish).
- The taste to aim for (the user's wallpaper, a clear indigo night with comets, and their drone gallery): chill, clean, pretty.

## Colour

- The theme (Settings > Theme) colours the glass: three colours in `themes.css`, washed over what is behind the window. The
  user found plain glass gray. Ocean is the default. The panel in the game follows it. Light or dark is the Mac's, or chosen.
- The user likes blue, black, gray and white, sometimes green and orange.
- Text and surfaces are neutral. The Start button is plain black or white.
- Each macro has one soft tint, for the chosen page's icon and links. Each food has one, for its progress line and the machine
  the macro is walking to. The pictures of the food are the only strong colours.
- Gradients only as light on glass. No glow, no coloured shadows. Red only for something wrong.
- Light and dark follow the Mac. The panel in the game is always dark.

## Layout

- The status and the buttons are at the top of every page, so Stop is always in reach.
- Now, from top to bottom: five figures, the 15 machines (or the last roll), what finishes next (or what was bought), what
  happened lately.
- A machine has its number, percentage, time left to the second, finish time and tube.
- Settings: the group's name on the left, its settings on the right.
- The type is the system font. Numbers have fixed-width digits.
- Nothing may be cut off at 920 x 640.

## Motion

- It answers a touch or shows a change. Nothing moves by itself.
- Buttons shrink a little when pressed and spring back. The selection slides between macros. New events drop in. Food that lands
  tints its place for a moment.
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
