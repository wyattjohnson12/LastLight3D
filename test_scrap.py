"""
test_scrap.py - checks for scrapping items and buildings and releasing pets (scrap.py).

    python3 test_scrap.py

Opens (and closes) a small game window, like the game itself does.
"""
import math
import random

import main
import scrap
from settings import ITEMS, SCRAP_REACH
from world import Animal


def fresh(g):
    random.seed(11)
    g.net = None
    g.start()
    g.state, g.intro = "playing", None
    return g


def main_test():
    # ---- 1. the pure return function
    r = scrap.scrap_return
    assert r({"stone": 4, "wood": 1}) == {"stone": 3}, r({"stone": 4, "wood": 1})       # 0.75 wood rounds down
    assert r({"iron_ingot": 8, "titan_core": 1, "crystal": 2}) == {"iron_ingot": 6, "crystal": 1}
    assert r({"wood": 20, "stone": 10, "fiber": 6}, 0.5) == {"wood": 7, "stone": 3, "fiber": 2}
    assert r({"wood": 3}, 0.1) == {"wood": 1}, "at least 1 of the main material comes back"
    assert r({"wood": 3}, 0.0) == {"wood": 1}
    assert r({"wood": 4}, 7) == {"wood": 3}, "health above full counts as full"
    assert r({}) == {}

    # ---- 2. what can be scrapped
    assert scrap.scrappable("iron_sword")[0] is not None
    for no in ("berries", "wood", "stew", "iron_ingot"):
        rec, why = scrap.scrappable(no)
        assert rec is None and why, no
    assert scrap.recipe_for("starstone_pickaxe"), "biome recipes are found too"

    g = fresh(main.LastLight())
    p = g.me
    p.layer = "over"

    # ---- 3. scrapping an item from the backpack
    p.inv.clear()
    g.give(p, "iron_sword")
    g.do_action(p, "scrap", {"item": "iron_sword"})       # 1 wood, 4 iron ingot, 1 leather -> 3 iron ingot
    assert "iron_sword" not in p.inv and p.inv.get("iron_ingot") == 3, p.inv
    g.do_action(p, "scrap", {"item": "iron_ingot"})       # materials can't be scrapped
    assert p.inv.get("iron_ingot") == 3
    g.do_action(p, "scrap", {"item": "iron_sword"})       # nothing left: nothing happens
    assert p.inv == {"iron_ingot": 3}, p.inv

    # arrows are ammo (a material): they can't be scrapped
    g.give(p, "arrows", 6)
    g.do_action(p, "scrap", {"item": "arrows"})
    assert p.inv.get("arrows") == 6 and "wood" not in p.inv, p.inv
    del p.inv["arrows"]
    # a recipe that makes several at once is scrapped a whole batch at a time (no 1 arrow -> 1 wood)
    rec = scrap.recipe_for("spear")
    rec["n"] = 3
    try:
        g.give(p, "spear", 2)
        g.do_action(p, "scrap", {"item": "spear"})
        assert p.inv.get("spear") == 2, p.inv
        g.give(p, "spear", 1)
        g.do_action(p, "scrap", {"item": "spear"})      # 5 wood, 4 stone, 2 fiber -> 3 wood, 3 stone, 1 fiber
        assert "spear" not in p.inv and p.inv.get("wood") == 3 and p.inv.get("stone") == 3, p.inv
    finally:
        rec["n"] = 1
    for k in ("wood", "stone", "fiber"):
        p.inv.pop(k, None)

    # durability hook: a worn item gives less
    g.give(p, "iron_armor")
    g.item_condition = lambda pl, it: 0.5                 # 6 iron, 2 leather at half -> 2 iron (main), 0 leather
    g.do_action(p, "scrap", {"item": "iron_armor"})
    assert p.inv.get("iron_ingot") == 3 + 2 and "leather" not in p.inv, p.inv
    del g.item_condition

    # ---- 4. scrapping a building: needs to be close, gives back by its health
    x, y = p.pos
    s = g.add_structure("stone_wall", x + 40, y, layer="over")
    s.hp = s.max_hp / 2                                   # 4 stone, 1 wood at half -> 1 stone
    p.inv.clear()
    g.do_action(p, "scrapb", {"sid": s.sid})
    assert s.sid not in g.structs and p.inv == {"stone": 1}, p.inv
    far = g.add_structure("wood_wall", x + SCRAP_REACH + 200, y, layer="over")
    g.do_action(p, "scrapb", {"sid": far.sid})
    assert far.sid in g.structs, "too far away to scrap"
    g.do_action(p, "scrapb", {"sid": 99999})              # a building that doesn't exist: nothing happens
    g.do_action(p, "scrapb", {"sid": "junk"})

    # the hammer's target is the building in front of you
    p.face = 0.0
    hut = g.add_structure("lantern", x + 60, y, layer="over")
    assert g.scrap_target(p) is hut
    p.face = math.pi
    assert g.scrap_target(p) is not hut, "behind you doesn't count"

    # ---- 5. releasing a pet: armor and load come back, it goes wild
    a = Animal("wolf", x + 30, y, 9001)
    g.over.animals.append(a)
    a.owner, a.mode, a.name, a.armor, a.carry = p.id, "follow", "Rex", "pet_leather_armor", {"wood": 2}
    other = Animal("rabbit", x + 30, y, 9002)
    g.over.animals.append(other)
    other.owner = p.id + 1
    p.inv.clear()
    g.do_action(p, "petfree", {"aid": 9002})              # not your pet: nothing happens
    assert other.owner == p.id + 1
    g.do_action(p, "petfree", {"aid": 9001})
    assert a.owner == -1 and not a.pet and a.armor is None and a.name == ""
    assert p.inv == {"pet_leather_armor": 1, "wood": 2}, p.inv

    # ---- 6. confirm: the first press only asks
    g.give(p, "spear")
    g.ask_scrap_item("spear")
    assert p.inv.get("spear") == 1 and g.scrap_armed(("item", "spear"))
    g.ask_scrap_item("spear")
    assert "spear" not in p.inv, "the second press scraps it"
    g.give(p, "spear")
    g.ask_scrap_item("spear")
    g.flame_t += 10                                       # waited too long: it asks again
    g.ask_scrap_item("spear")
    assert p.inv.get("spear") == 1

    assert all(k in ITEMS for k in p.inv)
    g.close()
    print("scrap checks passed: items, buildings and pets; 75% max, by health; press twice to confirm")


if __name__ == "__main__":
    main_test()
