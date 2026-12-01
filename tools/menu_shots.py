"""
tools/menu_shots.py - screenshots of every menu players use, for checking text overlap without playing.

    python3 tools/menu_shots.py OUTDIR [--only name1,name2] [--sizes 1100x720,960x600,1650x1080]

Starts a real game (hidden window, temp config/saves - your real ones are not touched), fills the backpack
with lots of items, builds every crafting station (and an Anvil and storage) next to the survivor, wears
some worn gear, then saves one PNG per screen and window size: OUTDIR/<size>/<screen>.png.

The layout is drawn at 1100 x 720 and scaled to the window, so the extra sizes mostly check that text still
fits once fonts are scaled (and that the wider / narrower window keeps everything on screen).
"""
import os
import random
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

SIZES = ((1100, 720), (960, 600), (1650, 1080))


def frames(g, n=3):
    for _ in range(n):
        g.dispatch_events()
        g.on_update(1 / 30)


def snap(g, path):
    import arcade
    g.clear()
    g.on_draw()
    arcade.get_image(0, 0, *g.get_size()).save(path)
    print("saved", path)


def stock(g):
    """A mid/late-game backpack, stations all around, worn gear on."""
    from settings import ITEMS
    me = g.me
    rng = random.Random(3)
    for it in ITEMS:
        if rng.random() < 0.7:
            g.give(me, it, rng.randint(1, 40))
    for it in [k for k in ("wood", "stone", "fiber", "iron_ingot", "coal", "berries", "arrows") if k in ITEMS]:
        g.give(me, it, 99)
    x, y = me.sprite.center_x, me.sprite.center_y
    kinds = ["campfire", "workbench", "furnace", "storage", "anvil"]
    for k in ("loom", "kiln", "smokehouse", "altar", "tanning_rack", "forge"):
        if k in ITEMS:
            kinds.append(k)
    for i, k in enumerate(kinds):
        try:
            g.add_structure(k, x - 140 + (i % 4) * 70, y + 70 + (i // 4) * 70)
        except Exception as e:          # noqa: BLE001 - a missing kind shouldn't stop the shots
            print("menu_shots: no", k, e)
    for k in ("wood", "stone", "iron_ingot", "berries"):
        g.storage[k] = 250
    try:
        for slot, it in (("head", "iron_helmet"), ("body", "iron_armor")):
            if it in ITEMS:
                me.equip[slot] = it
        if hasattr(me, "wear"):
            for it in list(me.inv)[:12]:
                me.wear[it] = 3
    except Exception as e:              # noqa: BLE001
        print("menu_shots: gear", e)
    frames(g, 4)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    out = os.path.abspath(args[0])
    only = None
    if "--only" in sys.argv:
        only = set(sys.argv[sys.argv.index("--only") + 1].split(","))
    sizes = SIZES
    if "--sizes" in sys.argv:
        sizes = [tuple(int(v) for v in s.split("x")) for s in sys.argv[sys.argv.index("--sizes") + 1].split(",")]
    tmp = tempfile.mkdtemp()
    os.chdir(tmp)
    random.seed(7)
    import main as game_main
    import progress
    import savegame
    from settings import CRAFT_TABS
    game_main.CONFIG = os.path.join(tmp, "config.json")
    progress.ACH_FILE = os.path.join(tmp, "achievements.json")
    savegame.SAVE_DIR = os.path.join(tmp, "saves")
    g = game_main.LastLight()
    g.my_name = "Shot"

    def want(name):
        return only is None or name in only

    for w, h in sizes:
        g.set_size(w, h)
        try:
            g.on_resize(w, h)
        except Exception:               # noqa: BLE001
            pass
        d = os.path.join(out, f"{w}x{h}")
        os.makedirs(d, exist_ok=True)

        # ---- title screens
        if g.state != "title":
            try:
                g.leave_game()
            except Exception as e:      # noqa: BLE001
                print("menu_shots: leave", e)
        g.state = "title"
        for menu in ("main", "diff", "gfx", "load", "join", "local", "ach"):
            if not want("title_" + menu):
                continue
            g.menu, g.menu_sel, g.menu_note = menu, 0, ""
            frames(g, 2)
            try:
                snap(g, os.path.join(d, f"title_{menu}.png"))
            except Exception as e:      # noqa: BLE001
                print("menu_shots: title", menu, e)

        # ---- in a game
        g.start_host(None)
        g.end_intro()
        g.intro = None
        frames(g, 6)
        stock(g)
        me = g.me

        if want("hud"):
            g.ui_open = None
            snap(g, os.path.join(d, "hud.png"))
        if want("pause"):
            g.paused = True
            frames(g, 1)
            snap(g, os.path.join(d, "pause.png"))
            g.paused = False

        # backpack: every craft tab, every inventory tab, the scrap / repair modes, a tooltip, a message on top
        g.ui_open = "inv"
        tabs = list(CRAFT_TABS)
        for i, tab in enumerate(tabs):
            if want("inv_craft_" + str(tab)):
                g.craft_tab = i
                frames(g, 1)
                snap(g, os.path.join(d, f"inv_craft_{i}_{tab}.png"))
        g.craft_tab = 0
        if hasattr(g, "set_inv_tab"):
            import invorder
            for i, tab in enumerate(invorder.TABS):
                name = tab[0] if isinstance(tab, (tuple, list)) else tab
                if want("inv_tab_" + str(name)):
                    g.set_inv_tab(i)
                    frames(g, 1)
                    snap(g, os.path.join(d, f"inv_tab_{i}_{name}.png"))
            g.set_inv_tab(0)
        slots = g.inv_slots() if hasattr(g, "inv_slots") else []
        if slots and want("inv_tooltip"):
            it, (l, r, b, t) = slots[0]
            g.mouse_screen = ((l + r) / 2, (b + t) / 2)
            try:
                g.on_mouse_motion((l + r) / 2, (b + t) / 2, 0, 0)
            except Exception:           # noqa: BLE001
                pass
            frames(g, 1)
            snap(g, os.path.join(d, "inv_tooltip.png"))
        if want("inv_scrap"):
            g.scrap_mode = True
            frames(g, 1)
            snap(g, os.path.join(d, "inv_scrap.png"))
            g.scrap_mode = False
        if want("inv_repair"):
            g.repair_mode = True
            frames(g, 1)
            snap(g, os.path.join(d, "inv_repair.png"))
            g.repair_mode = False
        if want("inv_message"):
            g.say("Scrap Iron Sword for 2 Iron Ingot, 1 Wood? Press again to confirm.", 5, to=me)
            frames(g, 1)
            snap(g, os.path.join(d, "inv_message.png"))
        if want("inv_pad"):
            g.use_pad = True
            frames(g, 1)
            snap(g, os.path.join(d, "inv_pad.png"))
            g.use_pad = False

        # storage
        if want("storage"):
            g.ui_open = "storage"
            frames(g, 1)
            snap(g, os.path.join(d, "storage.png"))
        if want("storage_message"):
            g.ui_open = "storage"
            g.say("You searched the Old Cabin: 3 Iron Ingot, 2 Rope, 1 Honey Salve.", 5, to=me,
                  loot=[("iron_ingot", 3), ("rope", 2), ("honey_salve", 1)])
            frames(g, 1)
            snap(g, os.path.join(d, "storage_message.png"))
        g.ui_open = None

        # dead
        if want("dead"):
            me.alive = False
            me.respawn_t = 5
            frames(g, 1)
            snap(g, os.path.join(d, "dead.png"))
            me.alive = True
            me.respawn_t = 0

        # summary after leaving
        if want("title_summary"):
            try:
                g.leave_game()
                g.state = "title"
                frames(g, 2)
                snap(g, os.path.join(d, "title_summary.png"))
            except Exception as e:      # noqa: BLE001
                print("menu_shots: summary", e)
        elif g.state != "title":
            try:
                g.leave_game()
            except Exception:           # noqa: BLE001
                pass


if __name__ == "__main__":
    main()
