"""Does the level creator (editor/, in Rust) judge maps as the cart's build does?

Runs `darkkeep-editor --check` on every maps/*.txt and on broken copies of them (cells
changed at random, a start or exit taken away or doubled, a row cut short or lost, doors
around the limit, a door without its walls) and compares each verdict with
tools/tables.py's: parse_map's error, else level_problem's, else "ok".

    python tools/editor_check.py            # build it first: cargo build --release --manifest-path editor/Cargo.toml

check.py runs this when the editor is built.
"""

import random
import subprocess
import sys
import tempfile
from pathlib import Path

import tables

EDITOR = tables.ROOT / "editor" / "target" / "release" / ("darkkeep-editor" + (".exe" if sys.platform == "win32" else ""))
LETTERS = "#123456789.DLX^>v<abcdefghiMN+*KZ ?'\\"


def verdict(name: str, text: str) -> str:
    """tables.py's: the first rule broken, or why it can't be a level, or "ok"."""
    try:
        m = tables.parse_map(name, text)
    except tables.MapError as e:
        return str(e)
    return tables.level_problem(Path(name).stem, m) or "ok"


def broken(text: str, rng: random.Random) -> str:
    """A map with something changed."""
    rows = [list(r) for r in text.splitlines()]
    cells = [(y, x) for y, r in enumerate(rows) if r and r[0] != ";" for x in range(len(r))]
    kind = rng.randrange(7)
    if kind == 0:                       # a few cells, anything
        for _ in range(rng.randint(1, 3)):
            y, x = rng.choice(cells)
            rows[y][x] = rng.choice(LETTERS)
    elif kind == 1:                     # things inside: sprites, doors, starts, exits
        for _ in range(rng.randint(1, 12)):
            y, x = rng.choice(cells)
            rows[y][x] = rng.choice("abcdMN+*KDLX^v.")
    elif kind == 2:                     # a start or exit taken away
        for y, x in cells:
            if rows[y][x] in rng.choice(["^>v<", "X"]):
                rows[y][x] = "#" if rows[y][x] == "X" else "."
    elif kind == 3:                     # a row cut short or made long
        y, _ = rng.choice(cells)
        rows[y] = rows[y][:-1] if rng.random() < 0.5 else rows[y] + ["#"]
    elif kind == 4:                     # a row lost
        y, _ = rng.choice(cells)
        del rows[y]
    elif kind == 5:                     # a door, somewhere
        y, x = rng.choice(cells)
        rows[y][x] = rng.choice("DL")
    else:                               # doors inside, around the limit
        inside = [(y, x) for y, x in cells if 0 < x < 15 and rows[y][0] != ";"]
        for y, x in rng.sample(inside, rng.randint(7, 10)):
            rows[y][x] = "D"
    return "\n".join("".join(r) for r in rows) + "\n"


def compare(count: int = 400, seed: int = 1) -> list[str]:
    """The maps (and `count` broken ones) the editor and tables.py disagree on."""
    rng = random.Random(seed)
    with tempfile.TemporaryDirectory() as tmp:
        maps = [(path.name, path.read_text()) for path in sorted(tables.MAPS.glob("*.txt"))]
        files = list(maps)
        for i in range(count):
            name, text = rng.choice(maps)
            files.append((f"{Path(name).stem}-{i}.txt", broken(text, rng)))
        paths = []
        for name, text in files:
            p = Path(tmp) / name
            p.write_text(text)
            paths.append(p)
        r = subprocess.run([EDITOR, "--check", *paths], capture_output=True, text=True, cwd=tables.ROOT)
        got = r.stdout.splitlines()
        if r.returncode or len(got) != len(files):
            return [f"darkkeep-editor --check: exit {r.returncode}, {len(got)} lines for {len(files)} maps\n{r.stderr}"]
        return [f"{name}: tables.py says {want!r}, the editor {line!r}"
                for (name, text), line in zip(files, got)
                if (want := verdict(name, text)) != line]


def main() -> int:
    if not EDITOR.exists():
        sys.exit(f"no {EDITOR}: cargo build --release --manifest-path editor/Cargo.toml")
    bad = compare()
    for b in bad[:20]:
        print(b)
    print(f"editor: {'agrees with tables.py' if not bad else f'{len(bad)} maps judged otherwise'}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
