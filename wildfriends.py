"""
wildfriends.py - the Wild Friends update (2.3): the jobs of the seven new animals, riding, and the "At night"
duty every pet has. The animals themselves (numbers, where they live) are in settings.ANIMALS, their art in
art_wild.py and their 3D models in tools/blender/models/wild.py.

  * MOUNT (horse, elk): stand next to your own mount and press G (click the LEFT STICK on a controller) to
    ride; G again to get off. You move at its ride speed (Speed points add 6% each), riding costs no energy,
    and you can still attack, eat and build. On an elk the region's cold (the tundra's chill) can't reach you.
    A mount earns 1 XP for every RIDE_XP_PX ridden. Off its back it follows / stays as usual, and on WORK it
    just grazes at its work spot. If the rider dies or leaves, the mount stays where it is.
  * SCAVENGER (fox): on WORK it roams its range and every SCAVENGE_EVERY seconds (faster with Skill) finds
    something from the SCAVENGE table. When Team Storage is low on arrows it fletches 6 instead (rabbits on
    WORK do that too). Turrets shoot from Team Storage, so arrows in storage are all they need.
  * MINER (goat): gathers stone and ore (petcare.FOCUS / NEED_LEVEL) and climbs over cliffs ("climbs").
  * STOKER (salamander): on WORK it relights fires that went out near its work spot, smelts iron (needs a
    furnace there) and cooks meat (needs a campfire there), straight from Team Storage. On FOLLOW it keeps its
    owner warm like a torch.
  * SCOUT (owl): while it's with you, zombies within SCOUT_RANGE of you show through walls on YOUR screen,
    and it warns you which way a new group is coming from. A boss gets its own warning.
  * PACKER (turtle): gathers wood & stone like a boar, carries 120 a trip, and its shell is pet armor.
  * AT NIGHT (every pet, in its page): "Keep going" (default) or "Guard base": from dusk to dawn the pet goes
    to the nearest Storage Bin (or a hut); fighters patrol round it, the rest wait by it. At dawn it goes back
    to what it was doing (its order never changes).

Only the host / solo game runs the brains; clients get what they need in the snapshot (petcare.net_row, "rd").
"""
import math
import random

import petcare
from settings import (DAWN_START, DUSK_START, ITEMS, LIGHT_SOURCES, TORCH_WARM_PER_SEC)

RIDE_REACH = 95            # stand this close to your mount to get on (px)
RIDE_XP_PX = 2400          # a mount earns 1 XP for every this many px ridden
SEAT_Z = {"horse": 26, "elk": 30}   # how much higher a rider sits on the 3D model (px)

SCAVENGE_EVERY = 20.0      # seconds between a fox's finds (divided by its work speed)
SCAVENGE = [               # (item, how many, chance in %) - the seeds are this version's share of the fiber
    ("fiber", 1, 22), ("wheat_seeds", 1, 4), ("carrot_seeds", 1, 4), ("berries", 1, 20), ("stone", 1, 15),
    ("wood", 1, 15), ("arrows", 4, 10), ("leather", 1, 5), ("honey", 1, 3), ("iron_ingot", 1, 2),
]
FLETCH_BELOW = 40          # foxes / rabbits fletch when Team Storage has fewer arrows than this...
FLETCH_COST = {"wood": 1, "stone": 1, "fiber": 1}
FLETCH_MAKES = 6           # ... and turn this into 6 arrows

STOKE_EVERY = 6.0          # seconds per ingot smelted / meat cooked (divided by work speed)
FIRE_KINDS = tuple(LIGHT_SOURCES) + ("lantern",)
STOKER_WARM_RADIUS = 160   # a following salamander this close warms you like a torch

SCOUT_RANGE = 900          # an owl shows zombies this close to you (or to the base it guards)
SCOUT_WARN_EVERY = 20.0    # seconds between owl warnings (and only for a new group)

GUARD_RING = 120           # fighters guarding the base at night patrol this far round it
NIGHT_DUTIES = {"keep": "Keep going", "guard": "Guard base"}
NIGHT_ORDER = ["keep", "guard"]

COMPASS = ["east", "north-east", "north", "north-west", "west", "south-west", "south", "south-east"]


def job(a):
    return a.info.get("job")


def direction(dx, dy):
    """'north-east' for a step of (dx, dy) (+y is north, like the map)."""
    i = int(round(math.atan2(dy, dx) / (math.pi / 4))) % 8
    return COMPASS[i]


# ============================================================================ riding
def mount_of(game, p):
    """The animal p is riding (None if they aren't - or it's gone)."""
    aid = getattr(p, "riding", None)
    if aid is None:
        return None
    a = game.amap.get(aid)
    if a is None or a.owner != p.id:
        return None
    return a


def near_mount(game, p):
    """p's own mount close enough to get on (nobody else on it)."""
    if not p.alive or p.layer != "over":
        return None
    best = None
    for a in game.over.animals:
        if a.owner != p.id or job(a) != "mount" or getattr(a, "rider", None) not in (None, p.id):
            continue
        d = math.dist(a.position, p.pos)
        if d < RIDE_REACH and (best is None or d < math.dist(best.position, p.pos)):
            best = a
    return best


def ride_ready(game, p):
    """Would the ride button do something for p right now (get on or off)?"""
    return p is not None and (mount_of(game, p) is not None or near_mount(game, p) is not None)


def toggle_ride(game, p):
    """Host: the 'ride' action (G / left stick)."""
    if mount_of(game, p) is not None:
        dismount(game, p)
        return
    a = near_mount(game, p)
    if a is None:
        mounts = [x for x in game.over.animals if x.owner == p.id and job(x) == "mount"]
        game.say("Stand right next to your horse or elk to ride it." if mounts else
                 "Tame a horse (meadows) or an elk (tundra) with berries to ride one.", 2.5, to=p)
        return
    p.riding, a.rider, a.goal = a.aid, p.id, None
    a.ride_px = getattr(a, "ride_px", 0.0)
    game.say(f"You're riding {game.pet_name(a)}!  G (left stick on a controller) to get off.", 3, to=p)


def dismount(game, p, stay=False):
    """Get off. stay: the mount waits where it is (the rider died or left)."""
    a = mount_of(game, p)
    p.riding = None
    if a is None:
        return
    a.rider = None
    a.goal = None
    a.position = (p.pos[0] - 36, p.pos[1] - 10)
    if stay:
        game.set_pet_mode(a, "stay")


def ride_speed(game, p):
    """Speed while riding (px/s), or None when p isn't riding."""
    a = mount_of(game, p)
    if a is None:
        if getattr(p, "riding", None) is not None and getattr(game, "sim", True):
            p.riding = None                  # host: the mount is gone (died / released)
        return None
    return a.info.get("ride", a.info["speed"]) * petcare.speed_mult(a)


def keeps_cold_off(game, p):
    """On an elk the region's own cold can't reach you."""
    a = mount_of(game, p)
    return a is not None and bool(a.info.get("warm"))


def seat_z(game, p):
    a = mount_of(game, p)
    return SEAT_Z.get(a.kind, 26) if a is not None else 0.0


def ridden_brain(game, a):
    """Host: a mount with someone on it goes wherever they go. A move (always standing) or None if nobody's on."""
    pid = getattr(a, "rider", None)
    if pid is None:
        return None
    p = game.players.get(pid)
    if p is None or not p.alive or p.layer != "over" or getattr(p, "riding", None) != a.aid:
        a.rider = None
        if p is not None and getattr(p, "riding", None) == a.aid:
            p.riding = None
        game.set_pet_mode(a, "stay")         # dropped its rider: waits right here
        return None
    d = math.dist(a.position, p.pos)
    if d > 0.5:
        a.heading = math.atan2(p.pos[1] - a.center_y, p.pos[0] - a.center_x)
        if d < 400:                          # (not a teleport)
            a.ride_px = getattr(a, "ride_px", 0.0) + d
            while a.ride_px >= RIDE_XP_PX:
                a.ride_px -= RIDE_XP_PX
                petcare.gain_xp(game, a, 1)
    a.position = p.pos
    return 0.0, 0.0, 0.0


def graze(game, a, dt, ref, go, sp):
    """A mount on WORK: wanders slowly round its work spot, nibbling the grass (it gathers nothing)."""
    if not isinstance(a.goal, tuple):
        a.job_t -= dt
        if a.job_t > 0:
            return 0.0, 0.0, 0.0
        r = random.uniform(20, 120)
        t = random.uniform(0, math.tau)
        a.goal = (ref[0] + math.cos(t) * r, ref[1] + math.sin(t) * r)
    mv = go(*a.goal, 20, sp * 0.3)
    if mv[2] == 0.0:
        a.goal = None
        a.job_t = random.uniform(2.0, 6.0)
    return mv


# ============================================================================ scavenger + fletching
def fletch(game, a):
    """Team Storage low on arrows: make FLETCH_MAKES from 1 wood, 1 stone and 1 fiber. True if it did."""
    st = game.storage
    if st.get("arrows", 0) >= FLETCH_BELOW or any(st.get(k, 0) < n for k, n in FLETCH_COST.items()):
        return False
    for k, n in FLETCH_COST.items():
        game.store_take(k, n)
    game.store_add("arrows", FLETCH_MAKES)
    game.popup(f"{game.pet_name(a)} fletched {FLETCH_MAKES} arrows", a.center_x, a.center_y + 30, (255, 230, 150))
    petcare.gain_xp(game, a, 1)
    return True


def find(game, a):
    """A fox's find: one roll on the SCAVENGE table, into its load."""
    rows = [r for r in SCAVENGE if r[0] in ITEMS]
    item, n, _ = random.choices(rows, [w for _, _, w in rows])[0]
    a.carry[item] = a.carry.get(item, 0) + n
    game.burst(a.center_x, a.center_y, (240, 220, 160), 5, 50)
    petcare.gain_xp(game, a, 1)
    return item, n


def scavenge(game, a, dt, ref, reach, go, sp):
    """A fox on WORK: roam the range, and every so often find something (or fletch arrows)."""
    if getattr(a, "scav_t", None) is None:
        a.scav_t = SCAVENGE_EVERY / petcare.work_mult(a)
    a.scav_t -= dt
    if a.scav_t <= 0:
        a.scav_t = SCAVENGE_EVERY / petcare.work_mult(a)
        if not fletch(game, a):
            find(game, a)
            if a.carrying >= petcare.carry_cap(a):
                a.goal = "home"
                return 0.0, 0.0, 0.0
    if not isinstance(a.goal, tuple):
        r = random.uniform(0, reach * 0.8)
        t = random.uniform(0, math.tau)
        x = min(game.world_size - 60, max(60, ref[0] + math.cos(t) * r))
        y = min(game.world_size - 60, max(60, ref[1] + math.sin(t) * r))
        a.goal = (x, y)
    mv = go(*a.goal, 30, sp * 0.6)
    if mv[2] == 0.0:
        a.goal = None
    return mv


def forager_fletch(game, a, dt):
    """Rabbits (and the other foragers) on WORK fletch arrows too, on the same clock as a fox's finds."""
    if getattr(a, "fletch_t", None) is None:
        a.fletch_t = SCAVENGE_EVERY / petcare.work_mult(a)
    a.fletch_t -= dt
    if a.fletch_t <= 0:
        a.fletch_t = SCAVENGE_EVERY / petcare.work_mult(a)
        fletch(game, a)


# ============================================================================ stoker
def _structs_near(game, kinds, ref, reach):
    return [s for s in game.structs.values() if s.kind in kinds and s.layer == "over"
            and math.dist(s.position, ref) < reach]


def stoke(game, a, dt, ref, reach, go, sp):
    """A salamander on WORK: relight fires, smelt iron at a furnace, cook meat at a campfire."""
    out = [s for s in _structs_near(game, FIRE_KINDS, ref, reach) if not s.lit]
    if out:                                    # (a) a fire went out: go and breathe on it
        s = min(out, key=lambda s: math.dist(s.position, a.position))
        mv = go(*s.position, 45)
        if mv[2] == 0.0:
            game.set_fire(s, True)
            s.out_t = 0.0
            game.burst(s.center_x, s.center_y, (255, 150, 50), 12, 90, layer="over")
            game.popup(f"{game.pet_name(a)} relit the fire", s.center_x, s.center_y + 30, (255, 190, 120))
            petcare.gain_xp(game, a, 1)
        return mv
    k = STOKE_EVERY / petcare.work_mult(a)
    furnaces = _structs_near(game, ("furnace",), ref, reach)
    fires = _structs_near(game, ("campfire",), ref, reach)
    smelt = bool(furnaces) and game.storage.get("iron_ore", 0) >= 1 and game.storage.get("coal", 0) >= 1
    cook = bool(fires) and game.storage.get("meat", 0) >= 1
    if smelt:                                  # (b) 1 iron ore + 1 coal -> 1 iron ingot
        a.smelt_t = getattr(a, "smelt_t", k) - dt
        if a.smelt_t <= 0:
            a.smelt_t = k
            game.store_take("iron_ore", 1)
            game.store_take("coal", 1)
            game.store_add("iron_ingot", 1)
            f = furnaces[0]
            game.burst(f.center_x, f.center_y, (255, 160, 60), 8, 70, layer="over")
            game.popup("+1 Iron Ingot (storage)", f.center_x, f.center_y + 30, (255, 210, 150))
            petcare.gain_xp(game, a, 1)
    if cook:                                   # (c) 1 raw meat -> 1 cooked meat
        a.cook_t = getattr(a, "cook_t", k) - dt
        if a.cook_t <= 0:
            a.cook_t = k
            game.store_take("meat", 1)
            game.store_add("cooked_meat", 1)
            f = fires[0]
            game.burst(f.center_x, f.center_y, (255, 200, 120), 6, 60, layer="over")
            game.popup("+1 Cooked Meat (storage)", f.center_x, f.center_y + 30, (255, 210, 150))
            petcare.gain_xp(game, a, 1)
    spot = (furnaces[0].position if smelt else fires[0].position if cook else ref)
    return go(*spot, 60)


def stoker_warms(game, p):
    """Is one of p's salamanders following close enough to keep them warm (like holding a torch)?"""
    return any(a.owner == p.id and job(a) == "stoker" and a.mode == "follow"
               and math.dist(a.position, p.pos) < STOKER_WARM_RADIUS for a in game.over.animals)


STOKER_WARM_PER_SEC = TORCH_WARM_PER_SEC


# ============================================================================ scout
def scout_centres(game, p):
    """Where p's owls are watching: p itself while an owl is with them, and any base an owl is guarding."""
    if p is None or not p.alive or p.layer != "over":
        return []
    out = []
    for a in game.over.animals:
        if a.owner != p.id or job(a) != "scout":
            continue
        if getattr(a, "guarding", False):
            out.append(a.position)
        elif a.mode == "follow" or math.dist(a.position, p.pos) < SCOUT_RANGE:
            out.append(p.pos)
    return out


def revealed(game, p):
    """Zombies and bosses p's owls show through walls (on p's screen only)."""
    cs = scout_centres(game, p)
    if not cs:
        return []
    L = game.over
    return [z for z in list(L.zombies) + list(L.bosses)
            if any(math.dist(z.position, c) < SCOUT_RANGE for c in cs)]


def scout_update(game, dt):
    """Host: owls warn their owners about new groups of zombies (at most every SCOUT_WARN_EVERY s)."""
    for p in game.players.values():
        p.owl_t = getattr(p, "owl_t", 0.0) - dt
        cs = scout_centres(game, p)
        if not cs:
            continue
        seen = p.__dict__.setdefault("owl_seen", set())
        L = game.over
        here = [z for z in L.zombies if any(math.dist(z.position, c) < SCOUT_RANGE for c in cs)]
        alive_ids = {z.zid for z in L.zombies}
        seen &= alive_ids | {("boss", b.bid) for b in L.bosses}
        for b in L.bosses:                      # a boss: its own warning, straight away
            if ("boss", b.bid) in seen or not any(math.dist(b.position, c) < SCOUT_RANGE for c in cs):
                continue
            seen.add(("boss", b.bid))
            way = direction(b.center_x - p.pos[0], b.center_y - p.pos[1])
            game.say(f"Owl: {b.info['name']} is coming from the {way}!", 5, to=p)
            game.rumble(0.6, 0.3, to=p)
        new = [z for z in here if z.zid not in seen]
        if not new or p.owl_t > 0:
            continue
        p.owl_t = SCOUT_WARN_EVERY
        seen.update(z.zid for z in here)
        cx = sum(z.center_x for z in new) / len(new)
        cy = sum(z.center_y for z in new) / len(new)
        way = direction(cx - p.pos[0], cy - p.pos[1])
        n = len(new)
        game.say(f"Owl: {n} zombie{'s' if n != 1 else ''} coming from the {way}!", 4, to=p)


# ============================================================================ "At night" duty
def guard_time(game):
    """Dusk to dawn: when pets set to "Guard base" are at the base."""
    return DUSK_START <= game.phase < DAWN_START


def guard_spot(game, a):
    """Where a pet guards at night: the nearest Storage Bin, else the nearest hut (None: nowhere)."""
    home = game.nearest_storage(a.position)
    if home is not None:
        return home
    huts = [s for s in game.structs.values() if s.kind == "hut" and s.layer == "over"]
    return min(huts, key=lambda s: math.dist(s.position, a.position)) if huts else None


def night_brain(game, a, dt, owner, go, sp):
    """Host: a pet set to Guard base, at night. A move, or None when it isn't on night duty right now."""
    on = getattr(a, "night", "keep") == "guard" and guard_time(game) and getattr(a, "rider", None) is None
    spot = guard_spot(game, a) if on else None
    if spot is None:
        if getattr(a, "guarding", False):     # dawn: back to its own order
            a.guarding, a.guard_at, a.goal = False, None, None
        return None
    if not getattr(a, "guarding", False):
        a.guarding, a.goal = True, None
        if owner is not None:
            game.popup(f"{game.pet_name(a)}: guarding the base", a.center_x, a.center_y + 30, (200, 220, 255))
    a.guard_at = spot.position
    mv = petcare.fight(game, a, owner, spot, go, sp)       # fighters: by their stance, round the base
    if mv is not None:
        return mv
    d = math.dist(a.position, spot.position)
    if a.carrying and spot.kind == "storage" and d < 90:  # drop its load off while it's there
        for k, v in a.carry.items():
            game.store_add(k, v)
        a.carry = {}
    if petcare.fights(a) and a.stance != "passive":
        t = game.flame_t * 0.3 + a.aid
        return go(spot.center_x + math.cos(t) * GUARD_RING, spot.center_y + math.sin(t) * GUARD_RING, 30, sp * 0.5)
    return go(*spot.position, 70)


def night_label(a):
    return NIGHT_DUTIES.get(getattr(a, "night", "keep"), "Keep going")
