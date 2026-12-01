"""Building feel: the placement preview's footprint, the "why not" of a spot you can't build on, and the short
construction animation a new building plays (it grows up out of the ground with a puff of dust).

All of it is looks only. The host still makes the building at once for the game's rules (collisions, saves,
co-op); while it plays, the real building is hidden (alpha 0) and a stand-in is drawn in its place, growing.
Each computer animates by itself: the host when someone places a building, a co-op client when a new
building turns up in the host's snapshot.

  start(game, s)          a building was just placed: play its animation (and dust) here
  rising(game, s)         is it still growing? (view3d hides it from the baked wall blocks meanwhile)
  expire(game)            at the start of a frame: buildings done growing show for real again
  draw(game, L, view)     the growing stand-ins, with the 3D camera on (view3d, after the buildings)
  footprint(game, ghost, ok)  the outline of the spot under the preview
  why_blocked(game, L, sprite) a short name for what's in the way ("a tree", "a Wood Wall", "a zombie")
"""

import math
import time

import arcade

import buildline
import shapes3d
from settings import BUILD_WALL_HEIGHT, ITEMS, TRAP_KINDS

BUILD_RISE_TIME = 0.6           # seconds a new building takes to grow up out of the ground
DUST = (190, 165, 125)


def _ease(t):
    """0..1 -> 0..1 with a small overshoot at the end (it "settles" into place)."""
    t = max(0.0, min(1.0, t))
    c = 1.4
    t -= 1.0
    return 1.0 + (c + 1.0) * t * t * t + c * t * t


def _state(game):
    r = getattr(game, "_rising", None)
    if r is None:
        r = game._rising = {}
    return r


def start(game, s):
    """`s` was just built: hide it and let draw() grow a stand-in in its place for BUILD_RISE_TIME."""
    stand_in = arcade.Sprite(s.texture, center_x=s.center_x, center_y=s.center_y, angle=s.angle)
    _state(game)[s.sid] = (s, time.perf_counter(), stand_in)
    s.alpha = 0
    for e in s.extras:          # a fire's flame and glow wait until it's built
        e.alpha = 0
    game._burst(s.center_x, s.center_y, DUST, 14, 110, 3.5, 0.6, s.layer)


def rising(game, s):
    r = getattr(game, "_rising", None)
    return bool(r) and s.sid in r and r[s.sid][0] is s


def _finish(game, s):
    if s.alpha == 0:
        s.alpha = 255
    for e in s.extras:
        e.alpha = 255
    if s.sid in game.structs:
        game._burst(s.center_x, s.center_y, DUST, 8, 70, 2.5, 0.45, s.layer)


def expire(game):
    """Buildings done growing (or gone) show for real again. Called at the start of a frame, before the
    buildings are drawn, so there's no frame where neither the stand-in nor the building shows."""
    r = getattr(game, "_rising", None)
    if not r:
        return
    now = time.perf_counter()
    for sid, (s, t0, sp) in list(r.items()):
        if now - t0 >= BUILD_RISE_TIME or game.structs.get(sid) is not s:
            del r[sid]
            _finish(game, s)


def draw(game, L, view3d_mod):
    """The stand-ins of the buildings still growing on layer L (called with the 3D camera and depth test on)."""
    r = getattr(game, "_rising", None)
    if not r:
        return
    now = time.perf_counter()
    groups = {}
    walls = []
    for sid, (s, t0, sp) in list(r.items()):
        t = min(1.0, (now - t0) / BUILD_RISE_TIME)
        if s.layer != L.name:
            continue
        k = _ease(t)
        if s.kind in view3d_mod.WALL_KINDS:
            walls.append((s, sp, max(0.05, k)))
            continue
        f = max(0.05, min(1.12, 0.25 + 0.75 * k))
        sp.scale = (s.scale_x * f, s.scale_y * f)
        sp.position = s.position
        groups.setdefault(s.kind, []).append(sp)
    if walls:
        _draw_walls(game, L, view3d_mod, walls)
    for kind, sps in groups.items():
        lst = getattr(game, "_rise_lists", {}).get(kind)
        if lst is None:
            if not hasattr(game, "_rise_lists"):
                game._rise_lists = {}
            lst = game._rise_lists[kind] = arcade.SpriteList()
        lst.clear()
        lst.extend(sps)
        if kind == "hut" or kind in view3d_mod.MESH_BUILDS:
            game.mesh(lst, kind)
            sh = shapes3d.SHAPES.get(kind)
            if sh is not None and sh.card_lift is not None:
                s0 = lst[0]
                game.stand(lst, lift=min(s0.width, s0.height) / 2 * sh.card_lift / view3d_mod.UP)
        elif kind in TRAP_KINDS:
            game.flat(lst)
        else:
            game.stand(lst)
        lst.clear()


def _draw_walls(game, L, view3d_mod, walls):
    """Wall blocks growing taller: their sides as a fresh little block, their tops lying flat on them."""
    hg = game.hill_grid(L.name)
    for s, sp, k in walls:
        h = BUILD_WALL_HEIGHT * k
        out = []
        hw, hh = s.width / 2, s.height / 2
        game._box(out, s.center_x - hw, s.center_y - hh, s.center_x + hw, s.center_y + hh, h,
                  view3d_mod.WALL_SIDES.get(s.kind, (130, 110, 90)), "sewn",
                  hg.at if hg is not None else None, view3d_mod.WALL_PATTERN.get(s.kind, 0), -s.angle)
        geo = game._block_geo(out)
        if geo is not None:
            geo.render(game._wall_prog)
        lst = getattr(game, "_rise_wall_top", None)
        if lst is None:
            lst = game._rise_wall_top = arcade.SpriteList()
        sp.position = s.position
        sp.scale = s.scale
        sp.angle = s.angle
        sp.depth = -1
        lst.clear()
        lst.append(sp)
        game.flat(lst, h, boxes=True)
        lst.clear()


def ghost_wall(game, L, view3d_mod, ghost, ok):
    """The preview of a wall: a real (tinted) block where it will stand, not a flat picture."""
    hg = game.hill_grid(L.name)
    base = view3d_mod.WALL_SIDES.get(ghost.kind, (130, 110, 90))
    tint = (120, 235, 120) if ok else (240, 100, 100)
    col = tuple(int(b * 0.35 + t * 0.65) for b, t in zip(base, tint))
    out = []
    hw, hh = ghost.width / 2, ghost.height / 2
    game._box(out, ghost.center_x - hw, ghost.center_y - hh, ghost.center_x + hw, ghost.center_y + hh,
              BUILD_WALL_HEIGHT, col, "sewn", hg.at if hg is not None else None, 0, -ghost.angle)
    geo = game._block_geo(out)
    if geo is not None:
        geo.render(game._wall_prog)
    lst = getattr(game, "_ghost_wall_top", None)
    if lst is None:
        lst = game._ghost_wall_top = arcade.SpriteList()
    ghost.depth = -1
    lst.clear()
    lst.append(ghost)
    game.flat(lst, BUILD_WALL_HEIGHT, boxes=True)
    lst.clear()


def footprint(game, ghost, ok):
    """An outline on the ground around the spot the preview will take (follows the hills)."""
    col = (130, 255, 140, 230) if ok else (255, 110, 110, 230)
    col = game.lit_col(col, ghost.center_x, ghost.center_y)
    hw, hh = ghost.width / 2 + 2, ghost.height / 2 + 2
    corners = buildline.corners(ghost.center_x, ghost.center_y, hw, hh, -ghost.angle)     # (turned pieces)
    corners.append(corners[0])
    pts = []
    n = 4                       # a few points per side, so the line lies on sloping ground
    for (ax, ay), (bx, by) in zip(corners, corners[1:]):
        for i in range(n):
            f = i / n
            pts.append((ax + (bx - ax) * f, ay + (by - ay) * f))
    pts.append(corners[-1])
    scr = [game.project(x, y, 1.5) for x, y in pts]
    if any(p is None for p in scr):
        return
    ctx = game.ctx
    depth = ctx.is_enabled(ctx.DEPTH_TEST)
    ctx.disable(ctx.DEPTH_TEST)
    game.gui.use()
    arcade.draw_line_strip(scr, col, 2)
    game.use_world3d()
    if depth:
        ctx.enable(ctx.DEPTH_TEST)


def thing_name(game, L, s):
    """A short name for something in the way."""
    if s in L.zombies:
        return "a zombie"
    if s in L.exits:
        return "a way down"
    kind = getattr(s, "kind", None)
    if kind in ITEMS:
        name = ITEMS[kind]["name"]
    elif kind:
        name = str(kind).replace("_", " ")
    else:
        return "something"
    return ("an " if name[:1].lower() in "aeiou" else "a ") + name


def reach_clamp(px, py, mx, my, reach):
    """Pull an aim point that's out of reach back along the line to the player, to just inside reach."""
    dx, dy = mx - px, my - py
    d = math.hypot(dx, dy)
    if d <= reach or d < 1e-6:
        return mx, my
    f = reach / d
    return px + dx * f, py + dy * f
