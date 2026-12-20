"""Build the game and play it in the emulator's window (gc-desktop), or play one map at once.
The level creator's "Build and play" and "Play this map" run this.

    python tools/run.py                 # the game from its title: out/complete-fps.tgc
    python tools/run.py --map halls     # maps/halls.txt at once, from its start
    python tools/run.py --map halls --no-window    # build it only (what the tests run)

A map is played on a cart made for it (out/play/<map>.s, built to out/carts/play-<map>.tgc):
the game's code and every map, as a test cart is (tests/carts/play.s), but starting on that
map at its start (^ > v <) with the music on. One of the game's levels (maps/levels.txt)
counts as that level: its exit shows the intermission and goes on to the next. Any other
map's exit goes back to the title.

The tables and strips are made first (tools/tables.py), so a map just saved is in the cart.
gc-desktop is the emulator's window (GC_DESKTOP, or beside gc-cli: build it with
`cargo build --release -p gc-desktop` in the emulator's repo); it runs the cart on the BIOS
it is set up with.
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path

import common
import tables

GC_DESKTOP = Path(os.environ.get("GC_DESKTOP", common.EMULATOR / "target" / "release" / f"gc-desktop{common.EXE}"))
PLAY_DIR = common.OUT / "play"


def map_entry(name: str) -> str:
    """An entry file that plays maps/<name>.txt from its start."""
    maps = tables.load_maps()
    if name not in maps:
        sys.exit(f"no maps/{name}.txt")
    m = maps[name]
    if not m.start:
        sys.exit(f"{name}.txt has no start (^ > v <) to play it from")
    x, y, a = m.start
    levels = [n for n, *_ in tables.LEVELS]
    level, cards = (levels.index(name), 1) if name in levels else (len(levels) - 1, 0)
    return "\n".join([
        f"; maps/{name}.txt played at once, from its start (made by tools/run.py: not kept).",
        f"GAME_BANK = bank(map_{name})",
        f"START_X = ${x:02X}80",
        f"START_Y = ${y:02X}80",
        f"START_ANGLE = ${a:02X}",
        "MENU = 0",
        f"LEVEL = {level}                       ; the game's level it is, or the last: its exit ends the game",
        "DOOR_START = $00",
        "MUSIC_ON = 1",
        f"CARDS = {cards}                       ; a level: its intermission at the exit",
        "START_AMMO = 12",
        "STORE_FILL = 0",
        "STORE_JUNK = 0",
        "COOP_LEVEL = 0",
        "COOP_X = 0",
        "COOP_Y = 0",
        "COOP_A = 0",
        "",
        *[f'        .include "../../src/{f}"' for f in
          ("hw.s", "tables.s", "ram.s", "engine.s", "view.s", "cast.s", "sprites.s", "doors.s",
           "hud.s", "sound.s", "music.s", "monsters.s", "pickups.s", "xram.s", "title.s", "coop.s")],
        '        .include "../strips.s"',
        "",
    ])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--map", help="play this map (maps/<MAP>.txt) at once, from its start")
    ap.add_argument("--no-window", action="store_true", help="build only: don't open gc-desktop")
    a = ap.parse_args()
    tables.main()
    common.tools_ok()
    if a.map:
        PLAY_DIR.mkdir(parents=True, exist_ok=True)
        source = PLAY_DIR / f"play-{a.map}.s"
        source.write_text(map_entry(a.map))
    else:
        source = common.GAME_SOURCE
    cart, err = common.build(source)
    if err:
        print(err)
        return 1
    print(f"built {cart.relative_to(common.ROOT).as_posix()}")
    if a.no_window:
        return 0
    if not GC_DESKTOP.exists():
        print(f"no {GC_DESKTOP}: build it with cargo build --release -p gc-desktop "
              f"(in {common.EMULATOR}), or set GC_DESKTOP")
        return 1
    # its own process, not waited for: closing it is the player's business; no pipes shared,
    # so whoever ran this (the level creator) hears back at once
    flags = 0x00000008 | 0x00000200 if os.name == "nt" else 0   # DETACHED_PROCESS, NEW_PROCESS_GROUP
    subprocess.Popen([GC_DESKTOP, "--cart", cart], cwd=GC_DESKTOP.parent, creationflags=flags,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=os.name != "nt")
    print(f"playing it in {GC_DESKTOP.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
