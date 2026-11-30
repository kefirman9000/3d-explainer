"""Ball-and-stick molecules (positions in ångström-ish units, scaled)."""
import math

import numpy as np

from .engine import ico_sphere, tube

ATOM = {"H": ("#f1faee", 0.22), "C": ("#343a40", 0.34), "O": ("#e63946", 0.32), "N": ("#4361ee", 0.32),
        "S": ("#ffd166", 0.38), "Cl": ("#06d6a0", 0.36), "Na": ("#9b5de5", 0.4), "P": ("#fb8500", 0.36)}

_T = 109.47
MOLS = {
    "H2O": [("O", (0, 0, 0)), ("H", (0.76, -0.59, 0)), ("H", (-0.76, -0.59, 0))],
    "CO2": [("C", (0, 0, 0)), ("O", (1.16, 0, 0)), ("O", (-1.16, 0, 0))],
    "O2": [("O", (0.6, 0, 0)), ("O", (-0.6, 0, 0))],
    "N2": [("N", (0.55, 0, 0)), ("N", (-0.55, 0, 0))],
    "H2": [("H", (0.37, 0, 0)), ("H", (-0.37, 0, 0))],
    "CH4": [("C", (0, 0, 0)), ("H", (0.63, 0.63, 0.63)), ("H", (-0.63, -0.63, 0.63)), ("H", (-0.63, 0.63, -0.63)),
            ("H", (0.63, -0.63, -0.63))],
    "NH3": [("N", (0, 0.12, 0)), ("H", (0.94, -0.27, 0)), ("H", (-0.47, -0.27, 0.81)), ("H", (-0.47, -0.27, -0.81))],
    "NaCl": [("Na", (0.0, 0, 0)), ("Cl", (1.2, 0, 0))],
    "C2H5OH": [("C", (-0.8, 0, 0)), ("C", (0.6, 0.3, 0)), ("O", (1.5, -0.7, 0)), ("H", (2.3, -0.3, 0)),
               ("H", (-1.3, 0.9, 0.3)), ("H", (-1.2, -0.5, 0.8)), ("H", (-1.1, -0.5, -0.8)), ("H", (0.8, 0.9, 0.9)),
               ("H", (0.8, 0.9, -0.9))],
}
MOLS["ethanol"] = MOLS["C2H5OH"]
MOLS["water"] = MOLS["H2O"]
MOLS["carbon dioxide"] = MOLS["CO2"]
MOLS["methane"] = MOLS["CH4"]
MOLS["oxygen"] = MOLS["O2"]
MOLS["ammonia"] = MOLS["NH3"]
MOLS["salt"] = MOLS["NaCl"]
# benzene ring
_bz = []
for i in range(6):
    a = math.pi / 3 * i
    _bz.append(("C", (1.4 * math.cos(a), 1.4 * math.sin(a), 0)))
for i in range(6):
    a = math.pi / 3 * i
    _bz.append(("H", (2.45 * math.cos(a), 2.45 * math.sin(a), 0)))
MOLS["C6H6"] = MOLS["benzene"] = _bz
# glucose-ish ring (stylized)
MOLS["glucose"] = [("C", (1.2 * math.cos(a), 0.3 * (i % 2), 1.2 * math.sin(a))) for i, a in
                   enumerate(np.linspace(0, 2 * math.pi, 6, endpoint=False))] + [
    ("O", (2.1, 0.4, 0)), ("O", (-2.1, 0.4, 0)), ("O", (0, 0.8, 2.1)), ("H", (2.6, 0.9, 0)), ("H", (-2.6, 0.9, 0))]


def find(name):
    n = (name or "").strip()
    for k in (n, n.upper(), n.lower()):
        if k in MOLS:
            return MOLS[k]
    return MOLS["H2O"]


def molecule_meshes(name="H2O", t=0.0, scale=0.75):
    atoms = find(name)
    P = np.array([p for _, p in atoms], np.float32) * scale
    P -= P.mean(axis=0)
    out = []
    for i in range(len(atoms)):
        for j in range(i + 1, len(atoms)):
            d = np.linalg.norm(P[i] - P[j])
            limit = 1.25 * scale if "H" in (atoms[i][0], atoms[j][0]) else 1.75 * scale
            if d < limit:
                out.append(tube([P[i], P[j]], 0.07, 8, "#ced4da"))
    for (el, _), p in zip(atoms, P):
        col, r = ATOM.get(el, ("#adb5bd", 0.3))
        out.append(ico_sphere(r * 1.15, 2, col, shine=0.8).moved(tuple(p)))
    return [m.moved((0, 0, 0), (t * 8, t * 25, 0)) for m in out]


def atoms_of(name, scale=0.75):
    atoms = find(name)
    P = np.array([p for _, p in atoms], np.float32) * scale
    P -= P.mean(axis=0)
    return [(el, p) for (el, _), p in zip(atoms, P)]
