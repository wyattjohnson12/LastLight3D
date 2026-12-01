"""
randmap.py - RANDOM MAPS: the title screen's "Map: Random" option (worldgen 3, biomes.RANDOM).

A Classic map (worldgen 2) is the forest in the middle with the five other regions in a fixed ring of wedges
around it. A Random map keeps every biome, boss, place and rule, but lays the land out fresh from its seed:

  * Layout (RandomLayout): the forest is still the middle (the spawn), its size varies. Round it runs a wobbly
    band shared by the EASY regions (settings.MAP_TIER 0-1: the Riverlands and the Mire, two patches each in a
    shuffled order); everything beyond the band belongs to the HARD ones (Highlands, Tundra, Ashlands), each with
    one or two patches in random directions. Inside its zone a point belongs to the region of the nearest
    "site" after a noise warp, so regions come out as organic blobs. Walking out always goes easy -> hard.
    Each region's heart (layout.centres: boss lairs, landmarks) is the cell furthest from its border.
  * Rivers (make_rivers, for terrain_map.py): the same hill field hills.py raises (biome heights + noise),
    plus a gentle dome on the forest, is drained to the map edge (priority flood, so they never get stuck in a
    dip). Rivers start on high ground near the forest - one always in the Riverlands - and run DOWNHILL to the
    edge, joining each other where they meet. One of them starts at a spring lake.
  * Roads: from the spawn to every region's heart (as on Classic) plus side roads to two "spots" per region
    (layout.spots), where explore.py puts a place to discover first.
  * Checks: a layout must have every region a fair size with room for its lair (RandomLayout.ok), the land
    map must connect (terrain_map: fords / dropped cliffs), and the finished world is flood-filled on foot
    (validate): every region, boss lair and surface place must be reachable from the spawn. A seed that fails
    moves on to seed + 1 (pick_seed / LastLight.setup_random), and the game says which seed it used.

Everything is a pure function of the seed (random.Random(f"{seed}:randmap:...") + biomes.noise / fbm), so the
co-op host, every client and every load of a save rebuild the same map. Saves store worldgen 3 + the seed
like any other map; clients get both in the host's "world" message.

    python3 randmap.py 123 456      # print a summary and save a top-down picture of those seeds
"""
import heapq
import math
import random

import biomes
import hills
from settings import *

GRID = 100                   # layout analysis cell (px): region shares, hearts, spots
W = SCREEN_WIDTH
FLOW = 80                    # river routing cell (px)
DOME = 170                   # river routing only: the forest is a gentle hill, so rivers run away from it
BORDER_ROOM = 4              # a region's heart is at least this many GRID cells from its border
CLEARING = 200               # trees, rocks and ponds keep this far from a road-end spot (its place goes there)


def _smooth(e0, e1, x):
    t = (x - e0) / (e1 - e0)
    t = 0.0 if t < 0 else 1.0 if t > 1 else t
    return t * t * (3 - 2 * t)


# =========================================================================== the layout
class RandomLayout:
    """Same interface as biomes.Layout (seed, size, centre, ring, centres, biome_at, forest_r, version)."""

    version = biomes.RANDOM

    def __init__(self, seed, size):
        self.seed, self.size = seed, size
        S = size
        self.centre = cx, cy = (S / 2, S / 2)
        rng = random.Random(f"{seed}:randmap:layout")
        self.forest_r = S * rng.uniform(0.165, 0.205)
        self.s_rad = biomes.seed_int(seed, "randmap-radius")
        self.s_wx = biomes.seed_int(seed, "randmap-warp-x")
        self.s_wy = biomes.seed_int(seed, "randmap-warp-y")
        self.s_band = biomes.seed_int(seed, "randmap-band")
        self.warp = rng.uniform(650, 1000)
        # easy regions (MAP_TIER 0-1: the Riverlands, the Mire) share a band right round the forest; the hard
        # ones (Highlands, Tundra, Ashlands) fill everything beyond it, so walking out goes easy -> hard
        self.band_r = self.forest_r + rng.uniform(800, 1000)
        easy = [b for b in biomes.RING if MAP_TIER.get(b, 1) <= 1]
        hard = [b for b in biomes.RING if MAP_TIER.get(b, 1) > 1]
        self.ring = list(biomes.RING)           # every outer region (roads go to each one's heart)
        rng.shuffle(self.ring)
        names = easy * 2                         # two patches each round the band, in a shuffled order
        rng.shuffle(names)
        self.easy, self.hard = [], []
        a0 = rng.uniform(0, math.tau)
        mid = (self.forest_r + self.band_r) / 2
        for i, name in enumerate(names):
            a = a0 + (i + rng.uniform(-0.25, 0.25)) * math.tau / len(names)
            self.easy.append((name, cx + math.cos(a) * mid, cy + math.sin(a) * mid))
        rng.shuffle(hard)
        a0 = rng.uniform(0, math.tau)
        for i, name in enumerate(hard):
            a = a0 + (i + rng.uniform(-0.2, 0.2)) * math.tau / len(hard)
            f = 0.37 + 0.03 * MAP_TIER.get(name, 2) + rng.uniform(-0.02, 0.02)
            self.hard.append((name, cx + math.cos(a) * f * S, cy + math.sin(a) * f * S))
        for name in list(hard):                   # sometimes a second patch, in another direction
            if rng.random() < 0.5:
                a = rng.uniform(0, math.tau)
                f = rng.uniform(0.42, 0.5)
                self.hard.append((name, cx + math.cos(a) * f * S, cy + math.sin(a) * f * S))
        self.sites = self.easy + self.hard
        self._analyse(random.Random(f"{seed}:randmap:spots"))

    def biome_at(self, x, y):
        cx, cy = self.centre
        dx, dy = x - cx, y - cy
        r2 = dx * dx + dy * dy
        f = self.forest_r
        if r2 < (f * 0.72) ** 2:          # the wobble is at most +-27.5%: no noise needed well inside / outside
            return "forest"
        if r2 < (f * 1.28) ** 2:
            fr = f * (1.0 + 0.55 * (biomes.fbm(self.s_rad, x / 700.0, y / 700.0) - 0.5))
            if r2 < fr * fr:
                return "forest"
        b = self.band_r
        if r2 < (b * 0.85) ** 2:
            sites = self.easy
        elif r2 > (b * 1.16) ** 2:
            sites = self.hard
        else:
            br = b * (1.0 + 0.3 * (biomes.fbm(self.s_band, x / 900.0, y / 900.0) - 0.5))
            sites = self.easy if r2 < br * br else self.hard
        w = self.warp
        qx = x + (biomes.fbm(self.s_wx, x / 1100.0, y / 1100.0) - 0.5) * w
        qy = y + (biomes.fbm(self.s_wy, x / 1100.0, y / 1100.0) - 0.5) * w
        best, out = 1e30, "forest"
        for name, sx, sy in sites:
            d = (qx - sx) * (qx - sx) + (qy - sy) * (qy - sy)
            if d < best:
                best, out = d, name
        return out

    # ------------------------------------------------------------------ hearts, shares, spots
    def _analyse(self, rng):
        G, S = GRID, self.size
        n = int(S // G)
        lab = [self.biome_at(i * G + G / 2, j * G + G / 2) for j in range(n) for i in range(n)]
        self.cells = (n, lab)
        self.share = {}
        for b in lab:
            self.share[b] = self.share.get(b, 0) + 1.0 / (n * n)
        # cells from the nearest border (another region or the map edge)
        far = [10 ** 6] * (n * n)
        q = []
        for j in range(n):
            for i in range(n):
                k = j * n + i
                edge = i in (0, n - 1) or j in (0, n - 1) or any(
                    lab[k + d] != lab[k] for d in (1, -1, n, -n) if 0 <= k + d < n * n)
                if edge:
                    far[k] = 0
                    q.append(k)
        h = 0
        while h < len(q):
            k = q[h]
            h += 1
            x = k % n
            for nk in ((k - 1) if x > 0 else -1, (k + 1) if x < n - 1 else -1, k - n, k + n):
                if 0 <= nk < n * n and lab[nk] == lab[k] and far[nk] > far[k] + 1:
                    far[nk] = far[k] + 1
                    q.append(nk)
        self.far = far
        cx, cy = self.centre
        self.centres = {"forest": self.centre}
        room = {}
        for name in self.ring:
            best = None
            for k in range(n * n):
                if lab[k] == name and (best is None or far[k] > far[best]):
                    best = k
            if best is not None:
                self.centres[name] = ((best % n) * G + G / 2, (best // n) * G + G / 2)
                room[name] = far[best]
        self.problems = []
        lo, hi = MAP_SHARE
        for name in self.ring:
            sh = self.share.get(name, 0.0)
            if not lo <= sh <= hi:
                self.problems.append(f"{name} covers {sh:.0%} of the map")
            if room.get(name, 0) < BORDER_ROOM:
                self.problems.append(f"{name} has no room for its lair")
            elif math.hypot(self.centres[name][0] - cx, self.centres[name][1] - cy) < self.forest_r + 200:
                self.problems.append(f"{name}'s heart is too close to the spawn")
        self.ok = not self.problems
        # spots at the end of side roads (explore.py puts a place there first)
        self.spots = []
        for name in ["forest"] + self.ring:
            cand = []
            for k in range(n * n):
                if lab[k] != name or far[k] < 3:
                    continue
                p = ((k % n) * G + G / 2, (k // n) * G + G / 2)
                d = math.hypot(p[0] - cx, p[1] - cy)
                if name == "forest":
                    if not 760 < d < self.forest_r - 160:
                        continue
                elif d < self.forest_r + 300:
                    continue
                if any(math.hypot(p[0] - c[0], p[1] - c[1]) < 800 for c in self.centres.values()):
                    continue
                cand.append(p)
            rng.shuffle(cand)
            got = 0
            for p in cand:
                if got >= MAP_SPOTS:
                    break
                if all(math.hypot(p[0] - s[1], p[1] - s[2]) > 750 for s in self.spots):
                    self.spots.append((name, p[0], p[1]))
                    got += 1


# =========================================================================== rivers (terrain_map.py)
def raw_height(layout, x, y):
    """The hill field hills.py raises (without the valleys cut for rivers), plus the routing dome."""
    s = biomes.seed_int(layout.seed, "hills")
    b = layout.biome_at(x, y)
    a = hills.AMP.get(b, hills.DEFAULT_AMP)
    shape = _smooth(0.3, 0.78, biomes.fbm(s, x / 1050.0, y / 1050.0, 4))
    detail = biomes.fbm(s + 7, x / 400.0, y / 400.0, 2)
    r = math.hypot(x - layout.centre[0], y - layout.centre[1])
    return hills.BASE.get(b, 0.0) + a * shape * (0.72 + 0.56 * detail) + DOME * max(0.0, 1.0 - r / (layout.size * 0.55))


def drainage(layout):
    """(n, heights, downhill) on a FLOW grid: downhill[k] is the next cell on the way to the map edge.
    A priority flood from the edge, so every cell drains (dips are filled, never dead ends)."""
    n = int(layout.size // FLOW)
    H = [raw_height(layout, i * FLOW + FLOW / 2, j * FLOW + FLOW / 2) for j in range(n) for i in range(n)]
    down = [-1] * (n * n)
    level = [0.0] * (n * n)
    seen = bytearray(n * n)
    heap = []
    for j in range(n):
        for i in range(n):
            if i in (0, n - 1) or j in (0, n - 1):
                k = j * n + i
                seen[k] = 1
                level[k] = H[k]
                heapq.heappush(heap, (H[k], k))
    while heap:
        h, k = heapq.heappop(heap)
        x, y = k % n, k // n
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            xx, yy = x + dx, y + dy
            if 0 <= xx < n and 0 <= yy < n:
                nk = yy * n + xx
                if not seen[nk]:
                    seen[nk] = 1
                    down[nk] = k
                    level[nk] = max(H[nk], h + 0.01)
                    heapq.heappush(heap, (level[nk], nk))
    return n, H, down


def river_ways(layout):
    """[(way points, half-width base, name)], lake or None: the rivers' courses, source -> map edge."""
    import terrain_map as TM
    rng = random.Random(f"{layout.seed}:randmap:rivers")
    n, H, down = drainage(layout)
    cx, cy = layout.centre
    fr = layout.forest_r

    def cell_pos(k):
        return (k % n) * FLOW + FLOW / 2, (k // n) * FLOW + FLOW / 2

    def candidates(ok_biome, r0, r1):
        out = []
        for k in range(n * n):
            p = cell_pos(k)
            r = math.hypot(p[0] - cx, p[1] - cy)
            if r0 < r < r1 and ok_biome(layout.biome_at(*p)):
                out.append(k)
        out.sort(key=lambda k: (-H[k], k))
        return out

    sources = []
    first = candidates(lambda b: b == "meadow", fr * 1.05, fr * 1.7)
    if first:
        sources.append(first[min(len(first) - 1, rng.randrange(4))])
    others = candidates(lambda b: b not in ("ash",), max(TM.SPAWN_CLEAR + 120, fr * 1.05), layout.size * 0.36)
    for _ in range(2):
        pool = [k for k in others[:300] if all(math.dist(cell_pos(k), cell_pos(s)) > 1300 for s in sources)]
        if pool:
            sources.append(pool[rng.randrange(min(12, len(pool)))])
    used = set()
    ways = []
    lake = None
    for i, s in enumerate(sources):
        path = [s]
        k = s
        while down[k] >= 0:
            k = down[k]
            path.append(k)
            x, y = k % n, k // n
            if any(((y + dy) * n + x + dx) in used for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
                break                    # joins a river that's already there
        if len(path) < 10:
            continue
        used.update(path)
        pts = [cell_pos(k) for k in path]
        way = pts[::3]
        if way[-1] != pts[-1]:
            way.append(pts[-1])
        name = ("river-main", "river-trib", "river-stream")[len(ways)]
        ways.append((way, (58.0, 46.0, 40.0)[len(ways)], name))
        if lake is None and i > 0:
            p = pts[0]
            if math.hypot(p[0] - cx, p[1] - cy) > TM.SPAWN_CLEAR + 300:
                lake = (p[0], p[1], 170.0 + rng.uniform(0, 50))
    return ways, lake


def make_rivers(tm):
    """terrain_map.TerrainMap._make_rivers for random layouts: rivers that run downhill to the map edge."""
    import terrain_map as TM
    lay = tm.layout
    ways, lake = river_ways(lay)
    for way, base, sname in ways:
        pts = tm._river_line(way, 70, sname)
        s = biomes.seed_int(lay.seed, "w-" + sname)
        hw = []
        L = 0.0
        for i, p in enumerate(pts):
            if i:
                L += TM._dist(pts[i - 1], p)
            meadow = lay.biome_at(p[0], p[1]) == "meadow"
            hw.append(base * (1.1 if meadow else 0.9) + (biomes.fbm(s, L / 300.0, 0.5) - 0.5) * 16)
        tm.rivers.append(TM.River(pts, hw))
    if lake:
        tm.lakes.append((lake[0], lake[1], lake[2], biomes.seed_int(lay.seed, "lake")))


def clearing_only(layout, x, y):
    """Is (x, y) kept free ONLY because it's a road-end clearing (so the place meant for it may stand there)?"""
    import terrain_map as TM
    m = TM.get(layout)
    if not (m and m.clearings and m.in_clearing(x, y)) or m.cell(x, y) & TM.KEEP:
        return False
    return not any(b.keepout(layout, x, y) for b in biomes.with_hook("keepout") if b.name != "meadow")


def spur_ways(tm):
    """[(name, way)] side roads from the nearest main road to each layout spot (they stop short of it)."""
    lay = tm.layout
    out = []
    pts = [p for _, road in tm.roads for p in road[10:]]
    if not pts:
        return out
    for i, (name, sx, sy) in enumerate(lay.spots):
        a = min(pts, key=lambda q: (q[0] - sx) ** 2 + (q[1] - sy) ** 2)
        d = math.hypot(sx - a[0], sy - a[1])
        if d < MAP_SPUR_GAP + 150:
            continue             # already right next to a road
        k = (d - MAP_SPUR_GAP) / d
        end = (a[0] + (sx - a[0]) * k, a[1] + (sy - a[1]) * k)
        mid = ((a[0] + end[0]) / 2, (a[1] + end[1]) / 2)
        out.append((f"spur-{i}", [a, mid, end]))
    return out


# =========================================================================== picking a seed, checking a world
def layout_ok(seed, size=None):
    """(ok, why) for a seed's layout + land map, without building the world (fast)."""
    import terrain_map as TM
    lay = RandomLayout(seed, size or biomes.world_size(biomes.RANDOM))
    if not lay.ok:
        return False, "; ".join(lay.problems)
    m = TM.get(lay)
    if m.unreached:
        return False, f"{m.unreached} cells of land can't be reached"
    return True, ""


def pick_seed(seed, tries=MAP_SEED_TRIES):
    """The first seed from `seed` on whose layout passes the checks (wrapping at MAP_SEED_MAX)."""
    s = int(seed) % (MAP_SEED_MAX + 1)
    for _ in range(tries):
        if layout_ok(s)[0]:
            return s
        s = (s + 1) % (MAP_SEED_MAX + 1)
    return s


def walk_map(game, cell=40):
    """Flood fill on foot from the spawn over the surface (terrain_blocked: deep water, cliffs, ledges...)."""
    S = game.world_size
    n = int(S // cell)
    ok = bytearray(n * n)
    for j in range(n):
        y = j * cell + cell / 2
        for i in range(n):
            if not game.terrain_blocked(i * cell + cell / 2, y):
                ok[j * n + i] = 1
    seen = bytearray(n * n)
    cx, cy = game.layout.centre
    k0 = int(cy // cell) * n + int(cx // cell)
    if not ok[k0]:
        return n, seen
    seen[k0] = 1
    q = [k0]
    h = 0
    while h < len(q):
        k = q[h]
        h += 1
        x = k % n
        for nk in ((k - 1) if x > 0 else -1, (k + 1) if x < n - 1 else -1, k - n, k + n):
            if 0 <= nk < n * n and ok[nk] and not seen[nk]:
                seen[nk] = 1
                q.append(nk)
    return n, seen


def validate(game):
    """(ok, problems) for a finished random world: a safe start, and every region, boss lair and surface place
    to discover reachable on foot from the spawn."""
    cell = 40
    n, seen = walk_map(game, cell)
    cx, cy = game.layout.centre
    problems = []
    for dx in range(-240, 241, 40):
        for dy in range(-240, 241, 40):
            if dx * dx + dy * dy <= 240 * 240 and (game.terrain_blocked(cx + dx, cy + dy)
                                                   or game.terrain_water(cx + dx, cy + dy)):
                problems.append("the start isn't open ground")
                break
        if problems:
            break

    def reached(x, y, r):
        for i in range(int((x - r) // cell), int((x + r) // cell) + 1):
            for j in range(int((y - r) // cell), int((y + r) // cell) + 1):
                if 0 <= i < n and 0 <= j < n and seen[j * n + i]:
                    return True
        return False
    count = {}
    for j in range(n):
        for i in range(n):
            if seen[j * n + i]:
                b = game.layout.biome_at(i * cell + cell / 2, j * cell + cell / 2)
                count[b] = count.get(b, 0) + 1
    for b in biomes.REGIONS:
        if count.get(b, 0) < 200:
            problems.append(f"can't walk into {b}")
    st_l = getattr(game, "lair_st", None)
    for kind, lair in (st_l.lairs.items() if st_l else ()):
        if not reached(lair.x, lair.y, 200):
            problems.append(f"can't walk to the {kind} lair")
    st = getattr(game, "_explore", None)
    for pl in (st.places if st else []):
        if pl.layer == "over" and not reached(pl.x, pl.y, 160):
            problems.append(f"can't walk to the {pl.type.key} at {int(pl.x)},{int(pl.y)}")
    return not problems, problems


class RandomMaps:
    """Mixed into the game window: the title screen's Map setting, and building a random world."""

    def chosen_map(self):
        """("classic" | "random", seed) as the title screen is set."""
        mode = self.cfg.get("map_mode", "classic")
        if mode not in MAP_MODES:
            mode = "classic"
        seed = self.cfg.get("map_seed")
        if not isinstance(seed, int) or not 0 <= seed <= MAP_SEED_MAX:
            seed = self.cfg["map_seed"] = random.randint(0, MAP_SEED_MAX)
        return mode, seed

    def set_map(self, mode=None, seed=None):
        if mode is not None:
            self.cfg["map_mode"] = mode
        if seed is not None:
            self.cfg["map_seed"] = int(seed) % (MAP_SEED_MAX + 1)
        self.save_cfg()

    def map_label(self):
        mode, seed = self.chosen_map()
        return "Map:  Classic  (the six-biome ring)" if mode == "classic" else f"Map:  Random  (seed {seed})"

    def map_items(self):
        mode, seed = self.chosen_map()
        mark = lambda m: "• " if mode == m else ""
        typing = getattr(self, "map_seed_text", None)
        shown = (typing if typing is not None else str(seed)) or "_"
        return [f"{mark('classic')}Classic  -  the six-biome ring map",
                f"{mark('random')}Random  -  a fresh layout from the seed",
                f"<      Seed:  {shown}      >", "New random seed", "Back"]

    def map_pick(self, i, x=None):
        mode, seed = self.chosen_map()
        if i == 0:
            self.set_map("classic")
        elif i == 1:
            self.set_map("random")
        elif i == 2:
            if x is not None:
                self.set_map("random", seed + (-1 if x < W / 2 else 1))
            else:
                self.map_seed_done()
                self.set_map("random")
        elif i == 3:
            self.map_seed_text = None
            self.set_map("random", random.randint(0, MAP_SEED_MAX))
        else:
            self.map_seed_done()
            self.menu, self.menu_sel, self.menu_note = "main", 6, ""

    def map_seed_done(self):
        t = getattr(self, "map_seed_text", None)
        if t:
            self.set_map("random", int(t))
        self.map_seed_text = None

    def map_key(self, key):
        """Keys on the Map screen: LEFT / RIGHT and digits on the seed row. True if used."""
        import arcade
        if self.menu_sel != 2:
            return False
        mode, seed = self.chosen_map()
        if key in (arcade.key.LEFT, arcade.key.RIGHT, arcade.key.A, arcade.key.D):
            self.map_seed_text = None
            self.set_map("random", seed + (1 if key in (arcade.key.RIGHT, arcade.key.D) else -1))
            return True
        digit = None
        if arcade.key.KEY_0 <= key <= arcade.key.KEY_9:
            digit = key - arcade.key.KEY_0
        elif arcade.key.NUM_0 <= key <= arcade.key.NUM_9:
            digit = key - arcade.key.NUM_0
        if digit is not None:
            t = (getattr(self, "map_seed_text", None) or "") + str(digit)
            if len(t) <= len(str(MAP_SEED_MAX)):
                self.map_seed_text = t.lstrip("0") or "0"
            return True
        if key == arcade.key.BACKSPACE:
            self.map_seed_text = (getattr(self, "map_seed_text", None) or str(seed))[:-1]
            return True
        return False

    def map_pad(self, pr, lx, dt):
        """D-pad / stick LEFT and RIGHT on the seed row."""
        if self.menu_sel != 2:
            return
        self._stick_x = getattr(self, "_stick_x", 0) - dt
        step = 0
        if "dpright" in pr or (lx > 0.6 and self._stick_x <= 0):
            step = 1
        elif "dpleft" in pr or (lx < -0.6 and self._stick_x <= 0):
            step = -1
        elif abs(lx) < 0.3:
            self._stick_x = 0
        if step:
            self.map_seed_text = None
            self.set_map("random", self.chosen_map()[1] + step)
            self._stick_x = 0.2

    def setup_random(self, seed):
        """Build a random world from the first seed (seed, seed + 1, ...) that passes every check.
        Returns the seed used."""
        s = pick_seed(seed)
        for _ in range(MAP_WORLD_TRIES):
            self.setup(s, biomes.RANDOM)
            ok, why = validate(self)
            if ok:
                break
            print(f"randmap: seed {s} failed ({why[0]}), trying the next one")
            s = pick_seed(s + 1)
        self.map_seed_used = s
        return s


# =========================================================================== a top-down picture (tools / tests)
COLOURS = {"forest": (54, 110, 52), "meadow": (150, 190, 90), "mire": (80, 100, 60), "tundra": (220, 232, 240),
           "ash": (90, 70, 66), "highlands": (150, 140, 120)}


def overview(game, path, px=560):
    """Save a top-down picture of a world's surface: regions, rivers, roads, cliffs, lairs, places."""
    from PIL import Image, ImageDraw
    import terrain_map as TM
    lay = game.layout
    S = game.world_size
    k = px / S
    img = Image.new("RGB", (px, px))
    pix = img.load()
    m = TM.get(lay)
    for j in range(px):
        y = (j + 0.5) / k
        for i in range(px):
            x = (i + 0.5) / k
            c = COLOURS.get(lay.biome_at(x, y), (0, 0, 0))
            f = m.cell(x, y) if m else 0
            if f & TM.DEEP:
                c = (40, 90, 170)
            elif f & TM.WATER:
                c = (90, 150, 210)
            elif f & TM.CLIFF:
                c = (60, 50, 45)
            elif f & (TM.ROAD | TM.BRIDGE):
                c = (180, 150, 100)
            pix[i, px - 1 - j] = c
    d = ImageDraw.Draw(img)
    flip = lambda x, y: (x * k, px - y * k)
    cx, cy = flip(*lay.centre)
    d.ellipse((cx - 5, cy - 5, cx + 5, cy + 5), fill=(255, 255, 255))
    st_l = getattr(game, "lair_st", None)
    for kind, lair in (st_l.lairs.items() if st_l else ()):
        x, y = flip(lair.x, lair.y)
        d.rectangle((x - 5, y - 5, x + 5, y + 5), fill=(220, 40, 40), outline=(0, 0, 0))
    st = getattr(game, "_explore", None)
    for pl in (st.places if st else []):
        if pl.layer == "over":
            x, y = flip(pl.x, pl.y)
            d.ellipse((x - 3, y - 3, x + 3, y + 3), fill=(255, 220, 60), outline=(0, 0, 0))
    d.text((6, 6), f"seed {game.seed}  ({'random' if game.worldgen == biomes.RANDOM else 'classic'})", fill=(255, 255, 255))
    img.save(path)


if __name__ == "__main__":
    import os
    import sys
    import time
    import main as M
    out = "randmap_shots"
    os.makedirs(out, exist_ok=True)
    g = M.LastLight()
    g.set_visible(False)
    for a in sys.argv[1:] or ["1", "2", "3"]:
        t = time.time()
        used = g.setup_random(int(a))
        print(f"seed {a} -> {used}: {time.time() - t:.1f} s, {len(g.nodes)} nodes, "
              f"{len(g._explore.places)} places, shares " +
              ", ".join(f"{b} {v:.0%}" for b, v in sorted(g.layout.share.items())))
        overview(g, os.path.join(out, f"seed_{used}.png"))
