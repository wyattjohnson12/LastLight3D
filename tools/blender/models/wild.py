"""Wild Friends (2.3, settings.ANIMALS / wildfriends.py): horse, elk, fox, bear, salamander, owl, turtle.
(The goat is in highlands.py.) Colours come from the top-down sprites in art_wild.py. They can all be pets, so
each has the optional "pet_armor" coat. Mounts have a "seat" attachment point where the rider sits."""
from lowpoly import Model, eyes, glow, mat, quad_legs, shade

from animals import pet_armor  # noqa: E402  (same folder; build_all puts it on sys.path)

DARK_EYE = (30, 20, 20)


def horse():
    M = Model("horse", {"anim": {"stride": 0.55, "bob": 0.05, "nod": 0.08, "wag": 0.35},
                        "stride_len": 1.9, "height": 1.75})
    coat, legc, mane, hoof, muzz = (150, 98, 58), (120, 78, 46), (58, 40, 30), (40, 30, 24), (176, 124, 86)
    b = M.part("body", (0, 0, 1.05), "body")
    b.ball((-0.05, 0, 1.05), (0.68, 0.26, 0.28), mat(coat), segs=9, rings=5)
    b.ball((0.32, 0, 1.08), (0.3, 0.26, 0.3), mat(shade(coat, 1.05)), segs=8, rings=5)      # chest
    b.ball((-0.42, 0, 1.08), (0.3, 0.27, 0.28), mat(shade(coat, 0.95)), segs=8, rings=5)    # rump
    b.limb((0.45, 0, 1.15), (0.72, 0, 1.6), 0.16, 0.11, mat(coat), segs=7)                  # long neck
    for k in range(6):          # the mane down the back of the neck
        x, z = 0.42 + k * 0.055, 1.28 + k * 0.07
        b.limb((x, 0, z), (x - 0.1, 0, z + 0.08), 0.045, 0.01, mat(mane), segs=4, flat=0.45)
    b.box((-0.02, 0, 1.33), (0.34, 0.5, 0.05), mat((96, 60, 36)))                           # saddle blanket
    h = M.part("head", (0.72, 0, 1.6), "head")
    h.ball((0.8, 0, 1.64), (0.15, 0.1, 0.12), mat(shade(coat, 1.05)), segs=7, rings=5)
    h.limb((0.86, 0, 1.6), (1.08, 0, 1.46), 0.09, 0.07, mat(muzz), segs=6)                  # long face
    for side in (1, -1):
        h.ball((1.09, side * 0.035, 1.46), 0.015, mat((40, 26, 20)), segs=4, rings=3)      # nostrils
        h.limb((0.76, side * 0.06, 1.74), (0.73, side * 0.08, 1.86), 0.035, 0.0, mat(coat), segs=4, flat=0.5)
    h.limb((0.74, 0, 1.75), (0.82, 0, 1.68), 0.05, 0.02, mat(mane), segs=4, flat=0.5)        # forelock
    eyes(h, 0.86, 0.085, 1.68, 0.02, mat(DARK_EYE), M=M)
    t = M.part("tail", (-0.7, 0, 1.15), "tail")
    t.limb((-0.7, 0, 1.15), (-0.86, 0, 0.86), 0.08, 0.07, mat(mane), segs=6)
    t.limb((-0.86, 0, 0.86), (-0.9, 0, 0.55), 0.07, 0.02, mat(shade(mane, 1.1)), segs=6)
    quad_legs(M, 0.42, -0.45, 0.15, 0.95, 0.075, 0.042, mat(legc), hoof_m=mat(hoof))
    pet_armor(M, -0.05, 1.28, 0.42, 0.25, 0.12)
    M.attach("seat", (-0.02, 0, 1.36), "body")
    M.attach("mouth", (1.08, 0, 1.44), "head")
    return M


def elk():
    M = Model("elk", {"anim": {"stride": 0.5, "bob": 0.05, "nod": 0.07, "wag": 0.25},
                      "stride_len": 1.9, "height": 2.2})
    coat, neck, rump, legc, hoof, antler = ((122, 92, 64), (84, 62, 44), (226, 212, 186), (70, 52, 36),
                                            (40, 30, 24), (226, 210, 180))
    b = M.part("body", (0, 0, 1.1), "body")
    b.ball((-0.05, 0, 1.1), (0.7, 0.3, 0.3), mat(coat), segs=9, rings=5)
    b.ball((0.34, 0, 1.12), (0.34, 0.3, 0.34), mat(neck), segs=8, rings=5, jitter=0.015, seed=4)   # shaggy front
    b.ball((-0.6, 0, 1.12), (0.18, 0.24, 0.22), mat(rump), segs=7, rings=4)                    # pale rump
    b.limb((0.48, 0, 1.2), (0.76, 0, 1.6), 0.2, 0.13, mat(neck), segs=7)                       # thick neck
    b.box((-0.02, 0, 1.4), (0.34, 0.54, 0.05), mat((140, 50, 40)))                             # saddle blanket
    h = M.part("head", (0.76, 0, 1.6), "head")
    h.ball((0.84, 0, 1.64), (0.16, 0.11, 0.12), mat(shade(coat, 1.05)), segs=7, rings=5)
    h.limb((0.9, 0, 1.6), (1.12, 0, 1.5), 0.09, 0.07, mat(shade(coat, 1.1)), segs=6)          # snout
    h.ball((1.13, 0, 1.5), 0.04, mat((40, 30, 26)), segs=5, rings=3)
    for side in (1, -1):
        h.limb((0.8, side * 0.08, 1.74), (0.74, side * 0.2, 1.8), 0.045, 0.012, mat(coat), segs=4, flat=0.4)
        # big branching antlers: a main beam sweeping back with four tines
        a0, a1, a2, a3 = ((0.82, side * 0.06, 1.76), (0.74, side * 0.22, 2.02), (0.56, side * 0.36, 2.22),
                          (0.38, side * 0.44, 2.36))
        h.limb(a0, a1, 0.03, 0.026, mat(antler), segs=5)
        h.limb(a1, a2, 0.026, 0.02, mat(antler), segs=5)
        h.limb(a2, a3, 0.02, 0.008, mat(antler), segs=5)
        for p, q in ((a1, (0.92, side * 0.26, 2.12)), ((0.66, side * 0.3, 2.13), (0.74, side * 0.42, 2.34)),
                     (a2, (0.6, side * 0.5, 2.38))):
            h.limb(p, q, 0.016, 0.004, mat(antler), segs=4)
    eyes(h, 0.92, 0.09, 1.68, 0.022, mat(DARK_EYE), M=M)
    t = M.part("tail", (-0.74, 0, 1.18), "tail")
    t.limb((-0.74, 0, 1.18), (-0.8, 0, 1.06), 0.05, 0.03, mat(rump), segs=5, flat=0.7)
    quad_legs(M, 0.44, -0.46, 0.16, 1.0, 0.08, 0.045, mat(legc), hoof_m=mat(hoof))
    pet_armor(M, -0.05, 1.34, 0.44, 0.28, 0.12)
    M.attach("seat", (-0.02, 0, 1.43), "body")
    M.attach("mouth", (1.12, 0, 1.48), "head")
    return M


def fox():
    M = Model("fox", {"anim": {"stride": 0.65, "bob": 0.04, "nod": 0.07, "wag": 0.7, "lunge": 0.3},
                      "stride_len": 0.9, "height": 0.6})
    fur, legc, belly, tip, ear = (214, 112, 46), (60, 40, 30), (244, 236, 222), (248, 242, 232), (60, 36, 26)
    b = M.part("body", (0, 0, 0.36), "body")
    b.ball((-0.04, 0, 0.36), (0.32, 0.12, 0.13), mat(fur), segs=8, rings=5)
    b.ball((0.16, 0, 0.38), (0.15, 0.13, 0.15), mat(shade(fur, 1.04)), segs=8, rings=5)
    b.ball((0.18, 0, 0.32), (0.1, 0.09, 0.08), mat(belly), segs=6, rings=4)                 # white chest
    b.limb((0.2, 0, 0.42), (0.32, 0, 0.52), 0.09, 0.07, mat(fur), segs=6)                   # neck
    h = M.part("head", (0.32, 0, 0.52), "head")
    h.ball((0.38, 0, 0.55), (0.1, 0.095, 0.085), mat(shade(fur, 1.05)), segs=7, rings=5)
    h.limb((0.44, 0, 0.53), (0.6, 0, 0.5), 0.05, 0.02, mat(belly), segs=6)                  # pale pointed muzzle
    h.ball((0.6, 0, 0.5), 0.02, mat((30, 20, 20)), segs=5, rings=3)
    for side in (1, -1):        # big pointed ears with black backs
        h.limb((0.36, side * 0.05, 0.62), (0.33, side * 0.085, 0.77), 0.048, 0.0, mat(ear), segs=4, flat=0.45)
    eyes(h, 0.47, 0.048, 0.58, 0.015, mat(DARK_EYE), M=M)
    t = M.part("tail", (-0.34, 0, 0.4), "tail")   # huge bushy tail, white tip
    t.limb((-0.34, 0, 0.4), (-0.6, 0, 0.33), 0.06, 0.1, mat(fur), segs=7)
    t.limb((-0.6, 0, 0.33), (-0.76, 0, 0.27), 0.1, 0.03, mat(tip), segs=7)
    quad_legs(M, 0.18, -0.24, 0.075, 0.3, 0.04, 0.025, mat(legc), knee=-0.015)
    pet_armor(M, -0.04, 0.46, 0.22, 0.13, 0.06)
    M.attach("mouth", (0.6, 0, 0.48), "head")
    return M


def bear():
    M = Model("bear", {"anim": {"stride": 0.45, "bob": 0.05, "nod": 0.06, "wag": 0.1, "lunge": 0.45, "jaw": 0.4},
                       "stride_len": 1.3, "height": 1.35})
    fur, legc, muzz, nose = (104, 72, 48), (76, 52, 34), (168, 128, 92), (30, 22, 20)
    b = M.part("body", (0, 0, 0.8), "body")
    b.ball((-0.1, 0, 0.8), (0.66, 0.38, 0.4), mat(fur), segs=9, rings=6, jitter=0.02, seed=9)
    b.ball((0.26, 0, 0.96), (0.32, 0.34, 0.32), mat(shade(fur, 1.08)), segs=8, rings=5)     # shoulder hump
    h = M.part("head", (0.55, 0, 0.92), "head")
    h.ball((0.68, 0, 0.92), (0.22, 0.2, 0.19), mat(shade(fur, 1.04)), segs=8, rings=5)
    h.limb((0.8, 0, 0.88), (0.98, 0, 0.84), 0.11, 0.08, mat(muzz), segs=6)                  # muzzle
    h.ball((0.99, 0, 0.86), 0.04, mat(nose), segs=5, rings=3)
    for side in (1, -1):
        h.ball((0.6, side * 0.15, 1.1), (0.05, 0.03, 0.06), mat(shade(fur, 0.85)), segs=6, rings=4)   # round ears
    eyes(h, 0.84, 0.1, 0.98, 0.022, mat(DARK_EYE), M=M)
    j = M.part("jaw", (0.8, 0, 0.8), "jaw")
    j.box((0.9, 0, 0.78), (0.18, 0.12, 0.05), mat(shade(muzz, 0.9)))
    t = M.part("tail", (-0.74, 0, 0.86), "tail")
    t.ball((-0.76, 0, 0.86), 0.07, mat(fur), segs=6, rings=4)
    quad_legs(M, 0.32, -0.42, 0.2, 0.62, 0.12, 0.1, mat(legc))
    for nm, x, y in (("leg_fl", 0.32, 0.2), ("leg_fr", 0.32, -0.2), ("leg_bl", -0.42, 0.2), ("leg_br", -0.42, -0.2)):
        next(p for p in M.parts if p.name == nm).box((x + 0.05, y, 0.03), (0.2, 0.15, 0.06), mat(shade(legc, 0.9)))         # big paws
    pet_armor(M, -0.08, 1.12, 0.46, 0.34, 0.14)
    M.attach("mouth", (0.98, 0, 0.82), "head")
    return M


def salamander():
    M = Model("salamander", {"anim": {"stride": 0.8, "bob": 0.01, "nod": 0.05, "wag": 0.8, "lunge": 0.3},
                             "stride_len": 0.5, "height": 0.25})
    skin, spot, eye = (40, 34, 36), (255, 120, 40), (255, 220, 80)
    b = M.part("body", (0, 0, 0.13), "body")
    b.ball((0, 0, 0.13), (0.26, 0.09, 0.07), mat(skin), segs=8, rings=5)
    for k in range(5):          # glowing ember spots down the back
        x = -0.18 + k * 0.09
        for side in (1, -1):
            b.ball((x, side * 0.05, 0.18), 0.022, glow(spot), segs=5, rings=3)
    h = M.part("head", (0.22, 0, 0.14), "head")
    h.ball((0.3, 0, 0.14), (0.1, 0.075, 0.05), mat(shade(skin, 1.2)), segs=7, rings=4)       # flat head
    eyes(h, 0.34, 0.05, 0.17, 0.018, glow(eye), M=M)
    t = M.part("tail", (-0.24, 0, 0.12), "tail")
    t.limb((-0.24, 0, 0.12), (-0.48, 0.05, 0.08), 0.06, 0.035, mat(skin), segs=6)
    t.limb((-0.48, 0.05, 0.08), (-0.62, -0.02, 0.06), 0.035, 0.005, mat(skin), segs=5)
    t.ball((-0.4, 0.03, 0.13), 0.02, glow(spot), segs=5, rings=3)
    for nm, x, side in (("leg_fl", 0.13, 1), ("leg_fr", 0.13, -1), ("leg_bl", -0.13, 1), ("leg_br", -0.13, -1)):
        role = "leg_a" if nm in ("leg_fl", "leg_br") else "leg_b"
        leg = M.part(nm, (x, side * 0.07, 0.11), role)       # short legs splayed out to the sides
        leg.limb((x, side * 0.07, 0.11), (x + 0.03, side * 0.17, 0.02), 0.03, 0.022, mat(skin), segs=5)
        leg.box((x + 0.05, side * 0.18, 0.012), (0.06, 0.05, 0.02), mat(skin))
    pet_armor(M, 0, 0.19, 0.17, 0.09, 0.04)
    M.attach("glow_back", (0, 0, 0.2), "body")
    M.attach("mouth", (0.39, 0, 0.13), "head")
    return M


def owl():
    M = Model("owl", {"anim": {"flap": 0.6, "hover": 1.2, "float": 0.1, "nod": 0.1, "wag": 0.1},
                      "stride_len": 1.0, "height": 0.5})
    feather, face, wing, eye, beak = (150, 120, 88), (226, 210, 180), (120, 94, 66), (250, 200, 60), (90, 70, 40)
    z = 0.2
    b = M.part("body", (0, 0, z), "body")
    b.ball((0, 0, z), (0.14, 0.13, 0.19), mat(feather), segs=8, rings=5)
    b.ball((0.06, 0, z - 0.03), (0.09, 0.1, 0.13), mat(shade(face, 0.95)), segs=7, rings=4)  # pale front
    h = M.part("head", (0.02, 0, z + 0.16), "head")
    h.ball((0.03, 0, z + 0.22), (0.12, 0.13, 0.11), mat(feather), segs=8, rings=5)
    h.ball((0.1, 0, z + 0.21), (0.05, 0.11, 0.08), mat(face), segs=7, rings=4)               # round face disc
    for side in (1, -1):
        h.limb((0.03, side * 0.07, z + 0.3), (0.0, side * 0.1, z + 0.38), 0.03, 0.0, mat(feather), segs=4, flat=0.5)
    eyes(h, 0.145, 0.045, z + 0.23, 0.028, glow(eye), pupil=mat((20, 14, 10)), M=M)
    h.limb((0.15, 0, z + 0.2), (0.19, 0, z + 0.16), 0.018, 0.0, mat(beak), segs=4)
    t = M.part("tail", (-0.12, 0, z - 0.08), "tail")
    t.box((-0.18, 0, z - 0.12), (0.12, 0.1, 0.025), mat(shade(feather, 0.85)), rot=(0, -20, 0))
    for side, nm in ((1, "wing_l"), (-1, "wing_r")):
        w = M.part(nm, (0.0, side * 0.12, z + 0.06), nm)
        w.tri([(0.08, side * 0.12, z + 0.06), (0.02, side * 0.5, z + 0.08), (-0.14, side * 0.46, z + 0.05),
               (-0.12, side * 0.13, z + 0.02)], mat(wing), thick=0.02)
        w.tri([(0.04, side * 0.3, z + 0.075), (-0.02, side * 0.48, z + 0.08), (-0.1, side * 0.34, z + 0.06)],
              mat(shade(wing, 0.8)), thick=0.024)
    for side in (1, -1):        # talons tucked under
        b.limb((0.02, side * 0.05, z - 0.17), (0.05, side * 0.05, z - 0.22), 0.015, 0.008, mat(beak), segs=4)
    pet_armor(M, -0.02, z + 0.1, 0.11, 0.12, 0.05)
    return M


def turtle():
    M = Model("turtle", {"anim": {"stride": 0.5, "bob": 0.015, "nod": 0.08, "wag": 0.3, "lunge": 0.2},
                         "stride_len": 0.6, "height": 0.6})
    shell, rim, skin = (92, 104, 62), (64, 72, 44), (128, 140, 90)
    b = M.part("body", (0, 0, 0.3), "body")
    b.ball((0, 0, 0.3), (0.5, 0.42, 0.26), mat(shell), segs=10, rings=5)                     # the big shell
    b.cyl((0, 0, 0.18), 0.52, 0.08, mat(rim), segs=10, rot=None)                             # shell rim
    for x, y in ((0.14, 0.14), (0.14, -0.14), (-0.14, 0.14), (-0.14, -0.14), (0.0, 0.0)):
        b.cyl((x, y, 0.53 - 0.06 * (abs(x) + abs(y)) / 0.14), 0.1, 0.03, mat(shade(shell, 1.12)), segs=6)   # plates
    b.box((-0.05, 0, 0.58), (0.3, 0.36, 0.06), mat((150, 110, 70)))                          # a pack strapped on
    h = M.part("head", (0.42, 0, 0.24), "head")
    h.limb((0.42, 0, 0.22), (0.58, 0, 0.27), 0.08, 0.07, mat(skin), segs=6)                  # neck
    h.ball((0.62, 0, 0.29), (0.1, 0.08, 0.07), mat(skin), segs=7, rings=4)
    eyes(h, 0.68, 0.05, 0.32, 0.016, mat(DARK_EYE), M=M)
    t = M.part("tail", (-0.48, 0, 0.2), "tail")
    t.limb((-0.48, 0, 0.2), (-0.6, 0, 0.14), 0.04, 0.0, mat(skin), segs=5)
    for nm, x, side in (("leg_fl", 0.3, 1), ("leg_fr", 0.3, -1), ("leg_bl", -0.3, 1), ("leg_br", -0.3, -1)):
        role = "leg_a" if nm in ("leg_fl", "leg_br") else "leg_b"
        leg = M.part(nm, (x, side * 0.32, 0.2), role)       # stubby legs under the shell's edge
        leg.limb((x, side * 0.32, 0.2), (x, side * 0.38, 0.03), 0.08, 0.07, mat(skin), segs=6)
    pet_armor(M, 0, 0.5, 0.36, 0.3, 0.1)
    M.attach("mouth", (0.7, 0, 0.27), "head")
    return M


MODELS = {"horse": horse, "elk": elk, "fox": fox, "bear": bear, "salamander": salamander, "owl": owl,
          "turtle": turtle}
