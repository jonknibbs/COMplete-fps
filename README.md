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

## Licence

MIT, see `LICENSE`.
