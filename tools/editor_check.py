"""Does the level creator (editor/, in Rust) judge maps as the cart's build does?

Runs `complete-fps-editor --check` on every maps/*.txt and on broken copies of them (cells
changed at random, a start or exit taken away or doubled, a row cut short or lost, doors
around the limit, a door without its walls) and compares each verdict with
tools/tables.py's: parse_map's error, else level_problem's, else "ok". Then
`complete-fps-editor --levels` on maps/levels.txt and changed copies of it (a word lost, a tune
or map that isn't there, a map that isn't a level, names too long or in small letters, too
few levels or too many, levels swapped), against what tables.py's read_levels and its
maps' checks say.

    python tools/editor_check.py            # build it first: cargo build --release --manifest-path editor/Cargo.toml

check.py runs this when the editor is built.
"""

import random
import subprocess
import sys
import tempfile
from pathlib import Path

import tables

EDITOR = tables.ROOT / "editor" / "target" / "release" / ("complete-fps-editor" + (".exe" if sys.platform == "win32" else ""))
LETTERS = "#123456789.DLX^>v<abcdefghiMN+*KZ ?'\\"


def verdict(name: str, text: str) -> str:
    """tables.py's: the first rule broken, or why it can't be a level, or "ok"."""
    try:
        m = tables.parse_map(name, text)
    except tables.MapError as e:
        return str(e)
    return tables.level_problem(Path(name).stem, m) or "ok"


def levels_verdict(text: str) -> str:
    """tables.py's for a level list: read_levels's complaint, else the first level's map that
    isn't there, breaks the rules or isn't a level, else "ok"."""
    try:
        levels = tables.read_levels(text)
    except SystemExit as e:
        return str(e)
    for name, *_ in levels:
        path = tables.MAPS / f"{name}.txt"
        if path not in tables.map_paths():
            return f"levels.txt: no maps/{name}.txt"
        v = verdict(path.name, path.read_text())
        if v != "ok":
            return v
    return "ok"


def broken_levels(text: str, rng: random.Random) -> str:
    """A level list with something changed."""
    lines = text.splitlines()
    rows = [i for i, ln in enumerate(lines) if ln.split(";")[0].strip()]
    i = rng.choice(rows)
    words = lines[i].split()
    kind = rng.randrange(9)
    if kind == 0:                       # a word lost (or two)
        lines[i] = " ".join(words[:rng.randint(1, 2)])
    elif kind == 1:                     # a tune, or a map, that isn't there
        words[rng.randint(0, 1)] = "nothing"
        lines[i] = " ".join(words)
    elif kind == 2:                     # a map that isn't a level, or the list itself
        words[0] = rng.choice(["box", "hall", "lair", "levels", "yard"])
        lines[i] = " ".join(words)
    elif kind == 3:                     # a name: small letters, too long, a character not in the font
        words[2:] = [rng.choice(["the gate", "A VERY LONG NAME", "ROOM!", "12345678901", "X:Y Z"])]
        lines[i] = " ".join(words)
    elif kind == 4:                     # too many, or none
        lines += [lines[i]] * rng.randint(1, 4) if rng.random() < 0.7 else []
        if not rng.random() < 0.7:
            lines = [ln for ln in lines if ln.startswith(";")]
    elif kind == 5:                     # two swapped
        j = rng.choice(rows)
        lines[i], lines[j] = lines[j], lines[i]
    elif kind == 6:                     # spaces and comments
        lines[i] = "  " + "   ".join(words) + "   ; a note"
    elif kind == 7:                     # a level lost
        del lines[i]
    else:                               # a line that's only a comment, in the middle
        lines.insert(i, "; between")
    return "\n".join(lines) + "\n"


def compare_levels(count: int = 120, seed: int = 1) -> list[str]:
    """The level lists (the game's, and `count` changed ones) the editor and tables.py
    disagree on."""
    rng = random.Random(seed)
    text = tables.LEVELS_FILE.read_text()
    files = [text] + [broken_levels(text, rng) for _ in range(count)]
    with tempfile.TemporaryDirectory() as tmp:
        paths = []
        for i, t in enumerate(files):
            p = Path(tmp) / f"levels-{i}.txt"
            p.write_text(t)
            paths.append(p)
        r = subprocess.run([EDITOR, "--levels", *paths], capture_output=True, text=True, cwd=tables.ROOT)
        got = r.stdout.splitlines()
        if r.returncode or len(got) != len(files):
            return [f"complete-fps-editor --levels: exit {r.returncode}, {len(got)} lines for {len(files)} lists\n{r.stderr}"]
        return [f"levels list {i}: tables.py says {want!r}, the editor {line!r}\n{t}"
                for i, (t, line) in enumerate(zip(files, got))
                if (want := levels_verdict(t)) != line]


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
        maps = [(path.name, path.read_text()) for path in tables.map_paths()]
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
            return [f"complete-fps-editor --check: exit {r.returncode}, {len(got)} lines for {len(files)} maps\n{r.stderr}"]
        return [f"{name}: tables.py says {want!r}, the editor {line!r}"
                for (name, text), line in zip(files, got)
                if (want := verdict(name, text)) != line] + compare_levels()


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
