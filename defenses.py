"""
defenses.py - base defenses: the Arrow Turret, the Gatling Turret, the Gate and the Lantern. Mixed into
the game window. Also the Defenses tab of the Pets menu (P / D-pad up) and arrow auto-crafting.

  * Arrow Turret - shoots the nearest zombie or boss in range all by itself. Every shot uses one
    Arrow from TEAM STORAGE, so keep a Storage Bin stocked. It has health: zombies chew on it,
    the Repair Hammer fixes it.
  * Gate - a wall piece that survivors and pets walk straight through, but zombies (and wild
    beasts that respect walls) can't: they have to break it down like any other wall.
  * Lantern - a little light on a post. Zombies near it stumble along at half speed, and at night
    it lights up the ground around it.
  * Gatling Turret - a repeating crossbow that does NOTHING by itself. Stand next to it and press E / B to
    man it: you can't walk, you aim like normal and hold attack to spray arrows. It uses Arrows from team
    storage first, then your own. E / B again climbs off. (Who sits where: self.seats {player id: sid}.)
  * Auto-craft arrows (a toggle in the Defenses tab, off at first, saved, only the host can change it):
    when team storage runs OUT of arrows and a turret needs one, the host crafts one batch of arrows from
    the materials in storage. Never to top up - only when it's empty.

Everything here is decided on the host (or in solo); clients get turret arrows through the normal
"shots" list in the snapshot, the team storage count through "sto", and buildings through "st".
"""
import math
import random

import arcade

import art
import art_defenses
from settings import *
from world import Shot, dist

DEFENSE_KINDS = ("arrow_turret", "gatling_turret", "gate", "lantern")
ARROW_DEFENSES = ("arrow_turret", "gatling_turret")      # what the Defenses tab lists
WALK_THROUGH = ("gate",)        # built pieces that survivors & pets can walk through (zombies can't)
FLOOR_BUILDS = ()               # floor pieces (e.g. stone paths): go under any building, anything builds on them
TURRET_RANGE = 430              # how far a turret can see (on flat ground)
TURRET_HIGH_K = 1.2             # hills.py: +this many px of range per px the turret stands above its target...
TURRET_HIGH_MAX = 170           # ...up to this much extra
TURRET_RELOAD = 1.15            # seconds between shots
TURRET_DAMAGE = 4
TURRET_WARN_EVERY = 25          # seconds between "out of arrows!" messages
LANTERN_RADIUS = 150            # zombies inside this circle are slowed
LANTERN_SLOW = 0.5              # ...to this fraction of their speed
LANTERN_LIGHT = 310             # your circle of light near a lantern at night
LANTERN_FLAME_LIFT = 20         # how high the little flame sits (inside the lantern glass)
AUTO_ARROW_SAY_EVERY = 20       # seconds between "auto-crafted arrows" messages
DEF_ROWS, DEF_ROW_H = 6, 58     # Defenses tab: rows shown at once


def autocraft_batches(storage, cost, enabled, arrows_left):
    """How many batches of arrows to auto-craft right now: one when the toggle is on, storage is OUT of
    arrows and storage holds everything the recipe needs - otherwise none (it never tops up)."""
    if not enabled or arrows_left > 0:
        return 0
    return 1 if all(storage.get(k, 0) >= v for k, v in cost.items()) else 0


def arrow_recipe():
    return next(r for r in RECIPES if r["item"] == AUTO_ARROW_RECIPE)


class Defenses:
    # ------------------------------------------------------------------ bookkeeping
    def gates(self, L):
        """The gates on a layer (a sprite list of their own: they block zombies, not survivors)."""
        g = getattr(L, "gates", None)
        if g is None:
            g = L.gates = arcade.SpriteList(use_spatial_hash=True)
        return g

    def defense_blockers(self, L):
        """Extra sprite lists that stop zombies and bosses (but not survivors or pets)."""
        return [self.gates(L)]

    def orient_gates(self, s, L):
        """Turn every gate on or next to s so it runs along the walls beside it (east-west by default,
        north-south when the walls are north and south of it). Every machine works it out by itself."""
        near = [g for g in self.gates(L) if abs(g.center_x - s.center_x) <= GRID * 1.5
                and abs(g.center_y - s.center_y) <= GRID * 1.5]
        for g in near:
            ew = ns = 0
            for b in L.builds:
                if b is g or not (b.kind.endswith("_wall") or b.kind == "gate"):
                    continue
                dx, dy = abs(b.center_x - g.center_x), abs(b.center_y - g.center_y)
                if dy < GRID * 0.5 and dx < GRID * 1.5:
                    ew += 1
                elif dx < GRID * 0.5 and dy < GRID * 1.5:
                    ns += 1
            want = 0.0 if ns > ew else 90.0      # the gate shape runs north-south when unturned
            if g.angle != want:
                g.angle = want

    def add_defense(self, s, L):
        """Called from add_structure for every new building (host and clients, and when loading)."""
        if s.kind == "gate":
            self.gates(L).append(s)
        if s.kind == "gate" or s.kind.endswith("_wall"):
            self.orient_gates(s, L)          # line gates up with the walls beside them
        if s.kind == "lantern":
            f = arcade.Sprite(art.flame(0), center_x=s.center_x + 8, center_y=s.center_y, scale=0.26)
            f.depth = LANTERN_FLAME_LIFT
            g = arcade.Sprite(art.glow(LANTERN_RADIUS, (255, 214, 120)), center_x=s.center_x, center_y=s.center_y)
            L.flames.append(f)
            L.glows.append(g)
            s.extras = [f, g]
        elif s.kind == "arrow_turret":
            s.reload = 0.6
            s.aim_left = False
        elif s.kind == "gatling_turret":
            s.reload = 0.0
            s.aim_left = False

    def defense_slow(self, z):
        """Speed multiplier for a zombie: lanterns slow down everything that walks near them."""
        for x, y in getattr(self, "_lanterns", {}).get(z.layer, ()):
            if abs(z.center_x - x) < LANTERN_RADIUS and abs(z.center_y - y) < LANTERN_RADIUS \
                    and math.hypot(z.center_x - x, z.center_y - y) < LANTERN_RADIUS:
                return LANTERN_SLOW
        return 1.0

    def near_lantern(self, pos, layer, radius=LANTERN_RADIUS):
        return any(s.kind == "lantern" and s.layer == layer and dist(s.position, pos) < radius
                   for s in self.structs.values())

    # ------------------------------------------------------------------ host: turrets fire
    def turret_reach(self, t, x, y):
        """How far turret t sees towards (x, y): farther when it stands above the target (hills.py)."""
        if t.layer != "over":
            return TURRET_RANGE
        k = (t.center_x, t.center_y)
        if getattr(t, "_hz", (None,))[0] != k:
            t._hz = (k, self.ground_height(*k))
        up = t._hz[1] - self.ground_height(x, y)
        return TURRET_RANGE + max(0.0, min(TURRET_HIGH_MAX, up * TURRET_HIGH_K))

    def _turret_target(self, t, L):
        best, bd = None, 1e9
        reach = TURRET_RANGE + TURRET_HIGH_MAX
        for e in list(L.zombies) + [b for b in L.bosses if getattr(b, "state", "") != "flee"]:
            d = dist(e.position, t.position) - e.radius
            if d < bd and d < reach and (d < TURRET_RANGE or d < self.turret_reach(t, e.center_x, e.center_y)):
                best, bd = e, d
        return best

    def _update_defenses(self, dt):
        lanterns, turrets = {}, []
        for s in self.structs.values():
            if s.kind == "lantern":
                lanterns.setdefault(s.layer, []).append((s.center_x, s.center_y))
            elif s.kind == "arrow_turret":
                turrets.append(s)
        self._lanterns = lanterns
        for t in turrets:
            t.reload = getattr(t, "reload", 0.0) - dt
            if t.reload > 0:
                continue
            L = self.layers[t.layer]
            foe = self._turret_target(t, L)
            if foe is None:
                t.reload = 0.25
                continue
            if self.storage.get("arrows", 0) <= 0:
                self.auto_craft_arrows()
            if self.storage.get("arrows", 0) <= 0:
                t.reload = 1.0
                if self.time_alive - getattr(self, "_turret_warned", -999) > TURRET_WARN_EVERY:
                    self._turret_warned = self.time_alive
                    bins = any(s.kind == "storage" for s in self.structs.values())
                    self.say("Your Arrow Turrets are out of arrows! Put Arrows into a Storage Bin."
                             if bins else "Arrow Turrets shoot Arrows from TEAM STORAGE - build a Storage Bin "
                                          "and put Arrows in it.", 4)
                continue
            self.store_take("arrows", 1)
            dx, dy = foe.center_x - t.center_x, foe.center_y - t.center_y
            d = math.hypot(dx, dy) or 1
            ux, uy = dx / d, dy / d
            x, y = t.center_x + ux * 22, t.center_y + uy * 22
            reach = self.turret_reach(t, foe.center_x, foe.center_y)
            self.shots.append(Shot("arrow", x, y, ux * ARROW_SPEED, uy * ARROW_SPEED,
                                   (reach + 80) / ARROW_SPEED, TURRET_DAMAGE, -1, t.layer))
            self.play("laser", 0.08, at=t.position, layer=t.layer)
            t.reload = TURRET_RELOAD
        self._update_gatlings(dt)

    # ------------------------------------------------------------------ host: auto-crafting arrows
    def auto_craft_arrows(self):
        """Storage is out of arrows: craft one batch from storage, if the toggle is on. True if it did."""
        rec = arrow_recipe()
        if not autocraft_batches(self.storage, rec["cost"], getattr(self, "auto_arrows", False),
                                 self.storage.get("arrows", 0)):
            return False
        for k, v in rec["cost"].items():
            self.store_take(k, v)
        self.store_add("arrows", rec["n"])
        if self.time_alive - getattr(self, "_auto_said", -999) > AUTO_ARROW_SAY_EVERY:
            self._auto_said = self.time_alive
            self.say(f"Turrets ran dry - auto-crafted {rec['n']} Arrows from team storage.", 2.5)
        return True

    def defense_action(self, p, kw):
        """'autoarrows' action: only the host's own machine (solo / host / split screen) can flip it."""
        if p.conn is not None:
            self.say("Only the host can change auto-crafting.", 2, to=p)
            return
        self.auto_arrows = bool(kw.get("on"))
        self.say("Auto-craft arrows: ON - when storage runs out, turrets craft more from storage."
                 if self.auto_arrows else "Auto-craft arrows: OFF.", 3)

    def defense_save(self):
        return {"auto_arrows": bool(getattr(self, "auto_arrows", False))}

    def defense_load(self, data):
        self.auto_arrows = bool((data or {}).get("auto_arrows", False))     # older saves: off

    def defense_net(self):
        """Snapshot bits for clients: who mans which gatling, and the auto-craft toggle."""
        return {"gm": {str(pid): sid for pid, sid in self.seats.items()},
                "aa": int(getattr(self, "auto_arrows", False))}

    def defense_net_apply(self, m):
        if "gm" in m:
            self.seats = {int(k): v for k, v in m["gm"].items()}
        if "aa" in m:
            self.auto_arrows = bool(m["aa"])

    # ------------------------------------------------------------------ the Gatling Turret
    def manning(self, p):
        """The gatling turret player p is sitting at (or None)."""
        if p is None:
            return None
        sid = self.seats.get(p.id)
        return self.structs.get(sid) if sid is not None else None

    def near_gatling(self, p):
        best, bd = None, GATLING_REACH + 20
        for s in self.structs.values():
            if s.kind == "gatling_turret" and s.layer == p.layer:
                d = dist(s.position, p.pos)
                if d < bd:
                    best, bd = s, d
        return best

    def gatling_interact(self, p):
        """E / B on the host: climb on / off a gatling turret. True if it was used."""
        if self.manning(p) is not None:
            del self.seats[p.id]
            self.say("You let go of the Gatling Turret.", 1.5, to=p)
            return True
        t = self.near_gatling(p)
        if t is None or not p.alive:
            return False
        other = next((self.players.get(pid) for pid, sid in self.seats.items() if sid == t.sid), None)
        if other is not None:
            self.say(f"{other.name} is already on that Gatling Turret.", 2, to=p)
            return True
        self.seats[p.id] = t.sid
        p.move = (0, 0)
        n = self.storage.get("arrows", 0) + p.inv.get("arrows", 0)
        key = "E / B"
        self.say(f"Manning the Gatling Turret - aim and hold attack to fire ({n} arrows). {key} to climb off.", 3,
                 to=p)
        self.play("craft", 0.2, to=p)
        return True

    def _gatling_arrow(self, p):
        """Take one arrow for a gatling shot: team storage, then auto-craft, then the gunner's own."""
        if self.storage.get("arrows", 0) <= 0:
            self.auto_craft_arrows()
        if self.store_take("arrows", 1):
            return True
        return self.take(p, "arrows")

    def _update_gatlings(self, dt):
        for pid, sid in list(self.seats.items()):
            p, t = self.players.get(pid), self.structs.get(sid)
            if (p is None or t is None or not p.alive or p.layer != t.layer
                    or dist(p.pos, t.position) > GATLING_REACH + 60):
                del self.seats[pid]          # the gunner left, died, or the turret was destroyed
                continue
            p.move = (0, 0)
            t.reload = max(-GATLING_FIRE_EVERY, getattr(t, "reload", 0.0) - dt)
            shots = 0
            while p.attacking and t.reload <= 0 and shots < 3:
                shots += 1
                if not self._gatling_arrow(p):
                    t.reload = 0.6
                    if self.time_alive - getattr(p, "_gat_warn", -999) > 4:
                        p._gat_warn = self.time_alive
                        self.say("The Gatling Turret is out of arrows! Put Arrows in a Storage Bin or carry some.",
                                 2.5, to=p)
                        self.play("error", 0.2, to=p)
                    break
                a = p.face + random.uniform(-GATLING_SPREAD, GATLING_SPREAD)
                ux, uy = math.cos(a), math.sin(a)
                x, y = t.center_x + ux * 24, t.center_y + uy * 24
                self.shots.append(Shot("arrow", x, y, ux * ARROW_SPEED, uy * ARROW_SPEED,
                                       GATLING_RANGE / ARROW_SPEED, GATLING_DAMAGE, p.id, t.layer))
                t.reload += GATLING_FIRE_EVERY
            if shots:
                self.play("laser", 0.06, at=t.position, layer=t.layer)

    # ------------------------------------------------------------------ everyone: looks
    def defense_visuals(self, dt):
        """Turrets swing their crossbow towards whatever they're aiming at (runs on clients too)."""
        for pid, sid in self.seats.items():       # gatlings face where their gunner aims
            t, p = self.structs.get(sid), self.players.get(pid)
            if t is not None and p is not None and abs(math.cos(p.face)) > 0.1:
                t.aim_left = math.cos(p.face) < 0
        for t in self.structs.values():
            if t.kind == "gatling_turret":
                tex = art_defenses.gatling(getattr(t, "aim_left", False))
                if t.texture is not tex:
                    t.texture = tex
                continue
            if t.kind != "arrow_turret":
                continue
            foe = self._turret_target(t, self.layers[t.layer])
            if foe is not None and abs(foe.center_x - t.center_x) > 6:
                t.aim_left = foe.center_x < t.center_x
            tex = art_defenses.turret(getattr(t, "aim_left", False))
            if t.texture is not tex:
                t.texture = tex

    def draw_defense_preview(self, item, ghost):
        """While placing a turret or lantern: show how far it reaches (drawn on the 3D ground)."""
        r = {"arrow_turret": TURRET_RANGE, "lantern": LANTERN_RADIUS}.get(item)
        if r:
            col = (255, 214, 120, 120) if item == "lantern" else (220, 230, 255, 110)
            x, y = ghost.center_x, ghost.center_y
            ring = getattr(self, "ground_ring", None)      # view3d.py: lies on the hills
            if ring is None:
                arcade.draw_circle_outline(x, y, r, col, 3)
                return
            ring(x, y, r, col, 3)
            if item == "arrow_turret" and self.view_layer == "over":
                # high ground: how far it reaches downhill (the average over 8 directions), if farther
                h0 = self.ground_height(x, y)
                k = sum(max(0.0, min(TURRET_HIGH_MAX, (h0 - self.ground_height(x + math.cos(a) * r, y + math.sin(a) * r))
                                      * TURRET_HIGH_K)) for a in (i * math.tau / 8 for i in range(8))) / 8
                if k > 8:
                    ring(x, y, r + k, (255, 240, 170, 90), 2)

    # ------------------------------------------------------------------ overrides of ui.UI
    def light_radius(self):
        r = super().light_radius()
        if self.view_layer == "over" and self.near_lantern(self.view_pos(), "over"):
            r = max(r, LANTERN_LIGHT)
        return r

    def context_hint(self):
        me = self.me
        if me and me.alive:
            sel = me.hotbar[me.selected]
            use = "LT" if self.use_pad else "Right-click"
            arrows = self.storage.get("arrows", 0)
            if sel == "arrow_turret":
                return f"{use}  place Arrow Turret  - shoots zombies by itself, uses Arrows from Team Storage ({arrows})"
            if sel == "gate":
                return f"{use}  place Gate  - you and your pets walk through, zombies don't"
            if sel == "lantern":
                return f"{use}  place Lantern  - zombies near it slow down, lights up the night"
            if sel == "gatling_turret":
                return f"{use}  place Gatling Turret  - only fires while someone mans it (E / B next to it)"
            key = "B" if self.use_pad else "E"
            t = self.manning(me)
            if t is not None:
                fire = "RT / A" if self.use_pad else "Hold left-click"
                return (f"GATLING TURRET   {fire}  fire     {key}  climb off     arrows: {arrows} in storage, "
                        f"{me.inv.get('arrows', 0)} yours")
            t = self.near_gatling(me)
            if t is not None:
                busy = t.sid in self.seats.values()
                return ("Gatling Turret - someone is on it" if busy else
                        f"{key}  man the Gatling Turret  ({int(100 * max(0, t.hp) / t.max_hp)}%)")
        hint = super().context_hint()
        if me and me.alive and hint.startswith(("Left-click  hit", "RT/A hit")):
            t = next((s for s in self.structs.values() if s.kind == "arrow_turret" and s.layer == me.layer
                      and dist(s.position, me.pos) < 110), None)
            if t is not None:
                n = self.storage.get("arrows", 0)
                hint = (f"Arrow Turret ({int(100 * max(0, t.hp) / t.max_hp)}%): {n} arrows in Team Storage"
                        + ("" if n else " - put Arrows in a Storage Bin!"))
        return hint

    # ------------------------------------------------------------------ the Defenses tab (Pets menu)
    def arrow_defenses(self):
        """The team's arrow-using defenses, nearest to you first."""
        me = self.me
        here = me.pos if me else (0, 0)
        return sorted((s for s in self.structs.values() if s.kind in ARROW_DEFENSES),
                      key=lambda s: (s.layer != (me.layer if me else "over"), dist(s.position, here)))

    def defense_tab_widgets(self, l, b, pw, ph):
        """Clickable things on the Defenses tab: [(rect, what, label, on), ...]."""
        on = bool(getattr(self, "auto_arrows", False))
        return [((l + 24, l + 184, b + 18, b + 56), "autoarrows", "Auto-craft: ON" if on else "Auto-craft: OFF", on)]

    def _where(self, s):
        me = self.me
        if me is None or s.layer != me.layer:
            return "on another layer"
        dx, dy = s.center_x - me.pos[0], s.center_y - me.pos[1]
        d = math.hypot(dx, dy)
        if d < 60:
            return "right here"
        k = int(((math.degrees(math.atan2(dy, dx)) + 360 + 22.5) % 360) // 45)
        return f"{int(d / 32)} m {('east', 'north-east', 'north', 'north-west', 'west', 'south-west', 'south', 'south-east')[k]}"

    def draw_defenses_tab(self, l, b, pw, ph):
        arrows = self.storage.get("arrows", 0)
        defs = self.arrow_defenses()
        top = b + ph - 92
        self.txt("df_sto", f"Team Storage: {arrows} Arrows", l + 24, top, (255, 230, 170) if arrows else (255, 140, 120),
                 14, bold=True)
        self.txt("df_n", f"{len(defs)} arrow defense{'' if len(defs) == 1 else 's'}", l + pw - 24, top,
                 (190, 190, 190), 11, anchor_x="right")
        if not defs:
            self.txt("df_none", "No arrow defenses yet.", l + pw / 2, b + ph / 2 + 20, (230, 230, 230), 18,
                     anchor_x="center", bold=True)
            self.txt("df_how", "Build an Arrow Turret or a Gatling Turret at a workbench (Build tab).",
                     l + pw / 2, b + ph / 2 - 10, (190, 190, 190), 12, anchor_x="center")
        for i, s in enumerate(defs[:DEF_ROWS]):
            rt = top - 18 - i * DEF_ROW_H
            arcade.draw_lrbt_rectangle_filled(l + 16, l + pw - 16, rt - 52, rt, (30, 36, 44, 230))
            arcade.draw_texture_rect(art.icon(s.kind), arcade.XYWH(l + 48, rt - 26, 44, 44))
            self.txt(f"df_nm{i}", ITEMS[s.kind]["name"], l + 84, rt - 22, (255, 255, 255), 14, bold=True)
            self.txt(f"df_wh{i}", self._where(s), l + 84, rt - 40, (180, 190, 200), 10)
            k = max(0.0, s.hp) / s.max_hp
            arcade.draw_lrbt_rectangle_filled(l + 300, l + 490, rt - 30, rt - 22, (40, 40, 46, 255))
            arcade.draw_lrbt_rectangle_filled(l + 300, l + 300 + 190 * k, rt - 30, rt - 22,
                                              (110, 200, 110, 255) if k > 0.5 else (230, 170, 60, 255) if k > 0.25
                                              else (222, 70, 76, 255))
            self.txt(f"df_hp{i}", f"{int(100 * k)}%", l + 500, rt - 31, (210, 210, 210), 10)
            if s.kind == "gatling_turret":
                gunner = next((self.players.get(pid) for pid, sid in self.seats.items() if sid == s.sid), None)
                status, col = ((f"Manned by {gunner.name}", (170, 230, 255)) if gunner else
                               ("Idle - only fires while someone mans it", (190, 190, 190)))
            else:
                status, col = (("Ready", (150, 230, 150)) if arrows else ("OUT OF ARROWS", (255, 120, 110)))
            self.txt(f"df_st{i}", status, l + 560, rt - 31, col, 12, bold=status.isupper())
        if len(defs) > DEF_ROWS:
            self.txt("df_more", f"+ {len(defs) - DEF_ROWS} more (nearest shown first)", l + pw - 24,
                     top - 18 - DEF_ROWS * DEF_ROW_H + 4, (190, 190, 190), 10, anchor_x="right")
        mx, my = self.mouse_screen
        rec = arrow_recipe()
        cost = ", ".join(f"{v} {ITEMS[k]['name']}" for k, v in rec["cost"].items())
        host = self.net != "client"
        for (rl, rr, rb, rtop), what, label, on in self.defense_tab_widgets(l, b, pw, ph):
            hover = rl < mx < rr and rb < my < rtop and host
            arcade.draw_lrbt_rectangle_filled(rl, rr, rb, rtop, (255, 214, 140, 90) if on else
                                              (70, 78, 90, 230) if hover else (44, 50, 60, 230))
            arcade.draw_lrbt_rectangle_outline(rl, rr, rb, rtop, (255, 214, 140) if on else (255, 255, 255, 50), 1)
            self.txt("df_btn", label, (rl + rr) / 2, rb + 13, (255, 255, 255) if host else (150, 150, 150), 12,
                     anchor_x="center", bold=on)
        self.txt("df_tip1", "Auto-craft arrows from storage: when Team Storage runs OUT of arrows, turrets craft "
                 f"{rec['n']} more", l + 200, b + 42, (210, 210, 210), 11)
        self.txt("df_tip2", (f"from {cost} in storage (only when empty, never to top up)." if host else
                             "Only the host can change this."), l + 200, b + 24, (170, 170, 170), 11)

    def click_defenses_tab(self, x, y):
        l, b, pw, ph = self.pets_layout()
        for (rl, rr, rb, rt), what, label, on in self.defense_tab_widgets(l, b, pw, ph):
            if rl < x < rr and rb < y < rt and what == "autoarrows":
                if self.net == "client":
                    self.say("Only the host can change auto-crafting.", 2)
                    return
                self.action("autoarrows", on=not on)
