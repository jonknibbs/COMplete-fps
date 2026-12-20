"""Build every cart the scenarios need, check their headers, and run the scenarios headless.

    python tools/check.py              # every scenario; prints only failures and a total
    python tools/check.py walk       # the named scenarios (file stems)
    python tools/check.py -v           # also print passing lines

A scenario is a gc-cli scenario (see the emulator's tests/scenarios/README.md) with two
additions, which this script turns into plain gc-cli keys in out/scenarios/:

    source = "tests/carts/x.s"         # the cart to build and run (default: src/main.s)
    ram = ["@pa=78", "@draws+1=25"]    # RAM checks may name labels from the cart's .sym
    ram = ["0103=lo(tick_irq)"]        # and a value may be a label's address, hi() or lo()
    ram = ["@px=0480"]                 # or several bytes, from the address on (big-endian
                                       # words read as written)

It first checks that src/tables.s and editor/rules.txt are what tools/tables.py makes. With
every scenario, once the level creator is built (editor/target/release), it also checks that
it judges maps as tables.py does (tools/editor_check.py).

A failing check writes out/fail/<scenario>_<frame>.png. Exit status 0 when all pass.
"""

import re
import subprocess
import sys

import editor_check
import tables
from common import GAME_SOURCE, OUT, ROOT, GC_CLI, address, build, source_path, symbols, tools_ok

SCENARIOS = ROOT / "tests" / "scenarios"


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

    return re.sub(r"^ram\s*=\s*\[(.*?)\]", ram_list, text, flags=re.M | re.S)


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
    if args:
        paths = [p for p in paths if p.stem in args]
        missing = set(args) - {p.stem for p in paths}
        if missing:
            sys.exit(f"no such scenario: {', '.join(sorted(missing))}")
    if not paths:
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
    print(f"{len(paths) - failed}/{len(paths)} passed")
    if not args and editor_check.EDITOR.exists():     # the level creator, when it is built
        bad = editor_check.compare()
        for b in bad[:10]:
            print(b)
        print(f"editor: {'agrees with tables.py' if not bad else f'{len(bad)} maps judged otherwise'}")
        failed += len(bad)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
