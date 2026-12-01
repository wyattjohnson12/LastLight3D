"""
scrap.py - taking things apart for some of their materials back. Mixed into the game window.

  * Backpack: right-click an item (or hover it and press DELETE), or turn on SCRAP mode with the button and
    click it (that's how a controller does it). Then do it again within a few seconds to confirm.
  * Buildings: hold the Repair Hammer and use it (right-click / LT) on a wall, gate, lantern, hut...
    then use it again to confirm.
  * Pets: the Release button in the Pets menu (pets.py), pressed twice.

How much comes back: up to SCRAP_RETURN (75%) of each recipe material, rounded down, times how much health
(or, later, durability) is left. At least 1 of the recipe's main material always comes back.
Food, raw materials and things with no recipe can't be scrapped. The host decides everything.
"""
import math

from settings import *

NOT_SCRAPPABLE_KINDS = ("food", "material", "seed")


def scrap_return(cost, hp_fraction=1.0):
    """What scrapping a thing with this recipe cost gives back, at this much health left (0..1).
    Pure, so it's easy to test - and Batch 4 durability just passes its own fraction in."""
    if not cost:
        return {}
    f = max(0.0, min(1.0, float(hp_fraction)))
    out = {k: math.floor(v * SCRAP_RETURN * f + 1e-9) for k, v in cost.items()}
    main = max(cost, key=lambda k: cost[k])           # the recipe's main material (the one it uses most of)
    out[main] = max(1, out[main])
    return {k: v for k, v in out.items() if v > 0}


def recipe_for(item):
    """The first recipe that makes this item (biome add-ons included), or None."""
    return next((r for r in RECIPES if r["item"] == item), None)


def scrappable(item):
    """(recipe, None) if this item can be scrapped, else (None, reason)."""
    info = ITEMS.get(item)
    if info is None:
        return None, "That can't be scrapped."
    if info["kind"] in NOT_SCRAPPABLE_KINDS:
        return None, f"{info['name']} can't be scrapped (only crafted things can)."
    rec = recipe_for(item)
    if rec is None:
        return None, f"{info['name']} has no recipe, so there's nothing to take apart."
    return rec, None


def cost_text(got):
    return ", ".join(f"{v} {ITEMS[k]['name'].lower()}" for k, v in got.items()) or "nothing"


class Scrap:
    # ------------------------------------------------------------------ durability hook (Batch 4)
    def item_condition(self, p, item):
        """How worn an item in the backpack is, 0..1 (durability.py: the top one of the stack)."""
        import durability
        return durability.fraction(p, item)

    # ------------------------------------------------------------------ host
    def scrap_item(self, p, item):
        rec, why = scrappable(item)
        if rec is None:
            self.say(why, 2.5, to=p)
            return False
        n = rec["n"]                               # arrows come 6 to a craft: they're scrapped 6 at a time
        if p.inv.get(item, 0) < n:
            self.say(f"You need {n} {ITEMS[item]['name']} to scrap them (they're made {n} at a time).", 2.5, to=p)
            return False
        got = scrap_return(rec["cost"], self.item_condition(p, item))
        self.take(p, item, n)
        for k, v in got.items():
            self.give(p, k, v)
        self.glog("scrapped", who=p.name, item=item, n=n, got=got)
        self.play("craft", 0.25, to=p)
        many = f" x{n}" if n > 1 else ""
        self.say(f"Scrapped {ITEMS[item]['name']}{many}: got {cost_text(got)}.", 3, to=p)
        return True

    def scrap_building(self, p, sid):
        s = self.structs.get(sid)
        if s is None or s.layer != p.layer:
            return False
        if math.hypot(s.center_x - p.pos[0], s.center_y - p.pos[1]) > SCRAP_REACH:
            self.say("Get closer to scrap that.", 1.5, to=p)
            return False
        rec = recipe_for(s.kind)
        name = ITEMS[s.kind]["name"]
        if rec is None:
            self.say(f"The {name} can't be scrapped.", 2, to=p)
            return False
        got = scrap_return(rec["cost"], max(0.0, s.hp) / s.max_hp)
        x, y, layer = s.center_x, s.center_y, s.layer
        self.remove_structure(s)
        for k, v in got.items():
            self.give(p, k, v)
        self.glog("scrapped", who=p.name, item=s.kind, n=1, got=got, building=True)
        self.fx_layer = layer
        self.burst(x, y, (200, 170, 120), 16, 120, layer=layer)
        self.play("place", 0.3, at=(x, y), layer=layer)
        self.say(f"Scrapped the {name}: got {cost_text(got)}.", 3, to=p)
        return True

    # ------------------------------------------------------------------ client side: press twice to confirm
    def scrap_armed(self, what):
        """True if `what` was armed a moment ago (the second press confirms)."""
        arm = getattr(self, "_scrap_arm", None)
        return bool(arm) and arm[0] == what and self.flame_t < arm[1]

    def arm_scrap(self, what):
        self._scrap_arm = (what, self.flame_t + SCRAP_CONFIRM_T)

    def disarm_scrap(self):
        self._scrap_arm = None

    def ask_scrap_item(self, item):
        """Backpack: first press says what you'd get, the second (on the same item) scraps it."""
        me = self.me
        rec, why = scrappable(item)
        if rec is None:
            self.say(why, 2.5, to=me)
            self.disarm_scrap()
            return
        if self.scrap_armed(("item", item)):
            self.disarm_scrap()
            self.action("scrap", item=item)
            return
        got = scrap_return(rec["cost"], self.item_condition(me, item))
        many = f" x{rec['n']}" if rec["n"] > 1 else ""
        again = "Press A on it again" if self.use_pad else "Do it again"
        self.arm_scrap(("item", item))
        self.say(f"Scrap {ITEMS[item]['name']}{many} for {cost_text(got)}?  {again} to confirm.",
                 SCRAP_CONFIRM_T, to=me)

    def scrap_target(self, p):
        """The building in front of you that the hammer would take apart (the closest)."""
        px, py = p.pos
        fx, fy = math.cos(p.face), math.sin(p.face)
        found = []
        for s in self.structs.values():
            if s.layer != p.layer:
                continue
            dx, dy = s.center_x - px, s.center_y - py
            d = math.hypot(dx, dy)
            if d > SCRAP_REACH or (d > 24 and (dx * fx + dy * fy) / d < 0.3):
                continue
            found.append((d, s.sid, s))
        return min(found)[2] if found else None

    def ask_scrap_building(self):
        """Repair Hammer + use (right-click / LT): first press asks, second press on the same building scraps."""
        me = self.me
        s = self.scrap_target(me)
        if s is None:
            self.say("Aim the hammer at one of your buildings to scrap it (use it twice).", 2, to=me)
            self.disarm_scrap()
            return
        if self.scrap_armed(("build", s.sid)):
            self.disarm_scrap()
            self.action("scrapb", sid=s.sid)
            return
        rec = recipe_for(s.kind)
        if rec is None:
            self.say(f"The {ITEMS[s.kind]['name']} can't be scrapped.", 2, to=me)
            return
        got = scrap_return(rec["cost"], max(0.0, s.hp) / s.max_hp)
        again = "LT" if self.use_pad else "right-click"
        self.arm_scrap(("build", s.sid))
        self.say(f"Scrap this {ITEMS[s.kind]['name']} for {cost_text(got)}?  {again} again to confirm.",
                 SCRAP_CONFIRM_T, to=me)
