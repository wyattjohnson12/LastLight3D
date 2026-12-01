"""
durability.py - weapons, tools, armor and clothes wear out; an Anvil repairs them. Mixed into the game window.

How wear is kept (so backpack stacks stay plain counts):
  p.wear[item]     points left on the TOP unit of that stack in the backpack (missing = full). It's the one
                   you swing; when it breaks, one is taken away and the next one starts full.
  p.wear["@head"]  points left on what's worn in that slot ("@body", "@cloak" too).
Only the host (or a solo game) changes wear; online clients get it in their snapshot ("wr").

Weapons and tools wear 1 point per swing that hits something and per arrow shot; armor wears 1 point per
ARMOR_WEAR_DAMAGE damage taken. Both are scaled by the difficulty (DIFFICULTY_EFFECTS "wear"), which also
scales how hard enemies hit ("enemy").

Repairing (near an Anvil, backpack open): cost = ceil(recipe amount x part worn away x REPAIR_COST) of each
material in the item's recipe (gear used as an ingredient isn't charged), so boss gear needs boss drops.

Other code can ask `durability.fraction(p, item)` (0..1, the top unit; `slot=` for worn gear) - the scrap
feature uses it.
"""
import math

from settings import *

GEAR_KINDS = ("weapon", "tool", "armor")
_max_cache = {}


# ------------------------------------------------------------------ pure helpers (no game needed)
def effects(game):
    """This game's difficulty row from DIFFICULTY_EFFECTS (Custom and unknown names use Default's)."""
    diff = getattr(game, "difficulty", None)
    name = diff[0] if diff else DEFAULT_DIFFICULTY
    return DIFFICULTY_EFFECTS.get(name, DIFFICULTY_EFFECTS[DEFAULT_DIFFICULTY])


def wears(item):
    """Does this item have durability? (weapons, tools, armor and clothes)"""
    return bool(item) and ITEMS.get(item, {}).get("kind") in GEAR_KINDS


def recipe_of(item):
    return next((r for r in RECIPES if r["item"] == item), None)


def max_points(item):
    """Full durability of one `item`, from DURABILITY or the best material in its recipe."""
    if not wears(item):
        return 0
    if item in DURABILITY:
        return DURABILITY[item]
    if item in _max_cache:
        return _max_cache[item]
    _max_cache[item] = DURABILITY_BASE          # (guards against recipes that loop)
    best = DURABILITY_BASE
    rec = recipe_of(item)
    for mat in (rec["cost"] if rec else ()):
        best = max(best, DURABILITY_BY_MATERIAL.get(mat, 0), max_points(mat) if wears(mat) else 0)
    _max_cache[item] = best
    return best


def repair_cost(item, frac):
    """What fixing one `item` at `frac` (0..1 left) back to full costs: {material: n}. None = can't be repaired."""
    rec = recipe_of(item)
    if rec is None or frac >= 1:
        return None
    missing = 1.0 - max(0.0, frac)
    cost = {}
    for mat, n in rec["cost"].items():
        if wears(mat):                           # e.g. the Ember Blade inside a Starforged Blade
            continue
        cost[mat] = max(1, math.ceil(n * missing * REPAIR_COST))
    return cost


def key_of(item=None, slot=None):
    return "@" + slot if slot else item


def points(p, item=None, slot=None):
    """Points left on p's top `item` (or what's worn in `slot`)."""
    if slot:
        item = p.equip.get(slot)
    if not wears(item):
        return 0
    full = max_points(item)
    return max(0.0, min(full, float(getattr(p, "wear", {}).get(key_of(item, slot), full))))


def fraction(p, item=None, slot=None):
    """0..1: how much is left of p's top `item` (or the piece worn in `slot`). 1 for things that don't wear."""
    if slot:
        item = p.equip.get(slot)
    if not wears(item):
        return 1.0
    return points(p, item, slot) / max_points(item)


def clean(wear):
    """A wear dict read from a save / snapshot: only real gear keys and numbers."""
    out = {}
    for k, v in (wear or {}).items():
        it = k[1:] if k.startswith("@") else k
        if (k.startswith("@") and it in ARMOR_SLOTS) or wears(it):
            try:
                out[k] = float(v)
            except (TypeError, ValueError):
                pass
    return out


# ------------------------------------------------------------------ the game side (host / solo)
class Durability:
    def wear_tool(self, p, item, uses=1.0):
        """p's held `item` was used (a hit, a harvest, a shot)."""
        if self.net == "client" or not wears(item) or p.inv.get(item, 0) <= 0:
            return
        self._wear(p, item, None, uses)

    def wear_armor(self, p, dmg):
        """p took `dmg`: every worn piece wears a little."""
        if self.net == "client" or dmg <= 0:
            return
        for slot in ARMOR_SLOTS:
            if p.equip.get(slot):
                self._wear(p, p.equip[slot], slot, dmg / ARMOR_WEAR_DAMAGE)

    def _wear(self, p, item, slot, uses):
        if not hasattr(p, "wear"):
            p.wear = {}
        k = key_of(item, slot)
        left = points(p, item, slot) - uses * effects(self)["wear"]
        if left > 0:
            p.wear[k] = round(left, 2)
            return
        p.wear.pop(k, None)                      # it broke - the next one starts full
        name = ITEMS[item]["name"]
        if slot:
            p.equip[slot] = None
        else:
            self.take(p, item)
        more = "" if slot or p.inv.get(item, 0) <= 0 else f"  ({p.inv[item]} left)"
        self.say(f"Your {name} broke!{more}  Repair worn gear at an Anvil.", 3, to=p)
        self.play("error", 0.4, to=p)
        self.burst(p.sprite.center_x, p.sprite.center_y, (200, 200, 210), 12, 120, layer=p.layer)
        if hasattr(self, "glog"):
            self.glog("broke", who=p.name, item=item)

    def put_on(self, p, slot, item):
        """Wear the top `item` from p's backpack in `slot` (its wear goes with it); what was there goes back
        in the backpack with its wear. False if p hasn't got one."""
        left = p.wear.get(item)
        if not self.take(p, item):
            return False
        p.wear.pop(item, None)                  # (the next one in the stack is a fresh one)
        old = p.equip.get(slot)
        if old:
            self.take_off(p, slot)
        p.equip[slot] = item
        if left is None:
            p.wear.pop("@" + slot, None)
        else:
            p.wear["@" + slot] = left
        return True

    def take_off(self, p, slot):
        """What's worn in `slot` goes back in the backpack, keeping its wear (with a partly worn one already on
        top of that stack, the more worn of the two stays on top)."""
        item = p.equip.get(slot)
        if not item:
            return
        had = p.inv.get(item, 0)
        left = p.wear.pop("@" + slot, None)
        p.equip[slot] = None
        self.give(p, item)
        if left is not None:
            p.wear[item] = left if had <= 0 or item not in p.wear else min(p.wear[item], left)

    def near_anvil(self, p):
        return self.station_ok(p, "anvil")

    def repair_gear(self, p, item=None, slot=None):
        """Fix p's top `item` (or the piece in `slot`) at an Anvil, paying from the backpack, then team storage."""
        if slot:
            item = p.equip.get(slot)
        if not wears(item) or (not slot and p.inv.get(item, 0) <= 0):
            return False
        if not self.near_anvil(p):
            self.say("Stand next to an Anvil to repair gear.", 2, to=p)
            self.play("error", 0.2, to=p)
            return False
        frac = fraction(p, item, slot)
        cost = repair_cost(item, frac)
        if frac >= 1:
            self.say(f"{ITEMS[item]['name']} is already in perfect shape.", 2, to=p)
            return False
        if cost is None:
            self.say(f"{ITEMS[item]['name']} can't be repaired.", 2, to=p)
            self.play("error", 0.2, to=p)
            return False
        use_store = self.near_storage(p, 220)
        if any(self.have(p, k, use_store) < v for k, v in cost.items()):
            need = ", ".join(f"{v} {ITEMS[k]['name'].lower()}" for k, v in cost.items())
            self.say(f"Repairing it needs {need}.", 2.5, to=p)
            self.play("error", 0.2, to=p)
            return False
        for k, v in cost.items():
            from_inv = min(v, p.inv.get(k, 0))
            if from_inv:
                self.take(p, k, from_inv)
            if v - from_inv:
                self.store_take(k, v - from_inv)
        p.wear.pop(key_of(item, slot), None)
        self.play("craft", 0.35, to=p)
        self.say(f"Repaired your {ITEMS[item]['name']}!", 2, to=p)
        if hasattr(self, "glog"):
            self.glog("repair", who=p.name, item=item, cost=cost)
        return True
