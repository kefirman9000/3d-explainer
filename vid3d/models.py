"""Library of 3D objects built from code (no downloads, nothing to license).

Every model is a function (t=seconds, color=None) -> [Mesh], standing on the floor (y = 0), centred on
x/z, roughly 1.5-2 units tall. `t` lets parts move (gears turn, blades spin, clock hands tick).
"""
import math
import os

import numpy as np

from .engine import (Mesh, box, rounded_box, uv_sphere, ico_sphere, lathe, cylinder, cone, torus, disc, extrude,
                     tube, merge, rgb, mix, hexc)

PALETTE = ["#4361ee", "#f72585", "#ffb703", "#2a9d8f", "#e76f51", "#7209b7", "#06d6a0", "#ef476f", "#118ab2",
           "#fb8500"]
GOLD, SILVER, WOOD, GLASS = "#f2b632", "#c9ced6", "#a8743e", "#bfe3ff"


def _c(color, default):
    return color or default


def M(meshes, pos=(0, 0, 0), rot=(0, 0, 0), scale=1.0):
    """Move a list of meshes together."""
    return [m.moved(pos, rot, scale) for m in meshes if m is not None]


# ---------------------------------------------------------------- shapes used by several models
def star_poly(points=5, r1=1.0, r2=0.45):
    return [(math.cos(math.pi / 2 + i * math.pi / points) * (r1 if i % 2 == 0 else r2),
             math.sin(math.pi / 2 + i * math.pi / points) * (r1 if i % 2 == 0 else r2)) for i in range(points * 2)]


def gear_poly(teeth=12, r=1.0, depth=0.16):
    pts = []
    for i in range(teeth):
        a0 = 2 * math.pi * i / teeth
        step = 2 * math.pi / teeth
        for frac, rr in ((0.0, r - depth), (0.18, r - depth), (0.3, r), (0.62, r), (0.74, r - depth)):
            a = a0 + frac * step
            pts.append((rr * math.cos(a), rr * math.sin(a)))
    return pts


def heart_poly(n=48):
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        pts.append((x / 17, y / 17))
    return pts


def arrow_poly(length=2.0, w=0.35, head=0.7, head_w=0.8):
    L, h = length, head
    return [(-L / 2, -w / 2), (L / 2 - h, -w / 2), (L / 2 - h, -head_w / 2), (L / 2, 0), (L / 2 - h, head_w / 2),
            (L / 2 - h, w / 2), (-L / 2, w / 2)]


def shield_poly(n=12):
    pts = [(-0.8, 0.9), (0.8, 0.9), (0.8, 0.2)]
    for i in range(1, n):
        k = i / n
        pts.append((0.8 * (1 - k) ** 1.3, 0.2 - 1.2 * k ** 1.2))
    pts.append((0.0, -1.0))
    for i in range(n - 1, 0, -1):
        k = i / n
        pts.append((-0.8 * (1 - k) ** 1.3, 0.2 - 1.2 * k ** 1.2))
    pts.append((-0.8, 0.2))
    return pts


# ---------------------------------------------------------------- models
def m_cube(t=0, color=None):
    return [rounded_box(1.2, 1.2, 1.2, 0.12, color=_c(color, PALETTE[0]))]


def m_sphere(t=0, color=None):
    return [uv_sphere(0.75, 36, 18, color=_c(color, PALETTE[1]), shine=0.7).moved((0, 0.75, 0))]


def m_pyramid(t=0, color=None):
    return [lathe([(1.1, 0), (0.0001, 1.4)], 4, _c(color, "#e9c46a")).moved((0, 0, 0), (0, 45, 0))]


def m_crystal(t=0, color=None):
    m = ico_sphere(0.7, 0, _c(color, "#7bdff2"), shine=1.0, alpha=0.85)
    return [m.moved((0, 0.9, 0), (0, t * 25, 0), (0.8, 1.25, 0.8))]


def m_star(t=0, color=None):
    return [extrude(star_poly(), 0.3, _c(color, GOLD), shine=0.8).moved((0, 1.0, 0), (0, t * 40, 0), 0.8)]


def m_heart(t=0, color=None):
    return [extrude(heart_poly(), 0.35, _c(color, "#ef476f"), shine=0.6).moved((0, 1.0, 0), (0, t * 40, 0), 0.8)]


def m_shield(t=0, color=None):
    c = _c(color, "#4361ee")
    return [extrude(shield_poly(), 0.25, c, shine=0.6).moved((0, 1.0, 0), (0, t * 30, 0), 0.8),
            extrude(star_poly(5, 0.38, 0.16), 0.04, "#ffffff").moved((0, 0.08, 0.15)).moved((0, 1.0, 0), (0, t * 30, 0), 0.8)]


def m_arrow(t=0, color=None):
    return [extrude(arrow_poly(), 0.3, _c(color, "#06d6a0"), shine=0.5).moved((0, 0.9, 0), (0, 0, 0), 0.8)]


def m_arrow_up(t=0, color=None):
    return [extrude(arrow_poly(), 0.3, _c(color, "#06d6a0"), shine=0.5).moved((0, 1.0, 0), (0, 0, 90), 0.8)]


def m_arrow_down(t=0, color=None):
    return [extrude(arrow_poly(), 0.3, _c(color, "#ef476f"), shine=0.5).moved((0, 1.0, 0), (0, 0, -90), 0.8)]


def m_gear(t=0, color=None):
    c = _c(color, "#8d99ae")
    g = extrude(gear_poly(14, 1.0), 0.3, c, shine=0.7)
    hub = cylinder(0.25, 0.4, 20, mix(c, "#000", 0.3)).moved((0, -0.2, 0), (90, 0, 0))
    return M([g, hub], (0, 1.1, 0), (0, 0, t * 30))


def m_coin(t=0, color=None):
    c = _c(color, GOLD)
    body = cylinder(0.7, 0.14, 36, c, shine=1.0)
    rim = torus(0.66, 0.05, 36, 6, mix(c, "#000", 0.15), shine=1.0).moved((0, 0.14, 0))
    face = disc(0.5, 36, mix(c, "#fff", 0.25), y=0.142)
    return M([body, rim, face], (0, 0.9, 0), (90, t * 60, 0))


def m_coins(t=0, color=None):
    out = []
    c = _c(color, GOLD)
    for k, (x, z, n) in enumerate(((-0.55, 0, 6), (0.35, -0.2, 9), (0.0, 0.5, 4))):
        for i in range(n):
            out.append(cylinder(0.42, 0.11, 28, mix(c, "#000", 0.06 * (i % 2)), shine=1.0)
                       .moved((x + 0.02 * math.sin(i * 1.7), i * 0.115, z)))
    return out


def m_money(t=0, color=None):
    c = _c(color, "#2a9d8f")
    out = []
    for i in range(8):
        out.append(rounded_box(1.6, 0.06, 0.8, 0.02, 2, mix(c, "#fff", 0.1 * (i % 2)))
                   .moved((0.03 * math.sin(i), i * 0.065, 0), (0, 4 * math.sin(i * 1.3), 0)))
    out.append(box(0.25, 0.08, 0.82, "#f1faee").moved((0, 0.27, 0)))
    return out


def m_money_bag(t=0, color=None):
    c = _c(color, "#c8a165")
    body = lathe([(0.0, 0.0), (0.55, 0.05), (0.75, 0.45), (0.7, 0.85), (0.4, 1.15), (0.22, 1.3), (0.3, 1.45),
                  (0.0001, 1.48)], 24, c, shine=0.2)
    tie = torus(0.24, 0.05, 20, 6, "#8d5524").moved((0, 1.28, 0))
    sign = extrude([(-0.08, -0.25), (0.08, -0.25), (0.08, 0.25), (-0.08, 0.25)], 0.05, "#2a7a3b").moved(
        (0, 0.62, 0.72))
    return [body, tie, sign]


def m_house(t=0, color=None):
    c = _c(color, "#f4a261")
    walls = box(1.6, 1.0, 1.3, "#fefae0")
    roof = extrude([(-1.0, 0), (1.0, 0), (0, 0.75)], 1.5, c, side_color=mix(c, "#000", 0.2)).moved((0, 1.0, 0))
    door = box(0.34, 0.6, 0.04, "#8d5524").moved((0, 0, 0.66))
    win1 = box(0.32, 0.3, 0.04, "#8ecae6", emissive=True).moved((-0.5, 0.45, 0.66))
    win2 = box(0.32, 0.3, 0.04, "#8ecae6", emissive=True).moved((0.5, 0.45, 0.66))
    chim = box(0.22, 0.5, 0.22, "#bc6c25").moved((0.5, 1.25, -0.2))
    return [walls, roof, door, win1, win2, chim]


def m_building(t=0, color=None, floors=8):
    c = _c(color, "#8ecae6")
    h = 0.28 * floors
    body = mix(c, "#22304a", 0.5)
    out = [box(1.0, 0.28, 1.0, body).moved((0, i * 0.28, 0)) for i in range(floors)]
    for i in range(floors):
        y = 0.08 + i * 0.28
        for side in (0, 90, 180, 270):
            w = box(0.8, 0.16, 0.05, c, emissive=(i + side) % 3 == 0, shine=1.0).moved(
                (0, y, 0.53)).moved((0, 0, 0), (0, side, 0))
            w.bias = 0.3
            out.append(w)
    out.append(box(0.6, 0.15, 0.6, "#6c757d").moved((0, h, 0)))
    return out


def m_skyscraper(t=0, color=None):
    return m_building(t, color, 14)


def m_factory(t=0, color=None):
    c = _c(color, "#adb5bd")
    out = [box(2.2, 0.9, 1.2, c)]
    for i in range(3):
        out.append(extrude([(-0.37, 0), (0.37, 0), (0.37, 0.35)], 1.2, mix(c, "#000", 0.25)).moved(
            (-0.73 + i * 0.73, 0.9, 0)))
    for x in (-0.6, 0.7):
        out.append(cylinder(0.14, 1.9, 16, "#9d0208").moved((x, 0, -0.35)))
        out.append(cylinder(0.16, 0.12, 16, "#f1faee").moved((x, 1.6, -0.35)))
    for k in range(3):  # smoke puffs drifting up
        ph = (t * 0.35 + k / 3) % 1
        out.append(ico_sphere(0.15 + 0.25 * ph, 1, "#dee2e6", alpha=max(0.05, 0.85 * (1 - ph)), shadow=False)
                   .moved((0.7 + 0.3 * ph, 2.0 + 1.1 * ph, -0.35)))
    return out


def m_tree(t=0, color=None):
    c = _c(color, "#52b788")
    trunk = cylinder(0.12, 0.8, 10, "#8d5524", r_top=0.09)
    out = [trunk]
    for y, r in ((0.85, 0.62), (1.25, 0.5), (1.6, 0.36)):
        out.append(ico_sphere(r, 1, mix(c, "#000", 0.08 * (y > 1.2))).moved((0, y, 0)))
    return out


def m_pine(t=0, color=None):
    c = _c(color, "#2d6a4f")
    out = [cylinder(0.12, 0.5, 10, "#8d5524")]
    for i, (y, r) in enumerate(((0.4, 0.75), (0.85, 0.6), (1.25, 0.45))):
        out.append(cone(r, 0.8, 12, mix(c, "#fff", 0.07 * i)).moved((0, y, 0)))
    return out


def m_mountain(t=0, color=None):
    c = _c(color, "#6c757d")
    rng = np.random.default_rng(3)
    prof = [(1.5, 0), (1.1, 0.4), (0.75, 0.9), (0.45, 1.4), (0.2, 1.8), (0.0001, 2.0)]
    m = lathe(prof, 9, c)
    m.v[:, [0, 2]] *= rng.uniform(0.85, 1.15, (len(m.v), 1))
    snow = lathe([(0.29, 1.62), (0.0001, 2.02)], 9, "#ffffff")
    return [m, snow]


def m_volcano(t=0, color=None):
    c = _c(color, "#6b4f3f")
    body = lathe([(1.6, 0), (1.0, 0.6), (0.5, 1.3), (0.38, 1.5)], 18, c, caps=False)
    lava = disc(0.38, 18, "#ff6b00", y=1.42, emissive=True)
    out = [body, lava]
    for k in range(4):
        ph = (t * 0.4 + k / 4) % 1
        out.append(ico_sphere(0.18 + 0.4 * ph, 1, "#6c757d", alpha=max(0.05, 0.8 * (1 - ph)), shadow=False)
                   .moved((0.2 * math.sin(k * 2), 1.7 + 1.4 * ph, 0.1)))
    return out


def m_rocket(t=0, color=None):
    c = _c(color, "#f1faee")
    body = lathe([(0.0001, 0.2), (0.32, 0.3), (0.38, 0.6), (0.38, 1.5), (0.3, 1.9), (0.15, 2.15),
                  (0.0001, 2.3)], 24, c, shine=0.8)
    nose = lathe([(0.3, 1.9), (0.15, 2.15), (0.0001, 2.3)], 24, "#e63946", shine=0.8)
    win = cylinder(0.14, 0.06, 20, "#8ecae6", emissive=True).moved((0, 0, 0), (90, 0, 0)).moved((0, 1.35, 0.4))
    ring = torus(0.15, 0.03, 20, 6, "#adb5bd").moved((0, 1.35, 0.42), (90, 0, 0))
    out = [body, nose, win, ring]
    for a in (0, 120, 240):
        fin = extrude([(0.3, 0.25), (0.75, 0.0), (0.75, 0.25), (0.35, 0.8)], 0.06, "#e63946")
        out.append(fin.moved((0, 0, 0), (0, a, 0)))
    flick = 0.8 + 0.2 * math.sin(t * 40)
    out.append(cone(0.22, -0.55 * flick, 16, "#ffb703", emissive=True, shadow=False, alpha=0.9).moved(
        (0, 0.22, 0)))
    return M(out, (0, 0.2, 0))


def m_lightbulb(t=0, color=None):
    glow = 0.75 + 0.25 * math.sin(t * 3)
    glass = lathe([(0.2, 0.55), (0.25, 0.7), (0.5, 1.1), (0.58, 1.4), (0.52, 1.65), (0.3, 1.85), (0.0001, 1.9)],
                  24, mix("#fff3b0", "#ffd166", glow), emissive=True, alpha=0.92, shadow=True)
    base = lathe([(0.12, 0.2), (0.2, 0.25), (0.2, 0.58)], 20, SILVER, shine=1.0)
    out = [base, glass]
    for y in (0.3, 0.4, 0.5):
        out.append(torus(0.205, 0.025, 20, 5, "#adb5bd").moved((0, y, 0)))
    out.append(cylinder(0.1, 0.12, 16, "#343a40").moved((0, 0.08, 0)))
    return out


def m_book(t=0, color=None):
    c = _c(color, "#e63946")
    out = []
    for i, cc in enumerate((c, "#457b9d", "#2a9d8f")):
        cover = rounded_box(1.4, 0.24, 1.0, 0.03, 2, cc).moved((0, i * 0.25, 0), (0, (i - 1) * 9, 0))
        pages = box(1.32, 0.18, 0.96, "#fdfcdc").moved((0.04, i * 0.25 + 0.03, 0), (0, (i - 1) * 9, 0))
        out += [cover, pages]
    return out


def m_laptop(t=0, color=None):
    c = _c(color, "#adb5bd")
    base = rounded_box(1.6, 0.08, 1.05, 0.03, 2, c, shine=0.8)
    keys = box(1.35, 0.01, 0.5, "#343a40").moved((0, 0.08, -0.12))
    pad = box(0.45, 0.01, 0.28, mix(c, "#000", 0.15)).moved((0, 0.08, 0.3))
    lid = rounded_box(1.6, 1.0, 0.06, 0.03, 2, c, shine=0.8).moved((0, 0, 0), (-12, 0, 0)).moved((0, 0.06, -0.52))
    screen = box(1.45, 0.86, 0.01, "#4cc9f0", emissive=True).moved((0, 0.07, 0), (-12, 0, 0)).moved(
        (0, 0.06, -0.48))
    return [base, keys, pad, lid, screen]


def m_phone(t=0, color=None):
    c = _c(color, "#212529")
    body = rounded_box(0.8, 1.6, 0.1, 0.06, 3, c, shine=0.9).moved((0, 0.3, 0))
    scr = box(0.68, 1.42, 0.01, "#4895ef", emissive=True).moved((0, 0.39, 0.055))
    return M([body, scr], (0, 0, 0), (-8, 15 * math.sin(t * 0.6), 0))


def m_computer(t=0, color=None):
    c = _c(color, "#343a40")
    mon = rounded_box(1.8, 1.05, 0.08, 0.04, 2, c).moved((0, 0.55, 0))
    scr = box(1.66, 0.92, 0.01, "#4cc9f0", emissive=True).moved((0, 0.615, 0.045))
    stand = box(0.12, 0.55, 0.08, c).moved((0, 0, -0.05))
    foot = rounded_box(0.6, 0.04, 0.4, 0.02, 2, c).moved((0, 0, -0.05))
    kb = rounded_box(1.4, 0.05, 0.45, 0.02, 2, "#dee2e6").moved((0, 0, 0.6))
    return [mon, scr, stand, foot, kb]


def m_chip(t=0, color=None):
    c = _c(color, "#2b2d42")
    body = rounded_box(1.4, 0.18, 1.4, 0.04, 2, c, shine=0.6).moved((0, 0.12, 0))
    die = box(0.6, 0.02, 0.6, "#adb5bd", shine=1.0).moved((0, 0.3, 0))
    out = [body, die]
    for i in range(7):
        o = -0.54 + i * 0.18
        for (x, z, ry) in ((o, 0.78, 0), (o, -0.78, 0), (0.78, o, 90), (-0.78, o, 90)):
            out.append(box(0.07, 0.04, 0.2, GOLD, shine=1.0).moved((x, 0.12, z), (0, ry, 0)))
    pulse = 0.5 + 0.5 * math.sin(t * 4)
    for k in range(4):
        out.append(box(0.5, 0.005, 0.03, mix("#4cc9f0", "#ffffff", pulse), emissive=True).moved(
            (0, 0.305, -0.2 + 0.13 * k)))
    return out


def m_server(t=0, color=None):
    c = _c(color, "#343a40")
    out = [rounded_box(1.0, 2.0, 0.9, 0.04, 2, c)]
    for i in range(8):
        y = 0.12 + i * 0.23
        out.append(box(0.86, 0.17, 0.02, "#495057").moved((0, y, 0.46)))
        on = (int(t * 6) + i * 3) % 5 != 0
        out.append(box(0.05, 0.05, 0.02, "#06d6a0" if on else "#1b4332", emissive=True).moved((0.33, y + 0.06,
                                                                                               0.475)))
    return out


def m_battery(t=0, color=None):
    c = _c(color, "#06d6a0")
    shell = cylinder(0.45, 1.6, 28, "#343a40", shine=0.8)
    cap = cylinder(0.16, 0.12, 16, SILVER, shine=1.0).moved((0, 1.6, 0))
    level = 0.25 + 0.7 * (0.5 + 0.5 * math.sin(t * 0.8))
    fill = cylinder(0.455, 1.5 * level, 28, c, emissive=True).moved((0, 0.05, 0))
    return [shell, cap, fill]


def m_clock(t=0, color=None):
    c = _c(color, "#f1faee")
    rim = torus(0.9, 0.1, 40, 8, _c(None, "#e63946"), shine=0.8)
    face = cylinder(0.9, 0.08, 40, c)
    out = [rim, face.moved((0, -0.04, 0))]
    for k in range(12):
        a = 2 * math.pi * k / 12
        out.append(box(0.05, 0.03, 0.16 if k % 3 == 0 else 0.1, "#343a40").moved(
            (0.75 * math.sin(a), 0.05, 0.75 * math.cos(a)), (0, math.degrees(a), 0)))
    hm = box(0.06, 0.03, 0.45, "#212529").moved((0, 0, 0.2))
    mm = box(0.04, 0.03, 0.65, "#212529").moved((0, 0, 0.3))
    out.append(hm.moved((0, 0.07, 0), (0, -t * 3, 0)))
    out.append(mm.moved((0, 0.09, 0), (0, -t * 36, 0)))
    out.append(cylinder(0.06, 0.06, 12, "#e63946").moved((0, 0.08, 0)))
    return M(out, (0, 1.05, 0), (90, 0, 0))


def m_hourglass(t=0, color=None):
    c = _c(color, WOOD)
    glass = lathe([(0.45, 0.15), (0.45, 0.35), (0.08, 0.95), (0.45, 1.55), (0.45, 1.75)], 24, GLASS, alpha=0.45,
                  shine=1.0, caps=False)
    k = (t * 0.1) % 1
    sand_top = lathe([(0.0001, 1.05), (0.35 * (1 - k) + 0.02, 1.05 + 0.4 * (1 - k)), (0.0001, 1.06 + 0.4 * (1 - k))],
                     20, "#e9c46a")
    sand_bot = lathe([(0.42, 0.17), (0.0001, 0.17 + 0.05 + 0.45 * k)], 20, "#e9c46a")
    out = [sand_top, sand_bot, glass]
    for y in (0.0, 1.75):
        out.append(cylinder(0.6, 0.15, 24, c))
        out[-1] = out[-1].moved((0, y, 0))
    for a in (45, 135, 225, 315):
        out.append(cylinder(0.04, 1.6, 8, c).moved((0.52 * math.cos(math.radians(a)), 0.15,
                                                   0.52 * math.sin(math.radians(a)))))
    return out


def m_trophy(t=0, color=None):
    c = _c(color, GOLD)
    cup = lathe([(0.0001, 0.9), (0.2, 0.92), (0.5, 1.1), (0.62, 1.5), (0.64, 1.8)], 28, c, shine=1.0, caps=False,
                double=True)
    stem = lathe([(0.45, 0.0), (0.45, 0.2), (0.25, 0.25), (0.1, 0.4), (0.08, 0.7), (0.2, 0.92)], 24, c, shine=1.0)
    hl = torus(0.25, 0.05, 20, 6, c, shine=1.0).moved((0, 0, 0), (90, 0, 0)).moved((-0.68, 1.4, 0))
    hr = torus(0.25, 0.05, 20, 6, c, shine=1.0).moved((0, 0, 0), (90, 0, 0)).moved((0.68, 1.4, 0))
    base = rounded_box(1.0, 0.25, 0.7, 0.04, 2, "#3d405b").moved((0, -0.25, 0))
    return M([base, stem, cup, hl, hr], (0, 0.25, 0))


def m_flask(t=0, color=None):
    c = _c(color, "#06d6a0")
    glass = lathe([(0.0001, 0.0), (0.7, 0.02), (0.72, 0.15), (0.2, 1.1), (0.2, 1.5), (0.26, 1.55)], 28, GLASS,
                  alpha=0.4, shine=1.0, caps=False, double=True)
    liquid = lathe([(0.0001, 0.02), (0.68, 0.04), (0.69, 0.15), (0.42, 0.65), (0.0001, 0.65)], 28, c, alpha=0.9,
                   emissive=True)
    out = [liquid, glass]
    for k in range(3):
        ph = (t * 0.5 + k / 3) % 1
        out.append(ico_sphere(0.05 + 0.03 * k, 1, mix(c, "#fff", 0.5), alpha=0.8, shadow=False).moved(
            (0.08 * math.sin(k * 3), 0.7 + 1.0 * ph, 0)))
    return out


def m_magnifier(t=0, color=None):
    c = _c(color, "#343a40")
    ring = torus(0.55, 0.08, 36, 8, c, shine=0.8)
    lens = disc(0.53, 36, GLASS, alpha=0.35, double=True, shine=1.0)
    handle = cylinder(0.08, 0.9, 12, "#8d5524").moved((0, 0, 0), (0, 0, 90)).moved((-0.6, 0, 0))
    return M([handle, ring, lens], (0, 1.1, 0), (80, 0, -35 + 10 * math.sin(t)))


def m_globe(t=0, color=None):
    from .earth import earth_mesh
    stand = [cylinder(0.5, 0.1, 24, WOOD), cylinder(0.06, 0.35, 10, WOOD).moved((0, 0.1, 0)),
             torus(0.95, 0.03, 40, 6, GOLD, shine=1.0).moved((0, 1.35, 0), (90, 0, 23))]
    return stand + [earth_mesh(0.9, rot_y=t * 20).moved((0, 1.35, 0), (0, 0, 23))]


def m_planet(t=0, color=None):
    c = _c(color, "#e9c46a")
    body = uv_sphere(0.85, 32, 16, c)
    # bands
    tri = body.v[body.f]
    yy = tri[:, :, 1].mean(axis=1)
    band = (np.sin(yy * 9) > 0.3)
    body.c[band] = mix(c, "#7f5539", 0.3)
    ring = disc(1.6, 64, mix(c, "#fff", 0.2), r_in=1.1, double=True, alpha=0.85, shadow=False)
    return M([body, ring], (0, 1.3, 0), (0, t * 15, 20))


def m_moon(t=0, color=None):
    m = ico_sphere(0.8, 3, _c(color, "#ced4da"))
    rng = np.random.default_rng(5)
    for _ in range(14):
        d = rng.normal(size=3)
        d /= np.linalg.norm(d)
        tri = m.v[m.f].mean(axis=1)
        near = (tri / 0.8 @ d) > 0.93 + 0.05 * rng.random()
        m.c[near] = rgb("#adb5bd")
    return [m.moved((0, 1.2, 0), (0, t * 10, 0))]


def m_sun(t=0, color=None):
    core = ico_sphere(0.85, 3, _c(color, "#ffb703"), emissive=True)
    tri = core.v[core.f].mean(axis=1)
    core.c = np.clip(rgb("#ffb703")[None] + 0.12 * np.sin(tri * 9 + t)[:, :1], 0, 1).astype(np.float32)
    halo = ico_sphere(1.05, 2, "#ffd166", emissive=True, alpha=0.25, shadow=False)
    return [halo.moved((0, 1.3, 0)), core.moved((0, 1.3, 0), (0, t * 8, 0))]


def m_cloud(t=0, color=None):
    c = _c(color, "#ffffff")
    out = []
    for x, y, r in ((-0.6, 1.2, 0.45), (0.0, 1.4, 0.6), (0.6, 1.2, 0.45), (-0.25, 1.05, 0.4), (0.3, 1.05, 0.4)):
        out.append(ico_sphere(r, 2, c, shine=0.1).moved((x, y + 0.05 * math.sin(t + x), 0)))
    return out


def m_rain(t=0, color=None):
    out = m_cloud(t, "#adb5bd")
    for k in range(10):
        ph = (t * 1.2 + k * 0.37) % 1
        x = -0.7 + 0.15 * k
        out.append(lathe([(0.0001, 0), (0.05, 0.05), (0.0001, 0.18)], 8, "#4895ef", shadow=False).moved(
            (x, 0.95 - 0.9 * ph, 0.1 * math.sin(k))))
    return out


def m_lightning(t=0, color=None):
    out = m_cloud(t, "#6c757d")
    bolt = extrude([(0.0, 0.0), (0.25, 0.5), (0.08, 0.5), (0.3, 1.0), (-0.1, 0.4), (0.07, 0.4), (-0.15, 0.0)],
                   0.08, _c(color, "#ffd60a"), emissive=True)
    if math.sin(t * 7) > -0.3:
        out.append(bolt.moved((0, 0.0, 0.1), (0, 0, 0), 0.9))
    return out


def m_atom(t=0, color=None):
    c = _c(color, "#4cc9f0")
    out = []
    rng = np.random.default_rng(2)
    for i in range(9):
        p = rng.normal(size=3) * 0.12
        out.append(ico_sphere(0.14, 2, "#ef476f" if i % 2 else "#adb5bd", shine=0.6).moved(tuple(p + [0, 1.2, 0])))
    for k, rot in enumerate(((70, 0, 0), (70, 60, 0), (70, 120, 0))):
        orbit = [(1.0 * math.cos(a), 0, 1.0 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 64, endpoint=False)]
        out.append(tube(orbit, 0.015, 5, mix(c, "#fff", 0.3), closed=True, emissive=True, shadow=False).moved(
            (0, 1.2, 0), rot))
        a = t * 2.2 + k * 2.1
        out.append(ico_sphere(0.08, 1, c, emissive=True).moved((math.cos(a), 0, math.sin(a))).moved((0, 1.2, 0), rot))
    return out


def m_virus(t=0, color=None):
    c = _c(color, "#e63946")
    body = ico_sphere(0.6, 2, c, shine=0.3)
    out = [body]
    d = ico_sphere(1, 1).v
    for p in d[::2]:
        a = p / np.linalg.norm(p)
        tip = a * 0.85
        out.append(tube([a * 0.55, tip], 0.03, 5, "#ffb4a2"))
        out.append(ico_sphere(0.07, 0, "#ffb4a2").moved(tuple(tip)))
    return M(out, (0, 1.2, 0), (t * 10, t * 20, 0))


def m_cell(t=0, color=None):
    c = _c(color, "#90e0ef")
    mem = ico_sphere(0.95, 3, c, alpha=0.45, shine=0.8, shadow=True)
    nuc = ico_sphere(0.38, 2, "#7209b7").moved((0.1, 0.05, 0))
    out = [nuc]
    rng = np.random.default_rng(1)
    for k in range(7):
        p = rng.normal(size=3)
        p = p / np.linalg.norm(p) * rng.uniform(0.45, 0.75)
        out.append(uv_sphere(0.1, 10, 6, "#f77f00").moved(tuple(p), (0, 0, 0), (1.6, 0.8, 0.8)))
    out.append(mem)
    return M(out, (0, 1.1, 0), (0, t * 12, 0))


def m_dna(t=0, color=None, turns=2.2, height=2.6):
    out = []
    n = 80
    c1, c2 = _c(color, "#4361ee"), "#f72585"
    for strand, c, off in ((0, c1, 0), (1, c2, math.pi)):
        path = [(0.55 * math.cos(2 * math.pi * turns * i / n + off + t),
                 0.2 + height * i / n,
                 0.55 * math.sin(2 * math.pi * turns * i / n + off + t)) for i in range(n + 1)]
        out.append(tube(path, 0.07, 8, c, shine=0.6))
    cols = ["#06d6a0", "#ffd166", "#ef476f", "#118ab2"]
    for i in range(2, n - 1, 4):
        a = 2 * math.pi * turns * i / n + t
        y = 0.2 + height * i / n
        p1 = (0.55 * math.cos(a), y, 0.55 * math.sin(a))
        p2 = (0.55 * math.cos(a + math.pi), y, 0.55 * math.sin(a + math.pi))
        mid = tuple((np.array(p1) + np.array(p2)) / 2)
        out.append(tube([p1, mid], 0.04, 6, cols[(i // 4) % 4]))
        out.append(tube([mid, p2], 0.04, 6, cols[(i // 4 + 2) % 4]))
    return out


def m_brain(t=0, color=None):
    c = _c(color, "#ffafcc")
    out = []
    for side in (-1, 1):
        h = ico_sphere(0.62, 3, c, shine=0.3)
        v = h.v
        bump = 0.05 * np.sin(v[:, 0] * 18) * np.sin(v[:, 1] * 16) * np.sin(v[:, 2] * 17)
        h.v = v * (1 + bump[:, None])
        out.append(h.moved((side * 0.32, 1.2, 0), (0, 0, 0), (0.75, 0.85, 1.1)))
    stem = cylinder(0.14, 0.55, 12, mix(c, "#000", 0.1)).moved((0, 0.35, -0.2))
    return [stem] + out


def m_person(t=0, color=None):
    """A smooth faceless mannequin token (for crowds and 'people' scenes)."""
    c = _c(color, "#4361ee")
    body = lathe([(0.0001, 0.0), (0.28, 0.02), (0.3, 0.5), (0.26, 0.85), (0.16, 1.0), (0.0001, 1.02)], 18, c,
                 shine=0.4)
    head = ico_sphere(0.2, 2, c, shine=0.4).moved((0, 1.22, 0))
    return [body, head]


def m_people(t=0, color=None):
    out = []
    for k, (x, z, s, cc) in enumerate(((-0.6, 0.1, 0.9, "#f72585"), (0, -0.2, 1.05, "#4361ee"),
                                       (0.6, 0.1, 0.85, "#2a9d8f"))):
        out += M(m_person(t, color or cc), (x, 0.03 * abs(math.sin(t * 3 + k)), z), (0, 0, 0), s)
    return out


def m_car(t=0, color=None):
    c = _c(color, "#e63946")
    body = rounded_box(2.0, 0.45, 0.95, 0.15, 3, c, shine=0.9).moved((0, 0.25, 0))
    cab = rounded_box(1.1, 0.42, 0.85, 0.15, 3, c, shine=0.9).moved((-0.1, 0.62, 0))
    glass = rounded_box(1.12, 0.3, 0.87, 0.1, 2, "#a8dadc", shine=1.0).moved((-0.1, 0.68, 0))
    out = [body, cab, glass]
    for x in (-0.62, 0.62):
        for z in (-0.47, 0.47):
            w = cylinder(0.24, 0.16, 18, "#212529").moved((0, -0.08, 0), (90, 0, 0)).moved((0, 0, 0),
                                                                                         (0, 0, -t * 200))
            out.append(w.moved((x, 0.24, z)))
            out.append(cylinder(0.12, 0.17, 12, SILVER, shine=1.0).moved((0, -0.085, 0), (90, 0, 0)).moved(
                (x, 0.24, z)))
    out.append(box(0.05, 0.12, 0.2, "#fff3b0", emissive=True).moved((1.0, 0.33, 0.3)))
    out.append(box(0.05, 0.12, 0.2, "#fff3b0", emissive=True).moved((1.0, 0.33, -0.3)))
    return out


def m_truck(t=0, color=None):
    c = _c(color, "#4361ee")
    out = [rounded_box(1.9, 1.0, 1.0, 0.06, 2, "#f1faee").moved((-0.4, 0.3, 0)),
           rounded_box(0.8, 0.8, 0.95, 0.12, 3, c).moved((1.0, 0.3, 0)),
           box(0.05, 0.35, 0.8, "#a8dadc").moved((1.41, 0.65, 0))]
    for x in (-1.0, -0.2, 1.0):
        for z in (-0.5, 0.5):
            out.append(cylinder(0.24, 0.16, 18, "#212529").moved((0, -0.08, 0), (90, 0, 0)).moved((x, 0.24, z)))
    return out


def m_plane(t=0, color=None):
    c = _c(color, "#f1faee")
    body = lathe([(0.0001, -1.4), (0.18, -1.2), (0.25, -0.6), (0.25, 0.8), (0.12, 1.4), (0.0001, 1.5)], 20, c,
                 shine=0.8).moved((0, 0, 0), (90, 0, 0))
    wing = extrude([(-1.6, -0.1), (1.6, -0.1), (1.5, 0.2), (0.2, 0.5), (-0.2, 0.5), (-1.5, 0.2)], 0.06, c)
    wing = wing.moved((0, 0, 0), (90, 0, 0))
    tail = extrude([(-0.6, 0.0), (0.6, 0.0), (0.5, 0.18), (-0.5, 0.18)], 0.04, c).moved((0, 0, 0), (90, 0, 0))
    fin = extrude([(0, 0), (0.45, 0), (0.1, 0.55), (-0.05, 0.55)], 0.05, "#e63946").moved((0, 0, 0), (0, 90, 0))
    out = [body, wing.moved((0, 0, 0.1)), tail.moved((0, 0, 1.2)), fin.moved((0, 0.2, 1.0))]
    for x in (-0.75, 0.75):
        out.append(cylinder(0.11, 0.45, 12, "#adb5bd").moved((0, -0.2, 0), (90, 0, 0)).moved((x, -0.15, -0.1)))
    return M(out, (0, 1.2 + 0.08 * math.sin(t * 1.5), 0), (5 * math.sin(t), -90, 4 * math.sin(t * 0.7)))


def m_ship(t=0, color=None):
    c = _c(color, "#e63946")
    hull = extrude([(-1.3, 0.35), (1.5, 0.35), (1.0, -0.15), (-1.1, -0.15)], 0.8, c).moved((0, 0, 0), (0, 0, 0))
    deck = box(1.2, 0.45, 0.6, "#f1faee").moved((-0.3, 0.35, 0))
    stack = cylinder(0.14, 0.5, 14, "#343a40").moved((0.1, 0.8, 0))
    water = disc(2.4, 48, "#48cae4", y=0.0, alpha=0.7, shadow=False)
    bob = 0.05 * math.sin(t * 1.4)
    return [water] + M([hull, deck, stack], (0, 0.2 + bob, 0), (0, 0, 2 * math.sin(t)))


def m_satellite(t=0, color=None):
    body = rounded_box(0.6, 0.6, 0.6, 0.05, 2, _c(color, GOLD), shine=1.0, center_y=True)
    out = [body]
    for s in (-1, 1):
        out.append(box(1.0, 0.03, 0.5, "#1d3557", shine=1.0, center_y=True).moved((s * 0.85, 0, 0)))
        out.append(cylinder(0.02, 0.3, 6, SILVER).moved((0, 0, 0), (0, 0, 90)).moved((s * 0.3, 0, 0)))
    dish = lathe([(0.0001, 0), (0.3, 0.1)], 20, "#f1faee", caps=False, double=True).moved((0, 0.3, 0))
    out.append(dish)
    return M(out, (0, 1.3, 0), (20, t * 15, 10))


def m_wind_turbine(t=0, color=None):
    c = _c(color, "#f8f9fa")
    tower = cylinder(0.1, 2.0, 14, c, r_top=0.05)
    nac = rounded_box(0.22, 0.18, 0.4, 0.06, 2, c, center_y=True).moved((0, 2.05, 0))
    out = [tower, nac]
    for k in range(3):
        blade = extrude([(0, -0.05), (1.0, -0.02), (1.05, 0.03), (0, 0.07)], 0.02, c)
        out.append(blade.moved((0, 0, 0), (0, 0, k * 120 + t * 90)).moved((0, 2.05, 0.22)))
    out.append(ico_sphere(0.07, 1, c).moved((0, 2.05, 0.23)))
    return out


def m_solar_panel(t=0, color=None):
    panel = box(1.6, 0.05, 1.0, "#1d3557", shine=1.0, center_y=True)
    out = [cylinder(0.05, 0.6, 10, SILVER)]
    grid = []
    for i in range(1, 6):
        grid.append(box(0.012, 0.055, 1.0, "#a8dadc", center_y=True).moved((-0.8 + i * 0.267, 0, 0)))
    for j in range(1, 3):
        grid.append(box(1.6, 0.055, 0.012, "#a8dadc", center_y=True).moved((0, 0, -0.5 + j * 0.333)))
    out += M([panel] + grid, (0, 0.75, 0), (30, 0, 0))
    return out


def m_castle(t=0, color=None):
    c = _c(color, "#ced4da")
    out = [box(2.0, 0.9, 1.4, c)]
    for x in (-1, 1):
        for z in (-0.7, 0.7):
            out.append(cylinder(0.28, 1.4, 14, mix(c, "#000", 0.08)).moved((x, 0, z)))
            out.append(cone(0.34, 0.5, 14, "#9d0208").moved((x, 1.4, z)))
    for i in range(7):
        out.append(box(0.16, 0.18, 0.16, c).moved((-0.84 + i * 0.28, 0.9, 0.62)))
    out.append(extrude([(-0.22, 0), (0.22, 0), (0.22, 0.35), (0, 0.5), (-0.22, 0.35)], 0.05, "#6b4f3f").moved(
        (0, 0, 0.71)))
    flag = extrude([(0, 0), (0.35, 0.1), (0, 0.2)], 0.02, "#ffb703").moved((0, 0, 0), (0, 10 * math.sin(t * 3), 0))
    out += [cylinder(0.02, 0.5, 6, "#495057").moved((1, 1.85, -0.7)), flag.moved((1, 2.15, -0.7))]
    return out


def m_temple(t=0, color=None):
    c = _c(color, "#f1faee")
    out = [box(2.4, 0.15, 1.5, c), box(2.2, 0.15, 1.3, c).moved((0, 0.15, 0))]
    for i in range(6):
        for z in (-0.5, 0.5):
            out.append(cylinder(0.09, 1.2, 12, c).moved((-0.9 + i * 0.36, 0.3, z)))
    out.append(box(2.3, 0.15, 1.35, c).moved((0, 1.5, 0)))
    out.append(extrude([(-1.2, 0), (1.2, 0), (0, 0.4)], 1.35, c).moved((0, 1.65, 0)))
    return out


def m_bridge(t=0, color=None):
    c = _c(color, "#e63946")
    out = [box(3.4, 0.12, 0.7, "#6c757d").moved((0, 0.55, 0))]
    for x in (-1.1, 1.1):
        for z in (-0.32, 0.32):
            out.append(box(0.1, 1.8, 0.1, c).moved((x, 0, z)))
    for z in (-0.32, 0.32):
        cable = [(x, 0.67 + 1.1 * ((x / 1.1) ** 2) if abs(x) <= 1.1 else 1.77 - 0.5 * (abs(x) - 1.1), z)
                 for x in np.linspace(-1.7, 1.7, 30)]
        out.append(tube(cable, 0.025, 5, c))
    out.append(disc(2.2, 40, "#48cae4", y=0.0, alpha=0.6, shadow=False))
    return out


def m_dollar(t=0, color=None):
    return m_coin(t, color)


def m_bitcoin(t=0, color=None):
    return m_coin(t, color or "#f7931a")


def m_lock(t=0, color=None):
    c = _c(color, GOLD)
    body = rounded_box(1.1, 0.9, 0.4, 0.1, 3, c, shine=1.0)
    shackle = torus(0.35, 0.08, 24, 8, SILVER, shine=1.0).moved((0, 0, 0), (90, 0, 0)).moved((0, 0.9, 0))
    hole = cylinder(0.09, 0.05, 12, "#343a40").moved((0, 0, 0), (90, 0, 0)).moved((0, 0.4, 0.2))
    return M([shackle, body, hole], (0, 0.3, 0), (0, 20 * math.sin(t * 0.7), 0))


def m_key(t=0, color=None):
    c = _c(color, GOLD)
    bow = torus(0.3, 0.09, 24, 8, c, shine=1.0).moved((0, 0, 0), (90, 0, 0))
    shaft = box(1.1, 0.12, 0.12, c, shine=1.0, center_y=True).moved((0.85, 0, 0))
    teeth = [box(0.1, 0.22, 0.1, c, center_y=True).moved((1.15 + k * 0.17, -0.15, 0)) for k in range(2)]
    return M([bow, shaft] + teeth, (-0.4, 1.0, 0), (0, t * 25, 0))


def m_magnet(t=0, color=None):
    path = [(math.cos(a) * 0.5, 1.2 + math.sin(a) * 0.5, 0) for a in np.linspace(0, math.pi, 20)]
    path = [(0.5, 0.4, 0)] + path + [(-0.5, 0.4, 0)]
    out = [tube(path, 0.2, 12, _c(color, "#e63946"))]
    for x in (0.5, -0.5):
        out.append(cylinder(0.2, 0.3, 12, SILVER, shine=1.0).moved((x, 0.12, 0)))
    return out


def m_barrel(t=0, color=None):
    c = _c(color, "#264653")
    out = [lathe([(0.45, 0), (0.5, 0.6), (0.45, 1.2)], 24, c, shine=0.5)]
    for y in (0.2, 0.6, 1.0):
        out.append(torus(0.49 if y == 0.6 else 0.47, 0.025, 28, 5, "#adb5bd").moved((0, y, 0)))
    return out


def m_bottle(t=0, color=None):
    c = _c(color, "#2a9d8f")
    return [lathe([(0.0001, 0), (0.35, 0.02), (0.37, 0.9), (0.3, 1.15), (0.12, 1.35), (0.12, 1.6),
                   (0.0001, 1.62)], 24, c, alpha=0.75, shine=1.0)]


def m_pill(t=0, color=None):
    a = lathe([(0.0001, 0), (0.2, 0.06), (0.28, 0.2), (0.3, 0.45)], 20, _c(color, "#ef476f"), shine=0.8)
    b = lathe([(0.3, 0.45), (0.28, 0.7), (0.2, 0.84), (0.0001, 0.9)], 20, "#f1faee", shine=0.8)
    return M([a, b], (0, 1.0, 0), (60, t * 30, 20))


def m_tooth(t=0, color=None):
    crown = rounded_box(0.9, 0.7, 0.8, 0.28, 4, _c(color, "#fdfcdc"), shine=0.9).moved((0, 0.7, 0))
    roots = [cone(0.2, -0.7, 12, "#fdfcdc").moved((x, 0.8, 0)) for x in (-0.22, 0.22)]
    return roots + [crown]


def m_dice(t=0, color=None):
    c = _c(color, "#f1faee")
    out = [rounded_box(1.0, 1.0, 1.0, 0.15, 4, c, shine=0.6, center_y=True)]
    for (x, y) in ((0, 0), (-0.25, -0.25), (0.25, 0.25)):
        out.append(cylinder(0.08, 0.02, 10, "#e63946").moved((0, 0, 0), (90, 0, 0)).moved((x, y, 0.51)))
    for (x, z) in ((-0.25, -0.25), (0.25, 0.25)):
        out.append(cylinder(0.08, 0.02, 10, "#212529").moved((x, 0.5, z)))
    return M(out, (0, 0.95, 0), (20 + t * 20, 35 + t * 30, 0))


def m_chess(t=0, color=None):
    c = _c(color, "#212529")
    return [lathe([(0.45, 0), (0.45, 0.12), (0.32, 0.2), (0.2, 0.35), (0.14, 0.9), (0.28, 1.0), (0.12, 1.08),
                   (0.0001, 1.1)], 24, c, shine=0.9), ico_sphere(0.2, 2, c, shine=0.9).moved((0, 1.25, 0))]


def m_crown(t=0, color=None):
    c = _c(color, GOLD)
    pts = []
    for i in range(10):
        a = 2 * math.pi * i / 10
        pts.append((0.6 * math.cos(a), 0.6 * math.sin(a)))
    band = cylinder(0.6, 0.35, 30, c, shine=1.0)
    band.double = True
    out = [band]
    for k in range(6):
        a = 2 * math.pi * k / 6
        out.append(cone(0.12, 0.4, 8, c, shine=1.0).moved((0.55 * math.cos(a), 0.35, 0.55 * math.sin(a))))
        out.append(ico_sphere(0.06, 1, "#e63946", shine=1.0).moved((0.55 * math.cos(a), 0.78, 0.55 * math.sin(a))))
    return M(out, (0, 0.5, 0), (0, t * 20, 0))


def m_atom_simple(t=0, color=None):
    return m_atom(t, color)


def m_molecule(t=0, color=None):
    from .molecules import molecule_meshes
    return M(molecule_meshes("H2O", t), (0, 1.2, 0))


def m_bar_chart(t=0, color=None):
    out = [rounded_box(2.2, 0.08, 1.0, 0.03, 2, "#dee2e6")]
    for k, h in enumerate((0.6, 1.0, 1.4, 1.9)):
        out.append(rounded_box(0.36, h, 0.36, 0.04, 2, PALETTE[k]).moved((-0.75 + k * 0.5, 0.08, 0)))
    return out


def m_pie_chart(t=0, color=None):
    out = []
    a0 = 0
    for k, frac in enumerate((0.4, 0.25, 0.2, 0.15)):
        a1 = a0 + frac * 2 * math.pi
        pts = [(0, 0)] + [(math.cos(a), math.sin(a)) for a in np.linspace(a0, a1, max(3, int(frac * 48)))]
        mid = (a0 + a1) / 2
        pop = 0.12 if k == 0 else 0.0
        w = extrude(pts, 0.3, PALETTE[k]).moved((pop * math.cos(mid), pop * math.sin(mid), 0), (90, 0, 0))
        out.append(w)
        a0 = a1
    return M(out, (0, 0.2, 0), (0, t * 15, 0))


def m_target(t=0, color=None):
    out = []
    for k, (r, c) in enumerate(((1.0, "#e63946"), (0.75, "#f1faee"), (0.5, "#e63946"), (0.25, "#f1faee"))):
        out.append(cylinder(r, 0.1 + 0.02 * k, 40, c))
    arrow = [cylinder(0.03, 1.2, 8, WOOD).moved((0, 0, 0), (90, 0, 0)).moved((0, 0.12, 0.0)),
             cone(0.08, -0.2, 8, SILVER).moved((0, 0, 0), (90, 0, 0)).moved((0, 0.12, 0.0))]
    return M(out, (0, 1.1, 0), (80, 0, 0)) + M(arrow, (0.1, 1.15, 0.05), (0, 0, 0))


def m_flag(t=0, color=None):
    pole = cylinder(0.04, 2.2, 10, "#adb5bd")
    n = 16
    pts_top, pts_bot = [], []
    for i in range(n + 1):
        x = 1.3 * i / n
        z = 0.12 * math.sin(x * 3 - t * 4) * (x / 1.3)
        pts_top.append((x, 2.1, z))
        pts_bot.append((x, 1.35, z))
    v = pts_top + pts_bot
    f = []
    for i in range(n):
        f += [(i, n + 1 + i, i + 1), (i + 1, n + 1 + i, n + 2 + i)]
    cloth = Mesh(v, f, _c(color, "#e63946"), double=True)
    return [pole, cloth]


def m_signpost(t=0, color=None):
    out = [cylinder(0.05, 1.8, 10, WOOD)]
    for k, (y, ang) in enumerate(((1.5, 20), (1.15, -25))):
        out.append(extrude(arrow_poly(1.2, 0.3, 0.25, 0.3), 0.06, PALETTE[k]).moved((0.4, 0, 0)).moved(
            (0, y, 0), (0, ang, 0)))
    return out


def m_robot(t=0, color=None):
    c = _c(color, "#adb5bd")
    body = rounded_box(0.9, 0.9, 0.6, 0.12, 3, c, shine=0.8).moved((0, 0.55, 0))
    head = rounded_box(0.7, 0.5, 0.5, 0.12, 3, c, shine=0.8).moved((0, 1.5, 0))
    eyes = [box(0.12, 0.08, 0.02, "#4cc9f0", emissive=True).moved((x, 1.72, 0.26)) for x in (-0.15, 0.15)]
    ant = [cylinder(0.02, 0.25, 6, "#495057").moved((0, 2.0, 0)),
           ico_sphere(0.06, 1, "#ef476f", emissive=True).moved((0, 2.27, 0))]
    neck = cylinder(0.1, 0.1, 10, "#495057").moved((0, 1.42, 0))
    wave = 30 * math.sin(t * 3)
    arms = [rounded_box(0.18, 0.7, 0.18, 0.08, 2, c, center_y=True).moved((0, -0.3, 0)).moved(
        (0, 0, 0), (0, 0, s * (15 + (wave if s > 0 else 0)))).moved((s * 0.55, 1.35, 0)) for s in (-1, 1)]
    legs = [rounded_box(0.22, 0.55, 0.22, 0.08, 2, "#495057").moved((x, 0, 0)) for x in (-0.22, 0.22)]
    return [body, head, neck] + eyes + ant + arms + legs


def m_heartbeat(t=0, color=None):
    return m_heart(t, color)


def m_water_drop(t=0, color=None):
    return [lathe([(0.0001, 0.0), (0.4, 0.1), (0.55, 0.4), (0.45, 0.75), (0.22, 1.1), (0.0001, 1.45)], 24,
                  _c(color, "#48cae4"), alpha=0.85, shine=1.0).moved((0, 0.3 + 0.05 * math.sin(t * 2), 0))]


def m_fire(t=0, color=None):
    out = [cylinder(0.08, 1.0, 8, "#6b4f3f").moved((0, -0.5, 0)).moved((0, 0.08, 0), (90, a, 0))
           for a in (30, -30, 90)]
    for k, (c, s) in enumerate((("#e85d04", 1.0), ("#faa307", 0.7), ("#ffea00", 0.42))):
        f = 1 + 0.08 * math.sin(t * 9 + k)
        out.append(lathe([(0.0001, 0.1), (0.45 * s, 0.3), (0.35 * s, 0.8 * s * f), (0.0001, 1.5 * s * f)], 12, c,
                         emissive=True, alpha=0.9, shadow=False).moved((0, 0, 0.12 * k), (0, t * 40 * (k + 1), 0)))
    return out


def m_snowflake(t=0, color=None):
    out = []
    c = _c(color, "#caf0f8")
    for k in range(6):
        a = k * 60
        out.append(box(0.08, 1.0, 0.05, c, center_y=True, emissive=True).moved((0, 0.5, 0)).moved((0, 0, 0),
                                                                                              (0, 0, a)))
        out.append(box(0.06, 0.3, 0.05, c, emissive=True).moved((0, 0.6, 0), (0, 0, 40)).moved((0, 0, 0), (0, 0, a)))
        out.append(box(0.06, 0.3, 0.05, c, emissive=True).moved((0, 0.6, 0), (0, 0, -40)).moved((0, 0, 0), (0, 0, a)))
    return M(out, (0, 1.2, 0), (0, t * 30, 0))


def m_question(t=0, color=None):
    c = _c(color, "#7209b7")
    path = [(0.35 * math.cos(a), 0.55 + 0.35 * math.sin(a), 0) for a in np.linspace(math.pi * 1.05, -math.pi * 0.45, 18)]
    path += [(0.0, 0.05, 0), (0.0, -0.15, 0)]
    out = [tube(path, 0.09, 10, c), ico_sphere(0.11, 2, c).moved((0, -0.45, 0))]
    return M(out, (0, 1.1, 0), (0, 25 * math.sin(t), 0))


def m_exclamation(t=0, color=None):
    c = _c(color, "#ef476f")
    out = [lathe([(0.07, -0.1), (0.16, 0.9), (0.0001, 0.95)], 14, c), ico_sphere(0.12, 2, c).moved((0, -0.35, 0))]
    return M(out, (0, 0.9, 0), (0, 25 * math.sin(t), 0))


def m_checkmark(t=0, color=None):
    return [extrude([(-0.6, 0.1), (-0.35, 0.35), (-0.1, 0.1), (0.5, 0.75), (0.75, 0.5), (-0.1, -0.35)], 0.25,
                    _c(color, "#06d6a0"), shine=0.6).moved((0, 1.0, 0), (0, 20 * math.sin(t), 0), 1.2)]


def m_cross(t=0, color=None):
    w = 0.22
    pts = [(-w, 0.75), (w, 0.75), (w, w), (0.75, w), (0.75, -w), (w, -w), (w, -0.75), (-w, -0.75), (-w, -w),
           (-0.75, -w), (-0.75, w), (-w, w)]
    return [extrude(pts, 0.25, _c(color, "#ef476f"), shine=0.6).moved((0, 1.0, 0), (0, 20 * math.sin(t), 45))]


def m_warning(t=0, color=None):
    tri = extrude([(-0.9, -0.75), (0.9, -0.75), (0, 0.85)], 0.2, _c(color, "#ffd60a"), shine=0.5)
    bar = box(0.14, 0.6, 0.05, "#212529").moved((0, -0.3, 0.11))
    dot = box(0.14, 0.14, 0.05, "#212529").moved((0, -0.6, 0.11))
    return M([tri, bar, dot], (0, 1.0, 0), (0, 20 * math.sin(t * 0.8), 0))


def m_lungs(t=0, color=None):
    c = _c(color, "#ff8fab")
    breathe = 1 + 0.06 * math.sin(t * 2)
    out = [tube([(0, 2.1, 0), (0, 1.55, 0)], 0.09, 10, "#e5989b")]
    for s in (-1, 1):
        out.append(tube([(0, 1.55, 0), (s * 0.3, 1.35, 0)], 0.07, 8, "#e5989b"))
        l = ico_sphere(0.5, 2, c).moved((0, 0, 0), (0, 0, 0), (0.75 * breathe, 1.25 * breathe, 0.6 * breathe))
        out.append(l.moved((s * 0.5, 1.15, 0)))
    return out


def m_heart_organ(t=0, color=None):
    beat = 1 + 0.07 * max(0, math.sin(t * 7))
    return [extrude(heart_poly(), 0.6, _c(color, "#c9184a"), shine=0.6).moved((0, 0, 0), (0, 0, 0), beat * 0.9)
            .moved((0, 1.1, 0), (0, t * 20, 0))]


def m_microscope(t=0, color=None):
    c = _c(color, "#f1faee")
    out = [rounded_box(1.0, 0.15, 0.8, 0.04, 2, "#343a40"),
           box(0.15, 1.2, 0.15, c).moved((0, 0.15, -0.25)),
           box(0.6, 0.06, 0.5, "#343a40").moved((0, 0.55, 0.05)),
           cylinder(0.12, 0.9, 16, c).moved((0, 0, 0), (-25, 0, 0)).moved((0, 0.85, -0.1)),
           cylinder(0.08, 0.3, 12, "#343a40").moved((0, 0, 0), (180, 0, 0)).moved((0, 0.9, 0.0))]
    return out


def m_telescope(t=0, color=None):
    c = _c(color, "#f1faee")
    tube_ = cylinder(0.18, 1.6, 20, c, r_top=0.22).moved((0, -0.8, 0)).moved((0, 0, 0), (55, 0, 0))
    out = [tube_.moved((0, 1.3, 0))]
    for a in (0, 120, 240):
        ra = math.radians(a)
        out.append(tube([(0, 1.3, 0), (0.6 * math.cos(ra), 0, 0.6 * math.sin(ra))], 0.03, 6, "#495057"))
    return out


def m_anchor(t=0, color=None):
    c = _c(color, "#495057")
    out = [cylinder(0.06, 1.4, 10, c).moved((0, 0.3, 0)), torus(0.15, 0.04, 16, 6, c).moved((0, 0, 0), (90, 0, 0))
           .moved((0, 1.85, 0)), box(0.7, 0.08, 0.08, c, center_y=True).moved((0, 1.5, 0))]
    arc = [(0.6 * math.cos(a), 0.6 + 0.6 * math.sin(a) * 0.0 - 0.6 * math.sin(a), 0)
           for a in np.linspace(0, math.pi, 16)]
    arc = [(0.6 * math.cos(a), 0.9 - 0.6 * math.sin(a), 0) for a in np.linspace(0, math.pi, 16)]
    out.append(tube(arc, 0.06, 8, c))
    return out


def m_sword_free_placeholder(t=0, color=None):  # not offered: keep the library free of weapons
    return m_star(t, color)



# ---------------------------------------------------------------- Christmas
XMAS_COLORS = ["#e63946", "#ffd166", "#4cc9f0", "#f72585", "#80ed99", "#ffffff"]


def m_christmas_tree(t=0, color=None):
    """A decorated Christmas tree: ornaments, twinkling lights, a gold star on top."""
    c = _c(color, "#2d6a4f")
    out = [cylinder(0.14, 0.45, 10, "#7f4f24")]
    tiers = ((0.35, 0.85), (0.85, 0.68), (1.3, 0.5), (1.7, 0.32))
    for i, (y, r) in enumerate(tiers):
        out.append(cone(r, 0.75, 14, mix(c, "#fff", 0.05 * i)).moved((0, y, 0)))
    k = 0
    for i, (y, r) in enumerate(tiers):
        n = 7 - i
        for j in range(n):
            a = 2 * math.pi * (j + 0.5 * i) / n
            rr = r * 0.78
            col = XMAS_COLORS[k % len(XMAS_COLORS)]
            on = math.sin(t * 3 + k * 1.7) > -0.2
            out.append(ico_sphere(0.075, 1, col, shine=1.0, emissive=on).moved(
                (rr * math.cos(a), y + 0.12, rr * math.sin(a))))
            k += 1
    out.append(extrude(star_poly(), 0.12, "#ffd166", shine=0.9, emissive=True).moved((0, 0, 0), (0, 0, 0), 0.3)
               .moved((0, 2.52, 0)))
    return out


def m_present(t=0, color=None):
    """A wrapped gift box with a ribbon and bow."""
    c = _c(color, "#e63946")
    rib = "#ffd166" if c.lower() != "#ffd166" else "#e63946"
    out = [rounded_box(0.6, 0.45, 0.6, 0.03, 2, c, shine=0.6).moved((0, 0.225, 0)),
           box(0.62, 0.47, 0.1, rib), box(0.1, 0.47, 0.62, rib)]
    out.append(torus(0.09, 0.03, 12, 6, rib).moved((0, 0, 0), (90, 0, 35)).moved((-0.07, 0.5, 0)))
    out.append(torus(0.09, 0.03, 12, 6, rib).moved((0, 0, 0), (90, 0, -35)).moved((0.07, 0.5, 0)))
    return out


def m_presents(t=0, color=None):
    out = []
    for (x, z, s, c) in ((-0.45, 0.1, 1.0, "#e63946"), (0.35, -0.1, 0.8, "#4cc9f0"), (0.05, 0.45, 0.65, "#80ed99"),
                         (0.5, 0.45, 0.55, "#ffd166")):
        out += M(m_present(t, c), (x, 0, z), (0, 20 * x, 0), s)
    return out


def m_snowman(t=0, color=None):
    out = [ico_sphere(0.5, 2, "#f8f9fa").moved((0, 0.45, 0)), ico_sphere(0.36, 2, "#f8f9fa").moved((0, 1.12, 0)),
           ico_sphere(0.25, 2, "#f8f9fa").moved((0, 1.6, 0))]
    out.append(cone(0.05, 0.3, 8, "#fb8500").moved((0, 0, 0), (90, 0, 0)).moved((0, 1.6, 0.25)))
    for x in (-0.08, 0.08):
        out.append(ico_sphere(0.03, 0, "#212529").moved((x, 1.68, 0.22)))
    for y in (1.2, 1.05, 0.9):
        out.append(ico_sphere(0.035, 0, "#212529").moved((0, y, 0.35)))
    out.append(torus(0.24, 0.06, 16, 6, _c(color, "#e63946")).moved((0, 1.4, 0)))
    out.append(cylinder(0.2, 0.28, 12, "#212529").moved((0, 1.8, 0)))
    out.append(cylinder(0.3, 0.03, 12, "#212529").moved((0, 1.8, 0)))
    for s in (-1, 1):
        out.append(tube([(0.3 * s, 1.15, 0), (0.6 * s, 1.35, 0), (0.75 * s, 1.5, 0)], 0.025, 5, "#7f4f24"))
    return out


def m_house_xmas(t=0, color=None):
    """A house decorated for Christmas: snow on the roof, twinkling lights, a wreath on the door."""
    out = m_house(t, color or "#9d0208")
    snow = extrude([(-1.05, 0), (1.05, 0), (0, 0.8)], 1.56, "#ffffff", side_color="#e9ecef").moved((0, 1.06, 0))
    out.append(snow)
    for k in range(13):  # lights along both roof edges
        f = k / 12
        for s in (-1, 1):
            x, y = s * (1.0 - f), 1.0 + 0.75 * f
            col = XMAS_COLORS[(k + (s > 0) * 3) % 5]
            out.append(ico_sphere(0.05, 0, col, emissive=math.sin(t * 4 + k + s) > -0.3, shadow=False).moved(
                (x, y, 0.8)))
    out.append(torus(0.13, 0.045, 14, 6, "#2d6a4f").moved((0, 0, 0), (90, 0, 0)).moved((0, 0.38, 0.69)))
    out.append(ico_sphere(0.035, 0, "#e63946").moved((0, 0.27, 0.71)))
    return out



# ---------------------------------------------------------------- more subjects
def m_bee(t=0, color=None):
    """A honeybee: striped body, head, see-through wings that buzz."""
    out = []
    for k, (x, r) in enumerate(((-0.32, 0.2), (-0.12, 0.23), (0.08, 0.22), (0.26, 0.17))):
        out.append(ico_sphere(r, 2, "#ffb703" if k % 2 == 0 else "#212529").moved((x, 0.9, 0)))
    out.append(ico_sphere(0.17, 2, "#212529").moved((0.48, 0.95, 0)))
    for z in (-1, 1):
        out.append(ico_sphere(0.04, 0, "#ffffff", emissive=True).moved((0.6, 1.0, 0.08 * z)))
        flap = 25 * math.sin(t * 40)
        wing = ico_sphere(0.22, 1, "#e0fbfc", shine=1.0)
        wing.v[:, 1] *= 0.12
        wing.v[:, 0] *= 0.7
        out.append(wing.moved((0, 0, 0.2 * z), (flap * z, 0, 0)).moved((0.05, 1.12, 0.12 * z)))
        out.append(tube([(0.55, 1.05, 0.05 * z), (0.65, 1.3, 0.15 * z), (0.72, 1.38, 0.22 * z)], 0.015, 4, "#212529"))
    out.append(cone(0.05, 0.15, 6, "#212529").moved((0, 0, 0), (0, 0, 90)).moved((-0.48, 0.9, 0)))
    return [o.moved((0, 0.08 * math.sin(t * 2.5), 0)) for o in out]


def m_beehive(t=0, color=None):
    c = _c(color, "#e9c46a")
    out = [lathe([(0.0001, 0.0), (0.55, 0.05), (0.7, 0.35), (0.66, 0.7), (0.55, 1.0), (0.38, 1.25), (0.15, 1.42),
                  (0.0001, 1.46)], 20, c)]
    for y, r in ((0.35, 0.71), (0.7, 0.67), (1.0, 0.56), (1.25, 0.39)):
        out.append(torus(r, 0.04, 24, 5, mix(c, "#000", 0.15)).moved((0, y, 0)))
    out.append(cylinder(0.13, 0.02, 12, "#3d2b1f").moved((0, 0, 0), (90, 0, 0)).moved((0, 0.3, 0.68)))
    return out


def m_iceberg(t=0, color=None):
    rng = np.random.default_rng(7)
    prof = [(1.6, 0), (1.4, 0.5), (1.0, 1.4), (0.6, 2.2), (0.25, 2.7), (0.0001, 2.9)]
    m = lathe(prof, 9, _c(color, "#e0fbfc"), shine=0.5)
    m.v[:, [0, 2]] *= rng.uniform(0.75, 1.2, (len(m.v), 1))
    m2 = lathe([(0.9, 0), (0.7, 0.6), (0.3, 1.3), (0.0001, 1.5)], 7, "#caf0f8")
    m2.v[:, [0, 2]] *= rng.uniform(0.8, 1.2, (len(m2.v), 1))
    return [m, m2.moved((1.1, 0, 0.4))]


def m_great_wall(t=0, color=None):
    """A stretch of a great stone wall with battlements and a watchtower (Great Wall of China, city walls)."""
    c = _c(color, "#b5a48b")
    out = []
    for k in range(9):
        x = -4 + k
        y = 0.25 * math.sin(k * 0.7)
        seg = box(1.02, 1.0, 0.8, c).moved((x, y, 0.15 * math.sin(k * 0.9)))
        out.append(seg)
        for s in (-1, 1):
            for j in range(2):
                out.append(box(0.25, 0.25, 0.12, mix(c, "#000", 0.1)).moved(
                    (x - 0.25 + 0.5 * j, y + 1.0, 0.15 * math.sin(k * 0.9) + 0.36 * s)))
    out.append(box(1.5, 2.2, 1.5, mix(c, "#000", 0.06)).moved((0.5, 0, 0)))
    for j in range(3):
        for s in (-1, 1):
            out.append(box(0.3, 0.3, 0.15, mix(c, "#000", 0.12)).moved((0.5 - 0.5 + 0.5 * j, 2.2, 0.7 * s)))
    out.append(extrude([(-0.85, 0), (0.85, 0), (0, 0.6)], 1.6, "#6a040f").moved((0.5, 2.5, 0)))
    return [o.moved((0, 0, 0), (0, 0, 0), 0.7) for o in out]


def m_pizza(t=0, color=None):
    out = [cylinder(1.0, 0.1, 32, "#e9c46a"), torus(0.97, 0.08, 32, 6, "#d4a373").moved((0, 0.1, 0)),
           cylinder(0.9, 0.04, 32, "#d62828").moved((0, 0.1, 0)), cylinder(0.86, 0.03, 32, "#ffe8a3").moved((0, 0.142, 0))]
    rng = np.random.default_rng(4)
    for k in range(9):
        a, r = rng.uniform(0, 6.28), rng.uniform(0.15, 0.7)
        out.append(cylinder(0.12, 0.03, 12, "#9d0208").moved((r * math.cos(a), 0.16, r * math.sin(a))))
    for k in range(6):
        a, r = rng.uniform(0, 6.28), rng.uniform(0.1, 0.7)
        leaf = ico_sphere(0.07, 0, "#2d6a4f")
        leaf.v[:, 1] *= 0.3
        out.append(leaf.moved((r * math.cos(a), 0.17, r * math.sin(a))))
    return [o.moved((0, 0.05, 0), (0, t * 15, 0)) for o in out]


# name -> (function, short description). The script writer may use any of these names.
MODELS = {
    "cube": (m_cube, "a rounded cube"), "sphere": (m_sphere, "a shiny ball"),
    "pyramid": (m_pyramid, "an Egyptian-style pyramid"), "crystal": (m_crystal, "a gem / crystal"),
    "star": (m_star, "a gold star"), "heart": (m_heart, "a heart shape (love, health)"),
    "shield": (m_shield, "a shield (security, protection)"), "arrow": (m_arrow, "an arrow pointing right"),
    "arrow_up": (m_arrow_up, "an arrow up (growth)"), "arrow_down": (m_arrow_down, "an arrow down (decline)"),
    "gear": (m_gear, "a turning gear (machines, process)"), "coin": (m_coin, "a spinning gold coin"),
    "coins": (m_coins, "stacks of coins (savings, wealth)"), "money": (m_money, "a stack of banknotes"),
    "money_bag": (m_money_bag, "a money bag"), "house": (m_house, "a house (home, housing)"),
    "christmas_tree": (m_christmas_tree, "a decorated Christmas tree with lights"),
    "present": (m_present, "a wrapped gift box"), "presents": (m_presents, "a pile of wrapped gifts"),
    "snowman": (m_snowman, "a snowman"), "bee": (m_bee, "a honeybee"), "beehive": (m_beehive, "a beehive"),
    "iceberg": (m_iceberg, "an iceberg"), "great_wall": (m_great_wall, "a great stone wall with a watchtower"),
    "pizza": (m_pizza, "a pizza"), "house_xmas": (m_house_xmas, "a house with Christmas lights and snow"),
    "building": (m_building, "an office building"), "skyscraper": (m_skyscraper, "a skyscraper"),
    "factory": (m_factory, "a factory with smoke (industry, pollution)"), "tree": (m_tree, "a leafy tree"),
    "pine": (m_pine, "a pine tree / forest"), "mountain": (m_mountain, "a snowy mountain"),
    "volcano": (m_volcano, "a smoking volcano"), "rocket": (m_rocket, "a rocket (space, launch, startup)"),
    "lightbulb": (m_lightbulb, "a glowing lightbulb (idea)"), "book": (m_book, "a stack of books"),
    "laptop": (m_laptop, "a laptop"), "phone": (m_phone, "a smartphone"), "computer": (m_computer, "a desktop PC"),
    "chip": (m_chip, "a computer chip / CPU"), "server": (m_server, "a server rack (data, cloud)"),
    "battery": (m_battery, "a battery (energy)"), "clock": (m_clock, "a clock with moving hands (time)"),
    "hourglass": (m_hourglass, "an hourglass (time running out)"), "trophy": (m_trophy, "a trophy (winning)"),
    "flask": (m_flask, "a bubbling lab flask (chemistry, science)"),
    "magnifier": (m_magnifier, "a magnifying glass (search, investigate)"),
    "globe": (m_globe, "a desk globe of the Earth"), "planet": (m_planet, "a ringed planet like Saturn"),
    "moon": (m_moon, "the Moon"), "sun": (m_sun, "the glowing Sun"), "cloud": (m_cloud, "a cloud"),
    "rain": (m_rain, "a rain cloud"), "lightning": (m_lightning, "a storm cloud with lightning"),
    "atom": (m_atom, "an atom with orbiting electrons"), "virus": (m_virus, "a virus particle"),
    "cell": (m_cell, "a biological cell"), "dna": (m_dna, "a DNA double helix"), "brain": (m_brain, "a brain"),
    "person": (m_person, "one person (faceless figure)"), "people": (m_people, "a small group of people"),
    "car": (m_car, "a car"), "truck": (m_truck, "a delivery truck (shipping, trade)"),
    "plane": (m_plane, "an airplane"), "ship": (m_ship, "a ship on water (trade, ocean)"),
    "satellite": (m_satellite, "a satellite"), "wind_turbine": (m_wind_turbine, "a wind turbine"),
    "solar_panel": (m_solar_panel, "a solar panel"), "castle": (m_castle, "a castle (medieval, kingdom)"),
    "temple": (m_temple, "a Greek/Roman temple (ancient history)"), "bridge": (m_bridge, "a suspension bridge"),
    "bitcoin": (m_bitcoin, "a crypto coin"), "lock": (m_lock, "a padlock (security, privacy)"),
    "key": (m_key, "a key (solution, access)"), "magnet": (m_magnet, "a magnet"),
    "barrel": (m_barrel, "an oil barrel"), "bottle": (m_bottle, "a bottle"), "pill": (m_pill, "a pill / medicine"),
    "tooth": (m_tooth, "a tooth"), "dice": (m_dice, "a die (chance, probability)"),
    "chess": (m_chess, "a chess piece (strategy)"), "crown": (m_crown, "a crown (king, power)"),
    "bar_chart": (m_bar_chart, "a small bar chart"), "pie_chart": (m_pie_chart, "a small pie chart"),
    "target": (m_target, "a target with an arrow (goals)"), "flag": (m_flag, "a waving flag"),
    "signpost": (m_signpost, "a signpost (choices, directions)"), "robot": (m_robot, "a robot (AI, automation)"),
    "water_drop": (m_water_drop, "a water drop"), "fire": (m_fire, "a campfire"),
    "snowflake": (m_snowflake, "a snowflake (cold, winter)"), "question": (m_question, "a question mark"),
    "exclamation": (m_exclamation, "an exclamation mark"), "checkmark": (m_checkmark, "a green check mark"),
    "cross": (m_cross, "a red X (wrong, no)"), "warning": (m_warning, "a warning sign"),
    "lungs": (m_lungs, "breathing lungs"), "heart_organ": (m_heart_organ, "a beating heart"),
    "microscope": (m_microscope, "a microscope"), "telescope": (m_telescope, "a telescope"),
    "anchor": (m_anchor, "an anchor"), "molecule": (m_molecule, "a water molecule"),
}

ALIASES = {
    "xmas_tree": "christmas_tree", "honeybee": "bee", "bees": "bee", "honeybees": "bee", "hive": "beehive",
    "wall": "great_wall", "great_wall_of_china": "great_wall", "watchtower": "great_wall", "pizzas": "pizza", "gift": "present", "gifts": "presents", "christmas_present": "present",
    "christmas_presents": "presents", "snow_man": "snowman", "frosty": "snowman",
    "idea": "lightbulb", "bulb": "lightbulb", "light_bulb": "lightbulb", "money_stack": "money", "cash": "money",
    "dollar": "coin", "gold": "coins", "savings": "coins", "wealth": "money_bag", "bank": "building",
    "office": "building", "city": "skyscraper", "home": "house", "earth": "globe", "world": "globe",
    "saturn": "planet", "space": "rocket", "launch": "rocket", "startup": "rocket", "idea_bulb": "lightbulb",
    "time": "clock", "watch": "clock", "deadline": "hourglass", "win": "trophy", "award": "trophy",
    "science": "flask", "chemistry": "flask", "lab": "flask", "search": "magnifier", "magnifying_glass": "magnifier",
    "research": "magnifier", "investigate": "magnifier", "weather": "cloud", "storm": "lightning",
    "electricity": "lightning", "energy": "battery", "power": "battery", "bacteria": "virus", "germ": "virus",
    "disease": "virus", "biology": "cell", "genetics": "dna", "gene": "dna", "mind": "brain", "think": "brain",
    "psychology": "brain", "human": "person", "man": "person", "woman": "person", "crowd": "people",
    "population": "people", "team": "people", "family": "people", "vehicle": "car", "transport": "truck",
    "shipping": "truck", "airplane": "plane", "flight": "plane", "boat": "ship", "ocean": "ship",
    "wind": "wind_turbine", "solar": "solar_panel", "renewable": "solar_panel", "medieval": "castle",
    "kingdom": "castle", "ancient": "temple", "rome": "temple", "greece": "temple", "crypto": "bitcoin",
    "security": "lock", "privacy": "lock", "password": "lock", "solution": "key", "oil": "barrel",
    "medicine": "pill", "drug": "pill", "health": "heart", "love": "heart", "chance": "dice",
    "probability": "dice", "gamble": "dice", "strategy": "chess", "king": "crown", "queen": "crown",
    "chart": "bar_chart", "graph": "bar_chart", "statistics": "bar_chart", "stats": "bar_chart",
    "goal": "target", "aim": "target", "choice": "signpost", "decision": "signpost", "ai": "robot",
    "automation": "robot", "water": "water_drop", "heat": "fire", "cold": "snowflake", "winter": "snowflake",
    "ice": "snowflake", "mystery": "question", "unknown": "question", "wrong": "cross", "no": "cross",
    "yes": "checkmark", "correct": "checkmark", "right": "checkmark", "danger": "warning", "risk": "warning",
    "breath": "lungs", "breathing": "lungs", "heartbeat": "heart_organ", "cardio": "heart_organ",
    "microbe": "virus", "astronomy": "telescope", "stars": "telescope", "gem": "crystal", "diamond": "crystal",
    "industry": "factory", "pollution": "factory", "manufacturing": "factory", "growth": "arrow_up",
    "increase": "arrow_up", "decline": "arrow_down", "decrease": "arrow_down", "process": "gear",
    "machine": "gear", "engineering": "gear", "mechanism": "gear", "data": "server", "cloud_computing": "server",
    "internet": "server", "cpu": "chip", "processor": "chip", "technology": "chip", "computer_chip": "chip",
    "pc": "computer", "smartphone": "phone", "mobile": "phone", "education": "book", "learning": "book",
    "history": "book", "knowledge": "book", "forest": "pine", "nature": "tree", "plant": "tree",
    "eruption": "volcano", "lava": "volcano", "hill": "mountain", "mountains": "mountain", "nation": "flag",
    "country": "flag", "moon_landing": "moon", "star_shape": "star", "sunlight": "sun", "climate": "sun",
    "piggy_bank": "money_bag", "investing": "coins", "interest": "coins", "economy": "bar_chart",
    "market": "bar_chart", "stock": "bar_chart", "trade": "ship", "navy": "anchor", "sea": "anchor",
    "rain_cloud": "rain", "atom_model": "atom", "physics": "atom", "nuclear": "atom", "fortress": "castle",
    "achievement": "trophy", "success": "trophy", "victory": "trophy", "map": "globe", "planet_earth": "globe",
}



# ---------------------------------------------------------------- everyday world: people, animals, nature, streets
def _limb(a, b, r, color):
    return tube([a, b], r, 8, color)


def figure(t=0, color="#4361ee", skin="#f1c27d", pose="stand", hair="#3d2c23", helmet=None, pants="#2b2d42",
           phase=0.0):
    """A simple 3D person: rounded body, arms and legs that move. Faces +z. ~1.75 tall."""
    sw = 0.0
    lift = 0.0
    if pose == "walk":
        sw = 32 * math.sin(t * 6 + phase)
        lift = 0.03 * abs(math.sin(t * 6 + phase))
    elif pose == "run":
        sw = 50 * math.sin(t * 9 + phase)
        lift = 0.08 * abs(math.sin(t * 9 + phase))
    out = []
    hip_y = 0.9
    for s in (-1, 1):
        a = math.radians(sw * s)
        knee = (s * 0.12, hip_y - 0.42 * math.cos(a), 0.42 * math.sin(a))
        foot = (s * 0.12, hip_y - 0.86 * math.cos(a * 0.7), 0.86 * math.sin(a * 0.7) + 0.0)
        out.append(_limb((s * 0.12, hip_y, 0), knee, 0.075, pants))
        out.append(_limb(knee, foot, 0.068, pants))
        out.append(rounded_box(0.14, 0.08, 0.24, 0.03, 2, "#212529").moved((foot[0], max(0, foot[1] - 0.04),
                                                                             foot[2] + 0.05)))
    torso = lathe([(0.17, 0.85), (0.22, 0.95), (0.25, 1.2), (0.24, 1.4), (0.14, 1.5), (0.06, 1.53)], 14, color,
                  shine=0.3)
    out.append(torso)
    for s in (-1, 1):
        if pose == "wave" and s > 0:
            el, hand = (s * 0.42, 1.55, 0.05), (s * 0.45 + 0.08 * math.sin(t * 6), 1.85, 0.05)
        elif pose == "point" and s > 0:
            el, hand = (s * 0.45, 1.35, 0.15), (s * 0.85, 1.4, 0.3)
        elif pose == "cheer":
            el, hand = (s * 0.42, 1.6, 0.0), (s * 0.5, 1.95, 0.0)
        elif pose == "think" and s > 0:
            el, hand = (s * 0.3, 1.15, 0.25), (s * 0.08, 1.55, 0.22)
        elif pose == "talk":
            g = 0.5 + 0.5 * math.sin(t * 5 + (0 if s > 0 else 2.1) + phase)
            el = (s * 0.3, 1.12, 0.2)
            hand = (s * (0.25 + 0.12 * g), 1.2 + 0.18 * g, 0.48)
        else:
            a = math.radians(-sw * s)
            el = (s * 0.3, 1.42 - 0.3 * math.cos(a), 0.3 * math.sin(a))
            hand = (s * 0.32, 1.42 - 0.62 * math.cos(a * 0.8), 0.62 * math.sin(a * 0.8) + 0.04)
        out.append(_limb((s * 0.24, 1.42, 0), el, 0.06, color))
        out.append(_limb(el, hand, 0.055, color))
        out.append(ico_sphere(0.065, 1, skin).moved(hand))
    out.append(cylinder(0.06, 0.1, 8, skin).moved((0, 1.5, 0)))
    head = ico_sphere(0.17, 2, skin, shine=0.2).moved((0, 1.72, 0), (0, 0, 0), (1.0, 1.1, 1.0))
    out.append(head)
    if helmet:
        out.append(ico_sphere(0.24, 2, helmet, shine=0.9).moved((0, 1.72, 0)))
        out.append(ico_sphere(0.19, 2, "#e9c46a", shine=1.0, emissive=False).moved((0, 1.72, 0.08), (0, 0, 0),
                                                                                    (0.9, 0.75, 0.6)))
    elif hair:
        cap = ico_sphere(0.18, 2, hair).moved((0, 1.77, -0.03), (0, 0, 0), (1.03, 0.85, 1.03))
        out.append(cap)
    return M(out, (0, lift, 0))


PEOPLE_STYLE = {
    "man": dict(color="#457b9d"), "woman": dict(color="#e76f51", hair="#6b4226", skirt=True),
    "walker": dict(color="#2a9d8f", pose="walk"), "runner": dict(color="#e63946", pose="run"),
    "waver": dict(color="#7209b7", pose="wave"),
    "scientist": dict(color="#f8f9fa", hair="#adb5bd", pose="think"),
    "teacher": dict(color="#6a4c93", pose="point"), "child": dict(color="#ffb703", pose="cheer", scale=0.65),
    "astronaut": dict(color="#f8f9fa", skin="#f8f9fa", hair=None, helmet="#f8f9fa", pants="#f8f9fa", pack=True),
    "doctor": dict(color="#f8f9fa", pants="#118ab2", steth=True), "worker": dict(color="#fb8500", hair="#ffd60a"),
    "uniformed": dict(color="#606c38", pants="#283618", hair="#283618"),
}


def person(model, t=0, color=None, pose=None):
    """Any person model in any pose (stand, walk, run, wave, point, cheer, think, talk)."""
    st = dict(PEOPLE_STYLE.get(model, PEOPLE_STYLE["man"]))
    p = pose or st.get("pose", "stand")
    if model == "astronaut" and pose is None:
        p = "wave" if math.sin(t * 0.5) > 0 else "stand"
    kw = {k: st[k] for k in ("skin", "hair", "helmet", "pants") if k in st}
    out = figure(t, color or st["color"], pose=p, **kw)
    c = color or st["color"]
    if st.get("skirt"):
        out.append(lathe([(0.17, 0.62), (0.32, 0.65), (0.22, 1.0)], 14, c))
    if st.get("pack"):
        out.append(rounded_box(0.42, 0.5, 0.2, 0.06, 2, "#dee2e6").moved((0, 1.0, -0.3)))
    if st.get("steth"):
        out.append(tube([(-0.15, 1.45, 0.2), (0, 1.25, 0.25), (0.15, 1.45, 0.2)], 0.02, 5, "#343a40"))
    if st.get("scale"):
        out = M(out, (0, 0, 0), (0, 0, 0), st["scale"])
    return out


def m_man(t=0, color=None):
    return person("man", t, color)




def m_woman(t=0, color=None):
    return person("woman", t, color)




def m_walker(t=0, color=None):
    return person("walker", t, color)




def m_runner(t=0, color=None):
    return person("runner", t, color)




def m_waver(t=0, color=None):
    return person("waver", t, color)




def m_scientist(t=0, color=None):
    return person("scientist", t, color)




def m_teacher(t=0, color=None):
    return person("teacher", t, color)




def m_child(t=0, color=None):
    return person("child", t, color)




def m_astronaut(t=0, color=None):
    return person("astronaut", t, color)




def m_doctor(t=0, color=None):
    return person("doctor", t, color)




def m_worker(t=0, color=None):
    return person("worker", t, color)




def m_soldier_free(t=0, color=None):  # uniformed person, no weapon
    return person("uniformed", t, color)




def m_crowd(t=0, color=None):
    out = []
    rng = np.random.default_rng(4)
    cols = ["#457b9d", "#e76f51", "#2a9d8f", "#f4a261", "#6a4c93", "#e63946", "#118ab2"]
    for i in range(9):
        x, z = (i % 3 - 1) * 0.75 + rng.uniform(-0.15, 0.15), (i // 3 - 1) * 0.75 + rng.uniform(-0.15, 0.15)
        out += M(figure(t, cols[i % len(cols)], pose="stand", phase=i), (x, 0, z), (0, rng.uniform(-30, 30), 0),
                 0.75)
    return out


def m_lander(t=0, color=None):
    c = _c(color, GOLD)
    out = [extrude([(math.cos(a) * 0.8, math.sin(a) * 0.8) for a in np.linspace(0, 2 * math.pi, 8,
                                                                               endpoint=False)], 0.6, c, shine=1.0)
           .moved((0, 0.85, 0), (90, 22.5, 0))]
    out.append(rounded_box(0.9, 0.6, 0.9, 0.08, 2, "#dee2e6").moved((0, 1.15, 0)))
    out.append(box(0.25, 0.18, 0.02, "#1d3557").moved((0, 1.4, 0.46)))
    for a in (45, 135, 225, 315):
        ra = math.radians(a)
        top = (0.6 * math.cos(ra), 0.85, 0.6 * math.sin(ra))
        foot = (1.15 * math.cos(ra), 0.05, 1.15 * math.sin(ra))
        out.append(tube([top, foot], 0.04, 6, SILVER))
        out.append(cylinder(0.15, 0.05, 12, SILVER).moved(foot))
    out.append(lathe([(0.0001, 0.35), (0.3, 0.55)], 12, "#495057", caps=False, double=True))
    out.append(tube([(0.3, 1.45, 0), (0.3, 1.9, 0)], 0.015, 4, SILVER))
    return out


def m_crater(t=0, color=None):
    return [lathe([(1.4, 0), (1.1, 0.12), (0.85, 0.02), (0.0001, -0.02)], 20, _c(color, "#9aa0a6"), caps=False,
                  double=True)]


def m_rock(t=0, color=None):
    m = ico_sphere(0.5, 1, _c(color, "#8d8d8d"))
    rng = np.random.default_rng(9)
    m.v *= rng.uniform(0.75, 1.2, (len(m.v), 1))
    m.v[:, 1] *= 0.7
    return [m.moved((0, 0.3, 0))]


def m_grass(t=0, color=None):
    c = _c(color, "#52b788")
    out = []
    rng = np.random.default_rng(int(abs(hash(c))) % 1000)
    for k in range(7):
        a = k / 7 * 2 * math.pi
        h = rng.uniform(0.25, 0.45)
        out.append(cone(0.04, h, 4, mix(c, "#000", rng.uniform(0, 0.2))).moved(
            (0.12 * math.cos(a), 0, 0.12 * math.sin(a)), (math.degrees(0.25 * math.sin(a + t)), 0,
                                                          math.degrees(0.25 * math.cos(a)))))
    return out


def m_bush(t=0, color=None):
    c = _c(color, "#40916c")
    return [ico_sphere(r, 1, mix(c, "#000", 0.05 * i)).moved((x, r * 0.8, z)) for i, (x, z, r) in
            enumerate(((0, 0, 0.45), (0.35, 0.1, 0.32), (-0.35, -0.05, 0.34)))]


def m_flower(t=0, color=None):
    c = _c(color, "#f72585")
    out = [cylinder(0.025, 0.6, 6, "#40916c")]
    for k in range(6):
        a = k * math.pi / 3 + t * 0.3
        out.append(uv_sphere(0.09, 8, 5, c).moved((0.11 * math.cos(a), 0.62, 0.11 * math.sin(a)), (0, 0, 0),
                                                 (1.2, 0.4, 1.2)))
    out.append(ico_sphere(0.07, 1, "#ffd60a").moved((0, 0.64, 0)))
    return out


def m_palm(t=0, color=None):
    path = [(0.15 * math.sin(i / 8 * 1.5), i / 8 * 2.0, 0) for i in range(9)]
    out = [tube(path, 0.09, 8, "#a0785a")]
    top = path[-1]
    for k in range(7):
        a = k / 7 * 2 * math.pi + 0.1 * math.sin(t)
        leaf = [(top[0] + r * math.cos(a), top[1] + 0.25 * r - 0.5 * r * r, top[2] + r * math.sin(a))
                for r in np.linspace(0, 1.0, 6)]
        out.append(tube(leaf, 0.07, 4, _c(color, "#2d6a4f")))
    for k in range(3):
        out.append(ico_sphere(0.08, 1, "#6b4f3f").moved((top[0] + 0.1 * math.cos(k * 2), top[1] - 0.12,
                                                         0.1 * math.sin(k * 2))))
    return out


def m_cactus(t=0, color=None):
    c = _c(color, "#52b788")
    out = [lathe([(0.18, 0), (0.18, 1.4), (0.0001, 1.55)], 10, c)]
    for s, y, h in ((-1, 0.6, 0.5), (1, 0.85, 0.4)):
        out.append(tube([(0, y, 0), (s * 0.35, y, 0), (s * 0.35, y + h, 0)], 0.11, 8, c))
    return out


def m_streetlamp(t=0, color=None):
    out = [cylinder(0.05, 2.4, 8, _c(color, "#343a40")),
           tube([(0, 2.4, 0), (0, 2.6, 0), (0.4, 2.6, 0)], 0.04, 6, "#343a40"),
           lathe([(0.0001, 2.45), (0.18, 2.5), (0.0001, 2.62)], 10, "#fff3b0", emissive=True).moved((0.4, 0, 0))]
    return out


def m_traffic_light(t=0, color=None):
    out = [cylinder(0.05, 1.6, 8, "#343a40"), rounded_box(0.3, 0.8, 0.25, 0.05, 2, "#212529").moved((0, 1.6, 0))]
    on = int(t / 2) % 3
    for k, c in enumerate(("#e63946", "#ffd60a", "#06d6a0")):
        out.append(cylinder(0.09, 0.04, 12, c if k == on else mix(c, "#000", 0.7), emissive=k == on)
                   .moved((0, 0, 0), (90, 0, 0)).moved((0, 2.2 - k * 0.23, 0.13)))
    return out


def m_bench(t=0, color=None):
    c = _c(color, WOOD)
    out = [box(1.6, 0.06, 0.45, c).moved((0, 0.45, 0)), box(1.6, 0.35, 0.05, c).moved((0, 0.55, -0.22))]
    for x in (-0.7, 0.7):
        out.append(box(0.06, 0.45, 0.4, "#343a40").moved((x, 0, 0)))
    return out


def m_fence(t=0, color=None):
    c = _c(color, "#f1faee")
    out = []
    for i in range(6):
        out.append(extrude([(-0.07, 0), (0.07, 0), (0.07, 0.8), (0, 0.9), (-0.07, 0.8)], 0.05, c).moved(
            (-1.25 + i * 0.5, 0, 0)))
    for y in (0.25, 0.6):
        out.append(box(2.7, 0.08, 0.04, c).moved((0, y, -0.05)))
    return out


def m_tent(t=0, color=None):
    c = _c(color, "#f77f00")
    return [lathe([(0.9, 0), (0.0001, 1.2)], 4, c).moved((0, 0, 0), (0, 45, 0), (1.3, 1, 1)),
            extrude([(-0.25, 0), (0.25, 0), (0, 0.6)], 0.02, "#6b4f3f").moved((0, 0, 0.66))]


def m_barn(t=0, color=None):
    out = m_house(t, "#7f5539")
    out[0] = box(1.6, 1.0, 1.3, _c(color, "#ae2012"))
    return out


def m_windmill(t=0, color=None):
    out = [lathe([(0.6, 0), (0.4, 1.8), (0.0001, 2.3)], 8, _c(color, "#e9d8a6"))]
    for k in range(4):
        out.append(box(0.18, 1.1, 0.03, "#6b4f3f").moved((0, 0.1, 0)).moved((0, 0, 0), (0, 0, k * 90 + t * 40))
                   .moved((0, 1.8, 0.48)))
    return out


def m_train(t=0, color=None):
    c = _c(color, "#e63946")
    out = []
    for k in range(3):
        x = -k * 1.3
        out.append(rounded_box(1.2, 0.7, 0.8, 0.12, 3, c if k == 0 else "#457b9d").moved((x, 0.25, 0)))
        for wx in (-0.35, 0.35):
            for z in (-0.4, 0.4):
                out.append(cylinder(0.16, 0.08, 14, "#212529").moved((0, -0.04, 0), (90, 0, 0)).moved(
                    (x + wx, 0.16, z)))
        out.append(box(0.9, 0.22, 0.82, "#a8dadc", shine=1.0).moved((x, 0.6, 0)))
    out.append(cylinder(0.12, 0.35, 10, "#343a40").moved((0.4, 0.95, 0)))
    for z in (-0.35, 0.35):
        out.append(box(4.6, 0.04, 0.06, SILVER).moved((-1.3, 0, z)))
    return M(out, (0.6, 0, 0))


def m_bus(t=0, color=None):
    c = _c(color, "#ffb703")
    out = [rounded_box(2.6, 1.0, 1.0, 0.12, 3, c).moved((0, 0.25, 0)),
           box(2.4, 0.3, 1.02, "#a8dadc", shine=1.0).moved((0, 0.85, 0))]
    for x in (-0.85, 0.85):
        for z in (-0.5, 0.5):
            out.append(cylinder(0.22, 0.14, 16, "#212529").moved((0, -0.07, 0), (90, 0, 0)).moved((x, 0.22, z)))
    return out


def m_bicycle(t=0, color=None):
    c = _c(color, "#e63946")
    out = []
    for x in (-0.55, 0.55):
        out.append(torus(0.32, 0.03, 24, 5, "#212529").moved((0, 0, 0), (90, 0, t * 200)).moved((x, 0.34, 0)))
    out.append(tube([(-0.55, 0.34, 0), (-0.05, 0.34, 0), (0.35, 0.8, 0), (-0.2, 0.8, 0), (-0.55, 0.34, 0)], 0.03,
                    5, c))
    out.append(tube([(0.55, 0.34, 0), (0.4, 0.95, 0)], 0.03, 5, c))
    out.append(box(0.25, 0.05, 0.1, "#212529").moved((-0.2, 0.85, 0)))
    return out


def m_helicopter(t=0, color=None):
    c = _c(color, "#e63946")
    body = uv_sphere(0.55, 16, 10, c).moved((0, 0, 0), (0, 0, 0), (1.3, 0.85, 0.85))
    tail = tube([(-0.6, 0.1, 0), (-1.7, 0.25, 0)], 0.08, 6, c)
    glass = uv_sphere(0.4, 14, 8, "#a8dadc", shine=1.0).moved((0.35, 0.08, 0), (0, 0, 0), (1.0, 0.8, 0.9))
    out = [body, tail, glass, cylinder(0.04, 0.3, 6, "#343a40").moved((0, 0.4, 0))]
    for k in range(2):
        out.append(box(2.6, 0.02, 0.12, "#212529", center_y=True, shadow=False).moved((0, 0.72, 0), (0, k * 90 +
                                                                                                   t * 700, 0)))
    for z in (-0.35, 0.35):
        out.append(box(1.3, 0.04, 0.05, "#343a40").moved((0, -0.6, z)))
    return M(out, (0, 1.6 + 0.1 * math.sin(t), 0))


def m_dog(t=0, color=None):
    c = _c(color, "#b08968")
    wag = 25 * math.sin(t * 10)
    out = [uv_sphere(0.3, 14, 8, c).moved((0, 0.55, 0), (0, 0, 0), (1.6, 0.9, 0.9)),
           uv_sphere(0.2, 12, 8, c).moved((0.55, 0.8, 0)),
           uv_sphere(0.1, 8, 6, mix(c, "#000", 0.2)).moved((0.72, 0.76, 0), (0, 0, 0), (1.4, 0.8, 0.9)),
           ico_sphere(0.035, 0, "#212529").moved((0.86, 0.78, 0))]
    for z in (-0.1, 0.1):
        out.append(uv_sphere(0.08, 8, 6, mix(c, "#000", 0.3)).moved((0.5, 0.95, z), (0, 0, 0), (0.6, 1.4, 0.5)))
    for x in (-0.3, 0.3):
        for z in (-0.12, 0.12):
            out.append(cylinder(0.06, 0.45, 8, c).moved((x, 0.0, z)))
    out.append(tube([(-0.45, 0.62, 0), (-0.65, 0.85, 0)], 0.04, 6, c).moved((0, 0, 0), (0, wag, 0)))
    return out


def m_cat(t=0, color=None):
    c = _c(color, "#adb5bd")
    out = [uv_sphere(0.25, 14, 8, c).moved((0, 0.45, 0), (0, 0, 0), (1.5, 0.85, 0.85)),
           ico_sphere(0.18, 2, c).moved((0.42, 0.68, 0))]
    for z in (-0.09, 0.09):
        out.append(cone(0.06, 0.13, 4, c).moved((0.42, 0.82, z)))
        out.append(ico_sphere(0.03, 0, "#06d6a0", emissive=True).moved((0.58, 0.71, z * 0.8)))
    for x in (-0.22, 0.22):
        for z in (-0.1, 0.1):
            out.append(cylinder(0.045, 0.36, 8, c).moved((x, 0.0, z)))
    out.append(tube([(-0.35, 0.5, 0), (-0.55, 0.7, 0), (-0.5, 0.95 + 0.05 * math.sin(t * 3), 0.05)], 0.035, 6, c))
    return out


def m_cow(t=0, color=None):
    out = [rounded_box(1.3, 0.65, 0.65, 0.2, 3, "#f8f9fa").moved((0, 0.55, 0)),
           rounded_box(0.42, 0.42, 0.4, 0.12, 2, "#f8f9fa").moved((0.8, 0.85, 0)),
           rounded_box(0.22, 0.18, 0.34, 0.06, 2, "#ffafcc").moved((1.0, 0.82, 0))]
    for (x, z, r) in ((-0.2, 0.33, 0.2), (0.25, -0.33, 0.18), (-0.35, -0.33, 0.15)):
        out.append(uv_sphere(r, 8, 5, "#212529").moved((x, 0.85, z), (0, 0, 0), (1, 0.7, 0.15)))
    for x in (-0.45, 0.45):
        for z in (-0.22, 0.22):
            out.append(cylinder(0.08, 0.55, 8, "#f8f9fa").moved((x, 0, z)))
    for z in (-0.18, 0.18):
        out.append(cone(0.04, 0.15, 6, "#e9d8a6").moved((0.8, 1.05, z)))
    return out


def m_horse(t=0, color=None):
    c = _c(color, "#7f5539")
    out = [uv_sphere(0.35, 14, 8, c).moved((0, 1.05, 0), (0, 0, 0), (1.9, 0.9, 0.85)),
           tube([(0.55, 1.15, 0), (0.85, 1.6, 0)], 0.15, 8, c),
           uv_sphere(0.18, 10, 6, c).moved((1.0, 1.62, 0), (0, 0, -30), (1.6, 0.8, 0.8)),
           tube([(0.45, 1.4, 0), (0.75, 1.75, 0)], 0.05, 5, "#212529")]
    sw = 20 * math.sin(t * 5)
    for x in (-0.45, 0.45):
        for z, ph in ((-0.15, 1), (0.15, -1)):
            out.append(tube([(x, 0.95, z), (x + 0.15 * math.sin(math.radians(sw * ph)), 0.0, z)], 0.07, 6, c))
    out.append(tube([(-0.65, 1.1, 0), (-0.85, 0.6, 0)], 0.06, 6, "#212529"))
    return out


def m_bird(t=0, color=None):
    c = _c(color, "#4895ef")
    flap = 35 * math.sin(t * 8)
    out = [uv_sphere(0.2, 12, 8, c).moved((0, 0, 0), (0, 0, 0), (1.5, 0.9, 0.9)),
           ico_sphere(0.13, 1, c).moved((0.3, 0.1, 0)), cone(0.05, 0.14, 6, "#ffb703").moved((0, 0, 0), (0, 0, -90))
           .moved((0.42, 0.1, 0))]
    for s in (-1, 1):
        out.append(extrude([(0, 0), (0.25, 0.05), (0.05, 0.55), (-0.15, 0.4)], 0.02, mix(c, "#000", 0.15))
                   .moved((0, 0, 0), (s * (90 - flap), 0, 0)).moved((0, 0.08, s * 0.08)))
    return M(out, (0, 1.6 + 0.1 * math.sin(t * 2), 0))


def m_fish(t=0, color=None):
    c = _c(color, "#ff8500")
    body = uv_sphere(0.3, 14, 8, c, shine=0.8).moved((0, 0, 0), (0, 0, 0), (1.6, 0.9, 0.5))
    tail = extrude([(0, 0), (-0.35, 0.25), (-0.35, -0.25)], 0.04, mix(c, "#000", 0.1)).moved(
        (0, 0, 0), (0, 25 * math.sin(t * 6), 0)).moved((-0.42, 0, 0))
    eye = ico_sphere(0.04, 0, "#212529").moved((0.32, 0.06, 0.12))
    return M([body, tail, eye], (0, 1.0 + 0.1 * math.sin(t * 1.5), 0))


def m_whale(t=0, color=None):
    c = _c(color, "#1d3557")
    body = uv_sphere(0.6, 18, 10, c).moved((0, 0, 0), (0, 0, 0), (2.2, 0.85, 1.0))
    tail = extrude([(0, 0), (-0.5, 0.45), (-0.3, 0.0), (-0.5, -0.45)], 0.06, c).moved((0, 0, 0), (90, 0, 0)).moved(
        (-1.3, 0.15, 0))
    belly = uv_sphere(0.5, 14, 8, "#a8dadc").moved((0.2, -0.18, 0), (0, 0, 0), (2.0, 0.6, 0.9))
    return M([belly, body, tail], (0, 1.2, 0), (0, 0, 8 * math.sin(t)))


def m_dinosaur(t=0, color=None):
    c = _c(color, "#52b788")
    out = [uv_sphere(0.5, 16, 10, c).moved((0, 1.0, 0), (0, 0, 15), (1.6, 0.9, 0.8)),
           tube([(0.6, 1.25, 0), (0.95, 1.65, 0)], 0.17, 8, c),
           rounded_box(0.6, 0.35, 0.35, 0.12, 2, c).moved((1.15, 1.55, 0)),
           tube([(-0.6, 0.95, 0), (-1.3, 0.75, 0), (-1.8, 0.55 + 0.1 * math.sin(t * 2), 0)], 0.15, 8, c)]
    for z in (-0.25, 0.25):
        out.append(tube([(0.0, 0.85, z), (0.1, 0.4, z), (0.0, 0.0, z)], 0.13, 8, c))
        out.append(tube([(0.55, 1.05, z * 0.8), (0.75, 0.85, z * 1.1)], 0.05, 5, c))
        out.append(ico_sphere(0.04, 0, "#212529").moved((1.35, 1.65, z * 0.6)))
    for k in range(5):
        out.append(cone(0.08, 0.2, 4, "#ffb703").moved((-0.5 + k * 0.25, 1.33 + 0.05 * math.sin(k), 0)))
    return out


def m_elephant(t=0, color=None):
    c = _c(color, "#adb5bd")
    out = [uv_sphere(0.6, 16, 10, c).moved((0, 1.1, 0), (0, 0, 0), (1.5, 1.0, 1.0)),
           ico_sphere(0.4, 2, c).moved((0.85, 1.4, 0)),
           tube([(1.15, 1.3, 0), (1.35, 0.8, 0), (1.3, 0.35 + 0.1 * math.sin(t * 2), 0.1)], 0.09, 8, c)]
    for z in (-1, 1):
        out.append(uv_sphere(0.35, 10, 6, mix(c, "#000", 0.08)).moved((0.7, 1.45, z * 0.38), (0, 0, 0),
                                                                     (0.3, 1.0, 0.9)))
    for x in (-0.5, 0.5):
        for z in (-0.3, 0.3):
            out.append(cylinder(0.17, 0.75, 10, c).moved((x, 0, z)))
    return out


def m_penguin(t=0, color=None):
    out = [lathe([(0.0001, 0), (0.3, 0.05), (0.38, 0.4), (0.3, 0.85), (0.0001, 1.0)], 16, "#212529"),
           uv_sphere(0.27, 12, 8, "#f8f9fa").moved((0, 0.45, 0.1), (0, 0, 0), (1, 1.4, 0.8)),
           ico_sphere(0.22, 2, "#212529").moved((0, 1.05, 0)),
           cone(0.06, 0.15, 6, "#ffb703").moved((0, 0, 0), (90, 0, 0)).moved((0, 1.03, 0.2))]
    for x in (-0.1, 0.1):
        out.append(ico_sphere(0.035, 0, "#f8f9fa").moved((x, 1.1, 0.18)))
    return M(out, (0, 0, 0), (0, 0, 6 * math.sin(t * 4)))


def m_road(t=0, color=None):
    out = [box(8.0, 0.02, 1.6, _c(color, "#495057"))]
    for i in range(8):
        out.append(box(0.5, 0.025, 0.08, "#f1faee").moved((-3.5 + i, 0, 0)))
    return out


def m_earth_ball(t=0, color=None):
    from .earth import earth_mesh
    return [earth_mesh(0.9, rot_y=t * 15).moved((0, 1.3, 0), (0, 0, 23))]


def m_planet_mars(t=0, color=None):
    m = ico_sphere(0.85, 3, "#c1440e")
    tri = m.v[m.f].mean(axis=1)
    m.c = np.clip(rgb("#c1440e")[None] * (0.85 + 0.2 * np.sin(tri[:, :1] * 6) * np.cos(tri[:, 2:] * 5)), 0,
                  1).astype(np.float32)
    return [m.moved((0, 1.2, 0), (0, t * 12, 0))]


def m_jupiter(t=0, color=None):
    m = uv_sphere(0.95, 36, 18, "#d4a373")
    yy = m.v[m.f][:, :, 1].mean(axis=1)
    m.c = np.array([rgb(["#d4a373", "#e9d8a6", "#bc6c25", "#f1faee"][int((y + 1) * 5) % 4]) for y in yy],
                   np.float32)
    return [m.moved((0, 1.2, 0), (0, t * 25, 0))]


def m_black_hole(t=0, color=None):
    out = [ico_sphere(0.45, 2, "#000000", emissive=True)]
    for k, (r1, r2, c) in enumerate(((1.4, 0.55, "#ffb703"), (1.0, 0.6, "#fb8500"))):
        out.append(disc(r1, 64, c, r_in=r2, emissive=True, double=True, alpha=0.85 - 0.2 * k, shadow=False).moved(
            (0, 0, 0), (0, t * 40 * (k + 1), 0)))
    return M(out, (0, 1.3, 0), (15, 0, 10))


def m_comet(t=0, color=None):
    out = [ico_sphere(0.25, 1, "#ced4da")]
    out.append(cone(0.3, 1.6, 12, "#caf0f8", emissive=True, alpha=0.4, shadow=False).moved((0, 0, 0), (0, 0, 90)))
    return M(out, (0.4, 1.6, 0), (0, 0, -15))


def m_campfire(t=0, color=None):
    return m_fire(t, color)


def m_desk(t=0, color=None):
    c = _c(color, WOOD)
    out = [box(1.8, 0.06, 0.9, c).moved((0, 0.75, 0))]
    for x in (-0.8, 0.8):
        for z in (-0.38, 0.38):
            out.append(box(0.06, 0.75, 0.06, mix(c, "#000", 0.3)).moved((x, 0, z)))
    return out


def m_whiteboard(t=0, color=None):
    out = [box(2.2, 1.3, 0.05, "#f8f9fa", emissive=True).moved((0, 0.8, 0)),
           box(2.3, 0.06, 0.08, "#adb5bd").moved((0, 0.77, 0.03))]
    for x in (-1.0, 1.0):
        out.append(box(0.05, 0.8, 0.05, "#adb5bd").moved((x, 0, 0)))
    return out


def m_tv(t=0, color=None):
    out = [rounded_box(2.0, 1.15, 0.08, 0.03, 2, "#212529").moved((0, 0.4, 0)),
           box(1.88, 1.03, 0.01, mix("#4cc9f0", "#7209b7", 0.5 + 0.5 * math.sin(t)), emissive=True).moved(
               (0, 0.46, 0.045)),
           box(0.5, 0.05, 0.3, "#212529"), box(0.08, 0.4, 0.06, "#212529").moved((0, 0, -0.02))]
    return out


def m_car_police(t=0, color=None):
    out = m_car(t, "#f8f9fa")
    on = int(t * 4) % 2
    out.append(box(0.3, 0.1, 0.2, "#e63946" if on else "#4361ee", emissive=True).moved((-0.1, 0.84, 0)))
    return out


def m_hospital(t=0, color=None):
    out = m_building(t, "#caf0f8", 5)
    plus = [box(0.5, 0.15, 0.06, "#e63946", emissive=True, center_y=True),
            box(0.15, 0.5, 0.06, "#e63946", emissive=True, center_y=True)]
    out += M(plus, (0, 1.65, 0.0))
    out[1:1] = []
    return out


def m_school(t=0, color=None):
    out = [box(2.4, 1.1, 1.2, _c(color, "#e76f51"))]
    out.append(extrude([(-1.3, 0), (1.3, 0), (0, 0.5)], 1.3, "#6c757d").moved((0, 1.1, 0)))
    for x in (-0.8, -0.3, 0.3, 0.8):
        out.append(box(0.3, 0.3, 0.03, "#8ecae6", emissive=True).moved((x, 0.6, 0.6)))
    out.append(box(0.4, 0.55, 0.03, "#6b4f3f").moved((0, 0, 0.61)))
    out.append(cylinder(0.02, 0.8, 6, "#adb5bd").moved((0, 1.55, 0)))
    out.append(m_clock(t)[0].moved((0, 0, 0), (0, 0, 0), 0.0) if False else box(0.01, 0.01, 0.01, "#000"))
    return out


def m_church(t=0, color=None):
    out = m_house(t, color or "#adb5bd")
    out.append(box(0.5, 2.2, 0.5, "#f1faee").moved((0, 0, 0.9)))
    out.append(cone(0.42, 0.9, 4, "#6c757d").moved((0, 2.2, 0.9), (0, 45, 0)))
    return out


def m_lighthouse(t=0, color=None):
    out = [lathe([(0.5, 0), (0.32, 2.2)], 16, "#f1faee")]
    for y in (0.4, 1.2):
        out.append(lathe([(0.47 - y * 0.08, y), (0.44 - y * 0.08, y + 0.35)], 16, "#e63946", caps=False))
    out.append(cylinder(0.3, 0.35, 12, "#fff3b0", emissive=True).moved((0, 2.2, 0)))
    out.append(cone(0.38, 0.35, 12, "#e63946").moved((0, 2.55, 0)))
    beam_a = t * 60
    out.append(cone(0.25, 2.5, 10, "#fff3b0", emissive=True, alpha=0.25, shadow=False).moved((0, 0, 0), (0, 0, 90))
               .moved((0, 0, 0), (0, beam_a, 0)).moved((0, 2.37, 0)))
    return out


def m_eiffel_like(t=0, color=None):  # a generic iron tower (not a branded landmark)
    c = _c(color, "#6c757d")
    out = []
    for a in (45, 135, 225, 315):
        ra = math.radians(a)
        path = [(0.9 * (1 - k) ** 1.6 * math.cos(ra) + 0.05 * math.cos(ra), 2.8 * k,
                 0.9 * (1 - k) ** 1.6 * math.sin(ra) + 0.05 * math.sin(ra)) for k in np.linspace(0, 1, 10)]
        out.append(tube(path, 0.05, 5, c))
    for y, s in ((0.6, 1.1), (1.4, 0.55)):
        out.append(box(s, 0.06, s, c).moved((0, y, 0)))
    return out


def m_pyramids(t=0, color=None):
    return (M(m_pyramid(t, color), (-1.1, 0, -0.6), (0, 0, 0), 1.2) + M(m_pyramid(t, color), (0.9, 0, 0.2), (0, 0, 0),
                                                                        0.9) +
            M(m_pyramid(t, color), (0.2, 0, -1.6), (0, 0, 0), 0.6))


def m_island(t=0, color=None):
    out = [lathe([(1.6, 0), (1.2, 0.25), (0.6, 0.35), (0.0001, 0.38)], 20, "#e9c46a"),
           disc(3.0, 48, "#48cae4", y=0.05, alpha=0.75, shadow=False)]
    out += M(m_palm(t), (0.1, 0.3, 0), (0, 0, 0), 0.9)
    return out


def m_dna_small(t=0, color=None):
    return m_dna(t, color, 1.5, 1.8)


MODELS.update({
    "man": (m_man, "a man"), "woman": (m_woman, "a woman"), "walker": (m_walker, "a person walking"),
    "runner": (m_runner, "a person running"), "waver": (m_waver, "a person waving"),
    "scientist": (m_scientist, "a scientist thinking (white coat)"), "teacher": (m_teacher, "a teacher pointing"),
    "child": (m_child, "a cheering child"), "astronaut": (m_astronaut, "an astronaut in a spacesuit"),
    "doctor": (m_doctor, "a doctor"), "worker": (m_worker, "a worker in orange"),
    "uniformed": (m_soldier_free, "a person in uniform (no weapon)"), "crowd": (m_crowd, "a crowd of people"),
    "lander": (m_lander, "a lunar lander (Moon landing)"), "crater": (m_crater, "a crater"), "rock": (m_rock, "a rock"),
    "grass": (m_grass, "a tuft of grass"), "bush": (m_bush, "a bush"), "flower": (m_flower, "a flower"),
    "palm": (m_palm, "a palm tree"), "cactus": (m_cactus, "a cactus"), "streetlamp": (m_streetlamp, "a street lamp"),
    "traffic_light": (m_traffic_light, "a traffic light"), "bench": (m_bench, "a park bench"),
    "fence": (m_fence, "a picket fence"), "tent": (m_tent, "a camping tent"), "barn": (m_barn, "a red barn (farm)"),
    "windmill": (m_windmill, "an old windmill"), "train": (m_train, "a train on rails"), "bus": (m_bus, "a bus"),
    "bicycle": (m_bicycle, "a bicycle"), "helicopter": (m_helicopter, "a helicopter"), "dog": (m_dog, "a dog"),
    "cat": (m_cat, "a cat"), "cow": (m_cow, "a cow"), "horse": (m_horse, "a horse"), "bird": (m_bird, "a flying bird"),
    "fish": (m_fish, "a fish"), "whale": (m_whale, "a whale"), "dinosaur": (m_dinosaur, "a dinosaur"),
    "elephant": (m_elephant, "an elephant"), "penguin": (m_penguin, "a penguin"), "road": (m_road, "a road"),
    "earth": (m_earth_ball, "the planet Earth (no stand)"), "mars": (m_planet_mars, "the planet Mars"),
    "jupiter": (m_jupiter, "the planet Jupiter"), "black_hole": (m_black_hole, "a black hole with glowing disc"),
    "comet": (m_comet, "a comet"), "desk": (m_desk, "a desk"), "whiteboard": (m_whiteboard, "a whiteboard"),
    "tv": (m_tv, "a TV screen"), "police_car": (m_car_police, "a police car"),
    "hospital": (m_hospital, "a hospital"), "school": (m_school, "a school building"),
    "church": (m_church, "a church"), "lighthouse": (m_lighthouse, "a lighthouse"),
    "iron_tower": (m_eiffel_like, "a tall iron lattice tower"), "pyramids": (m_pyramids, "the pyramids of Giza"),
    "island": (m_island, "a small tropical island"),
})
MODELS.pop("earth", None)
MODELS["earth"] = (m_earth_ball, "the planet Earth (no stand)")
ALIASES.update({
    "earth": "earth", "planet_earth": "earth", "spaceman": "astronaut", "cosmonaut": "astronaut",
    "lunar_module": "lander", "moon_lander": "lander", "apollo": "lander", "spacecraft": "lander",
    "boy": "child", "girl": "child", "kid": "child", "student": "child", "nurse": "doctor",
    "builder": "worker", "engineer": "worker", "farmer": "worker", "police": "police_car", "cop": "police_car",
    "soldier": "uniformed", "army": "uniformed", "puppy": "dog", "kitten": "cat", "cattle": "cow",
    "farm": "barn", "dino": "dinosaur", "t_rex": "dinosaur", "trex": "dinosaur", "palm_tree": "palm",
    "desert": "cactus", "lamp": "streetlamp", "street": "road", "highway": "road", "camping": "tent",
    "bike": "bicycle", "railway": "train", "locomotive": "train", "birds": "bird", "seagull": "bird",
    "shark": "fish", "marine": "whale", "zoo": "elephant", "antarctica": "penguin", "red_planet": "mars",
    "gas_giant": "jupiter", "galaxy": "black_hole", "asteroid": "comet", "meteor": "comet",
    "classroom": "whiteboard", "television": "tv", "screen": "tv", "news": "tv", "clinic": "hospital",
    "university": "school", "religion": "church", "coast": "lighthouse", "tower": "iron_tower",
    "egypt": "pyramids", "giza": "pyramids", "beach": "island", "tropical": "island", "flowers": "flower",
    "garden": "flower", "boulder": "rock", "stone": "rock", "meadow": "grass", "lawn": "grass",
    "people_walking": "walker", "jogger": "runner", "athlete": "runner", "sport": "runner", "researcher": "scientist",
    "professor": "teacher", "speaker": "teacher", "presenter": "teacher", "hello": "waver", "greeting": "waver",
})


def resolve(name):
    n = (name or "").strip().lower().replace(" ", "_").replace("-", "_")
    if n in MODELS:
        return n
    if n in ALIASES:
        return ALIASES[n]
    if n.endswith("s") and n[:-1] in MODELS:
        return n[:-1]
    # loose match on the main noun only (the last word): "red_car" -> car, but "house_alarm" is not a house
    head = n.split("_")[-1]
    for h in (head, head[:-1] if head.endswith("s") else head):
        if h in MODELS:
            return h
        if h in ALIASES:
            return ALIASES[h]
    return None


def resolve_any(name, icons=True):
    """A built-in model name, 'lib:<path>' for a model from your 3D library (models3d folder), or (when nothing
    else fits) 'icon:<name>' for a Lucide icon shown as a 3D sign."""
    n = str(name or "")
    if n.startswith("lib:") or n.startswith("icon:"):
        return n
    key = resolve(n)
    if key and (key == n.strip().lower().replace(" ", "_").replace("-", "_") or n.strip().lower() in ALIASES):
        return key
    try:
        from . import lib3d
        p = lib3d.find(n)
        if p:
            return "lib:" + os.path.relpath(p, lib3d.FOLDER).replace("\\", "/")
    except Exception:
        pass
    if key or not icons:
        return key
    try:
        from . import icons as IC
        hit = IC.find(n)
        return "icon:" + hit if hit else None
    except Exception:
        return None


def build(name, t=0.0, color=None):
    if str(name).startswith("icon:"):
        from . import icons as IC
        return IC.icon_meshes(name[5:], color) or MODELS["cube"][0](t, color)
    if str(name).startswith("lib:"):
        from . import lib3d
        try:
            p = name[4:]
            return lib3d.meshes(p if os.path.isabs(p) else os.path.join(lib3d.FOLDER, p), color)
        except Exception:
            return MODELS["cube"][0](t, color)
    key = resolve(name) or "cube"
    return MODELS[key][0](t, color)


def height_of(name):
    ms = build(name, 0.0)
    return max(float(m.v[:, 1].max()) for m in ms if len(m.v))
