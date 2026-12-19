# Raycaster for the Game.com

An experiment: a first-person ray caster for the Tiger Game.com, written in SM8521 assembly
and built with [Game.com Studio](https://github.com/jonknibbs/gc-complete-studio)'s assembler, `gcs asm`.

Status: milestone 0, the skeleton. The cart boots, runs a Timer1-timed main loop with
double-buffered VRAM, and draws a placeholder scene through the column renderer the ray
caster will use. See `docs/plan.md` for the design and what comes next.

## Building

You need `gcs` (Game.com Studio, `cargo build --release -p gcs`) and the COMplete emulator's
`gc-cli` (`cargo build --release -p gc-cli`), by default in sibling folders
(`../Game.com development tooling`, `../Game.com Recomp/emulator`); set `GCS` and `GC_CLI`
to use others.

```
python tools/check.py      # builds out/raycaster.tgc and runs the tests
```

## Licence

MIT, see `LICENSE`.
