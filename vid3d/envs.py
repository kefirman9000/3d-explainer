"""Environments: the world a scene happens in (ground, sky, light and scenery around the stage).

The stage (radius ~3.5 around the origin) is always flat at y = 0, so objects stand on it.
Scenery is placed outside the stage. Each environment returns (Look, static meshes, animated fn or None).
"""
import math

import numpy as np

from . import models as MD
from .engine import Look, heightfield, merge, disc, box, ico_sphere, tube, rgb, mix, Mesh, cone, uv_sphere


_TAG = [0]


def M(*a, **k):
    """Place one piece of scenery; its parts share a tag so it is kept or removed as a whole."""
    _TAG[0] += 1
    ms = MD.M(*a, **k)
    for m in ms:
        m.tag = f"scenery{_TAG[0]}"
    return ms


def _rng(seed):
    return np.random.default_rng(seed)


def _ring_positions(rng, n, r0, r1, back_only=False, avoid_front=True):
    out = []
    tries = 0
    while len(out) < n and tries < n * 30:
        tries += 1
        a = rng.uniform(0, 2 * math.pi)
        r = rng.uniform(r0, r1)
        x, z = r * math.sin(a), -r * math.cos(a)
        if back_only and z > -1.5:
            continue
        if avoid_front and z > 3.0 and abs(x) < 6:
            continue  # keep the camera's view clear
        if all((x - px) ** 2 + (z - pz) ** 2 > 1.2 for px, pz in out):
            out.append((x, z))
    return out


def _scatter(rng, name, n, r0, r1, scale=(0.8, 1.3), back_only=False, color=None, t=0.0, avoid_front=True):
    out = []
    for x, z in _ring_positions(rng, n, r0, r1, back_only, avoid_front):
        s = rng.uniform(*scale)
        out += M(MD.build(name, t, color), (x, 0, z), (0, rng.uniform(0, 360), 0), s)
    return out


def _terrain_ring(rng, color_fn, amp=1.2, flat=4.5, size=40, n=56, rough=0.35):
    ph = rng.uniform(0, 10, 4)

    def fn(X, Z):
        r = np.sqrt(X ** 2 + Z ** 2)
        k = np.clip((r - flat) / 6.0, 0, 1) ** 1.5
        h = (np.sin(X * rough + ph[0]) * np.cos(Z * rough * 0.8 + ph[1]) +
             0.5 * np.sin(X * rough * 2.3 + ph[2]) * np.sin(Z * rough * 2.1 + ph[3]))
        return np.maximum(0, (h * 0.5 + 0.6)) * amp * k - 0.01
    return heightfield(size, n, fn, color_fn, shadow=False)


def _craters(rng, n, r0, r1):
    out = []
    for x, z in _ring_positions(rng, n, r0, r1, avoid_front=False):
        out += M(MD.build("crater"), (x, 0.0, z), (0, 0, 0), rng.uniform(0.4, 1.1))
    for m in out:
        m.shadow = False
    return out


def _grass_tufts(rng, n, r0, r1, color="#52b788"):
    pts = []
    for _ in range(n):
        a = rng.uniform(0, 2 * math.pi)
        r = rng.uniform(r0, r1)
        pts.append((r * math.sin(a), -r * math.cos(a)))
    out = []
    for x, z in pts:
        h = rng.uniform(0.15, 0.3)
        out.append(cone(0.05, h, 3, mix(color, "#000", rng.uniform(0, 0.25)), shadow=False).moved(
            (x, 0, z), (0, rng.uniform(0, 120), 0)))
    return [merge(out)]


def _walls(color="#f1faee", floor="#d4a373"):
    back = box(16, 6, 0.2, color, shadow=False).moved((0, 0, -5.5))
    left = box(0.2, 6, 14, mix(color, "#000", 0.05), shadow=False).moved((-7.5, 0, 1.0))
    right = box(0.2, 6, 14, mix(color, "#000", 0.05), shadow=False).moved((7.5, 0, 1.0))
    base = box(16, 0.25, 0.25, mix(color, "#000", 0.25), shadow=False).moved((0, 0, -5.35))
    win = box(2.6, 1.8, 0.05, "#bde0fe", emissive=True, shadow=False).moved((4.0, 2.0, -5.38))
    frame = [box(2.8, 0.12, 0.08, "#ffffff", shadow=False).moved((4.0, y, -5.36)) for y in (1.95, 2.9, 3.85)]
    return [back, left, right, base, win] + frame


def env_studio(seed=1, t=0.0):
    return Look(), []


def env_white(seed=1, t=0.0):
    return Look("#ffffff", "#e9ecef", "#f8f9fa", "#e9ecef", fog=0.15), []


def env_dark(seed=1, t=0.0):
    return Look("#1b1f3b", "#0b0d1a", "#23284a", "#0b0d1a", fog=0.4, ambient=0.38, shadow=0.45), []


def env_grass(seed=1, t=0.0):
    rng = _rng(seed)
    look = Look("#8ecae6", "#e0f4ff", "#7cc47f", "#b7e4c7", fog=0.3)
    out = _grass_tufts(rng, 260, 1.0, 11)
    out += _scatter(rng, "flower", 10, 2.5, 7, (0.7, 1.1), color=None)
    out += _scatter(rng, "tree", 9, 7, 13, (1.2, 1.8), back_only=True)
    out += _scatter(rng, "bush", 5, 4.5, 8, (0.8, 1.2))
    return look, out


def env_park(seed=1, t=0.0):
    rng = _rng(seed)
    look, out = env_grass(seed, t)
    out += M(MD.build("bench"), (-3.6, 0, -2.6), (0, 20, 0))
    out += M(MD.build("streetlamp"), (3.8, 0, -2.4), (0, 180, 0))
    out += [disc(1.6, 32, "#d4a373", y=0.005, shadow=False).moved((0, 0, 0), (0, 0, 0), (3.5, 1, 0.6))]
    return look, out


def env_forest(seed=1, t=0.0):
    rng = _rng(seed)
    look = Look("#a8dadc", "#e3f2e1", "#6a994e", "#a7c957", fog=0.55)
    out = _grass_tufts(rng, 180, 1.0, 9, "#386641")
    out += _scatter(rng, "pine", 26, 4.2, 14, (1.2, 2.2))
    out += _scatter(rng, "tree", 8, 5, 12, (1.2, 1.8))
    out += _scatter(rng, "rock", 4, 3.8, 7, (0.5, 0.9))
    return look, out


def env_jungle(seed=1, t=0.0):
    rng = _rng(seed)
    look = Look("#95d5b2", "#d8f3dc", "#40916c", "#74c69d", fog=0.6)
    out = _grass_tufts(rng, 260, 1.0, 9, "#2d6a4f")
    out += _scatter(rng, "palm", 12, 4.2, 12, (1.2, 1.9))
    out += _scatter(rng, "tree", 12, 4.5, 12, (1.3, 2.0), color="#2d6a4f")
    out += _scatter(rng, "bush", 10, 3.8, 8, (0.9, 1.5), color="#1b4332")
    return look, out


def env_farm(seed=1, t=0.0):
    rng = _rng(seed)
    look, out = env_grass(seed, t)
    out += M(MD.build("barn"), (-4.5, 0, -4.5), (0, 25, 0), 1.4)
    out += M(MD.build("windmill", t), (5.0, 0, -6.0), (0, -20, 0), 1.3)
    out += M(MD.build("fence"), (-1.5, 0, -3.6), (0, 0, 0), 1.0)
    out += M(MD.build("fence"), (1.5, 0, -3.6), (0, 0, 0), 1.0)
    out += M(MD.build("cow", t), (3.8, 0, -3.5), (0, -40, 0), 0.9)
    return look, out


def env_city(seed=1, t=0.0, night=False):
    rng = _rng(seed)
    if night:
        look = Look("#0b132b", "#1c2541", "#3a3f58", "#1c2541", fog=0.35, ambient=0.33, stars=True, shadow=0.35)
    else:
        look = Look("#90e0ef", "#e9f5fb", "#ced4da", "#dee2e6", fog=0.35)
    out = [box(30, 0.02, 2.4, "#495057", shadow=False).moved((0, 0, 3.4))]
    out += [box(0.7, 0.03, 0.12, "#f8f9fa", shadow=False).moved((-14 + 2 * i, 0, 3.4)) for i in range(15)]
    out += [box(30, 0.08, 1.0, "#adb5bd", shadow=False).moved((0, 0, 1.75))]
    pal = ["#8ecae6", "#a2d2ff", "#bde0fe", "#cdb4db", "#ffc8dd", "#e9edc9"]
    k = 0
    for x in np.arange(-13, 13.5, 2.3):
        for row, z in enumerate((-6.0, -9.5)):
            if abs(x) < 3 and row == 0 and rng.random() < 0.3:
                continue
            fl = int(rng.integers(4, 13 + row * 6))
            col = pal[k % len(pal)] if not night else "#ffd166"
            k += 1
            out += M(MD.m_building(t, col, fl), (x + rng.uniform(-0.3, 0.3), 0, z + rng.uniform(-0.5, 0.5)),
                        (0, 0, 0), (rng.uniform(1.1, 1.6), 1, rng.uniform(1.0, 1.4)))
    for x in (-8, 8):
        out += M(MD.build("streetlamp"), (x, 0, 2.2), (0, 90 if x < 0 else -90, 0))
    for x in (-7.5, 7.5):
        out += M(MD.build("tree"), (x, 0, 1.3), (0, 0, 0), 1.1)
    return look, out


def env_night_city(seed=1, t=0.0):
    return env_city(seed, t, night=True)


def env_moon(seed=1, t=0.0):
    rng = _rng(seed)
    look = Look("#000000", "#0b0b14", "#9aa0a6", "#3c4048", fog=0.12, light=(-0.8, 0.6, 0.4), ambient=0.28,
                shadow=0.55, stars=True)

    def col(h, s):
        return mix("#a5a9ae", "#6c7178", min(1, s * 2.5))
    out = [_terrain_ring(rng, col, 1.0, 4.5, 40, 50, 0.45)]
    out += _craters(rng, 9, 2.0, 12)
    out += _scatter(rng, "rock", 8, 3.0, 10, (0.3, 0.8), color="#7d8288")
    earth = MD.build("earth", t * 0.2)
    out += M(earth, (-6.5, 1.2, -20), (0, 0, 0), 2.6)
    for m in out[-len(earth):]:
        m.shadow = False
    return look, out


def env_mars(seed=1, t=0.0):
    rng = _rng(seed)
    look = Look("#e5a17c", "#f4d6b8", "#c1693c", "#d98b5f", fog=0.4, light=(-0.6, 0.8, 0.4), ambient=0.38)

    def col(h, s):
        return mix("#c1693c", "#8a3b1e", min(1, s * 2.2 + h * 0.1))
    out = [_terrain_ring(rng, col, 2.2, 4.5, 44, 50, 0.3)]
    out += _scatter(rng, "rock", 14, 3.0, 11, (0.3, 1.0), color="#8a3b1e")
    return look, out


def env_desert(seed=1, t=0.0):
    rng = _rng(seed)
    look = Look("#ffd6a5", "#fff1d6", "#e9c46a", "#f4d58d", fog=0.35, light=(-0.4, 1.0, 0.3))

    def col(h, s):
        return mix("#e9c46a", "#d4a24c", min(1, s * 2.0))
    out = [_terrain_ring(rng, col, 1.8, 5.0, 44, 50, 0.22)]
    out += _scatter(rng, "cactus", 6, 4.0, 10, (0.8, 1.3))
    out += _scatter(rng, "rock", 5, 3.5, 9, (0.4, 0.8), color="#bc8a5f")
    return look, out


def env_egypt(seed=1, t=0.0):
    look, out = env_desert(seed, t)
    out += M(MD.build("pyramids"), (3.5, 0, -11), (0, 20, 0), 3.0)
    return look, out


def env_beach(seed=1, t=0.0):
    rng = _rng(seed)
    look = Look("#90e0ef", "#e0fbfc", "#f1dca7", "#f6e7bf", fog=0.3)
    sea = disc(30, 64, "#48cae4", y=0.01, shadow=False, shine=0.9).moved((0, 0, -16))
    foam = [tube([(x, 0.02, -2.6 + 0.25 * math.sin(x * 0.8 + t)) for x in np.linspace(-14, 14, 40)], 0.06, 4,
                 "#ffffff", shadow=False)]
    out = [sea] + foam
    out += M(MD.build("palm", t), (-4.2, 0, -1.5), (0, 0, 0), 1.4)
    out += M(MD.build("palm", t), (4.6, 0, -0.5), (0, 120, 0), 1.2)
    out += M(MD.build("ship", t), (6, -0.2, -14), (0, -20, 0), 1.2)
    return look, out


def env_ocean(seed=1, t=0.0):
    look = Look("#90e0ef", "#caf0f8", "#0096c7", "#48cae4", fog=0.35, shadow=0.15)

    def fn(X, Z):
        return 0.08 * np.sin(X * 1.3 + t * 1.5) * np.cos(Z * 1.1 + t) - 0.02
    sea = heightfield(36, 44, fn, lambda h, s: mix("#0096c7", "#48cae4", 0.5 + 6 * h), shadow=False, shine=0.9)
    return look, [sea]


def env_underwater(seed=1, t=0.0):
    rng = _rng(seed)
    look = Look("#00b4d8", "#023e8a", "#e9c46a", "#0077b6", fog=0.75, light=(0, 1, 0.3), ambient=0.4, shadow=0.2)
    out = []
    for x, z in _ring_positions(rng, 12, 3.5, 10):
        h = rng.uniform(1.2, 2.6)
        path = [(x + 0.2 * math.sin(k + t * 1.5 + x), k * h / 6, z) for k in range(7)]
        out.append(tube(path, 0.06, 5, "#2d6a4f", shadow=False))
    out += _scatter(rng, "rock", 6, 3.5, 9, (0.4, 0.9), color="#6c757d")
    for k in range(18):
        ph = (t * 0.25 + k / 18) % 1
        out.append(ico_sphere(0.06 + 0.04 * (k % 3), 1, "#caf0f8", alpha=0.5, shadow=False).moved(
            (-6 + 12 * ((k * 0.618) % 1), ph * 6, -3 - 5 * ((k * 0.37) % 1))))
    return look, out


def env_snow(seed=1, t=0.0):
    rng = _rng(seed)
    look = Look("#caf0f8", "#f1faff", "#f8f9fa", "#e3edf7", fog=0.4)
    out = _scatter(rng, "pine", 18, 5, 13, (1.2, 2.0), color="#2d6a4f")
    for m in list(out):
        if m.c.mean() < 0.4:
            pass
    caps = []
    for x, z in _ring_positions(rng, 18, 5, 13):
        caps.append(cone(0.5, 0.5, 8, "#ffffff", shadow=False).moved((x, 1.6, z)))
    for k in range(40):
        ph = (t * 0.12 + k / 40) % 1
        out.append(ico_sphere(0.04, 0, "#ffffff", emissive=True, shadow=False).moved(
            (-7 + 14 * ((k * 0.618) % 1) + 0.3 * math.sin(t + k), 6 - ph * 6, -1 - 7 * ((k * 0.41) % 1))))
    return look, out


def env_mountains(seed=1, t=0.0):
    rng = _rng(seed)
    look = Look("#a2d2ff", "#e7f1ff", "#90be6d", "#b5d99c", fog=0.45)

    def col(h, s):
        if h > 4.0:
            return "#f8f9fa"
        return mix("#90be6d", "#6c757d", min(1, s * 1.6 + h * 0.1))
    out = [_terrain_ring(rng, col, 6.0, 6.0, 50, 60, 0.18)]
    out += _grass_tufts(rng, 120, 1, 6, "#588157")
    out += _scatter(rng, "pine", 8, 5, 10, (1.0, 1.5))
    return look, out


def env_volcanic(seed=1, t=0.0):
    rng = _rng(seed)
    look = Look("#6a040f", "#e85d04", "#3d2b1f", "#5c3d2e", fog=0.5, light=(0.3, 0.8, 0.5), ambient=0.35)
    out = M(MD.build("volcano", t), (2, 0, -11), (0, 0, 0), 4.0)
    out += _scatter(rng, "rock", 10, 3.5, 10, (0.4, 1.0), color="#212529")
    return look, out


def env_space(seed=1, t=0.0):
    rng = _rng(seed)
    look = Look("#0b0c2a", "#1d1145", "#000000", "#000000", fog=0.0, floor_on=False, stars=True, ambient=0.3,
                light=(-0.7, 0.4, 0.6))
    out = M(MD.build("planet", t * 0.3), (16, 2, -34), (0, 0, 0), 3.0)
    for m in out:
        m.shadow = False
    return look, out


def env_room(seed=1, t=0.0):
    look = Look("#f1faee", "#e9ecef", "#d4a373", "#c08552", fog=0.1, light=(-0.4, 1.0, 0.7))
    out = _walls("#f1faee")
    return look, out


def env_classroom(seed=1, t=0.0):
    look, out = env_room(seed, t)
    out += M(MD.build("whiteboard"), (-1.5, 1.1, -5.3), (0, 0, 0), 1.6)
    for x in (-4.5, 4.5):
        out += M(MD.build("desk"), (x, 0, -1.8), (0, 0, 0), 0.9)
    return look, out


def env_lab(seed=1, t=0.0):
    look, out = env_room(seed, t)
    look.floor, look.floor_edge = "#dee2e6", "#ced4da"
    for x in (-4.4, 4.4):
        out += M(MD.build("desk"), (x, 0, -3.5), (0, 0, 0), 1.2)
    out += M(MD.build("flask", t), (-4.6, 0.97, -3.5), (0, 0, 0), 0.5)
    out += M(MD.build("microscope"), (4.2, 0.97, -3.5), (0, -20, 0), 0.7)
    out += M(MD.build("bottle"), (-3.9, 0.97, -3.3), (0, 0, 0), 0.4)
    return look, out


def env_office(seed=1, t=0.0):
    look, out = env_room(seed, t)
    look.floor, look.floor_edge = "#adb5bd", "#9aa1a9"
    for x in (-4.4, 4.4):
        out += M(MD.build("desk"), (x, 0, -3.3), (0, 0, 0), 1.2)
        out += M(MD.build("computer"), (x, 0.97, -3.5), (0, 0, 0), 0.5)
    out += M(MD.build("server", t), (-6.5, 0, -4.5), (0, 30, 0), 1.0)
    return look, out


def env_savanna(seed=1, t=0.0):
    rng = _rng(seed)
    look = Look("#ffb703", "#ffe8a3", "#d4a373", "#e9c46a", fog=0.35, light=(-0.6, 0.7, 0.4))
    out = _grass_tufts(rng, 200, 1, 11, "#bc8a5f")
    for x, z in _ring_positions(rng, 6, 6, 13, back_only=True):
        tr = MD.build("tree", 0, "#6a994e")
        out += M(tr, (x, 0, z), (0, 0, 0), (1.8, 1.2, 1.8))
    out += M(MD.build("elephant", t), (-5, 0, -7), (0, 40, 0), 1.2)
    return look, out


def env_history(seed=1, t=0.0):
    look, out = env_grass(seed, t)
    out += M(MD.build("temple"), (4.0, 0, -8), (0, -20, 0), 2.0)
    out += M(MD.build("castle", t), (-5.5, 0, -10), (0, 25, 0), 2.0)
    return look, out


def env_blueprint(seed=1, t=0.0):
    return Look("#1e3a8a", "#172554", "#1e40af", "#172554", fog=0.25, grid="#93c5fd", ambient=0.45,
                shadow=0.35), []


def _falling_snow(t, n=50, x=8.0, z0=-1.0, z1=-9.0, top=6.0):
    out = []
    for k in range(n):
        ph = (t * 0.12 + k / n) % 1
        out.append(ico_sphere(0.04, 0, "#ffffff", emissive=True, shadow=False).moved(
            (-x + 2 * x * ((k * 0.618) % 1) + 0.3 * math.sin(t + k), top - ph * top,
             z0 + (z1 - z0) * ((k * 0.41) % 1))))
    return out


def env_xmas_town(seed=1, t=0.0):
    """A snowy street at Christmas: decorated houses with lights, Christmas trees, a snowman, falling snow."""
    rng = _rng(seed)
    look = Look("#bcd4e6", "#eef5fb", "#f8f9fa", "#e3edf7", fog=0.38)
    out = [box(30, 0.02, 2.2, "#ced4da", shadow=False).moved((0, 0, 3.4))]
    cols = ["#9d0208", "#3a5a40", "#1d3557", "#6a040f", "#344e41"]
    for k, x in enumerate((-10.5, -6.5, 6.5, 10.5)):
        out += M(MD.build("house_xmas", t, cols[k % len(cols)]), (x, 0, -6.0 + rng.uniform(-0.6, 0.6)),
                 (0, rng.uniform(-8, 8), 0), 1.7)
    for x in (-13.5, -2.6, 2.6, 13.5):
        out += M(MD.build("pine"), (x, 0, -8.8), (0, 0, 0), 1.6)
    for x, z in ((-4.8, -3.2), (4.8, -3.0)):
        out += M(MD.build("christmas_tree", t), (x, 0, z), (0, 0, 0), 1.0)
    out += M(MD.build("snowman"), (-8.2, 0, 0.2), (0, 25, 0), 0.9)
    for x in (-8, 8):
        out += M(MD.build("streetlamp"), (x, 0, 2.2), (0, 90 if x < 0 else -90, 0))
    out += _falling_snow(t)
    return look, out


def env_xmas_room(seed=1, t=0.0):
    """A cosy living room at Christmas: a lit tree with presents, a fireplace with stockings, garland, snowy window."""
    look = Look("#fff1e6", "#f8edeb", "#b08968", "#9c6644", fog=0.08, light=(-0.4, 1.0, 0.7))
    out = _walls("#f8edeb", "#b08968")
    out += M(MD.build("christmas_tree", t), (-3.3, 0, -3.4), (0, 0, 0), 1.45)
    out += M(MD.build("presents", t), (-2.2, 0, -2.4), (0, 15, 0), 0.9)
    # fireplace
    out += [box(2.6, 1.6, 0.6, "#9c6644").moved((0.6, 0, -5.1)), box(1.5, 0.9, 0.62, "#3d2b1f").moved((0.6, 0, -5.1)),
            box(3.0, 0.14, 0.8, "#e6ccb2").moved((0.6, 1.6, -5.0))]
    flick = 0.5 + 0.5 * math.sin(t * 9)
    out += [cone(0.28, 0.5 + 0.12 * flick, 8, "#ff9f1c", emissive=True, shadow=False).moved((0.4, 0.05, -4.95)),
            cone(0.22, 0.4 + 0.1 * (1 - flick), 8, "#ffbf69", emissive=True, shadow=False).moved((0.8, 0.05, -4.95))]
    for k, x in enumerate((-0.2, 0.6, 1.4)):  # stockings
        c = ("#e63946", "#2d6a4f", "#e63946")[k]
        out += [box(0.26, 0.42, 0.08, c).moved((x, 1.12, -4.62)), box(0.36, 0.14, 0.08, c).moved((x + 0.05, 1.04, -4.62)),
                box(0.28, 0.1, 0.09, "#ffffff").moved((x, 1.5, -4.62))]
    for k in range(17):  # garland lights along the back wall
        x = -6 + 12 * k / 16
        y = 4.3 - 0.35 * math.sin(math.pi * ((k % 4) / 4))
        out.append(ico_sphere(0.07, 0, XMAS[(k) % 5], emissive=math.sin(t * 3 + k) > -0.4, shadow=False).moved(
            (x, y, -5.3)))
    out += [ico_sphere(0.05, 0, "#ffffff", emissive=True, shadow=False).moved(
        (2.9 + 2.2 * ((k * 0.618) % 1), 1.2 + ((t * 0.3 + k / 12) % 1) * 1.6 * -1 + 1.6, -5.33)) for k in range(12)]
    return look, out


def env_winter_city(seed=1, t=0.0):
    """The city street in winter: snowy ground, white trees, falling snow."""
    look, out = env_city(seed, t)
    look.floor, look.floor_edge = "#f1f5f9", "#dde5ee"
    look.bg_top, look.bg_bottom = "#b8c6d6", "#eef3f8"
    out += _falling_snow(t, 60)
    return look, out


XMAS = ["#e63946", "#ffd166", "#4cc9f0", "#f72585", "#80ed99"]


ENVS = {
    "studio": (env_studio, "clean light studio (default for objects and diagrams)"),
    "white": (env_white, "bright white studio"), "dark": (env_dark, "dark dramatic studio"),
    "blueprint": (env_blueprint, "blue technical grid (engineering, plans)"),
    "grass": (env_grass, "green meadow with flowers and trees"), "park": (env_park, "city park with a bench"),
    "forest": (env_forest, "pine forest"), "jungle": (env_jungle, "dense tropical jungle"),
    "farm": (env_farm, "farm with barn, windmill, fence, cow"), "city": (env_city, "city street, daytime"),
    "night_city": (env_night_city, "city at night with lit windows"),
    "moon": (env_moon, "the Moon's grey cratered surface, Earth in the black starry sky"),
    "mars": (env_mars, "red rocky Mars"), "desert": (env_desert, "sand dunes and cacti"),
    "egypt": (env_egypt, "desert with the pyramids in the distance"),
    "beach": (env_beach, "sandy beach, sea and palm trees"), "ocean": (env_ocean, "open sea with waves"),
    "underwater": (env_underwater, "under the sea with seaweed and bubbles"),
    "snow": (env_snow, "snowy winter forest with falling snow"),
    "mountains": (env_mountains, "green valley with big mountains"),
    "volcanic": (env_volcanic, "red sky, dark rocks, a smoking volcano"),
    "space": (env_space, "outer space, stars, no ground"), "room": (env_room, "a plain indoor room"),
    "classroom": (env_classroom, "classroom with a whiteboard"), "lab": (env_lab, "science lab"),
    "office": (env_office, "office with desks and computers"),
    "savanna": (env_savanna, "African savanna with an elephant"),
    "history": (env_history, "grassland with an ancient temple and a castle"),
    "xmas_town": (env_xmas_town, "snowy street at Christmas: decorated houses, lights, Christmas trees, snowman"),
    "xmas_room": (env_xmas_room, "cosy living room at Christmas: lit tree, presents, fireplace, stockings"),
    "winter_city": (env_winter_city, "city street in winter with snow"),
}
ENV_ALIASES = {"meadow": "grass", "field": "grass", "countryside": "grass", "nature": "grass", "woods": "forest",
               "rainforest": "jungle", "town": "city", "street": "city", "urban": "city", "downtown": "city",
               "night": "night_city", "lunar": "moon", "moon_surface": "moon", "red_planet": "mars",
               "sahara": "desert", "pyramids": "egypt", "ancient_egypt": "egypt", "sea": "ocean", "coast": "beach",
               "seabed": "underwater", "reef": "underwater", "winter": "snow", "arctic": "snow",
               "antarctica": "snow", "alps": "mountains", "valley": "mountains", "volcano": "volcanic",
               "galaxy": "space", "universe": "space", "cosmos": "space", "indoors": "room", "school": "classroom",
               "laboratory": "lab", "work": "office", "africa": "savanna", "ancient": "history",
               "medieval": "history", "engineering": "blueprint", "technical": "blueprint", "default": "studio",
               "christmas": "xmas_town", "xmas": "xmas_town", "holiday": "xmas_town", "living_room": "room",
               "christmas_room": "xmas_room", "snowy_city": "winter_city", "winter_city": "winter_city"}


def resolve(name):
    n = (name or "").strip().lower().replace(" ", "_").replace("-", "_")
    if n in ENVS:
        return n
    return ENV_ALIASES.get(n, "studio")


ANIMATED = {"farm", "beach", "ocean", "underwater", "snow", "volcanic", "moon"}


def build(name, seed=1, t=0.0):
    key = resolve(name)
    look, meshes = ENVS[key][0](seed, t)
    return look, [m for m in meshes if m is not None]
