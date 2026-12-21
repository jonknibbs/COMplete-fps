# COMplete FPS for the Game.com

A first-person ray caster for the Tiger Game.com, in hand-written SM8521 assembly built with
Game.com Studio's `gcs asm`. Read `docs/plan.md` first: the design, the measured numbers
and the milestones. `docs/extended-ram.md`: using the BIOS's store for more RAM, and its risks.

## Layout

- `src/main.s`: the cart's entry file (`out/complete-fps.tgc`, the game, COMplete FPS): `MENU = 1`
  (start on the title), then includes `hw.s` (machine constants), `tables.s` (generated: constants, tables, maps,
  `.chip`), `ram.s` (the RAM map, status block first), `engine.s` (the
  header, boot, Timer1, the main loop, input), `view.s` (`update`: turning and walking;
  `render`; `draw`: the DMA column pass and the sprites), `cast.s` (the ray caster),
  `sprites.s` (placing the monsters and things in the view's 8 slots for the pose), `doors.s` (A and the doors' ticks),
  `hud.s` (the bar under the view; `num`, its digits anywhere), `sound.s` (the sound effects), `music.s` (the
  music, read from whichever map's bank is at MMU4: each holds it at `$9000`), `monsters.s` (the level's start, the monsters, B's shot), `pickups.s` (health
  packs and rounds), `xram.s` (EXTRA RAM: the BIOS's store, its notices, Power),
  `title.s` (the title screen, choosing a level, the exit's end of a
  level, a level's card and the intermission, put together from the notices' spare rows: the cart is full), `coop.s` (co-op over the link cable: linking, the lockstep steps) and
  `../out/strips.s`. `xram.s`, `title.s` and `coop.s` sit in the tables' bank ($21, after
  `tables_end`): the code's bank ($20) is nearly full. Entry files set `MENU`, `DOOR_START`, `MUSIC_ON` (0 in test
  carts), `CARDS` (1: a card before each level, the intermission after; 0 in test carts but
  the `coop-*` play-test carts and `inter.s`), `START_AMMO`, `STORE_FILL` and `STORE_JUNK` (0 but in the `xram-*` test carts: the
  store as a test wants it), `COOP_LEVEL`, `COOP_X`, `COOP_Y`, `COOP_A` (0 but in the
  `coop-*` play-test carts: where co-op starts); test carts (`MENU = 0`) also their map (`GAME_BANK`), start pose
  (`START_X`, `START_Y`, `START_ANGLE`) and `LEVEL`. `tests/carts/play.s` is the first level
  played at once, for the game's own scenarios.
- `music/*.txt`: the tunes (note names, lengths in eighths, `R` rests): `theme.txt` the
  first level's, `title.txt`, `halls.txt`, `depths.txt`; made into `music` and `tunes` by
  `tools/tables.py` (`TUNES`; `LEVELS` names each level's).
- `maps/levels.txt`: the game's levels in order (`map tune NAME`, at most 5, names at most 11
  of A-Z 0-9 space `:`), read by `tools/tables.py` (`LEVELS`), written by the level creator.
- `maps/*.txt` (but `levels.txt`): 16x16 maps (`#`, 1-9 walls (the `art/wall<n>.txt` there are); `D` doors, `L` locked, each with walls on two opposite sides; `a`-`i` sprites; `M` monsters, `N` brutes; `+`
  health packs, `*` rounds, `K` keys (at most 8 monsters, and 32 things: sprites and pickups); `^ > v <` the start, `X` the exit), made into
  `map_<name>` by `tools/tables.py`: a bank each (from $26), all at $8000 (`GAME_MAP`),
  mapped at MMU4. `maps/levels.txt` lists the game's levels (start, halls,
  depths: each needs a start and an exit); the rest are test maps. A new map moves the
  strips up a bank: the 2M cart has room for one more.
- `art/`: `icon.txt`, the menu icon (64x64 characters, `.` `-` `+` `#` for pens 0-3);
  `wall1.txt`-`wall9.txt`, the walls by map digit: a texture (8x16, light side) or a shade,
  the one line `shade L D` (a pen each side, no strips: `wall_draw`'s pen maps; types after
  the exit's, `wall_types`; wall1 must be a texture);
  `door.txt`, the door; `frame.txt`, the walls beside a door; `exit.txt`, the exit's switch; `sprite1.txt`... the sprites by type (8x16, `.` see-through);
  `monster1.txt`-`monster4.txt` and `brute1.txt`-`brute4.txt`, the monsters' frames by kind (walking twice, striking, dead);
  `health.txt`, `ammo.txt`, `key.txt`, the pickups; `player.txt`, the other player in
  co-op; `gun1.txt`, `gun2.txt`, the gun held
  and firing (32x48, `-` shows white);
  `font.txt`, the HUD's and the title's 5x5 font (A-Z). Packed by `tools/tables.py`.
- `colour/colours.txt`: the colour pack's source (a ramp of 4 colours for each picture in
  `art/` (an area of a wall may take its own: `1-6:1-7=painting`) and each part of the HUD's, icon's, title's and notices' image banks, `PARTS` in
  `tools/colour.py`), which writes `out/colour/COMplete FPS (2026) (Homebrew).gcpack` for the
  current cart (generated, not committed: a COMplete emulator `.gcpack`, by the cart's CRC;
  `release.py` ships it). Everything on screen is DMA'd from the image banks, so the pack
  colours their source pixels. `check.py`'s `colour` check runs `colour.py --check` (every
  screen in `VIEWS` wholly coloured); a new picture or image bank part needs a line, a new
  screen a view. `--screenshots` writes `docs/images/colour/`.
- `out/strips/*.bin`, `out/strips.s`: the wall, door and sprite strips (4 image banks a
  set of 8 columns: only the rows the view shows, half-heights h and 128 - h sharing a line;
  the walls' by texel column, each that differs in pens or colours once, `tex_columns`,
  found by `col_bank` and `col_line` at `$8F00` in every map's bank; a sprite type a set), the
  HUD's image, the title screen's and the icon's bank (with the view's ceiling and floor), and first the
  strips' place by half-height, in the code's bank (a 2M cart, to bank $AD; the HUD at
  $22-$23 but for the security check's byte, which gcs needs free there),
  generated by `tools/tables.py` (`common.build` remakes them when stale; not committed).
  Every entry file includes `out/strips.s` last, by its own relative path.
- `tests/scenarios/*.toml`: headless scenarios, run by `tools/check.py`. `tests/carts/*.s`:
  test entry files with their own map and pose (same constants, same includes). The
  `coop-*` scenarios script the other console on the link cable (`link_send`, `link_each`),
  on `tests/carts/coop.s` (the game, no cards) but `coop-card`;
  `coop-two` (in `tools/check.py`) runs two consoles joined by `gc-cli link`; `coop-play`
  a short `tools/playtest.py` (two consoles played at random, checked still linked, not
  hung, their games' checksums the same) on each level.
- `editor/`: the level creator, in Rust (`complete-fps-editor`): paints maps with the game's
  art, checks them as `tables.py` does, walks them, saves them to `maps/`; its Art side
  draws `art/*.txt` (shades too) and saving runs `tables.py`; its Levels side edits
  `maps/levels.txt`. "Build the cart" runs `tools/build.py`, "Build and play" and "Play this
  map" `tools/run.py`. `editor/rules.txt`
  is generated by `tools/tables.py` (the map letters, limits, levels and tunes).
  Its look is GC COMplete Studio's design system, `editor/src/theme.rs` (the palette, Inter
  and Phosphor icons, the shared widgets): take colours and buttons from there. `cargo test
  --release --manifest-path editor/Cargo.toml -- --ignored shots` draws each side, dark and
  light, to `out/editor/`. Its `Cargo.toml` keeps the other apps' profiles (no debug info
  for dependencies), so builds don't fill the disk.
- `tools/`: `check.py` (build and test), `build.py` (tables, then the game's cart, no tests),
  `run.py` (build, then play in `gc-desktop`: the game, or `--map NAME` at once from its start), `tables.py` (writes `src/tables.s`, `editor/rules.txt` and the
  strips from the maps and the art), `editor_check.py` (the editor's verdicts on maps and level lists against
  `tables.py`'s), `colour.py` (the colour pack), `release.py` (the release's files in `out/release/`: the cart as `COMplete FPS (2026) (Homebrew).tgc`,
  its `.gcpack`, and notes from `CHANGELOG.md`; `docs/release.md` has the steps), `social.py` (`docs/social-preview.png`, the
  README's banner and the repo's social preview, from `docs/images/`), `model.py`
  (the ray caster, doors, sprites and walking in Python: the exact values scenarios
  assert), `peek.py`
  (read RAM labels after a scripted run), `common.py` (tool paths).
- Sibling repos: the studio `../Game.com development tooling` (gcs, the assembly guide
  `docs/assembly.md`, Starfall `examples/asm/starfall/starfall.s`), the emulator
  `../Game.com Recomp/emulator` (gc-cli, gc-desktop), and `../Ants vs Marbles Game.com`, a finished
  game built the same way. Override with `GC_STUDIO`, `GC_EMULATOR`, `GCS`, `GC_CLI`, `GC_DESKTOP`.

## Working

```
python tools/check.py                 # build, header checks, every scenario: failures + total
python tools/check.py walk slide      # the named scenarios
python tools/playtest.py --seed 4 --frames 3000 --emu=--dma-timing   # co-op play tests
python tools/playtest.py --single     # one console alone, each level
python tools/tables.py                # regenerate src/tables.s, editor/rules.txt (check.py fails while stale)
python tools/run.py --map halls       # build a cart that starts on a map, and play it in gc-desktop
cargo build --release --manifest-path editor/Cargo.toml   # the level creator; check.py then checks it too
cargo test --release --manifest-path editor/Cargo.toml
editor/target/release/complete-fps-editor maps/start.txt
python tools/model.py box 0400 0480 00 --view    # heights for a map and pose (8.8 hex)
python tools/peek.py px:2 pa heights:100 --source tests/carts/play.s --open-bios --frames 120 --press 60:right:60
"../Game.com Recomp/emulator/target/release/gc-cli.exe" run --cart out/complete-fps.tgc \
    --roms "../Game.com Recomp/emulator/demo" --frames 120 --press 30:a:3 --screenshot out/x.png
"../Game.com Recomp/emulator/target/release/gc-cli.exe" profile --cart out/carts/play.tgc \
    --roms "../Game.com Recomp/emulator/demo" --skip 60 --frames 120 --top 15   # cycles by routine
```

The release cart starts on the title (A plays the first level); `tests/carts/play.s`
(`out/carts/play.tgc`) is the first level played at once, for peeking and profiling.

A frame is about 92.6k CPU cycles. Measure with `gc-cli profile` (it reads the cart's
`.sym`) and record the numbers that decide something in `docs/plan.md`. `draws` (frames
drawn) against `ticks` is the frame rate.

## Rules

- Time everything from Timer1 or vblank, never instruction counts: the emulator's timing
  differs from hardware in places.
- Every mechanic ships with a scenario that asserts it with exact values (RAM by label).
  A picture `hash` only for a fixed scene, blessed after looking at it once.
- Clean-room only: no Tiger code, graphics or fonts, nothing from the leaked SDK. Never copy
  carts or BIOS dumps into this repo.
- Registers: routines may change r0-r9; r10-r15 are kept unless the comment says otherwise.
- Generated files (`src/tables.s`, `editor/rules.txt`) are made by their tool, never by hand.
- `src/cast.s`, `src/sprites.s`, the monsters' walk in `src/monsters.s` and `tools/model.py`
  are the same maths: change both, and the `ray-*`, `sprites`, `crowd`, `occlude`, `door*` and
  `monster*` scenarios' expected bytes come from the model.
