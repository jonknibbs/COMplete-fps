# Changes

Each version is a `## VERSION (date)` heading, newest first. `tools/release.py` puts a
version's section in its release's notes.

## 0.1.0 (2026-12-20)

The first release: a first-person shooter for the Tiger Game.com, playable in the emulator.

### The game
- Three levels, The Gate, The Halls and The Depths, chosen on the title screen. Each starts
  with a card of its number and name, and ends at an exit switch with an intermission: the
  monsters killed, the items picked up and the time taken.
- Textured walls of brick, riveted panels, stone, wood and grates, cast 100 rays a frame and
  drawn by the console's blitter. It runs at 60 frames a second standing still and 30 while
  moving, in the emulator.
- Doors that slide aside and shut again, and locked doors that open only for the player
  holding a key.
- Monsters and tougher brutes that wait until they see you, then come at you, opening doors
  in their way. A shotgun: B fires; three shots kill a monster, six a brute.
- Health packs and boxes of rounds lying about; a bar under the view with the level's map,
  your health, your rounds and your key.
- Music for each level and the title, and sound effects.

### Two players
- Co-op over the Game.com's link cable: two consoles, or two in one COMplete window with
  Tools, Link play, Play both here. It needs EXTRA RAM on (below) on both.

### EXTRA RAM
- An option on the title screen, off at every start. On, the game borrows the top 252 bytes
  of the console's battery-backed store, which the Phone Book uses, for co-op. It checks
  first that the Phone Book's entries end below that space, and asks before erasing them if
  they don't. It clears its part when turned off and when Power is pressed.

### The level creator
- `complete-fps-editor`, a desktop program for Windows, built from source: paint maps with the
  game's art, check them with the cart's own rules, walk round them in the game's view, draw
  the art, choose the game's levels, and build and play the cart in COMplete. Dark and light
  themes.

### Known limits
- Not yet tried on a real console.
- With EXTRA RAM on, a console that loses power or crashes mid-game may leave the game's
  bytes in the store. Whether the console's BIOS then clears its battery RAM (the Phone Book
  and other games' saves) at the next start is not known.
