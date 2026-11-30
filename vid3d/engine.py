"""A small 3D renderer drawn entirely with numpy + Pillow: no GPU, no Blender, nothing to install.

Style: clean low-poly 3D (flat-shaded faces, soft planar shadows, fog, a studio floor), drawn with the
painter's algorithm and supersampled for smooth edges.

Coordinates: y is up, the floor is y = 0, units are roughly "metres" (a hero object is about 1-2 tall).
"""
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


# ---------------------------------------------------------------- colours
def rgb(c):
    """'#rrggbb' / (r, g, b) 0-255 / (r, g, b) 0-1  ->  np.array 0-1."""
    if isinstance(c, str):
        c = c.lstrip("#")
        if len(c) == 3:
            c = "".join(ch * 2 for ch in c)
        return np.array([int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)], dtype=np.float32)
    a = np.array(c, dtype=np.float32)[:3]
    return a / 255 if a.max() > 1.0 else a


def mix(a, b, t):
    return rgb(a) * (1 - t) + rgb(b) * t


def hexc(c):
    c = np.clip(rgb(c), 0, 1)
    return "#%02x%02x%02x" % tuple(int(round(x * 255)) for x in c)


# ---------------------------------------------------------------- meshes
class Mesh:
    """Triangles with one colour per face.

    v: (N, 3) vertices, f: (M, 3) vertex indices, c: (M, 3) colours 0-1.
    emissive: not lit (sun, screens, glowing things). double: drawn from both sides (rings, flat panels).
    alpha: 0-1 see-through. shine: 0-1 highlight. shadow: casts a floor shadow.
    """
    __slots__ = ("v", "f", "c", "emissive", "double", "alpha", "shine", "shadow", "tag", "order", "bias")

    def __init__(self, v, f, color="#cccccc", emissive=False, double=False, alpha=1.0, shine=0.3, shadow=True,
                 tag=""):
        self.v = np.asarray(v, dtype=np.float32).reshape(-1, 3)
        self.f = np.asarray(f, dtype=np.int32).reshape(-1, 3)
        if isinstance(color, np.ndarray) and color.ndim == 2:
            self.c = color.astype(np.float32)
        else:
            self.c = np.tile(rgb(color), (len(self.f), 1))
        self.emissive, self.double, self.alpha, self.shine, self.shadow = emissive, double, alpha, shine, shadow
        self.tag = tag
        self.order = 0
        self.bias = 0.0

    def copy(self):
        m = Mesh(self.v.copy(), self.f.copy(), self.c.copy(), self.emissive, self.double, self.alpha, self.shine,
                 self.shadow, self.tag)
        m.order = self.order
        m.bias = self.bias
        return m

    def paint(self, color):
        self.c = np.tile(rgb(color), (len(self.f), 1))
        return self

    def set(self, **kw):
        for k, val in kw.items():
            setattr(self, k, val)
        return self

    def moved(self, pos=(0, 0, 0), rot=(0, 0, 0), scale=1.0):
        m = self.copy()
        m.v = transform_points(m.v, pos, rot, scale)
        return m

    def centroid(self):
        return self.v.mean(axis=0) if len(self.v) else np.zeros(3, np.float32)

    def bounds(self):
        return self.v.min(axis=0), self.v.max(axis=0)


def rot_matrix(rot):
    """Euler degrees (x, y, z), applied x then y then z."""
    rx, ry, rz = (math.radians(a) for a in rot)
    cx, sx, cy, sy, cz, sz = math.cos(rx), math.sin(rx), math.cos(ry), math.sin(ry), math.cos(rz), math.sin(rz)
    X = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]], np.float32)
    Y = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]], np.float32)
    Z = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]], np.float32)
    return Z @ Y @ X


def transform_points(v, pos=(0, 0, 0), rot=(0, 0, 0), scale=1.0):
    s = np.array(scale if np.ndim(scale) else (scale,) * 3, np.float32)
    out = v * s
    if any(rot):
        out = out @ rot_matrix(rot).T
    return out + np.asarray(pos, np.float32)


def merge(meshes):
    """Join meshes that share the same material flags into one (faster sorting)."""
    meshes = [m for m in meshes if m is not None and len(m.f)]
    if not meshes:
        return None
    vs, fs, cs, off = [], [], [], 0
    for m in meshes:
        vs.append(m.v)
        fs.append(m.f + off)
        cs.append(m.c)
        off += len(m.v)
    a = meshes[0]
    m = Mesh(np.concatenate(vs), np.concatenate(fs), np.concatenate(cs), a.emissive, a.double, a.alpha, a.shine,
             a.shadow, a.tag)
    m.order = a.order
    m.bias = a.bias
    return m


# ---------------------------------------------------------------- primitives
def box(w=1.0, h=1.0, d=1.0, color="#cccccc", center_y=False, **kw):
    x, y, z = w / 2, h, d / 2
    y0 = -h / 2 if center_y else 0.0
    y1 = y0 + h
    v = [(-x, y0, -z), (x, y0, -z), (x, y1, -z), (-x, y1, -z), (-x, y0, z), (x, y0, z), (x, y1, z), (-x, y1, z)]
    f = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 4, 7), (0, 7, 3), (1, 2, 6), (1, 6, 5), (3, 7, 6),
         (3, 6, 2), (0, 1, 5), (0, 5, 4)]
    return Mesh(v, f, color, **kw)


def rounded_box(w=1.0, h=1.0, d=1.0, r=0.12, n=4, color="#cccccc", center_y=False, **kw):
    """A box with soft rounded edges."""
    r = max(1e-3, min(r, w / 2 - 1e-3, h / 2 - 1e-3, d / 2 - 1e-3))
    half = np.array([w / 2, h / 2, d / 2], np.float32)
    inner = half - r

    def coords(k):
        a = np.linspace(0, math.pi / 2, n + 1)
        side = inner[k] + r * np.sin(a)          # inner .. half
        return np.concatenate([-side[::-1], side])
    verts, faces = [], []
    for ax in range(3):
        b, c = [i for i in range(3) if i != ax]
        cb, cc = coords(b), coords(c)
        for sgn in (1, -1):
            base = len(verts)
            for x in cb:
                for y in cc:
                    p = [0.0, 0.0, 0.0]
                    p[ax], p[b], p[c] = sgn * half[ax], x, y
                    verts.append(p)
            nb, nc = len(cb), len(cc)
            for i in range(nb - 1):
                for j in range(nc - 1):
                    q = base + i * nc + j
                    faces += [(q, q + nc, q + 1), (q + 1, q + nc, q + nc + 1)]
    p = np.array(verts, np.float32)
    core = np.clip(p, -inner, inner)
    dirn = p - core
    ln = np.linalg.norm(dirn, axis=1, keepdims=True)
    ln[ln == 0] = 1
    p = core + dirn / ln * r
    if not center_y:
        p[:, 1] += h / 2
    f = np.array(faces, np.int32)
    tri = p[f]
    area = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    m = Mesh(p, f[area > 1e-10], color, **kw)
    _fix_winding(m)
    return m


def _fix_winding(m, center=None):
    """Make every face point away from the centre (for closed convex-ish shapes)."""
    c = m.v.mean(axis=0) if center is None else np.asarray(center, np.float32)
    tri = m.v[m.f]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    out = (tri.mean(axis=1) - c)
    flip = (n * out).sum(axis=1) < 0
    m.f[flip] = m.f[flip][:, ::-1]


def uv_sphere(r=1.0, seg=28, rings=14, color="#cccccc", **kw):
    vs = [(0, r, 0)]
    for i in range(1, rings):
        th = math.pi * i / rings
        for j in range(seg):
            ph = 2 * math.pi * j / seg
            vs.append((r * math.sin(th) * math.cos(ph), r * math.cos(th), r * math.sin(th) * math.sin(ph)))
    vs.append((0, -r, 0))
    f = []
    for j in range(seg):
        f.append((0, 1 + (j + 1) % seg, 1 + j))
    for i in range(rings - 2):
        a0, b0 = 1 + i * seg, 1 + (i + 1) * seg
        for j in range(seg):
            j1 = (j + 1) % seg
            f.append((a0 + j, a0 + j1, b0 + j))
            f.append((a0 + j1, b0 + j1, b0 + j))
    last = len(vs) - 1
    b0 = 1 + (rings - 2) * seg
    for j in range(seg):
        f.append((last, b0 + j, b0 + (j + 1) % seg))
    m = Mesh(vs, f, color, **kw)
    _fix_winding(m, (0, 0, 0))
    return m


def ico_sphere(r=1.0, level=2, color="#cccccc", **kw):
    t = (1 + 5 ** 0.5) / 2
    v = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t), (t, 0, -1),
         (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    f = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6),
         (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10),
         (8, 6, 7), (9, 8, 1)]
    v = [np.array(p, np.float64) / np.linalg.norm(p) for p in v]
    for _ in range(level):
        cache, nf = {}, []

        def mid(a, b):
            k = (min(a, b), max(a, b))
            if k not in cache:
                p = v[a] + v[b]
                v.append(p / np.linalg.norm(p))
                cache[k] = len(v) - 1
            return cache[k]
        for a, b, c in f:
            ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
            nf += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
        f = nf
    m = Mesh(np.array(v) * r, f, color, **kw)
    _fix_winding(m, (0, 0, 0))
    return m


def lathe(profile, seg=24, color="#cccccc", caps=True, **kw):
    """Spin a (radius, y) profile (bottom to top) around the y axis: vases, bulbs, rockets, trophies."""
    prof = [(max(0.0, float(r)), float(y)) for r, y in profile]
    vs, f = [], []
    for r, y in prof:
        for j in range(seg):
            a = 2 * math.pi * j / seg
            vs.append((r * math.cos(a), y, r * math.sin(a)))
    for i in range(len(prof) - 1):
        for j in range(seg):
            j1 = (j + 1) % seg
            a, b, c, d = i * seg + j, i * seg + j1, (i + 1) * seg + j, (i + 1) * seg + j1
            f += [(a, c, b), (b, c, d)]
    if caps:
        for idx, (r, y) in ((0, prof[0]), (len(prof) - 1, prof[-1])):
            if r > 1e-4:
                ci = len(vs)
                vs.append((0, y, 0))
                for j in range(seg):
                    j1 = (j + 1) % seg
                    a, b = idx * seg + j, idx * seg + j1
                    f.append((ci, b, a) if idx == 0 else (ci, a, b))
    v = np.array(vs, np.float32)
    f = np.array(f, np.int32)
    # drop degenerate faces where the profile touches the axis
    tri = v[f]
    area = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    f = f[area > 1e-9]
    m = Mesh(v, f, color, **kw)
    _orient_lathe(m)
    return m


def _orient_lathe(m):
    """Faces point away from the y axis (or up/down on flat caps)."""
    tri = m.v[m.f]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    cen = tri.mean(axis=1)
    radial = cen.copy()
    radial[:, 1] = 0
    ymid = (m.v[:, 1].min() + m.v[:, 1].max()) / 2
    flat = np.linalg.norm(radial, axis=1) < 1e-4
    out = radial
    capdir = np.zeros_like(cen)
    capdir[:, 1] = np.sign(cen[:, 1] - ymid + 1e-6)
    horiz = np.abs(n[:, 1]) > 0.98 * np.linalg.norm(n, axis=1)
    out = np.where((flat | horiz)[:, None], capdir, out)
    flip = (n * out).sum(axis=1) < 0
    m.f[flip] = m.f[flip][:, ::-1]


def cylinder(r=0.5, h=1.0, seg=24, color="#cccccc", r_top=None, **kw):
    rt = r if r_top is None else r_top
    return lathe([(r, 0), (rt, h)], seg, color, **kw)


def cone(r=0.5, h=1.0, seg=24, color="#cccccc", **kw):
    return lathe([(r, 0), (0.0001, h)], seg, color, **kw)


def torus(R=1.0, r=0.25, seg=32, tube=12, color="#cccccc", **kw):
    vs, f = [], []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        for j in range(tube):
            b = 2 * math.pi * j / tube
            x = (R + r * math.cos(b)) * math.cos(a)
            z = (R + r * math.cos(b)) * math.sin(a)
            vs.append((x, r * math.sin(b), z))
    for i in range(seg):
        for j in range(tube):
            a, b = i * tube + j, i * tube + (j + 1) % tube
            c, d = ((i + 1) % seg) * tube + j, ((i + 1) % seg) * tube + (j + 1) % tube
            f += [(a, b, c), (b, d, c)]
    m = Mesh(vs, f, color, **kw)
    # orient away from the tube's centre circle
    tri = m.v[m.f]
    cen = tri.mean(axis=1)
    ring = cen.copy()
    ring[:, 1] = 0
    ln = np.linalg.norm(ring, axis=1, keepdims=True)
    ln[ln == 0] = 1
    ring = ring / ln * R
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    flip = (n * (cen - ring)).sum(axis=1) < 0
    m.f[flip] = m.f[flip][:, ::-1]
    return m


def disc(r=1.0, seg=48, color="#cccccc", r_in=0.0, y=0.0, **kw):
    """Flat disc or ring lying on the floor plane, facing up."""
    vs, f = [], []
    if r_in <= 0:
        vs.append((0, y, 0))
        for j in range(seg):
            a = 2 * math.pi * j / seg
            vs.append((r * math.cos(a), y, r * math.sin(a)))
        for j in range(seg):
            f.append((0, 1 + (j + 1) % seg, 1 + j))
    else:
        for j in range(seg):
            a = 2 * math.pi * j / seg
            vs.append((r * math.cos(a), y, r * math.sin(a)))
            vs.append((r_in * math.cos(a), y, r_in * math.sin(a)))
        for j in range(seg):
            j1 = (j + 1) % seg
            o0, i0, o1, i1 = 2 * j, 2 * j + 1, 2 * j1, 2 * j1 + 1
            f += [(o0, i0, o1), (o1, i0, i1)]
    m = Mesh(vs, f, color, **kw)
    tri = m.v[m.f]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    flip = n[:, 1] < 0
    m.f[flip] = m.f[flip][:, ::-1]
    return m


def triangulate(poly):
    """Ear clipping. poly: list of (x, y), any winding, simple polygon. Returns index triples."""
    pts = [tuple(map(float, p)) for p in poly]
    if len(pts) > 2 and pts[0] == pts[-1]:
        pts = pts[:-1]
    n = len(pts)
    if n < 3:
        return []
    area = sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n))
    idx = list(range(n)) if area > 0 else list(range(n))[::-1]

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    def inside(p, a, b, c):
        return cross(a, b, p) >= 0 and cross(b, c, p) >= 0 and cross(c, a, p) >= 0

    out, guard = [], 0
    while len(idx) > 3 and guard < 10000:
        guard += 1
        m = len(idx)
        ear = False
        for k in range(m):
            i0, i1, i2 = idx[(k - 1) % m], idx[k], idx[(k + 1) % m]
            a, b, c = pts[i0], pts[i1], pts[i2]
            if cross(a, b, c) <= 1e-12:
                continue
            if any(inside(pts[j], a, b, c) for j in idx
                   if j not in (i0, i1, i2) and pts[j] != a and pts[j] != b and pts[j] != c):
                continue
            out.append((i0, i1, i2))
            idx.pop(k)
            ear = True
            break
        if not ear:  # self-touching or numerically messy: fan the rest
            break
    for k in range(1, len(idx) - 1):
        out.append((idx[0], idx[k], idx[k + 1]))
    return out


def extrude(poly, depth=0.2, color="#cccccc", side_color=None, **kw):
    """Extrude a 2D outline (x, y) along z, centred on z = 0. Stars, gears, arrows, hearts, map shapes."""
    pts = [tuple(p) for p in poly]
    if len(pts) > 2 and pts[0] == pts[-1]:
        pts = pts[:-1]
    n = len(pts)
    tris = triangulate(pts)
    z0, z1 = -depth / 2, depth / 2
    vs = [(x, y, z1) for x, y in pts] + [(x, y, z0) for x, y in pts]
    f, cols = [], []
    top = rgb(color)
    side = rgb(side_color) if side_color is not None else mix(color, "#000000", 0.15)
    for a, b, c in tris:
        f.append((a, b, c))
        f.append((n + c, n + b, n + a))
        cols += [top, top]
    for i in range(n):
        j = (i + 1) % n
        f += [(i, n + i, j), (j, n + i, n + j)]
        cols += [side, side]
    m = Mesh(vs, f, np.array(cols, np.float32), **kw)
    _fix_winding_extrude(m, n, depth)
    return m


def _fix_winding_extrude(m, n, depth):
    tri = m.v[m.f]
    nn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    cen = tri.mean(axis=1)
    caps = np.abs(nn[:, 2]) > 0.98 * (np.linalg.norm(nn, axis=1) + 1e-12)
    flip = np.zeros(len(m.f), bool)
    flip[caps] = (nn[caps, 2] * np.sign(cen[caps, 2])) < 0
    # sides: outward = away from the polygon interior; test with a point nudged along the normal
    side = ~caps
    if side.any():
        poly = m.v[:n, :2]
        ln = np.linalg.norm(nn[side, :2], axis=1, keepdims=True) + 1e-12
        probe = cen[side, :2] + nn[side, :2] / ln * 1e-3
        flip[side] = _points_in_poly(probe, poly)
    m.f[flip] = m.f[flip][:, ::-1]


def _points_in_poly(p, poly):
    x, y = p[:, 0][:, None], p[:, 1][:, None]
    x1, y1 = poly[:, 0][None], poly[:, 1][None]
    x2, y2 = np.roll(poly[:, 0], -1)[None], np.roll(poly[:, 1], -1)[None]
    cond = ((y1 > y) != (y2 > y)) & (x < (x2 - x1) * (y - y1) / (y2 - y1 + 1e-12) + x1)
    return cond.sum(axis=1) % 2 == 1


def tube(path, r=0.05, sides=8, color="#cccccc", closed=False, **kw):
    """Sweep a circle along a 3D polyline (orbits, wires, DNA strands, rivers)."""
    P = np.asarray(path, np.float32)
    n = len(P)
    if n < 2:
        return None
    T = np.gradient(P, axis=0)
    if closed:
        T = np.roll(P, -1, axis=0) - np.roll(P, 1, axis=0)
    T /= np.linalg.norm(T, axis=1, keepdims=True) + 1e-9
    ref = np.array([0, 1, 0], np.float32)
    if abs(np.dot(T[0], ref)) > 0.9:
        ref = np.array([1, 0, 0], np.float32)
    N = np.cross(T[0], ref)
    N /= np.linalg.norm(N) + 1e-9
    vs = []
    for i in range(n):
        N = N - T[i] * np.dot(N, T[i])
        N /= np.linalg.norm(N) + 1e-9
        B = np.cross(T[i], N)
        for k in range(sides):
            a = 2 * math.pi * k / sides
            vs.append(P[i] + r * (math.cos(a) * N + math.sin(a) * B))
    f = []
    segs = n if closed else n - 1
    for i in range(segs):
        i1 = (i + 1) % n
        for k in range(sides):
            k1 = (k + 1) % sides
            a, b, c, d = i * sides + k, i * sides + k1, i1 * sides + k, i1 * sides + k1
            f += [(a, c, b), (b, c, d)]
    m = Mesh(vs, f, color, **kw)
    # orient away from the path
    tri = m.v[m.f]
    cen = tri.mean(axis=1)
    near = np.repeat(np.arange(segs), sides * 2)
    axis_pt = (P[near] + P[(near + 1) % n]) / 2
    nn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    flip = (nn * (cen - axis_pt)).sum(axis=1) < 0
    m.f[flip] = m.f[flip][:, ::-1]
    return m


def heightfield(size=6.0, n=40, fn=None, color_fn=None, **kw):
    """Terrain: fn(x, z) -> height. color_fn(height, slope) -> colour."""
    xs = np.linspace(-size / 2, size / 2, n + 1)
    X, Z = np.meshgrid(xs, xs)
    Y = fn(X, Z) if fn else np.zeros_like(X)
    v = np.stack([X.ravel(), Y.ravel(), Z.ravel()], axis=1)
    f = []
    for i in range(n):
        for j in range(n):
            a = i * (n + 1) + j
            b, c, d = a + 1, a + n + 1, a + n + 2
            f += [(a, c, b), (b, c, d)]
    m = Mesh(v, f, "#88aa66", **kw)
    tri = m.v[m.f]
    nn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    flip = nn[:, 1] < 0
    m.f[flip] = m.f[flip][:, ::-1]
    if color_fn:
        tri = m.v[m.f]
        nn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        slope = 1 - np.abs(nn[:, 1]) / (np.linalg.norm(nn, axis=1) + 1e-9)
        hts = tri[:, :, 1].mean(axis=1)
        m.c = np.array([rgb(color_fn(h, s)) for h, s in zip(hts, slope)], np.float32)
    return m


# ---------------------------------------------------------------- camera
class Camera:
    def __init__(self, eye=(0, 2, 6), target=(0, 1, 0), fov=38.0):
        self.eye = np.asarray(eye, np.float32)
        self.target = np.asarray(target, np.float32)
        self.fov = fov

    @staticmethod
    def orbit(target=(0, 1, 0), dist=6.0, azim=0.0, elev=15.0, fov=38.0):
        """azim 0 = looking from +z toward -z; elev degrees above the horizon."""
        t = np.asarray(target, np.float32)
        a, e = math.radians(azim), math.radians(elev)
        eye = t + dist * np.array([math.sin(a) * math.cos(e), math.sin(e), math.cos(a) * math.cos(e)], np.float32)
        return Camera(eye, t, fov)

    def basis(self):
        f = self.target - self.eye
        f /= np.linalg.norm(f) + 1e-9
        up = np.array([0, 1, 0], np.float32)
        r = np.cross(f, up)
        if np.linalg.norm(r) < 1e-6:
            r = np.array([1, 0, 0], np.float32)
        r /= np.linalg.norm(r)
        u = np.cross(r, f)
        return r, u, f

    def project(self, pts, W, H):
        """World points (N, 3) -> screen (N, 2) and depth (N,)."""
        r, u, f = self.basis()
        d = np.asarray(pts, np.float32).reshape(-1, 3) - self.eye
        x, y, z = d @ r, d @ u, d @ f
        focal = (min(W, H) / 2) / math.tan(math.radians(self.fov) / 2)
        zz = np.maximum(z, 1e-3)
        return np.stack([W / 2 + x / zz * focal, H / 2 - y / zz * focal], axis=1), z


# ---------------------------------------------------------------- lighting / look
class Look:
    def __init__(self, bg_top="#eef2f8", bg_bottom="#cfd8e6", floor="#e4e9f1", floor_edge=None, fog=0.25,
                 light=(-0.45, 1.0, 0.55), ambient=0.42, shadow=0.28, stars=False, grid=None, floor_on=True,
                 ink=None):
        self.bg_top, self.bg_bottom, self.floor = bg_top, bg_bottom, floor
        self.floor_edge = floor_edge or bg_bottom
        self.fog, self.ambient, self.shadow, self.stars, self.grid = fog, ambient, shadow, stars, grid
        L = np.asarray(light, np.float32)
        self.light = L / np.linalg.norm(L)
        self.floor_on = floor_on
        self.ink = ink  # optional outline colour for a "toon" look


_BG_CACHE = {}


def _background(W, H, look, seed=7):
    key = (W, H, look.bg_top, look.bg_bottom, bool(look.stars), seed)
    if key not in _BG_CACHE:
        if len(_BG_CACHE) > 6:
            _BG_CACHE.clear()
        _BG_CACHE[key] = _make_background(W, H, look, seed)
    return _BG_CACHE[key].copy()


def _background_cached(W, H, look, seed=7):
    key = (W, H, look.bg_top, look.bg_bottom, bool(look.stars), seed)
    if key not in _BG_CACHE:
        _background(W, H, look, seed)
    return _BG_CACHE[key]


def _make_background(W, H, look, seed=7):
    fW, fH = W, H
    W, H = max(16, W // 4), max(16, H // 4)
    top, bot = rgb(look.bg_top), rgb(look.bg_bottom)
    t = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
    grad = top[None, None] * (1 - t) + bot[None, None] * t
    img = np.broadcast_to(grad, (H, W, 3)).copy()
    # soft vignette
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    dd = ((xx - W / 2) / (W * 0.75)) ** 2 + ((yy - H * 0.45) / (H * 0.85)) ** 2
    img *= (1 - 0.18 * np.clip(dd, 0, 1))[..., None]
    out = Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8), "RGB").resize((fW, fH), Image.BILINEAR)
    if look.stars:
        rng = np.random.default_rng(seed)
        k = int(fW * fH / 9000)
        d = ImageDraw.Draw(out)
        for x, y, b, s in zip(rng.integers(0, fW, k), rng.integers(0, fH, k), rng.uniform(0.3, 1.0, k),
                              rng.choice([1, 1, 1, 2, 2, 3], k)):
            g = int(255 * b)
            d.ellipse([x, y, x + s * fW / 1920, y + s * fW / 1920], fill=(g, g, min(255, g + 20)))
    return out


def _floor(img, cam, look, W, H, radius=14.0):
    """A large soft floor disc that fades into the background."""
    draw = ImageDraw.Draw(img, "RGBA")
    rings = 10
    fc, ec = rgb(look.floor), rgb(look.floor_edge)
    for i in range(rings, 0, -1):
        rr = radius * i / rings
        pts = [(rr * math.cos(a), 0.0, rr * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 96, endpoint=False)]
        P, z = cam.project(np.array(pts, np.float32), W, H)
        if (z <= 0.05).all():
            continue
        P = P[z > 0.05]
        if len(P) < 3:
            continue
        k = (i - 1) / (rings - 1)
        col = fc * (1 - k ** 1.6) + ec * (k ** 1.6)
        a = int(255 * (1 - 0.85 * k ** 3))
        draw.polygon([tuple(p) for p in P], fill=tuple(int(c * 255) for c in col) + (a,))
    if look.grid:
        gcol = tuple(int(c * 255) for c in rgb(look.grid)) + (70,)
        for x in np.arange(-8, 8.01, 1.0):
            for seg in (((x, 0, -8), (x, 0, 8)), ((-8, 0, x), (8, 0, x))):
                P, z = cam.project(np.array(seg, np.float32), W, H)
                if (z > 0.1).all():
                    draw.line([tuple(P[0]), tuple(P[1])], fill=gcol, width=max(1, W // 900))


BACKEND = {"mode": "auto", "last": "", "failed": "", "info": ""}


def set_backend(mode):
    """auto (GPU if it works), gpu, or cpu."""
    BACKEND["mode"] = mode or "auto"


def render(meshes, cam, W=1920, H=1080, look=None, ss=2, background=None, quads=None):
    """Draw meshes and return an RGB PIL image of size (W, H). Uses the graphics card when it can."""
    look = look or Look()
    if BACKEND["mode"] != "cpu" and not BACKEND["failed"] and background is None:
        try:
            from . import gpu
            key = (W, H, look.bg_top, look.bg_bottom, bool(look.stars), 7)
            bg = _background_cached(W, H, look)
            img = gpu.render(meshes, cam, W, H, look, bg, key, quads, samples=8 if ss >= 2 else 4)
            if not BACKEND["info"]:
                BACKEND["info"] = gpu.info()
            BACKEND["last"] = "gpu"
            return img
        except Exception as e:  # no OpenGL 3.3, driver trouble, moderngl missing: draw on the CPU instead
            BACKEND["failed"] = f"{e.__class__.__name__}: {str(e)[:300]}"
    BACKEND["last"] = "cpu"
    return _render_cpu(meshes, cam, W, H, look, ss, background)


def _render_cpu(meshes, cam, W=1920, H=1080, look=None, ss=2, background=None):
    look = look or Look()
    SW, SH = int(W * ss), int(H * ss)
    img = background.resize((SW, SH)) if background is not None else _background(SW, SH, look)
    if look.floor_on:
        small = img.resize((SW // 2, SH // 2), Image.BILINEAR)
        _floor(small, cam, look, SW // 2, SH // 2)
        img = small.resize((SW, SH), Image.BILINEAR)
    meshes = [m for m in meshes if m is not None and len(m.f)]
    if not meshes:
        return _downsample(img, W, H, ss)

    # ---- shadows: flatten casters onto the floor along the light direction
    if look.floor_on and look.shadow > 0:
        casters = [m for m in meshes if m.shadow and m.alpha > 0.3]
        if casters:
            V = np.concatenate([m.v[m.f].reshape(-1, 3) for m in casters])
            L = look.light
            hgt = np.maximum(V[:, 1], 0)
            Vs = V - (L / max(L[1], 0.2))[None] * hgt[:, None]
            Vs[:, 1] = 0.002
            q = 4
            P, z = cam.project(Vs, SW // q, SH // q)
            P = P.reshape(-1, 3, 2)
            z = z.reshape(-1, 3)
            ok = (z > 0.05).all(axis=1)
            mask = Image.new("L", (SW // q, SH // q), 0)
            md = ImageDraw.Draw(mask)
            for tri in P[ok].tolist():
                md.polygon([tuple(p) for p in tri], fill=255)
            mask = mask.filter(ImageFilter.GaussianBlur(radius=max(1.5, SH / q / 150))).resize((SW, SH),
                                                                                               Image.BILINEAR)
            dark = Image.new("RGB", (SW, SH), (20, 24, 40))
            img = Image.composite(dark, img, mask.point(lambda a: int(a * look.shadow)))

    # ---- gather all faces
    r, u, f = cam.basis()
    tris, cols, alphas, flags, orders, biases = [], [], [], [], [], []
    for m in meshes:
        T = m.v[m.f]
        orders.append(np.full(len(T), m.order, np.float32))
        biases.append(np.full(len(T), m.bias, np.float32))
        tris.append(T)
        cols.append(m.c)
        alphas.append(np.full(len(T), m.alpha, np.float32))
        flags.append(np.tile([m.emissive, m.double, m.shine], (len(T), 1)).astype(np.float32))
    T = np.concatenate(tris)
    C = np.concatenate(cols)
    A = np.concatenate(alphas)
    FL = np.concatenate(flags)
    OR = np.concatenate(orders)
    BI = np.concatenate(biases)

    N = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-12
    cen = T.mean(axis=1)
    view = cam.eye[None] - cen
    vdist = np.linalg.norm(view, axis=1, keepdims=True) + 1e-9
    vdir = view / vdist
    facing = (N * vdir).sum(axis=1)
    double = FL[:, 1] > 0.5
    keep = (facing > 0) | double
    N = np.where((facing < 0)[:, None] & double[:, None], -N, N)

    # depth & clipping
    P, z = cam.project(T.reshape(-1, 3), SW, SH)
    P = P.reshape(-1, 3, 2)
    z = z.reshape(-1, 3)
    keep &= (z > 0.05).all(axis=1)
    pad = max(SW, SH)
    keep &= ~((P[:, :, 0] < -pad).all(axis=1) | (P[:, :, 0] > SW + pad).all(axis=1) |
              (P[:, :, 1] < -pad).all(axis=1) | (P[:, :, 1] > SH + pad).all(axis=1))

    # shading
    L = look.light
    fill_dir = np.array([0.6, 0.35, -0.7], np.float32)
    fill_dir /= np.linalg.norm(fill_dir)
    diff = np.clip((N * L).sum(axis=1), 0, 1)
    fill = np.clip((N * fill_dir).sum(axis=1), 0, 1)
    sky = 0.5 + 0.5 * N[:, 1]
    H_ = L[None] + vdir
    H_ /= np.linalg.norm(H_, axis=1, keepdims=True) + 1e-9
    spec = np.clip((N * H_).sum(axis=1), 0, 1) ** 28 * FL[:, 2] * 0.9
    rim = (1 - np.clip(facing, 0, 1)) ** 3 * 0.18
    light = look.ambient + 0.62 * diff + 0.16 * fill + 0.12 * sky
    shaded = C * light[:, None] + (spec + rim)[:, None]
    emis = FL[:, 0] > 0.5
    shaded[emis] = C[emis]
    # fog toward the lower background colour
    if look.fog > 0:
        d = z.mean(axis=1)
        dn = np.clip((d - 4.0) / 18.0, 0, 1) * look.fog
        shaded = shaded * (1 - dn[:, None]) + rgb(look.bg_bottom)[None] * dn[:, None]
    shaded = np.clip(shaded, 0, 1)

    order = np.lexsort((-(z.mean(axis=1) - BI)[keep], OR[keep]))
    idx = np.nonzero(keep)[0][order]
    draw = ImageDraw.Draw(img, "RGBA")
    col8 = (shaded * 255).astype(np.uint8)
    a8 = (np.clip(A, 0, 1) * 255).astype(np.uint8)
    ink = tuple(int(c * 255) for c in rgb(look.ink)) if look.ink else None
    Pl = P.tolist()
    for i in idx:
        c = col8[i]
        fillc = (int(c[0]), int(c[1]), int(c[2]), int(a8[i]))
        poly = [tuple(p) for p in Pl[i]]
        if a8[i] >= 250:
            draw.polygon(poly, fill=fillc, outline=fillc)
        else:
            draw.polygon(poly, fill=fillc)
    return _downsample(img, W, H, ss)


def _downsample(img, W, H, ss):
    if ss == 2:
        return img.reduce(2)
    if ss != 1:
        return img.resize((W, H), Image.LANCZOS)
    return img


# ---------------------------------------------------------------- easing
def ease(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def ease_out(t):
    t = min(1.0, max(0.0, t))
    return 1 - (1 - t) ** 3


def ease_travel(t, a=0.22):
    """0..1 for things that travel: speeds up over the first `a`, cruises, slows down over the last `a`."""
    t = min(1.0, max(0.0, t))
    v = 1.0 / (1.0 - a)
    if t < a:
        return v * t * t / (2 * a)
    if t > 1 - a:
        return 1.0 - v * (1 - t) ** 2 / (2 * a)
    return v * (t - a / 2)


def ease_back(t, s=1.4):
    """Overshoots a little, then settles: things pop in."""
    t = min(1.0, max(0.0, t))
    t -= 1
    return t * t * ((s + 1) * t + s) + 1
