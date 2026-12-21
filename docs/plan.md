# COMplete FPS for the Game.com: the plan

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

**What won: DMA wall strips, drawing only what changed.** (Textured walls, below, changed
the strips and what counts as a change.) The CPU can't write a full screen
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

## Textured walls (done)

Each wall type (a map cell's value, 1-9) has a texture, `art/wall<type>.txt`: 8 texel
columns by 16 rows in the four pens, drawn as the light side shows it; the dark side (y
sides) is each pen one darker, so shading no longer goes through DMPL and the floor's pen 1
is never remapped. Two so far: brick (1, `#` in maps) and a riveted panel (2).

- **Strips:** one per wall type, side, half-height (1-127) and texel column (0-7), as two
  identical lines (the ray's two screen columns): 16 heights an image bank, 8 image banks
  a texture side, 128 KiB. Two types make the cart 1M (banks `$20-$65`). They are far too
  big for assembly text, so `tools/tables.py` writes them as binary files in `out/strips/`
  (not committed; remade when the script or the art changes, before every build) and
  `out/strips.s`, which places them by absolute path, because gcs reads `.incbin` files
  from the entry file's folder. Each entry file includes `out/strips.s` by its own path.
  The icon moved to an image bank of its own, `$24`.
- **Taller walls:** half-heights now run to 127 (a new table, `hh_close`, for distances
  under a cell). A wall taller than the screen shows the middle of its texture, magnified,
  instead of squeezing the whole texture into the column. Under 0.68 cells it is clamped.
- **The texel column:** where along the face the ray hit is the player's fraction on the
  other axis, plus or minus d * |sin| (or |cos|) of the ray's angle (`along`: two `mult`s,
  low byte only). Its top 3 bits are the column, turned round on faces seen looking -x or
  +y, so every face reads left to right. It goes, with the wall type, into `texcols`.
- **Drawing:** a textured wall changes all through when its height changes, so a column
  whose `heights` or `texcols` byte differs gets the span either wall covers copied; the
  ceiling and floor beyond both never change. Each page keeps both bytes per column.
- **Input by tick:** `tick_irq` now samples the buttons on every Timer1 tick into a ring
  (`pads`), and `update` reads the sample for the tick it runs. Before, a slower frame
  changed which ticks saw a press, so `turn`, `walk` and `slide` moved by a tick whenever
  the frame time did (as this change's slower frames showed); now they depend on Timer1
  alone, checked by adding 20k and 60k cycles a frame.

**Measured** (`gc-cli profile`, 2026-12-19, start pose, cycles a drawn frame):

| Moving | `cast` | `draw` | `draw`, `--dma-timing` | draws a second |
|---|---|---|---|---|
| Standing | skipped | 8.6k | 8.6k | 59.7 |
| Turning right | 93.7k | 42.0k | 66.5k | 29.9 |
| Walking and turning | 89.4k | 41.1k | 68.3k | 29.9 |

Texturing costs about 250 cycles a ray in `cast` (the hit's sin and cos, `along`, the
column) and doubles the column pass, so a moving view takes two frames, every frame: a
steady 30 a second, against 40-50 untextured. With the DMA's estimated hardware cost it
still fits in two frames. To win back 60 while moving would need `cast` and `draw`
together under one frame (now about 135k): fewer rays, or a smaller view.

**Tests:** the `ray-*` scenarios, `boot`, `walk` and `wander` assert `texcols` from the
model as well as `heights`; `ray-grid` catches a face read the wrong way round, and
`wander` against `redraw` a column not redrawn when only its texel column changes.

## Sprites (done)

Things standing in a cell, drawn as flat pictures that always face the player: a barrel
(`a` in a map) and a lamp (`b`). A map letter `a`-`i` places a sprite of type 1-9 at the
cell's centre; its art is `art/sprite<type>.txt`, 8 columns by 16 rows over one cell like
a wall texture, `.` (pen 0) see-through. At most 8 sprites a map.

- **Maps:** `map_<name>` is now three parts: the cells the rays see (a sprite's cell is
  empty), at +256 the cells walking sees (`MAP_SOLID`: a sprite's cell is solid, so the
  player stops RADIUS short of it, as at a wall), and at +512 the sprite list
  (`MAP_SPRITES`: a count, then x and y cells and type for each).
- **Strips:** as the walls': one per type, half-height (1-127) and texel column, two
  lines each, 8 image banks a type, after the wall strips (`SPR_IMAGE`). Above and below
  the sprite the strip is pen 0. Still a 1M cart (banks `$20-$85`), room for one more
  sprite type before 2M.
- **Projection** (`project` in `src/sprites.s`, once a pose, after the rays): the
  sprite's offset from the player turned into depth along the view (dx cos + dy sin) and
  lateral across it (-dx sin + dy cos), each term a `frac` of the offset's size by |sin|
  or |cos|, signed by a table for the quadrant. Depth gives the half-height (the walls'
  tables) and a scale, D / depth rays a cell (new word tables, `sc_close` ... `sc_far2`,
  in the same four ranges); lateral times scale places its centre. It is h rays wide: a
  square cell. Hidden under `MIN_DEPTH` (0.25 cells), from 64 cells, or wholly off the
  view. `sproj` keeps, by sprite, its half-height, first ray, the ray after its last and
  the first ray's place in it; `sorder` the sprites far to near (an insertion sort).
- **Drawing:** after the walls, each sprite far to near over the columns it covers, where
  it is taller (nearer) than the wall: texel column (8j + 4) / h by `div`, a see-through
  copy (DMC `$82`, pen 0 left out) over the rows it covers. Only columns the wall pass
  redrew this frame (`fresh`, marked with a frame count) get it: the rest still hold it.
  A sprite whose `sproj` differs from what the page holds (a third part of `drawn0` and
  `drawn1`) first marks its old and new columns not known, so they are redrawn whole.

**Measured** (`gc-cli profile`, 2026-12-19, `occlude` cart turning left, both sprites in
view much of the time): 27.5 frames a second against 29.9 with no sprites; `project` and
the sprite copies are under 2% of the time, the rest is the walls' cast and copy as
before.

**Tests:** `sprites` (the start: `sproj` and `sorder` against the model, and walking into
the lamp stops RADIUS short), `occlude` (the pillar hides half the lamp, column by
column), `redraw` (`sproj` at the wander pose), and the `boot`, `wander` and `redraw`
pictures, blessed again with the sprites in them; `wander` against `redraw` catches a
sprite's old columns not redrawn.

## Doors (done)

A map's `D` cell is a door (up to 8 a map), shown with its own texture, `art/door.txt`
(texture type `DOOR_TYPE`, after the walls': planks in a frame, with a handle). A, facing
a door in the next cell (the way faced, to the nearest quarter turn), slides it open
sideways; it stays open `DOOR_WAIT` (180) ticks, then slides shut, unless the player is
standing in the doorway (then it tries again every tick).

- **Maps:** a door's cell holds `DOOR_CELL` ($80) + its number in both the rays' and the
  walking cells, and the map gains a door list at `MAP_DOORS` (+544: a count, then each
  door's cell). Entry files set `DOOR_START`, how far open every door starts (0 in the
  game; the `door-half` test cart starts at $80).
- **State** (`src/doors.s`, one tick at a time from `update`): by door, `dopen` (0 shut
  to $FF open, in 256ths of a cell: `DOOR_STEP` = 8 a tick, 32 ticks to open), `dmove`
  (0 still, 1 opening, 2 waiting, 3 closing) and `dwait`. Any change to `dopen` clears
  `cast_x`, so the next frame casts again though the player hasn't moved.
- **Rays:** a door is drawn on its cell's faces (not inset like Wolfenstein's, until "Doors set
  into the cell" below: no extra
  step in the walk). It slides towards the face's far end (f 255): where the ray crosses
  the face, f under `dopen` is the open part, and the ray goes on through (all of the face
  at $FF); the rest shows the door's texture from its edge, f - `dopen`. Going on means
  going back into the walk: the hit keeps the walk's registers (`sv4`, `sv10`, `sv12`)
  before `along` overwrites them, and `resume` picks the quadrant's loop (`walk0`-`walk3`)
  by bit tests, since every register is in use there. A wall costs one more bit test per
  hit; the type is read into r0 first, because r7 is half of rr6.
- **Walking:** `cell` sees a door as a wall until `dopen` is $FF.
- **Cart:** the door's strips (256 KiB) make it 2M (banks `$20-$A5`; the file starts at
  bank 0, so bank `$20` is at `$40000`).

**Measured** (`gc-cli profile`, 2026-12-19): turning on the start map, 29.7 frames a
second, as before; standing at a sliding door (every tick a new cast), 43.8.

**Tests:** `door` (A opens it: `dopen` $48 after 9 ticks, open and waiting, closing, shut
again; the view open and shut against the model), `door-walk` (a shut door stops the
player RADIUS short, an open one lets them through), `doorway` (it doesn't shut on the
player), `door-half` (a half-open door's view against the model, and its picture).

## The HUD (done)

A bar of 16 rows under the view (`src/hud.s`): the level's map, a pixel a cell (walls the
bar's black, floor grey, doors and sprites mid grey), with the player a white dot; the
heading to the nearest eighth of a turn (N, NE, E ...); and "A:OPEN" while a shut or
closing door is in the cell ahead (the cell A acts on, `door_ahead`, shared with
`src/doors.s`).

- **The view** is now 144 rows, centred on row 72 (`HORIZON`, `MAX_HALF` 72, `VIEW_H`).
  The strips still centre walls on row 80 of 160 and are unchanged: `band` copies from
  `ROW_SHIFT` (8) rows lower in the strip than it writes, so no strip, height or texel
  column changed, only the pictures.
- **The image:** `tools/tables.py` draws every part into one image bank after the
  sprites' (`HUD_IMAGE`): the bar, each map's minimap (a map's `MAP_MINI` byte names its
  line), the 8 headings, the prompt, the dot. Text is in its own 5x5 font,
  `art/font.txt`, at twice the size. It goes with the strips, so their stamp now covers the
  font and the maps too.
- **Drawing:** `hud_state` (each frame, before the cast) works out `hud_dir`, `hud_door`
  and `hud_cell`; `hud` (after the sprites) copies a part to the back page only when it
  differs from that page's record (`hud0`, `hud1`; $FF at boot draws the whole bar). A new
  cell redraws the minimap, which covers the old dot, then the dot.

**Measured:** turning 29.7 frames a second and standing 59.7, as before: the HUD costs a
few copies when something changes.

**Tests:** `hud` (the heading, N to S as the player turns; the dot's cell), `hud-door` (the
prompt shown, hidden while the door opens and stands open, shown once it shuts; and its
picture), `door-walk` (the dot follows through the door); the other pictures blessed
again with the bar, and `wander` against `redraw` still equal.

## Sound (done)

Sound effects (`src/sound.s`), one at a time on the chip's sine channel (0) or its noise
channel (2): a footstep every 16 ticks of walking (from the first), a thud on walking into
something (once, until the player moves or lets go), a door's slide as it starts to open
or shut (32 ticks, as long as it moves), and a clunk when it stops. Of those asked for in a
tick (`play_sfx`), the highest `SFX_*` plays, replacing the one playing if as high. The
Sound button mutes and unmutes.

- **Timing:** `sound_tick` runs at the end of `update`, once a tick, so an effect's notes
  keep their lengths whatever the frame rate. A note is 4 bytes: length (bit 7: noise),
  time constant, level. The note list follows Ants vs Marbles' sound effects.
- **Walking:** `update` keeps the position before the walk (`ox`, `oy`); `footsteps`
  compares.

**Tests:** `sound-walk` (a footstep, then one thud against a shut door, then silence),
`sound-steps` (3 footsteps in 41 ticks), `sound-door` (slide, then clunk), `sound-mute`
(muted, then unmuted), `door` (4 effects over a door's open and shut). They read `SGC`
(register $40: which channels are on) and `sfx_played`, a count of effects started, since
several ticks can run between two frames. A recording (`gc-cli run --audio`) shows each
sound where expected and silence between.

## Music (done)

An original 8-bar tune in A minor (`music/theme.txt`: note names and lengths in eighths,
`R` a rest; `tempo 8`, ticks an eighth), round and round on channel 1 with a triangle
wave, under the effects (level 10 of 31). `tools/tables.py` makes it `music` (3 bytes a
note: ticks, then the time constant for equal temperament from A4 = 440 Hz, rounded; 0 for
a rest) and `music_wave` in the tables' bank. `music_tick` (`src/music.s`) runs after the
effects' tick: a step a tick, each note quiet for its last 2 ticks so repeated notes
part. Muted, it waits where it is and picks up there.

- **Sharing the chip:** effects own channels 0 and 2, the music channel 1. Each switches
  only its own `SGC` bits off and on (a channel goes off while its time constant changes),
  and `chip_idle` switches the chip off (bit 7) only once no channel is on.
- **Test carts** set `MUSIC_ON = 0` (the game, `src/main.s`, 1), so the effects' scenarios
  still see `SGC` as effects alone.
- **Boot:** `sound_init` copies `music_wave` from bank $21, so it runs after MMU3 maps
  the tables (before that, channel 1's wave read $FF: a flat line, silence).

**Tests:** `music` (the first notes' time constants on channel 1, its wave, the gap at the
end of a note, and the loop at 512 ticks), `music-mute` (muted, the chip off and the tune
held; unmuted, it plays on), `music-fx` (a thud over the music; when it ends, only channel 0
goes off). A recording shows the notes' pitches (A4 440 Hz, C5 523, E5 659, D5 587).

## Monsters (done)

A map's `M` is a monster: a sprite that walks (`src/monsters.s`). Its four frames,
`art/monster1-4.txt` (walking twice, striking, dead), are sprite types after the
`sprite<n>.txt` ones (`MON_TYPE` ..), 8 image banks each (the cart's strips now end at
bank `$E7`). The first level has three, out of sight of the start.

- **Sprites in RAM:** `restart` (at boot, and when health runs out) stands every sprite
  where the map puts it, in `spx`, `spy` (8.8) and `stype`, which `project` and the
  sprite pass read now; a monster's `mhp` (health, bit 7 awake) and `mtime` (ticks to its
  next blow). `project` runs when the pose changes or a sprite moved or changed frame
  (`spr_moved`); the walls are cast again only for the pose.
- **Waking:** a monster sleeps until the player sees it: on the view, in front of the
  wall at its middle ray (from the last frame's `sproj` and `heights`), or until shot.
- **Walking:** awake, it steps `MON_STEP` (6/256, half the player's speed) towards the
  player on each axis, as the player walks: each axis on its own, stopped by walls
  `RADIUS` ahead (and doors until all the way open), and never within `MON_REACH` ($C0)
  of the player or another live monster on both axes at once (`crowded`). The player's
  walk is stopped the same way. Its two walking frames take turns every 8 ticks.
- **Striking:** within `MON_RANGE` ($D0) on both axes, a blow `MON_WINDUP` (20) ticks
  after coming in range, then every `MON_RATE` (45), each 6 off `hp` (40; not a factor,
  so the last blow is floored at 0), its striking frame showing for 8 ticks. At 0 the
  level starts again.
- **Shooting:** B (P1 bit 0, read into `pad` bit 4 in Menu's place) hits the nearest live
  monster on the middle ray in front of the wall: 3 shots kill. Dead, it lies where it fell
  (`MON_DEAD`), no longer solid; `kills` counts.
- **Doors** stay open while a live monster stands in the doorway (`mon_in`).
- **HUD:** "HP" and a bar `HP_MAX` pixels long, one copy from an image strip half full,
  half empty (`HUD_HP_ROW`), drawn when `hp` changes.
- **Sounds:** a shot, a hit (yelp), a blow, a kill (SFX 5-8, highest wins).
- **RAM:** 62 bytes more; `ram_end` is `$F7DE`, 34 bytes to spare. The tables' bank has
  room for one more map (each is about 550 bytes).

**Measured** (2026-12-19): a monster walking up the lair keeps 60 frames a second (its
columns are redrawn whole as it moves, but they are few); turning with one close fills the
view at about 25 (51 draws in 122 ticks), against 29.7 with none.

**Tests:** `monster` (the lair: projected as the model says, wakes on sight, walks with its
frames, stops at `$0340` as `tools/model.py lair 0280 0880 00 --chase 300` says, strikes,
the HUD's bar, the seventh blow floored and the level restarted; the one behind sleeps; a
picture blessed after looking), `monster-shoot` (a miss, two hits, a kill; the body lets
the player by), `monster-pack` (one stops `MON_REACH` behind another; the player can't
walk into one; out of range, the windup starts again), `monster-door` (a shot can't pass
a shut door; the door stays open on a monster in the doorway), `sprites` (the start's
monsters asleep). Every check was tried against a broken copy of its code (17 ways) and
fails.

## Smaller strips (done)

The 2M cart was full: wall, door, sprite, monster and pickup strips reached bank `$F9`. A
wall type took 256 KiB and a sprite type 128 KiB, mostly waste: every strip was a whole
160-row column, ceiling and floor included, though only the wall (2h rows, at most 144)
differs from one strip to the next; the dark side was a second copy; a strip used 160 of
its line's 256 pixels. Now a texture or sprite type takes 64 KiB (4 image banks), and the
cart is 1M again (banks `$20-$85`), with 61 image banks free to `$FF` in a 2M cart: room
for about 15 more wall types, or 15 more sprite types (a monster kind is 4).

- **Strips** hold only the rows the view shows of the wall, min(2h, 144). Half-heights p
  and 128 - p share a line (2p + min(2(128 - p), 144) <= 256 rows; 64 alone), lines
  doubled as before: 64 lines a texel column, 4 image banks a type. `tools/tables.py`
  crops them from the old whole columns (`seen`), so their pixels are the old ones.
  `strip_bank`, `strip_line` and `strip_row` (in `out/strips.s`, which starts in the code's
  bank, after the code) say by half-height where its strip is: a table look-up is cheaper
  than working it out.
- **The dark side** of every wall is its light strip through DMPL `PEN_DARK`, as the door's
  was: with no ceiling or floor in the strip there is nothing for it to spoil, and no second
  copy. (Strips with a few rows of ceiling and floor, to make a small shrink one copy, won't
  work with it: `PEN_DARK` darkens the floor's pen 1, and only pen 0 is free.)
- **The ceiling and floor:** a wall that grew (or changed only its texture) is one copy, as
  before. Where the old wall was taller, or the column is not known, the ceiling and floor
  go back first: `fill_run` looks ahead along the run of columns that shrink, and fills
  them all at once to the tallest old wall's rows, from a 200-line ceiling-and-floor image
  (the icon's image bank, which moved from `src/tables.s` into `out/strips.s`). Then the
  walls, one by one. Turning, about 43 of 97 changed columns shrink a frame, but in about
  1.2 runs: one fill copy each instead of one a column.
- **Speed:** the walls' copy and `dma_go` are written out in `draw`'s loop (the page's
  DMVP in r15), and the shrink test needs no clamping (it shrinks when h < 72 and h < the
  old): `draw` costs what it did.
- **Pickups** are no longer drawn at most `PICK_H` (95) tall: that was to fit their strips
  in the cart. Near, one is now drawn as tall (and wide) as it is.

**Measured** (`gc-cli profile`, 2026-12-19, against the last commit): turning on the start
map, 113 page flips in 240 frames (28.1 a second), as before, and fewer late frames (14
against 16); walking and turning 27.9 and standing 59.7, as before; turning with a monster
close 94 against 95; with `--dma-timing` (the DMA's cost on hardware) turning 94 and 94.

**Tests:** every picture is the same pixel for pixel: every blessed hash passed unchanged,
and screenshots of the old and new builds, once each scene settles, are equal on a tour
of the start map, the key, pickup, occlude and door-half carts (where they differ, a
monster woke a tick earlier or later: waking reads the last frame drawn). `backaway`
(walls and sprites shrinking as the player backs away) matches `backaway-end`, the same
pose drawn whole. `pickup` asserts the near pack's full size from the model. Three
mid-walk checks moved by a tick with the frame times. Every part of the new drawing was
tried broken (10 ways) and fails a check.

## Pickups (done)

A map's `+` is a health pack and `*` a box of rounds (`src/pickups.s`), lying on the floor
(`art/health.txt`, `art/ammo.txt`, sprite types `PICK_TYPE` and after). Walking within
`PICK_REACH` ($A0) of one on both axes takes it if it is any use: a pack gives `HEAL` (15)
health up to `HP_MAX`, and stays at full health; a box `AMMO_BOX` (8) rounds up to
`AMMO_MAX` (99), and stays when full. Taken, its type becomes 0: `project` no longer
places it. `restart` lays them out again. The first level has two packs and a box.

- **Rounds:** B now takes a round (`START_AMMO`, from the entry file: 12 in the game); with
  none it only clicks (SFX_CLICK). The HUD shows a round's icon and the count (two digits,
  the tens blank under 10) in the door prompt's place: the prompt covers it, and the
  pages' records of it go to $FF so it is drawn again when the prompt goes.
- **Cart space:** the 2M cart was full. The HUD's image moved to banks `$22-$23` (empty
  before), but for one byte: the BIOS's second security check reads the cart at `$5673`
  from the header for program id 0, and gcs needs one of its three bytes free to make the
  sum, so `out/strips.s` leaves `SECURITY_GAP` (line 89, rows 204-207, unused) out of the
  image. The pickups' strips stop at half-height `PICK_H` (95, 6 image banks a type instead
  of 8); nearer, one is drawn at 95 (it lies on the floor, so it is mostly below the view).
  Each type's first image bank is in `spr_base`. The strips now end at bank `$FD`.
- **Sounds:** a chime (SFX_PICKUP 9), a click (SFX_CLICK 10).
- **RAM:** `ammo` and the HUD records: `ram_end` is `$F7E1`, 31 bytes to spare. The tables'
  bank has 233 bytes left: no room for another map.

**Tests:** `pickup` (12 shots and a click; a pack left at full health, drawn at `PICK_H`
near, as the model says; a box taken), `pickup-heal` (16 + 15), `pickup-cap` (28 + 15 held
to 40), `pickup-full` (a box left at 99 rounds, then taken at 98, held to 99), `hud-door`
(the count under the prompt, drawn again after), `sprites` (the start's eight sprites).
Every check was tried against a broken copy of its code (15 ways) and fails.

## Keys and locked doors (done)

A map's `L` is a locked door and `K` a key (`art/key.txt`, pickup type `PICK_KEY`). A,
facing a locked door, opens it only with a key, which unlocks it for good; without one it
rattles (SFX_LOCKED 11) and the HUD's prompt reads "LOCKED" instead of "A:OPEN". A key is
always taken, and kept: one opens every locked door (each map has one so far). On the
first level the door into the north-east room is locked, its key in the south-east corner
in place of a health pack.

- **Maps:** a byte at `MAP_LOCKS` (+542), bit n for door n, the doors locked at the start;
  `restart` copies it into `locks` and clears `keys`. `lock_of` (`src/doors.s`) tests a
  door's bit, for A and for the HUD.
- **HUD:** "LOCKED" is a third prompt line in the HUD's image, and the key an icon (16x7)
  after the rounds, drawn while `keys` is not 0: a sixth byte of the pages' records, set
  to $FF with the count's when a prompt covers them, so both come back after. The font
  gained C, D, K and L.
- **The door's dark side through DMPL:** to make room for the key's strips, the door no
  longer has dark strips of its own: `draw` copies its light strip with DMPL `PEN_DARK`
  ($F8: pens 1, 2, 3 to 2, 3, 3; pen 0, the ceiling's, which no texture uses, stays), then
  the floor rows under it with the identity map, by a way of its own (`.door`), so the
  walls' path gains only a compare. `tools/tables.py` refuses a texture that uses pen 0.
  Doing the same for every wall cost 9% of the frame rate while turning (about twice the
  DMA calls for a dark column), so the walls kept their dark strips, until strips without
  a ceiling or floor (Smaller strips) made it free. Pictures of the dark
  door, close, far and sliding open, are the same pixel for pixel as from the old strips
  (the key cart built at the last commit and now). The strips now end at bank `$F9`.
- **RAM:** `keys`, `locks` and the records' sixth bytes: `ram_end` is `$F7E5`, 27 bytes
  to spare. The tables' bank has 231 bytes left (the lock byte took a spare one in each map).

**Measured** (`gc-cli profile`, 2026-12-19): turning on the start map, 139 frames drawn in
the run against 140 before; the dark door costs a second DMA a column only while in view.

**Tests:** `key` (the pack map, facing its locked door, door 1: "LOCKED" and a rattle, the
door shut; walking back over the key, taken and shown; back at the door "A:OPEN", A
unlocks and opens it; then the monsters kill the player, and the restart locks it again
and takes the key back; two pictures blessed after looking, the dark door near and far).
Every check was tried against a broken copy of its code (15 ways) and fails.
`monster-pack` and `monster-door` share the map and still pass.

## The frame-rate counter (done)

C (P1 bit 1, read into `pad` bit 5 in Pause's place) shows or hides the frame rate in the
HUD, in the heading's place: `hud_state` counts, once each 60 Timer1 ticks (`fps_t`), the
frames drawn since the last count (`draws`' low byte against `fps_d`) into `fps`, and
while `fps_on` sets `hud_dir` to $80 + `fps`, so the HUD's usual comparison with the pages'
records draws it when it changes. The two digits (the rounds' routine, now `digits`) start
at `FPS_X`, 4 columns left of the heading, clear of "HP"; the heading blanks those columns
when it comes back. 0 until the first second has been counted.

**RAM:** 4 bytes: `ram_end` is `$F7E9`, 23 bytes to spare.

**Tests:** `fps` (hidden at the start; shown, 60 standing and 30 turning, in both pages'
records; hidden again, the heading back; two pictures blessed after looking). Every check
was tried against a broken copy of its code (6 ways) and fails.

## More wall and sprite types (done)

Three more wall textures, original art in the same 8x16 four pens: rough stone blocks
(type 3, `art/wall3.txt`), upright wooden planks (4) and a metal grate in a riveted frame
(5); and two more sprites, a plant in a pot (`c`) and a stone column (`d`). The first
level's locked room and south-east walls are stone, its short western walls wood, and the
block in the middle a grate. Each type takes 4 image banks (64 KiB): the cart is 2M again,
to bank `$AD`, with 41 image banks free.

- **Types move up:** the door is the last texture (`DOOR_TYPE` 6: texcols `$28-$2F`), and
  the monster's frames and the pickups follow the sprite types (`MON_TYPE` 5,
  `PICK_TYPE` 9). Scenarios' `texcols` and `stype` bytes moved with them.
- **Tests:** `walls` (brick, stone, wood and the grate in one view, against the model, and
  its picture blessed after looking); `boot` and `fps` blessed again (the start's wall is
  wood now). The plant and the column are first placed on the second level (below).

## A bank for each map (done)

The maps left the tables' bank: each is in a cart bank of its own (`MAP_BANK` $26 up),
always at `$8000` (`GAME_MAP`, now a constant), and the level's bank is mapped at MMU4
(8000-9FFF, free: the BIOS isn't called while the game runs). Every reference to
`GAME_MAP + ...` stays as it was; an entry file names its map's bank (`GAME_BANK =
bank(map_start)`), and choosing a level is choosing what MMU4 holds. The strips moved up
after the maps (`tex_bank()`, on an image bank). The tables' bank has 2,958 bytes free
(233 before), and a new map costs 8 KiB of cart, of which the 2M cart has plenty.

**Tests:** every scenario runs on a map mapped this way; all pass unchanged.

## Monsters that open doors, and a second kind (done)

A monster whose step stops in a door's cell opens the door, as A does (`knock`, in
`src/doors.s`: shut or closing, not locked; the slide's sound), and walks on once it is all
the way open; a locked door stays shut against it. And a second kind, the brute
(`art/brute1.txt`-`brute4.txt`, map letter `N`): slower (step 4), tougher (6 shots) and
harder hitting (10 a blow).

- **Kinds:** `MON_KINDS` in `tools/tables.py` (name, letter, shots, step, damage) makes
  `mon_kinds` (4 bytes a kind) and `MON_KIND_N`; each kind has `MON_FRAMES` (4) sprite
  types from `MON_TYPE` (walking twice, striking, dead), so a monster's kind is
  `(stype - MON_TYPE) / 4`, and the pickups follow (`PICK_TYPE` 13). `stat_of` reads a
  kind's stat; the step goes in `mstep_n` for `step_of`. `tools/model.py` steps each kind
  by its own step.
- **Levels:** two new maps, `lobby` (a hall behind a door with a monster in it, and a
  lower room with a brute, the plant and the column) and `vault` (a locked door with a
  monster behind it), each in a bank of its own; for now they are reached by the test
  carts, and by the level select later.
- **Tests:** `monster-opens` (the door shut in its way, opened, walked through, against
  the model), `monster-reopens` (a door closing as it comes), `monster-locked` (a locked
  door stays shut, the monster waits behind it) and `brute` (six shots to kill one, its
  dead frame, the picture blessed after looking). Each of `knock`'s and the kinds' parts
  was tried broken (10 ways) and fails.
- **RAM:** `mstep_n`: `ram_end` is `$F7EA`, 22 bytes to spare. The cart ends at bank
  `$D5`: 21 image banks free.

## A gun to see (done)

A pistol in a fist at the bottom middle of the view (`art/gun1.txt`), and when B fires, a
firing frame for `GUN_FLASH` (6) ticks: the gun recoiled with the muzzle's flash
(`gun2.txt`). Both are 32 x 48, in the icon's image bank (lines `GUN_LINE` 64 up, rows 0-47,
beside the icon and above the ceiling and floor).

- **Drawing:** the gun goes last, over the columns redrawn this frame (as the sprites do),
  one see-through copy for each run of them (`gun_draw`). Columns not redrawn still hold the
  gun from that page's last frame, so `gun_pg` records the frame each page holds: when it
  changes, `draw` marks the gun's 16 columns not known first, and they are drawn whole.
- **White:** the copy's see-through test is on the source pen, before the pen map, so the
  art uses pen 1 where it shows white and `PEN_GUN` ($E0) maps 1 to 0 (white, dark grey and
  black: no light grey, the floor's).
- **Speed:** turning (every column redrawn each frame) draws 299 frames in 640 ticks
  against 308 without the gun, 3% fewer; walking and turning 305 against 304.
- **Tests:** `gun` (the firing frame's time, `gun_pg` by page, the flash's picture blessed
  after looking, and at 40 the walls scenario's view exactly). Every other picture changed
  only inside the gun's box (compared with the build before, picture by picture) and was
  blessed again. Each part was tried broken (9 ways) and fails.
- **RAM:** `gun`, `gun_pg`: `ram_end` is `$F7ED`, 19 bytes to spare.

## Doors set into the cell, and door frames (done)

Doors stand in the middle of their cell, as Wolfenstein's, and the walls either side of the
recess show a door frame (`art/frame.txt`, `FRAME_TYPE` 7: a steel jamb with bolts).

- **Maps:** every door needs walls on two opposite sides (`tools/tables.py` refuses a map
  otherwise). Then a ray can enter a door's cell only by one of its two open faces, and the
  other two are always wall: no door needs its orientation stored, and the frame needs no
  lookup. The vault map's locked door gained its southern wall (its monster moved to row 4).
- **Rays** (`door_x`, `door_y` in `src/cast.s`, and `tools/model.py`): entering the cell at
  distance d, the ray meets the door's plane at d + delta / 2 unless the side's crossing
  comes first. At the plane, the slide is as before (f under `dopen` open, the rest the
  door from its edge). A ray that goes on and crosses the side first hits the wall beside:
  the frame, at that crossing, shaded as that face; otherwise the walk resumes. Ordinary
  walls lost a bit test per hit (doors go straight to their code).
- **Standing in a door's cell,** the walls beside are drawn with their own textures (the
  rays start inside it). It shows only while walking through an open door.
- **Speed:** turning on the first level, 308 frames in 640 ticks (299 before: the bit test
  saved); standing at a sliding door, 50 frames in 64 ticks, as before.
- **Tests:** `door`, `door-half` and `key` (a door facing the other way) against the model,
  and their pictures, with `hud-door`'s, blessed again after looking (the door back in its
  recess, the frames either side). The cart matched the model at 17 angles round the
  half-open door, walking up to it straight and at two angles, round the other door, and
  through an opening door. Each part of `door_x` and `door_y` was tried broken (10 ways)
  and fails. `monster-locked` follows the vault's new map.
- **RAM:** `svd`: `ram_end` is `$F7EF`, 17 bytes to spare. The frame's strips take 4 image
  banks: the cart ends at bank `$DD`, 17 image banks free.

## Levels, an exit and the title screen (done)

The game has a name, **COMplete FPS** (`GAME_NAME`, on the title screen; the cart's `.title`,
the BIOS menu's, is `COMPL FPS`, 9 characters at most), three levels and a title screen to
choose one from. (It was Dark Keep until 2026-12-20.)

- **Maps:** `^` `>` `v` `<` is where the player starts, facing north, east, south or west
  (`MAP_START`: x and y cells, angle), and `X` the exit: a wall of its own type
  (`EXIT_TYPE` 8, `art/exit.txt`, a switch plate, after the door's frame). A facing it ends
  the level (`exit_ahead`, in `src/doors.s`), and the HUD prompts "A:EXIT" in the door
  prompt's place (`hud_door` 3).
- **Levels:** `LEVELS` in `tools/tables.py` (map and name) makes `levels`, each one's map's
  bank; a level's map must have a start and an exit. The first is the old start map (its
  exit in the locked room's east wall), then two new ones: the halls (six rooms either side
  of a wall, the key in the south-west and the exit behind a locked door) and the depths
  (six rooms two by three, the exit room locked from both sides). Each needs its key; a
  script checked that each can be finished.
- **The title** (`src/title.s`): the release cart (`MENU` 1) starts there: `mode` 1, an
  image bank of its own (`title_image`: brick bands, the name, the levels numbered, "A:START")
  copied whole to the back page each frame, then the cursor at the level chosen (`level`).
  Up and Down choose (a click), A plays it (`play_level`: its bank at MMU4, `start_x`,
  `start_y`, `start_a` from its map, `restart`, and `forget`: neither page known). Finishing a
  level plays the next with a fanfare (`SFX_EXIT`), the last goes back to the title; Menu
  (read by `tick_irq` before B takes its bit: `quit`) goes back to the title too. Dying
  restarts the level from its start, now `start_x`..., not the entry file's constants.
- **Test carts** set `MENU` 0 (straight into play on their map and pose, as before) and
  `LEVEL`, the level they count as. The scenarios that ran on the release cart run on
  `tests/carts/play.s`, the first level as it was: none of their numbers or pictures changed.
- **Tests:** `title` (choosing, the click count, playing the halls and the depths from their
  starts, Menu back), `exit` (the prompt, the fanfare, on to the halls whole) and `exit-last`
  (back to the title, the first chosen, and playing it from its start); the title's and the
  exit's pictures blessed after looking. Each part was tried broken (14 ways) and fails,
  but one: clearing `quit` on the way to the title, which the title's tick does anyway, so
  it went.
- **RAM:** `mode`, `level`, `quit`, `start_x`, `start_y`, `start_a`: `ram_end` is `$F7F7`, 9
  bytes to spare. The exit's strips take 4 image banks and the title 1: the cart ends at
  bank `$E9`, 11 image banks free.

## A tune for each level (done)

The title and each level play their own tune: `music/title.txt` (D minor, stately),
`theme.txt` (the first level's, as before), `halls.txt` (E minor, driving) and
`depths.txt` (C minor, slow and low), all original. `TUNES` packs them into `music` one
after another, the first level's first (tune 0, at offset 0, so test carts and the music
scenarios play it as before); each ends in a length of 0 and its own start's offset, so it
loops on itself with no RAM for it. `tunes` gives each one's start, `levels` each level's
tune beside its bank, and `play_tune` starts one on the next tick: `to_title` the title's,
`play_level` the level's.

**Tests:** `music-levels` (the title's first note, the halls' second, the title's again
after Menu, and the title's tune coming round to its own start); `music`, `music-mute` and
`music-fx` unchanged. Each part was tried broken (6 ways) and fails, but one: stopping the
old note in `play_tune`, which the next tick's note does anyway, so it went. No RAM; the
tables' bank holds the four tunes (342 bytes).

## Faster casting: rays in pairs (done)

Turning, a frame drawn cost about 165k cycles of work, `cast` 106k of it (about 1,060 a ray:
the angle 107, the quadrant's first crossings 70-90, the walk 150-500 by how far, the hit
140, the fisheye fix 99), so most frames took two vblanks and one in six three: 27.3 frames
a second at the start, 23.1 in the open box room, where the walks are long.

- **Trimmed** (the same maths): the offsets' table holds twice each ray's offset and the
  cast keeps `pa16`, so no shift a ray; `texcols` stored straight. A few cycles a ray: 27.6.
  (Absolute and indexed loads only reach r0-r7, so `trig` and `ready` stay as they are.)
- **Rays in pairs** (`store` in `src/cast.s`, `cast` in `tools/model.py`): only the even rays
  and the last are always cast. After even ray e, if rays e - 2 and e hit the same face (the
  same cell, `hit_cell` and `prev_cell`; the same shade and type; not a door's frame, whose
  two faces share the door's cell), ray e - 1 between them hits it too: a unit cell can't fit
  between two rays less than one cell apart, and rays 2 apart are under half a cell apart at
  the far end of a 16x16 map (a door's closed part, met only between its flanking walls,
  can't come between either). Its half-height is theirs halved, and its texel column comes
  from the mean of their places across the face (`hit_f`, `prev_f`: 8 bits, not the 3 of
  `texcols`, which put the texel's edge a ray off one time in six on near walls). Else it is
  cast. On 1,500 random poses over five maps 42.5 of the 49 odd rays a frame were averaged;
  against casting them, the drawn half-height was the same 88% of the time and a pixel short
  the rest (2 pixels 7 times in 63,000), and near walls' texel column differed 2.7% of the
  time, always at a texel's edge.
- **Measured** (`gc-cli profile`, 640 frames turning right):

| View | `cast` a frame | frames a second | frames taking 3 vblanks |
|---|---|---|---|
| The start (play.s), before | 105.7k | 27.3 | 54 of 292 |
| The start, after | 80.5k | 29.1 | 16 of 311 |
| By the grate (walls.s), before / after | | 25.9 / 28.0 | 85 / 40 |
| The open box room (redraw.s), before / after | 134k / 99k | 23.1 / 29.9 | 145 / 0 |

  Walking and turning at the start: 28.0. A frame is still two vblanks at best: `draw` is
  about 53k turning, so a frame under one vblank (92.6k) would need `cast` under 30k.
  Further: the same test across rays 4 apart (still under a cell apart, so the argument holds)
  would average more, with a coarser texel column.
- **Tests:** every scenario's `heights` and `texcols` bytes made again from the model (only
  odd rays changed: 2-6 bytes a view); 22 pictures blessed again after looking at each beside
  the build before: 4-276 pixels differ, a texel's edge a ray over, or a wall's edge a pixel
  lower. Four scenarios that read a position mid-walk (`pickup`, `pickup-full`,
  `monster-pack`, `monster-reopens`) see the logic a tick or two further on (or back) as the
  frames' timing changed: the new values are on the model's same paths. Each part of `store`
  was tried broken (11 ways) and fails.
- **RAM:** `hit_cell`, `hit_f`, `prev_cell`, `prev_f` (and `pa8` is `pa16`): `ram_end` is
  `$F7FB`, 5 bytes to spare.

## A level creator (done)

`editor/` is a program of its own, in Rust (eframe and rfd, as the emulator's desktop app):
`cargo build --release --manifest-path editor/Cargo.toml`, then
`editor/target/release/complete-fps-editor [maps/x.txt]`. It paints a 16x16 map with the game's
own art (read from `art/` as it starts: wall types, doors, locked doors, the exit, the
starts by heading, sprites, monsters and pickups, each named in the palette), with undo,
and opens and saves `maps/*.txt` (the notes, the file's `;` lines, kept above the rows).
As it is drawn it says:

- whether the cart would take it: the same rules as `parse_map` in `tools/tables.py`, the
  first broken one in the same words (`rules.rs`); the counts of sprites and doors against
  their limits; and whether it can be a level (a start and an exit, `level_problem`);
- whether a level can be finished (beyond the cart's rules): walking from the start through
  floor, doors, monsters and pickups, a locked door with no key, a key only behind a locked
  door, an exit that can't be reached;
- whether it is one of the game's levels (`LEVELS`), its name on the title and its tune.

**Walk round it:** a view of the map as the game draws it (200 x 144, the LCD's four pens,
walls' dark sides, doors set into their cells between frames, sprites a cell square),
walked with the arrows or WASD and Space for the door ahead. It is in floats, a preview, not
the cart's 8.8 maths (`tools/model.py` is that): from the first level's start it matches the
cart's picture but for a pixel's rounding here and there.

**The rules it shares:** what it can't read from `art/` (the map letters, the limits, the
levels and tunes) `tools/tables.py` writes to `editor/rules.txt`, a generated file (stale
fails `tables.py --check` and `check.py`). `tables.py`'s maps are now read by `parse_map`,
which raises `MapError`, and `level_problem` (the build exits on either, as before).

**Tests:** `tools/editor_check.py` runs `complete-fps-editor --check` on every map and 400
broken copies (cells changed, starts and exits lost or doubled, rows cut short, long or lost,
doors around the limit) and compares each verdict with `tables.py`'s; `check.py` runs it
after the scenarios once the editor is built (409 agree). `cargo test` (7): the game's levels
can be finished, walled-off exits, locked doors and keys, solid sprites against monsters and
pickups; walls, sprites and shut doors stopping the walker, open doors not; a ray at a shut
door (in the middle of its cell), its frame (dark), through it opened, and walls' heights by
distance. Each was tried broken (7 ways: the reach's locked doors, the door's depth, shut doors walked through, the frame's side, heights; the cart's rules' limits and border) and fails.

## Shades, and drawing the art in the level creator (done)

**Shades:** a wall file can be the one line `shade L D` instead of a picture: a plain wall,
pen L on its light side and D on its dark. A texture costs the cart 4 image banks (64 KiB)
of strips; a shade has none. It copies type 1's strips through a DMA pen map that makes
every pen L (or D), since a texture's strips hold only its pens 1-3. `draw` (`src/view.s`)
now reads each type's DMBR and both pen maps from `wall_draw`, 4 bytes a type in the tables
bank, where before it worked out the DMBR and chose PEN_LIGHT or PEN_DARK. Shades take the
types after the exit (`wall_types`: wall files 6 and 7 are types 9 and 10), so adding one
renumbers no other type and no scenario's bytes. Types stay under 16, which `cast`'s `$78`
mask needs (9 wall files at most: 12 types). `art/wall6.txt` is slate (`+ #`) and
`wall7.txt` pitch (`# #`). Pens 0 and 1 are the ceiling's and the floor's, so a shade of
either loses its edge there: the first try, plaster `- +`, vanished into the floor.

- **Cost** (`gc-cli profile`, `play.tgc` turning, 2026-12-20): the table's loads are about
  16 cycles a redrawn column, so about 750 a frame when turning redraws about 47 columns:
  under 1%. It moves `monster-pack`'s frame 392 a step on: 5 steps back, x `$0244`, still on
  the model's path (`model.py pack 0280 0880 00 --walk 5 --back`).
- **Test:** `shade` (`maps/shade.txt`, `tests/carts/shade.s`): `heights` and `texcols` from
  the model (both shades, light and dark sides) and a picture, blessed after looking. With
  the shades' dark map made their light one, `shade` fails and `walls` still passes.

**The level creator draws art:** an Art side beside the Map. It lists `art/*.txt` (but the
font) with thumbnails: you draw texels with the four pens (right button picks one up), with
undo, and edit the file's notes. Walls and doors can't take pen 0, and the editor won't
offer it. Walls 2-9 can switch between texture and shade, and "New wall" adds the next
`wall<n>.txt` as a shade. Beside the canvas: a wall's light and dark sides tiled, a sprite
over the ceiling and floor, the gun through PEN_GUN. What is drawn shows at once in the map
and the walk-through, which take each wall's dark side from its art (a shade's own pen).
Saving writes the file and runs `tools/tables.py` in the background (3-6 s: the strips, the
tables, `editor/rules.txt`), then reads the rules and art again. "Build the cart" runs
`tools/build.py` (tables, then `gcs` to `out/complete-fps.tgc`). `editor/rules.txt` gains
`wall_types` and `exit_type`, and `rules.rs` maps a wall digit through them as `parse_map`
does. `cargo test` (12): art and shades read and written back, the list's order, the pen 0
and shade rules, and a wall made a shade and back keeping its picture through undo.

## More things a map (done)

A map held at most 8 sprites, monsters and pickups together, and not for the art's sake:
each took 22 bytes of RAM (`spx`, `spy`, `stype`, `mhp`, `mtime`, `sproj`, `sdepth`,
`sorder` and its parts of `drawn0` and `drawn1`), and co-op had left none free. Scenery
never changes, a pickup only goes, and only the things on the view need drawing state. So
now a map has two lists: its monsters (`MAX_MONSTERS`, 8, in RAM as before) and its things,
scenery and pickups (`MAX_THINGS`, 32, in the map, in the cart: `MAP_THINGS`, a bit each
in `taken`); and the drawing state is by view slot (`VIEW_SLOTS`, 8): the nearest seen.

| | Before | Now |
|---|---|---|
| By monster: `spx`, `spy`, `stype` (9: the partner after them in co-op), `mhp`, `mtime` (8) | by sprite: 61 | 61, and `mslot` (9): 70 |
| By slot: `sproj`, `sart`, `sdepth`, `sorder` | by sprite: 63 | 64 |
| The drawn sprites' records | by page: 72 | by slot (`sdrawn`, `sproj` and `sart`): 40 |
| Things taken | | 4 |
| Scratch (`project`'s: the sprite being placed, slots filled) | | 5 more, 1 net |
| **RAM free** | **0** | **17** |

- **Maps:** the monsters after the walking cells (`MAP_MONS`), the things after the start
  (`MAP_THINGS`): x, y cells and type each, in reading order. `editor/rules.txt` has
  `max_monsters` and `max_things` for `max_sprites`; the editor counts each ("Monsters: n
  of 8. Things: n of 32.").
- **Projection** (`project`, `place`): the monsters (and in co-op the other player after
  them), then the things not taken, each placed as before; one seen takes the next free
  slot or, the slots full, the farthest's (the first of equal depths) when it is nearer, a
  monster it pushes out losing its `mslot`. Then `sorder` over the slots (an empty one depth
  0). A thing behind the player for the quadrant (both of depth's terms negative) is passed
  over with no multiply.
- **Drawing:** one record by slot, `sproj` and the art: a slot that changed marks its old
  and new columns not known on both pages (`unknown2`). The art in the record fixes a bug
  found first: a monster striking while standing still (its art changing, its place not)
  wasn't redrawn; the committed build before showed it walking (`monster` at 294).
- **Monsters:** `sees` and `aim` find a monster on the view by its `mslot`; a monster with
  no slot isn't seen, so it doesn't wake by sight until it is among the 8 nearest
  (`crowd`). In co-op, `coop_unplace` clears the partner's entry again: each console's
  partner differs, and the checksum (src/coop.s) covers the monsters' arrays whole.
- **Pickups:** walked over from the map's list (scenery passed over by its type first),
  taken by its bit (`bit_of`, a mask table); `restart` clears the bits.
- **Model:** `tools/model.py` places and chooses the slots the same way (`project`,
  `place_one`, `--taken`), printing `sproj`, `sart`, `sorder` and `mslot`.

**Cost** (`gc-cli profile`, 2026-12-20): turning and walking on the first level drew 185
frames in 300 as before; a monster walking (`monster.s`) 216 in 240 where 220, a door and
a monster (`lobby-door.s`) 322 in 380 where 326 (a slot's change marks both pages: a few
more columns). The yard (`maps/yard.txt`: 32 things in rows, all ahead) is the worst: about
14 frames a second walking up it, 4 vblanks a frame, ticks past MAX_CATCH_UP dropped. Of a
frame there the cast is a third (the yard is open: long rays), drawing the 8 slots a sixth,
and `place` 33 times about 57,000 cycles: some 43,000 more than a map of 8 things, half a
frame. The levels hold 8 things or fewer, as before.

**Tests:** `crowd` (the yard: more than 8 things on the view, the 8 nearest in the slots as
the model places them, a far monster pushed out of the slots and asleep though in plain
view, then walked up to: slot 0, seen, awake; and a picture, blessed after looking);
`monster` at 294 (the strike redrawn, a picture); the 25 scenarios that read the sprites'
RAM moved to the new layout, their bytes from the model again (`sproj`, `sart`, `sorder`,
`mslot`, the monsters' arrays, `taken`). Each new rule was tried broken (6 ways: dropping in
place of pushing out the farthest, a pushed-out monster keeping its slot, a change marked on
one page, the art left out of the record, taken things placed, the wrong quadrant culled)
and fails a check. A few scenarios checked at frames the loop now reaches a tick earlier or
later (`monster` 293, `monster-reopens` 310, `pickup` 203): checked a frame on, on the
model's path. `coop-two` now checks the turn as both consoles hold it, F0-FC: how many ticks
of a held button the steps take moves with every change to the drawing.

## EXTRA RAM (done)

The first tier of `docs/extended-ram.md`: the top of the BIOS's store, `XRAM_START`
(`F300`) up to its signature, 252 bytes, for co-op (below: it uses 151).

- **The title** has a row after the levels (`TITLE_ROWS`, the list closer: 14 rows apart
  from 52): EXTRA RAM, with OFF or ON after it (`TITLE_WORDS`, in the title's image bank
  after the cursor). A on it, off: `store_end` walks the store's chain from `E000` (each
  entry `F0`, its length, the length's bytes, the length again) to its `FF`; then `mode` 2
  shows a notice, an image bank each (`NOTICE_INFO`, `NOTICE_ERASE`): that it fits (the
  chain ends below `F300`), or that the Phone Book is in the way (it doesn't, or the chain
  isn't as expected). A turns it on (`xram` 1), erasing the store first for the second
  (`F0 00 00 FF`, zeros to the signature, which stays); B goes back. A on the row, on: the
  part cleared, off.
- **Power** now turns the console off (`tick_irq` sets `power` from P0 bit 0): with EXTRA
  RAM on its part is cleared first; then the BIOS's Timer1 vector and bank go back as
  `start` found them and the game jumps to the BIOS's power-off (`power_off`, as Ants vs
  Marbles does; the open BIOS has none, and the game goes on). Before this, Power did
  nothing in the game.
- **RAM:** the cast's, the projection's and the tick's scratch share 17 bytes (`scratch`
  in `src/ram.s`: never live at once), from 5 bytes free to 26; EXTRA RAM's state takes 6
  (`xram`, `notice`, `power`, `bios_t1`, `bios_t1_bank`): 20 free.
- **Cart:** the notices take two image banks: it ends at bank `$ED`.

**Tests:** `title` (the row reached and left again), `xram` (the notice that it fits, B,
A: on and ON, A: off and the part cleared; the store untouched), `xram-fits` (20 entries of
243 bytes end at `F2FF`: it fits), `xram-erase` (21 end at `F3F2`: the erase notice; B
keeps every byte; A erases), `xram-broken` (an entry tagged `E0`: the erase notice),
`xram-power` (Power clears the part when on, touches nothing when off), `power` (under the
console's BIOS: the part cleared, the BIOS's vector back, the LCD off, then on again with
the store whole). Each part was tried broken (13 ways) and fails; the first broken store
(all zeros past its tag) let the tag's check go, so it is now an `E0` entry before an `FF`.

## Co-op over the link cable (done)

Two players on one level, a console each, joined by the link cable (`src/coop.s`). The
title's last row, 2 PLAYERS, links when EXTRA RAM is on (off: A only rattles); the state
is EXTRA RAM's (`other`, the handshake, the event rings, the UART's buffers: `F300-F3EC`).

- **The tick in phases.** `update` is now what each player does (`phase_a`: C, turning,
  walking, pickups, B; `phase_b`: A, doors and the exit; `phase_c`: footsteps, health run
  out) with what the world does between them (`monsters`, `door_ticks`). What a player
  sees comes in as events, worked out from the last frame drawn before the tick
  (`events`): the monsters it wakes (`ev_wake`, a bit each) and the one B would hit
  (`ev_shot`). The cast never feeds the game but through them.
- **Lockstep.** Each console sends its events for step s + `DELAY` (2) as it runs step s,
  a 6-byte frame (a tag, the step's number, buttons, wake mask, shot with Menu in bit 7, a
  check: see Resending below), and runs a step
  only with the other's for it; the slower console sets the pace for both. Each step every player's
  events go in, player 1's first (`role` 0), so both consoles run the same steps and hold
  the same game. Each keeps its own player in the usual place (what the view and HUD
  show) and the other's in `other`; a step trades them (`trade`, the 16 bytes of
  `swap_list`) to run each phase for player 1 then player 2. Nothing in the game reads the
  frame drawn but through the events. A frame damaged on the cable is asked for again
  (Resending); one that can't be any more ends co-op as a lost link does: back to the
  title, not two games drifting apart. Each console
  keeps a checksum of the shared game after each of the last 8 steps (`sums`: both
  players, the sprites and monsters, the doors, the level), for the play tests to compare.
- **Linking.** Each sends HELLO (`A5`) and its number (the tick A was pressed on) every 30
  ticks; on the other's it knows its role (the higher first), sends READY (`5A`) and its
  number once; with both, the first level starts, both players at its start. The same
  number on both fails (back to the title, to try again); B goes back. The UART runs at
  22.3 kbaud from Timer0, its interrupt (through the RAM vector `0100` and bank `A5`)
  filling a 64-byte ring and sending another; the DMA's waits now keep IE0 as it was
  (`push IE0`) so its interrupt survives a frame. The BIOS's UART stub calls the
  handler (MMU2 pushed, the interrupted code's registers), so `link_irq` saves r0-r3 and
  returns. (The open BIOS jumped to it in register bank `$38` until the studio's of
  2026-12-21, so there were two handlers, `link_open` choosing by `console_bios`; the
  emulator's open BIOS now calls, as the console's does, and one handler serves both.)
- **The game for two.** A monster goes for the nearer player (the larger axis distance,
  player 1 on a tie: `mon_one`), its blows heard only on that player's console (effects of
  the other player's part are quiet: `sfx_quiet`); a door doesn't shut on either player.
  A player whose health runs out starts again at the level's start (`respawn`), the level
  going on; one at the exit takes both to the next (`next_lvl`, after the step); after the
  last, the title. The other player is drawn as a sprite after the map's (`PLAYER_TYPE`,
  `art/player.txt`; the sprite slots have one more). Menu on either console takes both to
  the title; no events for `LINK_LOST` (240) ticks: the link is lost, back to the title.
  Power shuts the link first.
- **Cart:** the code's bank was full: EXTRA RAM's, the title's and co-op's code moved to
  the tables' bank (`$21`, always at MMU3), from `tables_end` to `$7DBE` (578 bytes free
  there; 648 in `$20`). The link's notice is an image bank more.

**Tests:** single-console scenarios script the other console's bytes on the cable
(`link_send`, and `link_each` in `tools/check.py`: a packet a frame): `coop-link` (the
handshake, the bytes sent, the other walking 30 steps where the model puts them, drawn on
the view, its wake mask), `coop-monster` (the nearer player chased, the other killed and
starting again, the level going on, blows heard only by their console), `coop-exit` (the
key, the locked door, a door held open by the other standing in it, the exit taking both
on), `coop-menu`, `coop-their-menu`, `coop-lost`, `coop-tie` (and B, and 2 PLAYERS with
EXTRA RAM off). `coop-two` in `tools/check.py` runs two consoles on `gc-cli link`, on the
open BIOS and on the console's: each holds its own pose and the other's as the other holds
it (the 4-byte packets moved A's turn: 30 ticks of it now, `FC`, where 28 were).
`coop-garbled` and `coop-resend`: see Resending. Each rule
was tried broken (20 ways) and fails a check. The first two-console run caught both consoles choosing the same
number (`ticks` xor `draws` barely changes on the title): it is `ticks` alone now. The
first co-op commit ended the UART handler as Timer1's on both BIOSes: under the console's
it unbalanced the stack and the console started again (the BIOS's "DATA FOUND" screen) the
moment 2 PLAYERS was chosen, found in the desktop's Play both here; every scenario ran on
the open BIOS. The console-BIOS run of `coop-two` is for that.

**Play tests** (`tools/playtest.py`, after a crash reported on the second level): two
consoles on `gc-cli link`, each played by a seeded random player (walking, turning, B, A),
co-op starting on each level (the test carts `coop-halls`, `coop-depths`, and `coop-exit`,
by the first level's exit, A at once taking both to the halls: `COOP_LEVEL`, `COOP_X`,
`COOP_Y`, `COOP_A`, 0 in the game). At the end both must still be in co-op on that level,
no byte lost, the main loop keeping up (`ticks` against `done_ticks`), and the checksums
the same for the steps both have run (else it says which bytes differ). `--single` plays
one console alone on each level, chosen on the title. `tools/check.py` runs a 600-frame one
of each level (`coop-play`). Run: 8 seeds of 2500 frames on each level on the open BIOS and
4 on the console's, with `--dma-timing`, and 4 of 3000 alone: all 60 pass. The DMA's wait
(`halt` with only the DMA's interrupt on) holds the UART's request a copy long; a copy is
shorter than a byte at 22.3 kbaud (`--dma-timing`), and 30 bytes sent back to back while
the link's notice (the longest copy) is drawn all arrive. The crash isn't found yet.

**The black screen (fixed, 2026-12-20):** in the desktop's Play both here, playing player 2
for a while, the screen went black. Not co-op's: Up held while B or C was pressed read as
Power, and the game turned the console off (black under the console's BIOS). Timer1 reads
the button row with P1 and P2 together selecting it; reading it leaves B's and C's lines in
P1, so deselecting with P2 alone left the row still selected, and the next read of the
Power row got the buttons (Up is Power's bit). Now P2 then P1 are set to $FF.
`tests/scenarios/keys-held.toml` holds Up and taps C and B; the play tests now tap buttons
while walking and turning. Found by the user's hunch: switching the frame counter (C).
The play tests' own bug, found on the way: a save state can catch a console in the middle
of a step, its sum written over the oldest kept; that slot is no longer compared.

**Resending (done, 2026-12-20):** at first a byte lost, added or changed on the cable (or
an error the UART reported) ended co-op. Now every message is a frame of 6 bytes: a tag
(`C3` a step's events, `3C` a NAK), the step, 3 bytes of events, and a check (each byte
rotated in, then added: `fsum`). The receiver keeps the last 6 bytes (`rx_part`); when they
aren't a frame (an unknown tag, a wrong check) it slides along a byte (`rx_bad` counts them),
so a frame lost in part costs only itself. A frame for the next step goes in; for an
earlier one (a repeat) it's dropped; for a later one, the next was lost: a NAK asks for it
(the step wanted). Waiting `NAK_WAIT` (12) ticks for the other's frame asks too (the last
frame lost, or the NAK); NAKs at most every `NAK_EVERY` (20) ticks. On a NAK a console sends
its frames again from that step (`resend`, from the events it keeps for 8 steps; one
older, the link has failed: `rx_err`). `LINK_LOST` still ends it when nothing helps. The
UART's rings went from 32 bytes to 64: a play test caught a resend overflowing the 32
received while a slow frame was drawn (the frames still recovered: 6 bytes slid). `tx_put`
drops a byte rather than overrun when its ring is full. EXTRA RAM: 15 bytes left (`F3ED`).

The emulator's cable loses nothing, so the damage is scripted in single-console scenarios
(`link_each` lots in `tools/check.py`: `S...` a step's frame, `~K` its byte K changed, `-K`
lost, `-` the frame lost, `N..` a NAK, `=..` the next step's number; and `link_sent` in the
same lots). `coop-garbled`: a frame with a changed byte, one with a lost byte, an added
byte and a repeat, the other turning each step: all 39 steps run once each (the other's
angle exact), 12 bytes slid past, 6 NAKs, the bytes sent exact. `coop-resend`: the other's
NAK for step 8 (8 frames sent again), then one for a step 20 back (the link fails). The
existing scenarios now show the NAKs a slow start and a stopped script make. The play tests
also want `rx_bad` 0 (a perfect cable slides nothing). Tried broken 5 ways (repeats taken,
no NAK on a gap, a window dropped whole instead of slid, the same frame resent, no age
limit): each fails a check.

**Not tried:** real hardware and a real cable; the link's speed against a real UART's
timing; damage on a two-console run (the emulator's cable can't drop bytes).

## Sprites faster (done)

Where a crowded view's time went (`gc-cli profile`, the yard walked up, `crowd.s`): of a
frame, the cast 41%, the sprites' drawing (`sprites`) 15%, `place` 11%, marking columns
not known (`unknown`) 5%. Nothing below changes what's placed or where (the slots, their
order, the pixels): the model and every expected byte stay as they were.

- **`place`:** the slots full, a sprite no nearer than the farthest can't get in, so it
  stops at its depth (`far_s`, `far_d`, kept by `farthest`, unrolled, after each change)
  before the lateral, the lookup and the four multiplies; a slot taken over looks for its
  monster among the `nmon` placed, not all 9. The yard lists its things far rows first, so
  most still get in and are taken over later: there `place` is about the same; a map whose
  near things come first gains the most.
- **`sprites`:** what doesn't change across a sprite (its strips' bank, line and row, the
  rows it covers) is worked out once, not each column; u = (8j + 4) / h is carried from
  column to column (8 more, a remainder over h) instead of a multiply and a divide (24 and
  47 cycles) a column. About 6,000 cycles a frame less in the yard.
- **`unknown`:** a store with post-increment and `dbnz` (2 instructions a column, not 5).

**Measured** (frames drawn in 300 vblanks against the last commit, plain / `--dma-timing`):
the yard walked up 125 / 101 before, 132 / 111 now; turned in, 110 / 94, 111 / 95 (the
cast's); the first level turned and walked 145 / 121, 144 / 119 (where frames fall against
vblank: noise); a monster walking up (`monster.s`) 269 / 247, 273 / 258. Three scenarios
checked the walk at frames where the ticks now land a tick apart: `crowd` (117 and 150
ticks walked), `pickup` (72 and 84), `monster-pack` (4 steps back), each on the model's
path (`pickup`'s sprite bytes too). Tried broken 4 ways (the last of equal depths the
farthest, one monster fewer looked through, u's step, a column fewer marked): each fails a
check.

## Level cards and the intermission (done)

Each level starts with a card, its number and name (`mode` 4), for `CARD_TICKS` (120, two
seconds) or until A; its exit shows the intermission (`mode` 5): the level's name and
COMPLETE, KILLS (the monsters at health 0, of `nmon`), ITEMS (the map's pickups taken, of
them: scenery isn't counted) and TIME (minutes and seconds, to 99:59), until A goes on to the
next level's card, or after the last to the title. Menu goes back to the title from either.
`play_level` sets the level up and shows its card; the time (`ltime`, seconds, and
`ltime_t`, ticks into the next: `clock`) counts only while playing, from 0:00 at each level.
Kills and items are counted from the game's state as the intermission is drawn: no RAM.

- **No image bank of their own:** the cart was full (its last bank `$F9`, a 2M cart's last).
  Each screen is put together each frame (`board`) from pieces in the notices' spare rows,
  160-255 (their screens are rows 0-159): the title's brick bands above and below, plain
  rows from the title image's spare rows, a 96-row block at row 44 (the card's, "LEVEL" and
  "A:PLAY", from NOTICE_LINK; the intermission's labels, slash, colon and "A:GO ON", from
  NOTICE_ERASE), the level's name three times the font's size (NOTICE_INFO, 16 rows a
  level), and the numbers in the HUD's digits (`num`), the blocks' text drawn as the
  digits' cells hold their glyphs.
- **Code space:** bank `$21` had 132 bytes. The music (417 bytes) moved out of it into every
  map's bank at `$9000` (`MUSIC_AT`): one is always at MMU4, so the music tick reads it
  wherever it plays; the boot maps one before the title. `num` and `wide` went to bank
  `$20`, after the HUD. Free now: bank `$20` 41 bytes (test carts, whose boot is longer, 12),
  bank `$21` 35 (the `xram-*` test carts 18).
- **Co-op:** the card and the intermission are steps (`coop_step`): the step takes each
  player's buttons pressed (`player`, as phase A does) and either's A goes on (`card_go`); the
  card's count is in steps. So both consoles go on together, at the same step. The exit's
  fanfare plays on both as the intermission begins. The checksum adds `mode`.
- **CARDS:** an entry file constant, 1 in the game and the co-op play-test carts, 0 in the
  test carts as they were. The scripted co-op scenarios run on `tests/carts/coop.s`, the game
  without cards: their steps start playing at once, as before.
- **The title** lists up to five levels (`MAX_LEVELS`): with four or five, the list's rows
  close up (12 rows apart, not 14) and the name moves up.
- **Tests:** `intermission` (`tests/carts/inter.s`: a monster killed, the health pack in the
  exit's room taken, A at the exit: the intermission, its numbers by hash, the time stopped at
  6 seconds; A: the halls' card, the time from 0:00 and still while it shows; A: play),
  `coop-card` (the other's A passes the card for both, this console's A at the exit, the
  other's A on the intermission, the next card running out by itself), `title` (Menu from a
  card; the depths' card running out), `music-levels` and `keys-held` (through the card),
  `coop-two` (console A's A passes the card on a real link). The co-op play tests pass every
  level, seeds 1-5 (4 and 5 with `--dma-timing`, 3000 frames), and alone. Each part was tried
  broken (9 ways: the card never ending, only player 1's A in co-op, the time not counted,
  not reset, still counted after the exit, the living counted as killed, taken items not
  counted, Menu on the card, the intermission not waiting for A): each fails a check.
- **RAM:** `card_t`, `ltime`, `ltime_t`: `ram_end` is `$F7F6`, 10 bytes to spare.

## The level creator builds, plays and chooses the levels (done)

- **Build and play:** `tools/run.py` builds the cart and opens it in the emulator's window
  (`gc-desktop`, not waited for). `--map NAME` makes an entry file for one map
  (`out/play/play-NAME.s`, a test cart's constants with its start from the map) and plays
  that: one of the game's levels counts as that level (its exit shows the intermission and
  goes on); any other's exit ends the game. The editor's **Build and play** and **Play this
  map** (saved first) run it.
- **The game's levels:** `maps/levels.txt`, a line a level (`map tune NAME`), in place of
  `LEVELS` in `tools/tables.py`, which reads it (`read_levels`: 1 to 5 levels, names of at most
  11 of the font's characters, tunes that exist; each map a level). The editor's **Levels**
  side edits it (map and tune from lists, the name in capitals, up, down, remove, add) and
  says what's wrong with each row as tables.py would, and whether the exit can be reached;
  saving runs `tools/tables.py`. `complete-fps-editor --levels FILE` prints a list's verdict, and
  `tools/editor_check.py` compares it with tables.py's on the game's list and 120 changed
  copies (words lost, tunes and maps that aren't there, maps that aren't levels, names too
  long or in small letters, too few or too many levels, swaps, comments).
- **Limits:** the cart has room for one more map (each takes a bank before the strips, test
  maps too): a thirteenth outgrows the 2M cart, and tables.py now says so in those words.

## Strips by column (done)

The cart was full (its last bank `$F9`), and a texture took 64 KiB however much of it
repeated: brick has 3 different texel columns of its 8, the riveted panel 4, the exit 4.
The textures' 64 columns hold 38 that differ. Now each is stored once, so a wall that is
another with something on it (a picture, a sign, a skirting board) costs only its new
columns, 8 KiB each.

- **Strips:** `tex_columns` (`tools/tables.py`) lists the columns in the order they first
  appear, one for each that differs in its pens or in its colours (`colour/colours.txt`'s
  `art` line for its picture: two textures in different ramps keep their own, so the colour
  pack can still colour each; an `art` line may give an area of a wall its own ramp,
  `u0-u1:v0-v1=ramp`, so the key is each pixel's ramp). Eight make a set, laid out as a texture's were (column k at
  lines 2k and 2k + 1 of each pair's 16), SET_BANKS image banks; the last set's spare
  columns are pen 0. 38 columns: 5 sets, not 8.
- **Finding them:** `col_bank` (the set's first DMBR) and `col_line` (2k), 128 bytes each
  by `texcols` byte (8 * (type - 1) + u: its bit 7 is always 0), at `COLS_AT` (`$8F00`)
  in every map's bank, as the music is: one is always at MMU4, and the code's and tables'
  banks have no room. Shades take type 1's columns. `draw` adds `col_bank` to
  `strip_bank[h]` and ors `col_line` into `strip_line[h]`, where it worked out the type's
  bank and `2u`. `wall_draw` is now 2 bytes a type, its pen maps (the bank, and a pad byte,
  went): 22 bytes back in bank `$21` for an extra `srl` in `draw`.
- **Same pixels:** every texture's column at every half-height is the same 128 bytes as
  before, in its new place (all 8192 lines compared); the pictures' hashes and the colour
  check pass unchanged. `tools/colour.py` colours each stored column pixel by pixel from
  its ramps, scaled as `strip` scales its pens (`pair_pens`).
- **Cost** (`gc-cli profile`, `play.tgc` turning, 2026-12-21): `draw` 22.6% self, as at
  the last commit (22.4% before `wall_draw`'s extra `srl`); 29.4 draws a second, as before.
- **The painted wall:** `art/wall8.txt`, brick with a framed mountain over a lake on its
  upper half (rows 1-7; it filled rows 2-14 at first, too big), in `colours.txt` as brick
  with columns 1-6, rows 1-7 in the ramp `painting`. Its columns 0 and 7 are brick's 0 and 1
  (brick's 7 is its 1); below the picture is brick, whose courses aren't mirrored, so 1-6
  are each new: 6 new columns (4 when the picture filled the wall, mirrored). 44 columns
  make 6 sets: this one began the sixth, which has 4 spare.
  As a texture it takes type 6, so the door, the frame, the exit and the shades move up one
  (DOOR_TYPE 7, texcols `$30-$37`; EXIT_TYPE 9; the shades 10 and 11): the `door`,
  `door-half`, `key` and `shade` scenarios' bytes of those types are 8 more, as the model
  gives. No level uses it yet.
- **Test:** `decal` (`maps/decal.txt`, `tests/carts/decal.s`): a block of it close, both
  sides, and the west wall of it behind; `heights` and `texcols` from the model and a
  picture, blessed after looking. It is a view of `colour.py`'s check too.
- **Cart:** the strips end at `$E9` (the new map moved them up a bank), `$EA`-`$FF` (176
  KiB) free; bank `$21` has 53 bytes free (34 before), `$20` 42.

## More decals (done)

Three more walls that are another with something on it, as `wall8`: every digit 1-9 is now a
texture. The shades `wall6` (slate) and `wall7` (pitch) went for them: no level used them.

- **The walls:** `wall6` a torch on stone (a flame, pen 1 on stone's face, in an iron cup of
  stone's joint pen; `colours.txt` gives columns 2-5, rows 1-4 the ramp `torch`, whose pens
  2 and 3 are stone's): stone's columns 0, 1, 6, 7, 4 new. `wall7` a hazard plate on the
  panel's upper half, yellow and black chevrons in the exit's ramp `switch`, mirrored: the
  panel's columns 0 and 7, 3 new. `wall9` cracked brick, a crack down three courses and a
  chip, in brick's colours: brick's 0, 1, 6, 7, 4 new. (A "!" on the plate read as an "A";
  a flame on stone's dark joint pen showed as a black box without the colour pack.)
- **Types:** the textures are types 1-9, so the door, frame and exit move up 3 (DOOR_TYPE
  10, texcols `$48-$4F`; EXIT_TYPE 12) and the painting 2 (type 8, `$38-$3F`): the `door`,
  `door-half`, `key` and `decal` scenarios' bytes of those types, as the model gives. There
  are no shades, so the `shade` scenario and its map and cart went; `tables.py` and the
  editor still take a shade, as any wall file.
- **Test:** `decal-east` (`tests/carts/decal-east.s`): the three along the east wall of
  `maps/decal.txt`; `heights` and `texcols` from the model and a picture, blessed after
  looking (and close up, in colour). A view of `colour.py`'s check too.
- **Cart:** 55 columns, 7 sets (one more). The strips end at `$F1`, `$F2`-`$FF` (112 KiB)
  free.

## Later

EXTRA RAM's larger tiers (HALF, ALL: `docs/extended-ram.md`), for what wants more RAM than
co-op. Co-op on hardware with a real cable.

Room for more maps: the cart was full (before Strips by column), and each map takes a bank of its own though it uses
about 650 bytes of it (and the music 417). Maps sharing banks would need `GAME_MAP` to
move with the level (it is fixed at `$8000`), or the test maps out of the game's cart.

Done: the menu icon, `art/icon.txt` (64x64 characters, one per pixel), packed by
`tools/tables.py` into an image bank of its own (`$24`) and named by `.icon` in
`src/engine.s`. The BIOS shows it only on the chooser it draws when two carts are in
(with one, Cartridge launches the game at once): `gc-cli run --cart out/complete-fps.tgc
--cart2 OTHER.tgc --frames 1000 --tap 700:30:40:30 --screenshot x.png` shows it, under
the console BIOS (not in this repo).

## Testing

As in Ants vs Marbles: `tools/check.py` builds the carts and runs every scenario in
`tests/scenarios/` headless with `gc-cli check`, printing only failures and a total.
Scenarios assert RAM by label (`ram = ["@pa=38"]`) and run on the emulator's open BIOS
(`open_bios = true`), so they start in a few frames and need no BIOS dumps. Performance is
measured with `gc-cli profile`, not by stubbing code out.
