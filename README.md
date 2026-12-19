# Raycaster for the Game.com

An experiment: a first-person ray caster for the Tiger Game.com, written in SM8521 assembly
and built with [Game.com Studio](https://github.com/jonknibbs/gc-complete-studio)'s assembler, `gcs asm`.

Status: milestones 0-3 done. The cart casts 100 rays a frame through a 16x16 map (a DDA
in 8.8 fixed point, no fisheye), draws the walls with the DMA blitter from precomputed
strips, copying only the rows that changed, and walks the player around with the D-pad,
sliding along walls. It runs at 60 frames a second standing still and 40-50 while moving,
in the emulator. See `docs/plan.md` for the design, the measurements and what comes next.

Controls: Left and Right turn, Up and Down walk.

## Building

You need `gcs` (Game.com Studio, `cargo build --release -p gcs`) and the COMplete emulator's
`gc-cli` (`cargo build --release -p gc-cli`), by default in sibling folders
(`../Game.com development tooling`, `../Game.com Recomp/emulator`); set `GCS` and `GC_CLI`
to use others.

```
python tools/check.py      # builds out/raycaster.tgc and runs the tests
python tools/tables.py     # after changing tools/tables.py or a map in maps/
```

## Licence

MIT, see `LICENSE`.
