"""
test_buildfx.py - building feel (buildfx.py): the reason you get when you can't build somewhere, aiming past
your reach pulling the spot back in, and the build-up animation hiding the building only while it plays.

    python3 test_buildfx.py

Opens (and closes) a small game window, like the game itself does.
"""
import math
import random
import time

import buildfx
import main
from settings import BUILD_REACH, GRID


def main_test():
    g = main.LastLight()
    random.seed(7)
    g.net = None
    g.start()
    g.state, g.intro = "playing", None
    p = g.me
    x, y = p.pos
    p.inv["wood_wall"] = 5
    p.hotbar[0] = "wood_wall"
    p.selected = 0

    # 1. aiming far away: the spot is pulled back inside your reach, so it can still be built on
    tx, ty = buildfx.reach_clamp(x, y, x + 900, y, 100)
    assert math.isclose(math.hypot(tx - x, ty - y), 100), "clamped to the reach"
    assert buildfx.reach_clamp(x, y, x + 50, y + 10, 100) == (x + 50, y + 10), "near spots stay put"
    item, ghost, ok = g.placement(p, (x + 900, y))
    assert math.hypot(ghost.center_x - x, ghost.center_y - y) < BUILD_REACH, "far aim lands within reach"
    print("1. far aim is pulled back within reach:", ok, ghost.why)

    # 2. a blocked spot says what's in the way, and place() doesn't build or use the item
    spot = (x + 2 * GRID, y)
    s0 = g.add_structure("stone_wall", math.floor(spot[0] / GRID + 0.5) * GRID, math.floor(spot[1] / GRID + 0.5) * GRID)
    item, ghost, ok = g.placement(p, spot)
    assert not ok and ghost.why == "Blocked by a Stone Wall.", ghost.why
    n = len(g.structs)
    g.place(p, spot)
    assert len(g.structs) == n and p.inv["wood_wall"] == 5, "nothing built, nothing used"
    print("2. blocked spot:", ghost.why)

    # 3. a good spot: built at once for the game, hidden only while it grows, then shown again
    g.remove_structure(s0)
    item, ghost, ok = g.placement(p, spot)
    assert ok and ghost.why is None, ghost.why
    g.place(p, spot)
    s = max(g.structs.values(), key=lambda s: s.sid)
    assert s.kind == "wood_wall" and s in g.over.solid, "the wall blocks right away"
    assert buildfx.rising(g, s) and s.alpha == 0, "hidden while the stand-in grows"
    g._rising[s.sid] = (s, time.perf_counter() - buildfx.BUILD_RISE_TIME - 0.01, g._rising[s.sid][2])
    buildfx.expire(g)
    assert not buildfx.rising(g, s) and s.alpha == 255, "shown again when done"
    print("3. build animation hides it only while it plays")

    # 4. a building removed while it's still growing doesn't leave anything behind
    g.place(p, (x - 2 * GRID, y))
    s2 = max(g.structs.values(), key=lambda s: s.sid)
    assert buildfx.rising(g, s2)
    g.remove_structure(s2)
    buildfx.expire(g)
    assert not g._rising, "removed buildings stop animating"
    print("4. removed mid-animation: cleaned up")
    g.close()
    print("all buildfx checks passed")


if __name__ == "__main__":
    main_test()
