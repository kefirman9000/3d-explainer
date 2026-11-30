"""Lucide icons (ISC / MIT licensed — free for any use, including monetized videos; the license file sits next to
the icon data). Shared with Stick Explainer; here they become 3D signs (see icon_meshes) for things the 3D kit and
your model library don't have.

find("microscopes")  -> "microscope"      icon_meshes("gavel", color)  -> [Mesh]
"""
import json
import math
import os
import re
from functools import lru_cache

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons")

# words the writer uses that map to a better icon than a plain name match would
SYNONYMS = {"money": "banknote", "cash": "banknote", "dollar": "dollar-sign", "person": "user", "people": "users",
            "crowd": "users", "man": "user", "woman": "user", "doctor": "stethoscope", "hospital": "hospital",
            "medicine": "pill", "drug": "pill", "pills": "pill", "car": "car", "plane": "plane", "airplane": "plane",
            "ship": "ship", "boat": "sailboat", "train": "train-front", "bus": "bus", "bike": "bike", "bicycle": "bike",
            "computer": "monitor", "pc": "monitor", "laptop": "laptop", "phone": "smartphone", "email": "mail",
            "letter": "mail", "law": "scale", "justice": "scale", "court": "gavel", "judge": "gavel",
            "government": "landmark", "bank": "landmark", "museum": "landmark", "school": "school",
            "university": "graduation-cap", "student": "graduation-cap", "science": "flask-conical",
            "chemistry": "flask-conical", "lab": "flask-conical", "experiment": "flask-conical", "atom": "atom",
            "physics": "atom", "dna": "dna", "gene": "dna", "genetics": "dna", "germ": "bug", "bacteria": "bug",
            "virus": "biohazard", "disease": "biohazard", "health": "heart-pulse", "heartbeat": "heart-pulse",
            "brain": "brain", "idea": "lightbulb", "time": "clock", "history": "scroll", "ancient": "scroll",
            "war": "swords", "battle": "swords", "army": "shield", "soldier": "shield", "king": "crown",
            "queen": "crown", "royal": "crown", "castle": "castle", "church": "church", "religion": "church",
            "weather": "cloud-sun", "climate": "thermometer", "temperature": "thermometer", "heat": "flame",
            "fire": "flame", "energy": "zap", "electricity": "zap", "power": "zap", "battery": "battery",
            "oil": "fuel", "gas": "fuel", "factory": "factory", "industry": "factory", "farm": "tractor",
            "food": "utensils", "eat": "utensils", "water": "droplet", "ocean": "waves", "sea": "waves",
            "wave": "waves", "fish": "fish", "animal": "paw-print", "dog": "dog", "cat": "cat", "bird": "bird",
            "plant": "sprout", "growth": "sprout", "forest": "trees", "mountain": "mountain", "earth": "earth",
            "world": "earth", "planet": "orbit", "space": "rocket", "star": "star", "moon": "moon", "sun": "sun",
            "telescope": "telescope", "map": "map", "travel": "luggage", "home": "house", "city": "building-2",
            "building": "building", "office": "building-2", "work": "briefcase", "job": "briefcase",
            "business": "briefcase", "shop": "store", "store": "store", "shopping": "shopping-cart",
            "trade": "arrow-left-right", "music": "music", "film": "film", "movie": "clapperboard", "camera": "camera",
            "photo": "camera", "game": "gamepad-2", "sport": "trophy", "art": "palette", "paint": "paintbrush",
            "book": "book-open", "read": "book-open", "write": "pen-line", "news": "newspaper", "data": "database",
            "internet": "globe", "web": "globe", "network": "network", "ai": "bot", "robot": "bot", "code": "code",
            "security": "shield-check", "password": "key-round", "lock": "lock", "danger": "triangle-alert",
            "risk": "triangle-alert", "question": "circle-help", "search": "search", "calendar": "calendar",
            "chart": "chart-line", "statistics": "chart-column", "vote": "vote", "election": "vote",
            "family": "users", "baby": "baby", "sleep": "bed", "coffee": "coffee", "tea": "coffee", "wine": "wine",
            "beer": "beer", "pizza": "pizza", "cake": "cake", "gift": "gift", "love": "heart", "heart": "heart",
            "ant": "bug", "insect": "bug", "beetle": "bug", "spider": "bug", "everest": "mountain",
            "peak": "mountain", "hill": "mountain", "volcano": "mountain-snow", "skyscraper": "building-2",
            "pyramid": "pyramid", "whale": "fish", "shark": "fish", "fossil": "bone", "bone": "bone",
            "skeleton": "bone", "tower": None, "eiffel": None}


@lru_cache(maxsize=1)
def _data():
    try:
        with open(os.path.join(HERE, "lucide.json"), encoding="utf-8") as f:
            return json.load(f)
    except OSError:
        return {"icons": {}, "tags": {}}


def names():
    return list(_data()["icons"])


def _norm(w):
    w = re.sub(r"[^a-z0-9 ]+", " ", str(w).lower().replace("_", " ").replace("-", " ")).strip()
    return w


def find_strict(word):
    """Only a clear match (the icon's own name or a known synonym), for adding pictures nobody asked for."""
    w = _norm(word)
    if not w or " " in w:
        return None
    icons = _data()["icons"]
    sing = w[:-3] + "y" if w.endswith("ies") else w[:-1] if w.endswith("s") and len(w) > 3 else w
    for c in (w, sing):
        if c in SYNONYMS:
            return SYNONYMS[c] if SYNONYMS[c] in icons else None
        if c in icons:
            return c
    return None


@lru_cache(maxsize=2048)
def find(query):
    """Best icon name for a word or short phrase, or None when nothing fits well."""
    d = _data()
    icons, tags = d["icons"], d["tags"]
    q = _norm(query)
    if not q:
        return None
    words = q.split()
    singular = [w[:-3] + "y" if w.endswith("ies") else w[:-1] if w.endswith("s") and len(w) > 3 else w
                for w in words]
    for cand in (q.replace(" ", "-"), "-".join(singular)):
        if cand in icons:
            return cand
    for w in singular[::-1] + words[::-1]:  # the last word is usually the noun ("red apple" -> apple)
        if w in SYNONYMS:
            if SYNONYMS[w] is None:  # known word with no fitting icon: don't guess
                return None
            if SYNONYMS[w] in icons:
                return SYNONYMS[w]
        if w in icons:
            return w
    best, score = None, 0
    for name, tl in tags.items():
        parts = name.split("-")
        s = 0
        for w in set(singular):
            if w in parts:
                s += 3 if parts[0] == w else 2
            elif w in tl:
                s += 1
        if s > score or (s == score and best and len(name) < len(best)):
            best, score = name, s
    return best if score >= 2 else None


# ---------------------------------------------------------------- SVG path -> polylines
def _arc(x0, y0, rx, ry, phi, large, sweep, x1, y1, steps=None):
    if rx == 0 or ry == 0:
        return [(x1, y1)]
    phi = math.radians(phi)
    cp, sp = math.cos(phi), math.sin(phi)
    dx, dy = (x0 - x1) / 2, (y0 - y1) / 2
    x1p, y1p = cp * dx + sp * dy, -sp * dx + cp * dy
    rx, ry = abs(rx), abs(ry)
    lam = x1p ** 2 / rx ** 2 + y1p ** 2 / ry ** 2
    if lam > 1:
        rx, ry = rx * math.sqrt(lam), ry * math.sqrt(lam)
    num = rx ** 2 * ry ** 2 - rx ** 2 * y1p ** 2 - ry ** 2 * x1p ** 2
    den = rx ** 2 * y1p ** 2 + ry ** 2 * x1p ** 2
    co = math.sqrt(max(0, num / den)) if den else 0
    if large == sweep:
        co = -co
    cxp, cyp = co * rx * y1p / ry, -co * ry * x1p / rx
    cx, cy = cp * cxp - sp * cyp + (x0 + x1) / 2, sp * cxp + cp * cyp + (y0 + y1) / 2

    def ang(ux, uy, vx, vy):
        a = math.atan2(ux * vy - uy * vx, ux * vx + uy * vy)
        return a
    t1 = ang(1, 0, (x1p - cxp) / rx, (y1p - cyp) / ry)
    dt = ang((x1p - cxp) / rx, (y1p - cyp) / ry, (-x1p - cxp) / rx, (-y1p - cyp) / ry)
    if not sweep and dt > 0:
        dt -= 2 * math.pi
    elif sweep and dt < 0:
        dt += 2 * math.pi
    n = steps or max(4, int(abs(dt) / (math.pi / 12)))
    pts = []
    for k in range(1, n + 1):
        t = t1 + dt * k / n
        pts.append((cx + rx * math.cos(t) * cp - ry * math.sin(t) * sp, cy + rx * math.cos(t) * sp + ry * math.sin(t) * cp))
    return pts


def _bez(p0, p1, p2, p3, n=10):
    return [((1 - t) ** 3 * p0[0] + 3 * (1 - t) ** 2 * t * p1[0] + 3 * (1 - t) * t ** 2 * p2[0] + t ** 3 * p3[0],
             (1 - t) ** 3 * p0[1] + 3 * (1 - t) ** 2 * t * p1[1] + 3 * (1 - t) * t ** 2 * p2[1] + t ** 3 * p3[1])
            for t in (k / n for k in range(1, n + 1))]


class _Scanner:
    """Reads SVG path data, including the packed forms ("a1 1 0 01-1-1", ".5.5", "1e-3")."""
    NUM = re.compile(r"[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?")

    def __init__(self, d):
        self.d, self.i = d, 0

    def _skip(self):
        while self.i < len(self.d) and self.d[self.i] in " ,\t\r\n":
            self.i += 1

    def at_command(self):
        self._skip()
        return self.i < len(self.d) and self.d[self.i].isalpha()

    def done(self):
        self._skip()
        return self.i >= len(self.d)

    def command(self):
        self._skip()
        c = self.d[self.i]
        self.i += 1
        return c

    def number(self):
        self._skip()
        m = self.NUM.match(self.d, self.i)
        if not m:
            raise ValueError(f"number expected at {self.i}")
        self.i = m.end()
        return float(m.group(0))

    def flag(self):
        self._skip()
        if self.i < len(self.d) and self.d[self.i] in "01":
            self.i += 1
            return int(self.d[self.i - 1])
        raise ValueError(f"arc flag expected at {self.i}")


def path_polys(d):
    """SVG path data -> [(points, closed)]."""
    sc = _Scanner(d)
    out, cur = [], []
    x = y = sx = sy = 0.0
    lc = lq = None  # last control points for S/T
    cmd = None

    def flush(closed=False):
        nonlocal cur
        if len(cur) > 1:
            out.append((cur, closed))
        cur = []
    while not sc.done():
        if sc.at_command():
            cmd = sc.command()
            if cmd in "Zz":
                if cur:
                    cur.append((sx, sy))
                flush(True)
                x, y = sx, sy
                continue
        elif cmd is None or cmd in "Zz":
            raise ValueError("path data without a command")
        rel = cmd.islower()
        c = cmd.upper()
        ox, oy = (x, y) if rel else (0.0, 0.0)
        if c == "M":
            flush()
            x, y = ox + sc.number(), oy + sc.number()
            sx, sy = x, y
            cur = [(x, y)]
            cmd = "l" if rel else "L"  # more pairs after M are line-tos
            lc = lq = None
        elif c == "L":
            x, y = ox + sc.number(), oy + sc.number()
            cur.append((x, y))
            lc = lq = None
        elif c == "H":
            x = ox + sc.number()
            cur.append((x, y))
            lc = lq = None
        elif c == "V":
            y = oy + sc.number()
            cur.append((x, y))
            lc = lq = None
        elif c in "CS":
            if c == "C":
                p1 = (ox + sc.number(), oy + sc.number())
            else:
                p1 = (2 * x - lc[0], 2 * y - lc[1]) if lc else (x, y)
            p2 = (ox + sc.number(), oy + sc.number())
            p3 = (ox + sc.number(), oy + sc.number())
            if not cur:
                cur = [(x, y)]
            cur += _bez((x, y), p1, p2, p3)
            lc, lq = p2, None
            x, y = p3
        elif c in "QT":
            if c == "Q":
                q1 = (ox + sc.number(), oy + sc.number())
            else:
                q1 = (2 * x - lq[0], 2 * y - lq[1]) if lq else (x, y)
            p3 = (ox + sc.number(), oy + sc.number())
            if not cur:
                cur = [(x, y)]
            cur += _bez((x, y), (x + 2 / 3 * (q1[0] - x), y + 2 / 3 * (q1[1] - y)),
                        (p3[0] + 2 / 3 * (q1[0] - p3[0]), p3[1] + 2 / 3 * (q1[1] - p3[1])), p3)
            lq, lc = q1, None
            x, y = p3
        elif c == "A":
            rx, ry, phi = sc.number(), sc.number(), sc.number()
            large, sweep = sc.flag(), sc.flag()
            nx, ny = ox + sc.number(), oy + sc.number()
            if not cur:
                cur = [(x, y)]
            cur += _arc(x, y, rx, ry, phi, large, sweep, nx, ny)
            x, y = nx, ny
            lc = lq = None
        else:
            raise ValueError(f"unknown path command {cmd}")
    flush()
    return out


@lru_cache(maxsize=512)
def shapes(name):
    """[(points in 0..24 icon space, closed)] for one icon."""
    out = []
    for el in _data()["icons"].get(name, []):
        k = el[0]
        if k == "p":
            out += path_polys(el[1])
        elif k == "c":
            _, cx, cy, r = el
            out.append(([(cx + r * math.cos(a / 24 * 2 * math.pi), cy + r * math.sin(a / 24 * 2 * math.pi))
                         for a in range(25)], True))
        elif k == "e":
            _, cx, cy, rx, ry = el
            out.append(([(cx + rx * math.cos(a / 24 * 2 * math.pi), cy + ry * math.sin(a / 24 * 2 * math.pi))
                         for a in range(25)], True))
        elif k == "r":
            _, x, y, w, h, rx = el
            r = min(rx, w / 2, h / 2)
            if r:
                pts = []
                for cx, cy, a0 in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0), (x + r, y + h - r, 90),
                                   (x + r, y + r, 180)):
                    pts += [(cx + r * math.cos(math.radians(a0 + 90 * t / 6)), cy + r * math.sin(math.radians(a0 + 90 * t / 6)))
                            for t in range(7)]
                out.append((pts + [pts[0]], True))
            else:
                out.append(([(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)], True))
        elif k == "l":
            _, x1, y1, x2, y2 = el
            out.append(([(x1, y1), (x2, y2)], False))
        elif k in ("pl", "pg"):
            nums = [float(v) for v in re.findall(r"[-+]?(?:\d*\.\d+|\d+)", el[1])]
            pts = list(zip(nums[0::2], nums[1::2]))
            if k == "pg" and pts:
                pts.append(pts[0])
            out.append((pts, k == "pg"))
    return tuple((tuple(p), c) for p, c in out)


# ---------------------------------------------------------------- 3D: an icon as a sign standing in the scene
ACCENTS = ["#ef476f", "#118ab2", "#06a77d", "#f78c1f", "#7b5cd6", "#e63946", "#0096c7", "#2a9d8f"]
PLAQUE_R = 0.78          # radius of the round sign
POST_H = 0.62            # height of the post the sign stands on


def _simplify(pts, tol=0.18):
    """Douglas-Peucker in icon units: drops points that don't change the shape (fewer triangles)."""
    if len(pts) < 3:
        return list(pts)
    a, b = pts[0], pts[-1]
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy)
    best, far = -1.0, 0
    for i in range(1, len(pts) - 1):
        px, py = pts[i][0] - a[0], pts[i][1] - a[1]
        d = abs(px * dy - py * dx) / L if L > 1e-9 else math.hypot(px, py)
        if d > best:
            best, far = d, i
    if best <= tol:
        return [a, b]
    return _simplify(pts[:far + 1], tol)[:-1] + _simplify(pts[far:], tol)


@lru_cache(maxsize=256)
def _strokes(name, k, width, depth, z0):
    """The icon's lines as raised 3D strokes (boxes along each segment, round-ish joints), one Mesh."""
    import numpy as np
    from .engine import Mesh, box, cylinder
    seg_t = box(1.0, 1.0, 1.0, center_y=True)            # unit box centred on the origin
    joint_t = cylinder(width / 2, depth, seg=8).moved((0, 0, -depth / 2), (90, 0, 0))
    jv, jf = joint_t.v, joint_t.f
    sv, sf = seg_t.v, seg_t.f
    V, F, off = [], [], 0
    for pts, closed in shapes(name):
        P = [((x - 12) * k, (12 - y) * k) for x, y in _simplify(list(pts))]
        if len(P) < 2:
            continue
        for (x0, y0), (x1, y1) in zip(P[:-1], P[1:]):
            L = math.hypot(x1 - x0, y1 - y0)
            if L < 1e-5:
                continue
            d = np.array([(x1 - x0) / L, (y1 - y0) / L, 0], np.float32)
            n = np.array([-d[1], d[0], 0], np.float32)
            z = np.array([0, 0, 1], np.float32)
            c = np.array([(x0 + x1) / 2, (y0 + y1) / 2, z0], np.float32)
            v = c + np.outer(sv[:, 0], d * L) + np.outer(sv[:, 1], n * width) + np.outer(sv[:, 2], z * depth)
            V.append(v)
            F.append(sf + off)
            off += len(v)
        for x, y in (P if not closed else P[:-1]):
            V.append(jv + np.array([x, y, z0], np.float32))
            F.append(jf + off)
            off += len(jv)
    if not V:
        return None
    return Mesh(np.concatenate(V), np.concatenate(F), "#ffffff", shine=0.55)


def accent_for(name):
    return ACCENTS[sum(map(ord, name)) % len(ACCENTS)]


def icon_meshes(name, color=None):
    """A round sign on a short post with the icon raised on its face, standing on the floor and facing +z
    (about 2.2 tall, like the kit's other objects). [] if the icon is unknown."""
    from .engine import cylinder
    from . import engine
    if name not in _data()["icons"]:
        return []
    accent = color or accent_for(name)
    cy = POST_H + PLAQUE_R
    face = PLAQUE_R * 2 * 0.62                       # the icon fills ~62% of the sign
    k = face / 24.0
    strokes = _strokes(name, round(k, 5), round(2.15 * k, 5), 0.07, 0.06 + 0.035)
    out = []
    # the sign: a thick white disc with a coloured rim, facing the camera
    out.append(cylinder(PLAQUE_R, 0.12, seg=40, color="#fbfbf7", shine=0.25).moved((0, cy, -0.06), (90, 0, 0)))
    out.append(engine.torus(PLAQUE_R, 0.05, 40, 8, color=accent, shine=0.5).moved((0, cy, 0.0), (90, 0, 0)))
    if strokes is not None:  # bias: the CPU renderer always draws the strokes over the sign's face
        out.append(strokes.copy().paint(engine.mix(accent, "#000000", 0.08)).moved((0, cy, 0)).set(bias=0.25))
    # the post and its foot
    out.append(cylinder(0.05, POST_H + 0.1, seg=10, color="#9aa3ad", shine=0.4))
    out.append(cylinder(0.26, 0.06, seg=24, color=engine.hexc(engine.mix("#9aa3ad", "#000000", 0.15)), shine=0.3))
    return out
