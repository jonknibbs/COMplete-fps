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
scrolls) drawn by `draw_column` (`src/view.s`), the routine the ray caster will end in.
Scenarios `boot` and `scroll` cover it.

**The baseline, measured** (`gc-cli profile`, emulator, 2026-12-19): one full-screen draw
(200 columns x 40 bytes = 8000 VRAM writes) takes about **3 frames, 19.9 draws a second**.
`fill`'s single store, `mov (rr2)+, r0`, is 36% of all cycles at about 13 cycles each;
the loop and call overhead is most of the rest. Writing every byte of the screen with
the CPU can't go faster than about 1.1 frames even with no overhead at all, so milestone 1
is about writing fewer bytes, or not with the CPU.

## Milestone 1: fast columns

Get the column pass under about half a frame, leaving the other half for the rays.
Try each with `gc-cli profile`, keep what wins, record the numbers here:

1. **Write only what changed.** Keep, for each page, the half-height and shade last drawn
   in each column. Ceiling and floor never change, so a new frame writes only the band
   between the old and new wall edges (and the wall itself when the shade changes).
   Walking forward changes a few bytes a column; turning changes more.
2. **Unroll the fill:** jump into a run of 40 `mov (rr2)+, r0` at the right place instead
   of looping, to drop the `dbnz` and the calls.
3. **DMA wall strips:** an image bank holding a precomputed column for every half-height
   (81 of them, per shade); one DMA per screen column, 1 or 2 pixels wide. Check the cost
   with `--dma-timing` as well as in the plain emulator.
4. **Fewer, wider rays:** 100 rays drawn 2 pixels wide halves the ray work. It doesn't
   halve the VRAM writes (a byte is 4 rows of one column), unless the DMA draws the pair.
5. **A smaller view:** e.g. 160x96 with a status bar, which also leaves room for a HUD.

## Milestone 2: tables and the player

- `tools/tables.py` generates `src/tables.s` (never edited by hand): sine/cosine for 256
  angles (8.8 fixed point), and a reciprocal or height table (distance to half-height).
- The player: position in 8.8 fixed point (map cell . fraction), an angle of 0-255. The
  D-pad turns (left/right) and walks (up/down); collision against the map comes later.
- Tests: peek the position and angle after scripted presses, exact values.

## Milestone 3: the ray caster

- A 16x16 map of bytes (0 empty, 1+ wall types) in ROM, copied to RAM if it needs to change.
- Per column: the ray's direction from the player's angle plus the column's angle offset
  (a table), a DDA walk through the grid, the perpendicular distance (no fisheye), the
  half-height from the table, and the shade from which side was hit (x side pen 2,
  y side pen 3), into a `heights` buffer; then the column pass draws the buffer.
- **Testing:** `tools/model.py`, a Python model of the same integer maths, gives the exact
  `heights` for a test cart's map and pose (`tests/carts/`), and the scenarios assert those
  bytes. A picture hash is only for a fixed scene, blessed after looking at it.

## Later

Collision and sliding along walls; doors; textured walls (4 shades suits simple
patterns, perhaps via DMA strips); sprites (billboarded, clipped against the `heights`
buffer); a HUD; the menu icon (`.icon`) and a release cart name; sound.

## Testing

As in Ants vs Marbles: `tools/check.py` builds the carts and runs every scenario in
`tests/scenarios/` headless with `gc-cli check`, printing only failures and a total.
Scenarios assert RAM by label (`ram = ["@phase=78"]`) and run on the emulator's open BIOS
(`open_bios = true`), so they start in a few frames and need no BIOS dumps. Performance is
measured with `gc-cli profile`, not by stubbing code out.
