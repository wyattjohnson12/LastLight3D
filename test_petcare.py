"""
test_petcare.py - pets that grow (petcare.py): wild levels and tame points, XP and level ups, spending stat
points (and what each does), gather choices (wood only, ore locked until level 5), work range, stances, wolves
hunting on Attack, taking a pet's load, saves and the co-op snapshot, and the pet's page in the Pets menu.

    python3 test_petcare.py
"""
import math

import arcade

import main
import petcare
from settings import NODES, PET_CARRY
from test_petpath import fresh, make_pet, open_spot, run
from world import Animal


def main_test():
    g = fresh(main.LastLight())
    me = g.me
    for s in [s for s in g.structs.values() if s.kind == "storage"]:
        s.remove_from_sprite_lists()
        g.structs.pop(s.sid, None)
    x0, y0 = open_spot(g, 1200, 800)
    me.sprite.position = (x0 + 100, y0 + 400)

    # 1. wild levels: 1-15, low ones more common
    lv = [petcare.wild_level() for _ in range(3000)]
    assert min(lv) == 1 and max(lv) <= 15 and lv.count(1) > lv.count(12) * 3
    # taming a level 9 boar: 8 points
    boar = make_pet(g, "boar", x0 + 120, y0 + 400, me)
    boar.level = 9
    petcare.on_tamed(g, boar)
    assert boar.points == 8 and boar.max_hp == boar.info["hp"]
    print("1. wild levels ok; a tamed level 9 boar has", boar.points, "points")

    # 2. spending points: health raises max hp, carry raises the load, caps hold
    g.pet_action(me, "petstat", {"aid": boar.aid, "stat": "hp"})
    g.pet_action(me, "petstat", {"aid": boar.aid, "stat": "carry"})
    g.pet_action(me, "petstat", {"aid": boar.aid, "stat": "carry"})
    assert boar.points == 5 and boar.max_hp == round(10 * 1.15, 1) and petcare.carry_cap(boar) == PET_CARRY + 20
    g.pet_action(me, "petstat", {"aid": boar.aid, "stat": "nonsense"})
    assert boar.points == 5
    boar.stats["speed"] = petcare.STATS["speed"][2]
    g.pet_action(me, "petstat", {"aid": boar.aid, "stat": "speed"})
    assert boar.stats["speed"] == petcare.STATS["speed"][2] and boar.points == 5, "capped"
    boar.stats["speed"] = 0
    print("2. stat points: health", boar.max_hp, "carry", petcare.carry_cap(boar))

    # 3. XP: a level up gives a point
    before = boar.level, boar.points
    petcare.gain_xp(g, boar, petcare.xp_need(boar.level) + 1)
    assert boar.level == before[0] + 1 and boar.points == before[1] + 1
    print("3. level up ->", boar.level)

    # 4. gather choices: wood only skips rocks; ore is locked below level 5
    young = make_pet(g, "boar", x0 + 140, y0 + 420, me)
    young.level = 2
    assert petcare.wants(young, "tree") and petcare.wants(young, "rock")
    g.pet_action(me, "petfocus", {"aid": young.aid, "focus": "wood"})
    assert young.focus == "wood" and petcare.wants(young, "tree") and not petcare.wants(young, "rock")
    g.pet_action(me, "petfocus", {"aid": young.aid, "focus": "ore"})
    assert young.focus == "wood", "ore needs level 5"
    young.level = 5
    g.pet_action(me, "petfocus", {"aid": young.aid, "focus": "ore"})
    assert young.focus == "ore" and petcare.wants(young, "iron") and not petcare.wants(young, "crystal")
    young.level = 15
    assert petcare.wants(young, "crystal") and not petcare.wants(young, "tree")
    assert not petcare.wants(young, "hive")
    rabbit = make_pet(g, "rabbit", x0 + 160, y0 + 400, me)
    assert petcare.wants(rabbit, "bush") and petcare.wants(rabbit, "tall_grass") and not petcare.wants(rabbit, "tree")
    print("4. gather: wood only, ore at level 5, crystal at 15; rabbits pick everything soft")

    # 5. a wood-only boar really only brings wood
    young.remove_from_sprite_lists()
    rabbit.remove_from_sprite_lists()
    boar.focus, boar.mode, boar.dropoff = "wood", "work", "me"
    boar.work_at = boar.position
    for i in range(8):
        for kind, lst in (("tree", g.over.trees), ("rock", g.over.rocks)):
            src = next(n for n in lst if n.kind == kind)
            n = main.Node(kind, src.texture, x0 + 200 + i * 50, y0 + (330 if kind == "tree" else 470))
            n.idx = len(g.nodes)
            g.nodes.append(n)
            lst.append(n)
            g.over.solid.append(n)
    wood0, stone0 = me.inv.get("wood", 0), me.inv.get("stone", 0)
    ok, _ = run(g, boar, 120, lambda: me.inv.get("wood", 0) > wood0)
    assert ok and me.inv.get("stone", 0) == stone0, (me.inv.get("wood", 0) - wood0, me.inv.get("stone", 0) - stone0)
    print(f"5. wood-only boar brought {me.inv.get('wood', 0) - wood0} wood, no stone")

    # 6. take its load when it's next to you; not from far away
    boar.carry = {"wood": 7}
    boar.position = (me.pos[0] + 400, me.pos[1])
    g.pet_action(me, "petunload", {"aid": boar.aid})
    assert boar.carry == {"wood": 7}
    boar.position = (me.pos[0] + 60, me.pos[1])
    w = me.inv.get("wood", 0)
    g.pet_action(me, "petunload", {"aid": boar.aid})
    assert not boar.carry and me.inv.get("wood", 0) == w + 7
    print("6. took its load")

    # 7. stances: a peaceful wolf ignores a zombie next to you, a defending one bites it
    wolf = make_pet(g, "wolf", me.pos[0] + 40, me.pos[1], me)
    wolf.mode = "follow"
    z = g.spawn_zombie("over", "walker", (me.pos[0] + 70, me.pos[1] + 10))
    if z is not None:
        wolf.stance = "passive"
        assert petcare.fight(g, wolf, me, None, lambda *a: (1.0, 0.0, 1.0), 100) is None
        wolf.stance = "defensive"
        assert petcare.fight(g, wolf, me, None, lambda *a: (1.0, 0.0, 1.0), 100) is not None
        z.remove_from_sprite_lists()
        print("7. stances: peaceful ignores, defend fights")
    else:
        print("7. (no spawn_zombie helper - stance check skipped)")

    # 8. wolves on WORK + Attack hunt game and bring the meat home
    for a in [a for a in g.over.animals if not a.pet]:
        a.remove_from_sprite_lists()
    deer = Animal("rabbit", wolf.center_x + 200, wolf.center_y, g.next_aid)
    g.next_aid += 1
    g.over.animals.append(deer)
    g.amap[deer.aid] = deer
    g.pet_action(me, "petstance", {"aid": wolf.aid, "stance": "aggressive"})
    g.set_pet_mode(wolf, "work")
    wolf.dropoff = "me"
    meat = me.inv.get("meat", 0)
    ok, _ = run(g, wolf, 60, lambda: me.inv.get("meat", 0) > meat)
    assert ok, (deer.hp, wolf.carry, wolf.goal)
    print("8. a hunting wolf brought", me.inv.get("meat", 0) - meat, "meat")

    # 9. saves and co-op keep it all
    boar.range, boar.stance = "far", "passive"
    row = next(r for r in g.save_data()["pets"] if r[0] == "boar")
    copy = Animal("boar", 0, 0, 999)
    petcare.load_row(copy, row[11])
    assert (copy.level, copy.points, copy.stats, copy.focus, copy.range, copy.stance, copy.max_hp) == \
           (boar.level, boar.points, boar.stats, boar.focus, boar.range, boar.stance, boar.max_hp)
    net = petcare.net_row(boar)
    other = Animal("boar", 0, 0, 998)
    petcare.net_load(other, net)
    assert other.level == boar.level and other.stats == {k: v for k, v in boar.stats.items() if v}
    wild = Animal("boar", 0, 0, 997)
    wild.level = 11
    seen = Animal("boar", 0, 0, 996)
    petcare.net_load(seen, petcare.net_row(wild))
    assert seen.level == 11
    print("9. saved + sent to clients:", row[11])

    # 10. the pet's page: open it from the list, spend a point, change orders, back
    g.toggle_pets(True)
    g.menu_tab = "pets"
    w = next(w for w in g.pet_widgets() if w[1] == "open" and w[2] == boar.aid)
    g.click_pets((w[0][0] + w[0][1]) / 2, (w[0][2] + w[0][3]) / 2)
    assert g.page_pet() is boar
    pts = boar.points
    w = next(w for w in g.page_widgets(boar) if w[1] == "stat" and w[2] == "skill")
    g.click_pets((w[0][0] + w[0][1]) / 2, (w[0][2] + w[0][3]) / 2)
    assert boar.points == pts - 1 and boar.stats["skill"] == 1
    w = next(w for w in g.page_widgets(boar) if w[1] == "focus")
    g.click_pets((w[0][0] + w[0][1]) / 2, (w[0][2] + w[0][3]) / 2)
    assert boar.focus == "stone", boar.focus
    g.on_draw()                     # the page draws
    w = next(w for w in g.page_widgets(boar) if w[1] == "back")
    g.click_pets((w[0][0] + w[0][1]) / 2, (w[0][2] + w[0][3]) / 2)
    assert g.page_pet() is None
    g.on_draw()
    print("10. pet page: open, +1 skill, gather -> stone, back")
    print("ALL PET CARE TESTS PASSED")
    arcade.close_window()


if __name__ == "__main__":
    main_test()
