"""Particle effects: confetti, sparks, smoke, rain, snow, explosions, dust, splashes, fireworks, bubbles, leaves,
sparkles and falling money. Every particle's path is a function of time, so any frame can be drawn on its own
(frames are rendered in parallel)."""
import math

import numpy as np

from .engine import Mesh, rgb

# small base shapes (unit size)
_OCTA_V = np.array([(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)], np.float32)
_OCTA_F = np.array([(0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5)], np.int32)
_QUAD_V = np.array([(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)], np.float32)
_QUAD_F = np.array([(0, 1, 2), (0, 2, 3)], np.int32)
_ICO = None


def _ico():
    global _ICO
    if _ICO is None:
        from .engine import ico_sphere
        m = ico_sphere(1.0, 1)
        _ICO = (m.v.astype(np.float32), m.f.astype(np.int32))
    return _ICO


def _rotz(a):
    c, s = np.cos(a), np.sin(a)
    R = np.zeros((len(a), 3, 3), np.float32)
    R[:, 0, 0], R[:, 0, 1], R[:, 1, 0], R[:, 1, 1], R[:, 2, 2] = c, -s, s, c, 1
    return R


def _roty(a):
    c, s = np.cos(a), np.sin(a)
    R = np.zeros((len(a), 3, 3), np.float32)
    R[:, 0, 0], R[:, 0, 2], R[:, 2, 0], R[:, 2, 2], R[:, 1, 1] = c, s, -s, c, 1
    return R


def instances(base_v, base_f, P, S, C, rot=None, stretch=None, **kw):
    """One mesh holding many copies of a small shape: positions P (N,3), sizes S (N,), colours C (N,3)."""
    n = len(P)
    if n == 0:
        return None
    V = base_v[None].repeat(n, 0) * S[:, None, None]
    if stretch is not None:
        V = V * stretch[None, None, :]
    if rot is not None:
        V = np.einsum("nij,nkj->nki", rot, V)
    V = V + P[:, None, :]
    F = base_f[None] + (np.arange(n) * len(base_v))[:, None, None]
    Cf = np.repeat(C, len(base_f), axis=0)
    return Mesh(V.reshape(-1, 3), F.reshape(-1, 3), Cf.astype(np.float32), **kw)


def _cycle(t, life, n, rng):
    """Each particle's age (0..1) in a looping stream, staggered so the stream is steady."""
    off = rng.uniform(0, life, n)
    age = ((t + off) % life) / life
    return age


PALETTE = ["#ef476f", "#ffd166", "#06d6a0", "#118ab2", "#f72585", "#ffb703", "#4361ee", "#ffffff"]


def effect(name, t, center=(0, 0, 0), start=0.0, seed=1, scale=1.0, dur=8.0):
    """[Mesh] for one effect at time t (seconds since the scene began). center: where it happens."""
    name = (name or "").lower().replace(" ", "_")
    lt = t - start
    if lt < 0:
        return []
    c = np.asarray(center, np.float32)
    rng = np.random.default_rng(seed)
    out = []
    if name == "confetti":
        n = 160
        vx, vz = rng.normal(0, 1.4, n) * scale, rng.normal(0, 1.4, n) * scale
        vy = rng.uniform(3.5, 6.5, n) * scale
        tt = np.minimum(lt, 6.0)
        drag = 1 - np.exp(-1.2 * tt)
        x = c[0] + vx * drag / 1.2
        z = c[2] + vz * drag / 1.2
        y = c[1] + vy * drag / 1.2 - 1.2 * tt * tt * 0.5 - 0.6 * tt
        y = np.maximum(y, 0.01)
        sway = 0.15 * np.sin(tt * 4 + rng.uniform(0, 6, n))
        P = np.stack([x + sway, y, z], 1)
        col = np.array([rgb(PALETTE[i % len(PALETTE)]) for i in rng.integers(0, len(PALETTE), n)])
        R = np.einsum("nij,njk->nik", _rotz(tt * rng.uniform(4, 9, n)), _roty(rng.uniform(0, 6, n) + tt * 3))
        out.append(instances(_QUAD_V, _QUAD_F, P, np.full(n, 0.06 * scale, np.float32), col, R,
                             np.array([1.0, 0.55, 1.0], np.float32), double=True, shadow=False, shine=0.5))
    elif name in ("sparks", "sparkle", "sparkles", "stars_twinkle"):
        n = 70 if name == "sparks" else 40
        if name == "sparks":
            age = _cycle(lt, 1.1, n, rng)
            dirs = rng.normal(size=(n, 3))
            dirs[:, 1] = np.abs(dirs[:, 1]) + 0.6
            dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
            sp = rng.uniform(2, 4.5, n) * scale
            tt = age * 1.1
            P = c + dirs * (sp * tt)[:, None] - np.array([0, 4.9, 0], np.float32) * (tt ** 2)[:, None]
            S = 0.05 * (1 - age) * scale + 0.005
            col = np.array([rgb("#ffd166") * (1 - a) + rgb("#ff6b00") * a for a in age])
        else:
            P = c + rng.normal(0, 0.8, (n, 3)) * scale
            P[:, 1] = np.abs(P[:, 1]) + c[1] * 0.5
            tw = 0.5 + 0.5 * np.sin(lt * rng.uniform(3, 7, n) + rng.uniform(0, 6, n))
            S = (0.02 + 0.06 * tw) * scale
            col = np.tile(rgb("#fff3b0"), (n, 1))
        out.append(instances(_OCTA_V, _OCTA_F, P.astype(np.float32), S.astype(np.float32), col, emissive=True,
                             shadow=False, stretch=np.array([0.6, 1.4, 0.6], np.float32)))
    elif name in ("smoke", "steam", "dust", "fog"):
        n = 26 if name != "dust" else 30
        life = 3.5 if name != "dust" else 2.2
        age = _cycle(lt, life, n, rng)
        base = {"smoke": "#9aa5b8", "steam": "#ffffff", "dust": "#cdbfa8", "fog": "#e9ecef"}[name]
        spread = rng.normal(0, 0.25, (n, 3)) * scale
        if name == "dust":
            dirs = rng.normal(size=(n, 3))
            dirs[:, 1] = 0
            dirs /= np.linalg.norm(dirs, axis=1, keepdims=True) + 1e-6
            P = c + dirs * (age * 2.2 * scale)[:, None] + np.array([0, 0.15, 0]) + spread * 0.3
            P[:, 1] = 0.15 + age * 0.4
        else:
            P = c + spread + np.stack([0.4 * age * np.sin(age * 3 + rng.uniform(0, 6, n)),
                                       age * 2.8 * scale, 0.3 * age * np.cos(age * 2)], 1)
        S = (0.1 + 0.38 * age) * scale * (0.75 if name == "dust" else 1.0)
        v, f = _ico()
        for lo, hi, alpha in ((0.0, 0.35, 0.42), (0.35, 0.7, 0.25), (0.7, 1.01, 0.1)):
            m = (age >= lo) & (age < hi)
            if m.any():
                col = np.tile(rgb(base), (int(m.sum()), 1))
                out.append(instances(v, f, P[m].astype(np.float32), S[m].astype(np.float32), col, alpha=alpha,
                                     shadow=False, shine=0.0))
    elif name in ("rain", "snow", "leaves", "money", "petals"):
        n = {"rain": 140, "snow": 120, "leaves": 40, "money": 30, "petals": 50}[name]
        life = {"rain": 0.7, "snow": 5.0, "leaves": 5.5, "money": 4.0, "petals": 5.0}[name]
        age = _cycle(lt, life, n, rng)
        area = 5.0 * scale
        x0, z0 = rng.uniform(-area, area, n), rng.uniform(-area * 0.6, area * 0.4, n)
        top = 6.0
        y = top * (1 - age)
        sway = 0 if name == "rain" else 0.35 * np.sin(age * life * 2 + rng.uniform(0, 6, n))
        P = np.stack([c[0] + x0 + sway, y, c[2] + z0], 1).astype(np.float32)
        if name == "rain":
            col = np.tile(rgb("#90e0ef"), (n, 1))
            out.append(instances(_OCTA_V, _OCTA_F, P, np.full(n, 0.03, np.float32), col, alpha=0.7, shadow=False,
                                 stretch=np.array([0.4, 5.0, 0.4], np.float32)))
        elif name == "snow":
            out.append(instances(_OCTA_V, _OCTA_F, P, np.full(n, 0.035, np.float32), np.tile(rgb("#ffffff"), (n, 1)),
                                 emissive=True, shadow=False))
        else:
            cols = {"leaves": ["#e76f51", "#f4a261", "#e9c46a", "#2a9d8f"], "money": ["#52b788", "#74c69d"],
                    "petals": ["#ffafcc", "#ffc8dd", "#ffffff"]}[name]
            col = np.array([rgb(cols[i % len(cols)]) for i in range(n)])
            R = np.einsum("nij,njk->nik", _rotz(age * life * rng.uniform(1, 3, n)), _roty(rng.uniform(0, 6, n) +
                                                                                       age * 4))
            st = np.array([1.6, 0.8, 1], np.float32) if name == "money" else np.array([1, 0.6, 1], np.float32)
            out.append(instances(_QUAD_V, _QUAD_F, P, np.full(n, 0.1 if name == "money" else 0.07, np.float32), col,
                                 R, st, double=True, shadow=False))
    elif name in ("explosion", "boom"):
        k = min(1.0, lt / 1.4)
        if lt < 2.5:
            from .engine import ico_sphere
            fire_r = (0.3 + 1.6 * math.sqrt(min(1.0, lt / 0.6))) * scale
            a = max(0.0, 1 - lt / 1.0)
            if a > 0.02:
                out.append(ico_sphere(fire_r, 2, "#ffb703", emissive=True, alpha=min(0.95, a + 0.2), shadow=False)
                           .moved(tuple(c + np.array([0, fire_r * 0.6, 0]))))
                out.append(ico_sphere(fire_r * 0.6, 2, "#fff3b0", emissive=True, alpha=a, shadow=False)
                           .moved(tuple(c + np.array([0, fire_r * 0.6, 0]))))
            n = 50
            dirs = rng.normal(size=(n, 3))
            dirs[:, 1] = np.abs(dirs[:, 1]) + 0.3
            dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
            sp = rng.uniform(3, 7, n) * scale
            tt = min(lt, 2.5)
            P = c + dirs * (sp * (1 - math.exp(-1.5 * tt)) / 1.5)[:, None] - np.array([0, 2.5, 0]) * tt * tt
            P[:, 1] = np.maximum(P[:, 1], 0.05)
            col = np.tile(rgb("#495057"), (n, 1))
            out.append(instances(_OCTA_V, _OCTA_F, P.astype(np.float32), rng.uniform(0.05, 0.14, n).astype(
                np.float32) * scale, col))
        out += effect("smoke", t, c + np.array([0, 0.5, 0]), start + 0.3, seed + 7, scale * 1.4)
        del k
    elif name == "fireworks":
        for b in range(4):
            bt = (lt - b * 0.7) % 2.8
            if bt < 0 or lt < b * 0.7:
                continue
            brng = np.random.default_rng(seed * 31 + b + int((lt - b * 0.7) // 2.8) * 97)
            bc = c + np.array([brng.uniform(-3, 3), 3.5 + brng.uniform(0, 1.5), brng.uniform(-2, 0)]) * scale
            n = 60
            dirs = brng.normal(size=(n, 3))
            dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
            r = 1.8 * (1 - math.exp(-2.5 * bt)) * scale
            P = bc + dirs * r - np.array([0, 0.6, 0]) * bt * bt
            fade = max(0.0, 1 - bt / 2.2)
            colr = rgb(PALETTE[b % len(PALETTE)])
            if fade > 0.02:
                out.append(instances(_OCTA_V, _OCTA_F, P.astype(np.float32), np.full(n, 0.05 * fade + 0.01,
                                                                                       np.float32) * scale,
                                     np.tile(colr, (n, 1)), emissive=True, shadow=False))
    elif name in ("bubbles", "splash"):
        if name == "bubbles":
            n = 30
            age = _cycle(lt, 3.0, n, rng)
            P = c + np.stack([rng.normal(0, 0.5, n) * scale + 0.1 * np.sin(age * 9),
                              age * 4.0 * scale, rng.normal(0, 0.4, n) * scale], 1)
            v, f = _ico()
            out.append(instances(v, f, P.astype(np.float32), rng.uniform(0.04, 0.12, n).astype(np.float32),
                                 np.tile(rgb("#caf0f8"), (n, 1)), alpha=0.5, shadow=False, shine=1.0))
        else:
            n = 60
            age = _cycle(lt, 1.2, n, rng)
            dirs = rng.normal(size=(n, 3))
            dirs[:, 1] = np.abs(dirs[:, 1]) * 2 + 1
            dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
            tt = age * 1.2
            P = c + dirs * (3.2 * tt * scale)[:, None] - np.array([0, 4.9, 0]) * (tt ** 2)[:, None]
            keep = P[:, 1] > 0
            out.append(instances(_OCTA_V, _OCTA_F, P[keep].astype(np.float32), np.full(int(keep.sum()), 0.05,
                                                                                         np.float32),
                                 np.tile(rgb("#48cae4"), (int(keep.sum()), 1)), alpha=0.8, shadow=False, shine=1.0))
    elif name in ("hearts",):
        n = 14
        age = _cycle(lt, 2.5, n, rng)
        P = c + np.stack([rng.normal(0, 0.5, n), age * 2.5 + 0.5, rng.normal(0, 0.3, n)], 1)
        out.append(instances(_OCTA_V, _OCTA_F, P.astype(np.float32), (0.12 * (1 - age) + 0.03).astype(np.float32),
                             np.tile(rgb("#ef476f"), (n, 1)), emissive=True, shadow=False))
    return [m for m in out if m is not None]


EFFECTS = {
    "confetti": "a burst of colourful confetti (celebration, big numbers, wins)",
    "sparks": "a fountain of sparks (electricity, welding, energy)",
    "sparkle": "twinkling sparkles (magic, value, discovery)",
    "smoke": "rising smoke", "steam": "white steam", "dust": "a dust cloud on the ground (impact, launch)",
    "rain": "falling rain", "snow": "falling snow", "leaves": "falling autumn leaves",
    "money": "falling banknotes (profit, wealth)", "petals": "drifting flower petals",
    "explosion": "an explosion with fireball, debris and smoke", "fireworks": "fireworks in the sky",
    "bubbles": "rising bubbles", "splash": "a water splash", "hearts": "floating hearts",
}
ALIASES = {"celebration": "confetti", "celebrate": "confetti", "party": "confetti", "spark": "sparks",
           "electric": "sparks", "magic": "sparkle", "glitter": "sparkle", "cloud": "smoke", "fire_smoke": "smoke",
           "boom": "explosion", "blast": "explosion", "bomb": "explosion", "impact": "dust", "storm": "rain",
           "winter": "snow", "autumn": "leaves", "fall": "leaves", "cash": "money", "water": "splash",
           "love": "hearts", "firework": "fireworks"}


def resolve(name):
    n = (name or "").strip().lower().replace(" ", "_")
    if n in EFFECTS:
        return n
    return ALIASES.get(n)
