"""Generate src/tables.s (the ray caster's constants, lookup tables, maps and menu icon) and
the textured wall strips (out/strips/*.bin, placed by out/strips.s).

    python tools/tables.py            # write src/tables.s and the strips
    python tools/tables.py --check    # exit 1 if src/tables.s differs from what this makes

Every number the cart and tools/model.py share is made here, once. tools/model.py imports
this module, so the model and the cart read the same tables.

- Maps are 16x16 text files in maps/ ('#' is wall type 1, 1-9 a wall of that type, '.'
  empty, a-i a sprite of type 1-9 standing at the cell's centre); each becomes the label
  map_<name>: the cells the rays see (256 bytes: sprites' cells are empty), then the cells
  walking sees (256: sprites' cells are solid), then the sprites (a count, then x and y
  cells and type for each; 32 bytes), then the doors (a count, then each one's cell, y *
  16 + x). Every wall type used needs a texture, every sprite type art.
- 'D' is a door: a cell whose faces show art/door.txt, slid open from the cart's `doors`.
  The rays and walking see it as $80 + its number (0-7, in reading order).
- Sprites are art/sprite<type>.txt: 16 rows of 8 characters as the walls, '.' (pen 0)
  see-through. A sprite is one cell wide and tall, like a wall.
- 'M' is a monster: a sprite (empty to the rays and to walking: it moves) whose frames,
  art/monster1-4.txt, are the sprite types after the sprite<n>.txt ones (MON_TYPE ..).
- '+' is a health pack, '*' a box of rounds and 'K' a key: pickups, sprites (walked over)
  of types PICK_TYPE .. after the monster's (art/health.txt, ammo.txt, key.txt), whose
  strips stop at PICK_H to fit the cart (spr_base: each type's first image bank).
- 'L' is a locked door: a door (as 'D') whose bit is set in the map's byte MAP_LOCKS.
- The HUD's image is at cart banks $22-$23, but for one byte (SECURITY_GAP): gcs writes the
  BIOS's security check byte there.
- Textures are art/wall<type>.txt, and the door's art/door.txt (its type: DOOR_TYPE, after
  the walls'): 16 rows of 8 characters, '.' '-' '+' '#' for pens
  0-3, as the wall's light side (x sides) shows it; the dark side (y sides) is each pen one
  darker. The door has only its light side's strips: the DMA's pen map darkens them as
  they copy (PEN_DARK), which costs a copy more a column, but the door is seldom in view. Pen 0 is the ceiling's and pen 1 the floor's, so walls mostly use pens 1-3.
- The music is music/theme.txt: `tempo N` (ticks an eighth), then notes (A4, G#4, R for a
  rest) each with its length in eighths; it becomes `music` and channel 1's `music_wave`.
- The menu icon is art/icon.txt: 64x64 characters, the same pens.
- The HUD's image (hud_image: its bar, minimaps, headings and prompt) is drawn from the
  maps and art/font.txt (5x5 glyphs), into an image bank after the sprites'.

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
STRIP_HORIZON = 80          # the row the strips centre walls on (of 160)
VIEW_H = 144                # screen rows the view takes: the HUD has the 16 below
HORIZON = VIEW_H // 2       # the screen row walls are centred on
ROW_SHIFT = STRIP_HORIZON - HORIZON   # strip row - screen row
MAX_HALF = HORIZON          # the tallest half-wall the view shows: the whole column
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

# ---- sprites
SPR_W = 8                   # sprite art: texel columns
SPR_H = 16                  #   and rows
MAX_SPRITES = 8             # in a map
MIN_DEPTH = 0x40            # nearer than this (8.8 cells), a sprite isn't drawn
SCALE_CAP = 0x7FFF          # rays a cell at a distance (8.8), capped like half-heights

# ---- monsters: 'M' in a map, a sprite that walks at the player once it has seen them
MON_FRAMES = 4              # art/monster1.txt ...: walking (2), attacking, dead
MON_STEP = 6                # how far it walks a tick on each axis, 1/256 cells (half WALK)
MON_REACH = 0xC0            # it and the player (or another monster) stay this far apart on
                            #   one axis or the other, 1/256 cells
MON_RANGE = 0xD0            # it attacks the player nearer than this on both axes
MON_HP = 3                  # shots it takes
MON_WINDUP = 20             # ticks from coming in range to its first blow
MON_RATE = 45               # ticks between blows
MON_SHOW = 8                # ticks it shows its attacking frame after a blow
MON_DAMAGE = 6              # a blow's damage (not a factor of HP_MAX: the last blow takes more than is left)
HP_MAX = 40                 # the player's health (the HUD's bar is as many pixels wide)

# ---- pickups: '+' a health pack, '*' a box of ammunition, taken by walking over them
PICK_ART = ("health", "ammo", "key")    # art/<name>.txt: sprite types after the monster's
PICK_SETS = 6               # their strips' image banks: half-heights 0-95 (the cart's last
PICK_H = 16 * PICK_SETS - 1 #   banks); nearer, one is drawn at 95 (it lies on the floor, so
                            #   it is mostly below the view by then)
PICK_REACH = 0xA0           # taken within this of the player on both axes, 1/256 cells
HEAL = 15                   # a health pack's health, up to HP_MAX (taken only when hurt)
AMMO_BOX = 8                # a box's rounds, up to AMMO_MAX (taken only when not full)
AMMO_MAX = 99

# ---- the HUD: a bar of HUD_H rows under the view, drawn from one image bank (hud_image)
HUD_H = 16
HUD_PEN = 3                 # the bar's pen; its text is pen 0
MINI_X = 4                  # screen column of the minimap (1 pixel a cell, 16x16)
DIR_X = 28                  # the heading (N, NE, E ...): DIR_W columns
DIR_W = 24
PROMPT_X = 124              # "A:OPEN", facing a shut door: PROMPT_W columns
PROMPT_W = 72
MINI_PENS = {"empty": 1, "wall": 3, "thing": 2}   # minimap pens: walls are the bar's
# its image bank: rows (pixels in a line) by part; lines are screen columns
HUD_BAR_ROW = 0             # lines 0-199: the bar
HUD_MINI_ROW = 16           # map k's minimap at lines 16k..16k+15
HUD_DIR_ROW = 32            # heading d (0 east, 1 south-east ... 7 north-east) at lines DIR_W * d ..
HUD_PROMPT_ROW = 48         # the prompt at lines 0 .., the ammunition's place (the bar and its
                            #   icon) at lines PROMPT_W ..: the prompt covers the count (and
                            #   the key); "LOCKED" at lines 2 * PROMPT_W ..
HUD_DOT_ROW = 64            # line 0: the player's dot, pen 0
HUD_HP_ROW = 80             # the health bar: lines 0..HP_MAX-1 full, HP_MAX..2*HP_MAX-1 empty
HP_LABEL_X = 54             # "HP" on the bar (24 columns), then the health bar
HP_X = 80
HP_ROWS = (4, 12)           # the bar's rows in the HUD
HP_PENS = (0, 2)            # its full part's pen and its empty part's
HUD_DIGIT_ROW = 96          # digits 0-9 at lines 12d .. 12d+11, then a blank (line 120 ..)
AMMO_X = PROMPT_X + 8       # the ammunition count's two digits (after its icon)
HUD_KEY_LINE = 132          # the key's icon (16 lines) in the digits' row; lines 148 ..: none
KEY_X = AMMO_X + 32         # its screen column, after the rounds
HUD_BANK = 0x22             # the HUD's image bank (cart banks $22-$23, before the icon's)
SECURITY_GAP = 0x1673       # left out of it: the BIOS's security check (program id 0) reads
                            #   the cart at header + $5673, and gcs writes its fix-up byte
                            #   there (line 89, rows 204-207: the HUD uses rows 0-111)
FONT = ART / "font.txt"

# ---- music
MUSIC = ROOT / "music" / "theme.txt"
CLOCK = 5_000_000           # the sound chip's: a tone of CLOCK / (32 (n - 1)) Hz
NOTE_NAMES = {"C": -9, "D": -7, "E": -5, "F": -4, "G": -2, "A": 0, "B": 2}

# ---- doors
MAX_DOORS = 8               # in a map
DOOR_STEP = 8               # how far a door slides a tick, 1/256 cells (32 ticks to open)
DOOR_WAIT = 180             # ticks a door stays open (3 seconds)
DOOR_CELL = 0x80            # a door's cell value: DOOR_CELL + its number
MAP_DOORS = 544             # where a map's door list starts
MAP_MINI = 543              # a map's byte saying which minimap (its line in the HUD image)
MAP_LOCKS = 542             # and its locked doors (bit n: door n), after the sprites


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


def scale(perp: float) -> int:
    """Rays a cell spans at perp (8.8 cells), in 8.8: what places a sprite across the view."""
    return min(SCALE_CAP, rnd(D * 65536 / perp))


def scale_tables() -> list[list[int]]:
    """scale by perp, in the same four ranges and steps as the half-height tables."""
    return [[scale(j + 0.5) for j in range(256)],
            [scale(0x100 + 4 * j + 2) for j in range(192)],
            [scale(16 * j + 8) for j in range(64, 256)],
            [scale(64 * j + 32) for j in range(64, 256)]]


def range_of(perp: int) -> tuple[int, int] | None:
    """Which range table (0-3) and index the lookups use for perp; None beyond 64 cells."""
    hi, lo = perp >> 8, perp & 0xFF
    if hi == 0:
        return 0, lo
    if hi < 4:
        return 1, ((hi - 1) << 6) | (lo >> 2)
    if hi < 16:
        return 2, ((hi << 4) | (lo >> 4)) - 64
    if hi < 64:
        return 3, ((hi << 2) | (lo >> 6)) - 64
    return None


def scale_of(perp: int) -> int:
    """What the cart's `lookup2` gives for perp: the model's copy."""
    r = range_of(perp)
    return scale_tables()[r[0]][r[1]] if r else 0


def note_constant(name: str) -> int:
    """The time constant for a note like A4, C#5 (equal temperament, A4 440 Hz)."""
    semis = NOTE_NAMES[name[0]] + (1 if "#" in name else 0) + 12 * (int(name[-1]) - 4)
    f = 440 * 2 ** (semis / 12)
    n = rnd(CLOCK / (32 * f)) + 1
    if not 2 <= n < 4096:
        sys.exit(f"theme.txt: {name} is out of the chip's range")
    return n


def music() -> list[tuple[int, int]]:
    """music/theme.txt as (ticks, time constant; 0 for a rest)."""
    tempo, out = 8, []
    for ln in MUSIC.read_text().splitlines():
        ln = ln.split(";")[0].split()
        if ln[:1] == ["tempo"]:
            tempo = int(ln[1])
            continue
        for name, eighths in zip(ln[::2], ln[1::2]):
            ticks = int(eighths) * tempo
            if not 0 < ticks < 256:
                sys.exit(f"theme.txt: {name} {eighths}: a note is 1-255 ticks")
            out.append((ticks, 0 if name == "R" else note_constant(name)))
    if not out:
        sys.exit("theme.txt: no notes")
    return out


def triangle() -> list[int]:
    """A triangle wave as the chip's 16 wave bytes: 32 signed 4-bit steps, low nibble first."""
    steps = [min(7, max(-8, rnd(8 * (1 - abs(4 * (i + 0.5) / 32 - 2)) - 0.5))) for i in range(32)]
    return [(steps[2 * i] & 15) | (steps[2 * i + 1] & 15) << 4 for i in range(16)]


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


def walls() -> list[list[list[int]]]:
    """art/wall1.txt, wall2.txt ...: by wall type, from 1, until one is missing."""
    out = []
    while (ART / f"wall{len(out) + 1}.txt").exists():
        out.append(read_art(ART / f"wall{len(out) + 1}.txt", TEX_W, TEX_H))
    if not out:
        sys.exit("no textures: art/wall1.txt is the first")
    return out


def textures() -> list[list[list[int]]]:
    """Every texture with strips, by type from 1: the walls, then the door (DOOR_TYPE). None
    uses pen 0: the dark side's pen map (PEN_DARK) keeps pen 0, for the ceiling's rows."""
    out = walls() + [read_art(ART / "door.txt", TEX_W, TEX_H)]
    if any(0 in row for tex in out for row in tex):
        sys.exit("a wall or door texture uses pen 0 ('.'): the dark side can't darken it")
    return out


def door_type() -> int:
    return len(walls()) + 1


class Map:
    """A map: the cells the rays see, the cells walking sees, and the sprites (x and y
    cells, type), row-major (index y * 16 + x)."""

    def __init__(self, cells: list[int], solid: list[int], sprites: list[tuple[int, int, int]],
                 doors: list[int], locks: int = 0):
        self.cells, self.solid, self.sprites, self.doors = cells, solid, sprites, doors
        self.locks = locks          # bit n: door n is locked (an 'L')


def sprite_art() -> list[list[list[int]]]:
    """art/sprite1.txt, sprite2.txt ...: by sprite type, from 1, until one is missing; then
    the monster's frames, art/monster1.txt .. (types mon_type() ..)."""
    out = []
    while (ART / f"sprite{len(out) + 1}.txt").exists():
        out.append(read_art(ART / f"sprite{len(out) + 1}.txt", SPR_W, SPR_H))
    for f in range(1, MON_FRAMES + 1):
        out.append(read_art(ART / f"monster{f}.txt", SPR_W, SPR_H))
    for name in PICK_ART:
        out.append(read_art(ART / f"{name}.txt", SPR_W, SPR_H))
    return out


def mon_type() -> int:
    """The monster's first frame's sprite type: after the sprite<n>.txt types."""
    return len(sprite_art()) - MON_FRAMES - len(PICK_ART) + 1


def pick_type() -> int:
    """The first pickup's sprite type (the health pack's; the ammunition's after it)."""
    return mon_type() + MON_FRAMES


def sets_of(t: int) -> int:
    """Image banks sprite type t's strips take."""
    return PICK_SETS if t >= pick_type() else SET_BANKS


def spr_bases() -> list[int]:
    """By sprite type from 1: the DMBR of its first strips."""
    out, bank = [], spr_bank()
    for t in range(1, len(sprite_art()) + 1):
        out.append(bank // 2)
        bank += 2 * sets_of(t)
    return out


def load_maps() -> dict[str, Map]:
    """Every maps/*.txt: 16 rows of 16 cells."""
    types = len(walls())
    sprite_types = mon_type() - 1
    maps = {}
    for path in sorted(MAPS.glob("*.txt")):
        rows = [ln.rstrip("\n") for ln in path.read_text().splitlines()
                if ln.strip() and not ln.startswith(";")]
        if len(rows) != 16 or any(len(r) != 16 for r in rows):
            sys.exit(f"{path.name}: want 16 rows of 16 cells")
        cells, solid, sprites, doors, locks = [], [], [], [], 0
        for y, row in enumerate(rows):
            for x, ch in enumerate(row):
                if "a" <= ch <= "i":
                    t = ord(ch) - ord("a") + 1
                    if t > sprite_types:
                        sys.exit(f"{path.name}:{y + 1}: sprite type {t} has no art/sprite{t}.txt")
                    sprites.append((x, y, t))
                    v = 0
                elif ch == "M":
                    sprites.append((x, y, mon_type()))
                    v = 0
                elif ch in "+*K":
                    sprites.append((x, y, pick_type() + "+*K".index(ch)))
                    v = 0
                elif ch in "DL":
                    if x in (0, 15) or y in (0, 15):
                        sys.exit(f"{path.name}:{y + 1}: no doors in the border")
                    v = DOOR_CELL + len(doors)
                    if ch == "L":
                        locks |= 1 << len(doors)
                    doors.append(y * 16 + x)
                elif ch == ".":
                    v = 0
                elif ch == "#":
                    v = 1
                elif ch.isdigit() and ch != "0":
                    v = int(ch)
                else:
                    sys.exit(f"{path.name}:{y + 1}: bad cell {ch!r}")
                if v == 0 and (x in (0, 15) or y in (0, 15)):
                    sys.exit(f"{path.name}:{y + 1}: the border must be wall (the rays stop there)")
                if types < v < DOOR_CELL:
                    sys.exit(f"{path.name}:{y + 1}: wall type {v} has no art/wall{v}.txt")
                cells.append(v)
                solid.append(v or (1 if "a" <= ch <= "i" else 0))
        if len(sprites) > MAX_SPRITES:
            sys.exit(f"{path.name}: {len(sprites)} sprites, at most {MAX_SPRITES}")
        if len(doors) > MAX_DOORS:
            sys.exit(f"{path.name}: {len(doors)} doors, at most {MAX_DOORS}")
        maps[path.stem] = Map(cells, solid, sprites, doors, locks)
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
        if y >= 2 * STRIP_HORIZON:
            pens.append(0)
        elif y < STRIP_HORIZON - h:
            pens.append(0)
        elif y < STRIP_HORIZON + h:
            pens.append(column[math.floor((y - (STRIP_HORIZON - h) + 0.5) * TEX_H / (2 * h))])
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


def sprite_strip(h: int, column: list[int]) -> bytes:
    """A sprite's line: rows 80-h to 80+h show the art column (SPR_H pens), the rest pen 0,
    which a transparent copy leaves out."""
    pens = []
    for y in range(LINE * 4):
        if STRIP_HORIZON - h <= y < STRIP_HORIZON + h and y < 2 * STRIP_HORIZON:
            pens.append(column[math.floor((y - (STRIP_HORIZON - h) + 0.5) * SPR_H / (2 * h))])
        else:
            pens.append(0)
    return pack(pens)


def sprite_bank(art: list[list[int]], part: int) -> bytes:
    """Image bank `part` (0-7) of a sprite type: as strip_bank, art column u at 2u, 2u+1."""
    out = bytearray()
    for h in range(16 * part, 16 * part + 16):
        for u in range(SPR_W):
            out += sprite_strip(h, [art[v][u] for v in range(SPR_H)]) * RAY_W
    assert len(out) == IMAGE
    return bytes(out)


def spr_bank() -> int:
    """The first sprite image bank's cart bank: after the wall strips."""
    return TEX_BANK + (2 * len(walls()) + 1) * SET_BANKS * 2


def hud_bank() -> int:
    """The HUD's image bank's cart bank."""
    return HUD_BANK


def read_font() -> dict[str, list[str]]:
    """art/font.txt: 5x5 glyphs by character."""
    glyphs, ch = {}, None
    for ln in FONT.read_text().splitlines():
        if ln.startswith(";") or not ln.strip():
            continue
        if ln.startswith("="):
            ch = ln[1]
            glyphs[ch] = []
        else:
            glyphs[ch].append(ln)
    for c, g in glyphs.items():
        if len(g) != 5 or any(len(r) != 5 for r in g):
            sys.exit(f"font.txt: {c!r} wants 5 rows of 5")
    return glyphs


def hud_image() -> bytes:
    """The HUD's image bank (see HUD_* above): pens by [line][row]."""
    img = [[HUD_PEN] * (LINE * 4) for _ in range(IMAGE // LINE)]
    font = read_font()

    def text(t: str, x: int, row: int, w: int) -> None:
        """t at twice the font's size, centred in w columns from line x, rows row+3..+12."""
        width = 12 * len(t) - 2
        x += (w - width) // 2
        for c in t:
            for gy, grow in enumerate(font[c]):
                for gx, g in enumerate(grow):
                    if g == "#":
                        for dy in range(2):
                            for dx in range(2):
                                img[x + 2 * gx + dx][row + 3 + 2 * gy + dy] = 0
            x += 12

    for k, m in enumerate(load_maps().values()):
        for i, v in enumerate(m.cells):
            x, y = i % 16, i // 16
            kind = "wall" if 0 < v < DOOR_CELL else "thing" if v or m.solid[i] else "empty"
            img[16 * k + x][HUD_MINI_ROW + y] = MINI_PENS[kind]
    for d, name in enumerate(["E", "SE", "S", "SW", "W", "NW", "N", "NE"]):
        text(name, DIR_W * d, HUD_DIR_ROW, DIR_W)
    text("A:OPEN", 0, HUD_PROMPT_ROW, PROMPT_W)
    text("LOCKED", 2 * PROMPT_W, HUD_PROMPT_ROW, PROMPT_W)
    key = ["..###...........",      # the key's icon: a bow and a bit
           ".#...#..........",
           "#.....##########",
           "#.....##########",
           ".#...#.....#.#..",
           "..###......#.#..",
           "...........#...."]
    for y, row in enumerate(key):
        for x, c in enumerate(row):
            if c == "#":
                img[HUD_KEY_LINE + x][HUD_DIGIT_ROW + 5 + y] = 0
    for y in range(5, 12):          # the ammunition's icon, a round, under the prompt's place
        for x in range(2, 6):
            if (y, x) not in ((5, 2), (5, 5)):
                img[PROMPT_W + x][HUD_PROMPT_ROW + y] = 0
    for d in range(10):
        text(str(d), 12 * d, HUD_DIGIT_ROW, 12)
    assert HUD_DIGIT_ROW + HUD_H <= 4 * (SECURITY_GAP % LINE), "the HUD reaches the security byte"
    text("HP", HP_LABEL_X, HUD_BAR_ROW, 24)
    for x in range(2 * HP_MAX):
        for y in range(*HP_ROWS):
            img[x][HUD_HP_ROW + y] = HP_PENS[x >= HP_MAX]
    img[0][HUD_DOT_ROW] = 0
    out = bytearray()
    for line in img:
        out += pack(line)
    assert len(out) == IMAGE
    return bytes(out)


def strip_banks() -> list[tuple[int, bytes]]:
    """(cart bank, 16 KiB) for every strips' image bank: by type, then side (the door: its
    light side only), then part."""
    out = []
    bank = TEX_BANK
    for t, tex in enumerate(textures(), 1):
        for dark in (False, True)[:1 if t == door_type() else 2]:
            for part in range(SET_BANKS):
                out.append((bank, strip_bank(tex, dark, part)))
                bank += 2
    for t, art in enumerate(sprite_art(), 1):
        for part in range(sets_of(t)):
            out.append((bank, sprite_bank(art, part)))
            bank += 2
    out.append((hud_bank(), hud_image()))
    return out


def last_bank() -> int:
    """The last cart bank: the strips'."""
    return spr_bank() + 2 * sum(sets_of(t) for t in range(1, len(sprite_art()) + 1)) - 1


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
        f"HORIZON = {HORIZON}                   ; the screen row walls are centred on",
        f"VIEW_H = {VIEW_H}                   ; screen rows the view takes; the HUD the rest",
        f"ROW_SHIFT = {ROW_SHIFT}                   ; a strip's row for a screen row: + ROW_SHIFT",
        f"MAX_HALF = {MAX_HALF}                  ; the tallest half-wall the screen shows",
        f"WALK = {WALK}                      ; walking speed, 1/256 cells a tick",
        f"TURN = {TURN}                       ; turning speed, 1/256 turns a tick",
        f"RADIUS = ${RADIUS:02X}                   ; the player's distance from walls, 1/256 cells",
        f"TEX_W = {TEX_W}                      ; texel columns across a wall",
        f"TEXTURES = {types}                   ; textures: the wall types (art/wall1.txt ...),",
        f"DOOR_TYPE = {door_type()}                  ;   then the door's (art/door.txt)",
        f"TEX_IMAGE = ${TEX_BANK // 2:02X}                ; DMBR of the first strips: type 1's light side;",
        f"SET_BANKS = {SET_BANKS}                  ;   each side takes SET_BANKS image banks, 16 heights each",
        f"ICON_BANK = ${ICON_BANK:02X}               ; the menu icon (art/icon.txt): its cart bank",
        f"SPR_IMAGE = ${spr_bank() // 2:02X}                ; DMBR of the first sprite strips (type 1),",
        f"                                ;   SET_BANKS image banks a type",
        f"SPR_W = {SPR_W}                      ; sprite art columns",
        f"MAX_SPRITES = {MAX_SPRITES}                ; sprites in a map, at most",
        f"MIN_DEPTH = ${MIN_DEPTH:02X}                ; a sprite nearer than this isn't drawn",
        f"MAP_SOLID = 256                 ; a map's cells walking sees, after the rays' cells",
        f"MAP_SPRITES = 512               ; and its sprites: a count, then x, y cells and type",
        f"MAP_DOORS = {MAP_DOORS}               ; and its doors: a count, then each one's cell",
        f"MAP_MINI = {MAP_MINI}                ; and which minimap is its (a line of the HUD image)",
        f"HUD_IMAGE = ${hud_bank() // 2:02X}                ; DMBR of the HUD image (see tools/tables.py)",
        f"HUD_Y = {VIEW_H}                    ; the HUD's first screen row, and its rows",
        f"HUD_H = {HUD_H}",
        f"MINI_X = {MINI_X}                     ; its parts' screen columns: the minimap,",
        f"DIR_X = {DIR_X}                     ;   the heading,",
        f"DIR_W = {DIR_W}",
        f"PROMPT_X = {PROMPT_X}                 ;   and the door prompt",
        f"PROMPT_W = {PROMPT_W}",
        f"HUD_BAR_ROW = {HUD_BAR_ROW}                ; the image's parts, by row (see tools/tables.py)",
        f"HUD_MINI_ROW = {HUD_MINI_ROW}",
        f"HUD_DIR_ROW = {HUD_DIR_ROW}",
        f"HUD_PROMPT_ROW = {HUD_PROMPT_ROW}",
        f"HUD_DOT_ROW = {HUD_DOT_ROW}",
        f"HUD_HP_ROW = {HUD_HP_ROW}",
        f"HP_X = {HP_X}                     ;   and the health bar",
        f"HP_MAX = {HP_MAX}                    ; the player's health",
        f"MON_TYPE = {mon_type()}                   ; the monster's sprite types: walking (2),",
        f"MON_ATTACK = {mon_type() + 2}                 ;   attacking,",
        f"MON_DEAD = {mon_type() + 3}                   ;   dead",
        f"MON_STEP = {MON_STEP}                   ; its step a tick on each axis, 1/256 cells",
        f"MON_REACH = ${MON_REACH:02X}               ; how near it comes, on one axis or the other",
        f"MON_RANGE = ${MON_RANGE:02X}               ; nearer than this on both, it attacks",
        f"MON_HP = {MON_HP}                     ; shots it takes",
        f"MON_WINDUP = {MON_WINDUP}                ; ticks to its first blow,",
        f"MON_RATE = {MON_RATE}                  ;   between blows,",
        f"MON_SHOW = {MON_SHOW}                    ;   and showing a blow",
        f"MON_DAMAGE = {MON_DAMAGE}                  ; a blow's damage",
        f"PICK_TYPE = {pick_type()}                  ; the pickups' sprite types: a health pack,",
        f"PICK_AMMO = {pick_type() + 1}                  ;   a box of ammunition",
        f"PICK_H = {PICK_H}                    ; their half-heights' largest (drawn no nearer)",
        f"PICK_KEY = {pick_type() + 2}                   ;   a key",
        f"PICK_REACH = ${PICK_REACH:02X}              ; taken this near on both axes",
        f"MAP_LOCKS = {MAP_LOCKS}               ; a map's locked doors (bit n: door n)",
        f"HUD_KEY_LINE = {HUD_KEY_LINE}              ; the HUD's key icon (16 lines; 16 more: none)",
        f"KEY_X = {KEY_X}                    ;   and its screen column",
        f"HEAL = {HEAL}                       ; a health pack's health",
        f"AMMO_BOX = {AMMO_BOX}                    ; a box's rounds",
        f"AMMO_MAX = {AMMO_MAX}                   ; rounds at most",
        f"HUD_DIGIT_ROW = {HUD_DIGIT_ROW}              ; the HUD's digits (12 lines each, 10: blank)",
        f"AMMO_X = {AMMO_X}                   ; the ammunition count's screen column",
        f"MAX_DOORS = {MAX_DOORS}                  ; doors in a map, at most",
        f"DOOR_CELL = ${DOOR_CELL:02X}               ; a door's cell value: DOOR_CELL + its number",
        f"DOOR_STEP = {DOOR_STEP}                  ; how far a door slides a tick, 1/256 cells",
        f"DOOR_WAIT = {DOOR_WAIT}                ; ticks a door stays open",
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
        ";; rays a cell spans by perpendicular distance, 8.8 (words), in the same four ranges:",
        ";; where a sprite goes across the view (see lookup2 in src/sprites.s)",
        "sc_close:",
        *rows(scale_tables()[0], 8, ".dw", word),
        "sc_near:",
        *rows(scale_tables()[1], 8, ".dw", word),
        "sc_far:",
        *rows(scale_tables()[2], 8, ".dw", word),
        "sc_far2:",
        *rows(scale_tables()[3], 8, ".dw", word),
        "",
    ]
    for k, (name, m) in enumerate(load_maps().items()):
        out += [f";; maps/{name}.txt: 16x16, row-major (y * 16 + x); 0 is empty, 1-9 a wall type",
                f"map_{name}:", *rows(m.cells, 16, ".db", byte),
                ";; the cells walking sees: walls and sprites solid",
                *rows(m.solid, 16, ".db", byte),
                ";; the sprites: a count, then x, y (cells) and type for each",
                f"        .db {len(m.sprites)}",
                *[f"        .db {x}, {y}, {t}" for x, y, t in m.sprites],
                f"        .ds {MAP_LOCKS - 512 - 1 - 3 * len(m.sprites)}, 0",
                f"        .db ${m.locks:02X}                  ; its locked doors (bit n: door n)",
                f"        .db {16 * k}                   ; its minimap's line in the HUD image",
                ";; the doors: a count, then each one's cell (y * 16 + x)",
                f"        .db {len(m.doors)}",
                *[f"        .db ${c:02X}" for c in m.doors], ""]
    out += [
        ";; ---- by sprite type from 1: the DMBR of its first strips (each type's strips take",
        ";; SET_BANKS image banks, a pickup's PICK_H / 16 + 1)",
        "spr_base:",
        *rows(spr_bases(), 16, ".db", byte),
        "",
        ";; ---- the music (music/theme.txt, src/music.s): a note is its length in ticks, then",
        ";; its time constant (high byte first; 0: a rest). A length of 0: back to the start.",
        "music:",
        *[f"        .db {t}, ${n >> 8:02X}, ${n & 0xFF:02X}" for t, n in music()],
        "        .db 0",
        "music_wave:                     ; channel 1's: a triangle",
        *rows(triangle(), 16, ".db", byte),
        "",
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
    """What the strips are made from: this script, the art (the textures, sprites, monster,
    pickups, font) and the maps (the HUD's minimaps)."""
    h = hashlib.sha256(Path(__file__).read_bytes())
    for path in sorted(ART.glob("*.txt")) + sorted(MAPS.glob("*.txt")):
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
        ";; The door (the last type) has only its light side: PEN_DARK darkens it as it copies.",
    ]
    for bank, data in strip_banks():
        parts = [(0, data)]
        if bank == HUD_BANK:            # the security check's byte left out (SECURITY_GAP)
            parts = [(0, data[:SECURITY_GAP]), (SECURITY_GAP + 1, data[SECURITY_GAP + 1:])]
        for k, (at, part) in enumerate(parts):
            path = STRIPS_DIR / f"{bank:02X}{'' if len(parts) == 1 else 'ab'[k]}.bin"
            path.write_bytes(part)
            lines += [f"        .bank ${bank:02X}", f"        .org ${0x6000 + at:04X}",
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
