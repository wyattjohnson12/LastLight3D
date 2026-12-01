"""
petpath.py - pets find their way around walls, huts, cliffs and rivers. Used by main._pet_brain.

Pets used to walk in a straight line at whatever they wanted (a bush, a rock, the Storage Bin) and, when
something was in the way, sidestep at random for a moment - fine for a tree, hopeless for a wall or a
cliff. Now:

  * A pet still walks straight while it can (cheap, and looks natural).
  * If it bumps into something and gets no closer for a moment, it plans a route on a grid of CELL x CELL squares (A*, only around itself
    and its target) using the same collision tests as walking (main.step_body), then follows the corners.
  * Gates: a gate is only a little wider than a pet, so a square's middle almost never lines up with the gap.
    Squares in a short lane through each gate are tested (and walked) lined up with the gate instead, so
    routes go through gates. Zombies don't use this file - gates still stop them (defenses.py).
  * Walled in with no gate at all (or walled out): after failing to find a way twice (a few seconds) the pet
    hops over one of the team's walls toward where it wants to go - never over huts, rocks, cliffs or water.
  * If there is no way to get there (a rock on the far side of a cliff), the brain is told so and picks
    something else; that target is skipped for a while (SKIP_SECONDS).

Only the host / solo game runs this (pets are moved on the host), so co-op needs nothing extra.
"""
import heapq
import math

import arcade

CELL = 28                 # grid square (px): a bit smaller than a pet, so gaps a pet fits through are found
MARGIN = 520              # how far outside the start-target box the search may wander (px)
MAX_NODES = 1800          # give up after this many squares (a failed search costs ~20 ms at most)
RETRY_SECONDS = (3.0, 20.0)   # after a failed search wait this long (doubling each time, up to the second)
PROGRESS_SECONDS = 0.8    # bumped into something and no closer after this long -> plan a route
PROGRESS_PX = 24          # ... "closer" means at least this much
REPLAN_SECONDS = 6.0      # follow a route at most this long before checking for a better one
WAYPOINT_REACHED = 18     # px: close enough to a corner to head for the next one
SKIP_SECONDS = 45.0       # an unreachable bush / tree / rock is ignored this long
PLANS_PER_FRAME = 2       # at most this many searches a frame, so many stuck pets never cause a hitch
LOOKAHEAD = 14            # px: a pet following a route heads for a point this far ahead on it
GATE_LANE = 2             # gate lane reaches this many building squares out on each side of a gate
GATE_REACHED = 7          # px: tighter than WAYPOINT_REACHED for the corners inside a gate lane
HOP_AFTER_FAILS = 2       # failed searches in a row before a pet hops a wall
HOP_KINDS = ("wood_wall", "stone_wall", "iron_wall")   # what a pet may hop over (the team's own walls)
HOP_MAX = 150             # px: furthest hop


def _gate_lanes(game, blockers, box):
    """The lanes through the gates inside `box` (x0, y0, x1, y1): (gate x, gate y, axis), where axis "y"
    means walls to the gate's left/right so pets cross it going up/down (and the x is lined up), "x" the
    other way round. A lone gate with no walls beside it needs no lane."""
    gates = getattr(game.over, "gates", None)
    if not gates or not blockers:
        return []
    from settings import GRID
    x0, y0, x1, y1 = box
    out = []
    for gt in gates:
        gx, gy = gt.center_x, gt.center_y
        if not (x0 - GRID * 3 < gx < x1 + GRID * 3 and y0 - GRID * 3 < gy < y1 + GRID * 3):
            continue
        side = {d: bool(arcade.get_sprites_at_point((gx + d[0] * GRID, gy + d[1] * GRID), blockers[0]))
                for d in ((1, 0), (-1, 0), (0, 1), (0, -1))}
        if side[(1, 0)] or side[(-1, 0)]:
            out.append((gx, gy, "y"))
        if side[(0, 1)] or side[(0, -1)]:
            out.append((gx, gy, "x"))
    return out


def _lane_point(lanes, x, y):
    """(x, y) moved onto a gate lane if it is in one, else None."""
    from settings import GRID
    for gx, gy, axis in lanes:
        if axis == "y" and abs(x - gx) < GRID / 2 and abs(y - gy) <= GRID * (GATE_LANE + 0.5):
            return gx, y
        if axis == "x" and abs(y - gy) < GRID / 2 and abs(x - gx) <= GRID * (GATE_LANE + 0.5):
            return x, gy
    return None


def _blocked_test(game, a, blockers, lanes=()):
    """(cell x, cell y) -> True if pet `a` can't stand in the middle of that square. Uses the pet's own hit
    box against the same lists step_body uses (with their spatial hashes), plus cliffs / water. Squares in
    a gate lane are tested lined up with the gate (see point())."""
    cache = {}
    land = bool(blockers)
    ox, oy = a.center_x, a.center_y

    def point(cx, cy):
        x, y = cx * CELL + CELL / 2, cy * CELL + CELL / 2
        return (_lane_point(lanes, x, y) or (x, y)) if lanes else (x, y)

    def blocked(cx, cy):
        k = (cx, cy)
        v = cache.get(k)
        if v is None:
            x, y = point(cx, cy)
            if x < 40 or y < 40 or x > game.world_size - 40 or y > game.world_size - 40:
                v = True
            else:
                a.center_x, a.center_y = x, y
                v = bool(arcade.check_for_collision_with_lists(a, blockers)) if land else False
                if not v and land:
                    v = bool(game.body_blocked(a, x, y))
            cache[k] = v
        return v

    def done():
        a.center_x, a.center_y = ox, oy
    return blocked, done


def plan(game, a, tx, ty, blockers, slack=40):
    """A list of (x, y) corners from pet `a` to within `slack` of (tx, ty), or None if there's no way.
    Corners inside a gate lane are (x, y, GATE_REACHED) so the pet lines up with the gap."""
    m = MARGIN
    lanes = _gate_lanes(game, blockers, (min(a.center_x, tx) - m, min(a.center_y, ty) - m,
                                         max(a.center_x, tx) + m, max(a.center_y, ty) + m))
    blocked, done = _blocked_test(game, a, blockers, lanes)
    try:
        sx, sy = int(a.center_x // CELL), int(a.center_y // CELL)
        gx, gy = int(tx // CELL), int(ty // CELL)
        # the target itself is usually solid (a rock, the bin): getting this close is enough - from there
        # the pet walks the last bit straight in, as before
        reach = max(2, int((slack + 30) // CELL))
        lo_x, hi_x = min(sx, gx) - MARGIN // CELL, max(sx, gx) + MARGIN // CELL
        lo_y, hi_y = min(sy, gy) - MARGIN // CELL, max(sy, gy) + MARGIN // CELL

        def h(x, y):
            dx, dy = abs(x - gx), abs(y - gy)
            return max(dx, dy) + 0.41 * min(dx, dy)

        def at_goal(x, y):
            return max(abs(x - gx), abs(y - gy)) <= reach

        start = (sx, sy)
        came = {start: None}
        cost = {start: 0.0}
        heap = [(h(sx, sy), 0.0, sx, sy)]
        end = None
        n = 0
        steps = ((1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
                 (1, 1, 1.41), (1, -1, 1.41), (-1, 1, 1.41), (-1, -1, 1.41))
        while heap:
            _, c, x, y = heapq.heappop(heap)
            if c > cost.get((x, y), 1e18):
                continue
            if at_goal(x, y):
                end = (x, y)
                break
            n += 1
            if n > MAX_NODES:
                break
            for dx, dy, w in steps:
                nx, ny = x + dx, y + dy
                if nx < lo_x or nx > hi_x or ny < lo_y or ny > hi_y:
                    continue
                if blocked(nx, ny):
                    continue
                if dx and dy and (blocked(x + dx, y) or blocked(x, y + dy)):
                    continue                # no cutting corners past a wall's end
                nc = c + w
                if nc < cost.get((nx, ny), 1e18):
                    cost[(nx, ny)] = nc
                    came[(nx, ny)] = (x, y)
                    heapq.heappush(heap, (nc + h(nx, ny), nc, nx, ny))
        if end is None:
            return None
        cells = []
        k = end
        while k is not None:
            cells.append(k)
            k = came[k]
        cells.reverse()
        if not lanes:
            return _smooth(cells, blocked)
        # squares in a gate lane are kept as tight corners; the plain stretches between them are smoothed
        out, run = [], [cells[0]]
        for c in cells[1:]:
            lp = _lane_point(lanes, c[0] * CELL + CELL / 2, c[1] * CELL + CELL / 2)
            if lp is None:
                run.append(c)
                continue
            if len(run) > 1:
                out += _smooth(run + [c], blocked)[:-1]
            out.append((lp[0], lp[1], GATE_REACHED))
            run = [c]                       # the next plain stretch starts from this lane square
        if len(run) > 1:
            out += _smooth(run, blocked)
        return out
    finally:
        done()


def _line_clear(a, b, blocked):
    """Can a pet walk straight from cell a to cell b? (checks every square the line passes)"""
    (x0, y0), (x1, y1) = a, b
    n = max(abs(x1 - x0), abs(y1 - y0)) * 2
    for i in range(1, n + 1):
        t = i / n
        if blocked(round(x0 + (x1 - x0) * t), round(y0 + (y1 - y0) * t)):
            return False
    return True


def _smooth(cells, blocked):
    """Drop the in-between squares: keep only the corners the pet has to turn at."""
    if not cells:
        return []
    out = []
    i = 0
    while i < len(cells) - 1:
        j = len(cells) - 1
        while j > i + 1 and not _line_clear(cells[i], cells[j], blocked):
            j -= 1
        out.append(cells[j])
        i = j
    return [(x * CELL + CELL / 2, y * CELL + CELL / 2) for x, y in out]


# --------------------------------------------------------------------------- used by main._pet_brain
def steer(game, a, tx, ty, slack, dt):
    """Which way pet `a` should walk to reach (tx, ty): (dx, dy) unit vector, or None when it got there.
    Follows a planned route if it has one for this target; main._update_animals marks it stuck."""
    d = math.hypot(tx - a.center_x, ty - a.center_y)
    if d < slack:
        a.path = None
        return None
    route = getattr(a, "path", None)
    if route and getattr(a, "path_for", None) is not None and math.hypot(
            a.path_for[0] - tx, a.path_for[1] - ty) < CELL * 2:
        a.path_t = getattr(a, "path_t", 0.0) - dt
        while route and math.hypot(route[0][0] - a.center_x, route[0][1] - a.center_y) < (
                route[0][2] if len(route[0]) > 2 else WAYPOINT_REACHED):
            a.path_from = route.pop(0)
        if route and a.path_t > 0:
            wx, wy = route[0][0], route[0][1]
            fr = getattr(a, "path_from", None)
            if fr is not None:
                # stay on the line between corners (an 18 px "close enough" can leave a pet rubbing a
                # wall it then never gets past): head for a point a little ahead on that line
                fx, fy = fr[0], fr[1]
                sx, sy = wx - fx, wy - fy
                sl = math.hypot(sx, sy)
                if sl > 1:
                    t = ((a.center_x - fx) * sx + (a.center_y - fy) * sy) / (sl * sl)
                    t = min(1.0, max(0.0, t) + LOOKAHEAD / sl)
                    wx, wy = fx + sx * t, fy + sy * t
            wd = math.hypot(wx - a.center_x, wy - a.center_y) or 1
            return (wx - a.center_x) / wd, (wy - a.center_y) / wd
        a.path = None
    a.want = (tx, ty, slack)          # where it's heading (for the stuck handler below)
    return (tx - a.center_x) / d, (ty - a.center_y) / d


def no_progress(game, a, bumped, dt):
    """Called every step for a moving pet: True when it has bumped into something and got no closer to
    where it wants to go for PROGRESS_SECONDS (sliding up and down a wall counts as no progress)."""
    want = getattr(a, "want", None)
    if want is None or getattr(a, "path", None) or getattr(a, "plan_wait", 0.0) > game.flame_t:
        a.prog = None
        return False
    d = math.hypot(want[0] - a.center_x, want[1] - a.center_y)
    pr = getattr(a, "prog", None)
    if pr is None or pr[2] != want[:2]:
        a.prog = [0.0, d, want[:2], bumped]
        return False
    pr[0] += dt
    pr[3] = pr[3] or bumped
    if pr[0] < PROGRESS_SECONDS:
        return False
    stuck = pr[3] and d > pr[1] - PROGRESS_PX
    a.prog = [0.0, d, want[:2], False]
    return stuck


def unstick(game, a, blockers):
    """Called when a pet has been stuck a moment: plan a route to where it wants to go.
    Returns False if there's no way there (the brain then picks another target)."""
    want = getattr(a, "want", None)
    if want is None:
        return True
    fr = getattr(game, "_path_frame", None)
    if fr != game.flame_t:
        game._path_frame, game._path_n = game.flame_t, 0
    if game._path_n >= PLANS_PER_FRAME:
        a.prog = None                  # too many searches this frame: try again shortly
        return True
    game._path_n += 1
    tx, ty, slack = want
    route = plan(game, a, tx, ty, blockers, slack)
    if route is None:
        a.path = None
        n = getattr(a, "plan_fails", 0)
        if n + 1 >= HOP_AFTER_FAILS and hop(game, a, tx, ty, blockers):
            a.plan_fails, a.prog = 0, None
            return True
        a.plan_fails = n + 1
        a.plan_wait = game.flame_t + min(RETRY_SECONDS[1], RETRY_SECONDS[0] * 2 ** n)
        return False
    a.path, a.path_for, a.path_t = route, (tx, ty), REPLAN_SECONDS
    a.path_from = (a.center_x, a.center_y)
    a.plan_fails = 0
    return True


def hop(game, a, tx, ty, blockers):
    """Last resort when there's no way round: hop pet `a` over one of the team's walls toward (tx, ty).
    Only if everything it would pass over is a wall (HOP_KINDS) and it lands on clear ground, closer.
    Returns True if it hopped."""
    ox, oy = a.center_x, a.center_y
    d = math.hypot(tx - ox, ty - oy)
    if d < 1:
        return False
    ux, uy = (tx - ox) / d, (ty - oy) / d
    over_wall = False
    try:
        step = 6
        for i in range(1, int(HOP_MAX / step) + 1):
            x, y = ox + ux * step * i, oy + uy * step * i
            a.center_x, a.center_y = x, y
            hits = arcade.check_for_collision_with_lists(a, blockers) if blockers else []
            if any(getattr(h, "kind", None) not in HOP_KINDS for h in hits):
                return False                      # a hut, a rock, a tree...: not hoppable
            if game.body_blocked(a, x, y):
                return False                      # a cliff or water
            if hits:
                over_wall = True
                continue
            if over_wall:                          # cleared the wall: land here
                if math.hypot(tx - x, ty - y) >= d:
                    return False
                ox, oy = x, y
                if hasattr(game, "burst"):
                    game.burst(x, y, (200, 190, 160), 8, 70, layer="over")
                return True
        return False
    finally:
        a.center_x, a.center_y = ox, oy


def skip(game, a, node):
    """Remember that `node` can't be reached by this pet, for a while."""
    sk = getattr(a, "skip", None)
    if sk is None:
        sk = a.skip = {}
    sk[id(node)] = game.flame_t + SKIP_SECONDS


def skipped(game, a, node):
    sk = getattr(a, "skip", None)
    return bool(sk) and sk.get(id(node), 0) > game.flame_t
