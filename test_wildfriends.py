"""
test_wildfriends.py - the Wild Friends update (wildfriends.py): riding a horse (speed, getting off, the mount
staying put when its rider dies, an elk keeping the cold off), the fox's finds and fletching, the goat mining
ore at level 1, the salamander smelting / cooking / relighting fires, the owl's warning, the turtle's 120 load
and shell, the "Guard base" night duty, and where the new animals live. Plus: saves and co-op rows.

    python3 test_wildfriends.py
"""
import math

import arcade

import biomes
import main
import petcare
import wildfriends
from settings import ANIMALS, DAY_CYCLE_SECONDS, DAWN_START, DUSK_START
from test_petpath import fresh, make_pet, open_spot, run
from world import Node


def clear_storage(g):
    for s in [s for s in g.structs.values() if s.kind == "storage"]:
        s.remove_from_sprite_lists()
        g.structs.pop(s.sid, None)


def main_test():
    g = fresh(main.LastLight())
    me = g.me
    said = []
    real_say = g.say
    g.say = lambda msg, t=4.0, to=None, loot=None: (said.append(msg), real_say(msg, t, to, loot))
    clear_storage(g)
    x0, y0 = open_spot(g, 1400, 900)
    g.clock = 0.1 * DAY_CYCLE_SECONDS            # mid-morning
    me.sprite.position = (x0 + 200, y0 + 450)

    # 1. riding: G next to your horse, 340 px/s (+6% a Speed point), no energy, G again to get off
    horse = make_pet(g, "horse", x0 + 240, y0 + 450, me)
    horse.mode = "follow"
    assert wildfriends.ride_ready(g, me)
    g.do_action(me, "ride", {})
    assert me.riding == horse.aid and horse.rider == me.id, (me.riding, horse.rider)
    assert wildfriends.ride_speed(g, me) == 340
    me.move, me.sprinting, me.energy = (1, 0), True, 50.0
    x = me.pos[0]
    for _ in range(30):
        g.move_player(me, 1 / 30)
        g._update_animals(1 / 30)
    moved = me.pos[0] - x
    assert 300 < moved < 360, moved
    assert not g.sprint_active(me), "riding: no sprinting / no energy"
    assert math.dist(horse.position, me.pos) < 1, "the horse goes where you go"
    horse.stats["speed"] = 5
    assert math.isclose(wildfriends.ride_speed(g, me), 340 * 1.3), wildfriends.ride_speed(g, me)
    horse.ride_px = 2390
    xp = horse.xp
    for _ in range(3):
        g.move_player(me, 1 / 30)
        g._update_animals(1 / 30)
    assert horse.xp > xp or horse.level > 1, "a mount earns XP from the distance ridden"
    g.do_action(me, "ride", {})
    assert me.riding is None and horse.rider is None
    me.move = (0, 0)
    print(f"1. rode the horse {moved:.0f} px in 1 s (340/s), +30% with 5 Speed points, XP from riding, got off")

    # an elk keeps the region's cold off you; if the rider dies, the mount stays right there
    elk = make_pet(g, "elk", me.pos[0] + 30, me.pos[1], me)
    elk.mode = "follow"
    g.do_action(me, "ride", {})
    assert me.riding == elk.aid and wildfriends.keeps_cold_off(g, me)
    me.health = 0
    g._update_survivor(me, 1 / 30)
    assert me.riding is None and elk.rider is None and elk.mode == "stay", (me.riding, elk.rider, elk.mode)
    g.respawn(me)
    me.sprite.position = (x0 + 200, y0 + 450)
    for a in (horse, elk):
        a.remove_from_sprite_lists()
        g.amap.pop(a.aid, None)
    print("   an elk keeps the tundra's cold off; a downed rider's mount stays where it is")

    # 2. fox: fletches 6 arrows when storage is low, otherwise finds something
    g.add_structure("storage", x0 + 1200, y0 + 450)
    fox = make_pet(g, "fox", x0 + 300, y0 + 450, me)
    g.set_pet_mode(fox, "work")
    g.storage.clear()
    g.storage.update({"wood": 2, "stone": 2, "fiber": 2, "arrows": 3})
    fox.scav_t = 0.01
    run(g, fox, 0.2, lambda: g.storage.get("arrows", 0) > 3)
    assert g.storage.get("arrows") == 9 and g.storage.get("wood") == 1, g.storage
    g.storage["arrows"] = 100                       # plenty: it goes back to finding things
    fox.scav_t = 0.01
    run(g, fox, 0.2, lambda: fox.carrying > 0)
    assert fox.carrying > 0 and all(k in dict((r[0], 1) for r in wildfriends.SCAVENGE) for k in fox.carry), fox.carry
    assert sum(w for _, _, w in wildfriends.SCAVENGE) == 100
    print(f"2. fox fletched 6 arrows from storage, then found {petcare.load_text(fox)}")
    fox.remove_from_sprite_lists()
    g.amap.pop(fox.aid, None)

    # rabbits on WORK fletch too
    rabbit = make_pet(g, "rabbit", x0 + 300, y0 + 450, me)
    g.set_pet_mode(rabbit, "work")
    g.storage.update({"arrows": 0, "wood": 1, "stone": 1, "fiber": 1})
    rabbit.fletch_t = 0.01
    run(g, rabbit, 0.2, lambda: g.storage.get("arrows", 0) > 0)
    assert g.storage.get("arrows") == 6, g.storage
    rabbit.remove_from_sprite_lists()
    g.amap.pop(rabbit.aid, None)
    print("   a working rabbit fletched 6 arrows too")

    # 3. goat: mines iron ore at level 1 (anything a stone pickaxe can); iron-pickaxe rock from level 10
    goat = make_pet(g, "goat", x0 + 300, y0 + 300, me)
    assert goat.level == 1 and petcare.wants(goat, "iron") and petcare.wants(goat, "boulder")
    assert not petcare.wants(goat, "crystal") and not petcare.wants(goat, "tree")
    goat.level = 10
    assert petcare.wants(goat, "crystal")
    goat.level = 1
    proto = next(n for n in g.nodes if n.kind == "iron") if any(n.kind == "iron" for n in g.nodes) else g.over.rocks[0]
    for n in [n for lst in g.over.node_lists() for n in lst if math.dist(n.position, (x0 + 300, y0 + 300)) < 1500]:
        n.state = "gone"                           # nothing else around: just the ore
    ore = Node("iron", proto.texture, x0 + 420, y0 + 300)
    ore.idx = len(g.nodes)
    g.nodes.append(ore)
    g.over.rocks.append(ore)
    g.set_pet_mode(goat, "work")
    ok, _ = run(g, goat, 20, lambda: goat.carry.get("iron_ore", 0) >= 2)
    assert ok, goat.carry
    assert ANIMALS["goat"].get("climbs") and petcare.focus_label(goat) == "Ore & Stone"
    print(f"3. a level 1 goat mined {goat.carry} (2 a hit); crystal waits for level 10; it climbs cliffs")
    goat.remove_from_sprite_lists()
    g.amap.pop(goat.aid, None)

    # 4. salamander: relights a fire that went out, smelts iron, cooks meat (all from storage)
    fire = g.add_structure("campfire", x0 + 600, y0 + 300)
    furnace = g.add_structure("furnace", x0 + 700, y0 + 300)
    g.set_fire(fire, False)
    fire.out_t = 999
    sal = make_pet(g, "salamander", x0 + 560, y0 + 380, me)
    g.set_pet_mode(sal, "work")
    g.storage.update({"iron_ore": 2, "coal": 2, "meat": 2})
    ok, _ = run(g, sal, 20, lambda: fire.lit)
    assert ok, "relit the campfire"
    ok, _ = run(g, sal, 20, lambda: g.storage.get("iron_ingot", 0) >= 1 and g.storage.get("cooked_meat", 0) >= 1)
    assert ok, g.storage
    print(f"4. salamander relit the fire, smelted {g.storage['iron_ingot']} ingot(s), cooked "
          f"{g.storage['cooked_meat']} meat")
    sal.mode = "follow"
    sal.position = me.pos
    assert wildfriends.stoker_warms(g, me)
    sal.remove_from_sprite_lists()
    g.amap.pop(sal.aid, None)

    # 5. owl: warns where a new group comes from, reveals them (owner only), then waits 20 s
    owl = make_pet(g, "owl", me.pos[0] - 20, me.pos[1], me)
    owl.mode = "follow"
    said.clear()
    for k in range(4):
        g.spawn_zombie("over", at=(me.pos[0] + 400 + k * 20, me.pos[1] + 400))
    wildfriends.scout_update(g, 1 / 30)
    msg = next((m for m in said if m.startswith("Owl:")), None)
    assert msg == "Owl: 4 zombies coming from the north-east!", said
    assert len(wildfriends.revealed(g, me)) == 4
    said.clear()
    g.spawn_zombie("over", at=(me.pos[0] - 500, me.pos[1]))
    wildfriends.scout_update(g, 1 / 30)
    assert not any(m.startswith("Owl:") for m in said), "at most once every 20 s"
    wildfriends.scout_update(g, wildfriends.SCOUT_WARN_EVERY)
    assert any(m == "Owl: 1 zombie coming from the west!" for m in said), said
    print(f"5. {msg}  (then quiet for 20 s; next: west)")
    for z in list(g.over.zombies):
        z.remove_from_sprite_lists()
    owl.remove_from_sprite_lists()
    g.amap.pop(owl.aid, None)

    # 6. turtle: 120 a trip (+20 a Carry point), its shell soaks bites like 4 armor
    turtle = make_pet(g, "turtle", me.pos[0], me.pos[1], me)
    assert petcare.carry_cap(turtle) == 120
    turtle.stats["carry"] = 2
    assert petcare.carry_cap(turtle) == 160
    boar = make_pet(g, "boar", me.pos[0], me.pos[1], me)
    turtle.hp = boar.hp = 100
    g.hurt_pet(turtle, 10)
    g.hurt_pet(boar, 10)
    assert 100 - turtle.hp < 100 - boar.hp, (turtle.hp, boar.hp)
    print(f"6. turtle carries 120 (160 with 2 points); a 10 bite does {100 - turtle.hp:.1f} to it, 10 to a boar")
    boar.remove_from_sprite_lists()
    g.amap.pop(boar.aid, None)

    # 7. Guard base: at dusk off to the Storage Bin, at dawn back to its order (follow)
    wolf = make_pet(g, "wolf", me.pos[0] + 40, me.pos[1], me)
    wolf.mode = "follow"
    turtle.mode = "follow"
    turtle.position = (me.pos[0] - 40, me.pos[1])
    g.do_action(me, "petnight", {"aid": wolf.aid, "night": "guard"})
    g.do_action(me, "petnight", {"aid": turtle.aid, "night": "guard"})
    assert wolf.night == "guard"
    bin_ = g.nearest_storage(me.pos)
    g.clock = (DUSK_START + 0.01) * DAY_CYCLE_SECONDS
    ok, _ = run(g, wolf, 30, lambda: math.dist(wolf.position, bin_.position) < 200
                and math.dist(turtle.position, bin_.position) < 220)
    assert ok and wolf.guarding and turtle.guarding, (math.dist(wolf.position, bin_.position),
                                                       math.dist(turtle.position, bin_.position))
    assert wolf.mode == "follow", "its order doesn't change"
    g.clock = (DAWN_START + 0.01) * DAY_CYCLE_SECONDS
    ok, _ = run(g, wolf, 30, lambda: math.dist(wolf.position, me.pos) < 150)
    assert ok and not wolf.guarding, math.dist(wolf.position, me.pos)
    print("7. Guard base: at dusk the wolf and turtle went to the Storage Bin, at dawn the wolf came back to me")

    # 8. saves and co-op rows keep the night duty; older rows load with "keep going"
    row = petcare.save_row(wolf)
    assert row["nt"] == "guard"
    copy = make_pet(g, "wolf", 0, 0, me)
    petcare.load_row(copy, row)
    assert copy.night == "guard"
    petcare.load_row(copy, {"lv": 3})
    assert copy.night == "keep"
    net = petcare.net_row(wolf)
    petcare.net_load(copy, net)
    assert copy.night == "guard"
    petcare.net_load(copy, net[:8])                 # an older host: nothing changes, nothing breaks
    print("8. night duty saved + sent to clients; older saves default to Keep going")

    # 9. the pet page shows the new rows
    g.toggle_pets(True)
    labels = [w[3] for w in g.page_widgets(wolf)]
    assert any(lab.startswith("At night: Guard base") for lab in labels), labels
    horse2 = make_pet(g, "horse", 0, 0, me)
    assert any(w[3].startswith("G: ride") for w in g.page_widgets(horse2)), "mounts say how to ride"
    goat2 = make_pet(g, "goat", 0, 0, me)
    assert any(lab == "Gather: Ore & Stone" for lab in [w[3] for w in g.page_widgets(goat2)])
    print("9. pet page: At night, G: ride, the goat's gather choices")

    # 10. where they live: each only in its own regions (owls only at night)
    seen = set()
    S = g.world_size
    for i in range(40):
        for j in range(40):
            pos = (S * (i + 0.5) / 40, S * (j + 0.5) / 40)
            b = biomes.get(g.biome_at(pos))
            region = b.name if b.animals is not None else "forest"
            seen.add(region)
            w = g.animal_weights(pos)
            for kind, v in ANIMALS.items():
                if v.get("lives"):
                    assert w.get(kind, 2) == v["lives"].get(region, 0), (kind, region, w.get(kind))
    assert {"forest", "meadow", "tundra", "highlands", "ash", "mire"} <= seen, seen
    assert ANIMALS["owl"]["night_only"] and ANIMALS["owl"]["flies"]
    g.clock = 0.1 * DAY_CYCLE_SECONDS
    for _ in range(30):
        a = g.spawn_animal()
        assert a is None or not a.info.get("night_only"), "no owls by day"
    g.clock = (DUSK_START + 0.2) * DAY_CYCLE_SECONDS
    kinds = {getattr(g.spawn_animal(night=True), "kind", None) for _ in range(30)}
    assert kinds <= {"owl", None} and "owl" in kinds, kinds
    print("10. new animals live only where the plan says; owls fly and come out at night")
    print("ALL WILD FRIENDS TESTS PASSED")
    arcade.close_window()


if __name__ == "__main__":
    main_test()
