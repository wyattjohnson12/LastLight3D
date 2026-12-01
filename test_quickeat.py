"""
test_quickeat.py - quick eat picks the food that fits best (quickeat.py).

    python3 test_quickeat.py

Uses the real item list (with the biome foods), checks the user's examples, and then runs the
real quick_use() on a game player to be sure it eats from the whole backpack.
"""
import main
from settings import ITEMS, STAT_MAX
import quickeat


def stats(h, t, hp, e):
    return {"hunger": h, "thirst": t, "health": hp, "energy": e}


BAG = {"berries": 20, "cooked_meat": 5, "honey_salve": 3, "water": 4, "medkit": 1, "bandage": 3, "meat": 6}

# 1. nearly full: a little hungry and a little thirsty -> a berry, not meat
got = quickeat.pick(stats(80, 90, 100, 100), BAG, ITEMS, STAT_MAX)
assert got == "berries", got
print("1. 90 water / 80 food -> berries")

# 2. half on everything -> the all-rounder (Honey Salve here), then a second press keeps helping
s = stats(50, 50, 50, 50)
got = quickeat.pick(s, BAG, ITEMS, STAT_MAX)
assert got == "honey_salve", got
for k in quickeat.STATS:
    s[k] = min(STAT_MAX, s[k] + ITEMS[got].get(k, 0))
second = quickeat.pick(s, BAG, ITEMS, STAT_MAX)
assert second in ("cooked_meat", "water", "berries"), second
print(f"2. half on everything -> honey_salve, then {second}")

# 3. full -> nothing
assert quickeat.pick(stats(100, 100, 100, 100), BAG, ITEMS, STAT_MAX) is None
assert quickeat.pick(stats(97, 98, 100, 100), BAG, ITEMS, STAT_MAX) is None, "a few points short isn't worth a berry"
print("3. full -> nothing")

# 4. don't burn a medkit on a scratch, but do use it when nearly dead
assert quickeat.pick(stats(100, 100, 75, 100), BAG, ITEMS, STAT_MAX) != "medkit"
assert quickeat.pick(stats(100, 100, 15, 100), BAG, ITEMS, STAT_MAX) == "medkit"
print("4. medkit only when badly hurt")

# 5. raw meat is never chosen over cooked food; thirsty -> water
assert quickeat.pick(stats(40, 100, 100, 100), BAG, ITEMS, STAT_MAX) != "meat"
assert quickeat.pick(stats(100, 50, 100, 100), BAG, ITEMS, STAT_MAX) == "water"
print("5. no raw meat when cooked food is there; thirsty -> water")

# 6. the real game: quick_use eats from the backpack, even if it isn't on the hotbar
g = main.LastLight()
g.net = None
g.start()
g.state, g.intro = "playing", None
p = g.me
p.inv = {"berries": 3}
p.hunger, p.thirst, p.health, p.energy = 80, 90, 100, 100
g.quick_use(p)
assert p.inv.get("berries", 0) == 2 and p.hunger > 80, (p.inv, p.hunger)
before = dict(p.inv)
p.hunger = p.thirst = p.health = p.energy = STAT_MAX
g.quick_use(p)
assert p.inv == before, "nothing eaten when full"
print("6. quick_use in the game eats a berry, and nothing when full")
print("ALL QUICK EAT TESTS PASSED")
