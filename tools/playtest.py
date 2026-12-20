"""Play-test co-op: two consoles on gc-cli's link cable, played by a seeded random player
each, checked for what a scenario can't foresee: a console that crashes or hangs, the link
lost, or the two games drifting apart.

    python tools/playtest.py                      # every level, a few seeds, the open BIOS
    python tools/playtest.py --level halls --seed 7   # one test, one seed
    python tools/playtest.py --bios console       # the console's BIOS (gc-cli's ROM folder)
    python tools/playtest.py --single             # one console alone, on each level
    python tools/playtest.py --level exit --seed 7 --sheet out/pt.png   # and a contact sheet

Each console links from the title (2 PLAYERS, EXTRA RAM on; console B a few frames after
A), on a cart whose co-op starts on the level wanted (tests/carts/coop-*.s, COOP_LEVEL),
then plays: runs of walking forward or back, turning, standing, with B and A pressed now
and then, each console its own. At the end both must still be playing co-op (`coop`,
`link_st` 3, `mode` 0, on the level wanted, no frame failed or step lost on the cable:
`rx_bad`, `rx_err`), the main
loop keeping up (not hung), and the two games the same: each step's checksum of what they
share (src/coop.s, `checksum`: both players, the sprites and monsters, the doors, the
level) the same on both for the steps both have run; when not, what differs. The `exit`
test starts both by the first level's exit (tests/carts/coop-exit.s) and A goes on to the
halls at once, to play there after the change of level. tools/check.py runs a short one
of each (`coop-play`).
"""

import argparse
import random
import subprocess
import sys

from common import EMULATOR, GC_CLI, OUT, ROOT, address, build, symbols, tools_ok

# The tests: a cart (co-op starting where it wants), what console A presses first, and the
# level both must end on (`level`: 0 the first).
CARTS = {
    "gate": (ROOT / "src" / "main.s", [], 0),
    "halls": (ROOT / "tests" / "carts" / "coop-halls.s", [], 1),
    "depths": (ROOT / "tests" / "carts" / "coop-depths.s", [], 2),
    # both by the first level's exit: A at once goes on to the halls, then both play there
    "exit": (ROOT / "tests" / "carts" / "coop-exit.s", ["0:a:3"], 1),
}
LINK = ["20:down:3", "35:down:3", "50:down:3", "65:a:3", "80:a:3", "95:down:3", "110:a:3"]
B_LATE = 7                      # frames console B presses after A
PLAY_FROM = 140                 # frames after the title: both playing
EMU = []                        # more gc-cli options (--emu: e.g. --dma-timing)
STATE = None                    # a save state at the title to start both from (--state)
IDLE = None                     # a console that presses nothing once playing (--idle)
BIOS = {   # gc-cli's --roms, frames before the title shows (the console's: the launch tap)
    "open": (EMULATOR / "demo", 0),
    "console": (None, 1100),
}
# What both consoles must agree on (a label and its bytes), at the same step: the map's
# monsters and things taken (monster 8, the other player as each console draws it,
# differs). Each console's own player and its `other` are compared crossed (OWN: a label, and its place in `other`).
SHARED = [("level", 1), ("nmon", 1), ("spx", 16), ("spy", 16), ("stype", 8), ("mhp", 8),
          ("mtime", 8), ("ndoors", 1), ("dopen", 8), ("dmove", 8), ("dwait", 8),
          ("keys", 1), ("locks", 1), ("kills", 1), ("taken", 4)]
OWN = [("px", 0, 5), ("hp", 5, 1), ("ammo", 6, 1), ("gun", 7, 1)]   # src/coop.s's swap_list


def script(rng: random.Random, start: int, frames: int) -> list[str]:
    """A random player's presses from frame `start` for `frames` frames."""
    out, f = [], start
    while f < start + frames:
        r = rng.random()
        n = rng.randint(4, 60)
        if r < 0.40:
            out.append(f"{f}:up:{n}")
        elif r < 0.50:
            out.append(f"{f}:down:{n}")
        elif r < 0.75:
            n = rng.randint(4, 40)
            out.append(f"{f}:{rng.choice(['left', 'right'])}:{n}")
        elif r < 0.85:
            out.append(f"{f}:b:3")
            n = rng.randint(6, 20)
        elif r < 0.95:
            out.append(f"{f}:a:3")
            n = rng.randint(6, 20)
        elif r < 0.98:            # the other buttons (but Menu and Power), as a player might
            out.append(f"{f}:{rng.choice(['c', 'd', 'sound', 'pause'])}:3")
            n = rng.randint(6, 20)
        else:                     # the stylus (the desktop's click on a screen)
            out.append(f"tap:{f}:{rng.randrange(200)}:{rng.randrange(160)}")
            n = rng.randint(6, 20)
        if r < 0.75 and rng.random() < 0.3:   # a button tapped while walking or turning (Up
            out.append(f"{f + rng.randrange(n)}:"   # held with B or C once read as Power)
                       f"{rng.choice(['a', 'b', 'c', 'd', 'sound'])}:3")
        f += n + rng.randint(0, 10)
    return out


def run(test: str, seed: int, bios: str, frames: int, sheet=None) -> list[str]:
    """One play test; its problems (none: an empty list)."""
    source, first, level = CARTS[test]
    cart, err = build(source)
    if err:
        return [err]
    syms = symbols(cart)
    roms, title = BIOS[bios]
    if STATE:           # at the title already, on the BIOS it was saved with
        title = 0
    rom = ["--roms", str(roms)] if roms else []
    rng = random.Random(f"{test} {seed}")
    shift = lambda p, d: (lambda f, *r: ":".join([str(int(f) + d), *r]))(*p.split(":"))
    play = title + PLAY_FROM
    play_a = script(rng, play + 30, frames - 30)
    play_b = script(rng, play, frames)
    press_a = ([shift(p, title) for p in LINK] + [shift(p, play) for p in first]
               + ([] if IDLE == "a" else play_a))
    press_b = [shift(p, title + B_LATE) for p in LINK] + ([] if IDLE == "b" else play_b)
    end = play + frames
    states = {s: OUT / f"playtest-{s}.state" for s in "ab"}
    cmd = [GC_CLI, "link", "--cart", str(cart), *rom, *EMU, "--frames", str(end)]
    if STATE:
        cmd += ["--load-state", str(STATE)]
    elif title:
        cmd += ["--tap", "700:30:40:30"]
    for side, presses in (("a", press_a), ("b", press_b)):
        for p in presses:
            cmd += [f"--tap-{side}", p[4:]] if p.startswith("tap:") else [f"--press-{side}", p]
    cmd += ["--save-state", str(states["a"]), "--save-state-b", str(states["b"])]
    if sheet:
        cmd += ["--sheet", str(sheet), "--every", str(max(1, (end - title) // 12))]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        return [f"gc-cli link failed: {r.stderr.strip()[-300:]}"]
    ram = {}
    for s, state in states.items():
        out = OUT / f"playtest-{s}.bin"
        r = subprocess.run([GC_CLI, "dump", *rom, "--cart", str(cart), "--load-state", str(state),
                            "--region", "ext", "--offset", "0", "--count", "8192", "-o", str(out)],
                           capture_output=True, text=True)
        if r.returncode:
            return [f"gc-cli dump failed: {r.stderr.strip()[-300:]}"]
        ram[s] = out.read_bytes()
    get = lambda s, label, n=1, at=0: ram[s][address(label, syms) + at - 0xE000:][:n]
    byte = lambda s, label, at=0: get(s, label, 1, at)[0]
    # Still playing co-op, on the level wanted; the main loop keeping up with Timer1 (a
    # loop that never ends leaves done_ticks behind).
    problems = [f"{s.upper()}: {label} {byte(s, label):02X} want {want:02X}"
                for s in "ab" for label, want in (("mode", 0), ("coop", 1), ("link_st", 3),
                                                  ("level", level), ("rx_err", 0),
                                                  ("rx_bad", 0))
                if byte(s, label) != want]
    problems += [f"{s.upper()}: the main loop is {(byte(s, 'ticks') - byte(s, 'done_ticks')) % 256}"
                 " ticks behind (hung)"
                 for s in "ab" if (byte(s, "ticks") - byte(s, "done_ticks")) % 256 > 8]
    if problems:
        return problems
    # The same game: each step's checksum (src/coop.s) for the steps both have run, of the
    # last RING (8) each keeps. `step` is the next to run (mod 256), and may be running: its
    # sum written, its slot (8 steps back) no longer that step's, and its players still
    # traded (the save state taken in the middle of a step), so it's left out.
    sa, sb = byte("a", "step"), byte("b", "step")
    if (sa - sb) % 256 > 3 and (sb - sa) % 256 > 3:
        return [f"the steps are far apart: A {sa:02X}, B {sb:02X}"]
    behind = sa if (sb - sa) % 256 <= 3 else sb
    ahead = sb if behind == sa else sa
    same = [(behind - k) % 256 for k in range(1, 8 - (ahead - behind) % 256)]
    differ = [k for k in same if byte("a", "sums", k % 8) != byte("b", "sums", k % 8)]
    if differ:
        problems.append(f"the games differ: step {differ[-1]:02X}'s checksum "
                        f"A {byte('a', 'sums', differ[-1] % 8):02X} B {byte('b', 'sums', differ[-1] % 8):02X}")
        if sa == sb:        # say what differs
            problems += [f"{label}: A {get('a', label, n).hex()} B {get('b', label, n).hex()}"
                         for label, n in SHARED if get("a", label, n) != get("b", label, n)]
            for s, o in (("a", "b"), ("b", "a")):
                for label, at, n in OWN:
                    if get(s, label, n) != get(o, "other", n, at):
                        problems.append(f"{s.upper()}'s {label} {get(s, label, n).hex()}, "
                                        f"{o.upper()} has {get(o, 'other', n, at).hex()}")
    return problems


def single(level: int, seed: int, bios: str, frames: int, sheet=None) -> list[str]:
    """One console alone: level `level` chosen on the title (Down `level` times, A), then a
    random player; its problems (none: an empty list)."""
    cart, err = build(ROOT / "src" / "main.s")
    if err:
        return [err]
    syms = symbols(cart)
    roms, title = BIOS[bios]
    rom = ["--roms", str(roms)] if roms else []
    rng = random.Random(f"single {level} {seed}")
    press = [f"{title + 20 + 15 * i}:down:3" for i in range(level)]
    press.append(f"{title + 20 + 15 * level}:a:3")
    play = title + 40 + 15 * level
    press += script(rng, play, frames)
    state, out = OUT / "playtest-1.state", OUT / "playtest-1.bin"
    cmd = [GC_CLI, "run", "--cart", str(cart), *rom, *EMU, "--frames", str(play + frames),
           "--save-state", str(state)]
    if title:
        cmd += ["--tap", "700:30:40:30"]
    for p in press:
        cmd += ["--tap", p[4:]] if p.startswith("tap:") else ["--press", p]
    if sheet:
        cmd += ["--sheet", str(sheet), "--every", str(max(1, frames // 12))]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        return [f"gc-cli run failed: {r.stderr.strip()[-300:]}"]
    r = subprocess.run([GC_CLI, "dump", *rom, "--cart", str(cart), "--load-state", str(state),
                        "--region", "ext", "--offset", "0", "--count", "8192", "-o", str(out)],
                       capture_output=True, text=True)
    if r.returncode:
        return [f"gc-cli dump failed: {r.stderr.strip()[-300:]}"]
    ram = out.read_bytes()
    byte = lambda label: ram[address(label, syms) - 0xE000]
    problems = [f"{label} {byte(label):02X} want {want:02X}"
                for label, want in (("mode", 0), ("level", level)) if byte(label) != want]
    lag = (byte("ticks") - byte("done_ticks")) % 256
    if lag > 8:
        problems.append(f"the main loop is {lag} ticks behind (hung)")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--level", action="append", choices=sorted(CARTS),
                    help="a test: where co-op starts (default: each)")
    ap.add_argument("--seed", type=int, action="append", help="default: 1, 2, 3")
    ap.add_argument("--bios", choices=sorted(BIOS), default="open")
    ap.add_argument("--frames", type=int, default=1800, help="frames of play (default 1800)")
    ap.add_argument("--sheet", help="a contact sheet of the run (one level and seed)")
    ap.add_argument("--single", action="store_true",
                    help="one console alone instead, on each level chosen on the title")
    ap.add_argument("--emu", action="append", default=[],
                    help="a gc-cli option for the runs, e.g. --emu=--dma-timing (DMA taking "
                         "the time it takes on hardware)")
    ap.add_argument("--idle", choices=["a", "b"],
                    help="this console plays nothing (as the desktop's Play both here, its "
                         "keyboard on the other)")
    ap.add_argument("--state", help="start both consoles from this save state, at the title "
                                    "(the game's cart, with --bios the BIOS it was saved on)")
    a = ap.parse_args()
    EMU.extend(a.emu)
    global IDLE
    IDLE = a.idle
    global STATE
    STATE = a.state
    tools_ok()
    failed = 0
    if a.single:
        for test in a.level or ["gate", "halls", "depths"]:
            for seed in a.seed or [1, 2, 3]:
                problems = single(CARTS[test][2], seed, a.bios, a.frames, a.sheet)
                print(f"{'FAIL' if problems else 'PASS'} single {test} seed {seed}"
                      + (": " + "; ".join(problems) if problems else ""))
                failed += bool(problems)
        return 1 if failed else 0
    for test in a.level or list(CARTS):
        for seed in a.seed or [1, 2, 3]:
            problems = run(test, seed, a.bios, a.frames, a.sheet)
            print(f"{'FAIL' if problems else 'PASS'} {test} seed {seed}"
                  + (": " + "; ".join(problems) if problems else ""))
            failed += bool(problems)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
