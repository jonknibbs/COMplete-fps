"""Build every cart the scenarios need, check their headers, and run the scenarios headless.

    python tools/check.py              # every scenario; prints only failures and a total
    python tools/check.py walk       # the named scenarios (file stems)
    python tools/check.py -v           # also print passing lines
    python tools/check.py colour       # only the colour pack's check (tools/colour.py --check)

A scenario is a gc-cli scenario (see the emulator's tests/scenarios/README.md) with three
additions, which this script turns into plain gc-cli keys in out/scenarios/:

    source = "tests/carts/x.s"         # the cart to build and run (default: src/main.s)
    ram = ["@pa=78", "@draws+1=25"]    # RAM checks may name labels from the cart's .sym
    ram = ["0103=lo(tick_irq)"]        # and a value may be a label's address, hi() or lo()
    ram = ["@px=0480"]                 # or several bytes, from the address on (big-endian
                                       # words read as written)
    link_each = ["170:010008*30", "100004"]   # link bytes, one lot a frame: here 010008 at
                                       # frames 170-199, then 100004 at 200 (the frame
                                       # carries on from the last); added to `link_send`.
                                       # "S010008": co-op's frame of those events (src/coop.s:
                                       # its tag, the step (from 2, DELAY, one more each S
                                       # lot), the events, its check); "S010008~3": its byte
                                       # 3 changed (inverted), "S010008-3" lost, "S010008-"
                                       # the whole frame lost (its frame sends nothing);
                                       # "N05": a NAK frame for step 5; "=09": S lots go on
                                       # from step 9 (nothing sent, no frame taken)
    link_sent = ["A56B", "S000008*3"]  # the bytes sent, in the same lots (or a plain string)

Then `coop-two`: two consoles, the release cart in each, joined by gc-cli's link cable, link
from the title and play a little, on the open BIOS and on the console's; each must hold its
own player and the other's as the other holds them (`link_check`). And `coop-play`: a short
play test of each co-op start (tools/playtest.py, one seed, the open BIOS): both consoles
still playing, keeping up, their games the same. And `colour`: the colour pack
(tools/colour.py) colours every screen it looks at wholly.

It first checks that src/tables.s and editor/rules.txt are what tools/tables.py makes. With
every scenario, once the level creator is built (editor/target/release), it also checks that
it judges maps as tables.py does (tools/editor_check.py).

A failing check writes out/fail/<scenario>_<frame>.png. Exit status 0 when all pass.
"""

import re
import subprocess
import sys

import editor_check
import playtest
import tables
from common import EMULATOR, GAME_SOURCE, OUT, ROOT, GC_CLI, address, build, source_path, symbols, tools_ok

SCENARIOS = ROOT / "tests" / "scenarios"
PLAY_FRAMES = 600       # frames of play in each of coop-play's tests


def ram_entries(entry: str, syms: dict[str, int], where: str) -> list[str]:
    m = re.match(r"^\s*([^=]+?)\s*=\s*([0-9A-Fa-f]+)\s*$", entry)
    if m:
        addr, value = address(m.group(1), syms), m.group(2)
        if len(value) <= 2:
            return [f"{addr:04X}={int(value, 16):02X}"]
        if len(value) % 2:
            sys.exit(f"{where}: bad ram check {entry!r}: several bytes need an even number of digits")
        return [f"{addr + i // 2:04X}={value[i:i + 2].upper()}" for i in range(0, len(value), 2)]
    m = re.match(r"^\s*([^=]+?)\s*=\s*(hi|lo)\((\w+)\)\s*$", entry)
    if not m:
        sys.exit(f"{where}: bad ram check {entry!r}, want LABEL=HEX or LABEL=hi(LABEL)/lo(LABEL)")
    value = address(m.group(3), syms)
    value = value >> 8 if m.group(2) == "hi" else value & 0xFF
    return [f"{address(m.group(1), syms):04X}={value:02X}"]


def prepare(path, built, errors) -> str | None:
    text = path.read_text()
    m = re.search(r'^source\s*=\s*"([^"]+)"\s*$', text, re.M)
    src = source_path(m.group(1)) if m else GAME_SOURCE
    if src not in built:
        built[src] = build(src)
        if built[src][1]:
            errors.append(built[src][1])
    cart, err = built[src]
    if err:
        return None
    syms = symbols(cart)
    line = f'cart = "{cart.as_posix()}"'
    text = text.replace(m.group(0), line) if m else f"{line}\n{text}"

    def ram_list(rm):
        items = re.findall(r'"([^"]*)"', rm.group(1))
        entries = [e for i in items for e in ram_entries(i, syms, path.stem)]
        return "ram = [" + ", ".join(f'"{e}"' for e in entries) + "]"

    text = re.sub(r"^ram\s*=\s*\[(.*?)\]", ram_list, text, flags=re.M | re.S)
    return link_each(text, path.stem)


TAG_EV, TAG_NAK = 0xC3, 0x3C     # src/coop.s's frames


def frame(tag: int, step: int, events: bytes) -> bytes:
    """A co-op frame (src/coop.s, `tx_frame`): tag, step, 3 events, the check of them."""
    body, check = bytes([tag, step % 256, *events]), 0
    for b in body:
        check = (((check << 1) | (check >> 7)) + b) & 0xFF
    return body + bytes([check])


def lots(items: list[str], where: str, timed: bool) -> list[tuple[int | None, str]]:
    """Link lots (see the docstring) as (frame, hex): one a frame from the first's FRAME."""
    out, at, step = [], None, 2
    for item in items:
        e = re.match(r"^(?:(\d+):)?(?:(=)([0-9A-Fa-f]{2})|(S|N)?([0-9A-Fa-f]*)(?:([~-])(\d)?)?)"
                     r"(?:\*(\d+))?$", item.strip())
        if not e or (timed and at is None and e.group(1) is None):
            sys.exit(f"{where}: bad link lot {item!r}, want [FRAME:][S|N]HEX[~K|-K|-][*N] or =STEP"
                     + (" (the first with FRAME)" if timed else ""))
        if e.group(1) is not None:
            at = int(e.group(1))
        if e.group(2):
            step = int(e.group(3), 16)
            continue
        kind, data, hurt, k = e.group(4), bytes.fromhex(e.group(5)), e.group(6), e.group(7)
        for _ in range(int(e.group(8) or 1)):
            if kind == "S":
                if len(data) != 3:
                    sys.exit(f"{where}: {item!r}: an S lot is 3 bytes of events")
                lot, step = frame(TAG_EV, step, data), step + 1
            elif kind == "N":
                lot = frame(TAG_NAK, data[0], b"\0\0\0")
            else:
                lot = data
            if hurt == "~":
                lot = lot[:int(k)] + bytes([lot[int(k)] ^ 0xFF]) + lot[int(k) + 1:]
            elif hurt == "-":
                lot = b"" if k is None else lot[:int(k)] + lot[int(k) + 1:]
            out.append((at, lot.hex().upper()))
            if at is not None:
                at += 1
    return out


def link_each(text: str, where: str) -> str:
    """`link_each` made into `link_send` entries, one a frame, and a `link_sent` list into
    its string (see the docstring)."""
    def sent(m):
        hexes = "".join(h for _, h in lots(re.findall(r'"([^"]*)"', m.group(1)), where, False))
        return f'link_sent = "{hexes}"'
    text = re.sub(r"^link_sent\s*=\s*\[(.*?)\]", sent, text, flags=re.M | re.S)
    m = re.search(r"^link_each\s*=\s*\[(.*?)\]\s*$", text, re.M | re.S)
    if not m:
        return text
    sends = [f"{at}:{h}" for at, h in lots(re.findall(r'"([^"]*)"', m.group(1)), where, True) if h]
    text = text.replace(m.group(0), "")
    listed = ", ".join(f'"{x}"' for x in sends)
    old = re.search(r"^link_send\s*=\s*\[(.*?)\]", text, re.M | re.S)
    if old:
        items = re.findall(r'"([^"]*)"', old.group(1))
        both = ", ".join(f'"{x}"' for x in items) + ", " + listed
        return text.replace(old.group(0), f"link_send = [{both}]")
    head, sep, rest = text.partition("[[check]]")
    return f"{head}link_send = [{listed}]\n{sep}{rest}"


# Two consoles linked (`coop-two`), on each BIOS: A and B choose EXTRA RAM (the notice, A)
# and 2 PLAYERS, B 7 frames after A (so their numbers differ: B, the later, goes first);
# then A's A passes the first level's card (src/title.s: either's goes on, for both), A turns
# right 30 frames, B walks north 60 (stopped by the sprite at 2, 12 after 30
# steps: tools/model.py start 0280 0E80 C0 --walk 30). Each holds its pose, and the other's
# as the other holds it; both still linked, playing. A's angle is checked against B's copy,
# and as turned most of 30 ticks (F0-FC): how many ticks of a held button fall inside the
# steps depends on the frames' timing, which every change to the drawing moves. The open BIOS runs the game at once;
# the console's (gc-cli's default ROM folder, not in this repo) needs the launch tap and
# shows the title 1100 frames on. Both BIOSes' UART stubs call link_irq (src/engine.s).
LINK_PRESS = ["20:down:3", "35:down:3", "50:down:3", "65:a:3", "80:a:3", "95:down:3", "110:a:3"]
LINK_A = ["160:a:3", "200:right:30"]
LINK_B = ["200:up:60"]
LINK_RUNS = {   # BIOS: (gc-cli's --roms, frames before the title, frames, A's pose, B's)
    "open": (EMULATOR / "demo", 0, 400, "02800E80", "02800D48C0"),
    "console": (None, 1100, 1500, "02800E80", "02800D48C0"),
}


def link_check() -> str | None:
    """Run the two consoles on each BIOS (see above); a failure's description, or None."""
    cart, err = build(GAME_SOURCE)
    if err:
        return err
    syms = symbols(cart)
    bad = []
    for bios, (roms, start, frames, pose_a, pose_b) in LINK_RUNS.items():
        at = lambda p, d=0: (lambda f, *r: ":".join([str(int(f) + start + d), *r]))(*p.split(":"))
        rom = ["--roms", roms] if roms else []
        cmd = [GC_CLI, "link", "--cart", cart, *rom, "--frames", str(frames)]
        if start:
            cmd += ["--tap", "700:30:40:30"]
        for p in LINK_PRESS + LINK_A:
            cmd += ["--press-a", at(p)]
        for p in [at(p, 7) for p in LINK_PRESS] + [at(p) for p in LINK_B]:
            cmd += ["--press-b", p]
        states = {s: OUT / f"coop-two-{bios}-{s}.state" for s in "ab"}
        cmd += ["--save-state", states["a"], "--save-state-b", states["b"]]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode:
            return f"{bios} BIOS: gc-cli link failed: {r.stderr.strip()[-300:]}"
        ram = {}
        for s, state in states.items():
            raw = OUT / f"coop-two-{bios}-{s}.bin"
            r = subprocess.run([GC_CLI, "dump", *rom, "--cart", cart, "--load-state", state,
                                "--region", "ext", "--offset", "0", "--count", "8192", "-o", raw],
                               capture_output=True, text=True)
            if r.returncode:
                return f"{bios} BIOS: gc-cli dump failed: {r.stderr.strip()[-300:]}"
            ram[s] = raw.read_bytes()
        pose = {"a": pose_a, "b": pose_b}
        for s, o in (("a", "b"), ("b", "a")):
            want = {"px": pose[s], "other": pose[o], "coop": "01", "mode": "00",
                    "link_st": "03", "role": "01" if s == "a" else "00"}
            for label, value in want.items():
                a = address(label, syms) - 0xE000
                got = ram[s][a:a + len(value) // 2].hex().upper()
                if got != value:
                    bad.append(f"{bios} BIOS: {s.upper()} {label}={got} want {value}")
        turn = ram["a"][address("pa", syms) - 0xE000]
        held = ram["b"][address("other", syms) + 4 - 0xE000]
        if turn != held or not 0xF0 <= turn <= 0xFC:
            bad.append(f"{bios} BIOS: A pa={turn:02X}, B holds {held:02X}, want F0-FC")
    return ", ".join(bad) or None


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    verbose = "-v" in sys.argv
    tools_ok()
    if tables.TABLES.read_text() != tables.generate():
        print("STALE src/tables.s: run python tools/tables.py")
        return 1
    if tables.EDITOR_RULES.read_text() != tables.editor_rules():
        print("STALE editor/rules.txt: run python tools/tables.py")
        return 1
    paths = sorted(SCENARIOS.glob("*.toml"))
    two = not args or "coop-two" in args       # the two-console check (link_check)
    play = not args or "coop-play" in args     # the short play tests (tools/playtest.py)
    colour = not args or "colour" in args      # the colour pack (tools/colour.py --check)
    named = [a for a in args if a not in ("coop-two", "coop-play", "colour")]
    if args:
        paths = [p for p in paths if p.stem in named]
        missing = set(named) - {p.stem for p in paths}
        if missing:
            sys.exit(f"no such scenario: {', '.join(sorted(missing))}")
    if not paths and not two and not play and not colour:
        print("no scenarios")
        return 1
    gen = OUT / "scenarios"
    gen.mkdir(parents=True, exist_ok=True)
    for old in gen.glob("*.toml"):
        old.unlink()
    built, errors = {}, []
    for p in paths:
        text = prepare(p, built, errors)
        if text is not None:
            (gen / p.name).write_text(text)
    for e in errors:
        print(e)
    ran = list(gen.glob("*.toml"))
    failed = len(paths) - len(ran)
    if ran:
        r = subprocess.run([GC_CLI, "check", "--dir", gen, "--out", OUT / "fail"],
                           capture_output=True, text=True)
        for line in (r.stdout + r.stderr).splitlines():
            if line.startswith("PASS"):
                if verbose:
                    print(line)
            elif (not line.startswith("error:") and line.strip()
                  and not re.match(r"all \d+ passed", line)):
                print(line)
                failed += line.startswith(("FAIL", "ERR"))
    total = len(paths)
    if two:
        total += 1
        err = link_check()
        if err:
            print(f"FAIL coop-two  {err}")
            failed += 1
        elif verbose:
            print("PASS coop-two")
    if play:
        for test in playtest.CARTS:
            total += 1
            problems = playtest.run(test, 1, "open", PLAY_FRAMES)
            if problems:
                print(f"FAIL coop-play {test}  {'; '.join(problems)}")
                failed += 1
            elif verbose:
                print(f"PASS coop-play {test}")
    if colour:
        total += 1
        if subprocess.run([sys.executable, ROOT / "tools" / "colour.py", "--check"]).returncode:
            failed += 1
        elif verbose:
            print("PASS colour")
    print(f"{total - failed}/{total} passed")
    if not args and editor_check.EDITOR.exists():     # the level creator, when it is built
        bad = editor_check.compare()
        for b in bad[:10]:
            print(b)
        print(f"editor: {'agrees with tables.py' if not bad else f'{len(bad)} maps judged otherwise'}")
        failed += len(bad)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
