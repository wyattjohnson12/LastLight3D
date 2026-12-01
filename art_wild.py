"""
art_wild.py - painted-in-code art for the Wild Friends (2.3): horse, elk, fox, bear, salamander, owl and
turtle, seen from above and facing right like the other animals in art_extra.py. (The goat's art is in
art_highlands.py.) Importing this module registers them with art_extra.animal(); their 3D models are built in
Blender by tools/blender/models/wild.py -> assets/models/<kind>.glb.
"""
import art_extra
from art import _ball, _canvas, _circle, _finish, _line, _poly, _shade, _shadow

DARK_EYE = (30, 20, 20, 255)


# =========================================================================== horse
HORSE = (150, 98, 58)
HORSE_MANE = (58, 40, 30)


def _horse_img():
    img = _canvas(84, 84)
    _shadow(img, (10, 22, 80, 64), alpha=85, blur=3)
    art_extra._quad(img, 40, HORSE, (50, 24), (96, 62, 38), (58, 34, 76, 48))
    _ball(img, (70, 37, 80, 45), _shade(HORSE, 1.15) + (255,))               # muzzle
    for x in range(30, 66, 4):                                               # the mane along the neck
        _line(img, [(x, 40), (x + 3, 42)], HORSE_MANE + (255,), 2.4)
    _line(img, [(15, 40), (6, 38), (3, 42)], HORSE_MANE + (255,), 4)         # tail
    for side in (-1, 1):
        _poly(img, [(62, 41 + side * 4), (60, 41 + side * 9), (65, 41 + side * 5)], _shade(HORSE, 0.8) + (255,))
    _circle(img, 71, 38, 1.4, DARK_EYE)
    _circle(img, 71, 44, 1.4, DARK_EYE)
    return _finish(img, 84, 84)


# =========================================================================== elk
ELK = (122, 92, 64)
ELK_NECK = (84, 62, 44)
ANTLER = (226, 210, 180)


def _elk_img():
    img = _canvas(88, 88)
    _shadow(img, (10, 24, 84, 68), alpha=90, blur=3)
    art_extra._quad(img, 42, ELK, (52, 28), (70, 52, 36), (60, 35, 78, 49))
    _ball(img, (40, 30, 62, 54), ELK_NECK + (255,))                         # dark shaggy neck
    _ball(img, (12, 38, 22, 46), (226, 212, 186, 255))                       # pale rump
    for side in (-1, 1):                                                     # big branching antlers
        _line(img, [(66, 42 + side * 4), (60, 42 + side * 16), (52, 42 + side * 24)], ANTLER + (255,), 2.6)
        _line(img, [(61, 42 + side * 13), (68, 42 + side * 20)], ANTLER + (255,), 2)
        _line(img, [(56, 42 + side * 19), (50, 42 + side * 16)], ANTLER + (255,), 1.8)
    _circle(img, 74, 39, 1.4, DARK_EYE)
    _circle(img, 74, 45, 1.4, DARK_EYE)
    return _finish(img, 88, 88)


# =========================================================================== fox (the woodland red fox)
FOX = (214, 112, 46)


def _fox_img():
    img = _canvas(52, 52)
    _shadow(img, (6, 14, 48, 42), alpha=70, blur=2)
    _ball(img, (3, 22, 20, 32), FOX + (255,))                                # big bushy tail
    _circle(img, 5, 27, 3.4, (248, 242, 232, 255))                           # white tail tip
    art_extra._quad(img, 26, FOX, (28, 15), (60, 40, 30), (33, 19, 45, 33))
    _ball(img, (42, 23, 50, 31), (244, 236, 222, 255))                       # pale muzzle
    for side in (-1, 1):                                                     # pointy black-tipped ears
        _poly(img, [(36, 26 + side * 4), (40, 26 + side * 10), (41, 26 + side * 4)], (60, 36, 26, 255))
    _circle(img, 49.5, 27, 1.2, (30, 20, 20, 255))
    _circle(img, 44, 24.5, 1.1, DARK_EYE)
    _circle(img, 44, 29.5, 1.1, DARK_EYE)
    return _finish(img, 52, 52)


# =========================================================================== bear
BEAR = (104, 72, 48)


def _bear_img():
    img = _canvas(86, 86)
    _shadow(img, (8, 18, 82, 72), alpha=95, blur=3)
    art_extra._quad(img, 40, BEAR, (52, 38), (70, 48, 32), (56, 30, 74, 50))
    _ball(img, (40, 22, 64, 58), _shade(BEAR, 1.08) + (255,))                # hump over the shoulders
    _ball(img, (70, 36, 79, 44), (168, 128, 92, 255))                        # muzzle
    _circle(img, 78, 40, 1.8, (30, 22, 20, 255))                              # nose
    for side in (-1, 1):
        _circle(img, 60, 40 + side * 9, 3.2, _shade(BEAR, 0.8) + (255,))      # round ears
    _circle(img, 70, 37, 1.3, DARK_EYE)
    _circle(img, 70, 43, 1.3, DARK_EYE)
    return _finish(img, 86, 86)


# =========================================================================== salamander (ash fire lizard)
SALAMANDER = (40, 34, 36)
EMBER = (255, 120, 40)


def _salamander_img():
    img = _canvas(56, 56)
    _shadow(img, (6, 20, 52, 38), alpha=70, blur=2)
    _line(img, [(20, 28), (12, 30), (6, 26), (3, 29)], SALAMANDER + (255,), 4)       # curling tail
    for x, side in ((22, -1), (22, 1), (34, -1), (34, 1)):                           # splayed legs
        _line(img, [(x, 28), (x + 3, 28 + side * 8), (x + 6, 28 + side * 9)], SALAMANDER + (255,), 2.4)
    _ball(img, (16, 22, 42, 34), SALAMANDER + (255,))
    _ball(img, (38, 23, 50, 33), _shade(SALAMANDER, 1.2) + (255,))                    # flat head
    for x in (20, 26, 32, 38):                                                       # glowing spots
        _circle(img, x, 25.5, 1.6, EMBER + (255,))
        _circle(img, x + 2, 30.5, 1.6, EMBER + (255,))
    _circle(img, 45, 25.5, 1.4, (255, 220, 80, 255))
    _circle(img, 45, 30.5, 1.4, (255, 220, 80, 255))
    return _finish(img, 56, 56)


# =========================================================================== owl (flies like the bee)
OWL = (150, 120, 88)
OWL_FACE = (226, 210, 180)


def _owl_img():
    img = _canvas(54, 54)
    _shadow(img, (12, 18, 46, 40), alpha=45, blur=3)
    for side in (-1, 1):                                                     # spread wings
        _ball(img, (12, 27 + side * 13 - 6, 34, 27 + side * 13 + 6), _shade(OWL, 0.85) + (255,))
        for k in range(3):                                                   # feather bars
            _line(img, [(16 + k * 6, 27 + side * 9), (18 + k * 6, 27 + side * 17)], (96, 74, 52, 255), 1.4)
    _ball(img, (14, 18, 38, 36), OWL + (255,))
    _poly(img, [(14, 24), (6, 27), (14, 30)], _shade(OWL, 0.8) + (255,))      # tail
    _ball(img, (30, 18, 46, 36), OWL_FACE + (255,))                           # round face
    for side in (-1, 1):
        _circle(img, 40, 27 + side * 4, 3.0, (250, 200, 60, 255))           # big yellow eyes
        _circle(img, 40.6, 27 + side * 4, 1.4, (20, 14, 10, 255))
        _poly(img, [(36, 27 + side * 7), (39, 27 + side * 11), (41, 27 + side * 7)], _shade(OWL, 0.75) + (255,))
    _poly(img, [(44, 26), (48, 27), (44, 28)], (90, 70, 40, 255))             # beak
    return _finish(img, 54, 54)


# =========================================================================== turtle (mire packer)
SHELL = (92, 104, 62)
SKIN = (128, 140, 90)


def _turtle_img():
    img = _canvas(64, 64)
    _shadow(img, (8, 16, 58, 52), alpha=85, blur=3)
    for x, side in ((20, -1), (20, 1), (40, -1), (40, 1)):                   # stubby legs
        _ball(img, (x - 4, 32 + side * 14 - 4, x + 4, 32 + side * 14 + 4), SKIN + (255,))
    _poly(img, [(12, 30), (6, 32), (12, 34)], SKIN + (255,))                  # little tail
    _ball(img, (44, 26, 58, 38), SKIN + (255,))                               # head
    _ball(img, (11, 15, 51, 49), SHELL + (255,))                              # the big shell
    for cx, cy in ((24, 25), (38, 25), (24, 39), (38, 39), (31, 32)):         # plates
        _circle(img, cx, cy, 5, None, outline=_shade(SHELL, 0.65) + (255,), width=1.4)
    _circle(img, 53, 29, 1.3, DARK_EYE)
    _circle(img, 53, 35, 1.3, DARK_EYE)
    return _finish(img, 64, 64)


art_extra.ANIMAL_ART.update({
    "horse": (_horse_img, 18), "elk": (_elk_img, 19), "fox": (_fox_img, 10), "bear": (_bear_img, 22),
    "salamander": (_salamander_img, 11), "owl": (_owl_img, 9), "turtle": (_turtle_img, 17),
})
