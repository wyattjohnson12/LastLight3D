"""Last Light - how the backpack grid is sorted and filtered.

Each player keeps their own order of items (p.inv_order, a list of item ids). It only ever grows:
new items go on the end, and an item you run out of keeps its place for when you get it back.
The tabs above the grid just filter that order by kind. Pure functions, so they're easy to test.
"""
from settings import ITEMS

# (tab label, full name for the tooltip, item kinds in it). "All" shows everything.
TABS = [
    ("All", "Everything", None),
    ("Gear", "Weapons & tools", {"weapon", "tool", "throw"}),
    ("Wear", "Armor & clothes", {"armor", "petarmor"}),
    ("Food", "Food & healing", {"food"}),
    ("Mats", "Materials & seeds", {"material", "seed"}),
    ("Build", "Building & defenses", {"build", "crop"}),
]


def in_tab(item, tab):
    kinds = TABS[tab][2]
    return kinds is None or ITEMS.get(item, {}).get("kind") in kinds


def sync(order, inv):
    """Keep `order` up to date in place: forget unknown items, add new ones at the end. Returns it."""
    known = list(ITEMS)
    order[:] = [i for i in dict.fromkeys(order) if i in ITEMS]
    have = set(order)
    order.extend(sorted((i for i in inv if i in ITEMS and i not in have), key=known.index))
    return order


def ordered(order, inv, tab=0):
    """The items you have (count > 0) in your own order, filtered by tab: [(item, count), ...]."""
    sync(order, inv)
    return [(i, inv[i]) for i in order if inv.get(i, 0) > 0 and in_tab(i, tab)]


def swap(order, a, b):
    """Swap two items' places. If b is None, `a` moves to the very end."""
    if a not in order or a == b:
        return
    if b is None:
        order.remove(a)
        order.append(a)
    elif b in order:
        i, j = order.index(a), order.index(b)
        order[i], order[j] = order[j], order[i]


def load(saved):
    """An order from a save file (older saves have none: start from the usual item order)."""
    return [i for i in (saved or []) if i in ITEMS]
