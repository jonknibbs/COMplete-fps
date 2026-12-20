"""A model of the cart's ray caster and sprites in the same integer maths: the exact
`heights` bytes (and the rest) for a map and a pose, for scenarios to assert.

    python tools/model.py box 0880 0880 00          # map, x, y (8.8 hex), angle (hex)
    python tools/model.py box 0880 0880 00 --view   # and draw the view in characters
    python tools/model.py box 0880 0880 00 --walk 40       # walk 40 ticks forward first
    python tools/model.py box 0880 0880 00 --walk 40 --back   # or back
    python tools/model.py hall 0480 0380 00 --doors 80     # door 0 half open (dopen, hex)
    python tools/model.py lair 0280 0880 00 --chase 300    # the awake monsters, 300 ticks

Prints the pose, then the 100 `heights` bytes and the 100 `texcols` bytes, each as one hex
string (a scenario's `ram = ["@heights=...", "@texcols=..."]`). A `heights` byte is the
half-height in pixels (bits 0-6) and the shade (bit 7: the ray hit a y-side, a wall face
running east-west); a `texcols` byte the texel column (bits 0-2) and the wall's type less 1
(bits 3-6). The steps follow `cast` in src/cast.s line by line, odd rays between two that
hit the same face averaged as `store` does. A map with monsters or things adds the view's
slots (`project` in src/sprites.s): `sproj`, `sart`, `sorder` and the monsters' `mslot`
(--taken HEX: the things taken, bit n thing n). --chase N wakes every monster and walks it N
ticks at the standing player (`monster` in src/monsters.s), then prints each monster's x and
y (`spx`, `spy`) and the tick each stopped, and places them there.
"""

import sys

import tables as T

SEC = T.sec_table()
SIN = T.sin_table()
OFS = T.ray_ofs()
K = T.ray_k()


def frac(delta: int, f: int) -> int:
    """`frac`: (delta * f) >> 8 as the cart works it out, f 0-255: hi * f + (lo * f >> 8)."""
    return ((delta >> 8) * f + (((delta & 0xFF) * f) >> 8)) & 0xFFFF


def side_pos(delta: int, f: int) -> int:
    """`side_pos`: the first crossing of a ray stepping up; f = 256 - frac, 0 meaning 256."""
    return delta if f == 0 else frac(delta, f)


def along(d: int, s: int) -> int:
    """`along`: the low byte of d * s / 256, as lo(hi(d) * s) + hi(lo(d) * s)."""
    return (((d >> 8) * s) + (((d & 0xFF) * s) >> 8)) & 0xFF


def cast_ray(cells: list[int], px: int, py: int, pa: int, i: int,
             dopen: list[int] | None = None) -> tuple[int, int]:
    ra = (pa * 8 + OFS[i]) & 0xFFFF
    q, r = (ra >> 9) & 3, ra & 511
    fx, fy = px & 0xFF, py & 0xFF
    fxn, fyn = -fx & 0xFF, -fy & 0xFF
    if q == 0:
        dx, dy, sin, cos = SEC[r], SEC[512 - r], SIN[r], SIN[512 - r]
        sx, sy, step_x, step_y = side_pos(dx, fxn), side_pos(dy, fyn), 1, 16
    elif q == 1:
        dx, dy, sin, cos = SEC[512 - r], SEC[r], SIN[512 - r], SIN[r]
        sx, sy, step_x, step_y = frac(dx, fx), side_pos(dy, fyn), -1, 16
    elif q == 2:
        dx, dy, sin, cos = SEC[r], SEC[512 - r], SIN[r], SIN[512 - r]
        sx, sy, step_x, step_y = frac(dx, fx), frac(dy, fy), -1, -16
    else:
        dx, dy, sin, cos = SEC[512 - r], SEC[r], SIN[512 - r], SIN[r]
        sx, sy, step_x, step_y = side_pos(dx, fxn), frac(dy, fy), 1, -16
    idx = ((py >> 8) << 4) | (px >> 8)
    while True:
        if sx < sy:
            sx += dx
            idx += step_x
            v = cells[idx & 0xFF]
            if v >= T.DOOR_CELL:            # `door_x`: set into the cell, a north-south plane
                d = sx - dx
                mid = d + (dx >> 1)
                if mid < sy:
                    f = (fy + (along(mid, sin) if step_y > 0 else -along(mid, sin))) & 0xFF
                    v, f = door(v, f, dopen)
                    if v:
                        d, shade = mid, 0
                        if step_x < 0:
                            f = 255 - f
                        break
                if sx < sy:
                    continue                # out by the far face
                d, shade, v = sy, 0x80, T.door_type() + 1     # the wall beside: the frame
                f = (fx + (along(d, cos) if step_x > 0 else -along(d, cos))) & 0xFF
                if step_y > 0:
                    f = 255 - f
                break
            if v:
                d, shade = sx - dx, 0
                f = (fy + (along(d, sin) if step_y > 0 else -along(d, sin))) & 0xFF
                if step_x < 0:
                    f = 255 - f
                break
        else:
            sy += dy
            idx += step_y
            v = cells[idx & 0xFF]
            if v >= T.DOOR_CELL:            # `door_y`: an east-west plane
                d = sy - dy
                mid = d + (dy >> 1)
                if mid < sx:
                    f = (fx + (along(mid, cos) if step_x > 0 else -along(mid, cos))) & 0xFF
                    v, f = door(v, f, dopen)
                    if v:
                        d, shade = mid, 0x80
                        if step_y > 0:
                            f = 255 - f
                        break
                if not sx < sy:
                    continue                # out by the far face
                d, shade, v = sx, 0, T.door_type() + 1
                f = (fy + (along(d, sin) if step_y > 0 else -along(d, sin))) & 0xFF
                if step_x < 0:
                    f = 255 - f
                break
            if v:
                d, shade = sy - dy, 0x80
                f = (fx + (along(d, cos) if step_x > 0 else -along(d, cos))) & 0xFF
                if step_y > 0:
                    f = 255 - f
                break
        assert 0 <= idx < 256 and sx < 0x10000 and sy < 0x10000, "the ray left the map"
    texcol = (f >> 5) | ((v - 1) << 3)
    if K[i]:
        d = (d - frac(d, K[i])) & 0xFFFF
    return T.hh_of(d) | shade, texcol, idx & 0xFF, f


def signed(v: int) -> int:
    """A word as the cart's signed 16 bits."""
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def neg(v: int, sign: int) -> int:
    return -v & 0xFFFF if sign else v


def placed(sprites: list[tuple[int, int, int]]) -> list[tuple[int, int, int]]:
    """A map's monsters or things (x, y cells, type) where they stand: x and y 8.8, at their
    cells' centres."""
    return [((x << 8) | 0x80, (y << 8) | 0x80, t) for x, y, t in sprites]


def place_one(x: int, y: int, px: int, py: int, pa: int) -> tuple[list[int], int] | None:
    """`place` in src/sprites.s: one sprite at (x, y 8.8) for the pose: its `sproj` bytes
    (half-height, first ray, ray after the last, first ray's place in it) and its depth, or
    None when not seen."""
    r, q = (pa * 8) & 511, pa >> 6
    smag, cmag = SIN[r], SIN[512 - r]
    if q & 1:
        smag, cmag = cmag, smag
    dsg, lsg = [0, 1, 3, 2][q], [1, 3, 2, 0][q]
    dx, dy = signed(x - px), signed(y - py)
    sgn = (dx < 0) | (dy < 0) << 1
    ax, ay = abs(dx), abs(dy)

    def terms(signs: int, xm: int, ym: int) -> int:
        return (neg(frac(ax, xm), signs & 1) + neg(frac(ay, ym), signs & 2)) & 0xFFFF

    depth = terms(sgn ^ dsg, cmag, smag)
    if depth & 0x8000 or not T.MIN_DEPTH <= depth < 0x4000:
        return None
    lat = terms(sgn ^ lsg, smag, cmag)
    lneg, lm = bool(lat & 0x8000), (-lat & 0xFFFF if lat & 0x8000 else lat)
    h, sc = T.hh_of(depth), T.scale_of(depth)
    xoff = ((lm >> 8) * (sc >> 8) << 8) + (lm >> 8) * (sc & 0xFF) \
        + (lm & 0xFF) * (sc >> 8) + (((lm & 0xFF) * (sc & 0xFF)) >> 8)
    if (lm >> 8) * (sc >> 8) >= 0x74 or xoff >= 0x7400:
        return None
    xr = (xoff + 0x80) >> 8
    left = T.RAYS // 2 + (-xr if lneg else xr) - (h >> 1)
    x0, x1 = max(left, 0), min(left + h, T.RAYS)
    if x1 <= 0 or x0 >= x1:
        return None
    return [h, x0, x1, x0 - left], depth


class Placed:
    """What `project` leaves: the view's slots' `sproj` bytes, `sart` and depths, `sorder`,
    and each monster's slot (`mslot`, 0xFF: not on the view)."""

    def __init__(self, proj: list[int], art: list[int], depth: list[int], order: list[int],
                 mslot: list[int]):
        self.proj, self.art, self.depth, self.order, self.mslot = proj, art, depth, order, mslot


def project(monsters: list[tuple[int, int, int]], things: list[tuple[int, int, int]],
            px: int, py: int, pa: int, taken: int = 0) -> Placed:
    """`project` in src/sprites.s: the monsters (x, y 8.8, type), then the things not taken
    (bit n of `taken`, thing n), each seen into the next free slot of VIEW_SLOTS or, all
    full, in place of the farthest (the first of equal depths) when nearer; then `sorder`,
    the slots far to near (an empty slot depth 0, equal depths in slot order)."""
    n = T.VIEW_SLOTS
    proj, art, depth = [0] * (4 * n), [0] * n, [0] * n
    mslot = [0xFF] * (T.MAX_MONSTERS + 1)
    fill = 0
    cands = [(x, y, t, k) for k, (x, y, t) in enumerate(monsters)]
    cands += [(x, y, t, None) for k, (x, y, t) in enumerate(things) if not taken >> k & 1]
    for x, y, t, mon in cands:
        got = place_one(x, y, px, py, pa)
        if not got:
            continue
        sp, d = got
        if fill < n:
            s, fill = fill, fill + 1
        else:
            s = max(range(n), key=lambda j: (depth[j], -j))
            if d >= depth[s]:
                continue
            mslot = [0xFF if v == s else v for v in mslot]
        proj[4 * s:4 * s + 4], art[s], depth[s] = sp, t, d
        if mon is not None:
            mslot[mon] = s
    order: list[int] = []
    for k in range(n):
        j = len(order)
        while j and depth[order[j - 1]] < depth[k]:
            j -= 1
        order.insert(j, k)
    return Placed(proj, art, depth, order, mslot)


def door(v: int, f: int, dopen: list[int] | None) -> tuple[int, int]:
    """`door_test`: a ray at f across the plane of a door, cell value v. Its open part, f
    under its dopen (all of it at $FF), lets the ray on (0); the rest shows the door from
    its edge."""
    if v < T.DOOR_CELL:
        return v, f
    o = (dopen or [0] * T.MAX_DOORS)[v - T.DOOR_CELL]
    if o == 0xFF or f < o:
        return 0, f
    return T.door_type(), f - o


def solid_at(cells: list[int], cx: int, cy: int, dopen: list[int] | None) -> int:
    """`cell` in src/view.s: the cell as walking sees it (a door, until all the way open)."""
    v = cells[(((cy & 0x0F) << 4) | (cy >> 4) | cx) & 0xFF]
    if v >= T.DOOR_CELL:
        return (dopen or [0] * T.MAX_DOORS)[v - T.DOOR_CELL] != 0xFF
    return v


def crowded(x: int, y: int, others: list[tuple[int, int]]) -> bool:
    """`crowded` in src/monsters.s: (x, y) within MON_REACH of one of others on both axes."""
    return any(abs(signed(ox - x)) < T.MON_REACH and abs(signed(oy - y)) < T.MON_REACH
               for ox, oy in others)


def walk(cells: list[int], px: int, py: int, a: int, dopen: list[int] | None = None,
         monsters: list[tuple[int, int]] | None = None) -> tuple[int, int]:
    """One tick of `walk` in src/view.s: a step towards angle a, each axis on its own,
    unless the point RADIUS ahead on that axis is in a wall, or the step comes within
    MON_REACH of a live monster (at monsters) on both axes."""
    mc = T.move_cos()
    dx, dy = mc[a & 0xFF], mc[(a - 64) & 0xFF]
    monsters = monsters or []
    if dx:
        nx = (px + dx) & 0xFFFF
        probe = (nx + (T.RADIUS if dx > 0 else -T.RADIUS)) & 0xFFFF
        if not solid_at(cells, probe >> 8, py >> 8, dopen) and not crowded(nx, py, monsters):
            px = nx
    if dy:
        ny = (py + dy) & 0xFFFF
        probe = (ny + (T.RADIUS if dy > 0 else -T.RADIUS)) & 0xFFFF
        if not solid_at(cells, px >> 8, probe >> 8, dopen) and not crowded(px, ny, monsters):
            py = ny
    return px, py


def step_of(d: int, step: int = T.MON_STEP) -> int:
    """`step_of`: the kind's step towards signed distance d, 0 within it."""
    return step if d > step else -step if d < -step else 0


def kind_of(t: int) -> int | None:
    """A sprite type's monster kind (MON_KINDS' index), or None."""
    k = t - T.mon_type()
    return k // T.MON_FRAMES if 0 <= k < T.MON_FRAMES * len(T.MON_KINDS) else None


def monster_step(cells: list[int], x: int, y: int, px: int, py: int,
                 others: list[tuple[int, int]], dopen: list[int] | None = None,
                 step: int = T.MON_STEP) -> tuple[int, int]:
    """One tick of an awake monster's walk (`monster` in src/monsters.s) at (x, y), 8.8:
    a step towards the player on x, then on y, each unless the point RADIUS ahead is in a
    wall, or the step comes within MON_REACH (both axes) of the player or of others."""
    near = others + [(px, py)]
    sx = step_of(signed(px - x), step)
    if sx:
        nx = (x + sx) & 0xFFFF
        probe = (nx + (T.RADIUS if sx > 0 else -T.RADIUS)) & 0xFFFF
        if not solid_at(cells, probe >> 8, y >> 8, dopen) and not crowded(nx, y, near):
            x = nx
    sy = step_of(signed(py - y), step)
    if sy:
        ny = (y + sy) & 0xFFFF
        probe = (ny + (T.RADIUS if sy > 0 else -T.RADIUS)) & 0xFFFF
        if not solid_at(cells, x >> 8, probe >> 8, dopen) and not crowded(x, ny, near):
            y = ny
    return x, y


def cast(cells: list[int], px: int, py: int, pa: int,
         dopen: list[int] | None = None) -> tuple[list[int], list[int]]:
    """The `heights` and `texcols` bytes for a pose (and the doors' dopen). The even rays
    and the last are cast; an odd ray whose neighbours hit the same face (the same cell,
    shade and type, not a door's frame) takes their mean (`store` in src/cast.s), else it
    is cast too."""
    frame = (T.door_type()) << 3            # (FRAME_TYPE - 1) << 3
    rays = [None] * T.RAYS
    for e in range(0, T.RAYS, 2):
        rays[e] = cast_ray(cells, px, py, pa, e, dopen)
    rays[-1] = cast_ray(cells, px, py, pa, T.RAYS - 1, dopen)
    for o in range(1, T.RAYS - 1, 2):
        (ha, ta, ca, fa), (hb, tb, cb, fb) = rays[o - 1], rays[o + 1]
        if ca == cb and not (ha ^ hb) & 0x80 and not (ta ^ tb) & 0x78 and ta & 0x78 != frame:
            rays[o] = ((((ha & 0x7F) + (hb & 0x7F)) >> 1) | (ha & 0x80),
                       (ta & 0x78) | (((fa + fb) >> 1) >> 5), None, None)
        else:
            rays[o] = cast_ray(cells, px, py, pa, o, dopen)
    return [r[0] for r in rays], [r[1] for r in rays]


def view(heights: list[int], rows: int = 20) -> str:
    """The view in characters, one per ray, every VIEW_H / rows screen rows."""
    out = []
    for row in range(rows):
        y = row * T.VIEW_H // rows + T.VIEW_H // rows // 2
        line = ""
        for h in heights:
            hh = min(h & 0x7F, T.MAX_HALF)
            if y < T.HORIZON - hh:
                line += " "
            elif y < T.HORIZON + hh:
                line += "#" if h & 0x80 else "+"
            else:
                line += "."
        out.append(line)
    return "\n".join(out)


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    for opt in ("--walk", "--doors", "--chase", "--taken"):
        if opt in sys.argv:
            args.remove(sys.argv[sys.argv.index(opt) + 1])
    if len(args) != 4:
        print(__doc__)
        return 2
    name, px, py, pa = args[0], int(args[1], 16), int(args[2], 16), int(args[3], 16)
    maps = T.load_maps()
    if name not in maps:
        sys.exit(f"no map {name}: have {', '.join(maps)}")
    dopen = [0] * T.MAX_DOORS
    if "--doors" in sys.argv:
        hexes = sys.argv[sys.argv.index("--doors") + 1]
        for k in range(0, len(hexes), 2):
            dopen[k // 2] = int(hexes[k:k + 2], 16)
    if "--walk" in sys.argv:
        ticks = int(sys.argv[sys.argv.index("--walk") + 1])
        a = (pa + 128) & 0xFF if "--back" in sys.argv else pa
        for _ in range(ticks):
            px, py = walk(maps[name].solid, px, py, a, dopen)
    sprites = placed(maps[name].monsters)
    things = placed(maps[name].things)
    taken = int(sys.argv[sys.argv.index("--taken") + 1], 16) if "--taken" in sys.argv else 0
    if "--chase" in sys.argv:
        ticks = int(sys.argv[sys.argv.index("--chase") + 1])
        mons = list(range(len(sprites)))
        stopped = {k: None for k in mons}
        for tick in range(1, ticks + 1):
            for k in mons:      # in the list's order, each seeing the others as moved
                x, y, t = sprites[k]
                others = [sprites[j][:2] for j in mons if j != k]
                nx, ny = monster_step(maps[name].solid, x, y, px, py, others, dopen,
                                      T.MON_KINDS[kind_of(t)][3])
                if (nx, ny) == (x, y) and stopped[k] is None:
                    stopped[k] = tick
                elif (nx, ny) != (x, y):
                    stopped[k] = None
                sprites[k] = (nx, ny, t)
        print("spx=" + "".join(f"{x:04X}" for x, _, _ in sprites),
              "spy=" + "".join(f"{y:04X}" for _, y, _ in sprites),
              "stopped=" + ",".join(f"{stopped[k]}" for k in mons))
    hs, ts = cast(maps[name].cells, px, py, pa, dopen)
    v = project(sprites, things, px, py, pa, taken)
    print(f"px={px:04X} py={py:04X} pa={pa:02X}")
    print("".join(f"{h:02X}" for h in hs))
    print("".join(f"{t:02X}" for t in ts))
    if sprites or things:
        print("sproj=" + "".join(f"{b:02X}" for b in v.proj))
        print("sart=" + "".join(f"{b:02X}" for b in v.art))
        print("sorder=" + "".join(f"{k:02X}" for k in v.order))
        print("mslot=" + "".join(f"{k:02X}" for k in v.mslot[:len(sprites)]))
    if "--view" in sys.argv:
        print(view(hs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
