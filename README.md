# COMplete FPS for the Game.com

<img src="docs/social-preview.png" alt="COMplete FPS for the Tiger Game.com: the title screen, monsters in a hall, the gate and the intermission">

A first-person shooter for the Tiger Game.com: a ray caster written in hand-written SM8521
assembly, built with [GC COMplete Studio](https://github.com/jonknibbs/gc-complete-studio)'s
assembler and tested headless on the [COMplete emulator](https://github.com/jonknibbs/COMplete).
It comes with a level creator for drawing your own maps and art.

<p>
<img src="docs/images/walls.png" width="32%" alt="A hall of textured walls: brick, stone and a grate">
<img src="docs/images/door-half.png" width="32%" alt="A door sliding open in its frame">
<img src="docs/images/brute.png" width="32%" alt="A brute close up, with the shotgun raised">
</p>

**Status:** version 0.1.0, playable in the emulator. Three levels, monsters, doors and keys,
music and two-player co-op over the link cable. It has not yet been tried on a real console.
See [CHANGELOG.md](CHANGELOG.md) for what's in each version and [docs/plan.md](docs/plan.md)
for the design and the measurements.

## What's in it

- **Three levels**, The Gate, The Halls and The Depths, chosen on the title screen. Each
  starts with a card of its number and name. At its exit switch, an intermission shows the
  monsters killed, the items picked up and the time taken.
- **Textured walls** of brick, riveted panels, stone, wood and grates. The cart casts 100 rays
  a frame through a 16x16 map (a DDA in 8.8 fixed point, no fisheye) and draws the walls with
  the console's DMA blitter from precomputed strips, copying only the columns that changed.
  It runs at 60 frames a second standing still and a steady 30 while moving, in the emulator.
- **Doors** set back in their frames, which slide aside and shut again after a few seconds,
  and **locked doors** that open only for a player holding a key.
- **Monsters and brutes** that wait until they see you, then come at you, opening doors in
  their way, and strike. A **shotgun**: three shots kill a monster and six a brute, and each
  takes a round.
  When your health runs out, the level starts again.
- **Health packs and boxes of rounds**, taken by walking over them. A bar under the view shows
  the level's map with you on it, your health, your rounds, your key, and a prompt when a door
  can be opened.
- **Music** for the title and each level, and sound effects.
- **Two-player co-op** over the link cable (below).

## Playing it in the emulator

You need the cart, `COMplete FPS (2026) (Homebrew).tgc`, from the
[latest release](https://github.com/jonknibbs/COMplete-fps/releases/latest) (or build it
as below), and the [COMplete emulator](https://github.com/jonknibbs/COMplete), 0.2.5 or later:
take a ready-built app for Windows, macOS or Linux from its
[releases page](https://github.com/jonknibbs/COMplete/releases).

The console's BIOS is not included with the emulator, but you don't need it: the game runs on
the open BIOS in COMplete's
[`emulator/demo/`](https://github.com/jonknibbs/COMplete/tree/main/emulator/demo) folder.

1. Download `open-internal.bin` and `open-kernel.bin` from that folder.
2. In the app, choose **File → BIOS → Load BIOS…** and pick `open-internal.bin`, then
   `open-kernel.bin`.
3. Open the cart. The title comes up at once.

If you have dumps of your own console's BIOS, you can load those instead. The console's menu
boots first: tap the cart's icon to start the game.

### In colour

Each release also has a colour pack for COMplete, `COMplete.FPS.2026.Homebrew.gcpack`: brick,
stone, wood and steel walls under a slate ceiling, red monsters, violet brutes, green barrels,
an amber HUD and an orange title. The Game.com's screen is four greys, so the colour is the
emulator's: the cart is the same either way.

1. Download the `.gcpack` from the same release as the cart (a pack fits one build of the
   cart: the release notes give the name to install it as, the cart's CRC32).
2. Copy it into COMplete's `colour-packs` folder (create it if it isn't there), named
   `<CRC>.gcpack`: `%APPDATA%\COMplete\colour-packs` on Windows,
   `~/Library/Application Support/COMplete/colour-packs` on macOS,
   `~/.config/complete-gamecom/colour-packs` on Linux, or `settings/colour-packs` beside a
   portable install.
3. Open the cart: the pack loads with it. **Video → Colour packs** turns packs off.

To try it without installing it, open it with **Open...** in **Tools → Colourize...**, or run
`gc-cli run --cart <cart> --colour-pack <pack>`.

<p>
<img src="docs/images/colour/title.png" width="32%" alt="The title in colour: COMPLETE FPS in orange over the levels in cream, between bands of brick">
<img src="docs/images/colour/halls.png" width="32%" alt="The halls in colour: red brick walls, olive doors in steel frames, a slate ceiling and a brown floor">
<img src="docs/images/colour/crowd.png" width="32%" alt="Lamps, green barrels and a red monster in colour, with the amber HUD and the red health bar">
<img src="docs/images/colour/stone.png" width="32%" alt="Rough stone walls round a rusted grate, in colour">
<img src="docs/images/colour/brute.png" width="32%" alt="A violet brute close up, with the gunmetal shotgun raised">
<img src="docs/images/colour/intermission.png" width="32%" alt="The intermission in colour: THE GATE COMPLETE in orange, the counts in amber">
</p>

`colour/colours.txt` is the pack's source: a ramp of four colours for each picture in `art/`
and each part of the HUD and the screens. `python tools/colour.py` writes the pack for the
current cart into `out/colour/`; `--screenshots` makes the pictures above again (and the rest
in `docs/images/colour/`).

## Controls

The keys are COMplete's defaults.

| Game.com | Keyboard | In the game |
|---|---|---|
| Direction pad, left and right | Left and Right arrows | Turn |
| Direction pad, up and down | Up and Down arrows | Walk forward and back; move through the title's list |
| A | Z | Open the door ahead, or press the exit's switch; choose on the title and go on from a card |
| B | X | Fire the shotgun |
| C | A | Show the frame rate |
| Menu | Enter | Back to the title |
| Sound | M | Mute |
| Power | P | Turn the console off (under the console's own BIOS; the open BIOS has no power-off) |

## Two players

Co-op needs two consoles joined by the link cable, each with the cart in. In COMplete, **Tools
→ Link play** joins two emulators over the network (**Host** and **Join**), or plays both in
one window (**Play both here**), each player with their own screen and keys.

1. On both consoles, choose **EXTRA RAM** on the title and turn it on (below).
2. On both, choose **2 PLAYERS** and press A. The consoles link, and both start the first
   level.

Both players play the same level at once, and the monsters go for whoever is nearer. A player
whose health runs out starts again at the level's start while the level goes on. At the exit
both go on to the next level, and Menu on either console takes both back to the title.

### EXTRA RAM

The Game.com gives a cart very little RAM, and co-op needs more. **EXTRA RAM** on the title
borrows the top 252 bytes of the console's battery-backed store, which the console's Phone
Book also uses. It is off at every start. Turning it on first checks where the Phone Book's
entries end:

- If they end below the game's space, nothing of the Phone Book is touched.
- If they reach it, a warning says so: A erases the Phone Book to make room, and B keeps it
  and leaves EXTRA RAM off.

The game clears its space when you turn EXTRA RAM off and when you press Power. On a real
console, losing power or a crash with EXTRA RAM on could leave its bytes behind, and whether
the console then clears its battery RAM (the Phone Book and other games' saves) at the next
start is not known: see [docs/extended-ram.md](docs/extended-ram.md). In the emulator there's
nothing to lose.

## Building and testing

You need Python 3.10 or later, and two tools checked out and built in release mode, by default
in folders beside this one:

- `gcs` from [GC COMplete Studio](https://github.com/jonknibbs/gc-complete-studio)
  (`cargo build --release -p gcs`), in `../Game.com development tooling`;
- `gc-cli` from the [COMplete emulator](https://github.com/jonknibbs/COMplete)
  (`cargo build --release -p gc-cli`), in `../Game.com Recomp/emulator`.

Set `GCS` and `GC_CLI` (or `GC_STUDIO` and `GC_EMULATOR`) to use them from elsewhere.

```
python tools/check.py      # builds out/complete-fps.tgc and runs every test
python tools/build.py      # builds the cart only
python tools/run.py        # builds it and plays it in COMplete's window (gc-desktop)
python tools/tables.py     # after changing tools/tables.py, a map in maps/ or the art in art/
python tools/colour.py     # the colour pack for the cart, in out/colour/
```

The tests are headless scenarios (`tests/scenarios/`) that play the cart in `gc-cli` and check
its RAM byte for byte against a Python model of the ray caster (`tools/model.py`).
[docs/release.md](docs/release.md) says how a release is made.

## The level creator

`editor/` holds COMplete FPS's level creator, a desktop program written in Rust. It paints maps
using the game's own art, tells you straight away whether the cart will accept a map, lets you
walk round the map, and draws the art.

### Loading it

You need Rust (`cargo`) and Python 3 on `PATH`. Python runs `tools/tables.py`,
`tools/build.py` and `tools/run.py` when you save art or levels, build the cart or play it.
Playing needs the emulator's window, `gc-desktop` (`cargo build --release -p gc-desktop` in
the emulator's repo; set `GC_DESKTOP` to use another).

```
cargo build --release --manifest-path editor/Cargo.toml        # once, and after editor changes
editor/target/release/complete-fps-editor                          # opens a new map
editor/target/release/complete-fps-editor maps/start.txt           # opens a map
```

On Windows the program is `editor\target\release\complete-fps-editor.exe`. You can also start it
by double-clicking that file. Run it from somewhere inside this repo, or leave the program in
`editor/target/`. It looks upward from where it is for `art/`, `maps/` and `editor/rules.txt`,
and stops with an error if it cannot find them.

`complete-fps-editor --check maps/*.txt` prints each map's verdict, one line per map, without
opening a window; `complete-fps-editor --levels maps/levels.txt` prints the level list's.

### A guide

The window is laid out like GC COMplete Studio's editor and uses the same look: menus and the
main buttons along the top, a list on the left, what you are working on in the middle, an
inspector on the right, and a status bar along the bottom. **View > Theme** switches between
dark, light and your system's setting, and the editor remembers your choice.

Along the top:

- The menus: **File** (new, open, save, revert), **Edit** (undo, redo), **View** (the sides,
  the theme), **Build** and **Help** (the keyboard shortcuts).
- **Map**, **Art** and **Levels**, the three sides (Ctrl+1, Ctrl+2, Ctrl+3), and the name
  of the open file, with *(unsaved)* after it when it has changes.
- Save, Undo and Redo, then **Build** (Ctrl+B), which runs `tools/build.py` to make
  `out/complete-fps.tgc` from the art and maps as they are saved.
- **Play this map** (F5, on the Map side) saves the map, builds a cart that starts on it at
  its start, and plays that in the emulator's window. A map that is one of the game's levels
  plays as that level, so its exit shows the intermission and goes on to the next level. Any
  other map's exit goes back to the title. On the other sides the button is **Build and
  play**, which opens the game on its title screen.

The status bar says what happened last: a tick when something worked, a warning sign when it
did not. A spinner turns while a tool runs. If a tool fails, **Details** (or **Build > Last
tool's output**) shows everything it printed. On the right, the status bar shows the cell or
texel under the mouse.

If you are about to open another map, open other art or quit while something has unsaved
changes, the editor asks whether to save it first.

**Making a map (the Map side)**

1. Use **File > New map** (Ctrl+N) for a map with walls round the edge, a start and an exit.
   **File > Open map…** (Ctrl+O) opens one, and **File > Open from maps/** lists the maps.
2. Pick a tool from the **Paint** list on the left, or type its letter (shown on the right of
   each row), then paint on the 16x16 grid. The left button paints and the right button
   clears a cell to floor. You can drag to paint several cells. The tools are:
   - `.` floor; `#` and `1`-`9` walls (the types in `art/wall<n>.txt`)
   - `D` a door, `L` a locked door (it needs a key). A door needs walls on two opposite sides.
   - `X` the exit: a wall whose switch ends the level when the player presses A on it
   - `^ > v <` the player's start, facing north, east, south or west
   - `a`-`d` sprites, which are solid scenery
   - `M` a monster, `N` a brute (a tougher monster)
   - `+` a health pack, `*` a box of rounds, `K` a key
3. The inspector on the right has four sections:
   - **Walk-through**: click the view or **Walk**, then walk with the arrow keys or WASD.
     Space opens a door and Esc stops. **Back to the start** puts you back on the start. This
     is a preview in the editor, not the cart itself.
   - **Checks**: whether **the cart takes it** (or why it won't, in red), the counts of
     monsters (at most 8), things (sprites and pickups, at most 32) and doors (at most 8) as
     bars, and whether it is **a level**: whether the exit can be reached from the start.
     These are the same rules as `tools/tables.py`.
   - **In the game**: whether the map is one of the game's levels.
   - **Notes**: the map file's `;` comment lines.
4. Save with Ctrl+S, or **File > Save map as…** (Ctrl+Shift+S), into `maps/`. Ctrl+Z and
   Ctrl+Y undo and redo.

**Putting a map in the game:** saving a map does not put it in the game. Press **Play this
map** to try it on its own. To make it one of the game's levels, add it on the Levels side.

The cart is full: each map in `maps/` takes a bank of it, test maps included, and there is
room for only one more. To add more, remove maps you don't need first.

**Choosing the levels (the Levels side)**

- Each card is a level, in the order the game plays them: its map, its tune (from `music/`)
  and its name. The title screen lists the names, and each level starts with a card showing
  its number and name. Names are capitals, digits, spaces and `:`, at most 11 characters.
- The arrows move a level up or down, the bin removes it (its map stays in `maps/`), **Add a
  level** adds one (at most 5), and **Edit the map** opens its map on the Map side.
- Under each level, the editor says whether the cart takes it. A level's map needs a start
  and an exit. In amber, it warns if the exit can't be reached from the start.
- Save (Ctrl+S) writes `maps/levels.txt` and runs `tools/tables.py`, which remakes the title
  screen, the cards and the cart's level table. **File > Revert to saved** goes back to the
  list as saved.

**Drawing art (the Art side)**

- Pick a file from the list on the left: the walls first, then the door, sprites, monsters,
  pickups, the other player and the gun. Each shows what its file says it is. The font is not
  on the list.
- Pick a pen from the swatches above the canvas, or type 0-3. The left button draws and the
  right button picks up the pen under the mouse. Pen 0 (`.`) is see-through in sprites, shown
  as a checkerboard, and walls and doors cannot use it.
- **As the game shows it** previews the art: a wall's light side (east and west faces) and
  dark side (north and south), or a sprite over the ceiling and floor.
- A wall can be a **Texture** (a picture) or a **Shade** (one plain pen on each side, which
  takes 4 bytes). `wall1` must stay a texture. A texture takes 8 KiB of the cart for each of
  its columns that no other wall has, at most 64 KiB. Columns that repeat, in the same wall or
  in another wall with the same colours (`colour/colours.txt`), are stored once. So a wall
  that is another wall with a picture, a sign or a vent on it costs only its new columns.
  Four are: `wall6` a torch on stone (4 new columns), `wall7` a hazard plate on the panel
  (mirrored, 3), `wall8` a painting on brick (6) and `wall9` cracked brick (4). `wall8`'s line
  in `colour/colours.txt`, `art wall8 brick 1-6:1-7=painting`, colours it as brick but for
  texel columns 1-6, rows 1-7, the painting, which take a ramp of their own.
- The **+** next to **Walls** adds the next `art/wall<n>.txt` (up to 9) as a shade. Paint it
  into maps as its digit. All nine are taken now: to add one, redraw one you don't use.
- Save (Ctrl+S) writes the file and runs `tools/tables.py`, which remakes the tables, strips
  and `editor/rules.txt`. Then build the cart to play it. Anything you draw shows at once in
  the map and the walk-through, even before you save it.

**Pictures of the window:** `cargo test --release --manifest-path editor/Cargo.toml --
--ignored shots` draws each side in both themes, without opening a window, into
`out/editor/`.

## Clean-room policy

This project contains no code, graphics, fonts, BIOS data or development tools from Tiger
Electronics, and nothing from the leaked SDK. Every picture, tune and line of code is new.
Hardware behaviour comes from public documentation and from observing the emulator. Please
don't attach ROMs, BIOS dumps or SDK files to an issue or pull request.

## Licence

MIT, see [`LICENSE`](LICENSE). The level creator bundles the Inter font (The Inter Project
Authors) under the SIL Open Font License, and Phosphor's icons (Phosphor Icons) under the MIT
licence: see [`editor/fonts/README.md`](editor/fonts/README.md).

## Trademarks

Game.com is a trademark of Tiger Electronics, now owned by Hasbro. This project is not
affiliated with, endorsed by or sponsored by Tiger Electronics or Hasbro. The name is used only
to describe the hardware the game runs on.
