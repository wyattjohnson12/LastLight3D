"""
test_randommap.py - the title screen's Map: Random option (randmap.py, worldgen 3).

    python3 test_randommap.py

  1. Classic maps (worldgen 2) are exactly what they were before random maps existed (fingerprints taken with
     the code from before randmap.py: nodes, ground, rivers / roads / cliffs, places, lairs).
  2. Random layouts pass their checks for 20 seeds (every region a fair size with room for its lair, easy
     regions round the forest and hard ones further out, rivers starting in the Riverlands, land connected).
  3. The same seed always makes the same random world (and a different seed a different one).
  4. Finished random worlds pass the walk-everywhere check: every region, lair and place reachable on foot.
  5. A random world round-trips through a save, and a co-op client builds the same map from the host's
     "world" message.
  6. The title screen: Classic is the default; picking Random + a seed starts that seed's random map.
"""
import hashlib
import json
import math
import random
import time

import biomes
import main
import randmap
import terrain_map
from settings import MAP_SEED_MAX, MAP_TIER
from test_worldgen import full_print

# seed -> fingerprint of the Classic map, taken with the code before randmap.py
CLASSIC_PRINTS = {
    7: "611256459f619e0199cbc627f985f24d68ec6705d36ec86454777a6fdf099af6",
    2024: "c4889862a307a2fdc72a29cce42350387db9b7de7825db4d01d108086a1bf1c1",
}


def world_print(g):
    """full_print + the land map, the places to discover and the lairs."""
    m = terrain_map.get(g.layout)
    places = [(p.type.key, round(p.x, 2), round(p.y, 2), p.layer) for p in g._explore.places]
    lairs = sorted((k, round(l.x, 2), round(l.y, 2)) for k, l in g.lair_st.lairs.items())
    extra = json.dumps([hashlib.sha256(bytes(m.flags)).hexdigest(), places, lairs,
                        [[round(c, 2) for c in b[:2]] for b in m.bridges]])
    return hashlib.sha256((full_print(g) + extra).encode()).hexdigest()


def main_test():
    g = main.LastLight()
    g.set_visible(False)

    # ---- 1. Classic is untouched
    for seed, want in CLASSIC_PRINTS.items():
        g.setup(seed)
        assert g.worldgen == biomes.CURRENT == 2
        assert world_print(g) == want, f"the Classic map changed for seed {seed}"
    print("1. Classic maps are exactly as before")

    # ---- 2. layouts
    t = time.time()
    for seed in range(100, 120):
        lay = randmap.RandomLayout(seed, biomes.world_size(biomes.RANDOM))
        ok, why = randmap.layout_ok(seed)
        if not ok:
            assert randmap.pick_seed(seed) != seed, "a failing seed is skipped"
            continue
        assert set(lay.centres) == set(biomes.REGIONS)
        for name, (x, y) in lay.centres.items():
            assert lay.biome_at(x, y) == name, f"{name}'s heart is inside it (seed {seed})"
        assert lay.biome_at(*lay.centre) == "forest", "the spawn is in the forest"
        # easy regions are nearer the spawn than hard ones (by their average distance)
        n, lab = lay.cells
        dist = {}
        for k, b in enumerate(lab):
            x, y = (k % n) * randmap.GRID + 50, (k // n) * randmap.GRID + 50
            dist.setdefault(b, []).append(math.hypot(x - lay.centre[0], y - lay.centre[1]))
        mean = {b: sum(v) / len(v) for b, v in dist.items()}
        easy = [b for b in biomes.RING if MAP_TIER[b] <= 1]
        hard = [b for b in biomes.RING if MAP_TIER[b] > 1]
        assert max(mean[b] for b in easy) < min(mean[b] for b in hard), f"easy -> hard going out (seed {seed})"
        ways, lake = randmap.river_ways(lay)
        assert ways and lay.biome_at(*ways[0][0][0]) == "meadow", "the first river starts in the Riverlands"
        m = terrain_map.get(lay)
        assert m.unreached == 0
    ok_count = sum(randmap.layout_ok(s)[0] for s in range(100, 120))
    assert ok_count >= 17, f"most seeds should just work ({ok_count}/20)"
    print(f"2. random layouts: {ok_count}/20 seeds pass as they are ({time.time() - t:.1f}s)")

    # ---- 3. deterministic
    used = randmap.pick_seed(4242)
    g.setup(used, biomes.RANDOM)
    a = world_print(g)
    assert g.worldgen == biomes.RANDOM and g.world_size == biomes.world_size(biomes.RANDOM)
    g.setup(used, biomes.RANDOM)
    assert world_print(g) == a, "the same seed makes the same random map"
    g.setup(randmap.pick_seed(used + 1), biomes.RANDOM)
    assert world_print(g) != a, "another seed makes another map"
    g.setup(used, 2)
    assert world_print(g) != a, "a random map isn't the Classic map of the same seed"
    print("3. random maps are deterministic")

    # ---- 4. whole worlds pass the walk check
    times = []
    for seed in (11, 222, 3333, 44444):
        t = time.time()
        s = g.setup_random(seed)
        times.append(time.time() - t)
        ok, why = randmap.validate(g)
        assert ok, f"seed {s}: {why}"
        assert {l for l in g.lair_st.lairs} and len(g.lair_st.lairs) == 5, "every boss has a lair"
        over = [p for p in g._explore.places if p.layer == "over"]
        assert len(over) >= 20, "places to discover were placed"
        spots = sum(1 for p in over if any(math.hypot(p.x - x, p.y - y) < 60 for _, x, y in g.layout.spots))
        assert spots >= len(g.layout.spots) // 2, "most road-end spots got a place"
    print(f"4. random worlds: start safe, every region / lair / place reachable (built in "
          f"{min(times):.1f}-{max(times):.1f}s)")

    # ---- 5. saves and co-op
    random.seed(5)
    g.players.clear()
    g.cfg["map_mode"], g.cfg["map_seed"] = "random", 777
    g.start()
    assert g.worldgen == biomes.RANDOM and g.seed == g.map_seed_used
    seed, want = g.seed, world_print(g)
    n = next(n for n in g.nodes if n.kind == "rock" and n.layer == "over")
    g.set_node_state(n, "empty")
    data = json.loads(json.dumps(g.save_data()))
    assert data["worldgen"] == biomes.RANDOM and data["seed"] == seed
    g.players.clear()
    g.cfg["map_mode"] = "classic"
    g.setup(999)
    g.start(save=data)
    assert g.worldgen == biomes.RANDOM and g.seed == seed and world_print(g) == want, "a save reloads its map"
    assert g.nodes[n.idx].state == "empty"
    # a client joining: the host's "world" message carries seed + wg, and the client rebuilds from them
    msg = json.loads(json.dumps({"t": "world", "seed": g.seed, "pid": 2, "wg": g.worldgen}))
    c = main.LastLight()
    c.set_visible(False)
    c.setup(int(msg["seed"]), int(msg.get("wg", biomes.LEGACY)))
    assert world_print(c) == want, "a co-op client builds the same random map"
    print("5. random maps survive a save, and co-op clients build the same one")

    # ---- 6. the title screen
    g.cfg.pop("map_mode", None)
    g.cfg.pop("map_seed", None)
    mode, s = g.chosen_map()
    assert mode == "classic" and 0 <= s <= MAP_SEED_MAX, "Classic is the default"
    assert g.map_label().startswith("Map:  Classic")
    g.menu, g.menu_sel = "main", 0
    items = g.menu_items()
    assert items[6] == g.map_label() and items[7].startswith("Screen") and items[-1] == "Quit"
    g.menu_pick(6)
    assert g.menu == "map"
    g.menu_pick(1)
    assert g.chosen_map()[0] == "random"
    g.menu_sel = 2
    import arcade
    g.map_key(arcade.key.KEY_4)
    g.map_key(arcade.key.KEY_2)
    assert "Seed:  42" in g.map_items()[2]
    g.menu_back()                       # keeps the typed seed
    assert g.menu == "main" and g.chosen_map() == ("random", 42)
    g.menu, g.menu_sel = "map", 2
    g.map_key(arcade.key.RIGHT)
    assert g.chosen_map()[1] == 43
    g.menu_pick(3)                      # new random seed
    g.menu_pick(0)
    assert g.chosen_map()[0] == "classic"
    g.menu_pick(4)
    assert g.menu == "main" and g.menu_sel == 6
    print("6. title screen: Classic by default, Random with a seed you can type, nudge or reroll")
    print("ALL RANDOM MAP CHECKS PASSED")


if __name__ == "__main__":
    main_test()
