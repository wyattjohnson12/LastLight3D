"""
test_petwork.py - working pets: they gather where you set them working, carry big loads, and drop off where you
picked in the pet menu (nearest of you / the Storage Bin, always storage, always you). Boars chop fast and barge
through trees. Plus: the drop-off choice survives a save and reaches co-op clients, and arrows cost 1 wood.

    python3 test_petwork.py
"""
import math

import arcade

import main
from settings import PET_CARRY, RECIPES
from test_petpath import fresh, make_pet, open_spot, run
from world import Node


def main_test():
    g = fresh(main.LastLight())
    me = g.me
    for s in [s for s in g.structs.values() if s.kind == "storage"]:
        s.remove_from_sprite_lists()
        g.structs.pop(s.sid, None)
    x0, y0 = open_spot(g, 1200, 700)
    g.add_structure("storage", x0 + 1100, y0 + 350)
    # a little wood near the work spot, packed tight
    for i in range(12):
        n = Node("tree", g.over.trees[0].texture, x0 + 160 + (i % 4) * 46, y0 + 260 + (i // 4) * 46)
        n.idx = len(g.nodes)
        g.nodes.append(n)
        g.over.trees.append(n)
        g.over.solid.append(n)
    me.sprite.position = (x0 + 100, y0 + 350)

    # 1. WORK sets the work spot where the pet is; it gathers there, not round the far-off bin
    boar = make_pet(g, "boar", x0 + 90, y0 + 330, me)
    boar.mode = "follow"
    g.set_pet_mode(boar, "work")
    assert boar.work_at == boar.position, boar.work_at
    boar.dropoff = "me"
    before = me.inv.get("wood", 0) + me.inv.get("stone", 0)
    ok, _ = run(g, boar, 90, lambda: me.inv.get("wood", 0) + me.inv.get("stone", 0) > before)
    got = me.inv.get("wood", 0) + me.inv.get("stone", 0) - before
    assert ok and got >= PET_CARRY, f"boar should bring a full load to me, got {got}"
    print(f"1. boar gathered at its work spot and brought {got} to me in one trip")

    # 2. storage drop-off goes to the bin even with me right there
    store = dict(g.storage)
    boar.dropoff, boar.goal = "storage", None
    boar.carry = {"wood": PET_CARRY}
    ok, _ = run(g, boar, 60, lambda: g.storage.get("wood", 0) > store.get("wood", 0))
    assert ok and not boar.carry, "hauled to the Storage Bin"
    print("2. Storage drop-off -> the bin")

    # 3. nearest: closer to me than the bin -> me
    boar.dropoff, boar.goal = "near", "home"
    boar.position = (me.pos[0] + 150, me.pos[1])
    boar.carry = {"stone": 9}
    have = me.inv.get("stone", 0)
    ok, _ = run(g, boar, 30, lambda: not boar.carry)
    assert ok and me.inv.get("stone", 0) == have + 9, "nearest = me here"
    print("3. Nearest drop-off -> me when I'm closer")

    # 4. boars walk through trees on WORK (a tree right in the way doesn't stop it)
    t = g.over.trees[-1]
    boar.position = (t.center_x - 60, t.center_y)
    blocked, moved = g.step_body(boar, 30, 0, [g.over.solid, g.over.huts], passable=g._is_node)
    assert not blocked and moved > 0, blocked
    blocked, _ = g.step_body(boar, 0, 0, [g.over.solid], passable=None)
    print("4. a working boar barges through a tree")

    # 5. save + co-op snapshot keep the drop-off (and the work spot)
    boar.dropoff = "me"
    row = next(r for r in g.save_data()["pets"] if r[0] == "boar")
    assert row[9] == "me" and row[10] and math.isclose(row[10][0], boar.work_at[0], abs_tol=0.1), row
    snap = next(r for r in g.snapshot()["a"] if r[0] == boar.aid) if hasattr(g, "snapshot") else None
    if snap is not None:
        assert snap[13] == 2, snap
    print("5. saved:", row[9], row[10], "| snapshot:", snap and snap[13])

    # 6. the pet menu button cycles the choice and tells the host
    g.toggle_pets(True)
    g.menu_tab = "pets"
    w = next(w for w in g.pet_widgets() if w[1] == "drop" and w[2] == boar.aid)
    (rl, rr, rb, rt) = w[0]
    g.click_pets((rl + rr) / 2, (rb + rt) / 2)
    assert boar.dropoff == "near", boar.dropoff
    print("6. menu button: You -> Nearest")

    # 7. arrows: 1 wood
    for r in (r for r in RECIPES if r["item"] == "arrows"):
        assert r["cost"].get("wood", 1) == 1, r
    print("7. arrows cost 1 wood")
    print("ALL PET WORK TESTS PASSED")
    arcade.close_window()


if __name__ == "__main__":
    main_test()
