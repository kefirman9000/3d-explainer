"""Solid 3D letters and numbers (extruded from a real font's outlines) for titles, years and big numbers."""
from functools import lru_cache

import numpy as np

from .engine import Mesh, rgb, mix, triangulate


def _signed_area(p):
    x, y = p[:, 0], p[:, 1]
    return 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


def _inside(pt, poly):
    x, y = pt
    n = len(poly)
    j = n - 1
    c = False
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi:
            c = not c
        j = i
    return c


def _cross(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _hits(p, q, poly):
    """Does segment p-q properly cross any edge of poly (edges touching p or q don't count)?"""
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        if (np.allclose(a, p) or np.allclose(b, p) or np.allclose(a, q) or np.allclose(b, q)):
            continue
        d1, d2 = _cross(p, q, a), _cross(p, q, b)
        d3, d4 = _cross(a, b, p), _cross(a, b, q)
        if (d1 > 0) != (d2 > 0) and (d3 > 0) != (d4 > 0):
            return True
    return False


def _bridge(outer, hole):
    """Join a hole to its outer outline with a zero-width cut, so ear clipping can fill the shape."""
    hi = int(np.argmax(hole[:, 0]))
    hp = hole[hi]
    order = np.argsort(np.sum((outer - hp) ** 2, axis=1))
    best = int(order[0])
    for i in order[:60]:
        if not _hits(hp, outer[i], outer) and not _hits(hp, outer[i], hole):
            best = int(i)
            break
    h = np.roll(hole, -hi, axis=0)
    return np.concatenate([outer[:best + 1], h, h[:1], outer[best:]])


@lru_cache(maxsize=64)
def outlines(text, bold=True):
    """[(outer polygon, [holes])] for the text, 1 unit tall per line of capitals."""
    from matplotlib.textpath import TextPath
    from matplotlib.font_manager import FontProperties
    fp = FontProperties(family="DejaVu Sans", weight="bold" if bold else "normal")
    path = TextPath((0, 0), text, size=1.0, prop=fp)
    polys = [np.asarray(p, np.float64) for p in path.to_polygons(closed_only=True) if len(p) >= 3]
    polys = [p[:-1] if np.allclose(p[0], p[-1]) else p for p in polys]
    depth = []
    for i, p in enumerate(polys):
        depth.append(sum(1 for j, q in enumerate(polys) if j != i and _inside(tuple(p[0]), q)))
    outers = [p if _signed_area(p) > 0 else p[::-1] for p, d in zip(polys, depth) if d % 2 == 0]
    holes = [p if _signed_area(p) < 0 else p[::-1] for p, d in zip(polys, depth) if d % 2 == 1]
    groups = [(o, []) for o in outers]
    for h in holes:
        for o, hs in sorted(groups, key=lambda g: abs(_signed_area(g[0]))):
            if _inside(h[0], o):
                hs.append(h)
                break
    return groups


def text_mesh(text, height=1.0, depth=0.25, color="#4361ee", side=None, bold=True, **kw):
    """A solid mesh of the text, centred on x, standing on y = 0, facing +z."""
    groups = outlines(str(text)[:40], bold)
    if not groups:
        return None
    allp = np.concatenate([o for o, _ in groups])
    minx, maxx = allp[:, 0].min(), allp[:, 0].max()
    miny, maxy = allp[:, 1].min(), allp[:, 1].max()
    s = height / max(1e-6, (maxy - miny))
    cx = (minx + maxx) / 2
    top_c, side_c = rgb(color), rgb(side) if side is not None else mix(color, "#000000", 0.35)
    V, F, C = [], [], []
    z0, z1 = -depth / 2, depth / 2
    for outer, holes in groups:
        shape = outer
        for h in sorted(holes, key=lambda h: -h[:, 0].max()):
            shape = _bridge(shape, h)
        pts = (shape - [cx, miny]) * s
        base = len(V)
        n = len(pts)
        V += [(x, y, z1) for x, y in pts] + [(x, y, z0) for x, y in pts]
        for a, b, c in triangulate([tuple(p) for p in pts]):
            F += [(base + a, base + b, base + c), (base + n + c, base + n + b, base + n + a)]
            C += [top_c, mix(color, "#000000", 0.2)]
        for ring in [outer] + list(holes):
            rp = (ring - [cx, miny]) * s
            m = len(rp)
            rb = len(V)
            V += [(x, y, z1) for x, y in rp] + [(x, y, z0) for x, y in rp]
            for i in range(m):
                j = (i + 1) % m
                F += [(rb + i, rb + m + i, rb + j), (rb + j, rb + m + i, rb + m + j)]
                C += [side_c, side_c]
    m = Mesh(np.array(V, np.float32), np.array(F, np.int32), np.array(C, np.float32), **kw)
    # face the caps toward +z / -z and the sides outward
    tri = m.v[m.f]
    nn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    cen = tri.mean(axis=1)
    cap = np.abs(nn[:, 2]) > 0.9 * (np.linalg.norm(nn, axis=1) + 1e-12)
    flip = np.zeros(len(m.f), bool)
    flip[cap] = nn[cap, 2] * np.sign(cen[cap, 2]) < 0
    m.f[flip] = m.f[flip][:, ::-1]
    return m


def available():
    try:
        import matplotlib  # noqa: F401
        return True
    except Exception:
        return False
