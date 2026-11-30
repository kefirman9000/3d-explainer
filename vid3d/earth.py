"""The Earth as a 3D globe, from Natural Earth country shapes (public domain: free for monetized videos)."""
import json
import math
import os
import re
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw

from .engine import uv_sphere, rgb, mix

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "maps")
MW, MH = 1024, 512
OCEAN, LAND, LAND2, ICE, HIGHLIGHT = "#2b6cb0", "#7cc47f", "#5fa463", "#f1f5f9", "#ffb703"
ALIASES = {"usa": "United States of America", "us": "United States of America", "america": "United States of America",
           "united states": "United States of America", "uk": "United Kingdom", "britain": "United Kingdom",
           "great britain": "United Kingdom", "england": "United Kingdom", "scotland": "United Kingdom",
           "holland": "Netherlands", "the netherlands": "Netherlands", "soviet union": "Russia", "ussr": "Russia",
           "persia": "Iran", "burma": "Myanmar", "czech republic": "Czechia", "korea": "South Korea",
           "congo": "Dem. Rep. Congo", "drc": "Dem. Rep. Congo", "uae": "United Arab Emirates",
           "ancient egypt": "Egypt", "ancient rome": "Italy", "ancient greece": "Greece", "mesopotamia": "Iraq",
           "türkiye": "Turkey", "ivory coast": "Côte d'Ivoire", "bosnia": "Bosnia and Herz."}


@lru_cache(maxsize=1)
def data():
    try:
        with open(os.path.join(HERE, "world.json"), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"countries": [], "us_states": [], "cities": []}


def _norm(s):
    return re.sub(r"[^a-z0-9 ]", "", (s or "").lower()).strip()


def find_country(name):
    n = _norm(name)
    n = _norm(ALIASES.get(n, n))
    if not n:
        return None
    for c in data()["countries"]:
        if n in [_norm(x) for x in c.get("names", [])] or _norm(c["name"]) == n:
            return c
    for c in data()["countries"]:
        if n in _norm(c["name"]) or _norm(c["name"]) in n:
            return c
    return None


def find_place(name):
    """Country, US state or city -> (lon, lat, kind, record) or None."""
    c = find_country(name)
    if c:
        return c["lonlat"][0], c["lonlat"][1], "country", c
    n = _norm(name)
    for key in ("us_states", "cities"):
        for r in data().get(key, []):
            if n in [_norm(x) for x in r.get("names", [r.get("name", "")])] or _norm(r.get("name")) == n:
                ll = r.get("lonlat") or [r.get("lon", 0), r.get("lat", 0)]
                return ll[0], ll[1], key[:-1], r
    return None


def _draw_polys(draw, polys, fill):
    for poly in polys:
        for ring in poly[:1]:
            pts = [((lon + 180) / 360 * MW, (90 - lat) / 180 * MH) for lon, lat in ring]
            if len(pts) > 2:
                draw.polygon(pts, fill=fill)


@lru_cache(maxsize=32)
def land_mask(highlight=()):
    """Equirectangular map: 0 ocean, 1 land, 2 highlighted, 3 ice."""
    img = Image.new("L", (MW, MH), 0)
    d = ImageDraw.Draw(img)
    for c in data()["countries"]:
        _draw_polys(d, c["poly"], 1)
    hl = set(highlight)
    for c in data()["countries"]:
        if c["name"] in hl:
            _draw_polys(d, c["poly"], 2)
    for key in ("us_states",):
        for r in data().get(key, []):
            if r.get("name") in hl and r.get("poly"):
                _draw_polys(d, r["poly"], 2)
    a = np.array(img)
    yy = np.arange(MH)[:, None]
    lat = 90 - yy / MH * 180
    a = np.where((lat < -62) & (a == 0), 3, a)  # Antarctica-ish ice where the data is thin
    return a


def latlon_of(points):
    """Unit-sphere points (N, 3) -> (lat, lon) degrees, with lon 0 facing +z."""
    p = points / (np.linalg.norm(points, axis=1, keepdims=True) + 1e-9)
    lat = np.degrees(np.arcsin(np.clip(p[:, 1], -1, 1)))
    lon = np.degrees(np.arctan2(p[:, 0], p[:, 2]))
    return lat, lon


def earth_mesh(r=1.0, rot_y=0.0, highlight=(), detail=1, hl_color=HIGHLIGHT, land=LAND, ocean=OCEAN):
    """A globe mesh centred at the origin. rot_y spins it (degrees)."""
    seg, rings = (64, 32) if detail <= 1 else (96, 48)
    m = uv_sphere(r, seg, rings, OCEAN, shine=0.45)
    cen = m.v[m.f].mean(axis=1)
    lat, lon = latlon_of(cen)
    mask = land_mask(tuple(sorted(highlight)))
    # sample a few points per face so small countries still show
    px = np.clip(((lon + 180) / 360 * MW).astype(int), 0, MW - 1)
    py = np.clip(((90 - lat) / 180 * MH).astype(int), 0, MH - 1)
    k = mask[py, px]
    tri = m.v[m.f]
    for w in ((0.6, 0.2, 0.2), (0.2, 0.6, 0.2), (0.2, 0.2, 0.6)):
        pt = tri[:, 0] * w[0] + tri[:, 1] * w[1] + tri[:, 2] * w[2]
        la, lo = latlon_of(pt)
        kk = mask[np.clip(((90 - la) / 180 * MH).astype(int), 0, MH - 1),
                  np.clip(((lo + 180) / 360 * MW).astype(int), 0, MW - 1)]
        k = np.maximum(k, np.where(kk == 2, 2, 0))
        k = np.where((k == 0) & (kk == 1), 1, k)
    cols = np.tile(rgb(ocean), (len(k), 1))
    shade = (np.sin(lat * 0.21) * np.cos(lon * 0.17) > 0.2)
    landc = np.where(shade[:, None], rgb(LAND2)[None], rgb(land)[None])
    polar = np.abs(lat) > 66
    landc = np.where(polar[:, None], rgb(ICE)[None], landc)
    cols = np.where((k == 1)[:, None], landc, cols)
    cols = np.where((k == 3)[:, None], rgb(ICE)[None], cols)
    cols = np.where((k == 2)[:, None], rgb(hl_color)[None], cols)
    m.c = cols.astype(np.float32)
    if rot_y:
        m = m.moved((0, 0, 0), (0, rot_y, 0))
    return m


def point_on_globe(lat, lon, r=1.0, rot_y=0.0, tilt=0.0):
    """World position of a lat/lon on a globe spun by rot_y then tilted by tilt (degrees, about x)."""
    la, lo = math.radians(lat), math.radians(lon)
    p = np.array([math.cos(la) * math.sin(lo), math.sin(la), math.cos(la) * math.cos(lo)], np.float32) * r
    from .engine import rot_matrix
    p = rot_matrix((0, rot_y, 0)) @ p
    p = rot_matrix((tilt, 0, 0)) @ p
    return p
