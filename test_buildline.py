"""
test_buildline.py - building in lines (buildline.py): turning a wall / bridge piece, chaining the next piece
onto its end (straight and round a bend), bridges over ponds, and the angle surviving a save and a snapshot.

    python3 test_buildline.py

Opens (and closes) a small game window, like the game itself does.
"""
import math
import random

import arcade

import buildline
import main
from settings import GRID


def clear_spot(g, p, item):
    """Move p somewhere a piece of `item` can go just east of them."""
    L = g.over
    for _ in range(4000):
        x = random.uniform(600, L.size - 600)
        y = random.uniform(600, L.size - 600)
        p.sprite.position = (x, y)
        _, ghost, ok = g.placement(p, (x + 80, y))
        if ok and not any(s.kind.endswith("_wall") for s in L.builds
                          if math.hypot(s.center_x - x, s.center_y - y) < 400):
            for lst in (L.solid, L.trees, L.rocks, L.bushes, L.zombies):     # a clear patch to build on
                for t in [t for t in lst if not hasattr(t, "sid")
                          and math.hypot(t.center_x - x, t.center_y - y) < 300]:
                    t.remove_from_sprite_lists()
            return ghost
    raise AssertionError("no clear spot")


def main_test():
    g = main.LastLight()
    random.seed(11)
    g.net = None
    g.start()
    g.state, g.intro = "playing", None
    p = g.me
    p.inv["wood_wall"] = 20
    p.inv["bridge"] = 10
    p.hotbar[0], p.selected = "wood_wall", 0

    # 1. turn the first piece, build it, and the next one snaps onto its end pointing the same way
    buildline.turn(p, 3)                       # 45 degrees
    assert p.build_rot == 45
    ghost = clear_spot(g, p, "wood_wall")
    assert ghost.angle == -45, ghost.angle
    g.place(p, ghost.position)
    a = max(g.structs.values(), key=lambda s: s.sid)
    assert a.kind == "wood_wall" and a.angle == -45
    d = GRID / math.sqrt(2)
    end = (a.center_x + d + 6, a.center_y + d - 4)       # roughly at the next spot along the line
    item, ghost, ok = g.placement(p, end)
    assert ok, ghost.why
    assert math.isclose(ghost.center_x, a.center_x + d, abs_tol=0.01), (ghost.position, a.position)
    assert math.isclose(ghost.center_y, a.center_y + d, abs_tol=0.01)
    g.place(p, end)
    b = max(g.structs.values(), key=lambda s: s.sid)
    assert b is not a and b.angle == -45
    print("1. a 45-degree wall chains straight on:", a.position, "->", b.position)

    # 2. the other end works too, and a taken end isn't offered again
    back = (a.center_x - d, a.center_y - d)
    _, ghost, ok = g.placement(p, back)
    assert ok and math.isclose(ghost.center_x, a.center_x - d, abs_tol=0.01), (ok, ghost.why, ghost.position)
    _, ghost, _ = g.placement(p, (a.center_x + d * 0.6, a.center_y + d * 0.6))    # between a and b
    assert math.hypot(ghost.center_x - b.center_x, ghost.center_y - b.center_y) > GRID * 0.5, "not on top of b"
    print("2. other end snaps, taken ends are skipped")

    # 3. a bend: turn 90 degrees, the next piece grows from b's end the new way (the corner overlap is fine)
    buildline.turn(p, 6)                       # 135 degrees
    ux, uy = math.cos(math.radians(45)), math.sin(math.radians(45))
    vx, vy = math.cos(math.radians(135)), math.sin(math.radians(135))
    want = (b.center_x + ux * GRID / 2 + vx * GRID / 2, b.center_y + uy * GRID / 2 + vy * GRID / 2)
    _, ghost, ok = g.placement(p, want)
    assert ok, ghost.why
    assert math.hypot(ghost.center_x - want[0], ghost.center_y - want[1]) < 0.01 and ghost.angle == -135
    print("3. a 90-degree bend joins onto the end")

    # 4. the angle is saved and sent to co-op clients
    row = next(r for r in g.save_data()["structs"] if r[0] == "wood_wall" and r[1] == a.center_x)
    assert row[-1] == -45, row
    s2 = g.add_structure("stone_wall", 100, 100, angle=-30)
    assert s2.angle == -30
    assert g.add_structure("campfire", 200, 200, angle=-30).angle == 0, "only walls / bridges turn"
    print("4. angle saved:", row)

    # 5. bridges: over a pond yes, on dry land no
    p.hotbar[0] = "bridge"
    pond = g.over.ponds[0]
    p.sprite.position = (pond.center_x - 120, pond.center_y)
    p.build_rot = 0
    _, ghost, ok = g.placement(p, pond.position)
    assert ok, ghost.why
    g.place(p, pond.position)
    br = max(g.structs.values(), key=lambda s: s.sid)
    assert br.kind == "bridge"
    nxt = (br.center_x + br.width, br.center_y)
    _, ghost, ok = g.placement(p, (nxt[0] - 10, nxt[1] + 8))
    assert math.isclose(ghost.center_x, nxt[0]) and math.isclose(ghost.center_y, nxt[1]), ghost.position
    print("5a. bridge over a pond, next piece snaps on:", ok, ghost.why)
    assert pond not in g.over.solid, "a bridged pond isn't a solid block any more"
    assert not g.terrain_blocked(br.center_x, br.center_y, "over"), "you can walk the deck"
    off = (br.center_x, br.center_y + br.height / 2 + 14)
    if buildline.is_point_in_polygon(*off, pond.hit_box.get_adjusted_points()):
        assert g.terrain_blocked(*off, "over"), "the open water beside the deck still blocks"
    g.remove_structure(br)
    assert pond in g.over.solid and not g.terrain_blocked(br.center_x, br.center_y, "over"), "solid again"
    g.place(p, pond.position)
    print("5b. the deck is walkable, the water beside it isn't; no bridge -> solid pond again")
    for _ in range(20):          # dry land: no water at the bridge's middle or either end
        p.hotbar[0] = "wood_wall"
        ghost = clear_spot(g, p, "wood_wall")
        p.hotbar[0] = "bridge"
        _, gb, ok = g.placement(p, ghost.position)
        if not buildline.bridge_spot_ok(g, gb, "over"):
            break
    if not buildline.bridge_spot_ok(g, gb, "over"):
        assert not ok and "water" in gb.why, gb.why
        print("5c. no bridge on dry land:", gb.why)

    # 6. bridge cells for a turned bridge cover a turned square
    br = max((s for s in g.structs.values() if s.kind == "bridge"), key=lambda s: s.sid)
    br.angle = -45
    cells = buildline.cells(br, 20)
    cx, cy = int(br.center_x // 20), int(br.center_y // 20)
    assert (cx, cy) in cells and len(cells) > 12
    print("6. turned bridge covers", len(cells), "cells")
    print("ALL BUILDLINE TESTS PASSED")
    arcade.close_window()


if __name__ == "__main__":
    main_test()
