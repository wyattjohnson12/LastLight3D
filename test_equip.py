"""
test_equip.py - checks for the backpack's Equip Best / Strongest / Warmest buttons.

    python3 test_equip.py

Opens (and closes) a small game window, like the game itself does.
"""
import random

import main
from settings import ARMOR_SLOTS


def fresh(g):
    random.seed(7)
    g.net = None
    g.start()
    g.state, g.intro = "playing", None
    return g


def kit(g, p):
    p.inv.clear()
    p.equip = {s: None for s in ARMOR_SLOTS}
    for it in ("leather_cap", "iron_helmet", "leather_tunic", "iron_armor", "chitin_armor",
               "fur_cloak", "frost_cloak"):
        g.give(p, it)


def main_test():
    g = fresh(main.LastLight())
    p = g.me
    p.layer = "over"

    # ---- 1. strongest: most armor in every slot, the rest goes back in the backpack
    kit(g, p)
    g.do_action(p, "equipset", {"mode": "strong"})
    assert p.equip == {"head": "iron_helmet", "body": "chitin_armor", "cloak": "frost_cloak"}, p.equip
    assert p.inv.get("iron_armor") == 1 and "chitin_armor" not in p.inv

    # ---- 2. warmest: most warmth (frost cloak, tunic/chitin tie broken by armor, leather cap)
    g.do_action(p, "equipset", {"mode": "warm"})
    assert p.equip["head"] == "leather_cap" and p.equip["cloak"] == "frost_cloak", p.equip
    assert p.equip["body"] == "chitin_armor", p.equip
    assert p.inv.get("iron_helmet") == 1, "swapped-out gear is never lost"

    # ---- 3. best: armor first in a warm place, warmth first in the cold
    g.gear_is_cold = lambda pl: False
    g.do_action(p, "equipset", {"mode": "best"})
    assert p.equip["head"] == "iron_helmet", p.equip
    g.gear_is_cold = lambda pl: True
    g.do_action(p, "equipset", {"mode": "best"})
    assert p.equip["head"] == "leather_cap", p.equip

    # ---- 4. nothing is created or lost, junk modes are ignored
    total = sum(p.inv.values()) + sum(1 for v in p.equip.values() if v)
    g.do_action(p, "equipset", {"mode": "nonsense"})
    g.do_action(p, "equipset", {"mode": "strong"})
    assert sum(p.inv.values()) + sum(1 for v in p.equip.values() if v) == total == 7

    # ---- 5. a cave counts as cold
    del g.gear_is_cold
    p.layer = "cave"
    assert g.gear_is_cold(p)

    g.close()
    print("equip checks passed: best / strongest / warmest pick the right gear and never lose any")


if __name__ == "__main__":
    main_test()
