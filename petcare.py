"""
petcare.py - pets that grow with you: levels, stat points, and orders you can tune for each pet.

  * LEVELS. Wild animals come at level 1 - 15 (higher is rarer). A tamed pet keeps its level and gets a stat point
    for every level above 1, so a level 12 boar is worth tracking down. Pets then earn XP by working, delivering,
    fighting and hunting, and get a point each level (up to PET_MAX_LEVEL).
  * STAT POINTS (the pet's page in the Pets menu): Health, Speed, Carry (a bigger load per trip) and Skill
    (works faster, bites harder). Each stat has a cap so no pet turns silly.
  * GATHER: what a working pet goes for. Boars: Wood & Stone / Wood / Stone / Ore. Rabbits: Everything /
    Berries / Fiber / Plants. Tougher things need a more experienced pet: anything you'd need a pickaxe for
    at level PICK_LEVEL, an iron pickaxe at IRON_PICK_LEVEL.
  * RANGE: how far from its work spot a pet wanders (Close / Medium / Far).
  * STANCE (pets that bite): Defend (default - fights zombies near you or the base), Attack (fights from
    further, holds its ground even on STAY, and working wolves go HUNTING: they bring meat, hide and fur home)
    or Peaceful (never fights).
  * LOAD: see what a pet is carrying, and take it off its back when it's next to you.

Only the host / solo game runs any of this; clients get it in the snapshot to draw the menu. Saved with the pet.
"""
import math
import random

import arcade

import art_extra
import wildfriends
from settings import ANIMALS, BEE_CARRY, ITEMS, NODES, PET_CARRY, PET_DROP_NAMES, PET_DROPS

PET_MAX_LEVEL = 40
WILD_LEVELS = range(1, 16)            # a wild animal's level; each step up is a bit rarer
PICK_LEVEL = 5                        # gathers what needs a pickaxe from this level (ore, boulders, ice)
IRON_PICK_LEVEL = 15                  # ... and what needs an iron pickaxe (crystal, obsidian, starstone)

# stat: (name, per point, cap, what one point does)
STATS = {
    "hp":    ("Health", 0.15, 40, "+15% health"),
    "speed": ("Speed",  0.06, 15, "+6% speed"),
    "carry": ("Carry",  10,   40, "+10 load (bees +3, turtles +20)"),
    "skill": ("Skill",  0.12, 25, "+12% work speed, +15% bite"),
}
STAT_ORDER = ["hp", "speed", "carry", "skill"]

RANGES = {"near": (350, "Close"), "medium": (700, "Medium"), "far": (1400, "Far")}
RANGE_ORDER = ["near", "medium", "far"]
STANCES = {"defensive": "Defend", "aggressive": "Attack", "passive": "Peaceful"}
STANCE_ORDER = ["defensive", "aggressive", "passive"]

# what a pet can gather, by group (node kinds the biome files add slot in by what they give - group_of)
GROUPS = {
    "wood": {"tree", "whitewood", "charred_tree"},
    "stone": {"rock", "boulder", "clay", "ice_rock"},
    "ore": {"iron", "coal", "ash_coal", "ash_iron", "vent", "crystal", "frost_crystal", "obsidian", "starstone"},
    "berries": {"bush"},
    "fiber": {"tall_grass"},
    "plants": {"reeds", "river_reeds", "heather", "glowcap"},
}
NEVER = {"hive", "sealed_shaft"}
FOCUS = {   # job: [(focus, label, groups)]
    "hauler": [("both", "Wood & Stone", ("wood", "stone")), ("wood", "Wood", ("wood",)),
               ("stone", "Stone", ("stone",)), ("ore", "Ore", ("ore",))],
    "miner": [("both", "Ore & Stone", ("ore", "stone")), ("ore", "Ore", ("ore",)), ("stone", "Stone", ("stone",))],
    "forager": [("all", "Everything", ("berries", "fiber", "plants")), ("berries", "Berries", ("berries",)),
                ("fiber", "Fiber", ("fiber",)), ("plants", "Plants", ("plants",))],
}
FOCUS["packer"] = FOCUS["hauler"]     # turtles gather like boars (wildfriends.py)
FOCUS_LEVEL = {"ore": PICK_LEVEL}     # gather choices that unlock later
NEED_LEVEL = {None: 1, "pickaxe": PICK_LEVEL, "iron_pickaxe": IRON_PICK_LEVEL}
MINER_IRON_LEVEL = 10                 # goats mine stone-pickaxe things from level 1, iron-pickaxe ones from 10
JOB_NEED_LEVEL = {"miner": {None: 1, "pickaxe": 1, "iron_pickaxe": MINER_IRON_LEVEL}}
JOB_FOCUS_LEVEL = {"miner": {}}       # a goat can pick any of its gather choices straight away
# seconds per hit and how much each hit gathers, by job (anyone else: 1 every 1.6 s)
HIT_RATE = {"miner": (1.2, 2), "packer": (1.6, 2)}
GATHERERS = ("hauler", "miner", "packer")      # jobs that break nodes like a boar (they balance "both")
HAULS = ("forager", "hauler", "beekeeper", "guard", "scavenger", "miner", "packer")   # carry a load home
RANGED = ("forager", "hauler", "beekeeper", "scavenger", "miner", "packer", "stoker")  # have a work range


# ============================================================================ numbers
def xp_need(level):
    """XP from `level` to the next one."""
    return 25 + 15 * level


def wild_level():
    lv = list(WILD_LEVELS)
    return random.choices(lv, weights=[len(lv) + 1 - i for i in range(1, len(lv) + 1)])[0]


def pts(a, stat):
    return a.stats.get(stat, 0)


def max_hp(a):
    return round(a.info["hp"] * (1 + STATS["hp"][1] * pts(a, "hp")), 1)


def speed_mult(a):
    return 1 + STATS["speed"][1] * pts(a, "speed")


def carry_cap(a):
    if a.info["job"] == "beekeeper":
        return BEE_CARRY + 3 * pts(a, "carry")
    if a.info.get("carry"):                       # turtles: a big base load and +20 a point
        return a.info["carry"] + 20 * pts(a, "carry")
    return PET_CARRY + STATS["carry"][1] * pts(a, "carry")


def focus_level(a, k):
    """The level a gather choice unlocks at for this pet."""
    return JOB_FOCUS_LEVEL.get(a.info["job"], FOCUS_LEVEL).get(k, 1)


def need_level(a, kind):
    """The level this pet must be to gather a node of `kind` (what it'd need a pickaxe for)."""
    table = JOB_NEED_LEVEL.get(a.info["job"], NEED_LEVEL)
    return table.get(NODES.get(kind, {}).get("needs"), 99)


def hit_rate(a, hauler_every, hauler_n):
    """(seconds per hit, amount per hit) for a gathering pet (boars: the HAULER_ settings)."""
    if a.info["job"] == "hauler":
        return hauler_every, hauler_n
    return HIT_RATE.get(a.info["job"], (1.6, 1))


def work_mult(a):
    return 1 + STATS["skill"][1] * pts(a, "skill")


def bite(a):
    return a.info.get("dmg", 0) * (1 + 0.15 * pts(a, "skill"))


def work_range(a):
    return RANGES.get(a.range, RANGES["medium"])[0]


def fights(a):
    return a.info.get("dmg", 0) > 0


def focus_options(a):
    return FOCUS.get(a.info["job"], [])


def focus_of(a):
    opts = focus_options(a)
    if not opts:
        return None
    if a.focus not in [f for f, _, _ in opts]:
        a.focus = opts[0][0]
    return a.focus


def focus_label(a):
    f = focus_of(a)
    return next((lab for k, lab, _ in focus_options(a) if k == f), "")


def group_of(kind):
    if kind in NEVER:
        return None
    for g, kinds in GROUPS.items():
        if kind in kinds:
            return g
    n = NODES.get(kind) or {}
    if n.get("gives") in ("wood", "whitewood"):
        return "wood"
    if n.get("needs"):
        return "ore"
    return None


def wants(a, kind):
    """Would this working pet gather a node of `kind` (its gather choice and its level)?"""
    f = focus_of(a)
    groups = next((g for k, _, g in focus_options(a) if k == f), ())
    if group_of(kind) not in groups:
        return False
    return a.level >= need_level(a, kind)


def next_in(order, cur, step=1):
    i = order.index(cur) if cur in order else 0
    return order[(i + step) % len(order)]


def load_text(a):
    if not a.carry:
        return "nothing"
    return ", ".join(f"{v} {ITEMS[k]['name']}" for k, v in sorted(a.carry.items(), key=lambda kv: -kv[1])
                     if k in ITEMS)


# ============================================================================ the host side
def gain_xp(game, a, n):
    """Experience for something a pet did; a level up brings a stat point."""
    if not a.pet or a.level >= PET_MAX_LEVEL or n <= 0:
        return
    a.xp += n
    while a.level < PET_MAX_LEVEL and a.xp >= xp_need(a.level):
        a.xp -= xp_need(a.level)
        a.level += 1
        a.points += 1
        owner = game.players.get(a.owner)
        game.burst(a.center_x, a.center_y, (255, 230, 120), 16, 110, 3, 0.9, layer="over")
        game.popup(f"LEVEL {a.level}!", a.center_x, a.center_y + 40, (255, 230, 120))
        if owner:
            game.say(f"{game.pet_name(a)} reached level {a.level}!  +1 stat point (Pets menu: P).", 3, to=owner)
            unlocked = [lab for k, lab, _ in focus_options(a) if focus_level(a, k) == a.level > 1]
            if a.info["job"] == "miner":
                if a.level == MINER_IRON_LEVEL:
                    game.say(f"{game.pet_name(a)} can now mine crystal, obsidian and the other hardest rock.", 4,
                             to=owner)
            elif a.level == PICK_LEVEL and a.info["job"] in FOCUS:
                game.say(f"{game.pet_name(a)} can now gather tough things you'd need a pickaxe for"
                         + (f" - try Gather: {unlocked[0]}." if unlocked else "."), 4, to=owner)
            elif a.level == IRON_PICK_LEVEL and a.info["job"] in FOCUS:
                game.say(f"{game.pet_name(a)} can now gather crystal, obsidian and the other hardest things.", 4,
                         to=owner)
    if a.level >= PET_MAX_LEVEL:
        a.xp = 0


def on_tamed(game, a):
    """A freshly tamed pet: a stat point for every level it had in the wild."""
    a.points = max(0, a.level - 1)
    a.xp = 0
    a.stats = {}
    a.max_hp = a.hp = max_hp(a)


def reset(a):
    """Released back into the wild: it keeps its level but forgets its training."""
    a.points, a.xp, a.stats = 0, 0, {}
    a.max_hp = a.hp = max_hp(a)
    a.focus, a.range, a.stance = None, "medium", "defensive"
    a.night, a.guarding = "keep", False


def action(game, p, pet, act, kw):
    """The pet's page in the menu (pets.Pets.pet_action passes these on)."""
    name = game.pet_name(pet)
    if act == "petstat":
        stat = kw.get("stat")
        if stat not in STATS or pet.points <= 0 or pts(pet, stat) >= STATS[stat][2]:
            return
        pet.points -= 1
        pet.stats[stat] = pts(pet, stat) + 1
        if stat == "hp":
            old = pet.max_hp
            pet.max_hp = max_hp(pet)
            pet.hp += pet.max_hp - old
    elif act == "petfocus":
        f = kw.get("focus")
        ok = [k for k, _, _ in focus_options(pet) if pet.level >= focus_level(pet, k)]
        if f in ok:
            pet.focus, pet.goal = f, None
    elif act == "petrange" and kw.get("range") in RANGES:
        pet.range, pet.goal = kw["range"], None
    elif act == "petstance" and kw.get("stance") in STANCES and fights(pet):
        pet.stance = kw["stance"]
    elif act == "petnight" and kw.get("night") in ("keep", "guard"):
        pet.night = kw["night"]             # wildfriends.py: "At night" - keep going / guard the base
        game.say(f"{name} at night: {'guards the base' if pet.night == 'guard' else 'keeps going'}.", 2, to=p)
    elif act == "petunload":
        if not pet.carry:
            return
        if math.dist(pet.position, p.pos) > 260 or p.layer != "over":
            game.say(f"{name} is too far away to hand it over - call it with FOLLOW first.", 2.5, to=p)
            return
        got = load_text(pet)
        for k, v in pet.carry.items():
            game.give(p, k, v)
        pet.carry, pet.goal = {}, None
        game.say(f"{name} gave you {got}.", 2.5, to=p)


def fight(game, a, owner, home, go, sp):
    """Bite zombies (and wild animals going for its owner) as its stance allows: a move, or None for 'no fight'."""
    guarding = getattr(a, "guarding", False)        # wildfriends.py: on night duty at the base
    if not fights(a) or a.stance == "passive" or (a.mode == "stay" and a.stance != "aggressive" and not guarding):
        return None
    guard = a.info["job"] == "guard" or guarding
    if guarding and getattr(a, "guard_at", None):
        centre = a.guard_at
    elif a.mode == "follow" and owner:
        centre = owner.pos
    elif guard and a.mode == "work" and home and a.stance != "aggressive":
        centre = home.position          # the base patrol
    else:
        centre = a.position
    reach = (300 if guard else 130) * (1.5 if a.stance == "aggressive" else 1.0)
    if a.mode == "stay" and not guarding:
        reach = 220                     # holds its ground: only what comes close
    L = game.over
    foes = [z for z in L.zombies if math.dist(z.position, centre) < reach]
    foes += [b for b in L.bosses if math.dist(b.position, centre) < reach and getattr(b, "state", "") != "flee"]
    if owner:
        foes += [w for w in L.animals if not w.pet and w.aggro == owner.id and w.aggro_t > 0
                 and w.info["temper"] == "defend" and math.dist(w.position, centre) < reach]
    if not foes:
        return None
    z = min(foes, key=lambda z: math.dist(z.position, a.position))
    r = getattr(z, "radius", 18)
    if math.dist(z.position, a.position) < r + 26:
        a.heading = math.atan2(z.center_y - a.center_y, z.center_x - a.center_x)
        if a.attack_cd <= 0:
            a.attack_cd = 0.8
            by = game.players.get(a.owner)
            if hasattr(z, "info"):          # a wild animal
                game.hit_animal(z, bite(a), None)
            else:
                game.hit_enemy(z, bite(a), by, 0, 0)
            gain_xp(game, a, 1 + (8 if z.hp <= 0 else 0))
        return 0.0, 0.0, 0.0
    return go(*z.position, 10, sp * 1.2)


def hunt(game, a, ref, reach, go, sp):
    """A working wolf on Attack: chase down game near its work spot and keep the meat, hide and fur."""
    L = game.over
    prey = a.goal if (getattr(a.goal, "info", None) is not None and a.goal in L.animals and not a.goal.pet
                      and a.goal.hp > 0 and math.dist(a.goal.position, ref) < reach * 1.3) else None
    if prey is None:
        cands = [x for x in L.animals if not x.pet and x.kind != "bee" and x is not a
                 and math.dist(x.position, ref) < reach]
        if not cands:
            a.goal = None
            return None
        prey = a.goal = min(cands, key=lambda x: math.dist(x.position, a.position))
    if math.dist(prey.position, a.position) < 40:
        a.heading = math.atan2(prey.center_y - a.center_y, prey.center_x - a.center_x)
        if a.attack_cd <= 0:
            a.attack_cd = 0.8
            dmg = bite(a)
            if prey.hp - dmg <= 0:
                for k, v in prey.info["drops"].items():
                    a.carry[k] = a.carry.get(k, 0) + v
                gain_xp(game, a, 6)
                a.goal = None
            game.hit_animal(prey, dmg, None)
        return 0.0, 0.0, 0.0
    return go(*prey.position, 20, sp * 1.25)


# ============================================================================ saves & co-op
def save_row(a):
    return {"lv": a.level, "xp": round(a.xp, 1), "pt": a.points, "st": dict(a.stats), "fo": a.focus,
            "ra": a.range, "sn": a.stance, "nt": getattr(a, "night", "keep")}


def load_row(a, d):
    if not isinstance(d, dict):
        return
    try:
        a.level = max(1, min(PET_MAX_LEVEL, int(d.get("lv", 1))))
        a.xp = float(d.get("xp", 0))
        a.points = max(0, int(d.get("pt", 0)))
    except (TypeError, ValueError):
        return
    st = d.get("st") or {}
    a.stats = {k: max(0, min(STATS[k][2], int(v))) for k, v in st.items() if k in STATS and isinstance(v, int)}
    a.focus = d.get("fo") if isinstance(d.get("fo"), str) else None
    a.range = d.get("ra") if d.get("ra") in RANGES else "medium"
    a.stance = d.get("sn") if d.get("sn") in STANCES else "defensive"
    a.night = d.get("nt") if d.get("nt") in ("keep", "guard") else "keep"     # older saves: keep going
    a.max_hp = max_hp(a)


def net_row(a):
    """What a client needs for the pet's page (only sent for pets - wild ones just send their level)."""
    if not a.pet:
        return [a.level]
    return [a.level, int(a.xp), a.points, [pts(a, s) for s in STAT_ORDER], focus_of(a) or "",
            RANGE_ORDER.index(a.range) if a.range in RANGES else 1,
            STANCE_ORDER.index(a.stance) if a.stance in STANCES else 0, dict(a.carry),
            int(getattr(a, "night", "keep") == "guard"), int(bool(getattr(a, "guarding", False)))]


def net_load(a, row):
    if not isinstance(row, list) or not row:
        return
    a.level = row[0]
    if len(row) < 8:
        return
    a.xp, a.points = row[1], row[2]
    a.stats = {s: v for s, v in zip(STAT_ORDER, row[3]) if v}
    a.focus = row[4] or None
    a.range = RANGE_ORDER[row[5]] if 0 <= row[5] < len(RANGE_ORDER) else "medium"
    a.stance = STANCE_ORDER[row[6]] if 0 <= row[6] < len(STANCE_ORDER) else "defensive"
    a.carry = dict(row[7])
    if len(row) >= 10:                  # (older hosts don't send the night duty)
        a.night = "guard" if row[8] else "keep"
        a.guarding = bool(row[9])


# ============================================================================ the pet's page (Pets menu)
class PetCare:
    """Mixed into the game window, next to pets.Pets: one pet's own page in the Pets menu."""
    pet_page = None        # aid of the pet whose page is open (None: the list)

    def page_pet(self):
        if self.pet_page is None:
            return None
        pet = next((a for a in self.my_pets() if a.aid == self.pet_page), None)
        if pet is None:
            self.pet_page = None
        return pet

    def page_widgets(self, a):
        """[(rect, what, data, label, highlighted), ...] on a pet's page."""
        l, b, pw, ph = self.pets_layout()
        out = [((l + 24, l + 124, b + 18, b + 50), "back", None, "< Back", False)]
        pets = self.my_pets()
        if len(pets) > 1:
            out.append(((l + 134, l + 184, b + 18, b + 50), "prevpet", None, "<", False))
            out.append(((l + 190, l + 240, b + 18, b + 50), "nextpet", None, ">", False))
        top = b + ph - 110
        # stat points
        sx = l + 360
        for i, s in enumerate(STAT_ORDER):
            y = top - 60 - i * 62
            full = pts(a, s) >= STATS[s][2]
            if a.points > 0 and not full:
                out.append(((sx + 230, sx + 270, y - 6, y + 26), "stat", s, "+", False))
        # orders
        ox = l + 670
        rows = [("mode", f"Order: {a.mode.capitalize()}")]
        if a.info["job"] in HAULS:
            if a.info["job"] != "guard" or a.stance == "aggressive":
                rows.append(("drop", f"Drop off: {PET_DROP_NAMES.get(a.dropoff, 'Nearest')}"))
        if focus_options(a):
            rows.append(("focus", f"Gather: {focus_label(a)}"))
        if a.info["job"] in RANGED or (a.info["job"] == "guard" and a.stance == "aggressive"):
            rows.append(("range", f"Work range: {RANGES.get(a.range, RANGES['medium'])[1]}"))
        if fights(a):
            rows.append(("stance", f"Stance: {STANCES.get(a.stance, 'Defend')}"))
        rows.append(("night", f"At night: {wildfriends.night_label(a)}"))
        if a.info["job"] == "mount":
            rows.append(("ride", "G: ride  (L3 on a controller)"))
        for i, (what, label) in enumerate(rows):
            y = top - 60 - i * 50
            out.append(((ox, ox + 280, y - 6, y + 28), what, a.aid, label, False))
        if a.carry:
            out.append(((l + 670, l + 950, b + 70, b + 104), "unload", a.aid, "Take its load", False))
        return out

    def page_tip(self, what, data, a):
        if what == "stat":
            return f"Spend a point on {STATS[data][0]}: {STATS[data][3]}."
        if what == "mode":
            return "FOLLOW: comes with you.  WORK: gathers around where it is now.  STAY: waits here."
        if what == "drop":
            return "Where it brings its load: Nearest (you or the Storage Bin), always Storage, or always You."
        if what == "focus":
            locked = [lab for k, lab, _ in focus_options(a) if a.level < focus_level(a, k)]
            more = f"  ({', '.join(locked)} at level {PICK_LEVEL})" if locked else ""
            return f"What it gathers on WORK.{more}"
        if what == "range":
            return "How far from its work spot it goes for things."
        if what == "stance":
            hunt_txt = " Working wolves on Attack go hunting for meat, hide and fur." if a.info["job"] == "guard" else ""
            return f"Defend: fights what comes for you or the base.  Attack: fights from further, even on STAY.{hunt_txt}  Peaceful: never fights."
        if what == "unload":
            return "Take what it's carrying (it has to be next to you)."
        if what == "night":
            return ("Keep going: does its order all night.  Guard base: at dusk it goes to the Storage Bin (or a hut) "
                    "and guards it till dawn, then back to its order.")
        if what == "ride":
            return "Stand next to it and press G (click the left stick) to ride. G again to get off."
        return None

    def draw_pet_page(self, a, l, b, pw, ph):
        mx, my = self.mouse_screen
        top = b + ph - 110
        # --- who
        arcade.draw_lrbt_rectangle_filled(l + 24, l + 330, b + 64, top + 40, (30, 36, 44, 230))
        arcade.draw_texture_rect(art_extra.animal(a.kind), arcade.XYWH(l + 177, top - 70, 130, 130))
        self.txt("pp_name", self.pet_name(a), l + 177, top + 10, (255, 255, 255), 20, anchor_x="center", bold=True)
        job = a.info["desc"].split(":")[0] if a.info.get("desc") else a.kind
        self.txt("pp_kind", f"{a.kind.capitalize()} - {job}", l + 177, top - 160, (190, 200, 210), 12, anchor_x="center")
        lv_txt = f"LEVEL {a.level}" + ("  (max)" if a.level >= PET_MAX_LEVEL else "")
        self.txt("pp_lv", lv_txt, l + 177, top - 190, (255, 230, 120), 16, anchor_x="center", bold=True)
        k = 1.0 if a.level >= PET_MAX_LEVEL else min(1.0, a.xp / xp_need(a.level))
        arcade.draw_lrbt_rectangle_filled(l + 52, l + 302, top - 210, top - 200, (40, 40, 46, 255))
        arcade.draw_lrbt_rectangle_filled(l + 52, l + 52 + 250 * k, top - 210, top - 200, (255, 214, 110, 255))
        if a.level < PET_MAX_LEVEL:
            self.txt("pp_xp", f"{int(a.xp)} / {xp_need(a.level)} XP", l + 177, top - 226, (200, 200, 200), 10,
                     anchor_x="center")
        k = max(0.0, a.hp) / max(1, a.max_hp)
        arcade.draw_lrbt_rectangle_filled(l + 52, l + 302, top - 252, top - 242, (40, 40, 46, 255))
        arcade.draw_lrbt_rectangle_filled(l + 52, l + 52 + 250 * k, top - 252, top - 242, (222, 70, 76, 255))
        self.txt("pp_hp", f"{int(max(0, a.hp))} / {int(a.max_hp)} health", l + 177, top - 268, (210, 200, 200), 10,
                 anchor_x="center")
        armor = ITEMS[a.armor]["name"] if a.armor else "no armor"
        self.txt("pp_ar", armor, l + 177, top - 290, (170, 215, 255) if a.armor else (160, 160, 160), 11,
                 anchor_x="center")
        # --- stats
        sx = l + 360
        self.txt("pp_st", "STATS", sx, top + 10, (255, 230, 170), 15, bold=True)
        pcol = (255, 230, 120) if a.points else (160, 160, 160)
        self.txt("pp_pts", f"{a.points} point{'s' if a.points != 1 else ''} to spend", sx + 80, top + 11, pcol, 12,
                 bold=bool(a.points))
        for i, s in enumerate(STAT_ORDER):
            y = top - 60 - i * 62
            name, per, cap, what = STATS[s]
            n = pts(a, s)
            arcade.draw_lrbt_rectangle_filled(sx, sx + 280, y - 12, y + 32, (30, 36, 44, 230))
            self.txt(f"pp_s{s}", f"{name}", sx + 10, y + 12, (255, 255, 255), 14, bold=True)
            value = {"hp": f"{int(a.max_hp)} health", "speed": f"{int(round(speed_mult(a) * 100))}% speed",
                     "carry": f"carries {carry_cap(a)}",
                     "skill": f"works {int(round(work_mult(a) * 100))}%" + (f", bites {bite(a):.1f}" if fights(a) else "")}[s]
            self.txt(f"pp_v{s}", value, sx + 10, y - 4, (190, 200, 210), 10)
            for j in range(min(cap, 20)):         # pips: one per point (the first 20)
                on = j < n
                px = sx + 110 + (j % 10) * 11
                py = y + 14 - (j // 10) * 9
                arcade.draw_lrbt_rectangle_filled(px, px + 8, py, py + 6, (255, 214, 110, 255) if on else (60, 64, 72, 255))
            self.txt(f"pp_n{s}", f"{n}/{cap}", sx + 225, y - 4, (170, 170, 170), 9, anchor_x="right")
        # --- orders
        ox = l + 670
        self.txt("pp_or", "ORDERS", ox, top + 10, (255, 230, 170), 15, bold=True)
        # --- load
        if a.info["job"] in HAULS:
            cap = carry_cap(a)
            self.txt("pp_ld", f"LOAD  {a.carrying}/{cap}", l + 670, b + 132, (255, 230, 170), 13, bold=True)
            self.txt("pp_ldl", load_text(a)[:60], l + 670, b + 114, (210, 210, 210), 10)
        # --- buttons
        tip = None
        for (rl, rr, rb, rt), what, data, label, on in self.page_widgets(a):
            hover = rl < mx < rr and rb < my < rt
            arcade.draw_lrbt_rectangle_filled(rl, rr, rb, rt, (70, 78, 90, 230) if hover else (44, 50, 60, 230))
            col = (255, 214, 140) if what in ("stat", "unload") else (255, 255, 255, 60)
            arcade.draw_lrbt_rectangle_outline(rl, rr, rb, rt, col, 1)
            self.txt(f"ppb{what}{rl:.0f}{rb:.0f}", label, (rl + rr) / 2, rb + (rt - rb) / 2 - 5, (255, 255, 255),
                     12 if what != "stat" else 16, anchor_x="center", bold=what == "stat")
            if hover:
                tip = self.page_tip(what, data, a)
        hint = tip or "Pets earn XP by working, delivering and fighting - every level is a stat point."
        self.txt("pp_tip", hint[:150], l + 260, b + 28, (200, 200, 200), 11)

    def click_pet_page(self, a, x, y):
        for (rl, rr, rb, rt), what, data, label, on in self.page_widgets(a):
            if not (rl < x < rr and rb < y < rt):
                continue
            if what == "back":
                self.pet_page = None
            elif what in ("prevpet", "nextpet"):
                pets = self.my_pets()
                i = next((j for j, p in enumerate(pets) if p.aid == a.aid), 0)
                self.pet_page = pets[(i + (1 if what == "nextpet" else -1)) % len(pets)].aid
            elif what == "stat":
                self.action("petstat", aid=a.aid, stat=data)
            elif what == "mode":
                self.action("petmode", aid=a.aid, mode=next_in(["follow", "work", "stay"], a.mode))
            elif what == "drop":
                nxt = next_in(PET_DROPS, a.dropoff)
                a.dropoff = nxt
                self.action("petdrop", aid=a.aid, to=nxt)
            elif what == "focus":
                ok = [k for k, _, _ in focus_options(a) if a.level >= focus_level(a, k)]
                nxt = next_in(ok, focus_of(a))
                a.focus = nxt
                self.action("petfocus", aid=a.aid, focus=nxt)
            elif what == "range":
                nxt = next_in(RANGE_ORDER, a.range)
                a.range = nxt
                self.action("petrange", aid=a.aid, range=nxt)
            elif what == "stance":
                nxt = next_in(STANCE_ORDER, a.stance)
                a.stance = nxt
                self.action("petstance", aid=a.aid, stance=nxt)
            elif what == "unload":
                self.action("petunload", aid=a.aid)
            elif what == "night":
                nxt = next_in(wildfriends.NIGHT_ORDER, getattr(a, "night", "keep"))
                a.night = nxt
                self.action("petnight", aid=a.aid, night=nxt)
            return


def wild_tag(a):
    """'Lv 7 boar' - shown when you aim tame food at a wild animal."""
    return f"Lv {a.level} {a.kind}"
