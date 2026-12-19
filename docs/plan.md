# Raycaster for the Game.com: the plan

A first-person ray caster (Wolfenstein-style: a grid map, walls of one height, a flat floor
and ceiling) on the Tiger Game.com, in hand-written SM8521 assembly built with Game.com
Studio's `gcs asm`. It starts as an experiment: how fast can this machine draw a 3D view?

## The machine, as it matters here

- **Screen:** 200x160, 4 pens. VRAM is column-major: a screen column is 40 contiguous
  bytes, 4 pixels a byte, top pixel in bits 7-6. This suits a ray caster: one ray is one
  column, drawn top to bottom with `mov (rr)+, r`.
- **VRAM is write-only** and double-buffered (pages at `$A000` and `$C000`, LCDC bit 6
  shows one). The CPU can't read back what it drew, so anything incremental keeps its own
  record of what each page holds.
- **CPU:** about 92.6k cycles a frame in the emulator. `mult` (8x8 to 16) costs 24 cycles,
  `div` (16/8) about 45. No 16x16 multiply: build it from `mult`s, or use tables.
- **DMA blitter:** copies rectangles from a 16 KiB image bank in the cart to VRAM, with a
  pen remap. A candidate for drawing wall columns (see milestone 1). The emulator's DMA
  timing differs from the hardware's: `gc-cli run --dma-timing` estimates the real cost.
- **Timing:** from Timer1 (60.3 Hz in the emulator) or vblank, never instruction counts.
- **RAM:** `F400-F7FF` (1 KiB) is the game's. The map, the player and per-column state
  must fit there (a 16x16 map is 256 bytes).

## Milestone 0: the skeleton (done)

Boot from the BIOS's run message, take over Timer1, a main loop that runs the logic per
tick and draws once per frame on the back page, page flips at vblank, the D-pad. The view
is a placeholder: each column gets a made-up wall height (a triangle wave the D-pad
scrolls) drawn by `draw_column`, a CPU column renderer (replaced in milestone 1).
Scenarios `boot` and `scroll` cover it.

**The baseline, measured** (the milestone-0 CPU renderer, since replaced) (`gc-cli profile`, emulator, 2026-12-19): one full-screen draw
(200 columns x 40 bytes = 8000 VRAM writes) takes about **3 frames, 19.9 draws a second**.
`fill`'s single store, `mov (rr2)+, r0`, is 36% of all cycles at about 13 cycles each;
the loop and call overhead is most of the rest. Writing every byte of the screen with
the CPU can't go faster than about 1.1 frames even with no overhead at all, so milestone 1
is about writing fewer bytes, or not with the CPU.

## Milestone 1: fast columns (done)

**What won: DMA wall strips, drawing only what changed.** The CPU can't write a full screen
in under a frame (`mov (rr2)+, r0` is 13 cycles, `mov n(rr2), r0` 11: 8000 bytes is 88k at
best), so the CPU writes no pixels. The strips' image bank (cart banks `$24-$25`, made by
`tools/tables.py`) holds, for every half-height 0-80, two identical lines: a 160-row column
of ceiling (pen 0), wall (pen 2) and floor (pen 1). One DMA copies a ray's strip to its two
screen columns; DMPL draws the wall in pen 3 for a y-side. The DMA works in pixels, so
there are no partial bytes to mask.

Each VRAM page remembers the `heights` byte last drawn in each column (`drawn0`,
`drawn1`; `$FF` until a page's column is first drawn). `draw` (`src/view.s`) skips the
columns that hold what they should, and for the rest copies only the rows that changed:
with the same shade, the two bands between the old and new wall edges; with the other
shade, the span of the taller wall. Standing still, nothing is copied at all.

Plain DMA timing, not the CPU, is the column pass's cost; ray width 2 (item 4) halves the
DMAs as well as the rays. Items 1, 2 and 5 were not needed.

**Measured** (`gc-cli profile`, emulator, 2026-12-19, start pose, cycles a drawn frame):

| Moving | `draw` | with `--dma-timing` | draws a second (DMA timing) |
|---|---|---|---|
| Standing | 5.5k (the compare loop; `cast` skipped) | 5.5k | 59.7 (59.7) |
| Turning right | 21.5k | 25.4k | 41.1 (40.3) |
| Walking and turning | 15.6k | 18.3k | 48.8 (47.0) |

So the column pass is under a quarter of a frame even while turning, against the half a
frame this milestone aimed at.

## Milestone 2: tables and the player (done)

- `tools/tables.py` generates `src/tables.s` (`check.py` fails while it is stale): the
  constants the cart and the tools share (`RAYS`, `WALK`, `TURN`, `RADIUS`...), and in bank
  `$21` (mapped at MMU3): `sec_table` (|sec| of 513 angles in 2048ths of a turn, 8.8,
  capped at 128 cells), the rays' angle offsets (`ray_ofs_hi`, `ray_ofs_lo`) and fisheye
  factors (`ray_k`), `move_cos` (cos x WALK for 256 angles), three half-height tables by
  distance, and the maps from `maps/*.txt` (16x16 text, border all wall). Then the strips.
- The player: `px`, `py` in 8.8 (cell . fraction), `pa` in 256ths of a turn (0 east, 64
  south: y runs down the map). Left and Right turn 2 a tick (169 degrees a second); Up and
  Down walk 12/256 of a cell a tick (2.8 cells a second). Each axis moves on its own and
  stops if the point RADIUS (1/4 cell) ahead on that axis is in a wall, so the player
  slides along walls and never enters one (this was a "later" item: walking through walls
  would send the rays out of the map).
- Scenarios `turn`, `walk` and `slide` assert the pose exactly; `tools/model.py --walk`
  steps the same way.

## Milestone 3: the ray caster (done)

`cast` (`src/cast.s`) runs 100 rays, each 2 screen columns wide, over a 60-degree view:

- A ray's angle is `pa * 8 + ray_ofs[i]`, in 2048ths of a turn (the offsets are atan of the
  ray's place on a flat view plane, so 256 player angles are enough). Its quadrant picks
  one of four copies of the DDA, with the steps (+-1, +-16 through `y * 16 + x`) built in.
- deltaX and deltaY (the distance along the ray between x crossings, and between y
  crossings) are sec and csc of the angle: `sec_table[r]` and `sec_table[512 - r]`. The
  first crossings are those times the player's fraction (two `mult`s each).
- The walk steps the nearer crossing until the cell is a wall (`cmp r0, map(rr8)` with r0
  0: 11 cycles). The distance is the crossing's, minus one delta.
- The fisheye fix scales the distance by cos of the ray's offset (`d - d * k / 256`).
  Fixing the half-height instead saves one `mult` (4% of a frame) but rounds flat walls
  into 1-pixel steps, so it was dropped.
- The half-height is a table lookup by distance range (`hh_near`, `hh_far`, `hh_far2`:
  1/64, 1/16 and 1/4 cell steps); under 1 cell the wall fills the column. Bit 7 of the
  `heights` byte is set for a y-side.
- `cast` returns at once when the pose hasn't changed since the last cast.

**Testing:** `tools/model.py` is the same integer maths in Python. Test carts
(`tests/carts/ray-*.s`) fix a map and pose, one per quadrant and two from grid lines (the
fraction-0 cases), and their scenarios assert all 100 `heights` bytes against the model.
`wander` walks and turns, then checks both pages against `redraw`, the same pose drawn
whole: the same hash, so drawing only changes builds the right picture.

**Measured** (as above): `cast` is about 69k cycles a frame turning and 65k walking:
roughly 690 cycles a ray, of which the DDA is a third. With the column pass that is just
over a frame, so a moving view runs at 40-50 draws a second, not 60. Where to look next,
if that matters: the per-ray setup (two `frac`s for the first crossings, about 150
cycles), fewer rays (a narrower view with a HUD), or casting half the rays a frame while
turning.

## Later

Doors; textured walls (4 shades suits simple patterns: more strips per half-height, a
column of texture each, by DMA); wall types from the map's values (1-9 are walls, all
alike so far); sprites (billboarded, clipped against `heights`); a HUD; a release cart
name; sound; faster casting (above).

Done: the menu icon, `art/icon.txt` (64x64 characters, one per pixel), packed by
`tools/tables.py` into lines 192-255 of the strips' image bank and named by `.icon` in
`src/engine.s`. The BIOS shows it only on the chooser it draws when two carts are in
(with one, Cartridge launches the game at once): `gc-cli run --cart out/raycaster.tgc
--cart2 OTHER.tgc --frames 1000 --tap 700:30:40:30 --screenshot x.png` shows it, under
the console BIOS (not in this repo).

## Testing

As in Ants vs Marbles: `tools/check.py` builds the carts and runs every scenario in
`tests/scenarios/` headless with `gc-cli check`, printing only failures and a total.
Scenarios assert RAM by label (`ram = ["@pa=38"]`) and run on the emulator's open BIOS
(`open_bios = true`), so they start in a few frames and need no BIOS dumps. Performance is
measured with `gc-cli profile`, not by stubbing code out.
