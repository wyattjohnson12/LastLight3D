"""
quickeat.py - which food or drink quick eat (Q / gamepad B) should use.

Looks at everything in the backpack, not just the hotbar, and picks the one item that best fills
what's missing (hunger, thirst, health, energy) with the least waste. At 90 thirst and 80 hunger
that's a berry, not cooked meat; at half on everything it's an all-rounder like Honey Salve, and
pressing again tops off with something small. If nothing would really help, it picks nothing.

pick() is pure (no game objects), so test_quickeat.py can check it directly.
"""

STATS = ("hunger", "thirst", "health", "energy")
WASTE_COST = 1.0        # each point that would go past full counts this much against an item
HURT_COST = 2.0         # each point an item takes away (raw meat's health) counts double


def urgency(stat, missing, stat_max):
    """How much one point of this stat is worth right now: more the emptier it is. Health counts extra."""
    w = 0.5 + missing / stat_max
    return w * 1.5 if stat == "health" else w


def score(item_info, stats, stat_max):
    """How good eating this item would be now. Above 0 means it helps more than it wastes."""
    s = 0.0
    for stat in STATS:
        gain = item_info.get(stat, 0)
        if not gain:
            continue
        missing = max(0.0, stat_max - stats.get(stat, stat_max))
        if gain < 0:
            s -= HURT_COST * -gain
            continue
        used = min(gain, missing)
        s += urgency(stat, missing, stat_max) * used - WASTE_COST * (gain - used)
    return s


def pick(stats, inv, items, stat_max=100):
    """The item quick eat should use, or None. stats: {"hunger": .., "thirst": .., "health": .., "energy": ..}."""
    best, best_score = None, 0.0
    for item, n in inv.items():
        info = items.get(item)
        if n <= 0 or not info or info.get("kind") != "food":
            continue
        sc = score(info, stats, stat_max)
        # a tie goes to the smaller item, so the big ones are kept for when they're needed
        size = sum(max(0, info.get(st, 0)) for st in STATS)
        if sc > best_score + 1e-9 or (best and abs(sc - best_score) <= 1e-9 and size < best_size):
            best, best_score, best_size = item, sc, size
    return best
