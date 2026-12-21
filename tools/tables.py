"""Generate src/tables.s (the ray caster's constants, lookup tables, maps and menu icon) and
the textured wall strips (out/strips/*.bin, placed by out/strips.s).

    python tools/tables.py            # write src/tables.s and the strips
    python tools/tables.py --check    # exit 1 if src/tables.s differs from what this makes

Every number the cart and tools/model.py share is made here, once. tools/model.py imports
this module, so the model and the cart read the same tables.

- Maps are 16x16 text files in maps/ ('#' is wall type 1, 1-9 a wall of that type, '.'
  empty, a-i a sprite of type 1-9 standing at the cell's centre); each becomes the label
  map_<name>: the cells the rays see (256 bytes: sprites' cells are empty), then the cells
  walking sees (256: sprites' cells are solid), then the monsters (MAP_MONS: a count, then x
  and y cells and type for each), the doors (a count, then each one's cell, y * 16 + x),
  the start, and the things, scenery and pickups (MAP_THINGS: a count, then x, y, type).
  Every wall type used needs a texture, every sprite type art.
- 'D' is a door: a cell whose faces show art/door.txt, slid open from the cart's `doors`.
  The rays and walking see it as $80 + its number (0-7, in reading order).
- Sprites are art/sprite<type>.txt: 16 rows of 8 characters as the walls, '.' (pen 0)
  see-through. A sprite is one cell wide and tall, like a wall.
- 'M' is a monster and 'N' a brute (MON_KINDS): sprites (empty to the rays and to walking:
  they move) whose frames, art/monster1-4.txt and brute1-4.txt, are the sprite types after
  the sprite<n>.txt ones (MON_TYPE .., 4 a kind), with their kind's stats in mon_kinds.
- '+' is a health pack, '*' a box of rounds and 'K' a key: pickups, sprites (walked over)
  of types PICK_TYPE .. after the monster's (art/health.txt, ammo.txt, key.txt)
  (spr_base: each sprite type's first image bank).
- 'L' is a locked door: a door (as 'D') whose bit is set in the map's byte MAP_LOCKS.
- 'X' is the exit: a wall of its own type (EXIT_TYPE, art/exit.txt, after the door's frame);
  A facing it ends the level. '^' '>' 'v' '<' is where the player starts, facing north,
  east, south or west, at the cell's centre (MAP_START: x and y cells, angle). Every map in
  LEVELS needs both; test maps may leave them out (test carts set their own pose).
- LEVELS are the game's levels in order, from maps/levels.txt (the level creator writes it):
  map, name and tune. The title screen (title_image, an image bank of its own) lists them,
  each one's card and intermission show its name (in NOTICE_INFO's spare rows); the cart's
  `levels` table gives each one's bank and tune.
- The HUD's image is at cart banks $22-$23, but for one byte (SECURITY_GAP): gcs writes the
  BIOS's security check byte there.
- Textures are art/wall<type>.txt, and the door's art/door.txt (its type: DOOR_TYPE, after
  the walls'): 16 rows of 8 characters, '.' '-' '+' '#' for pens
  0-3, as the wall's light side (x sides) shows it; the dark side (y sides) is each pen one
  darker: the DMA's pen map (PEN_DARK) darkens the light side's strips as they copy. A
  strip holds only the rows the view shows of the wall (the ceiling and floor come from a
  strip of their own, BG_LINE in the HUD's image), so half-heights h and 128 - h share an
  image line. No texture uses pen 0, which PEN_DARK keeps as it is.
- The strips are stored by texel column, not by texture: each column that differs (in its
  pens, or in the colours colour/colours.txt gives them, so the colour pack can tell them
  apart) once, wherever it appears (tex_columns). Eight columns make a set of SET_BANKS (4)
  image banks. `col_bank` and `col_line`, in every map's bank (COLS_AT), say by `texcols`
  byte (8 * (type - 1) + u) where its column's strips are, so a wall that is another with
  a picture on it costs only its new columns.
- A wall file can instead be a shade, the one line `shade L D`: a plain wall, pen L on its
  light side and D on its dark. A shade has no strips: it copies type 1's through a pen map
  making every pen L (or D), so it costs the cart 2 bytes (wall_draw; its columns in
  col_bank and col_line are type 1's). Its type comes after
  the exit's, so adding one moves no other type.
- The music is music/<tune>.txt, a tune each (TUNES: the first level's, theme.txt, first;
  the title's; each level's): `tempo N` (ticks an eighth), then notes (A4, G#4, R for a
  rest) each with its length in eighths. They become `music`, one after another, each
  ending in a loop back to its own start, in every map's bank at MUSIC_AT; `tunes` gives each one's start, and channel 1's
  wave is `music_wave`.
- The menu icon is art/icon.txt: 64x64 characters, the same pens.
- The HUD's image (hud_image: its bar, minimaps, headings and prompt) is drawn from the
  maps and art/font.txt (5x5 glyphs), into an image bank after the sprites'.

The strips are 128 KiB a texture side, far too much for assembly text, so they are binary
files under out/ (not committed), made again whenever this script or the art changes;
tools/common.py's `build` does that before it assembles. gcs finds .incbin files from the
entry file's folder, which differs between src/main.s and the test carts, so out/strips.s
names them by absolute path, and each entry file includes out/strips.s by its own path.
"""

import fnmatch
import hashlib
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TABLES = ROOT / "src" / "tables.s"
MAPS = ROOT / "maps"
ART = ROOT / "art"
ICON = ART / "icon.txt"
STRIPS_DIR = ROOT / "out" / "strips"
STRIPS_S = ROOT / "out" / "strips.s"
EDITOR_RULES = ROOT / "editor" / "rules.txt"
COLOURS = ROOT / "colour" / "colours.txt"   # the colour pack's source (tools/colour.py)

# ---- the view
SCREEN_W = 200              # the screen's pixels
SCREEN_H = 160
RAYS = 100                  # rays a frame, one per RAY_W screen columns
RAY_W = 2                   # screen columns a ray covers
FOV = 60                    # degrees, across the 200 columns
STRIP_HORIZON = 80          # the row the strips centre walls on (of 160)
VIEW_H = 144                # screen rows the view takes: the HUD has the 16 below
HORIZON = VIEW_H // 2       # the screen row walls are centred on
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
ICON_BANK = 0x24            # an image bank of its own: the menu icon at lines 0-63, rows 0-63
LINE = 64                   # bytes in an image bank line (256 pixels)
IMAGE = 0x4000              # bytes in an image bank
MAP_BANK = 0x26             # the first map's cart bank: a bank each, every map at MAP_WINDOW
MAP_WINDOW = 0x8000         #   (MMU4 maps the level's): GAME_MAP
MUSIC_AT = 0x9000           # the music, in every map's bank (always one at MMU4): `music`
COLS_AT = 0x8F00            # where each texel column's strips are, in every map's bank too:
                            #   `col_bank` here, `col_line` COLS_AT + 128 (col_strips)
PAIRS = (MAX_H + 1) // 2    # strip lines a texel column: half-heights h and 128 - h share one
SET_BANKS = PAIRS // 16     # image banks a texture (or sprite type) takes: 16 pairs each
GUN_W = 32                 # the gun's picture (art/gun1.txt, gun2.txt): screen columns
GUN_H = 48                 #   and rows, at the view's bottom, in the middle
GUN_LINE = 64              # its frames in the icon's image bank: from this line, rows 0 ..
GUN_FLASH = 6              # ticks the firing frame shows after a shot
BG_ROW = 64                 # the ceiling and floor: the icon's image bank, lines 0-199 (one a
                            #   screen column), rows BG_ROW .. (pen 0 for HORIZON rows, then pen 1)

# ---- sprites
SPR_W = 8                   # sprite art: texel columns
SPR_H = 16                  #   and rows
MAX_MONSTERS = 8            # in a map: monsters (RAM each: spx, spy, stype, mhp, mtime, mslot)
MAX_THINGS = 32             #   and things, scenery and pickups (in the map; a bit each taken)
VIEW_SLOTS = 8              # things and monsters placed on the view at once: the nearest seen
MIN_DEPTH = 0x40            # nearer than this (8.8 cells), a sprite isn't drawn
SCALE_CAP = 0x7FFF          # rays a cell at a distance (8.8), capped like half-heights

# ---- monsters: 'M' in a map, a sprite that walks at the player once it has seen them
MON_FRAMES = 4              # art/monster1.txt ...: walking (2), attacking, dead
MON_KINDS = (               # by kind: its art (art/<name>1-4.txt), its map letter, its health
    ("monster", "M", 3, 6, 6),   #   (shots), its step (1/256 cells a tick on each axis) and its
    ("brute", "N", 6, 4, 10),    #   blow's damage. The first kind's are MON_HP .. below.
)
MON_STEP = MON_KINDS[0][3]  # the first kind's step a tick on each axis (half WALK)
MON_REACH = 0xC0            # it and the player (or another monster) stay this far apart on
                            #   one axis or the other, 1/256 cells
MON_RANGE = 0xD0            # it attacks the player nearer than this on both axes
MON_HP = MON_KINDS[0][2]    # the first kind's shots to kill
MON_WINDUP = 20             # ticks from coming in range to its first blow
MON_RATE = 45               # ticks between blows
MON_SHOW = 8                # ticks it shows its attacking frame after a blow
MON_DAMAGE = MON_KINDS[0][4]  # the first kind's blow (not a factor of HP_MAX: the last blow takes more than is left)
HP_MAX = 40                 # the player's health (the HUD's bar is as many pixels wide)

# ---- pickups: '+' a health pack, '*' a box of ammunition, taken by walking over them
PICK_ART = ("health", "ammo", "key")    # art/<name>.txt: sprite types after the monster's
PLAYER_ART = "player"       # the other player, in co-op: the last sprite type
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
HUD_EXIT_ROW = 112          # "A:EXIT", in the prompt's place, at lines 0 .. PROMPT_W - 1
AMMO_X = PROMPT_X + 8       # the ammunition count's two digits (after its icon)
HUD_KEY_LINE = 132          # the key's icon (16 lines) in the digits' row; lines 148 ..: none
KEY_X = AMMO_X + 32         # its screen column, after the rounds
HUD_BANK = 0x22             # the HUD's image bank (cart banks $22-$23, before the icon's)
SECURITY_GAP = 0x1673       # left out of it: the BIOS's security check (program id 0) reads
                            #   the cart at header + $5673, and gcs writes its fix-up byte
                            #   there (line 89, rows 204-207: the HUD uses rows 0-111)
FONT = ART / "font.txt"

# ---- music
MUSIC = ROOT / "music"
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
MAP_START = 553             # where the player starts: x and y cells, angle (after the doors)
MAP_MONS = 512              # a map's monsters: a count, then x, y cells and type
MAP_THINGS = 556            # and its things (scenery, pickups): a count, then x, y, type
STARTS = {"^": 0xC0, ">": 0x00, "v": 0x40, "<": 0x80}   # the start's letter: the angle faced

# ---- the levels, in order (LEVELS_FILE, maps/levels.txt, which the level creator writes):
# map (maps/<name>.txt), the name the title screen, the level's card and its intermission
# give it, and its tune (music/<tune>.txt)
LEVELS_FILE = MAPS / "levels.txt"
MAX_LEVELS = 5              # the title screen lists this many at most
NAME_MAX = 11               # a level's name's characters at most (the title's list, the card)
NAME_CHARS = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 :")   # art/font.txt's, and the space


def read_levels(text: str | None = None) -> tuple[tuple[str, str, str], ...]:
    """maps/levels.txt (or `text`): a line a level, `map tune NAME`, as (map, name, tune).
    Problems exit, saying what is wrong."""
    if text is None:
        text = LEVELS_FILE.read_text() if LEVELS_FILE.exists() else ""
    out = []
    for n, ln in enumerate(text.splitlines(), 1):
        ln = ln.split(";")[0].strip()
        if not ln:
            continue
        parts = ln.split(None, 2)
        if len(parts) < 3:
            sys.exit(f"levels.txt line {n}: wants a map, a tune and a name")
        m, tune, name = parts[0], parts[1], " ".join(parts[2].split())
        if not (MUSIC / f"{tune}.txt").exists():
            sys.exit(f"levels.txt line {n}: no music/{tune}.txt")
        if len(name) > NAME_MAX or set(name) - NAME_CHARS:
            sys.exit(f"levels.txt line {n}: a name is at most {NAME_MAX} of A-Z, 0-9, ':' and spaces")
        out.append((m, name, tune))
    if not 1 <= len(out) <= MAX_LEVELS:
        sys.exit(f"levels.txt: 1 to {MAX_LEVELS} levels")
    return tuple(out)


LEVELS = read_levels()
TITLE_TUNE = "title"        # the title screen's tune
TUNES = tuple(dict.fromkeys(("theme", TITLE_TUNE) + tuple(t for _, _, t in LEVELS)))
                            # by tune number: the first level's first (tune 0, which test carts
                            #   play), then the title's, then the other levels'
GAME_NAME = "COMPLETE FPS"  # the title screen's (the cart's .title, src/engine.s, is COMPL FPS:
                            #   the BIOS menu takes 9 characters)

# ---- the title screen: an image bank (TITLE_BANK), lines 0-199 the screen, the cursor after
TITLE_LIST_X = 44           # the level list: its first screen column,
TITLE_LIST_ROW = 52 if len(LEVELS) <= 3 else 40     # the first level's row (the top of its
TITLE_LIST_STEP = 14 if len(LEVELS) <= 3 else 12    #   text), and the rows from one to the
                            #   next (closer for 4 or 5 levels); after the levels,
TITLE_NAME_ROW = 28 if len(LEVELS) <= 3 else 20     # GAME_NAME's row (3 times the font,
                                                    #   or 2 when it won't fit: title_image)
TITLE_HINT_ROW = SCREEN_H - TEX_H - 20              # "A:START"'s
TITLE_OPTIONS = ("EXTRA RAM", "2 PLAYERS")  # the options' rows: EXTRA RAM, its word (OFF,
                            #   ON) after it; 2 PLAYERS (co-op over the link cable: src/coop.s)
TITLE_WORD_LINE = 212       # the words in the image: lines 212 .., OFF at rows 0-9, ON 12-21
TITLE_WORDS = ("OFF", "ON")
TITLE_CURSOR_X = 26         # the cursor's screen column (its row the level's)
TITLE_CURSOR_LINE = 200     # the cursor in the image: lines 200 .., rows 0-9
TITLE_CURSOR_W = 12
TITLE_CURSOR_H = 10

# ---- a level's card (before it starts) and its intermission (after its exit): no image bank
# of their own (the cart is full) but pieces in the notices' spare rows (BLOCK_ROW ..), put
# together by src/title.s: the title's brick above and below, plain between (the title
# image's rows from BLOCK_ROW are blank), a block of 96 rows at BOARD_ROW (the card's from
# NOTICE_LINK, the intermission's from NOTICE_ERASE), the level's name (NOTICE_INFO's, 3
# times the font), and numbers in the HUD's digits (a cell 12 wide, 16 tall, its glyph 1
# right and 3 down, as the blocks' text is drawn)
BLOCK_ROW = 160             # an image's spare rows (its screen is rows 0-159)
BOARD_ROW = 44              # the screen row a block's first goes to (to row 139)
BOARD_H = 96
NAME_STEP = 16              # level k's name at row BLOCK_ROW + NAME_STEP * k of NOTICE_INFO
CARD_NUM_ROW = 53           # the card: "LEVEL n", n a digit's cell at this row,
CARD_NAME_ROW = 74          #   the name's row
HINT_ROW = 124              # "A:PLAY" (the card) and "A:GO ON" (the intermission)
INTER_NAME_ROW = 24         # the intermission: the name's row,
INTER_HEAD_ROW = 46         #   "COMPLETE"'s,
STATS = ("KILLS", "ITEMS", "TIME")  # the counts: monsters killed of the map's, its pickups
                            #   taken of them, the time (minutes:seconds), a row each
STAT_ROW = 64               #   from this row (the digits' cells'),
STAT_STEP = 18              #   this many apart,
STAT_X = 32                 #   their labels' column,
STAT_A = 116                #   the first number's two digits (right-aligned),
STAT_SEP = 140              #   the / (the time's :) between,
STAT_B = 152                #   and the second's (left-aligned; the seconds' two)

# ---- the notices: before EXTRA RAM turns on, an image bank each (the screen, lines 0-199).
# EXTRA RAM (docs/extended-ram.md) is the top of the BIOS's battery-backed store, past the
# Phone Book's entries: XRAM_START up to the store's signature.
XRAM_START = 0xF300
NOTICE_INFO = (             # the Phone Book's entries end below it: nothing of theirs is touched
    "THE GAME USES SPARE SPACE IN",
    "THE CONSOLE MEMORY BESIDE THE",
    "PHONE BOOK: ENOUGH FOR TWO",
    "PLAYERS: YOUR ENTRIES ARE",
    "NOT TOUCHED",
    "",
    "IF THE CONSOLE LOSES POWER",
    "WHILE IT IS ON THE PHONE BOOK",
    "AND SAVES MIGHT BE LOST",
    "",
    "A:TURN IT ON      B:CANCEL",
)
NOTICE_LINK = (             # 2 PLAYERS: waiting for the other console
    "JOIN THE TWO CONSOLES WITH THE",
    "LINK CABLE AND CHOOSE 2 PLAYERS",
    "ON BOTH: EACH NEEDS EXTRA RAM",
    "",
    "WAITING FOR THE OTHER PLAYER",
    "",
    "",
    "",
    "",
    "",
    "B:CANCEL",
)
NOTICE_ERASE = (            # they reach into it (or the store isn't as expected)
    "YOUR PHONE BOOK FILLS THE",
    "SPACE THE GAME NEEDS",
    "",
    "A:ERASES ALL ITS ENTRIES AND",
    "TURNS EXTRA RAM ON",
    "",
    "IF THE CONSOLE LOSES POWER",
    "WHILE IT IS ON SAVES MIGHT",
    "BE LOST",
    "",
    "A:ERASE        B:KEEP IT",
)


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


def music(tune: str = "theme") -> list[tuple[int, int]]:
    """music/<tune>.txt as (ticks, time constant; 0 for a rest)."""
    tempo, out = 8, []
    for ln in (MUSIC / f"{tune}.txt").read_text().splitlines():
        ln = ln.split(";")[0].split()
        if ln[:1] == ["tempo"]:
            tempo = int(ln[1])
            continue
        for name, eighths in zip(ln[::2], ln[1::2]):
            ticks = int(eighths) * tempo
            if not 0 < ticks < 256:
                sys.exit(f"{tune}.txt: {name} {eighths}: a note is 1-255 ticks")
            out.append((ticks, 0 if name == "R" else note_constant(name)))
    if not out:
        sys.exit(f"{tune}.txt: no notes")
    return out


def tune_starts() -> list[int]:
    """Each tune's first note's offset in `music`: 3 bytes a note, 3 more for its end."""
    out, at = [], 0
    for t in TUNES:
        out.append(at)
        at += 3 * len(music(t)) + 3
    return out


def tune_lines() -> list[str]:
    assert sum(3 * len(music(t)) + 3 for t in TUNES) <= MAP_WINDOW + 0x2000 - MUSIC_AT, "the music outgrows a map's bank"
    assert MAP_WINDOW + MAP_THINGS + 1 + 3 * MAX_THINGS <= COLS_AT and COLS_AT + 256 <= MUSIC_AT
    out = []
    for t, start in zip(TUNES, tune_starts()):
        out.append(f"; music/{t}.txt")
        out += [f"        .db {ticks}, ${n >> 8:02X}, ${n & 0xFF:02X}" for ticks, n in music(t)]
        out.append(f"        .db 0, ${start >> 8:02X}, ${start & 0xFF:02X}")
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


def read_wall(path: Path) -> list[list[int]] | tuple[int, int]:
    """A wall file: a texture (read_art), or a shade, the one line `shade L D`: pen L on the
    light side, D on the dark."""
    lines = [ln.split() for ln in path.read_text().splitlines() if ln.strip() and not ln.startswith(";")]
    if lines and lines[0][:1] == ["shade"]:
        if len(lines) != 1 or len(lines[0]) != 3 or any(c not in PENS for c in lines[0][1:]):
            sys.exit(f"{path.name}: a shade is one line, `shade L D`, L and D each . - + or #")
        return PENS[lines[0][1]], PENS[lines[0][2]]
    return read_art(path, TEX_W, TEX_H)


def wall_files() -> list[list[list[int]] | tuple[int, int]]:
    """art/wall1.txt, wall2.txt ... (the map's '#' and 1-9), until one is missing: each a
    texture or a shade (read_wall). wall1.txt, the title's brick, is a texture."""
    out = []
    while (ART / f"wall{len(out) + 1}.txt").exists():
        out.append(read_wall(ART / f"wall{len(out) + 1}.txt"))
    if not out or isinstance(out[0], tuple):
        sys.exit("no textures: art/wall1.txt is the first, and a texture")
    if len(out) > 9:
        sys.exit("at most 9 walls: art/wall1.txt to wall9.txt")
    return out


def walls() -> list[list[list[int]]]:
    """The textured walls, in file order: wall types 1 .., each with its strips."""
    return [w for w in wall_files() if not isinstance(w, tuple)]


def shades() -> list[tuple[int, int]]:
    """The shades (light pen, dark pen), in file order: wall types EXIT_TYPE + 1 .., with no
    strips of their own: they copy type 1's through a pen map that makes every pen theirs."""
    return [w for w in wall_files() if isinstance(w, tuple)]


def wall_types() -> list[int]:
    """By wall file (art/wall<n>.txt, n from 1): its wall type, the map cell's value. The
    textures take 1 .. (before the door's, so adding a shade moves no other type), the
    shades EXIT_TYPE + 1 .."""
    out, tex, shade = [], 0, 0
    for w in wall_files():
        if isinstance(w, tuple):
            shade += 1
            out.append(exit_type() + shade)
        else:
            tex += 1
            out.append(tex)
    return out


def pen_map(pens: list[int]) -> int:
    """A DMPL byte: pen p becomes pens[p] (bits 2p + 1 .. 2p)."""
    return sum(q << (2 * p) for p, q in enumerate(pens))


PEN_LIGHT = pen_map([0, 1, 2, 3])   # src/hw.s's: pens as they are
PEN_DARK = pen_map([0, 2, 3, 3])    #   and each one darker but 0


def wall_draw() -> list[int]:
    """By wall type from 1 (textures, door, frame, exit, shades), 2 bytes: the pen maps for
    its light side and its dark side (its strips are by column: col_strips)."""
    out = []
    for _ in textures():
        out += [PEN_LIGHT, PEN_DARK]
    for light, dark in shades():
        out += [pen_map([light] * 4), pen_map([dark] * 4)]
    return out


def texture_names() -> list[str]:
    """The art behind each texture with strips (textures()), by type from 1."""
    walls = [f"wall{k}" for k, w in enumerate(wall_files(), 1) if not isinstance(w, tuple)]
    return walls + ["door", "frame", "exit"]


COLOUR_AREA = re.compile(r"(\d+)(?:-(\d+))?:(\d+)(?:-(\d+))?=(\S+)")   # u-u:v-v=ramp


def art_colours(name: str, art: list[list[int]]) -> list[list[str]]:
    """The ramp colour/colours.txt gives each pixel of texture `name` (art: its pens, [v][u]),
    from its first `art` line whose pattern names it: the line's ramp, or its pen's own
    (`+=ramp`), or an area's (`u0-u1:v0-v1=ramp`, texel columns and rows, the last that
    holds it). tools/colour.py reads the file in full, and checks it."""
    for line in COLOURS.read_text().splitlines():
        f = line.split("#", 1)[0].split()
        if len(f) >= 3 and f[0] == "art" and fnmatch.fnmatchcase(name, f[1]):
            pens, areas = [f[2]] * 4, []
            for o in f[3:]:
                pen, _, ramp = o.partition("=")
                if pen in ".-+#":
                    pens[".-+#".index(pen)] = ramp
                elif m := COLOUR_AREA.fullmatch(o):
                    u0, u1, v0, v1 = (int(g) if g else None for g in m.groups()[:4])
                    areas.append((u0, u1 if u1 is not None else u0, v0, v1 if v1 is not None else v0, m[5]))
            out = [[pens[pen] for pen in row] for row in art]
            for u0, u1, v0, v1, ramp in areas:
                for v in range(v0, v1 + 1):
                    for u in range(u0, u1 + 1):
                        if v < len(out) and u < len(out[v]):
                            out[v][u] = ramp
            return out
    return [[""] * len(row) for row in art]


def tex_columns() -> tuple[list[tuple[list[int], str]], list[list[int]]]:
    """The texel columns with strips, each once: (pens top first, their pixels' ramps by
    colour/colours.txt) in the order they first appear; and by texture type from 1, each of
    its TEX_W columns' place in that list. Two columns are one when their pens and their
    ramps are the same."""
    columns, where, places = [], {}, []
    for tex, name in zip(textures(), texture_names()):
        colours = art_colours(name, tex)
        places.append([])
        for u in range(TEX_W):
            pens = [tex[v][u] for v in range(TEX_H)]
            ramps = [colours[v][u] for v in range(TEX_H)]
            key = (tuple(pens), tuple(ramps))
            if key not in where:
                where[key] = len(columns)
                columns.append((pens, ramps))
            places[-1].append(where[key])
    return columns, places


def tex_sets() -> int:
    """The textures' sets of strips: TEX_W columns each, SET_BANKS image banks."""
    return -(-len(tex_columns()[0]) // TEX_W)


def col_strips() -> tuple[list[int], list[int]]:
    """By `texcols` byte (8 * (type - 1) + u: textures, then shades, whose columns are type
    1's), where its column's strips are: the DMBR of their first image bank (col_bank), and
    their first line (col_line; half-height h's is strip_line[h] more)."""
    _, places = tex_columns()
    places += [places[0]] * len(shades())
    assert len(places) * TEX_W <= 128, "the types outgrow col_bank"
    flat = [c for p in places for c in p]
    return ([tex_bank() // 2 + (c // TEX_W) * SET_BANKS for c in flat],
            [(c % TEX_W) * RAY_W for c in flat])


def textures() -> list[list[list[int]]]:
    """Every texture with strips, by type from 1: the walls, then the door (DOOR_TYPE), then the
    door's frame (FRAME_TYPE: the walls beside a door, seen from its cell), then the exit's
    (EXIT_TYPE). None uses pen 0: the dark side's pen map (PEN_DARK) keeps pen 0 as it is."""
    out = walls() + [read_art(ART / f"{n}.txt", TEX_W, TEX_H) for n in ("door", "frame", "exit")]
    if any(0 in row for tex in out for row in tex):
        sys.exit("a wall or door texture uses pen 0 ('.'): the dark side can't darken it")
    return out


def door_type() -> int:
    return len(walls()) + 1


def exit_type() -> int:
    return len(walls()) + 3


class Map:
    """A map: the cells the rays see, the cells walking sees (row-major, index y * 16 + x),
    the monsters and the things, scenery and pickups (x and y cells, type each, in reading
    order)."""

    def __init__(self, cells: list[int], solid: list[int], monsters: list[tuple[int, int, int]],
                 things: list[tuple[int, int, int]], doors: list[int], locks: int = 0,
                 start: tuple[int, int, int] | None = None):
        self.cells, self.solid, self.doors = cells, solid, doors
        self.monsters, self.things = monsters, things
        self.locks = locks          # bit n: door n is locked (an 'L')
        self.start = start          # where the player starts: x and y cells, angle (or None)


def sprite_art() -> list[list[list[int]]]:
    """art/sprite1.txt, sprite2.txt ...: by sprite type, from 1, until one is missing; then
    the monster's frames, art/monster1.txt .. (types mon_type() ..), the pickups, and the
    other player (co-op)."""
    out = []
    while (ART / f"sprite{len(out) + 1}.txt").exists():
        out.append(read_art(ART / f"sprite{len(out) + 1}.txt", SPR_W, SPR_H))
    for name, *_ in MON_KINDS:
        for f in range(1, MON_FRAMES + 1):
            out.append(read_art(ART / f"{name}{f}.txt", SPR_W, SPR_H))
    for name in PICK_ART:
        out.append(read_art(ART / f"{name}.txt", SPR_W, SPR_H))
    out.append(read_art(ART / f"{PLAYER_ART}.txt", SPR_W, SPR_H))
    return out


def mon_type() -> int:
    """The monster's first frame's sprite type: after the sprite<n>.txt types (then the
    monsters' frames, the pickups and the player)."""
    return len(sprite_art()) - (MON_FRAMES * len(MON_KINDS) + len(PICK_ART) + 1) + 1


def pick_type() -> int:
    """The first pickup's sprite type (the health pack's; the ammunition's after it)."""
    return mon_type() + MON_FRAMES * len(MON_KINDS)


def sets_of(t: int) -> int:
    """Image banks sprite type t's strips take."""
    return SET_BANKS


def spr_bases() -> list[int]:
    """By sprite type from 1: the DMBR of its first strips."""
    out, bank = [], spr_bank()
    for t in range(1, len(sprite_art()) + 1):
        out.append(bank // 2)
        bank += 2 * sets_of(t)
    return out


def tex_bank() -> int:
    """The first strips' cart bank: after the maps' banks, on an image bank (even)."""
    bank = MAP_BANK + len(load_maps())
    return bank + (bank & 1)


class MapError(Exception):
    """A map that breaks a rule: the message names the file and the row (of the 16)."""


def parse_map(name: str, text: str) -> Map:
    """One map's text (maps/<name>, '; ' lines comments): 16 rows of 16 cells. Raises
    MapError. The level editor (editor/src/rules.rs) checks the same rules with the same
    messages."""
    types = wall_types()
    sprite_types = mon_type() - 1
    rows = [ln.rstrip("\n") for ln in text.splitlines()
            if ln.strip() and not ln.startswith(";")]
    if len(rows) != 16 or any(len(r) != 16 for r in rows):
        raise MapError(f"{name}: want 16 rows of 16 cells")
    cells, solid, monsters, things, doors, locks, start = [], [], [], [], [], 0, None
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if "a" <= ch <= "i":
                t = ord(ch) - ord("a") + 1
                if t > sprite_types:
                    raise MapError(f"{name}:{y + 1}: sprite type {t} has no art/sprite{t}.txt")
                things.append((x, y, t))
                v = 0
            elif ch in "".join(k[1] for k in MON_KINDS):
                kind = [k[1] for k in MON_KINDS].index(ch)
                monsters.append((x, y, mon_type() + MON_FRAMES * kind))
                v = 0
            elif ch in "+*K":
                things.append((x, y, pick_type() + "+*K".index(ch)))
                v = 0
            elif ch in "DL":
                if x in (0, 15) or y in (0, 15):
                    raise MapError(f"{name}:{y + 1}: no doors in the border")
                v = DOOR_CELL + len(doors)
                if ch == "L":
                    locks |= 1 << len(doors)
                doors.append(y * 16 + x)
            elif ch == ".":
                v = 0
            elif ch in STARTS:
                if start:
                    raise MapError(f"{name}:{y + 1}: a second start")
                start, v = (x, y, STARTS[ch]), 0
            elif ch == "X":
                v = exit_type()
            elif ch == "#" or ch.isdigit() and ch != "0":
                n = 1 if ch == "#" else int(ch)
                if n > len(types):
                    raise MapError(f"{name}:{y + 1}: wall type {n} has no art/wall{n}.txt")
                v = types[n - 1]
            else:
                raise MapError(f"{name}:{y + 1}: bad cell {ch!r}")
            if v == 0 and (x in (0, 15) or y in (0, 15)):
                raise MapError(f"{name}:{y + 1}: the border must be wall (the rays stop there)")
            cells.append(v)
            solid.append(v or (1 if "a" <= ch <= "i" else 0))
    if len(monsters) > MAX_MONSTERS:
        raise MapError(f"{name}: {len(monsters)} monsters, at most {MAX_MONSTERS}")
    if len(things) > MAX_THINGS:
        raise MapError(f"{name}: {len(things)} things (sprites and pickups), at most {MAX_THINGS}")
    if len(doors) > MAX_DOORS:
        raise MapError(f"{name}: {len(doors)} doors, at most {MAX_DOORS}")
    wall = lambda i: 0 < cells[i] < DOOR_CELL
    for i in doors:             # set into its cell: a ray enters only by the open faces
        if not (wall(i - 16) and wall(i + 16) or wall(i - 1) and wall(i + 1)):
            raise MapError(f"{name}:{i // 16 + 1}: a door needs walls on two opposite sides")
    return Map(cells, solid, monsters, things, doors, locks, start)


def level_problem(name: str, m: Map) -> str | None:
    """Why map `name` can't be a level (in LEVELS), or None."""
    if not m.start or exit_type() not in m.cells:
        return f"{name}.txt: a level needs a start (^ > v <) and an exit (X)"
    return None


def map_paths() -> list[Path]:
    """The maps: maps/*.txt but the level list (LEVELS_FILE)."""
    return [p for p in sorted(MAPS.glob("*.txt")) if p != LEVELS_FILE]


def load_maps() -> dict[str, Map]:
    """Every maps/*.txt (parse_map)."""
    maps = {}
    for path in map_paths():
        try:
            maps[path.stem] = parse_map(path.name, path.read_text())
        except MapError as e:
            sys.exit(str(e))
    if not maps:
        sys.exit("no maps in maps/")
    for name, *_ in LEVELS:
        if name not in maps:
            sys.exit(f"levels.txt: no maps/{name}.txt")
        if level_problem(name, maps[name]):
            sys.exit(level_problem(name, maps[name]))
    assert TITLE_LIST_ROW + TITLE_LIST_STEP * (len(LEVELS) + len(TITLE_OPTIONS)) <= TITLE_HINT_ROW
    return maps


def pack(pens: list[int]) -> bytes:
    """Pens, top first, into image bank bytes: 4 pixels a byte, the top one in bits 7-6."""
    return bytes((pens[i] << 6) | (pens[i + 1] << 4) | (pens[i + 2] << 2) | pens[i + 3]
                 for i in range(0, len(pens), 4))


def strip(h: int, column: list[int]) -> list[int]:
    """A whole column's pens: rows 0-159 of a screen column with a wall of half-height h
    (rows 80-h to 80+h, past the screen's edges when h > 80) showing the texel column
    `column` (TEX_H pens, top first); ceiling pen 0 above, floor pen 1 below. (The strips
    keep only the rows of it the view shows of the wall: `seen`.)"""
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
    return pens


def seen(h: int, pens: list[int]) -> list[int]:
    """The rows of a whole column (`strip`, `sprite_strip`) the view shows of a wall or
    sprite of half-height h: screen rows HORIZON - n .. HORIZON + n - 1, n = min(h, MAX_HALF)."""
    n = min(h, MAX_HALF)
    return pens[STRIP_HORIZON - n:STRIP_HORIZON + n]


def pair_pens(p: int, column_of) -> list:
    """Strip line p's (1-64) pixels, as many as it uses: half-height p's seen rows from row
    0, then 128 - p's from row 2p (p 64: alone). column_of(h) gives a half-height's whole
    column (`strip`: of pens, or of anything a texel column holds, as tools/colour.py's)."""
    pens = seen(p, column_of(p))
    if p < PAIRS:
        pens += seen(2 * PAIRS - p, column_of(2 * PAIRS - p))
    assert len(pens) <= LINE * 4
    return pens


def pair_line(p: int, column_of) -> bytes:
    """Strip line p (pair_pens), packed, its unused rows pen 0."""
    pens = pair_pens(p, column_of)
    return pack(pens + [0] * (LINE * 4 - len(pens)))


def strip_place(h: int) -> tuple[int, int, int]:
    """Where half-height h's strips are (h 1-127; 0: none): the image bank after the
    type's first, the line (texel column 0's; u's is + 2u) and the first row."""
    if h == 0:
        return 0, 0, 0
    p = h if h <= PAIRS else 2 * PAIRS - h
    return (p - 1) // 16, ((p - 1) % 16) * 16, 0 if h <= PAIRS else 2 * p


def strip_bank(columns: list[list[int] | None], part: int) -> bytes:
    """Image bank `part` (0-3) of a set of TEX_W texel columns (tex_columns; None: none, pen
    0): pairs 16 * part + 1 .. + 16, each 16 lines: column k at lines 2k and 2k+1 (the ray's
    two screen columns). Light side only: the dark side is the pen map PEN_DARK's as it
    copies."""
    out = bytearray()
    for p in range(16 * part + 1, 16 * part + 17):
        for column in columns:
            if column is None:
                out += bytes(LINE * RAY_W)
                continue
            out += pair_line(p, lambda h: strip(h, column)) * RAY_W
    assert len(out) == IMAGE
    return bytes(out)


def sprite_strip(h: int, column: list[int]) -> list[int]:
    """A sprite's line: rows 80-h to 80+h show the art column (SPR_H pens), the rest pen 0,
    which a transparent copy leaves out."""
    pens = []
    for y in range(LINE * 4):
        if STRIP_HORIZON - h <= y < STRIP_HORIZON + h and y < 2 * STRIP_HORIZON:
            pens.append(column[math.floor((y - (STRIP_HORIZON - h) + 0.5) * SPR_H / (2 * h))])
        else:
            pens.append(0)
    return pens


def sprite_bank(art: list[list[int]], part: int) -> bytes:
    """Image bank `part` (0-3) of a sprite type: as strip_bank, art column u at 2u, 2u+1."""
    out = bytearray()
    for p in range(16 * part + 1, 16 * part + 17):
        for u in range(SPR_W):
            column = [art[v][u] for v in range(SPR_H)]
            out += pair_line(p, lambda h: sprite_strip(h, column)) * RAY_W
    assert len(out) == IMAGE
    return bytes(out)


def spr_bank() -> int:
    """The first sprite image bank's cart bank: after the wall strips."""
    return tex_bank() + tex_sets() * SET_BANKS * 2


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
    text("A:EXIT", 0, HUD_EXIT_ROW, PROMPT_W)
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
    assert HUD_EXIT_ROW + HUD_H <= 4 * (SECURITY_GAP % LINE), "the HUD reaches the security byte"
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


def guns() -> list[list[list[int]]]:
    """art/gun1.txt (held) and gun2.txt (firing): GUN_W x GUN_H, '.' see-through, and drawn
    through PEN_GUN, so '-' shows white."""
    return [read_art(ART / f"gun{k}.txt", GUN_W, GUN_H) for k in (1, 2)]


def icon_image() -> bytes:
    """The icon's image bank: the menu icon (art/icon.txt) at lines 0-63, rows 0-63, one
    line a picture column; the gun's frames at lines GUN_LINE + GUN_W * frame .., rows 0 ..;
    and the view's ceiling and floor at lines 0-199, rows BG_ROW .., which `draw` copies
    where walls shrank, many columns at once."""
    icon = read_art(ICON, 64, 64)
    gun = guns()
    assert BG_ROW >= max(64, GUN_H) and BG_ROW + VIEW_H <= LINE * 4
    assert GUN_LINE >= 64 and GUN_LINE + 2 * GUN_W <= IMAGE // LINE
    out = bytearray()
    for x in range(IMAGE // LINE):
        f, gx = divmod(x - GUN_LINE, GUN_W)
        if x < 64:
            pens = [icon[y][x] for y in range(64)]
        elif 0 <= f < 2:
            pens = [gun[f][y][gx] for y in range(GUN_H)] + [0] * (64 - GUN_H)
        else:
            pens = [0] * 64
        pens += [0] * (BG_ROW - 64)
        pens += ([0] * HORIZON + [1] * (VIEW_H - HORIZON)) if x < RAYS * RAY_W else [0] * VIEW_H
        out += pack(pens + [0] * (LINE * 4 - len(pens)))
    return bytes(out)


def title_image() -> bytes:
    """The title screen's image bank: lines 0-199 the screen (rows 0-159): a band of brick
    (art/wall1.txt) above and below, GAME_NAME large, the levels (LEVELS) numbered, and how
    to start; the cursor, an arrow, at lines TITLE_CURSOR_LINE .., rows 0 ...; pen 3 the
    ground, the text pen 0."""
    img = banded()
    text = lambda t, x, row, scale: draw_text(img, t, x, row, scale)
    # the name 3 times the font, or twice when it doesn't fit so (COMPLETE FPS), centred on
    # the rows the larger would take
    scale = 3 if text_width(GAME_NAME, 3) <= SCREEN_W - 8 else 2
    row = TITLE_NAME_ROW + (5 * 3 - 5 * scale) // 2
    text(GAME_NAME, (SCREEN_W - text_width(GAME_NAME, scale)) // 2, row, scale)
    for k, (_, name, _) in enumerate(LEVELS):
        text(f"{k + 1} {name}", TITLE_LIST_X, TITLE_LIST_ROW + TITLE_LIST_STEP * k, 2)
    for k, name in enumerate(TITLE_OPTIONS):
        text(name, TITLE_LIST_X, TITLE_LIST_ROW + TITLE_LIST_STEP * (len(LEVELS) + k), 2)
    for k, word in enumerate(TITLE_WORDS):
        text(word, TITLE_WORD_LINE, 12 * k, 2)
    hint = "A:START"
    text(hint, (SCREEN_W - text_width(hint, 2)) // 2, TITLE_HINT_ROW, 2)
    for x in range(TITLE_CURSOR_W):         # the cursor: an arrow pointing right
        reach = TITLE_CURSOR_H // 2 - abs(x - TITLE_CURSOR_W // 2) if x >= TITLE_CURSOR_W // 2 else TITLE_CURSOR_H // 2
        for y in range(TITLE_CURSOR_H):
            if x < TITLE_CURSOR_W // 2:
                if 3 <= y < TITLE_CURSOR_H - 3:
                    img[TITLE_CURSOR_LINE + x][y] = 0
            elif abs(y - (TITLE_CURSOR_H - 1) / 2) <= reach:
                img[TITLE_CURSOR_LINE + x][y] = 0
    return packed(img)


def banded() -> list[list[int]]:
    """A screen's image, by [line][row]: pen 3, with a band of brick (art/wall1.txt) above
    and below, as the title's."""
    img = [[3] * (LINE * 4) for _ in range(IMAGE // LINE)]
    brick = walls()[0]
    for x in range(SCREEN_W):
        for y in range(TEX_H):
            img[x][y] = img[x][SCREEN_H - TEX_H + y] = brick[y][x % TEX_W]
    return img


def draw_text(img: list[list[int]], t: str, x: int, row: int, scale: int) -> None:
    """Text in art/font.txt's glyphs into img at line x, row `row`, `scale` times their
    size, in pen 0."""
    font = read_font()
    for c in t:
        if c != " ":
            for gy, grow in enumerate(font[c]):
                for gx, g in enumerate(grow):
                    if g == "#":
                        for dy in range(scale):
                            for dx in range(scale):
                                img[x + scale * gx + dx][row + scale * gy + dy] = 0
        x += 6 * scale


def text_width(t: str, scale: int) -> int:
    return 6 * scale * len(t) - scale


def packed(img: list[list[int]]) -> bytes:
    out = bytearray()
    for line in img:
        out += pack(line)
    assert len(out) == IMAGE
    return bytes(out)


def notice_image(lines: tuple[str, ...], head: str = "EXTRA RAM", spare=None) -> bytes:
    """A notice's image bank: `head` large, then `lines`, between the title's brick; and
    `spare(img)` draws in its spare rows (BLOCK_ROW ..)."""
    img = banded()
    draw_text(img, head, (SCREEN_W - text_width(head, 2)) // 2, 22, 2)
    for k, ln in enumerate(lines):
        assert text_width(ln, 1) <= SCREEN_W - 8, ln
        draw_text(img, ln, 4, 42 + 9 * k, 1)
    assert 42 + 9 * len(lines) <= SCREEN_H - TEX_H
    if spare:
        spare(img)
    return packed(img)


def centred(t: str, scale: int) -> int:
    return (SCREEN_W - text_width(t, scale)) // 2


def block(row: int) -> int:
    """Where screen row `row` of a card's or intermission's block is in its image."""
    assert BOARD_ROW <= row < BOARD_ROW + BOARD_H
    return row - BOARD_ROW + BLOCK_ROW


def card_num_x() -> int:
    """The card's level number's digit cell's column: after "LEVEL ", centred with it."""
    return centred("LEVEL 0", 2) + 6 * 2 * 6 - 1


def names(img: list[list[int]]) -> None:
    """NOTICE_INFO's spare rows: each level's name, 3 times the font, centred in the screen's
    width, at rows BLOCK_ROW + NAME_STEP * k .."""
    assert NAME_STEP * MAX_LEVELS <= LINE * 4 - BLOCK_ROW and 5 * 3 <= NAME_STEP
    for k, (_, name, _) in enumerate(LEVELS):
        draw_text(img, name, centred(name, 3), BLOCK_ROW + NAME_STEP * k, 3)


def card_block(img: list[list[int]]) -> None:
    """NOTICE_LINK's spare rows: the card's block, "LEVEL" (the number drawn after it) and
    "A:PLAY"."""
    draw_text(img, "LEVEL", centred("LEVEL 0", 2), block(CARD_NUM_ROW + 3), 2)
    draw_text(img, "A:PLAY", centred("A:PLAY", 2), block(HINT_ROW), 2)


def stats_block(img: list[list[int]]) -> None:
    """NOTICE_ERASE's spare rows: the intermission's block, "COMPLETE", the counts' labels,
    the / between their numbers (the time's :), and "A:GO ON"."""
    draw_text(img, "COMPLETE", centred("COMPLETE", 2), block(INTER_HEAD_ROW), 2)
    for k, label in enumerate(STATS):
        row = block(STAT_ROW + STAT_STEP * k + 3)
        draw_text(img, label, STAT_X, row, 2)
        if label == "TIME":
            draw_text(img, ":", STAT_SEP + 1, row, 2)
        else:                       # a slash, 10 by 10, as the font's at twice its size
            for y in range(10):
                x = (9 - y) * 8 // 9
                img[STAT_SEP + 1 + x][row + y] = img[STAT_SEP + 2 + x][row + y] = 0
    assert STAT_X + text_width(max(STATS, key=len), 2) < STAT_A
    assert STAT_A + 24 <= STAT_SEP and STAT_SEP + 12 <= STAT_B and STAT_B + 24 <= SCREEN_W
    draw_text(img, "A:GO ON", centred("A:GO ON", 2), block(HINT_ROW), 2)


def title_bank() -> int:
    """The title screen's image bank's cart bank: after the sprites' strips."""
    return spr_bank() + 2 * sum(sets_of(t) for t in range(1, len(sprite_art()) + 1))


def strip_banks() -> list[tuple[int, bytes]]:
    """(cart bank, 16 KiB) for every strips' image bank: by set of texel columns, then part; then by
    sprite type, then part; then the HUD's and the icon's."""
    out = []
    bank = tex_bank()
    columns = [pens for pens, _ in tex_columns()[0]]
    columns += [None] * (tex_sets() * TEX_W - len(columns))
    for k in range(0, len(columns), TEX_W):
        for part in range(SET_BANKS):
            out.append((bank, strip_bank(columns[k:k + TEX_W], part)))
            bank += 2
    for t, art in enumerate(sprite_art(), 1):
        for part in range(sets_of(t)):
            out.append((bank, sprite_bank(art, part)))
            bank += 2
    out.append((hud_bank(), hud_image()))
    out.append((ICON_BANK, icon_image()))
    out.append((title_bank(), title_image()))
    out.append((title_bank() + 2, notice_image(NOTICE_INFO, spare=names)))
    out.append((title_bank() + 4, notice_image(NOTICE_ERASE, spare=stats_block)))
    out.append((title_bank() + 6, notice_image(NOTICE_LINK, "2 PLAYERS", spare=card_block)))
    return out


def last_bank() -> int:
    """The last cart bank: the last notice's."""
    return title_bank() + 7


def chip() -> str:
    """The smallest cart that holds every bank ($20 up)."""
    banks = last_bank() - 0x20 + 1
    for name, size in (("256K", 32), ("512K", 64), ("1M", 128), ("2M", 224)):
        if banks <= size:
            return name
    sys.exit(f"the strips outgrow a 2M cart by {banks - 224} banks: each map in maps/ takes a "
             f"bank before them (test maps too), and each wall texture 8")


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
        f"MAX_HALF = {MAX_HALF}                  ; the tallest half-wall the screen shows",
        f"WALK = {WALK}                      ; walking speed, 1/256 cells a tick",
        f"TURN = {TURN}                       ; turning speed, 1/256 turns a tick",
        f"RADIUS = ${RADIUS:02X}                   ; the player's distance from walls, 1/256 cells",
        f"TEX_W = {TEX_W}                      ; texel columns across a wall",
        f"TEX_H = {TEX_H}                     ; texel rows up it (and the title's brick bands' rows)",
        f"TEXTURES = {types}                   ; textures: the wall types (art/wall1.txt ...),",
        f"DOOR_TYPE = {door_type()}                  ;   then the door's (art/door.txt)",
        f"FRAME_TYPE = {door_type() + 1}                 ;   and its frame's (art/frame.txt),",
        f"EXIT_TYPE = {exit_type()}                  ;   and the exit's, a wall (art/exit.txt)",
        f"TEX_IMAGE = ${tex_bank() // 2:02X}                ; DMBR of the first strips (col_bank says whose);",
        f"SET_BANKS = {SET_BANKS}                  ;   each set of TEX_W columns takes SET_BANKS image banks, 16 pairs each",
        f"PAIRS = {PAIRS}                     ; half-heights h and 2 * PAIRS - h share a strip line",
        f"BG_IMAGE = ${ICON_BANK // 2:02X}                ; the ceiling and floor: image bank BG_IMAGE,",
        f"BG_ROW = {BG_ROW}                    ;   lines 0-199, rows BG_ROW + screen row",
        f"ICON_BANK = ${ICON_BANK:02X}               ; the menu icon (art/icon.txt): its cart bank",
        f"GUN_RAY = {RAYS // 2 - GUN_W // (2 * RAY_W)}                   ; the gun: the first ray it covers,",
        f"GUN_RAYS = {GUN_W // RAY_W}                  ;   the rays it covers,",
        f"GUN_ROW = {VIEW_H - GUN_H}                  ;   its top screen row, GUN_H rows,",
        f"GUN_H = {GUN_H}",
        f"GUN_LINE = {GUN_LINE}                  ;   its frames from this line of BG_IMAGE,",
        f"GUN_W = {GUN_W}                     ;   GUN_W lines each",
        f"GUN_FLASH = {GUN_FLASH}                  ; ticks the firing frame shows after a shot",
        f"SPR_IMAGE = ${spr_bank() // 2:02X}                ; DMBR of the first sprite strips (type 1),",
        f"                                ;   SET_BANKS image banks a type",
        f"SPR_W = {SPR_W}                      ; sprite art columns",
        f"MAX_MONSTERS = {MAX_MONSTERS}               ; monsters in a map, at most",
        f"MAX_THINGS = {MAX_THINGS}                ; things (scenery, pickups) in a map, at most",
        f"VIEW_SLOTS = {VIEW_SLOTS}                 ; things and monsters on the view at once",
        f"MIN_DEPTH = ${MIN_DEPTH:02X}                ; a sprite nearer than this isn't drawn",
        f"GAME_MAP = ${MAP_WINDOW:04X}              ; the level's map, its bank at MMU4 (GAME_BANK)",
        f"MAP_SOLID = 256                 ; a map's cells walking sees, after the rays' cells",
        f"MAP_MONS = {MAP_MONS}                ; and its monsters: a count, then x, y cells and type",
        f"MAP_THINGS = {MAP_THINGS}              ; and its things: a count, then x, y cells and type",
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
        f"MON_DAMAGE = {MON_DAMAGE}                  ; a blow's damage (the first kind's)",
        f"MON_FRAMES = {MON_FRAMES}                  ; a monster kind's frames (sprite types),",
        f"MON_KIND_N = {len(MON_KINDS)}                  ; monster kinds: mon_kinds holds each one's",
        "MK_HP = 0                       ;   health,",
        "MK_STEP = 1                     ;   step,",
        "MK_DAMAGE = 2                   ;   and blow's damage",
        f"PICK_TYPE = {pick_type()}                  ; the pickups' sprite types: a health pack,",
        f"PICK_AMMO = {pick_type() + 1}                  ;   a box of ammunition",
        f"PICK_KEY = {pick_type() + 2}                   ;   a key",
        f"PLAYER_TYPE = {pick_type() + len(PICK_ART)}                ; the other player, in co-op (art/{PLAYER_ART}.txt)",
        f"PICK_REACH = ${PICK_REACH:02X}              ; taken this near on both axes",
        f"MAP_LOCKS = {MAP_LOCKS}               ; a map's locked doors (bit n: door n)",
        f"MAP_START = {MAP_START}               ; a map's start: x and y cells, angle",
        f"LEVEL_N = {len(LEVELS)}                    ; the levels (`levels`: each one's map's bank, tune)",
        f"TITLE_TUNE = {TUNES.index(TITLE_TUNE)}                 ; the title's tune (`tunes`)",
        f"TITLE_IMAGE = ${title_bank() // 2:02X}              ; DMBR of the title screen: lines 0-199,",
        f"TITLE_CURSOR_LINE = {TITLE_CURSOR_LINE}       ;   the cursor's lines,",
        f"TITLE_CURSOR_W = {TITLE_CURSOR_W}",
        f"TITLE_CURSOR_H = {TITLE_CURSOR_H}",
        f"TITLE_CURSOR_X = {TITLE_CURSOR_X}            ;   its screen column,",
        f"TITLE_LIST_ROW = {TITLE_LIST_ROW}            ;   and the first level's row,",
        f"TITLE_LIST_STEP = {TITLE_LIST_STEP}           ;   a level's rows",
        f"TITLE_ROWS = {len(LEVELS) + len(TITLE_OPTIONS)}                 ;   rows to choose from: the levels, EXTRA RAM, 2 PLAYERS",
        f"TITLE_WORD_LINE = {TITLE_WORD_LINE}         ;   the words OFF (rows 0-9) and ON (12-21),",
        f"TITLE_WORD_W = {text_width(max(TITLE_WORDS, key=len), 2)}             ;   as wide as the widest,",
        f"TITLE_WORD_X = {TITLE_LIST_X + 6 * 2 * (len(TITLE_OPTIONS[0]) + 1)}            ;   at this screen column after EXTRA RAM",
        f"NOTICE_INFO = ${(title_bank() + 2) // 2:02X}              ; DMBR of the notices: EXTRA RAM turns on,",
        f"NOTICE_ERASE = ${(title_bank() + 4) // 2:02X}             ;   or erasing the Phone Book first,",
        f"NOTICE_LINK = ${(title_bank() + 6) // 2:02X}              ;   and 2 PLAYERS waiting for the other",
        f"BLOCK_ROW = {BLOCK_ROW}               ; the images' spare rows (NOTICE_INFO: the levels' names, a",
        f"NAME_STEP = {NAME_STEP}                ;   level's rows; NOTICE_LINK: the card's block;",
        f"BOARD_ROW = {BOARD_ROW}                ;   NOTICE_ERASE: the intermission's), the block's",
        f"BOARD_H = {BOARD_H}                  ;   screen row and its rows",
        f"CARD_NUM_X = {card_num_x()}              ; the card: the level's number's digit (column, row),",
        f"CARD_NUM_ROW = {CARD_NUM_ROW}",
        f"CARD_NAME_ROW = {CARD_NAME_ROW}             ;   the name's row",
        f"INTER_NAME_ROW = {INTER_NAME_ROW}            ; the intermission: the name's row,",
        f"STAT_ROW = {STAT_ROW}                 ;   the counts' digits' first row,",
        f"STAT_STEP = {STAT_STEP}                ;   rows from one count to the next,",
        f"STAT_A = {STAT_A}                  ;   the first number's two digits' column,",
        f"STAT_B = {STAT_B}                  ;   the second's",
        f"XRAM_START = ${XRAM_START:04X}             ; EXTRA RAM: from here to the store's signature",
        f"HUD_EXIT_ROW = {HUD_EXIT_ROW}             ; the HUD image's \"A:EXIT\" (lines 0 .. PROMPT_W - 1)",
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
        *rows([(2 * o) >> 8 for o in ray_ofs()], 20, ".db", byte),
        "ray_ofs_lo:",
        *rows([2 * o for o in ray_ofs()], 20, ".db", byte),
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
    out += [
        ";; ---- by monster kind (MON_KINDS: its frames MON_TYPE + 4 * kind ..): its health, its",
        ";; step a tick (1/256 cells, each axis), its blow's damage, and a byte unused",
        "mon_kinds:",
        *[f"        .db {hp}, {step}, {dmg}, 0" for _, _, hp, step, dmg in MON_KINDS],
        "",
        ";; ---- by sprite type from 1: the DMBR of its first strips (each type's strips take",
        ";; SET_BANKS image banks)",
        "spr_base:",
        *rows(spr_bases(), 16, ".db", byte),
        "",
        ";; ---- by wall type from 1 (textures, door, frame, exit, then the shades), 2 bytes: its",
        ";; light side's pen map, its dark side's (its strips: col_bank, col_line). A shade copies",
        ";; type 1's strips through a pen map that makes every pen its own.",
        "wall_draw:",
        *rows(wall_draw(), 16, ".db", byte),
        "",
        ";; ---- the music (src/music.s) is in every map's bank, `music` (MUSIC_AT): a map's bank",
        ";; is always at MMU4",
        "tunes:                          ; by tune: its first note's offset in `music`",
        *rows(tune_starts(), 8, ".dw", word),
        "music_wave:                     ; channel 1's: a triangle",
        *rows(triangle(), 16, ".db", byte),
        "",
        ";; ---- the levels (LEVELS), in order: each one's map's bank and its tune (`tunes`)",
        "levels:                         ; (its bank, its tune)",
        *[f"        .db bank(map_{name}), {TUNES.index(tune)}" for name, _, tune in LEVELS],
        "",
        "tables_end:",
        "        .if tables_end > $8000",
        '        .error "the tables outgrow bank $21"',
        "        .endif",
        "",
        ";; ---- the maps, a bank each, all at MAP_WINDOW (GAME_MAP): MMU4 maps the level's",
    ]
    banks, lines = col_strips()
    for k, (name, m) in enumerate(load_maps().items()):
        out += [f";; maps/{name}.txt: 16x16, row-major (y * 16 + x); 0 is empty, 1-9 a wall type",
                f"        .bank ${MAP_BANK + k:02X}",
                f"        .org ${MAP_WINDOW:04X}",
                f"map_{name}:", *rows(m.cells, 16, ".db", byte),
                ";; the cells walking sees: walls and sprites solid",
                *rows(m.solid, 16, ".db", byte),
                ";; the monsters: a count, then x, y (cells) and type for each",
                f"        .db {len(m.monsters)}",
                *[f"        .db {x}, {y}, {t}" for x, y, t in m.monsters],
                f"        .ds {MAP_LOCKS - MAP_MONS - 1 - 3 * len(m.monsters)}, 0",
                f"        .db ${m.locks:02X}                  ; its locked doors (bit n: door n)",
                f"        .db {16 * k}                   ; its minimap's line in the HUD image",
                ";; the doors: a count, then each one's cell (y * 16 + x)",
                f"        .db {len(m.doors)}",
                *[f"        .db ${c:02X}" for c in m.doors],
                f"        .ds {MAP_START - MAP_DOORS - 1 - len(m.doors)}, 0",
                ";; where the player starts: x and y cells, angle (0 0 0: none, the test carts' own)",
                "        .db {}, {}, ${:02X}".format(*(m.start or (0, 0, 0))),
                ";; the things, scenery and pickups: a count, then x, y (cells) and type for each",
                f"        .db {len(m.things)}",
                *[f"        .db {x}, {y}, {t}" for x, y, t in m.things],
                ";; where each texel column's strips are (col_strips), by `texcols` byte: the DMBR",
                ";; of their first image bank, then their first line. The same in every map's bank",
                f"        .org ${COLS_AT:04X}",
                *(["col_bank:"] if k == 0 else []),
                *rows(banks, 16, ".db", byte),
                f"        .org ${COLS_AT + 128:04X}",
                *(["col_line:"] if k == 0 else []),
                *rows(lines, 16, ".db", byte),
                ";; the music (music/<tune>.txt, src/music.s), the tunes one after another (TUNES):",
                ";; a note is its length in ticks, then its time constant (high byte first; 0: a",
                ";; rest); a length of 0: back to the tune's start, the offset after it (a word). The",
                ";; same in every map's bank (the first's has the label), so it plays whichever is at MMU4",
                f"        .org ${MUSIC_AT:04X}",
                *(["music:"] if k == 0 else []),
                *tune_lines(), ""]
    out += [
        ";; The menu icon (with the view's ceiling and floor, ICON_BANK), the HUD's image and the",
        ";; textured strips are binary: out/strips.s, included by each entry file.",
        "",
    ]
    return "\n".join(out)


def strips_stamp() -> str:
    """What the strips are made from: this script, the art (the textures, sprites, monster,
    pickups, font), the maps (the HUD's minimaps) and the colours (which columns are one)."""
    h = hashlib.sha256(Path(__file__).read_bytes())
    for path in sorted(ART.glob("*.txt")) + sorted(MAPS.glob("*.txt")) + [COLOURS]:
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
        ";; Generated by tools/tables.py. First, still in the code's bank: where each half-height's",
        ";; strips are (strip_place), by h: the image bank after the type's first, the line (+ 2u)",
        ";; and the first row.",
        "strip_bank:",
        *rows([strip_place(h)[0] for h in range(MAX_H + 1)], 16, ".db", byte),
        "strip_line:",
        *rows([strip_place(h)[1] for h in range(MAX_H + 1)], 16, ".db", byte),
        "strip_row:",
        *rows([strip_place(h)[2] for h in range(MAX_H + 1)], 16, ".db", byte),
        "",
        ";; Then the textured wall strips, one image bank a file, by",
        ";; absolute path (gcs reads .incbin files from the entry file's folder). Each texel",
        ";; column that differs once, TEX_W a set (tex_columns). A wall's `texcols` byte c (type",
        ";; t, column u: 8 * (t - 1) + u) at half-height h: pair p = h (h <= PAIRS) or",
        ";; 2 * PAIRS - h, image bank col_bank[c] + (p - 1) / 16, lines col_line[c] +",
        ";; ((p - 1) % 16) * 16, + 1, from row 0 (h <= PAIRS) or 2p. Each holds only the",
        ";; rows the view shows of the wall; the dark side is PEN_DARK's as it copies. Sprite",
        ";; types as one set each, art column u at lines + 2u, from spr_base[type].",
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


def editor_rules() -> str:
    """editor/rules.txt: what the level editor (editor/, in Rust) needs of the cart's rules
    beyond the art it reads itself: the map letters, the limits, the levels and the tunes."""
    out = [
        "; Generated by tools/tables.py: the cart's map rules for the level editor (editor/).",
        f"walls {len(wall_files())}",
        f"wall_types {' '.join(str(t) for t in wall_types())}",
        f"exit_type {exit_type()}",
        f"sprites {''.join(chr(ord('a') + t) for t in range(mon_type() - 1))}",
        f"monsters {''.join(k[1] for k in MON_KINDS)}",
        "pickups +*K",
        f"art {' '.join([k[0] + '1' for k in MON_KINDS] + list(PICK_ART))}",
        f"max_monsters {MAX_MONSTERS}",
        f"max_things {MAX_THINGS}",
        f"max_doors {MAX_DOORS}",
        f"max_levels {MAX_LEVELS}",
        f"name_max {NAME_MAX}",
        *[f"level {m} {t} {name}" for m, name, t in LEVELS],
        f"tunes {' '.join(TUNES)}",
    ]
    return "\n".join(out) + "\n"


def main() -> int:
    text = generate()
    rules = editor_rules()
    if "--check" in sys.argv:
        if not TABLES.exists() or TABLES.read_text() != text:
            print("STALE src/tables.s: run python tools/tables.py")
            return 1
        if not EDITOR_RULES.exists() or EDITOR_RULES.read_text() != rules:
            print("STALE editor/rules.txt: run python tools/tables.py")
            return 1
        return 0
    TABLES.write_text(text)
    EDITOR_RULES.write_text(rules)
    ensure_strips()
    return 0


if __name__ == "__main__":
    sys.exit(main())
