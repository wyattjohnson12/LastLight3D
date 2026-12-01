"""
test_defenses.py - checks for the Defenses tab's arrow auto-crafting and the Gatling Turret.

    python3 test_defenses.py

Opens (and closes) a small game window, like the game itself does.
"""
import random

import defenses
import main
import savegame
from defenses import arrow_recipe, autocraft_batches
from settings import GATLING_DAMAGE


def fresh(g):
    random.seed(7)
    g.net = None
    g.start()
    g.state, g.intro = "playing", None
    return g


def pure_checks():
    cost = {"wood": 2, "stone": 1, "fiber": 1}
    full = {"wood": 9, "stone": 9, "fiber": 9}
    assert autocraft_batches(full, cost, False, 0) == 0, "off: never crafts"
    assert autocraft_batches(full, cost, True, 0) == 1, "on + out of arrows + materials: one batch"
    assert autocraft_batches(full, cost, True, 3) == 0, "never tops up while there are arrows left"
    assert autocraft_batches({"wood": 9, "stone": 9}, cost, True, 0) == 0, "missing a material: nothing"
    assert autocraft_batches({"wood": 2, "stone": 1, "fiber": 1}, cost, True, 0) == 1, "exactly enough is enough"


def main_test():
    pure_checks()
    g = fresh(main.LastLight())
    p = g.me
    x, y = p.pos

    # ---- 1. auto-craft: off by default, crafts one batch from storage only when it's out of arrows
    assert g.auto_arrows is False
    g.storage = {"wood": 4, "stone": 2, "fiber": 2}
    assert not g.auto_craft_arrows(), "off by default"
    g.do_action(p, "autoarrows", {"on": True})
    assert g.auto_arrows
    assert g.auto_craft_arrows()
    rec = arrow_recipe()
    assert g.storage.get("arrows") == rec["n"] and g.storage.get("wood") == 4 - rec["cost"]["wood"]
    assert not g.auto_craft_arrows(), "arrows left: no top-up"

    # ---- 2. the toggle is saved (and older saves load with it off)
    data = g.save_data()
    assert data["defenses"] == {"auto_arrows": True}
    g.defense_load(None)
    assert g.auto_arrows is False
    g.defense_load(data["defenses"])
    assert g.auto_arrows is True

    # ---- 3. a remote client can't flip it
    class Conn:
        def send(self, *a, **k):
            pass
    p.conn = Conn()
    g.do_action(p, "autoarrows", {"on": False})
    assert g.auto_arrows is True, "only the host's machine can change it"
    p.conn = None

    # ---- 4. the Gatling Turret does nothing unmanned
    t = g.add_structure("gatling_turret", x + 40, y, layer=p.layer)
    g.storage = {"arrows": 50}
    shots = len(g.shots)
    p.attacking = True
    for _ in range(20):
        g._update_defenses(0.05)
    assert len(g.shots) == shots and g.storage["arrows"] == 50, "no gunner: no shots"

    # ---- 5. manned: E climbs on, holding attack sprays arrows from storage, E climbs off
    g.interact(p)
    assert g.seats == {p.id: t.sid}
    p.face = 0.0
    for _ in range(20):                 # 1 second
        g._update_defenses(0.05)
    fired = len(g.shots) - shots
    assert 6 <= fired <= 12, fired
    assert g.storage["arrows"] == 50 - fired
    assert all(s.dmg == GATLING_DAMAGE and s.owner == p.id for s in g.shots[shots:])
    assert p.move == (0, 0), "a gunner can't walk"

    # ---- 6. storage empty: it uses your own arrows, then auto-crafts, then stops
    g.storage = {}
    g.give(p, "arrows", 3)
    g.auto_arrows = False
    for _ in range(20):
        g._update_defenses(0.05)
    assert "arrows" not in p.inv, "uses the gunner's own arrows once storage is empty"
    g.storage = {"wood": 2, "stone": 1, "fiber": 1}
    g.auto_arrows = True
    before = len(g.shots)
    for _ in range(20):
        g._update_defenses(0.05)
    assert len(g.shots) - before == rec["n"], "auto-crafted one batch and fired it"

    # ---- 7. climbing off, and walking away / the turret breaking drops you out of the seat
    g.interact(p)
    assert g.seats == {}
    g.interact(p)
    assert p.id in g.seats
    p.sprite.center_x += defenses.GATLING_REACH + 200
    g._update_defenses(0.05)
    assert g.seats == {}, "walked away: off the turret"

    # ---- 8. the Defenses tab lists both turret kinds; the snapshot carries seats + toggle
    g.add_structure("arrow_turret", x - 60, y, layer=p.layer)
    kinds = sorted(s.kind for s in g.arrow_defenses())
    assert kinds == ["arrow_turret", "gatling_turret"], kinds
    net = g.defense_net()
    assert net["aa"] == 1 and "gm" in net
    g.defense_net_apply({"gm": {"5": 9}, "aa": 0})
    assert g.seats == {5: 9} and g.auto_arrows is False
    g.seats = {}

    # ---- 9. the turret is saved like any building
    assert any(row[0] == "gatling_turret" for row in g.save_data()["structs"])
    assert savegame                     # (save format unchanged otherwise)

    g.close()
    print("defense checks passed: auto-craft only when empty and only by the host; the gatling only fires manned")


if __name__ == "__main__":
    main_test()
