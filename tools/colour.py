"""Build the colour pack (a COMplete emulator `.gcpack`) from colour/colours.txt: the ramps,
which ramp each art/*.txt picture takes (its strips, or its place in an image bank) and which
each part of the HUD's, the icon's, the title's and the notices' image banks takes (PARTS).

    python tools/colour.py                # build the release cart, write its pack (PACK)
    python tools/colour.py --check        # exit 1 if a screen in VIEWS is not wholly coloured
    python tools/colour.py --cart X.tgc -o X.gcpack   # a pack for another build (a test cart)
    python tools/colour.py --screenshots  # docs/images/colour/*.png (needs Pillow)

A pack names its cart by CRC, so it fits one build: write it again after any change to the
game. It is generated, like the strips, so it lives in out/ and is not committed;
tools/release.py ships it beside the cart. The emulator finds an installed pack by the
cart's CRC (<CRC>.gcpack in its colour-packs folder) or loads one with
`gc-cli run --colour-pack`.

Everything the game shows is a DMA copy from an image bank in the cart, so the pack colours
source pixels: each one takes the ramp of the picture or part it belongs to (and of its
pen, where colours.txt gives a pen its own ramp), and on screen shows that ramp's colour for
the pen it is drawn in. The pack's regions are the image banks' lines (a screen column
each), trimmed to the pixels coloured.
"""

import fnmatch
import re
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

import tables as T
from common import EMULATOR, GAME_CART, GAME_SOURCE, GC_CLI, OUT, ROOT, build, source_path, tools_ok

SPEC = ROOT / "colour" / "colours.txt"
NAME = "COMplete FPS (2026) (Homebrew)"
PACK = OUT / "colour" / f"{NAME}.gcpack"
PENS = ".-+#"           # the art's pens, 0-3, lightest first
FLASH_ROWS = 9          # art/gun2.txt's rows above the barrel: the muzzle's flash (part flash)
STRIDE = T.LINE         # bytes in an image bank line (a screen column, 256 pixels)

# The parts: pieces of image banks drawn by tools/tables.py, not from one picture. Where each
# is, is in `screen_names` below.
PARTS = {
    "flash": "the firing gun's muzzle flash (art/gun2.txt's top rows)",
    "ceiling": "the view's ceiling (the icon's image bank, rows BG_ROW ..)",
    "floor": "the view's floor",
    "hud-bar": "the HUD's bar and its HP label",
    "hud-map": "the minimaps",
    "hud-dot": "the player's dot on the minimap",
    "hud-heading": "the headings (N, NE ...)",
    "hud-open": "A:OPEN",
    "hud-round": "the rounds' icon",
    "hud-locked": "LOCKED",
    "hud-health": "the health bar",
    "hud-digits": "the digits (the HUD's, and the card's and intermission's numbers)",
    "hud-key": "the key's icon",
    "hud-exit": "A:EXIT",
    "screen-brick": "the brick above and below the title, notices, cards and intermissions",
    "screen-text": "their ground and text",
    "screen-head": "the game's name, headings, the levels' names and the title's cursor",
}

def presses(*each: str) -> list[str]:
    return [a for p in each for a in ("--press", p)]


# Screens the check colours: (the screenshot of it, if any, docs/images/colour/NAME.png;
# entry file; frames; gc-cli input). Each must come out wholly coloured, so a picture, a
# part or a drawing left out of colours.txt shows up here. The frames are the scenarios'
# blessed ones where there is one.
VIEWS = [
    ("title", "src/main.s", 20, []),
    ("card", "src/main.s", 60, ["--press", "20:a:3"]),
    (None, "src/main.s", 70, ["--press", "20:a:3", "--press", "60:a:3"]),     # play, from the card
    (None, "src/main.s", 80, ["--press", "20:down:3", "--press", "35:down:3",  # EXTRA RAM's
                              "--press", "50:down:3", "--press", "65:a:3"]),  #   notice
    (None, "src/main.s", 95, ["--press", "20:down:3", "--press", "35:down:3",  # 2 PLAYERS'
                              "--press", "50:down:3", "--press", "65:down:3",
                              "--press", "80:a:3"]),
    ("halls", "src/main.s", 110, presses("20:down:3", "40:a:3", "80:a:3")),   # its start
    ("wood", "src/main.s", 200, presses("20:a:3", "60:a:3", "80:up:60")),   # wood, a lamp
    ("stone", "src/main.s", 260, presses("20:a:3", "60:a:3", "80:right:16",
                                         "100:up:100")),                    # the gate's grate
    ("walls", "tests/carts/walls.s", 21, []),
    ("decal", "tests/carts/decal.s", 21, []),                       # the painted wall
    ("decal-east", "tests/carts/decal-east.s", 21, []),             # torch, sign, crack
    ("door", "tests/carts/door-half.s", 20, []),
    ("brute", "tests/carts/brute.s", 345, []),
    ("crowd", "tests/carts/crowd.s", 215, ["--press", "60:up:150"]),
    ("gun", "tests/carts/walls.s", 34, ["--press", "30:b:1"]),
    ("exit", "tests/carts/exit.s", 20, []),
    ("pickup", "tests/carts/pickup.s", 20, []),
    ("intermission", "tests/carts/inter.s", 380, presses(
        "10:left:64", "90:b:3", "110:b:3", "130:b:3", "170:right:32", "210:up:40",
        "260:down:40", "310:right:32", "360:a:3")),
]
SHOT_DIR = ROOT / "docs" / "images" / "colour"
SHOT_SCALE = 3


def fail(msg: str):
    sys.exit(f"{SPEC.name}: {msg}")


def hex_rgb(text: str, where: str) -> tuple[int, int, int]:
    if not re.fullmatch(r"[0-9A-Fa-f]{6}", text):
        fail(f"{where}: colours are 6 hex digits, not {text!r}")
    return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))


def read_spec():
    """The ramps (name -> 4 colours, pen 0 first, in file order), and the art and part lines
    as [(pattern, [ramp of pen 0, 1, 2, 3])]."""
    ramps, arts, parts = {}, [], []
    for n, line in enumerate(SPEC.read_text().splitlines(), 1):
        f = line.split("#", 1)[0].split()
        if not f:
            continue
        where = f"line {n}"
        if f[0] == "ramp" and len(f) == 6:
            ramps[f[1]] = [hex_rgb(c, where) for c in f[2:]]
        elif f[0] in ("art", "part") and len(f) >= 3:
            pens, areas = [f[2]] * 4, []
            for o in f[3:]:
                m = re.fullmatch(r"([.+#-])=(\S+)", o)
                a = T.COLOUR_AREA.fullmatch(o)
                if m:
                    pens[PENS.index(m[1])] = m[2]
                elif a and f[0] == "art":
                    u0, u1, v0, v1 = (int(g) if g else None for g in a.groups()[:4])
                    if (u1 or u0) >= T.TEX_W or (v1 or v0) >= T.TEX_H or u0 > (u1 or u0) or v0 > (v1 or v0):
                        fail(f"{where}: an area is columns 0-{T.TEX_W - 1}, rows 0-{T.TEX_H - 1}: {o!r}")
                    areas.append(a[5])
                else:
                    fail(f"{where}: want <pen>=<ramp> (pens . - + #) or, for a wall, "
                         f"<columns>:<rows>=<ramp> (as 1-6:2-14=r), not {o!r}")
            (arts if f[0] == "art" else parts).append((f[1], pens + areas))
        else:
            fail(f"{where}: not a ramp, art or part line: {line.strip()}")
    used = {r for _, p in arts + parts for r in p}
    for r in sorted(used - ramps.keys()):
        fail(f"ramp {r} is used but not defined")
    if len(ramps) > 61:
        fail("a pack holds at most 61 ramps")
    return ramps, arts, parts


def ramp_char(i: int) -> str:
    """The pack's index for the i-th ramp (from 1): 1-9, A-Z, a-z."""
    return "123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"[i - 1]


def sprite_names() -> list[str]:
    """The art behind each sprite type (tables.sprite_art()), from 1."""
    out = []
    while (T.ART / f"sprite{len(out) + 1}.txt").exists():
        out.append(f"sprite{len(out) + 1}")
    out += [f"{name}{f}" for name, *_ in T.MON_KINDS for f in range(1, T.MON_FRAMES + 1)]
    out += list(T.PICK_ART) + [T.PLAYER_ART]
    assert len(out) == len(T.sprite_art())
    return out


def screen_names() -> dict[int, list[list[str | None]]]:
    """By cart bank, the image banks drawn by tables.py: each pixel's picture or part
    ([line][row]), None where nothing the game draws comes from."""
    lines, rows = T.IMAGE // T.LINE, T.LINE * 4
    blank = lambda: [[None] * rows for _ in range(lines)]

    icon = blank()
    for x in range(lines):
        for y in range(64):
            if x < 64:
                icon[x][y] = "icon"
            f = (x - T.GUN_LINE) // T.GUN_W
            if 0 <= f < 2 and y < T.GUN_H:
                icon[x][y] = "flash" if f == 1 and y < FLASH_ROWS else f"gun{f + 1}"
        if x < T.RAYS * T.RAY_W:
            for y in range(T.VIEW_H):
                icon[x][T.BG_ROW + y] = "ceiling" if y < T.HORIZON else "floor"

    hud = blank()
    def band(row: int, name: str, first: int = 0, last: int = T.SCREEN_W) -> None:
        for x in range(first, last):
            for y in range(row, row + T.HUD_H):
                hud[x][y] = name
    band(T.HUD_BAR_ROW, "hud-bar")
    band(T.HUD_MINI_ROW, "hud-map", 0, 16 * len(T.load_maps()))
    band(T.HUD_DIR_ROW, "hud-heading", 0, 8 * T.DIR_W)
    band(T.HUD_PROMPT_ROW, "hud-open", 0, T.PROMPT_W)
    band(T.HUD_PROMPT_ROW, "hud-round", T.PROMPT_W, 2 * T.PROMPT_W)
    band(T.HUD_PROMPT_ROW, "hud-locked", 2 * T.PROMPT_W, min(3 * T.PROMPT_W, lines))
    band(T.HUD_DOT_ROW, "hud-dot", 0, 1)
    band(T.HUD_HP_ROW, "hud-health", 0, 2 * T.HP_MAX)
    band(T.HUD_DIGIT_ROW, "hud-digits", 0, T.HUD_KEY_LINE)
    band(T.HUD_DIGIT_ROW, "hud-key", T.HUD_KEY_LINE, T.HUD_KEY_LINE + 16)
    band(T.HUD_DIGIT_ROW, "hud-bar", T.HUD_KEY_LINE + 16, T.SCREEN_W)
    band(T.HUD_EXIT_ROW, "hud-exit", 0, T.PROMPT_W)

    def screen(heads: list[tuple[int, int]], spare_heads: list[tuple[int, int]]) -> list:
        """A title or notice: brick bands, `heads` (first row, rows) in the head's colours,
        the rest text; its spare rows (BLOCK_ROW ..) text but for `spare_heads`."""
        img = blank()
        for x in range(T.SCREEN_W):
            for y in range(rows):
                brick = y < T.TEX_H or T.SCREEN_H - T.TEX_H <= y < T.SCREEN_H
                head = any(r <= y < r + n for r, n in heads + spare_heads)
                img[x][y] = "screen-brick" if brick else "screen-head" if head else "screen-text"
        return img

    title = screen([(T.TITLE_NAME_ROW, 15)], [])
    for x in range(T.TITLE_CURSOR_LINE, T.TITLE_CURSOR_LINE + T.TITLE_CURSOR_W):
        for y in range(T.TITLE_CURSOR_H):
            title[x][y] = "screen-head"
    for x in range(T.TITLE_WORD_LINE, lines):
        for y in range(12 * len(T.TITLE_WORDS)):
            title[x][y] = "screen-text"
    names = [(T.BLOCK_ROW + T.NAME_STEP * k, 15) for k in range(len(T.LEVELS))]
    complete = [(T.block(T.INTER_HEAD_ROW), 10)]
    first = T.title_bank()
    return {
        T.HUD_BANK: hud,
        T.ICON_BANK: icon,
        first: title,
        first + 2: screen([(22, 10)], names),         # NOTICE_INFO: the levels' names
        first + 4: screen([(22, 10)], complete),      # NOTICE_ERASE: the intermission
        first + 6: screen([(22, 10)], []),            # NOTICE_LINK: the card
    }


def file_offset(bank: int) -> int:
    """Where a cart bank (gcs's `.bank`, 8 KiB each from the cart's start) is in the file."""
    return bank * 0x2000


def make(cart: Path) -> str:
    ramps, arts, parts = read_spec()
    index = {name: i for i, name in enumerate(ramps, 1)}
    data = cart.read_bytes()

    out = ["gc-colour-pack 1", f"cart {zlib.crc32(data):08X} {len(data):X}", f"name {NAME}"]
    for name, (c0, c1, c2, c3) in ramps.items():
        # The pack's five colours go by LCD pen, darkest first: the cart's pens 3, 2, 1 and 0
        # are the LCD's 0, 1, 2 and 4 (LCDC's grey bits at 3, as both BIOSes leave them);
        # the LCD's pen 3 is not shown, so it repeats pen 1's.
        pens = " ".join(",".join(map(str, c)) for c in (c3, c2, c1, c1, c0))
        out.append(f"ramp {ramp_char(index[name])} {name} {pens}")

    # Each picture's and part's ramp by pen, as pack characters.
    pictures = sorted(set(T.texture_names() + sprite_names() + ["gun1", "gun2", "icon"]))
    chars = {}
    for pattern, pens in arts:
        names = fnmatch.filter(pictures, pattern)
        if not names:
            fail(f"art {pattern}: no such picture the game draws")
        for name in names:
            chars.setdefault(name, [ramp_char(index[r]) for r in pens])
    missing = sorted(set(pictures) - chars.keys())
    if missing:
        fail(f"no art line for {', '.join(missing)}")
    for name, pens in parts:
        if name not in PARTS:
            fail(f"part {name}: no such part (tools/colour.py's PARTS)")
        chars.setdefault(name, [ramp_char(index[r]) for r in pens])
    missing = sorted(PARTS.keys() - chars.keys())
    if missing:
        fail(f"no part line for {', '.join(missing)}")

    def emit(bank: int, line_chars) -> None:
        """A region a line of image bank `bank`, trimmed to its coloured pixels."""
        base = file_offset(bank)
        for x, row in enumerate(line_chars):
            text = "".join(row).rstrip(".")
            first = len(text) - len(text.lstrip("."))
            if first == len(text):
                continue
            start = x * STRIDE * 4 + first
            out.append(f"region cart {base + start // 4:06X}.{start % 4} {STRIDE} "
                       f"{len(text) - first} 1")
            out.append(text[first:])

    def pens_of(bank: int, x: int) -> list[int]:
        at = file_offset(bank) + x * STRIDE
        return [(b >> s) & 3 for b in data[at:at + STRIDE] for s in (6, 4, 2, 0)]

    # The walls' strips, by texel column (tables.tex_columns), TEX_W a set: each pixel takes
    # the ramp tables.art_colours gives its texel (the same in every texture the column is in).
    lines = T.IMAGE // T.LINE
    columns = [[ramp_char(index[r]) for r in ramps] for _, ramps in T.tex_columns()[0]]
    bank = T.tex_bank()
    for k in range(0, T.tex_sets() * T.TEX_W, T.TEX_W):
        for part in range(T.SET_BANKS):
            def line(x: int, part=part) -> list[str]:
                if k + x % (T.TEX_W * T.RAY_W) // T.RAY_W >= len(columns):
                    return []
                c = columns[k + x % (T.TEX_W * T.RAY_W) // T.RAY_W]
                return T.pair_pens(16 * part + x // 16 + 1, lambda h: T.strip(h, c))
            emit(bank, (line(x) for x in range(lines)))
            bank += 2
    # The sprites' strips: every pixel but pen 0 (see-through, and the lines' unused ends)
    # takes its picture's ramp for its pen; a sprite type is a set.
    assert T.SPR_W == T.TEX_W
    for name in sprite_names():
        for part in range(T.SET_BANKS):
            emit(bank, ([chars[name][p] if p else "." for p in pens_of(bank, x)]
                        for x in range(lines)))
            bank += 2
    assert bank == T.title_bank()

    # The image banks tables.py draws: each pixel its picture's or part's ramp for its pen;
    # the gun's pen 0 is see-through.
    for bank, grid in screen_names().items():
        def line(x: int) -> list[str]:
            pens = pens_of(bank, x)
            return ["." if n is None or (p == 0 and n.startswith(("gun", "flash")))
                    else chars[n][p] for n, p in zip(grid[x], pens)]
        emit(bank, (line(x) for x in range(T.IMAGE // T.LINE)))
    return "\n".join(out) + "\n"


def run_view(view, cart: Path, pack: Path, out: Path, flag: str) -> subprocess.CompletedProcess:
    """Run a view of VIEWS on `cart` with `pack`, writing `out` with gc-cli's `flag`."""
    _, _, frames, args = view
    return subprocess.run([GC_CLI, "run", "--cart", cart, "--roms", EMULATOR / "demo",
                           "--frames", str(frames), *args, "--colour-pack", pack, flag, out],
                          capture_output=True, text=True)


def views(game_cart: Path, tmp: Path, names_only: bool):
    """Each view of VIEWS (those with a screenshot name, if names_only) with its cart and
    that cart's pack, built as needed. Yields (view, cart, pack) or an error string."""
    built = {}
    for view in VIEWS:
        if names_only and view[0] is None:
            continue
        source = source_path(view[1]).resolve()
        if source not in built:
            cart = game_cart
            if source != GAME_SOURCE.resolve():
                cart, err = build(source)
                if err:
                    yield err
                    return
            pack = tmp / f"{source.stem}.gcpack"
            pack.write_text(make(cart), newline="\n")
            built[source] = (cart, pack)
        yield (view, *built[source])


def screenshots(game_cart: Path) -> int:
    """Write the views with a screenshot name, each its last frame in colour, SHOT_SCALE
    times its size."""
    from PIL import Image
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for got in views(game_cart, Path(tmp), True):
            if isinstance(got, str):
                print(got)
                return 1
            view, cart, pack = got
            shot = Path(tmp) / f"{view[0]}.png"
            r = run_view(view, cart, pack, shot, "--screenshot")
            if r.returncode != 0 or not shot.exists():
                print(f"{view[0]}: {(r.stderr or r.stdout).strip()[:200]}")
                return 1
            im = Image.open(shot).convert("RGB")
            im.resize((im.width * SHOT_SCALE, im.height * SHOT_SCALE), Image.NEAREST) \
              .save(SHOT_DIR / f"{view[0]}.png", optimize=True)
            print(f"wrote {(SHOT_DIR / f'{view[0]}.png').relative_to(ROOT).as_posix()}")
    return 0


def coverage(game_cart: Path) -> list[str]:
    """The views not wholly coloured, each with what drew most of the rest."""
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        for k, got in enumerate(views(game_cart, Path(tmp), False)):
            if isinstance(got, str):
                return [got]
            (name, src, frames, _), cart, pack = got
            r = run_view(got[0], cart, pack, Path(tmp) / f"tags{k}.png", "--tags")
            m = re.search(r"colour coverage: ([\d.]+)% coloured", r.stdout)
            origins = [l.strip() for l in r.stdout.splitlines()
                       if re.match(r"^\s+\d+\s+(cart|kernel|internal|unknown)", l)][:4]
            what = f"{src} frame {frames}" + (f" ({name})" if name else "")
            if not m:
                bad.append(f"{what}: no coverage from gc-cli: "
                           f"{(r.stderr or r.stdout).strip()[:200]}")
            elif float(m[1]) < 100.0:
                bad.append(f"{what}: {m[1]}% coloured; the rest most drawn by: "
                           + "; ".join(origins))
    return bad


def main() -> int:
    args = sys.argv[1:]
    tools_ok()
    if "--cart" in args:
        cart = Path(args[args.index("--cart") + 1])
        out = Path(args[args.index("-o") + 1]) if "-o" in args else cart.with_suffix(".gcpack")
    else:
        cart, err = build(GAME_SOURCE)
        if err:
            print(err)
            return 1
        out = PACK
    if "--screenshots" in args:
        return screenshots(cart)
    if "--check" in args:
        problems = coverage(cart)
        for p in problems:
            print(f"FAIL colour: {p}")
        return 1 if problems else 0
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(make(cart), newline="\n")
    print(f"wrote {out.relative_to(ROOT).as_posix() if out.is_relative_to(ROOT) else out}: "
          f"{out.stat().st_size // 1024} KiB, for the cart {zlib.crc32(cart.read_bytes()):08X}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
