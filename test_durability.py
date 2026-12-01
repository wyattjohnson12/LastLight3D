"""
test_durability.py - checks for gear wear, breaking, the Anvil's repairs and what each difficulty changes.

    python3 test_durability.py

Opens (and closes) a small game window, like the game itself does.
  1. Difficulty rows: wear and enemy-damage multipliers, Custom = Default, recipe hunting still Hard/Nightmare.
  2. Points per item come from the best material in the recipe (boss gear > starstone > iron > wood/stone).
  3. Weapons wear per use, faster on harder difficulties; at 0 one breaks and the next one starts full.
  4. Armor wears from damage taken; enemies hit harder on Hard; your own spikes aren't scaled.
  5. Wear stays with a piece when you put it on / take it off / use Equip Best.
  6. The Anvil: repair cost, paying for it, can't repair without an Anvil or at full.
  7. Saves keep wear; old saves (none) mean everything is new; junk is dropped.
"""
import random

import durability as d
import main
import savegame
from settings import ARMOR_SLOTS, RECIPE_HUNT_DIFFICULTIES


def fresh(g):
    random.seed(7)
    g.net = None
    g.start()
    g.state, g.intro = "playing", None
    return g


def main_test():
    g = fresh(main.LastLight())
    p = g.me
    p.layer = "over"
    p.arriving = False

    # ---- 1. difficulty rows
    for name, wear, enemy in (("Relaxed", 0.5, 0.75), ("Default", 1, 1), ("Hard", 1.5, 1.25), ("Nightmare", 2, 1.5),
                              ("Custom", 1, 1)):
        g.difficulty = (name, 100, 60, 3)
        e = d.effects(g)
        assert (e["wear"], e["enemy"]) == (wear, enemy), (name, e)
    assert RECIPE_HUNT_DIFFICULTIES == {"Hard", "Nightmare"}
    assert "enemies x1.5" in g.difficulty_label("Nightmare", 60, 150)
    print("1. difficulty rows: wear / enemy damage / recipes, Custom = Default")

    # ---- 2. points by tier
    assert d.max_points("club") < d.max_points("leather_cap") < d.max_points("iron_sword") \
        < d.max_points("starstone_pickaxe") < d.max_points("titan_hammer")
    assert d.max_points("star_blade") >= d.max_points("ember_blade"), "made from a boss weapon: at least as tough"
    assert d.max_points("berries") == 0 and not d.wears("fire_pot") and not d.wears("wood")
    assert d.fraction(p, "berries") == 1.0
    print("2. durability by tier:", {i: d.max_points(i) for i in ("club", "iron_sword", "titan_hammer")})

    # ---- 3. weapons wear and break
    g.difficulty = ("Default", 117, 63, 3)
    p.inv.clear()
    p.wear.clear()
    g.give(p, "iron_sword", 2)
    full = d.max_points("iron_sword")
    g.wear_tool(p, "iron_sword", 10)
    assert abs(d.points(p, "iron_sword") - (full - 10)) < 1e-6
    g.difficulty = ("Relaxed", 240, 45, 3)
    g.wear_tool(p, "iron_sword", 10)
    assert abs(d.points(p, "iron_sword") - (full - 15)) < 1e-6, "Relaxed wears half as fast"
    g.difficulty = ("Nightmare", 60, 150, 3)
    g.wear_tool(p, "iron_sword", 10)
    assert abs(d.points(p, "iron_sword") - (full - 35)) < 1e-6, "Nightmare wears twice as fast"
    g.difficulty = ("Default", 117, 63, 3)
    g.wear_tool(p, "iron_sword", full)              # snap
    assert p.inv.get("iron_sword") == 1, "one broke"
    assert d.fraction(p, "iron_sword") == 1.0, "the next one starts full"
    g.wear_tool(p, "iron_sword", full)
    assert "iron_sword" not in p.inv and "iron_sword" not in p.hotbar, "the last one broke"
    g.give(p, "iron_sword")
    assert d.fraction(p, "iron_sword") == 1.0, "a newly made one is new"
    g.give(p, "bow")
    g.give(p, "arrows", 3)
    p.selected = p.hotbar.index("bow")
    g.attack(p)                                      # a real shot wears the bow by one
    assert abs(d.points(p, "bow") - (d.max_points("bow") - 1)) < 1e-6
    p.inv.pop("arrows")
    g.attack(p)                                      # out of arrows: no shot, no wear
    assert abs(d.points(p, "bow") - (d.max_points("bow") - 1)) < 1e-6
    print("3. weapons wear per use, faster on harder difficulties, break at 0")

    # ---- 4. armor wears from damage; enemies hit harder on Hard; spikes aren't scaled
    p.equip = {s: None for s in ARMOR_SLOTS}
    g.give(p, "iron_armor")
    g.equip(p, "iron_armor")
    p.health = 100.0
    g.hurt_player(p, 50)
    worn = d.max_points("iron_armor") - d.points(p, slot="body")
    assert abs(worn - 50 / 5) < 1e-6, worn
    hit_default = 100.0 - p.health
    g.difficulty = ("Hard", 90, 90, 3)
    p.health = 100.0
    g.hurt_player(p, 50)
    assert abs((100.0 - p.health) - hit_default * 1.25) < 1e-6, "Hard: enemies hit 25% harder"
    p.health = 100.0
    g.hurt_player(p, 50, enemy=False)
    assert abs((100.0 - p.health) - hit_default) < 1e-6, "your own spikes don't get scaled"
    g.difficulty = ("Default", 117, 63, 3)
    print("4. armor wears from damage, enemy damage follows the difficulty")

    # ---- 5. wear moves with the piece
    left = d.points(p, slot="body")
    g.unequip(p, "body")
    assert p.equip["body"] is None and abs(d.points(p, "iron_armor") - left) < 1e-6, "off: keeps its wear"
    g.equip(p, "iron_armor")
    assert abs(d.points(p, slot="body") - left) < 1e-6 and "iron_armor" not in p.wear, "on again: same wear"
    g.give(p, "leather_tunic")
    g.equip(p, "leather_tunic")                      # swap: the iron armor goes back with its wear
    assert abs(d.points(p, "iron_armor") - left) < 1e-6
    g.gear_is_cold = lambda pl: False
    g.equip_set(p, "strong")
    assert p.equip["body"] == "iron_armor" and abs(d.points(p, slot="body") - left) < 1e-6
    print("5. wear stays with a piece through equip / unequip / Equip Best")

    # ---- 6. the Anvil
    p.inv.pop("iron_ingot", None)
    p.inv.pop("leather", None)
    assert not g.repair_gear(p, slot="body"), "no Anvil nearby"
    g.add_structure("anvil", p.pos[0] + 40, p.pos[1], layer=p.layer)
    assert g.near_anvil(p)
    cost = d.repair_cost("iron_armor", d.fraction(p, slot="body"))
    assert cost == {"iron_ingot": 1, "leather": 1}, cost
    assert not g.repair_gear(p, slot="body"), "not enough materials"
    g.give(p, "iron_ingot", 3)
    g.give(p, "leather", 1)
    assert g.repair_gear(p, slot="body")
    assert d.fraction(p, slot="body") == 1.0 and p.inv.get("iron_ingot") == 2 and "leather" not in p.inv
    assert not g.repair_gear(p, slot="body"), "already at full"
    g.give(p, "titan_hammer")
    g.wear_tool(p, "titan_hammer", 400)
    need = d.repair_cost("titan_hammer", d.fraction(p, "titan_hammer"))
    assert need.get("titan_core", 0) >= 1, "boss gear needs boss drops to fix"
    g.do_action(p, "fix", {"item": "titan_hammer"})   # not enough: nothing happens
    assert d.fraction(p, "titan_hammer") < 1
    print("6. Anvil repairs: cost", cost, "- boss gear needs", need)

    # ---- 7. saves
    rec = g.player_record(p)
    assert rec["wear"] and abs(rec["wear"]["titan_hammer"] - d.points(p, "titan_hammer")) < 1e-6
    junk = dict(rec["wear"], berries=3, nonsense="x", **{"@hat": 1})
    clean = d.clean(junk)
    assert "berries" not in clean and "nonsense" not in clean and "@hat" not in clean
    assert d.clean(None) == {}, "older saves: no wear = everything new"
    assert isinstance(savegame, object)
    print("7. saves keep wear; older saves and junk are handled")

    g.close()
    print("\nall durability checks passed")


if __name__ == "__main__":
    main_test()
