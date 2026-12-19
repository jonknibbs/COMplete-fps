# Raycaster for the Game.com

A first-person ray caster for the Tiger Game.com, in hand-written SM8521 assembly built with
Game.com Studio's `gcs asm`. Read `docs/plan.md` first: the design, the measured numbers
and the milestones.

## Layout

- `src/main.s`: the cart's entry file (`out/raycaster.tgc`): the map and start pose, then
  includes `hw.s` (machine constants), `tables.s` (generated: constants, tables, maps,
  the wall strips' image bank), `ram.s` (the RAM map, status block first), `engine.s` (the
  header, boot, Timer1, the main loop, input), `view.s` (`update`: turning and walking;
  `render`; `draw`: the DMA column pass) and `cast.s` (the ray caster).
- `maps/*.txt`: 16x16 maps, made into `map_<name>` by `tools/tables.py`.
- `art/icon.txt`: the menu icon, 64x64 characters (`.` `-` `+` `#`, pens 0-3), packed by
  `tools/tables.py` into the strips' image bank.
- `tests/scenarios/*.toml`: headless scenarios, run by `tools/check.py`. `tests/carts/*.s`:
  test entry files with their own map and pose (same constants, same includes).
- `tools/`: `check.py` (build and test), `tables.py` (writes `src/tables.s` from the maps
  and the icon), `model.py`
  (the ray caster and walking in Python: the exact values scenarios assert), `peek.py`
  (read RAM labels after a scripted run), `common.py` (tool paths).
- Sibling repos: the studio `../Game.com development tooling` (gcs, the assembly guide
  `docs/assembly.md`, Starfall `examples/asm/starfall/starfall.s`), the emulator
  `../Game.com Recomp/emulator` (gc-cli), and `../Ants vs Marbles Game.com`, a finished
  game built the same way. Override with `GC_STUDIO`, `GC_EMULATOR`, `GCS`, `GC_CLI`.

## Working

```
python tools/check.py                 # build, header checks, every scenario: failures + total
python tools/check.py walk slide      # the named scenarios
python tools/tables.py                # regenerate src/tables.s (check.py fails while stale)
python tools/model.py box 0400 0480 00 --view    # heights for a map and pose (8.8 hex)
python tools/peek.py px:2 pa heights:100 --open-bios --frames 120 --press 60:right:60
"../Game.com Recomp/emulator/target/release/gc-cli.exe" run --cart out/raycaster.tgc \
    --roms "../Game.com Recomp/emulator/demo" --frames 120 --screenshot out/x.png
"../Game.com Recomp/emulator/target/release/gc-cli.exe" profile --cart out/raycaster.tgc \
    --roms "../Game.com Recomp/emulator/demo" --skip 60 --frames 120 --top 15   # cycles by routine
```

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
- Generated files (`src/tables.s`) are made by their tool, never by hand.
- `src/cast.s` and `tools/model.py` are the same maths: change both, and the `ray-*`
  scenarios' expected bytes come from the model.
