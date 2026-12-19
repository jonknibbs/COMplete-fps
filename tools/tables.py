"""Generate src/tables.s (the ray caster's constants, lookup tables, maps and menu icon) and
the textured wall strips (out/strips/*.bin, placed by out/strips.s).

    python tools/tables.py            # write src/tables.s and the strips
    python tools/tables.py --check    # exit 1 if src/tables.s differs from what this makes

Every number the cart and tools/model.py share is made here, once. tools/model.py imports
this module, so the model and the cart read the same tables.

- Maps are 16x16 text files in maps/ ('#' is wall type 1, 1-9 a wall of that type, '.'
  empty); each becomes the label map_<name>. Every type used needs a texture.
- Textures are art/wall<type>.txt: 16 rows of 8 characters, '.' '-' '+' '#' for pens
  0-3, as the wall's light side (x sides) shows it; the dark side (y sides) is each pen one
  darker. Pen 0 is the ceiling's and pen 1 the floor's, so walls mostly use pens 1-3.
- The menu icon is art/icon.txt: 64x64 characters, the same pens.

The strips are 128 KiB a texture side, far too much for assembly text, so they are binary
files under out/ (not committed), made again whenever this script or the art changes;
tools/common.py's `build` does that before it assembles. gcs finds .incbin files from the
entry file's folder, which differs between src/main.s and the test carts, so out/strips.s
names them by absolute path, and each entry file includes out/strips.s by its own path.
"""

import hashlib
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TABLES = ROOT / "src" / "tables.s"
MAPS = ROOT / "maps"
ART = ROOT / "art"
ICON = ART / "icon.txt"
STRIPS_DIR = ROOT / "out" / "strips"
STRIPS_S = ROOT / "out" / "strips.s"

# ---- the view
RAYS = 100                  # rays a frame, one per RAY_W screen columns
RAY_W = 2                   # screen columns a ray covers
FOV = 60                    # degrees, across the 200 columns
HORIZON = 80                # the row walls are centred on
MAX_HALF = 80               # the tallest half-wall the screen shows: the whole column
MAX_H = 127                 # the tallest half-height cast and drawn (a strip shows its middle)
ANGLES = 2048               # ray angle units in a turn (the player's 256 units, times 8)
D = (RAYS / 2) / math.tan(math.radians(FOV / 2))   # projection distance, in rays
HALF_SCALE = 0.5 * D * RAY_W  # a wall's half-height in pixels at 1 cell's distance

# ---- the player (8.8 fixed point, cells)
WALK = 12                   # distance a tick, in 1/256 cells (2.8 cells a second)
TURN = 2                    # angle a tick, in 1/256 turns (169 degrees a second)
RADIUS = 0x40               # how close the player comes to a wall, 1/256 cells

# ---- table limits
SEC_CAP = 0x7FFF            # |sec| in 8.8, capped: 128 cells, more than any map distance

# ---- textures
TEX_W = 8                   # texel columns across a wall face
TEX_H = 16                  # texel rows up it

# ---- the cart: banks
TABLE_BANK = 0x21           # mapped at MMU3 (6000-7FFF) for the CPU
ICON_BANK = 0x24            # an image bank of its own: the menu icon at lines 0-63
LINE = 64                   # bytes in an image bank line (256 pixels)
IMAGE = 0x4000              # bytes in an image bank
TEX_BANK = 0x26             # the first strips' image bank (cart banks $26-$27)
SET_BANKS = (MAX_H + 1) // 16   # image banks a texture side takes: 16 heights each


def rnd(x: float) -> int:
    return math.floor(x + 0.5)


def sec_table() -> list[int]:
    """|sec| of r * 2pi/2048 for r = 0..512, in 8.8, capped. |csc r| is sec[512 - r]."""
    out = []
    for r in range(513):
        c = math.cos(r * 2 * math.pi / ANGLES)
        out.append(SEC_CAP if c <= 256 / SEC_CAP else min(SEC_CAP, rnd(256 / c)))
    return out


def sin_table() -> list[int]:
    """|sin| of r * 2pi/2048 for r = 0..512, in 0.8 (capped at 255); |cos r| = sin[512 - r]."""
    return [min(255, rnd(math.sin(r * 2 * math.pi / ANGLES) * 256)) for r in range(513)]


def ray_ofs() -> list[int]:
    """Each ray's angle from the view's centre, in 2048ths of a turn (signed)."""
    return [rnd(math.atan((i + 0.5 - RAYS / 2) / D) * ANGLES / (2 * math.pi)) for i in range(RAYS)]


def ray_k() -> list[int]:
    """The fisheye fix: a ray's distance d along it is d * cos(ray_ofs) from the view
    plane: perp = d - d * k / 256, with k = (1 - cos(ray_ofs)) * 256."""
    return [rnd((1 - math.cos(o * 2 * math.pi / ANGLES)) * 256) for o in ray_ofs()]


def move_cos() -> list[int]:
    """cos(a) * WALK for the player's 256 angles: x's step a tick (y's is a - 64)."""
    return [rnd(math.cos(a * 2 * math.pi / 256) * WALK) for a in range(256)]


def half_height(perp: float) -> int:
    """The half-height in pixels of a wall perp from the view plane (8.8 units)."""
    return max(1, min(MAX_H, rnd(HALF_SCALE * 256 / perp)))


# Half-heights by distance, in four ranges, each indexed by the bits of perp that matter
# there: under 1 cell in 1/256ths, [1, 4) cells in 1/64ths, [4, 16) in 1/16ths, [16, 64)
# in 1/4ths. Beyond 64 cells a wall is 1 pixel.
def hh_close() -> list[int]:
    return [half_height(j + 0.5) for j in range(256)]


def hh_near() -> list[int]:
    return [half_height(0x100 + 4 * j + 2) for j in range(192)]


def hh_far() -> list[int]:
    return [half_height(16 * j + 8) for j in range(64, 256)]


def hh_far2() -> list[int]:
    return [half_height(64 * j + 32) for j in range(64, 256)]


def hh_of(perp: int) -> int:
    """What the cart's lookup gives for perp (8.8): the model's copy of `hh_lookup`."""
    hi, lo = perp >> 8, perp & 0xFF
    if hi == 0:
        return hh_close()[lo]
    if hi < 4:
        return hh_near()[((hi - 1) << 6) | (lo >> 2)]
    if hi < 16:
        return hh_far()[((hi << 4) | (lo >> 4)) - 64]
    if hi < 64:
        return hh_far2()[((hi << 2) | (lo >> 6)) - 64]
    return 1


PENS = {".": 0, "-": 1, "+": 2, "#": 3}


def read_art(path: Path, w: int, h: int) -> list[list[int]]:
    """A picture drawn in characters (lines starting ';' are comments): rows of pens."""
    rows = [ln.rstrip("\n") for ln in path.read_text().splitlines() if not ln.startswith(";")]
    if len(rows) != h or any(len(r) != w for r in rows) or any(c not in PENS for r in rows for c in r):
        sys.exit(f"{path.name}: want {h} rows of {w} of . - + #")
    return [[PENS[c] for c in r] for r in rows]


def textures() -> list[list[list[int]]]:
    """art/wall1.txt, wall2.txt ...: by wall type, from 1, until one is missing."""
    out = []
    while (ART / f"wall{len(out) + 1}.txt").exists():
        out.append(read_art(ART / f"wall{len(out) + 1}.txt", TEX_W, TEX_H))
    if not out:
        sys.exit("no textures: art/wall1.txt is the first")
    return out


def load_maps() -> dict[str, list[int]]:
    """Every maps/*.txt: 16 rows of 16 cells, row-major (index y * 16 + x)."""
    types = len(textures())
    maps = {}
    for path in sorted(MAPS.glob("*.txt")):
        rows = [ln.rstrip("\n") for ln in path.read_text().splitlines()
                if ln.strip() and not ln.startswith(";")]
        if len(rows) != 16 or any(len(r) != 16 for r in rows):
            sys.exit(f"{path.name}: want 16 rows of 16 cells")
        cells = []
        for y, row in enumerate(rows):
            for x, ch in enumerate(row):
                if ch == ".":
                    v = 0
                elif ch == "#":
                    v = 1
                elif ch.isdigit() and ch != "0":
                    v = int(ch)
                else:
                    sys.exit(f"{path.name}:{y + 1}: bad cell {ch!r}")
                if v == 0 and (x in (0, 15) or y in (0, 15)):
                    sys.exit(f"{path.name}:{y + 1}: the border must be wall (the rays stop there)")
                if v > types:
                    sys.exit(f"{path.name}:{y + 1}: wall type {v} has no art/wall{v}.txt")
                cells.append(v)
        maps[path.stem] = cells
    if not maps:
        sys.exit("no maps in maps/")
    return maps


def pack(pens: list[int]) -> bytes:
    """Pens, top first, into image bank bytes: 4 pixels a byte, the top one in bits 7-6."""
    return bytes((pens[i] << 6) | (pens[i + 1] << 4) | (pens[i + 2] << 2) | pens[i + 3]
                 for i in range(0, len(pens), 4))


def strip(h: int, column: list[int]) -> bytes:
    """One image bank line: rows 0-159 of a screen column with a wall of half-height h
    (rows 80-h to 80+h, past the screen's edges when h > 80) showing the texel column
    `column` (TEX_H pens, top first); ceiling pen 0 above, floor pen 1 below."""
    pens = []
    for y in range(LINE * 4):
        if y >= 2 * HORIZON:
            pens.append(0)
        elif y < HORIZON - h:
            pens.append(0)
        elif y < HORIZON + h:
            pens.append(column[math.floor((y - (HORIZON - h) + 0.5) * TEX_H / (2 * h))])
        else:
            pens.append(1)
    return pack(pens)


def strip_bank(tex: list[list[int]], dark: bool, part: int) -> bytes:
    """Image bank `part` (0-7) of a texture side: heights 16 * part .. + 15, each 16
    lines: texel column u at lines 2u and 2u+1 (the ray's two screen columns)."""
    out = bytearray()
    for h in range(16 * part, 16 * part + 16):
        for u in range(TEX_W):
            column = [min(3, tex[v][u] + dark) for v in range(TEX_H)]
            line = strip(h, column)
            out += line * RAY_W
    assert len(out) == IMAGE
    return bytes(out)


def strip_banks() -> list[tuple[int, bytes]]:
    """(cart bank, 16 KiB) for every strips' image bank: by type, then side, then part."""
    out = []
    bank = TEX_BANK
    for tex in textures():
        for dark in (False, True):
            for part in range(SET_BANKS):
                out.append((bank, strip_bank(tex, dark, part)))
                bank += 2
    return out


def last_bank() -> int:
    return TEX_BANK + len(textures()) * 2 * SET_BANKS * 2 - 1


def chip() -> str:
    """The smallest cart that holds every bank ($20 up)."""
    banks = last_bank() - 0x20 + 1
    for name, size in (("256K", 32), ("512K", 64), ("1M", 128), ("2M", 224)):
        if banks <= size:
            return name
    sys.exit("the strips outgrow a 2M cart")


def rows(values, per_line: int, directive: str, fmt) -> list[str]:
    return [f"        {directive} " + ", ".join(fmt(v) for v in values[i:i + per_line])
            for i in range(0, len(values), per_line)]


def byte(v: int) -> str:
    return f"${v & 0xFF:02X}"


def word(v: int) -> str:
    return f"${v & 0xFFFF:04X}"


def generate() -> str:
    types = len(textures())
    out = [
        ";; Generated by tools/tables.py. Do not edit: change the script, then run",
        ";; `python tools/tables.py`. tools/model.py reads the same numbers.",
        "",
        ";; ---- constants",
        f"RAYS = {RAYS}                      ; rays a frame",
        f"RAY_W = {RAY_W}                      ; screen columns a ray covers",
        f"HORIZON = {HORIZON}                   ; the row walls are centred on",
        f"MAX_HALF = {MAX_HALF}                  ; the tallest half-wall the screen shows",
        f"WALK = {WALK}                      ; walking speed, 1/256 cells a tick",
        f"TURN = {TURN}                       ; turning speed, 1/256 turns a tick",
        f"RADIUS = ${RADIUS:02X}                   ; the player's distance from walls, 1/256 cells",
        f"TEX_W = {TEX_W}                      ; texel columns across a wall",
        f"TEXTURES = {types}                   ; wall types (art/wall1.txt ...)",
        f"TEX_IMAGE = ${TEX_BANK // 2:02X}                ; DMBR of the first strips: type 1's light side;",
        f"SET_BANKS = {SET_BANKS}                  ;   each side takes SET_BANKS image banks, 16 heights each",
        f"ICON_BANK = ${ICON_BANK:02X}               ; the menu icon (art/icon.txt): its cart bank",
        "",
        f"        .chip {chip()}               ; banks $20-${last_bank():02X}",
        "",
        f"        .bank ${TABLE_BANK:02X}               ; mapped at MMU3 by `start`",
        "        .org $6000",
        "tables_start:",
        "",
        ";; |sec r| in 8.8 for r = 0..512 (2048ths of a turn), capped; |csc r| = sec_table[512 - r]",
        "sec_table:",
        *rows(sec_table(), 8, ".dw", word),
        "",
        ";; |sin r| in 0.8 for r = 0..512, in the low byte of a word (indexed like sec_table);",
        ";; |cos r| = sin_table[512 - r]",
        "sin_table:",
        *rows(sin_table(), 8, ".dw", word),
        "",
        ";; each ray's angle from the centre of the view, 2048ths of a turn (signed): high bytes,",
        ";; then low bytes",
        "ray_ofs_hi:",
        *rows([o >> 8 for o in ray_ofs()], 20, ".db", byte),
        "ray_ofs_lo:",
        *rows(ray_ofs(), 20, ".db", byte),
        "",
        ";; the fisheye fix by ray: perp = d - d * k / 256",
        "ray_k:",
        *rows(ray_k(), 20, ".db", byte),
        "",
        ";; cos(a) * WALK by the player's angle (signed bytes); sin(a) is move_cos[a - 64]",
        "move_cos:",
        *rows(move_cos(), 16, ".db", byte),
        "",
        ";; wall half-heights by perpendicular distance (see hh_lookup in src/cast.s)",
        "hh_close:                       ; perp $00-$FF, by perp",
        *rows(hh_close(), 16, ".db", byte),
        "hh_near:                        ; perp $100-$3FF, by (perp - $100) / 4",
        *rows(hh_near(), 16, ".db", byte),
        "hh_far:                         ; perp $400-$FFF, by perp / 16 - 64",
        *rows(hh_far(), 16, ".db", byte),
        "hh_far2:                        ; perp $1000-$3FFF, by perp / 64 - 64",
        *rows(hh_far2(), 16, ".db", byte),
        "",
    ]
    for name, cells in load_maps().items():
        out += [f";; maps/{name}.txt: 16x16, row-major (y * 16 + x); 0 is empty, 1-9 a wall type",
                f"map_{name}:", *rows(cells, 16, ".db", byte), ""]
    out += [
        "tables_end:",
        "        .if tables_end > $8000",
        '        .error "the tables outgrow bank $21"',
        "        .endif",
        "",
        ";; ---- the menu icon (art/icon.txt): an image bank's lines 0-63, one per picture column.",
        ";; The textured wall strips follow from bank $26: out/strips.s, included by each entry file.",
        f"        .bank ${ICON_BANK:02X}",
        "        .org $6000",
        "icon:",
    ]
    icon = read_art(ICON, 64, 64)
    for x in range(64):
        line = pack([icon[y][x] for y in range(64)] + [0] * (LINE * 4 - 64))
        out += rows(list(line), 16, ".db", byte)
    out += [""]
    return "\n".join(out)


def strips_stamp() -> str:
    """What the strips are made from: this script and the textures."""
    h = hashlib.sha256(Path(__file__).read_bytes())
    for path in sorted(ART.glob("wall*.txt")):
        h.update(path.name.encode() + path.read_bytes())
    return h.hexdigest()


def ensure_strips() -> None:
    """Write out/strips/*.bin and out/strips.s unless they are already what this makes."""
    stamp = STRIPS_DIR / "stamp"
    want = strips_stamp()
    if STRIPS_S.exists() and stamp.exists() and stamp.read_text() == want:
        return
    STRIPS_DIR.mkdir(parents=True, exist_ok=True)
    for old in STRIPS_DIR.glob("*.bin"):
        old.unlink()
    lines = [
        ";; Generated by tools/tables.py: the textured wall strips, one image bank a file, by",
        ";; absolute path (gcs reads .incbin files from the entry file's folder). Wall type t",
        ";; (1 up), side s (0 light, 1 dark), half-height h: image bank",
        ";; TEX_IMAGE + ((t - 1) * 2 + s) * SET_BANKS + h / 16, lines (h % 16) * 16 + 2u, + 1.",
    ]
    for bank, data in strip_banks():
        path = STRIPS_DIR / f"{bank:02X}.bin"
        path.write_bytes(data)
        lines += [f"        .bank ${bank:02X}", "        .org $6000",
                  f'        .incbin "{path.as_posix()}"']
    STRIPS_S.write_text("\n".join(lines) + "\n")
    stamp.write_text(want)


def main() -> int:
    text = generate()
    if "--check" in sys.argv:
        if not TABLES.exists() or TABLES.read_text() != text:
            print("STALE src/tables.s: run python tools/tables.py")
            return 1
        return 0
    TABLES.write_text(text)
    ensure_strips()
    return 0


if __name__ == "__main__":
    sys.exit(main())
