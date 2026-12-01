"""
hotbars.py - several hotbars per player, and switching between them.

Everyone starts with three: Consumables (food & drink fill themselves in), Weapons (weapons, tools and
throwables fill themselves in) and Custom (the classic hotbar: whatever you put there). Make as many more
as you like ("Custom 1", "Custom 2", ...), rename them (a boss loadout, mining, the tundra...), switch any
off so cycling skips it, or delete the ones you made.

    p.hotbars   [{"name", "on", "user", "auto", "slots"}, ...]   every bar (saved; the host owns them)
    p.hb_active which one is in use. p.hotbar (main.py) is always that bar's slot list, so all the old
                code that reads or changes p.hotbar keeps working.

Switching: tap View (controller) or H (keyboard) for the next bar that's on; hold it for a wheel and pick
with the right stick / mouse. A strip at the top of the screen shows for a moment where you are.
The Hotbars tab in the Pets menu (P / D-pad up) does the rest. The pure helpers at the top are tested in
test_hotbars.py.
"""
import math
import time

import arcade

import art
import pets
import ui
from settings import *

# (name, auto) - "auto" says which kinds of item drop into the bar by themselves when you first get them
DEFAULT_BARS = (("Consumables", "food"), ("Weapons", "gear"), ("Custom", None))
DEFAULT_ACTIVE = 2          # start on Custom: the hotbar as it always was
AUTO_KINDS = {"food": ("food",), "gear": ("weapon", "tool", "throw")}
NOT_ON_BARS = ("material", "armor", "petarmor")


# ------------------------------------------------------------------ pure helpers (no game needed)
def new_bar(name, auto=None, user=False, slots=None):
    s = list(slots or [])[:HOTBAR_SLOTS]
    return {"name": name, "on": True, "user": user, "auto": auto, "slots": s + [None] * (HOTBAR_SLOTS - len(s))}


def defaults():
    return [new_bar(n, a) for n, a in DEFAULT_BARS]


def fits(bar, item):
    """Does this item drop into the bar by itself?"""
    return bool(bar["auto"]) and ITEMS[item]["kind"] in AUTO_KINDS.get(bar["auto"], ())


def autofill(bars, item):
    """A new kind of item turned up: put it in every auto bar it belongs in (if there's a free slot)."""
    if item not in ITEMS:
        return
    for bar in bars:
        if fits(bar, item) and item not in bar["slots"] and None in bar["slots"]:
            bar["slots"][bar["slots"].index(None)] = item


def fill_from(bars, inv):
    for item in inv:
        autofill(bars, item)


def forget(bars, item):
    """You ran out of something: it leaves every bar."""
    for bar in bars:
        bar["slots"] = [None if s == item else s for s in bar["slots"]]


def clear_all(bars):
    for bar in bars:
        bar["slots"] = [None] * HOTBAR_SLOTS


def next_name(bars):
    used = {b["name"] for b in bars}
    n = 1
    while f"Custom {n}" in used:
        n += 1
    return f"Custom {n}"


def enabled(bars):
    return [i for i, b in enumerate(bars) if b["on"]]


def step(bars, active, d=1):
    """The next bar that's switched on, going round."""
    n = len(bars)
    for k in range(1, n + 1):
        i = (active + d * k) % n
        if bars[i]["on"]:
            return i
    return active


def toggle(bars, active, i):
    """Switch bar i on / off. The last bar that's on stays on. Returns the (maybe new) active bar."""
    if not 0 <= i < len(bars):
        return active
    if bars[i]["on"] and len(enabled(bars)) <= 1:
        return active
    bars[i]["on"] = not bars[i]["on"]
    if i == active and not bars[i]["on"]:
        active = step(bars, active)
    return active


def delete(bars, active, i):
    """Delete a bar you made (the three starting ones stay). Returns the new active bar."""
    if not 0 <= i < len(bars) or not bars[i]["user"] or len(bars) <= 1:
        return active
    del bars[i]
    if not enabled(bars):
        bars[0]["on"] = True
    if i < active or active >= len(bars):
        active = max(0, active - 1)
    if not bars[active]["on"]:
        active = step(bars, active)
    return active


def pack(bars):
    """For the network and save files."""
    return [[b["name"], int(b["on"]), int(b["user"]), b["auto"] or "", list(b["slots"])] for b in bars]


def unpack(data, fallback_slots=None):
    """Read pack() back, checking everything. Bad / missing data -> the three starting bars."""
    bars = []
    for row in data or []:
        try:
            name, on, user, auto, slots = row
        except (TypeError, ValueError):
            continue
        name = pets.clean_name(name) or "Hotbar"
        slots = [s if s in ITEMS else None for s in (slots or [])][:HOTBAR_SLOTS]
        bar = new_bar(name, auto if auto in AUTO_KINDS else None, bool(user), slots)
        bar["on"] = bool(on)
        bars.append(bar)
    if not bars:
        bars = defaults()
        if fallback_slots is not None:       # an older save: its one hotbar becomes "Custom"
            s = [i if i in ITEMS else None for i in fallback_slots][:HOTBAR_SLOTS]
            bars[DEFAULT_ACTIVE]["slots"] = s + [None] * (HOTBAR_SLOTS - len(s))
    if not enabled(bars):
        bars[0]["on"] = True
    return bars


def clamp_active(bars, active):
    try:
        active = int(active)
    except (TypeError, ValueError):
        active = DEFAULT_ACTIVE
    active = max(0, min(len(bars) - 1, active))
    return active if bars[active]["on"] else step(bars, active)


def wheel_pick(bars, dx, dy, current):
    """Which switched-on bar a stick / mouse direction points at (first one straight up, then clockwise)."""
    on = enabled(bars)
    if not on or math.hypot(dx, dy) < 0.35:
        return current
    ang = math.atan2(dx, dy) % (2 * math.pi)          # 0 = up, clockwise
    k = int((ang + math.pi / len(on)) // (2 * math.pi / len(on))) % len(on)
    return on[k]


# ------------------------------------------------------------------ the game side
class Hotbars:
    HB_ROWS, HB_ROW_H = 8, 56
    hb_scroll = 0

    def hotbar_add_auto(self, p, item):
        autofill(p.hotbars, item)

    # --- host (checked) - clients ask with action("hb", op=...)
    def hotbar_action(self, p, kw):
        op = kw.get("op")
        bars = p.hotbars
        try:
            i = int(kw.get("i", -1))
        except (TypeError, ValueError):
            i = -1
        if op == "cycle":
            p.hb_active = step(bars, p.hb_active, -1 if kw.get("d") == -1 else 1)
        elif op == "pick" and 0 <= i < len(bars) and bars[i]["on"]:
            p.hb_active = i
        elif op == "toggle":
            p.hb_active = toggle(bars, p.hb_active, i)
        elif op == "new" and len(bars) < 99:
            bars.append(new_bar(next_name(bars), user=True))
        elif op == "delete":
            p.hb_active = delete(bars, p.hb_active, i)
        elif op == "rename" and 0 <= i < len(bars):
            name = pets.clean_name(kw.get("name", ""))
            if name:
                bars[i]["name"] = name

    # --- switching (keyboard H / controller View): tap = next, hold = wheel
    def hb_press(self, p, pad=False):
        p.hb_hold = time.monotonic()
        p.hb_by_pad = pad
        p.hb_wheel = p.hb_active

    def hb_holding(self, p):
        t = getattr(p, "hb_hold", None)
        return t is not None and time.monotonic() - t >= HOTBAR_WHEEL_HOLD

    def hb_aim(self, p, dx, dy):
        if self.hb_holding(p):
            p.hb_wheel = wheel_pick(p.hotbars, dx, dy, getattr(p, "hb_wheel", p.hb_active))

    def hb_release(self, p):
        if getattr(p, "hb_hold", None) is None:
            return
        held = self.hb_holding(p)
        p.hb_hold = None
        if held:
            if p.hb_wheel != p.hb_active:
                self.action("hb", op="pick", i=p.hb_wheel)
        else:
            self.action("hb", op="cycle", d=1)

    # --- HUD: the strip at the top when you switch, and the wheel while holding
    def draw_hotbar_switch(self, me):
        W, H = ui.W, ui.H
        if getattr(me, "_hb_seen", None) != me.hb_active:
            if getattr(me, "_hb_seen", None) is not None:
                me.hb_flash = time.monotonic() + HOTBAR_RING_T
            me._hb_seen = me.hb_active
        bars = me.hotbars
        if self.hb_holding(me):
            if not getattr(me, "hb_by_pad", False):          # keyboard: the mouse points at a bar
                mx, my = self.mouse_screen
                self.hb_aim(me, (mx - W / 2) / 90, (my - H / 2 - 20) / 90)
            self._draw_hb_wheel(me, W, H)
            return
        left = getattr(me, "hb_flash", 0) - time.monotonic()
        if left <= 0:
            return
        a = min(1.0, left / 0.3)
        on = enabled(bars)
        y = H - 78 if W >= 800 else H - 30          # under the materials panel
        w = 120 if W >= 800 else 84
        most = max(3, int((W - 40) // w))
        if len(on) > most:                          # lots of bars: the ones around the one in use
            k = on.index(me.hb_active) if me.hb_active in on else 0
            first = max(0, min(len(on) - most, k - most // 2))
            on = on[first:first + most]
        x0 = W / 2 - len(on) * w / 2
        for k, i in enumerate(on):
            l = x0 + k * w
            cur = i == me.hb_active
            arcade.draw_lrbt_rectangle_filled(l + 3, l + w - 3, y - 12, y + 12,
                                              (255, 214, 140, int(200 * a)) if cur else (20, 24, 30, int(170 * a)))
            self.txt(f"hbr{k}", bars[i]["name"], l + w / 2, y - 5, (30, 24, 16, int(255 * a)) if cur else
                     (220, 220, 220, int(200 * a)), 11 if W >= 800 else 9, anchor_x="center", bold=cur)

    def _draw_hb_wheel(self, me, W, H):
        bars, on = me.hotbars, enabled(me.hotbars)
        cx, cy, r = W / 2, H / 2 + 20, 130 + max(0, len(on) - 6) * 16
        arcade.draw_circle_filled(cx, cy, r + 60, (10, 12, 16, 170))
        arcade.draw_circle_outline(cx, cy, r + 60, (255, 214, 140, 120), 2)
        sel = getattr(me, "hb_wheel", me.hb_active)
        for k, i in enumerate(on):
            ang = 2 * math.pi * k / len(on)
            x, y = cx + math.sin(ang) * r, cy + math.cos(ang) * r
            pick = i == sel
            arcade.draw_lrbt_rectangle_filled(x - 62, x + 62, y - 15, y + 15,
                                              (255, 214, 140, 230) if pick else (36, 42, 52, 230))
            if i == me.hb_active:
                arcade.draw_lrbt_rectangle_outline(x - 62, x + 62, y - 15, y + 15, (255, 255, 255, 180), 2)
            self.txt(f"hbw{k}", bars[i]["name"], x, y - 5, (30, 24, 16) if pick else (230, 230, 230), 12,
                     anchor_x="center", bold=pick)
        how = "R-stick to pick, let go of VIEW" if self.use_pad else "point the mouse, let go of H"
        self.txt("hbw_how", how, cx, cy - r - 80, (220, 220, 220), 11, anchor_x="center")

    # --- the Hotbars tab in the Pets menu
    def hb_shown(self):
        bars = self.me.hotbars
        most = max(0, len(bars) - self.HB_ROWS)
        self.hb_scroll = max(0, min(most, self.hb_scroll))
        return list(enumerate(bars))[self.hb_scroll:self.hb_scroll + self.HB_ROWS]

    def hb_widgets(self, l, b, pw, ph):
        """[(rect, what, index, label, on), ...]"""
        top = b + ph - 92
        out = []
        for k, (i, bar) in enumerate(self.hb_shown()):
            rt = top - 14 - k * self.HB_ROW_H
            yb, yt = rt - 40, rt - 12
            out.append(((l + pw - 404, l + pw - 324, yb, yt), "use", i, "In use" if i == self.me.hb_active else "Use",
                        i == self.me.hb_active))
            out.append(((l + pw - 316, l + pw - 236, yb, yt), "toggle", i, "ON" if bar["on"] else "OFF", bar["on"]))
            out.append(((l + pw - 228, l + pw - 132, yb, yt), "rename", i, "Rename", False))
            if bar["user"]:
                out.append(((l + pw - 124, l + pw - 32, yb, yt), "delete", i,
                            "Sure?" if self.scrap_armed(("hb", i)) else "Delete", self.scrap_armed(("hb", i))))
        out.append(((l + 24, l + 190, b + 16, b + 48), "new", -1, "+ New hotbar", False))
        if len(self.me.hotbars) > self.HB_ROWS:
            out.append(((l + 200, l + 250, b + 16, b + 48), "up", -1, "Up", False))
            out.append(((l + 256, l + 316, b + 16, b + 48), "down", -1, "Down", False))
        return out

    def draw_hotbars_tab(self, l, b, pw, ph):
        me = self.me
        bars = me.hotbars
        top = b + ph - 92
        self.txt("hb_t", f"YOUR HOTBARS   {len(enabled(bars))} on / {len(bars)}", l + 24, top, (255, 230, 170), 14,
                 bold=True)
        how = "tap VIEW: next   hold VIEW: wheel" if self.use_pad else "tap H: next   hold H: wheel"
        self.txt("hb_how", how, l + pw - 24, top, (190, 190, 190), 11, anchor_x="right")
        mx, my = self.mouse_screen
        renaming = isinstance(self.pet_rename, tuple) and self.pet_rename[0] == "hb"
        for k, (i, bar) in enumerate(self.hb_shown()):
            rt = top - 14 - k * self.HB_ROW_H
            arcade.draw_lrbt_rectangle_filled(l + 16, l + pw - 16, rt - 50, rt, (30, 36, 44, 230) if bar["on"] else
                                              (26, 28, 32, 200))
            if renaming and self.pet_rename[1] == i:
                caret = "_" if int(self.flame_t * 2) % 2 == 0 else " "
                arcade.draw_lrbt_rectangle_filled(l + 24, l + 250, rt - 30, rt - 6, (60, 70, 60, 255))
                arcade.draw_lrbt_rectangle_outline(l + 24, l + 250, rt - 30, rt - 6, (255, 230, 150), 2)
                self.txt(f"hbn{k}", self.rename_text + caret, l + 30, rt - 24, (255, 255, 255), 14, bold=True)
            else:
                col = (255, 255, 255) if bar["on"] else (150, 150, 150)
                self.txt(f"hbn{k}", bar["name"], l + 28, rt - 24, col, 14, bold=i == me.hb_active)
                kind = {"food": "fills with food", "gear": "fills with weapons & tools"}.get(bar["auto"],
                                                                                           "yours to fill")
                self.txt(f"hbk{k}", kind, l + 28, rt - 42, (160, 170, 180), 9)
            for s, it in enumerate(bar["slots"]):            # the bar's items, small
                x = l + 268 + s * 34
                arcade.draw_lrbt_rectangle_filled(x, x + 30, rt - 44, rt - 14, (18, 22, 28, 230))
                if it:
                    arcade.draw_texture_rect(art.icon(it), arcade.XYWH(x + 15, rt - 29, 24, 24))
        for (rl, rr, rb, rt), what, i, label, on in self.hb_widgets(l, b, pw, ph):
            hover = rl < mx < rr and rb < my < rt and not renaming
            red = what == "delete"
            arcade.draw_lrbt_rectangle_filled(rl, rr, rb, rt, ((190, 60, 50, 240) if on else (110, 60, 60, 230)
                                                               if hover else (64, 44, 48, 230)) if red else
                                              (255, 214, 140, 90) if on else (70, 78, 90, 230) if hover else
                                              (44, 50, 60, 230))
            arcade.draw_lrbt_rectangle_outline(rl, rr, rb, rt, (255, 214, 140) if on and not red else
                                               (255, 255, 255, 50), 1)
            self.txt(f"hbb{what}{i}", label, (rl + rr) / 2, rb + 9, (255, 255, 255), 11, anchor_x="center", bold=on)
        if len(bars) > self.HB_ROWS:
            self.txt("hb_more", f"{self.hb_scroll + 1}-{min(len(bars), self.hb_scroll + self.HB_ROWS)} of {len(bars)}",
                     l + 326, b + 26, (255, 214, 140), 10)
        self.txt("hb_tip", "Off = skipped when switching.  The first two fill themselves as you find things.",
                 l + pw - 24, b + 26, (190, 190, 190), 10, anchor_x="right")
        if renaming:
            self.draw_name_keyboard()

    def click_hotbars_tab(self, x, y):
        l, b, pw, ph = self.pets_layout()
        for (rl, rr, rb, rt), what, i, label, on in self.hb_widgets(l, b, pw, ph):
            if not (rl < x < rr and rb < y < rt):
                continue
            if what == "use":
                self.action("hb", op="pick", i=i)
            elif what == "toggle":
                self.action("hb", op="toggle", i=i)
            elif what == "rename":
                self.start_rename(("hb", i), self.me.hotbars[i]["name"])
            elif what == "new":
                self.action("hb", op="new")
            elif what == "up":
                self.hb_scroll -= self.HB_ROWS
            elif what == "down":
                self.hb_scroll += self.HB_ROWS
            elif what == "delete":                    # press twice
                if self.scrap_armed(("hb", i)):
                    self.disarm_scrap()
                    self.action("hb", op="delete", i=i)
                else:
                    self.arm_scrap(("hb", i))
            return
