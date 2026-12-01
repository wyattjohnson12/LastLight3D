"""Building in lines: turn a wall or bridge piece, then chain the next pieces onto it.

  * R (controller: D-pad left / right) turns the wall or bridge you're holding by ROT_STEP degrees
    (SHIFT+R turns it back). The preview shows which way it points.
  * Aim near the end of a piece you already built (same family: any wall onto any wall, bridges onto
    bridges) and the preview snaps onto that end, pointing the way you've turned it. Keep the same turn
    for a straight line, turn it for a bend (up to BEND_MAX degrees).
  * Bridges go over ponds as well as rivers and lakes, and a piece may reach onto the bank. A pond is
    normally solid; once a bridge touches it, it stops being a solid block and instead blocks only the
    water that isn't under a bridge deck (a "blocked" terrain hook, so survivors, pets and zombies all
    obey it). Every computer works this out by itself from the buildings (sync_ponds).

Angles: Survivor.build_rot is in degrees, counter-clockwise from east (math style). Sprites use arcade's
clockwise angle, so a piece's sprite.angle = -build_rot. A piece runs along its picture's x axis.

Pure helpers - the host decides (main.placement), every computer draws the same result. Saves and co-op
snapshots carry each building's angle.
"""

import math

import arcade
from arcade.geometry import is_point_in_polygon

import biomes

ROT_STEP = 15               # degrees per press of R
SNAP_REACH = 0.75           # aim within this many piece lengths of a free end to snap onto it
BEND_MAX = 120              # the sharpest bend a chain can take (degrees)


def family(kind):
    """Pieces that chain onto each other: every kind of wall, or bridges. None: doesn't turn or chain."""
    if not kind:
        return None
    if kind == "bridge":
        return "bridge"
    if kind.endswith("_wall"):
        return "wall"
    return None


def rotates(kind):
    return family(kind) is not None


def turn(p, steps):
    """Turn the piece p is holding by `steps` * ROT_STEP degrees."""
    p.build_rot = (getattr(p, "build_rot", 0.0) + steps * ROT_STEP) % 360


def _dir(deg):
    a = math.radians(deg)
    return math.cos(a), math.sin(a)


def piece_rot(s):
    """A built piece's direction (degrees, counter-clockwise)."""
    return (-s.angle) % 360


def snap(L, item, mx, my, rot, length):
    """The free spot at the end of a built piece of the same family nearest the aim (mx, my), with the new
    piece pointing `rot` degrees: (x, y, parent piece), or None when nothing is near enough."""
    fam = family(item)
    if fam is None:
        return None
    vx, vy = _dir(rot)
    reach = length * (SNAP_REACH + 1.5)
    pieces = [s for s in L.builds if family(s.kind) == fam
              and abs(s.center_x - mx) < reach and abs(s.center_y - my) < reach]
    if not pieces:
        return None
    bend_ok = math.cos(math.radians(BEND_MAX)) - 1e-6
    best = None
    for s in pieces:
        ux, uy = _dir(piece_rot(s))
        hl = s.width / 2
        for sign in (1, -1):
            ex, ey = s.center_x + sign * ux * hl, s.center_y + sign * uy * hl     # this end of the piece
            for t in (1, -1):
                if t * (vx * ux + vy * uy) * sign < bend_ok:
                    continue                        # folds back over the piece
                x, y = ex + t * vx * length / 2, ey + t * vy * length / 2
                d = math.hypot(x - mx, y - my)
                if d > length * SNAP_REACH or (best is not None and d >= best[0]):
                    continue
                if any(math.hypot(o.center_x - x, o.center_y - y) < length * 0.5 for o in pieces):
                    continue                        # that end is already taken
                best = (d, x, y, s)
    return None if best is None else best[1:]


def blockers_except(hits, parent):
    """Collision hits that count: a bend overlaps the corner of the piece it grows from, which is fine."""
    return [h for h in hits if h is not parent]


def corners(cx, cy, hw, hh, rot):
    """The four corners of a hw x hh (half sizes) piece centred on (cx, cy) turned `rot` degrees."""
    ux, uy = _dir(rot)
    out = []
    for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        out.append((cx + a * hw * ux - b * hh * uy, cy + a * hw * uy + b * hh * ux))
    return out


def bridge_spot_ok(game, ghost, layer):
    """A bridge needs water under it: a river / lake (biome terrain) at its middle or either end, or a pond."""
    L = game.layers[layer]
    if len(L.ponds) and arcade.check_for_collision_with_list(ghost, L.ponds):
        return True
    ux, uy = _dir(piece_rot(ghost))
    hl = ghost.width / 2 * 0.8
    x, y = ghost.center_x, ghost.center_y
    return any(game.terrain_water(px, py, layer) for px, py in ((x, y), (x + ux * hl, y + uy * hl),
                                                                    (x - ux * hl, y - uy * hl)))


def bridge_overlaps(game, ghost, layer, parent=None):
    """Another bridge already (mostly) covers this spot."""
    lim = ghost.width * 0.5
    return any(s.kind == "bridge" and s is not parent and s.layer == layer
               and math.hypot(s.center_x - ghost.center_x, s.center_y - ghost.center_y) < lim
               for s in game.structs.values())


def cells(s, C):
    """The C px grid cells a (possibly turned) piece covers."""
    hw, hh = s.width / 2, s.height / 2
    if not s.angle % 360:
        return {(ix, iy) for ix in range(int((s.center_x - hw + 1) // C), int((s.center_x + hw - 1) // C) + 1)
                for iy in range(int((s.center_y - hh + 1) // C), int((s.center_y + hh - 1) // C) + 1)}
    ux, uy = _dir(piece_rot(s))
    r = math.hypot(hw, hh)
    out = set()
    for ix in range(int((s.center_x - r) // C), int((s.center_x + r) // C) + 1):
        for iy in range(int((s.center_y - r) // C), int((s.center_y + r) // C) + 1):
            dx, dy = (ix + 0.5) * C - s.center_x, (iy + 0.5) * C - s.center_y
            a, b = dx * ux + dy * uy, -dx * uy + dy * ux      # along / across the piece
            if abs(a) <= hw + C * 0.35 and abs(b) <= hh + C * 0.35:
                out.add((ix, iy))
    return out


# =========================================================================== bridges over ponds
def _on_deck(bridges, x, y):
    for s in bridges:
        dx, dy = x - s.center_x, y - s.center_y
        if dx * dx + dy * dy > s.width * s.width:
            continue
        ux, uy = _dir(piece_rot(s))
        if abs(dx * ux + dy * uy) <= s.width / 2 + 6 and abs(-dx * uy + dy * ux) <= s.height / 2 * 0.85:
            return True
    return False


def sync_ponds(game, layer):
    """A bridge was built or lost on `layer`: ponds a bridge touches stop being solid blocks (blocked() below
    keeps people off their open water instead); ponds with no bridge left are solid again."""
    L = game.layers.get(layer)
    if L is None or not len(L.ponds):
        return
    bridges = [s for s in L.builds if s.kind == "bridge"]
    st = getattr(game, "_bridged_ponds", None)
    if st is None:
        st = game._bridged_ponds = {}
    out = []
    for pond in L.ponds:
        bridged = any(arcade.check_for_collision(pond, b) for b in bridges)
        if bridged:
            if pond in L.solid:
                L.solid.remove(pond)
            poly = pond.hit_box.get_adjusted_points()
            xs, ys = [q[0] for q in poly], [q[1] for q in poly]
            out.append((poly, (min(xs), min(ys), max(xs), max(ys))))
        elif pond not in L.solid:
            L.solid.append(pond)
    st[layer] = (L, out, bridges)       # (L: a new world forgets the old one's ponds)


def blocked(game, x, y, layer):
    """The open water of a bridged pond (off the bridge decks)."""
    st = getattr(game, "_bridged_ponds", None)
    got = st and st.get(layer)
    if not got or not got[1] or got[0] is not game.layers.get(layer):
        return False
    _, ponds, bridges = got
    for poly, (x0, y0, x1, y1) in ponds:
        if x0 <= x <= x1 and y0 <= y <= y1 and is_point_in_polygon(x, y, poly):
            return not _on_deck(bridges, x, y)
    return False


biomes.register(biomes.Biome("buildline", title="Bridges over ponds", order=95, region=False, legacy=True,
                             blocked=blocked))
