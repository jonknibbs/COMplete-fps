# Raycaster for the Game.com

An experiment: a first-person ray caster for the Tiger Game.com, written in SM8521 assembly
and built with [Game.com Studio](https://github.com/jonknibbs/gc-complete-studio)'s assembler, `gcs asm`.

Status: milestones 0-3 done, textured walls, sprites, doors, a HUD, sound effects, music, monsters (two kinds) that open doors, pickups, and keys and locked doors. The cart casts 100 rays a frame
through a 16x16 map (a DDA in 8.8 fixed point, no fisheye) and draws the walls with the DMA
blitter from precomputed textured strips (brick, riveted panels, stone, wood and a grate), copying only the
columns that changed, then the sprites (a barrel, a lamp) over them, far to near, hidden
where a wall is nearer; the D-pad walks the player around, sliding along walls, and A
opens the door ahead, set back in its frame, which slides aside and shuts again after a few seconds. Monsters wait
until they see the player, then come at them, opening doors in their way, and strike; B shoots (the gun in the player's hand flashes) the one in the middle
of the view (three shots kill one; a shot takes a round), and when the player's health runs
out the level starts again. Health packs and boxes of rounds lie about, taken by walking
over them; a locked door opens only for the player holding a key. A bar under the view shows the level's map with the player on it, the way they
face, their health, their rounds, a key once they have one, and a prompt when a door can be
opened (or LOCKED). It runs at 60 frames a
second standing still and a steady 30 while moving, in the emulator. See `docs/plan.md`
for the design, the measurements and what comes next.

Controls: Left and Right turn, Up and Down walk, A opens a door, B shoots, C shows the frame rate, Sound mutes.

## Building

You need `gcs` (Game.com Studio, `cargo build --release -p gcs`) and the COMplete emulator's
`gc-cli` (`cargo build --release -p gc-cli`), by default in sibling folders
(`../Game.com development tooling`, `../Game.com Recomp/emulator`); set `GCS` and `GC_CLI`
to use others.

```
python tools/check.py      # builds out/raycaster.tgc and runs the tests
python tools/tables.py     # after changing tools/tables.py, a map in maps/ or the art in art/
```

## The level creator

`editor/` holds Dark Keep's level creator, a desktop program written in Rust. It paints maps
using the game's own art, tells you straight away whether the cart will accept a map, lets you
walk round the map, and draws the art.

### Loading it

You need Rust (`cargo`) and Python 3 on `PATH`. Python runs `tools/tables.py` and
`tools/build.py` when you save art or build the cart.

```
cargo build --release --manifest-path editor/Cargo.toml        # once, and after editor changes
editor/target/release/darkkeep-editor                          # opens a new map
editor/target/release/darkkeep-editor maps/start.txt           # opens a map
```

On Windows the program is `editor\target\release\darkkeep-editor.exe`. You can also start it
by double-clicking that file. Run it from somewhere inside this repo, or leave the program in
`editor/target/`. It looks upward from where it is for `art/`, `maps/` and `editor/rules.txt`,
and stops with an error if it cannot find them.

`darkkeep-editor --check maps/*.txt` prints each map's verdict, one line per map, without
opening a window.

### A guide

The window has two sides, **Map** and **Art**, which you switch between at the top left.
**Build the cart**, also at the top, runs `tools/build.py` to make `out/raycaster.tgc` from the
art and maps as they are saved. A spinner turns while it runs.

**Making a map (the Map side)**

1. Press **New** for a map with walls round the edge, a start and an exit. Or press **Open...**,
   or pick a map from the **maps/** list.
2. Choose a tool from the **Paint** list on the left, then paint on the 16x16 grid. The left
   button paints and the right button clears a cell to floor. You can drag to paint several
   cells. The tools are:
   - `.` floor; `#` and `1`-`9` walls (the types in `art/wall<n>.txt`)
   - `D` a door, `L` a locked door (it needs a key). A door needs walls on two opposite sides.
   - `X` the exit: a wall whose switch ends the level when the player presses A on it
   - `^ > v <` the player's start, facing north, east, south or west
   - `a`-`d` sprites, which are solid scenery
   - `M` a monster, `N` a brute (a tougher monster)
   - `+` a health pack, `*` a box of rounds, `K` a key
3. Under the grid, the editor checks the map with the same rules as `tools/tables.py`:
   - **The cart takes it**, or the reason the cart would refuse it, in red
   - the counts of monsters (at most 8), things (sprites and pickups, at most 32) and doors
     (at most 8)
   - **A level** if the exit can be reached from the start, or **Not a level yet** and the
     reason why
   - the cell under the mouse: its x and y, and the row of the file it is on
4. On the right, click the view or **Walk round it**, then walk with the arrow keys or WASD.
   Space opens a door and Esc stops. **Back to the start** puts you back on the start. This is
   a preview in the editor, not the cart itself.
5. Type notes in **Notes**, which become the map file's `;` comment lines. Then save with
   **Save**, **Save as...** or Ctrl+S, into `maps/`. Ctrl+Z and Ctrl+Y undo and redo. A `*`
   in the window's title means the map has unsaved changes.

**Playing a new map:** saving a map does not put it in the game. Add it to `LEVELS` in
`tools/tables.py` with its name and tune, for example `("mymap", "MY MAP", "halls")`. The
editor says whether the open map is one of the game's levels. Then press **Build the cart**,
or run `python tools/check.py`, and run `out/raycaster.tgc` in the emulator. A level needs a
start and an exit. Each new map also moves the strips up one bank in the cart.

**Drawing art (the Art side)**

- Pick a file from the list on the left: the walls first, then the door, sprites, monsters,
  pickups, the other player and the gun. The font is not on the list.
- Pick a pen from the swatches. The left button draws and the right button picks up the pen
  under the mouse. Pen 0 (`.`) is see-through in sprites, and walls and doors cannot use it.
- **As the game shows it** previews the art: a wall's light side (east and west faces) and
  dark side (north and south), or a sprite over the ceiling and floor.
- A wall can be a **Texture** (a picture, which takes 64 KiB of the cart) or a **Shade** (one
  plain pen on each side, which takes 4 bytes). `wall1` must stay a texture.
- **New wall** adds the next `art/wall<n>.txt` (up to 9) as a shade. Paint it into maps as
  its digit.
- **Save** writes the file and runs `tools/tables.py`, which remakes the tables, strips and
  `editor/rules.txt`. Then build the cart to play it. Anything you draw shows at once in the
  map and the walk-through, even before you save it.

## Licence

MIT, see `LICENSE`.
