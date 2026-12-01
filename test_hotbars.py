"""
test_hotbars.py - checks for several hotbars per player (hotbars.py).

    python3 test_hotbars.py

Opens (and closes) a small game window, like the game itself does.
"""
import json
import random

import hotbars
import main
from settings import HOTBAR_SLOTS


def fresh(g):
    random.seed(3)
    g.net = None
    g.start()
    g.state, g.intro = "playing", None
    return g


def hb(g, p, **kw):
    g.do_action(p, "hb", kw)


def names(p):
    return [b["name"] for b in p.hotbars]


def main_test():
    g = fresh(main.LastLight())
    p = g.me

    # ---- 1. three bars to start; Custom is in use and is the classic hotbar
    assert names(p) == ["Consumables", "Weapons", "Custom"], names(p)
    assert p.hb_active == 2 and p.hotbar is p.hotbars[2]["slots"]
    assert all(len(b["slots"]) == HOTBAR_SLOTS for b in p.hotbars)

    # ---- 2. Consumables / Weapons fill themselves; running out clears every bar
    g.give(p, "berries", 3)
    g.give(p, "iron_sword")
    assert "berries" in p.hotbars[0]["slots"] and "iron_sword" in p.hotbars[1]["slots"]
    assert "iron_sword" not in p.hotbars[0]["slots"] and "berries" not in p.hotbars[1]["slots"]
    g.take(p, "berries", p.inv["berries"])
    assert all("berries" not in b["slots"] for b in p.hotbars)

    # ---- 3. cycle goes round; switched-off bars are skipped; the last one on stays on
    hb(g, p, op="cycle")
    assert p.hb_active == 0 and p.hotbar is p.hotbars[0]["slots"]
    hb(g, p, op="toggle", i=1)
    assert not p.hotbars[1]["on"]
    hb(g, p, op="cycle")
    assert p.hb_active == 2, "Weapons is off, so it's skipped"
    hb(g, p, op="toggle", i=0)
    hb(g, p, op="toggle", i=2)
    assert p.hotbars[2]["on"], "the last bar that's on can't be switched off"
    assert p.hb_active == 2
    hb(g, p, op="pick", i=1)
    assert p.hb_active == 2, "can't pick a bar that's off"
    hb(g, p, op="toggle", i=0)
    hb(g, p, op="toggle", i=1)

    # ---- 4. new bars are Custom 1, 2...; rename; delete only your own
    hb(g, p, op="new")
    hb(g, p, op="new")
    assert names(p)[3:] == ["Custom 1", "Custom 2"], names(p)
    hb(g, p, op="rename", i=3, name="Brood Mother!!")
    assert p.hotbars[3]["name"] == "Brood Mother", p.hotbars[3]["name"]
    hb(g, p, op="rename", i=3, name="   ")
    assert p.hotbars[3]["name"] == "Brood Mother", "an empty name is ignored"
    hb(g, p, op="pick", i=4)
    g.assign_hotbar(p, "iron_sword", 5)
    assert p.hotbars[4]["slots"][5] == "iron_sword"
    hb(g, p, op="delete", i=0)
    assert len(p.hotbars) == 5, "the starting bars can't be deleted"
    hb(g, p, op="delete", i=3)
    assert names(p)[3:] == ["Custom 2"] and p.hb_active == 3 and p.hotbar[5] == "iron_sword"
    hb(g, p, op="new")
    assert names(p)[-1] == "Custom 1", "the name is free again"
    hb(g, p, op="delete", i=3)                     # deleting the one in use moves you along
    assert 0 <= p.hb_active < len(p.hotbars) and p.hotbars[p.hb_active]["on"]
    hb(g, p, op="pick", i=99)
    hb(g, p, op="toggle", i=-5)
    hb(g, p, op="delete", i="x")                   # junk is ignored

    # ---- 5. the wheel: up = first bar on, then clockwise
    bars = hotbars.defaults()
    assert hotbars.wheel_pick(bars, 0, 1, 2) == 0
    assert hotbars.wheel_pick(bars, 0.9, -0.5, 2) == 1
    assert hotbars.wheel_pick(bars, -0.9, -0.5, 0) == 2
    assert hotbars.wheel_pick(bars, 0.1, 0.1, 1) == 1, "stick in the middle keeps the current one"

    # ---- 6. save round trip
    hb(g, p, op="new")
    hb(g, p, op="rename", i=len(p.hotbars) - 1, name="Mining")
    hb(g, p, op="toggle", i=0)
    hb(g, p, op="pick", i=1)
    want = (hotbars.pack(p.hotbars), p.hb_active)
    rec = json.loads(json.dumps(g.player_record(p)))
    p.hotbars, p.hb_active = hotbars.defaults(), 2
    g.away = {g.rec_key(p): rec}
    g.restore_player(p)
    assert (hotbars.pack(p.hotbars), p.hb_active) == want, (hotbars.pack(p.hotbars), p.hb_active)

    # ---- 7. an older save (one hotbar): it becomes Custom, the other two fill from the backpack
    old = dict(rec)
    old.pop("hotbars")
    old.pop("hb_active")
    old["hotbar"] = ["torch", None, "iron_sword"]
    old["inv"] = {"torch": 1, "iron_sword": 1, "berries": 4, "wood": 9}
    g.away = {g.rec_key(p): old}
    g.restore_player(p)
    assert names(p) == ["Consumables", "Weapons", "Custom"] and p.hb_active == 2
    assert p.hotbar[:3] == ["torch", None, "iron_sword"]
    assert "berries" in p.hotbars[0]["slots"] and "iron_sword" in p.hotbars[1]["slots"]
    assert "wood" not in p.hotbars[0]["slots"] + p.hotbars[1]["slots"]

    # ---- 8. dying empties every bar but keeps them; co-op data reads back the same
    hb(g, p, op="new")
    g.down_player(p)
    assert len(p.hotbars) == 4 and all(s is None for b in p.hotbars for s in b["slots"])
    assert hotbars.pack(hotbars.unpack(hotbars.pack(p.hotbars))) == hotbars.pack(p.hotbars)
    assert hotbars.pack(hotbars.unpack([["x"], "junk", None])) == hotbars.pack(hotbars.defaults())

    g.close()
    print("test_hotbars: all checks passed")


if __name__ == "__main__":
    main_test()
