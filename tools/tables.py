"""Generate src/tables.s: the ray caster's constants, lookup tables, maps and wall strips.

    python tools/tables.py            # write src/tables.s
    python tools/tables.py --check    # exit 1 if src/tables.s differs from what this makes

Every number the cart and tools/model.py share is made here, once. tools/model.py imports
this module, so the model and the cart read the same tables. Maps are 16x16 text files in
maps/ ('#' or 1-9 a wall, '.' empty); each becomes the label map_<name>. The menu icon,
art/icon.txt (64x64 characters, '.' '-' '+' '#' for pens 0-3), goes in the strips' image
bank after the strips.
"""

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TABLES = ROOT / "src" / "tables.s"
MAPS = ROOT / "maps"
ICON = ROOT / "art" / "icon.txt"

# ---- the view
RAYS = 100                  # rays a frame, one per RAY_W screen columns
RAY_W = 2                   # screen columns a ray covers
FOV = 60                    # degrees, across the 200 columns
HORIZON = 80                # the row walls are centred on
MAX_HALF = 80               # the tallest half-wall: the whole column
ANGLES = 2048               # ray angle units in a turn (the player's 256 units, times 8)
D = (RAYS / 2) / math.tan(math.radians(FOV / 2))   # projection distance, in rays
HALF_SCALE = 0.5 * D * RAY_W  # a wall's half-height in pixels at 1 cell's distance

# ---- the player (8.8 fixed point, cells)
WALK = 12                   # distance a tick, in 1/256 cells (2.8 cells a second)
TURN = 2                    # angle a tick, in 1/256 turns (169 degrees a second)
RADIUS = 0x40               # how close the player comes to a wall, 1/256 cells

# ---- table limits
SEC_CAP = 0x7FFF            # |sec| in 8.8, capped: 128 cells, more than any map distance

# ---- the cart: banks
TABLE_BANK = 0x21           # mapped at MMU3 (6000-7FFF) for the CPU
STRIP_BANK = 0x24           # the strips' image bank: cart banks $24-$25, DMBR $12
LINE = 64                   # bytes in an image bank line (256 pixels)
ICON_X = 192                # the icon's first line in the strips' bank (lines 192-255)
ICON_Y = 0                  # and its first pixel along them


def rnd(x: float) -> int:
    return math.floor(x + 0.5)


def sec_table() -> list[int]:
    """|sec| of r * 2pi/2048 for r = 0..512, in 8.8, capped. |csc r| is sec[512 - r]."""
    out = []
    for r in range(513):
        c = math.cos(r * 2 * math.pi / ANGLES)
        out.append(SEC_CAP if c <= 256 / SEC_CAP else min(SEC_CAP, rnd(256 / c)))
    return out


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


def half_height(perp: int) -> int:
    """The half-height in pixels of a wall perp from the view plane (8.8 units)."""
    return max(1, min(MAX_HALF, rnd(HALF_SCALE * 256 / perp)))


# Half-heights by distance, in three ranges, each indexed by the bits of perp that matter
# there: [1, 4) cells in 1/64ths, [4, 16) in 1/16ths, [16, 64) in 1/4ths. Under 1 cell a
# wall fills the column (HALF_SCALE > MAX_HALF); from 64 cells it is 1 pixel.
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
        return MAX_HALF
    if hi < 4:
        return hh_near()[((hi - 1) << 6) | (lo >> 2)]
    if hi < 16:
        return hh_far()[((hi << 4) | (lo >> 4)) - 64]
    if hi < 64:
        return hh_far2()[((hi << 2) | (lo >> 6)) - 64]
    return 1


def load_maps() -> dict[str, list[int]]:
    """Every maps/*.txt: 16 rows of 16 cells, row-major (index y * 16 + x)."""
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
                cells.append(v)
        maps[path.stem] = cells
    if not maps:
        sys.exit("no maps in maps/")
    return maps


def strip(h: int) -> bytes:
    """One image bank line: rows 0-159 of a column with a wall of half-height h, pens:
    ceiling 0, wall 2 (DMPL makes it 3 for the dark side), floor 1."""
    pens = []
    for y in range(LINE * 4):
        if y < HORIZON - h:
            pens.append(0)
        elif y < HORIZON + h:
            pens.append(2)
        elif y < 2 * HORIZON:
            pens.append(1)
        else:
            pens.append(0)
    return pack(pens)


def pack(pens: list[int]) -> bytes:
    """Pens, top first, into image bank bytes: 4 pixels a byte, the top one in bits 7-6."""
    return bytes((pens[i] << 6) | (pens[i + 1] << 4) | (pens[i + 2] << 2) | pens[i + 3]
                 for i in range(0, len(pens), 4))


def icon_lines() -> list[bytes]:
    """art/icon.txt as 64 image bank lines (one per picture column), the picture at ICON_Y."""
    rows = [ln.rstrip("\n") for ln in ICON.read_text().splitlines() if not ln.startswith(";")]
    pen = {".": 0, "-": 1, "+": 2, "#": 3}
    if len(rows) != 64 or any(len(r) != 64 for r in rows) or any(c not in pen for r in rows for c in r):
        sys.exit(f"{ICON.name}: want 64 rows of 64 of . - + #")
    out = []
    for x in range(64):
        column = [0] * ICON_Y + [pen[rows[y][x]] for y in range(64)]
        out.append(pack(column + [0] * (LINE * 4 - len(column))))
    return out


def rows(values, per_line: int, directive: str, fmt) -> list[str]:
    return [f"        {directive} " + ", ".join(fmt(v) for v in values[i:i + per_line])
            for i in range(0, len(values), per_line)]


def byte(v: int) -> str:
    return f"${v & 0xFF:02X}"


def word(v: int) -> str:
    return f"${v & 0xFFFF:04X}"


def generate() -> str:
    out = [
        ";; Generated by tools/tables.py. Do not edit: change the script, then run",
        ";; `python tools/tables.py`. tools/model.py reads the same numbers.",
        "",
        ";; ---- constants",
        f"RAYS = {RAYS}                      ; rays a frame",
        f"RAY_W = {RAY_W}                      ; screen columns a ray covers",
        f"HORIZON = {HORIZON}                   ; the row walls are centred on",
        f"MAX_HALF = {MAX_HALF}                  ; the tallest half-wall",
        f"WALK = {WALK}                      ; walking speed, 1/256 cells a tick",
        f"TURN = {TURN}                       ; turning speed, 1/256 turns a tick",
        f"RADIUS = ${RADIUS:02X}                   ; the player's distance from walls, 1/256 cells",
        f"STRIP_BANK = ${STRIP_BANK // 2:02X}               ; DMBR of the strips (cart banks "
        f"${STRIP_BANK:02X}-${STRIP_BANK + 1:02X})",
        f"ICON_BANK = ${STRIP_BANK:02X}               ; the menu icon (art/icon.txt): its cart bank,",
        f"ICON_X = {ICON_X}                   ;   first line and first pixel along them",
        f"ICON_Y = {ICON_Y}",
        "",
        f"        .bank ${TABLE_BANK:02X}               ; mapped at MMU3 by `start`",
        "        .org $6000",
        "tables_start:",
        "",
        ";; |sec r| in 8.8 for r = 0..512 (2048ths of a turn), capped; |csc r| = sec_table[512 - r]",
        "sec_table:",
        *rows(sec_table(), 8, ".dw", word),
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
        "hh_near:                        ; perp $100-$3FF, by (perp - $100) / 4",
        *rows(hh_near(), 16, ".db", byte),
        "hh_far:                         ; perp $400-$FFF, by perp / 16 - 64",
        *rows(hh_far(), 16, ".db", byte),
        "hh_far2:                        ; perp $1000-$3FFF, by perp / 64 - 64",
        *rows(hh_far2(), 16, ".db", byte),
        "",
    ]
    for name, cells in load_maps().items():
        out += [f";; maps/{name}.txt: 16x16, row-major (y * 16 + x); 0 is empty",
                f"map_{name}:", *rows(cells, 16, ".db", byte), ""]
    out += [
        "tables_end:",
        "        .if tables_end > $8000",
        '        .error "the tables outgrow bank $21"',
        "        .endif",
        "",
        ";; ---- the wall strips: an image bank for the DMA (never mapped for the CPU).",
        f";; Lines 2h and 2h+1 are a column with a wall of half-height h (0-{MAX_HALF}), rows 0-159:",
        ";; ceiling pen 0, wall pen 2, floor pen 1. A line is 64 bytes, 4 pixels a byte, top first.",
        f"        .bank ${STRIP_BANK:02X}",
        "        .org $6000",
        "strips:",
    ]
    for h in range(MAX_HALF + 1):
        line = strip(h)
        for _ in range(RAY_W):
            out += rows(list(line), 16, ".db", byte)
    out += [
        "strips_end:",
        f"        .if strips_end - strips > {ICON_X} * {LINE}",
        '        .error "the strips run into the icon"',
        "        .endif",
        f"        .ds strips + {ICON_X} * {LINE} - strips_end, 0",
        "",
        ";; ---- the menu icon (art/icon.txt), one line per picture column",
        "icon:",
    ]
    for line in icon_lines():
        out += rows(list(line), 16, ".db", byte)
    out += [""]
    return "\n".join(out)


def main() -> int:
    text = generate()
    if "--check" in sys.argv:
        if not TABLES.exists() or TABLES.read_text() != text:
            print("STALE src/tables.s: run python tools/tables.py")
            return 1
        return 0
    TABLES.write_text(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
