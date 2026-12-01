"""Scenes: turn a slide's "scene" description into moving 3D pictures.

A scene spec (written by the AI writer, editable in the app) looks like:

  {"type": "world", "env": "moon", "camera": "orbit",
   "objects": [{"model": "lander", "where": "center"},
               {"model": "astronaut", "where": "left", "action": "walk", "label": "Neil Armstrong"},
               {"model": "flag", "where": "right"}]}

Other types: globe, bar_chart, pie_chart, timeline, layers, pyramid, process, crowd, solar_system, molecule,
compare, big_number, title. See TYPES below for their fields.
"""
import copy
import math
import random
import re

import numpy as np

from . import envs, models as MD
from .engine import (Camera, Look, merge, box, rounded_box, cylinder, disc, extrude, ico_sphere, uv_sphere, tube, cone,
                     lathe, rgb, mix, ease, ease_out, ease_back, ease_travel, rot_matrix)
from .earth import earth_mesh, find_place, point_on_globe

PALETTE = MD.PALETTE
_STOP = set("the and for are was its his her one two new old but not you all any can had has him how may now our out "
            "own say she too use who why yes yet get got let put see set way day big top end try ask this that with "
            "from were they their there which what when where would could should about into than then them these "
            "those have been also more most other such only over very some many much just like".split())

WHERE = {
    "center": (0, 0, 0), "middle": (0, 0, 0), "left": (-2.4, 0, 0), "right": (2.4, 0, 0), "front": (0, 0, 1.6),
    "back": (0, 0, -2.6), "front_left": (-1.6, 0, 1.4), "front_right": (1.6, 0, 1.4), "back_left": (-2.6, 0, -2.2),
    "back_right": (2.6, 0, -2.2), "far_left": (-5.5, 0, -6), "far_right": (5.5, 0, -6), "far": (0, 0, -8),
    "sky": (0, 4.2, -6), "sky_left": (-4, 4.5, -8), "sky_right": (4, 4.5, -8), "above": (0, 2.6, 0),
}
AUTO_SLOTS = ["center", "left", "right", "back_left", "back_right", "front_left", "front_right", "back", "far_left",
              "far_right"]
ACTIONS = ["none", "spin", "bob", "pulse", "drive", "walk", "run", "fly", "launch", "orbit", "fall", "grow", "shake",
           "turn", "explode", "walk_to", "point_at", "talk", "look_at", "wave"]
TARGETED = ("walk_to", "point_at", "talk", "look_at", "wave")
# models that face +x natively (vehicles, animals) vs +z (people, signs)
SIDEWAYS = {"car", "truck", "bus", "train", "police_car", "bicycle", "dog", "cat", "cow", "horse", "bird", "fish",
            "whale", "dinosaur", "elephant", "helicopter", "ship"}
FLYERS = {"plane", "bird", "helicopter", "comet", "satellite", "rocket"}
CAMERAS = ["orbit", "push", "rise", "pan", "still", "fly", "low", "top", "pull"]

# how things arrive: heavy things drop in and bounce, buildings and plants grow out of the floor, flat things
# (signs, screens, icons) flip round, people and animals hop in, flying things swoop in, the rest pop
ENTRANCES = {
    "drop": {"car", "truck", "bus", "train", "police_car", "rock", "cube", "coins", "coin", "money", "money_bag",
             "barrel", "dice", "chess", "battery", "magnet", "crystal", "trophy", "anchor", "bottle", "book",
             "bench", "desk", "computer", "server", "chip", "robot", "lander", "tent", "solar_panel", "key", "lock",
             "bitcoin", "pill", "tooth", "hourglass", "clock", "telescope", "microscope", "flask", "bicycle"},
    "rise": {"house", "building", "skyscraper", "factory", "castle", "temple", "pyramid", "pyramids", "lighthouse",
             "bridge", "school", "hospital", "tree", "pine", "palm", "cactus", "mountain", "volcano", "iron_tower",
             "church", "barn", "windmill", "wind_turbine", "streetlamp", "traffic_light", "flower", "bush", "grass",
             "fence", "crater", "island"},
    "flip": {"signpost", "flag", "tv", "whiteboard", "laptop", "phone", "checkmark", "cross", "warning",
             "question", "exclamation", "shield", "target", "heart", "star", "text", "arrow", "arrow_up",
             "arrow_down", "bar_chart", "pie_chart"},
    "hop": {"dog", "cat", "cow", "horse", "penguin", "elephant", "dinosaur", "crowd", "people", "person"},
    "swoop": {"plane", "bird", "helicopter", "comet", "satellite", "cloud", "rain", "lightning", "snowflake"},
}
ENTRANCE_TIME = {"pop": 0.45, "drop": 0.75, "rise": 0.65, "flip": 0.6, "hop": 0.55, "swoop": 0.85,
                 "drive_in": 0.9, "float_in": 0.8}

# How a thing behaves, from the words in its name: works for the built-in kit AND for models from downloaded
# packs ("Car Kit/sedan-sports.glb", "Nature/tree_pine_tall.gltf"...). (words, entrance, idle motion)
BEHAVIORS = [
    ("car truck bus van taxi police ambulance tractor jeep suv sedan firetruck kart racer motorcycle scooter "
     "tank vehicle train tram forklift bulldozer excavator", "drive_in", "engine"),
    ("boat ship ferry yacht canoe raft submarine sailboat galleon", "float_in", "float"),
    ("plane airplane aeroplane jet helicopter drone ufo balloon spaceship spacecraft satellite rocket comet",
     "swoop", "hover"),
    ("bird eagle owl parrot butterfly bee", "swoop", "hover"),
    ("house building tower skyscraper shop store office castle church temple wall fence bridge factory barn "
     "hut cabin windmill lighthouse rock stone boulder cliff mountain volcano", "rise", "still"),
    ("tree pine palm bush shrub plant flower grass crop corn wheat fern cactus mushroom reed sapling",
     "rise", "sway"),
    ("coin coins gem gems diamond crystal trophy star heart key chest treasure gold potion medal ring crown "
     "bitcoin money cash", "drop", "showcase"),
    ("character man woman person human people zombie skeleton knight robot farmer soldier wizard viking "
     "pirate ninja adventurer", "hop", "breathe"),
    ("dog cat cow horse pig sheep chicken duck fox deer bear wolf rabbit penguin elephant dinosaur lion tiger "
     "monkey giraffe frog turtle animal", "hop", "breathe"),
    ("sign signpost board billboard screen tv monitor flag banner poster whiteboard laptop phone", "flip",
     "turn"),
    ("chair table desk sofa couch bed lamp barrel crate box bench cabinet shelf fridge stove sink toilet "
     "food apple banana burger pizza cake bread cheese bottle cup mug plate bowl tool hammer axe sword shield "
     "book clock", "drop", "turn"),
]


def model_words(model):
    """The words of a model's name (and, for your packs, its folder names)."""
    m = str(model or "")
    if m.startswith("icon:"):
        m = m[5:]
    elif m.startswith("lib:"):
        m = m[4:].rsplit(".", 1)[0]
    return set(re.findall(r"[a-z]+", re.sub(r"([a-z])([A-Z])", r"\1 \2", m).lower()))


def behavior_for(model, pos=(0, 0, 0)):
    """(entrance, idle motion) for a model."""
    m = str(model or "")
    if m.startswith("icon:"):
        return "flip", "turn"
    if m in MD.PEOPLE_STYLE:
        return "hop", "breathe"
    words = model_words(m)
    # the file's own name decides first ("tree_house" in a City pack is a house), then its folders
    name_words = set(re.findall(r"[a-z]+", m.rsplit("/", 1)[-1].lower())) if m.startswith("lib:") else words
    for pool in (name_words, words):
        for ws, ent, idle in BEHAVIORS:
            if pool & set(ws.split()):
                if float(pos[1]) > 1.6 and ent not in ("swoop",):
                    return "swoop", idle
                return ent, idle
    if float(pos[1]) > 1.6:
        return "swoop", "hover"
    for k, names in ENTRANCES.items():
        if m in names:
            return k, "turn"
    return "pop", "turn"


def entrance_for(model, pos=(0, 0, 0)):
    return behavior_for(model, pos)[0]


GLIDE = 1.1  # seconds a camera glide between two shots takes

# time of day and weather: sky, light and a colour grade (gain r g b, saturation)
TIMES = {
    "dawn": dict(bg_top="#9bb7e8", bg_bottom="#ffd6e0", light=(-0.85, 0.45, 0.35), ambient=0.46,
                 grade=(1.03, 0.95, 0.97), sat=0.95),
    "sunset": dict(bg_top="#e8735a", bg_bottom="#ffd39b", light=(0.85, 0.32, 0.45), ambient=0.44,
                   grade=(1.1, 0.9, 0.74), sat=1.05),
    "night": dict(bg_top="#060a1c", bg_bottom="#1b2748", light=(0.35, 0.85, 0.4), ambient=0.5, stars=True,
                  grade=(0.6, 0.68, 0.95), sat=0.75),
}
WEATHER = {
    "rain": dict(effect="rain", fog=0.65, grade=(0.86, 0.9, 0.96), sat=0.7, sky=0.78),
    "snow": dict(effect="snow", fog=0.5, grade=(0.98, 1.0, 1.06), sat=0.85, sky=1.0),
    "fog": dict(fog=0.95, grade=(0.96, 0.97, 1.0), sat=0.65, sky=0.95),
}


def _blend_cameras(a, b, k):
    """In between two orbit-style cameras: target, distance and angles blend (the camera swings round, it
    doesn't cut through things)."""
    da, db = a.eye - a.target, b.eye - b.target
    ra, rb = float(np.linalg.norm(da)), float(np.linalg.norm(db))
    aza, azb = math.degrees(math.atan2(da[0], da[2])), math.degrees(math.atan2(db[0], db[2]))
    ela, elb = math.degrees(math.asin(np.clip(da[1] / ra, -1, 1))), math.degrees(math.asin(np.clip(db[1] / rb, -1, 1)))
    daz = (azb - aza + 180) % 360 - 180
    tg = a.target + (b.target - a.target) * k
    return Camera.orbit(tg, ra + (rb - ra) * k, aza + daz * k, ela + (elb - ela) * k, a.fov + (b.fov - a.fov) * k)


def _drop(k, height=2.6):
    """(height above the floor, squash 0-1) for something falling, landing and bouncing once."""
    if k < 0.45:
        return height * (1 - (k / 0.45) ** 2), 0.0
    u = k - 0.45
    hop = 0.16 * height * max(0.0, math.sin(math.pi * u / 0.3)) if u < 0.3 else 0.0
    return hop, math.sin(u * 22) * math.exp(-u * 9)

TYPES = {
    "world": "env + objects placed by 'where' (any mix of the 150+ models)",
    "globe": "Earth: places [country/state/city names] get highlighted and pinned; the globe turns to them",
    "bar_chart": "bars [{label, value}] + unit; 3D bars grow",
    "pie_chart": "slices [{label, value}]; 3D pie, slices pop out",
    "timeline": "events [{year, label, model?}]; camera travels along a path",
    "layers": "layers [labels top to bottom]; shape 'slab' or 'sphere' (cutaway like Earth's layers)",
    "pyramid": "levels [labels top to bottom]; stacked tiers",
    "process": "steps [{label, model?}]; pedestals joined by arrows, lit one by one",
    "crowd": "total (<=60), highlight (how many stand out), label; e.g. '1 in 4 people'",
    "solar_system": "planets orbiting the Sun (focus: planet name to fly toward)",
    "molecule": "formula like H2O, CO2, CH4, NH3, O2, NaCl, C6H6, glucose; atoms labelled",
    "compare": "items [{model, label, size}] side by side on pedestals (sizes 0.2-3 show scale)",
    "big_number": "number (text like '93%' or '$4.5 billion'), label, model (shown behind)",
    "title": "a title card: text, models floating around",
}


def _num(v, default=0.0):
    try:
        if isinstance(v, str):
            v = v.replace(",", "").replace("%", "").replace("$", "").strip()
            mult = 1
            for k, m in (("trillion", 1e12), ("billion", 1e9), ("million", 1e6), ("thousand", 1e3), ("k", 1e3)):
                if v.lower().endswith(k):
                    v, mult = v[: -len(k)].strip(), m
                    break
            return float(v) * mult
        return float(v)
    except (TypeError, ValueError):
        return default


def fmt_value(v, unit=""):
    unit = unit or ""
    if abs(v) >= 1e9:
        s = f"{v / 1e9:.1f}".rstrip("0").rstrip(".") + "B"
    elif abs(v) >= 1e6:
        s = f"{v / 1e6:.1f}".rstrip("0").rstrip(".") + "M"
    elif abs(v) >= 1e4:
        s = f"{v / 1e3:.0f}k"
    elif abs(v - round(v)) < 1e-6:
        s = f"{int(round(v)):,}"
    else:
        s = f"{v:.1f}"
    if unit in ("$", "€", "£", "¥"):
        return unit + s
    if unit == "%":
        return s + "%"
    return f"{s} {unit}".strip()


def _counted(v, k):
    """v scaled by k, rounded like v (whole numbers stay whole while counting)."""
    x = v * k
    return round(x) if abs(v - round(v)) < 1e-9 else round(x, 1)


class Obj:
    def __init__(self, model, pos=(0, 0, 0), rot=0.0, scale=1.0, action="none", appear=0.0, label="", color=None,
                 shadow=True, focus=True, meshes_fn=None, pop=True):
        self.model, self.pos, self.rot, self.scale = model, np.array(pos, np.float32), rot, scale
        self.action, self.appear, self.label, self.color = action or "none", appear, label or "", color
        self.shadow, self.focus, self.meshes_fn, self.pop = shadow, focus, meshes_fn, pop
        self.target = None      # another Obj (walk_to, point_at, talk, look_at)
        self.act_at = None      # when a timed action starts (launch, explode, drive...)
        self.pose = None        # people: pose for this frame (set by the scene)
        self.group = None       # objects in one group move together when the layout is tidied
        self.radius = 0.5       # footprint on the floor (set by the layout)
        self._static = None
        self._checked = False
        self.entrance, self.idle = behavior_for(model, pos)
        self.phase = (sum(map(ord, str(model))) % 628) / 100.0 + float(pos[0])   # idle motion out of step
        self.side = -1.0 if float(pos[0]) > 0 else 1.0                          # swoop in from the outside

    def base_meshes(self, t):
        if self.meshes_fn:
            return self.meshes_fn(t)
        if self.model in MD.PEOPLE_STYLE:
            return MD.person(self.model, t, self.color, self.pose)
        if not self._checked:
            a = MD.build(self.model, 0.0, self.color)
            b = MD.build(self.model, 0.77, self.color)
            same = len(a) == len(b) and all(x.v.shape == y.v.shape and np.allclose(x.v, y.v) and
                                            np.allclose(x.c, y.c) for x, y in zip(a, b))
            self._static = a if same else None
            self._checked = True
        if self._static is not None:
            return self._static
        return MD.build(self.model, t, self.color)


def _rng(spec):
    return random.Random(hash(str(spec.get("_seed", "")) + str(spec)) & 0xffffffff)


class Scene:
    def __init__(self, spec, dur=8.0, aspect=16 / 9, seed=0):
        self.spec = copy.deepcopy(spec or {})
        self.dur = max(1.0, float(dur))
        self.aspect = aspect
        self.seed = seed
        self.kind = (self.spec.get("type") or "world").lower().replace(" ", "_")
        if self.kind not in TYPES and self.kind != "screen":
            self.kind = "world"
        self.objs = []
        self.env_name = envs.resolve(self.spec.get("env") or "")
        self.look = None
        self.env_meshes = []
        self.extra_labels = []      # (fn(t) -> (pos, text, alpha))
        self.big_text = None        # (text, sub) for big_number / title overlays
        self.target, self.dist, self.base_elev, self.base_azim = np.array([0, 1, 0], np.float32), 7.0, 14.0, -12.0
        self.base_azim += float(_num(self.spec.get("_azim", 0.0), 0.0))   # variety: another viewing angle
        self.fixed_target = False
        self.cam_mode = (self.spec.get("camera") or "").lower()
        self.dyn = []               # callables (t) -> [Mesh] for type-specific moving parts
        raw = [c for c in (self.spec.get("_cues") or []) if isinstance(c, (list, tuple)) and len(c) >= 2]
        self.cues = [(float(c[0]), str(c[1])) for c in raw if c[1]]
        self.sentence_ends = [float(c[0]) for c in raw if len(c) > 2 and c[2]]
        self.effects = []           # (name, anchor fn(t) -> (x, y, z), start, seed, scale)
        self.dof = None             # (focus distance, strength) on close-ups, set by camera()
        self.screen = None          # a 2D slide shown on a screen in the 3D world: {"corners", "fn"(t)}
        self.speaker = None         # the person who gestures while the narrator speaks
        self.loud = []
        getattr(self, "_build_" + self.kind)()
        if not self.look:
            self._set_env(self.env_name)
        self.photo = None
        ph = self.spec.get("_photo")
        if isinstance(ph, dict) and ph.get("path") and self.kind in ("world", "compare", "title"):
            self._add_photo(ph)
        if self.spec.get("_kinetic") and self.kind in ("world", "compare"):
            self._add_kinetic(self.spec["_kinetic"])
        if self.kind in ("world", "compare", "title", "big_number") and getattr(self, "_raw_env", None):
            for o in self.objs:
                if not getattr(o, "radius", None) or o.radius == 0.5:
                    o.radius = self._footprint(o)
            self.env_meshes = self._group(self._clear_scenery(self._raw_env))
        if self.cam_mode not in CAMERAS and self.kind != "screen":
            self.cam_mode = random.Random(seed * 7 + len(str(spec))).choice(["orbit", "push", "rise", "pan", "orbit"])
        if not self.fixed_target:
            self._frame_focus()
        self._setup_effects()
        self.grade = None
        self._apply_mood()
        self.loud = list(self.spec.get("_loud") or [])
        self.speaker = self._pick_speaker() if self.loud else None
        self.shots = self._plan_shots() if self.spec.get("_cuts", True) else []

    # ------------------------------------------------------------ narration cues
    def cue(self, *terms, default=None):
        """When the narrator first says one of these words or names (seconds), else default."""
        if not self.cues:
            return default
        words = []
        for t in terms:
            for w in re.findall(r"[\w'-]+", str(t or "").lower()):
                if len(w) >= 3 and w not in _STOP:
                    words.append(w)
        if not words:
            return default
        best = None
        for at, w in self.cues:
            for q in words:
                if w == q or (len(q) >= 4 and (w.startswith(q[:max(4, len(q) - 2)]) or q.startswith(w)) and
                              len(w) >= 4):
                    if best is None or at < best:
                        best = at
                    break
        return default if best is None else max(0.1, best - 0.3)

    # ------------------------------------------------------------ helpers
    def _set_env(self, name):
        self.env_name = envs.resolve(name)
        self.look, meshes = envs.build(self.env_name, self.seed + 1, 0.0)
        self._raw_env = meshes
        self.env_meshes = self._group(meshes)
        self.env_animated = self.env_name in envs.ANIMATED
        self._env_cache = (None, None)

    @staticmethod
    def _group(meshes):
        groups = {}
        for m in meshes:
            k = (m.emissive, m.double, round(m.alpha, 2), round(m.shine, 2), m.shadow, m.order, m.bias)
            groups.setdefault(k, []).append(m)
        return [merge(g) for g in groups.values()]

    ENV_HZ = 12  # animated places are built 12 times a second and blended in between (smooth at any fps)

    def _env_key(self, q):
        cache = self.__dict__.setdefault("_env_keys", {})
        if q not in cache:
            if len(cache) > 4:
                for k in sorted(cache, key=lambda x: abs(x - q))[3:]:
                    del cache[k]
            _, meshes = envs.build(self.env_name, self.seed + 1, q)
            cache[q] = self._group(self._clear_scenery(meshes))
        return cache[q]

    def _env_at(self, t):
        if not self.env_animated:
            return self.env_meshes
        step = 1.0 / self.ENV_HZ
        i = math.floor(max(0.0, t) / step + 1e-6)
        q0, q1 = round(i * step, 6), round((i + 1) * step, 6)
        a = (max(0.0, t) - q0) / step
        g0 = self._env_key(q0)
        if a < 1e-3:
            return g0
        g1 = self._env_key(q1)
        if len(g0) != len(g1) or any(m0.v.shape != m1.v.shape or m0.f.shape != m1.f.shape for m0, m1 in zip(g0, g1)):
            return g0 if a < 0.5 else g1
        out = []
        for m0, m1 in zip(g0, g1):
            m = copy.copy(m0)
            m.v = m0.v + (m1.v - m0.v) * np.float32(a)
            out.append(m)
        return out

    def _stagger(self, i, n, start=0.25, span=None):
        span = min(self.dur * 0.35, 2.4) if span is None else span
        return start + (span * i / max(1, n - 1) if n > 1 else 0)

    def _frame_focus(self):
        pts = []
        for o in self.objs:
            if not o.focus:
                continue
            ms = self._obj_meshes(o, self.dur * 0.9 if o.meshes_fn else 0.0, full=True, still=True)
            for m in ms:
                if len(m.v):
                    pts.append(m.v.min(axis=0))
                    pts.append(m.v.max(axis=0))
        if not pts:
            self.target, self.dist = np.array([0, 1, 0], np.float32), 7.0
            return
        P = np.array(pts)
        lo, hi = P.min(axis=0), P.max(axis=0)
        c = (lo + hi) / 2
        half = (hi - lo) / 2
        r = max(half[0] * 1.05, half[1] * (1.0 if self.aspect >= 1 else 0.6), half[2] * 0.7, 0.9)
        self.target = np.array([c[0], max(0.6, c[1] * 0.95), c[2]], np.float32)
        fov = 38.0
        self.dist = float(np.clip(r / math.tan(math.radians(fov / 2)) * 1.1 + half[2] * 0.6, 5.0, 26))

    def _add_photo(self, ph):
        """A real picture in a white frame on an easel, standing in the scene next to the 3D objects."""
        aspect = float(np.clip(ph.get("aspect", 1.5), 0.6, 2.0))
        h = 2.2 if aspect < 1.4 else 1.9
        w = h * aspect
        xs = [float(o.pos[0]) + o.radius for o in self.objs if o.focus and o.pos[1] < 0.6] or [0.0]
        x = max(xs) + 0.6 + w / 2
        pos = np.array([x, 1.15 + h / 2, 0.6], np.float32)
        rot = (0.0, -18.0, 0.0)
        frame = rounded_box(w + 0.22, h + 0.22, 0.08, 0.03, 2, "#fbfbf8", center_y=True, shine=0.2)
        legs = [tube([(-w * 0.3, -h / 2, -0.06), (-w * 0.38, -(1.15 + h / 2), 0.25)], 0.03, 6, "#8d6e63"),
                tube([(w * 0.3, -h / 2, -0.06), (w * 0.38, -(1.15 + h / 2), 0.25)], 0.03, 6, "#8d6e63"),
                tube([(0, -h / 2, -0.06), (0, -(1.15 + h / 2), -0.55)], 0.03, 6, "#8d6e63")]
        appear = float(ph.get("appear", 0.5))
        self.photo = {"path": ph["path"], "w": w, "h": h, "pos": pos, "rot": rot, "appear": appear,
                      "credit": ph.get("credit", ""), "caption": ph.get("caption", "")}

        local = [m.moved((0, 1.15 + h / 2, 0)) for m in [frame] + legs]
        easel = Obj("easel", (float(pos[0]), 0.0, float(pos[2])), rot[1], 1.0, appear=appear, focus=True,
                    meshes_fn=lambda t: local)
        easel.radius = w / 2 + 0.2
        easel.height = h + 1.3
        self.objs.append(easel)
        if ph.get("caption"):
            cap = " ".join(str(ph["caption"]).split()[:6])
            self.extra_labels.append(lambda t: ((float(pos[0]), float(pos[1] + h / 2 + 0.25), float(pos[2])), cap,
                                                min(1.0, max(0.0, t - appear - 0.5) / 0.4)) if t > appear + 0.5
                                     else None)
        if not self.fixed_target:
            self._frame_focus()

    def photo_quad(self, t):
        """World corners (top-left, top-right, bottom-right, bottom-left) of the picture, and its pop-in scale."""
        p = self.photo
        if not p:
            return None
        k = ease_back(min(1.0, max(0.0, t - p["appear"]) / 0.5))
        if k <= 0.02:
            return None
        w, h = p["w"] / 2, p["h"] / 2
        local = np.array([(-w, h, 0.045), (w, h, 0.045), (w, -h, 0.045), (-w, -h, 0.045)], np.float32) * k
        R = rot_matrix(p["rot"])
        return local @ R.T + p["pos"], k

    # ------------------------------------------------------------ layout: nothing overlaps
    def _footprint(self, o):
        """Radius of the object's shadow on the floor (from its real shape, size and rotation)."""
        try:
            ms = [m for m in self._obj_meshes(o, self.dur * 0.9 if o.meshes_fn else 0.0, full=True, still=True)
                  if len(m.v)]
        except Exception:
            ms = []
        if not ms:
            return 0.4
        V = np.concatenate([m.v for m in ms])
        lo, hi = V.min(axis=0), V.max(axis=0)
        hx, hz = (hi[0] - lo[0]) / 2, (hi[2] - lo[2]) / 2
        cx, cz = (hi[0] + lo[0]) / 2 - o.pos[0], (hi[2] + lo[2]) / 2 - o.pos[2]
        o._fp_off = np.array([cx, 0, cz], np.float32)
        o.height = float(hi[1] - max(0.0, lo[1]))
        return float(max(0.25, math.sqrt(hx * hx + hz * hz) * 0.78))

    def _tidy_layout(self, iters=80, gap=0.35):
        """Push apart things standing on the floor until none overlap (the first thing moves least).
        Things that move across the scene (drive, fly, walk) are left where they are."""
        movers = ("drive", "fly", "walk", "run", "orbit", "launch")
        ground = [o for o in self.objs if o.pos[1] < 0.6 and o.action not in movers]
        for o in self.objs:
            o.radius = self._footprint(o)
        # groups: one radius for the whole group, moved together
        groups = {}
        for i, o in enumerate(ground):
            groups.setdefault(o.group or id(o), []).append(o)
        G = list(groups.values())
        if len(G) < 2:
            return
        pos = np.array([[g[0].pos[0] + getattr(g[0], "_fp_off", np.zeros(3))[0],
                         g[0].pos[2] + getattr(g[0], "_fp_off", np.zeros(3))[2]] for g in G], np.float64)
        rad = np.array([max(o.radius for o in g) for g in G], np.float64)
        start = pos.copy()
        weight = np.array([0.25 if k == 0 else 1.0 for k in range(len(G))])
        for _ in range(iters):
            moved = False
            for i in range(len(G)):
                for j in range(i + 1, len(G)):
                    d = pos[j] - pos[i]
                    dist = float(np.hypot(*d))
                    need = rad[i] + rad[j] + gap
                    if dist < need:
                        if dist < 1e-4:
                            d = np.array([1.0 if j % 2 else -1.0, 0.0])
                            dist = 1.0
                        push = (need - dist) * d / dist
                        wi, wj = weight[i], weight[j]
                        pos[i] -= push * wi / (wi + wj)
                        pos[j] += push * wj / (wi + wj)
                        moved = True
            # line of sight (seen from the camera): something standing behind another thing slides sideways
            # until it shows, unless it's much taller and pokes out above anyway
            az = math.radians(self.base_azim)
            right = np.array([math.cos(az), -math.sin(az)])
            toward = np.array([math.sin(az), math.cos(az)])
            hts = [max(getattr(o, "height", 1.0) for o in g) for g in G]
            for i in range(len(G)):
                for j in range(len(G)):
                    if i == j:
                        continue
                    d = pos[j] - pos[i]
                    behind = -float(d @ toward)       # > 0: j is further from the camera than i
                    side = float(d @ right)
                    need = (rad[i] + rad[j]) * 0.95 + 0.2
                    if 0.2 < behind < 7.0 and abs(side) < need and hts[j] < hts[i] * 1.5 + 0.4:
                        sgn = 1.0 if side > 0 or (side == 0 and j % 2) else -1.0
                        step = min(0.3, need - abs(side) + 0.02)
                        pos[j] += right * sgn * step * (1.0 if j else 0.35)
                        moved = True
            pos[:, 1] = np.clip(pos[:, 1], -8.0, 2.4)  # never right in front of the camera
            if not moved:
                break
        for k, g in enumerate(G):
            delta = pos[k] - start[k]
            if abs(delta[0]) + abs(delta[1]) < 1e-4:
                continue
            for o in g:
                o.pos = o.pos + np.array([delta[0], 0, delta[1]], np.float32)

    def _clear_lanes(self):
        """Things that cross the scene (cars driving, people walking or running by) use a lane in front of
        everything standing still, so they never pass through it."""
        crossers = [o for o in self.objs if o.action in ("drive", "walk", "run") and o.pos[1] < 0.6]
        still = [o for o in self.objs if o.pos[1] < 0.6 and o.action not in ("drive", "walk", "run", "fly", "orbit")
                 and o.focus]
        for c in crossers:
            span = {"drive": 9.0, "walk": 2.4, "run": 5.0}[c.action]
            x0, x1 = c.pos[0] - span / 2 - c.radius, c.pos[0] + span / 2 + c.radius
            hit = [o for o in still if x0 - o.radius < o.pos[0] < x1 + o.radius and
                   abs(o.pos[2] - c.pos[2]) < o.radius + c.radius + 0.25]
            if hit:
                c.pos = c.pos.copy()
                c.pos[2] = min(3.2, max(o.pos[2] + o.radius for o in hit) + c.radius + 0.45)

    def _clear_scenery(self, meshes):
        """Remove trees, rocks, flowers, buildings and the like that would stand in (or right in front of) the
        scene's objects. Each piece of scenery is kept or removed whole."""
        zones = [(float(o.pos[0]), float(o.pos[2]), o.radius + 0.45) for o in self.objs
                 if o.pos[1] < 0.6 and o.action not in ("fly", "orbit")]
        for o in self.objs:  # keep the paths of things that cross the scene clear too
            if o.action in ("drive", "walk", "run", "walk_to"):
                for x in np.linspace(-5, 5, 11):
                    zones.append((float(o.pos[0] + x * (0.5 if o.action != "drive" else 1.0)), float(o.pos[2]),
                                  o.radius + 0.3))
        if getattr(self, "photo", None):
            p = self.photo["pos"]
            zones.append((float(p[0]), float(p[2]), self.photo["w"] / 2 + 0.6))
        if not zones:
            return meshes
        # what's in front of the main objects (between them and the camera) is cleared too
        front = [(zx, zz + 1.6, zr) for zx, zz, zr in zones]
        items, order = {}, []
        for m in meshes:
            if not len(m.v):
                continue
            key = m.tag if str(m.tag).startswith("scenery") else id(m)
            if key not in items:
                items[key] = []
                order.append(key)
            items[key].append(m)
        out = []
        for key in order:
            ms = items[key]
            lo = np.min([m.v.min(axis=0) for m in ms], axis=0)
            hi = np.max([m.v.max(axis=0) for m in ms], axis=0)
            size = hi - lo
            scenery = str(key).startswith("scenery")
            if not scenery:
                big = max(size[0], size[2]) > 3.5 or size[1] > 5.5  # ground, terrain, walls, grass beds: keep
                if big or lo[1] > 0.5:
                    out += ms
                    continue
            cx, cz = (lo[0] + hi[0]) / 2, (lo[2] + hi[2]) / 2
            r = max(size[0], size[2]) / 2 * 0.85
            hit = any((cx - zx) ** 2 + (cz - zz) ** 2 < (zr + r) ** 2 for zx, zz, zr in zones + front)
            if not hit:
                out += ms
        return out

    # ------------------------------------------------------------ per-object motion
    def _obj_meshes(self, o, t, full=False, still=False):
        lt = t - o.appear
        if lt < 0 and not full:
            return []
        pos = o.pos.copy()
        rot = [0.0, float(o.rot), 0.0]
        sc = o.scale
        moving = ("walk", "run", "launch", "fall", "grow", "orbit", "walk_to", "drive", "fly", "explode")
        a = "none" if still and o.action in moving else o.action
        d = self.dur
        start = o.act_at if o.act_at is not None else o.appear
        o.pose = None
        if a == "spin":
            rot[1] += t * 45
        elif a == "turn":
            rot[1] += 30 * math.sin(t * 0.8)
        elif a == "bob":
            pos[1] += 0.18 * math.sin(t * 2.2)
        elif a == "pulse":
            sc = sc * (1 + 0.07 * math.sin(t * 4))
        elif a == "shake":
            rot[2] += 6 * math.sin(t * 25) * max(0, math.sin(t * 2))
        elif a in ("drive", "walk", "run"):
            k = ease_travel(max(0.0, t - start) / max(0.5, d - start), 0.2 if a == "drive" else 0.15)
            span = {"drive": 9.0, "walk": 2.4, "run": 5.0}[a]
            pos[0] = o.pos[0] - span / 2 + span * k
            rot[1] = 0.0 if o.model in SIDEWAYS else 90.0
            o.pose = "walk" if a == "walk" else "run"
        elif a == "fly":
            k = ease_travel(max(0.0, t - start) / max(0.5, d - start), 0.1)
            pos[0] = -7 + 14 * k
            pos[1] = max(o.pos[1], 2.2) + 0.3 * math.sin(t * 1.5)
            rot[1] = 0.0 if (o.model in SIDEWAYS or o.model == "plane") else 90.0
        elif a == "launch":
            st = o.act_at if o.act_at is not None else d * 0.25
            k = max(0.0, t - st) / max(1.0, d - st)
            pos[1] += 9 * k ** 2
            if k > 0:
                rot[2] += 1.5 * math.sin(t * 40) * min(1.0, k * 8)
        elif a == "orbit":
            R = max(1.2, float(np.linalg.norm(o.pos[[0, 2]])))
            ang = t * 0.6 + math.atan2(o.pos[2], o.pos[0])
            pos[0], pos[2] = R * math.cos(ang), R * math.sin(ang)
            rot[1] = -math.degrees(ang)
        elif a == "fall":
            k = ease_out(min(1.0, max(0.0, lt) / 0.9))
            pos[1] += 5 * (1 - k)
        elif a == "grow":
            k = ease(min(1.0, max(0.0, lt) / max(1.0, d * 0.6)))
            sc = (sc[0], sc[1] * (0.1 + 0.9 * k), sc[2]) if np.ndim(sc) else (sc, sc * (0.1 + 0.9 * k), sc)
        elif a == "explode":
            st = o.act_at if o.act_at is not None else d * 0.5
            if t >= st + 0.05:
                return []  # gone: the explosion effect takes over
            rot[2] += 4 * math.sin(t * 30) * max(0.0, 1 - (st - t))
        elif a in ("walk_to", "point_at", "talk", "look_at", "wave"):
            tgt = o.target.pos if o.target is not None else o.pos + np.array([2.0, 0, 0], np.float32)
            if a == "walk_to":
                d0 = tgt - o.pos
                dist0 = float(np.linalg.norm(d0[[0, 2]]))
                keep = (o.target.radius if o.target is not None else 0.4) + o.radius * 0.6 + 0.15
                stop = tgt - d0 / max(dist0, 1e-6) * min(keep, dist0 * 0.8)
                travel = float(np.linalg.norm((stop - o.pos)[[0, 2]]))
                T = float(np.clip(travel / 1.3, 0.8, max(1.0, d * 0.6)))
                t0 = start + 0.3
                k = min(1.0, max(0.0, (t - t0) / T))
                pos = o.pos + (stop - o.pos) * ease(k) if not still else o.pos.copy()
                if 0 < k < 1:
                    dv = stop - o.pos
                    o.pose = "walk"
                else:
                    dv = tgt - pos
                    o.pose = None if k <= 0 else ("talk" if (o.target is not None and o.target.model in
                                                            MD.PEOPLE_STYLE) else "point")
            else:
                dv = tgt - pos
                o.pose = {"point_at": "point", "talk": "talk", "wave": "wave", "look_at": None}[a]
            if abs(dv[0]) + abs(dv[2]) > 1e-3:
                ang = math.degrees(math.atan2(float(dv[0]), float(dv[2])))
                rot[1] = ang - 90.0 if o.model in SIDEWAYS else ang
        if o is self.speaker and not full and not still:
            if self.speaking(t):
                if a in ("none", "talk", "look_at"):
                    o.pose = "talk"
                rot[1] += 7.0 * math.sin(t * 2.3 + o.phase)          # turns a little as they talk
                pos = pos + np.array([0, 0.018 * abs(math.sin(t * 8.5)), 0], np.float32)
            elif a == "talk":
                o.pose = None
        sc = np.array(sc if np.ndim(sc) else (sc, sc, sc), np.float32)
        if o.pop and not full and a not in ("fall", "launch") and lt < ENTRANCE_TIME.get(o.entrance, 0.45):
            pos, rot, sc = self._entrance(o, lt, pos, rot, sc)
        elif not full and not still and a == "none" and o.focus:
            # idle: nothing is ever perfectly still (people breathe and shift, things turn a touch)
            ph = o.phase
            if o.model in MD.PEOPLE_STYLE and o.pose is None:
                sc = sc * np.array([1.0, 1.0 + 0.012 * math.sin(t * 1.8 + ph), 1.0], np.float32)
                rot[1] += 3.0 * math.sin(t * 0.45 + ph)
                rot[2] += 0.8 * math.sin(t * 0.9 + ph)
            elif o.meshes_fn is None or getattr(o, "kinetic", False):
                pos, rot, sc = self._idle(o, t, pos, rot, sc)
        base = o.base_meshes(max(0.0, t))
        out = []
        sc = tuple(float(x) for x in np.maximum(np.asarray(sc, np.float32), 0.001))
        for m in base:
            mm = m.moved(pos, tuple(rot), sc)
            if not o.shadow:
                mm.shadow = False
            out.append(mm)
        o._last_pos = pos
        return out

    # ------------------------------------------------------------ talking with the voice
    def _pick_speaker(self):
        """The person who 'says' the line: someone set to talk, else the first person standing in the scene."""
        people = [o for o in self.objs if o.model in MD.PEOPLE_STYLE and o.focus and
                  o.action not in ("walk", "run", "drive", "fly", "fall", "launch")]
        return next((o for o in people if o.action == "talk"), people[0] if people else None)

    def speaking(self, t):
        """The narration is loud around t (12 steps a second, with a little hold so gestures don't flicker)."""
        i = int(t * 12)
        return any(self.loud[j] for j in range(max(0, i - 2), min(len(self.loud), i + 2)))

    # ------------------------------------------------------------ time of day and weather
    def _apply_mood(self):
        tm = str(self.spec.get("time") or self.spec.get("_time") or "").lower()
        wx = str(self.spec.get("weather") or self.spec.get("_weather") or "").lower()
        if (tm not in TIMES and wx not in WEATHER) or not self.look:
            return
        lk = copy.copy(self.look)
        gain, sat = np.ones(3, np.float32), 1.0
        if tm in TIMES:
            m = TIMES[tm]
            lk.bg_top, lk.bg_bottom = m["bg_top"], m["bg_bottom"]
            lk.floor_edge = m["bg_bottom"]
            L = np.asarray(m["light"], np.float32)
            lk.light = L / np.linalg.norm(L)
            lk.ambient = m["ambient"]
            lk.stars = m.get("stars", lk.stars)
            gain *= np.array(m["grade"], np.float32)
            sat *= m["sat"]
        if wx in WEATHER:
            m = WEATHER[wx]
            lk.fog = max(lk.fog, m["fog"])
            k = m.get("sky", 1.0)
            if k < 1.0:
                lk.bg_top = mix(lk.bg_top, "#5c6670", 1 - k)
                lk.bg_bottom = mix(lk.bg_bottom, "#8a939c", 1 - k)
                from .engine import hexc
                lk.bg_top, lk.bg_bottom = hexc(lk.bg_top), hexc(lk.bg_bottom)
            lk.shadow = lk.shadow * 0.6
            gain *= np.array(m["grade"], np.float32)
            sat *= m["sat"]
            if m.get("effect"):
                tg = (float(self.target[0]), 0.0, float(self.target[2]))
                self.effects.append((m["effect"], lambda t, tg=tg: tg, 0.0, 41, 2.4))
        self.look = lk
        self.grade = (tuple(float(x) for x in gain), float(sat))

    # ------------------------------------------------------------ kinetic 3D words
    def _add_kinetic(self, words):
        """The key words of the line land one by one in solid 3D, above the scene, as they're spoken."""
        from . import text3d
        cols = ["#ef476f", "#118ab2", "#06a77d", "#7b5cd6"]
        items = []
        for k, (at, w) in enumerate(words[:4]):
            w = str(w).upper()
            color = "#f4a300" if re.search(r"\d", w) else cols[k % len(cols)]
            try:
                m = text3d.text_mesh(w[:18], 1.0, 0.3, color, shine=0.6)
            except Exception:
                m = None
            if m is None or not len(m.v):
                continue
            lo, hi = m.v.min(axis=0), m.v.max(axis=0)
            items.append((float(at), m.moved((-(lo[0] + hi[0]) / 2, 0, 0)), float(hi[0] - lo[0])))
        if not items:
            return
        gap = 0.55
        total = sum(w for _, _, w in items) + gap * (len(items) - 1)
        sc = min(1.0, 6.4 / max(total, 0.1))
        tall = max([getattr(o, "height", 1.2) for o in self.objs if o.focus and o.pos[1] < 0.6] or [1.2])
        y = min(3.0, tall + 0.35)
        az = math.radians(self.base_azim)
        right = np.array([math.cos(az), 0, -math.sin(az)], np.float32)
        toward = np.array([math.sin(az), 0, math.cos(az)], np.float32)
        x = -total * sc / 2
        for at, m, w in items:
            cx = x + w * sc / 2
            pos = self.target * np.array([1, 0, 1], np.float32) + right * cx + toward * 1.8 + \
                np.array([0, y, 0], np.float32)
            o = Obj("text", pos, self.base_azim, sc, "none", max(0.2, at - 0.1), focus=True, shadow=True,
                    meshes_fn=lambda t, m=m: [m])
            o.entrance = "drop"
            o.kinetic = True
            self.objs.append(o)
            x += w * sc + gap * sc

    def _idle(self, o, t, pos, rot, sc):
        """Small, endless motion that fits what the thing is (see BEHAVIORS)."""
        ph, idle = o.phase, getattr(o, "idle", "turn")
        pos = pos.copy()
        if idle == "showcase":        # coins, gems, trophies: turn round and float, like on a display
            rot[1] += t * 40.0 + ph * 30
            pos[1] += 0.07 * (1 + math.sin(t * 2.0 + ph))
        elif idle == "sway":          # trees and plants in a breeze (they bend from the ground)
            rot[2] += 2.4 * math.sin(t * 1.3 + ph)
            rot[0] += 1.2 * math.sin(t * 0.9 + ph * 1.7)
        elif idle == "float":         # boats on water
            pos[1] += 0.05 * math.sin(t * 1.6 + ph)
            rot[2] += 3.0 * math.sin(t * 1.2 + ph)
            rot[0] += 1.8 * math.sin(t * 0.9 + ph)
        elif idle == "hover":         # aircraft, drones, birds
            pos[1] += 0.09 * math.sin(t * 1.8 + ph)
            rot[2] += 2.5 * math.sin(t * 1.1 + ph)
        elif idle == "engine":        # parked vehicles: an idling engine's shiver
            pos[1] += 0.006 * (1 + math.sin(t * 38.0 + ph))
            rot[2] += 0.3 * math.sin(t * 31.0 + ph)
        elif idle == "breathe":       # animals and characters from packs
            sc = sc * np.array([1.0, 1.0 + 0.015 * math.sin(t * 1.9 + ph), 1.0], np.float32)
            rot[1] += 6.0 * math.sin(t * 0.5 + ph)
        elif idle == "still":         # buildings, rocks: they don't move
            pass
        else:
            rot[1] += 4.0 * math.sin(t * 0.35 + ph)
        return pos, rot, sc

    def _entrance(self, o, lt, pos, rot, sc):
        style = o.entrance
        k = max(0.0, lt) / ENTRANCE_TIME.get(style, 0.45)
        pos = pos.copy()
        if style == "drop":
            y, sq = _drop(k)
            pos[1] += y
            sc = sc * np.array([1 + 0.12 * sq, 1 - 0.2 * sq, 1 + 0.12 * sq], np.float32)
        elif style == "rise":
            e = ease_back(k, 1.1)
            sc = sc * np.array([0.55 + 0.45 * ease_out(k), max(0.001, e), 0.55 + 0.45 * ease_out(k)], np.float32)
        elif style == "flip":
            rot[1] += -110.0 * (1 - ease_back(k, 1.6))
            sc = sc * min(1.0, 0.15 + 1.7 * k)
        elif style == "hop":
            pos[1] += 0.45 * math.sin(math.pi * min(1.0, k))
            sc = sc * ease_back(min(1.0, k * 1.5))
        elif style == "drive_in":    # rolls in from the side and settles on its springs
            e = ease_out(k)
            pos[0] += -3.6 * o.side * (1 - e)
            rot[2] += 2.5 * o.side * math.sin(math.pi * min(1.0, k * 1.2)) * (1 - e)
            pos[1] += 0.03 * math.sin(math.pi * max(0.0, (k - 0.75) / 0.25)) if k > 0.75 else 0.0
        elif style == "float_in":    # comes up from the water line, rocking
            e = ease_out(k)
            pos[1] -= 0.6 * (1 - e)
            rot[2] += 8.0 * math.sin(k * 9) * (1 - e)
            sc = sc * min(1.0, 0.3 + 1.6 * k)
        elif style == "swoop":
            e = ease_out(k)
            pos += np.array([-2.6 * o.side, 2.2, 0], np.float32) * (1 - e)
            rot[2] += 18.0 * o.side * (1 - e)
            sc = sc * min(1.0, 0.2 + 2.0 * k)
        else:
            sc = sc * max(0.001, ease_back(k))
        return pos, rot, sc

    # ------------------------------------------------------------ public
    def frame(self, t):
        meshes = list(self._env_at(t))
        labels = []
        for o in self.objs:
            ms = self._obj_meshes(o, t)
            meshes += ms
            if o.label and ms and t >= o.appear + 0.35:
                top = max(float(m.v[:, 1].max()) for m in ms if len(m.v))
                cx = np.mean([m.v.mean(axis=0) for m in ms if len(m.v)], axis=0)
                labels.append(((float(cx[0]), top + 0.15, float(cx[2])), o.label,
                               min(1.0, (t - o.appear - 0.3) / 0.7)))
        for fn in self.dyn:
            meshes += [m for m in fn(t) if m is not None]
        if self.effects:
            meshes += self._effect_meshes(t)
        for fn in self.extra_labels:
            r = fn(t)
            if r:
                labels.extend(r if isinstance(r, list) else [r])
        return meshes, self.camera(t), self._look_at(t), labels

    def _look_at(self, t):
        """The light slowly sweeps across the scene during the slide, so shadows glide (subtle)."""
        if self.kind not in ("world", "compare", "title") or not self.look or not self.spec.get("_sweep", True):
            return self.look
        L = self.look.light
        a = math.radians(-14 + 28 * ease(t / self.dur)) * (1 if self.seed % 2 else -1)
        c, s_ = math.cos(a), math.sin(a)
        lk = copy.copy(self.look)
        lk.light = np.array([c * L[0] + s_ * L[2], L[1], -s_ * L[0] + c * L[2]], np.float32)
        return lk

    def motion(self, t, dt, W, H):
        """How far (pixels) things on screen move between t - dt and t: the camera and anything travelling."""
        c0, c1 = self.camera(t - dt), self.camera(t)
        pts = [self.target] + [o.pos + np.array([0, 0.8, 0], np.float32) for o in self.objs if o.focus]
        movers = [o for o in self.objs if (o.action in ("drive", "walk", "run", "fly", "launch", "orbit", "fall",
                                                        "walk_to", "spin") or
                                           (o.pop and 0 <= t - o.appear < ENTRANCE_TIME.get(o.entrance, 0.45)))
                  and t >= o.appear]
        P = np.array(pts, np.float32)
        a, za = c0.project(P, W, H)
        b, zb = c1.project(P, W, H)
        ok = (za > 0.2) & (zb > 0.2)
        best = float(np.max(np.linalg.norm(a - b, axis=1)[ok])) if ok.any() else 0.0
        for o in movers[:6]:
            q = []
            for tt in (t - dt, t):
                ms = [m for m in self._obj_meshes(o, tt) if len(m.v)]
                q.append(np.mean([m.v.mean(axis=0) for m in ms], axis=0) if ms else None)
            if q[0] is not None and q[1] is not None:
                pa, za = c1.project(np.array([q[0]], np.float32), W, H)
                pb, zb = c1.project(np.array([q[1]], np.float32), W, H)
                if za[0] > 0.2 and zb[0] > 0.2:
                    best = max(best, float(np.linalg.norm(pa[0] - pb[0])))
        self.camera(t)
        return best

    def camera(self, t):
        self.dof = None
        if self.shots:
            idx = max(i for i, (c, _) in enumerate(self.shots) if c <= t)
            c0, shot = self.shots[idx]
            c1 = self.shots[idx + 1][0] if idx + 1 < len(self.shots) else self.dur
            if shot is not None:
                cam = self._shot_camera(shot, t, c0, c1)
                g = 1.0
                if shot.get("glide") and t - c0 < GLIDE:
                    g = ease((t - c0) / GLIDE)
                    prev = self._shot_at(idx - 1, c0)
                    cam = _blend_cameras(prev, cam, g)
                if shot["kind"] == "close" and self.spec.get("_dof", True):
                    # (focus distance, strength): the lens settles on the subject after the cut or glide
                    self.dof = (float(np.linalg.norm(cam.eye - cam.target)),
                                min(1.0, 0.55 + (t - c0) / 0.5) * g)
                return cam
            return self._main_camera(t, c1)
        return self._main_camera(t, self.dur)

    def _shot_at(self, idx, t):
        """The camera of shot idx at time t (where a glide starts from)."""
        c0, shot = self.shots[idx]
        c1 = self.shots[idx + 1][0] if idx + 1 < len(self.shots) else self.dur
        return self._main_camera(t, c1) if shot is None else self._shot_camera(shot, t, c0, c1)

    def _main_camera(self, t, span):
        k = ease(t / max(0.5, span))
        tg, dist, el, az = self.target.copy(), self.dist, self.base_elev, self.base_azim
        m = self.cam_mode
        if m == "orbit":
            az += -22 + 44 * k
        elif m == "push":
            dist *= 1.18 - 0.3 * k
            az += 6 * k
        elif m == "pull":
            dist *= 0.85 + 0.3 * k
        elif m == "rise":
            el = 4 + 26 * k
            az += 10 * k
        elif m == "pan":
            tg = tg + np.array([-0.9 + 1.8 * k, 0, 0], np.float32)
            az += -8 + 16 * k
        elif m == "fly":
            kk = ease_out(min(1.0, t / max(2.5, span * 0.6)))
            dist *= 2.2 - 1.2 * kk
            el = 40 - 26 * kk
            az += 50 * (1 - kk)
        elif m == "low":
            el = 2 + 8 * k
            dist *= 0.9
            tg = tg + np.array([0, 0.2, 0], np.float32)
        elif m == "gentle":   # the 2D screen: a slow, small move so the picture stays easy to read
            dist *= 1.03 - 0.05 * k
            az += -7 + 14 * k
            el += 2 * k
        elif m == "top":
            el = 55 - 10 * k
            az += 20 * k
        else:  # still: a gentle drift so it never looks frozen
            az += 4 * math.sin(t * 0.25)
            el += 1.5 * math.sin(t * 0.18)
        for o in self.objs:
            if o.action == "launch" and o.focus:
                st = o.act_at if o.act_at is not None else self.dur * 0.25
                rise = 9 * (max(0.0, t - st) / max(1.0, self.dur - st)) ** 2
                tg = tg + np.array([0, 0.85 * rise, 0], np.float32)   # the camera follows it up
                dist *= 1.0 + 0.04 * rise
                break
        fov = 38.0
        return Camera.orbit(tg, dist, az, el, fov)

    # ------------------------------------------------------------ builders
    def _build_world(self):
        from . import particles
        objs = self.spec.get("objects") or []
        if isinstance(objs, dict):
            objs = [objs]
        if not objs and self.spec.get("model"):
            objs = [{"model": self.spec["model"], "label": self.spec.get("label", "")}]
        used = {}
        items = []
        for i, od in enumerate(objs[:9]):
            if isinstance(od, str):
                od = {"model": od}
            if not isinstance(od, dict):
                continue
            raw = str(od.get("model") or od.get("name") or "")
            if raw.lower() in ("text", "3d_text", "words", "number") or (od.get("text") and not raw):
                name = "text"
            else:
                name = MD.resolve_any(raw)
            if not name:
                continue
            where = (od.get("where") or od.get("position") or "").lower().replace(" ", "_").replace("-", "_")
            if where not in WHERE:
                where = next((s_ for s_ in AUTO_SLOTS if s_ not in used), "back")
            count = int(max(1, min(12, _num(od.get("count", 1), 1))))
            items.append((name, where, count, od, raw))
            used[where] = used.get(where, 0) + 1
        slot_seen = {}
        appear_i = 0
        total = len(items) or 1
        by_item = []
        for name, where, count, od, raw in items:
            base = np.array(WHERE[where], np.float32)
            k0 = slot_seen.get(where, 0)
            slot_seen[where] = k0 + count
            size = float(np.clip(_num(od.get("size", 1.0), 1.0), 0.2, 4.0))
            action = (od.get("action") or "none").lower().replace(" ", "_")
            if action not in ACTIONS:
                action = "none"
            if action == "none" and name in FLYERS and where.startswith("sky"):
                action = "fly" if name != "satellite" else "bob"
            far = where.startswith("far") or where.startswith("sky")
            # it appears when the narrator names it (the first thing is there from the start)
            names = [od.get("label", ""), raw, name if not name.startswith("lib:") else ""]
            names += [k for k, v in MD.ALIASES.items() if v == name][:12]
            if od.get("appear") is not None:
                appear = float(_num(od.get("appear"), 0.3))
            elif appear_i == 0:
                appear = 0.25
            else:
                appear = self.cue(*names, default=self._stagger(appear_i, total))
                appear = min(appear, self.dur * 0.8)
            act_at = None
            if action in ("launch", "explode", "drive", "fly", "walk_to"):
                act_words = od.get("act_on") or {
                    "launch": "launch launched lift liftoff blast", "explode": "explode exploded explosion blew boom",
                    "drive": "drive drove drives", "fly": "fly flew flight flies", "walk_to": "walk walked goes went",
                }.get(action, "")
                act_at = self.cue(act_words, default=None)
                if act_at is not None:
                    act_at = max(act_at, appear + 0.2)
            first = None
            for j in range(count):
                off = np.zeros(3, np.float32)
                kk = k0 + j
                if kk:
                    ang = kk * 2.4
                    rad = 0.95 * math.sqrt(kk) * size
                    off = np.array([rad * math.cos(ang), 0, rad * math.sin(ang) * 0.7], np.float32)
                pos = base + off
                if name.startswith("icon:"):  # signs face the main camera, angled a little toward the middle
                    turn = self.base_azim + (12.0 if pos[0] < -0.5 else (-12.0 if pos[0] > 0.5 else 0.0))
                elif name in SIDEWAYS:
                    turn = -25.0 if pos[0] < -0.5 else (205.0 if pos[0] > 0.5 else -30.0)
                else:
                    turn = 25.0 if pos[0] < -0.5 else (-25.0 if pos[0] > 0.5 else 0.0)
                turn = float(_num(od.get("turn", turn), turn))
                scale = size * (2.2 if far and not where.startswith("sky") else 1.0)
                fn = None
                if name == "text":
                    fn = self._text_fn(str(od.get("text") or od.get("label") or raw or "?"), od.get("color"))
                o = Obj(name, pos, turn, scale, action, appear + 0.12 * j,
                        od.get("label", "") if j == 0 and name != "text" else "", od.get("color"),
                        shadow=not where.startswith("sky"), focus=not far and action not in ("fly", "drive"),
                        meshes_fn=fn)
                o.act_at = act_at
                self.objs.append(o)
                first = first or o
            appear_i += 1
            by_item.append((first, od, raw, name))
            eff = particles.resolve(od.get("effect") or "")
            if first is not None and (eff or action in ("launch", "explode")):
                self._attach_effect(first, eff, action)
        # who walks to / points at / talks to whom
        for o, od, raw, name in by_item:
            if o is None or o.action not in TARGETED:
                continue
            want = str(od.get("to") or od.get("target") or "").lower().strip()
            hit = None
            for x, xod, r, n in by_item:
                if x is None or x is o:
                    continue
                if want and (want in str(xod.get("label", "")).lower() or want in r.lower() or want == n):
                    hit = x
                    break
            others = [x for x, _, _, _ in by_item if x is not None and x is not o]
            o.target = hit or (others[0] if others else None)
        for e in (self.spec.get("effects") or [])[:3]:
            eff = particles.resolve(e if isinstance(e, str) else (e or {}).get("name", ""))
            if eff:
                at = self.cue(eff, default=0.3)
                self.effects.append((eff, lambda t: (0.0, 0.0, 0.0), at, len(self.effects) + 3, 1.0))
        if not self.objs:
            self.objs.append(Obj("lightbulb", (0, 0, 0), 0, 1.0, "spin"))
        self._tidy_layout()
        self._clear_lanes()
        self._set_env(self.spec.get("env") or "studio")

    def _text_fn(self, text, color=None):
        from . import text3d
        try:
            m = text3d.text_mesh(text[:24], 1.0 if len(text) <= 8 else 0.7, 0.3, color or "#ef476f", shine=0.6)
        except Exception:
            m = None
        if m is None:
            return lambda t: MD.build("star", t)
        w = float(m.v[:, 0].max() - m.v[:, 0].min())
        if w > 4.5:
            m = m.moved((0, 0, 0), (0, 0, 0), 4.5 / w)
        return lambda t, m=m: [m]

    def _attach_effect(self, o, eff, action):
        """Effects that follow an object: smoke under a launch, an explosion where something was."""
        if action == "launch":
            st = o.act_at if o.act_at is not None else self.dur * 0.25
            self.effects.append(("dust", lambda t, o=o: (float(o.pos[0]), 0.0, float(o.pos[2])), st, 11, 1.2))
            self.effects.append(("smoke", lambda t, o=o: (float(o.pos[0]), 0.2, float(o.pos[2])), st, 12, 1.3))
        if action == "explode":
            st = o.act_at if o.act_at is not None else self.dur * 0.5
            self.effects.append(("explosion", lambda t, o=o: (float(o.pos[0]), 0.0, float(o.pos[2])), st, 13,
                                 max(0.6, float(np.max(o.scale)))))
        if eff:
            up = {"smoke": 1.4, "steam": 1.2, "sparks": 1.0, "sparkle": 0.9, "hearts": 1.6, "fireworks": 0.0,
                  "confetti": 0.6, "dust": 0.0, "splash": 0.0, "bubbles": 0.6, "explosion": 0.0}.get(eff, 1.0)
            st = o.act_at if (eff == "explosion" and o.act_at is not None) else o.appear + 0.3

            def anchor(t, o=o, up=up):
                p = getattr(o, "_last_pos", o.pos)
                return (float(p[0]), float(p[1]) + up, float(p[2]))
            self.effects.append((eff, anchor, st, 17 + len(self.effects), max(0.6, float(np.max(o.scale)))))

    def _setup_effects(self):
        """Automatic effects for some scene types (confetti on a big number, etc.)."""
        from . import particles
        if self.kind == "big_number" and not any(e[0] == "confetti" for e in self.effects):
            self.effects.append(("confetti", lambda t: (0.0, 0.3, 0.0), 0.5, 21, 1.0))
        if self.kind != "world":
            for e in (self.spec.get("effects") or [])[:3]:
                eff = particles.resolve(e if isinstance(e, str) else "")
                if eff:
                    tg = (float(self.target[0]), 0.0, float(self.target[2]))
                    self.effects.append((eff, lambda t, tg=tg: tg, self.cue(eff, default=0.4),
                                         31 + len(self.effects), 1.0))

    def _effect_meshes(self, t):
        from . import particles
        out = []
        for name, anchor, start, seed, scale in self.effects:
            if t >= start:
                try:
                    out += particles.effect(name, t, anchor(t), start, seed, scale, self.dur)
                except Exception:
                    pass
        return out

    # ------------------------------------------------------------ camera shots
    def _plan_shots(self):
        """Long lines get 2-3 shots: the main move, a close-up of what's being talked about, another angle."""
        if self.kind not in ("world", "compare") or self.dur < 7.0:
            return []
        focus = [o for o in self.objs if o.focus and (o.meshes_fn is None or o.model == "text")]
        if not focus:
            return []
        n = 2 if self.dur < 12 else 3
        cuts = []
        ends = [e + 0.15 for e in self.sentence_ends if 2.5 < e < self.dur - 2.5]
        for k in range(1, n):
            want = self.dur * k / n
            c = min(ends, key=lambda e: abs(e - want)) if ends else want
            if abs(c - want) > self.dur / n * 0.45:
                c = want
            if (not cuts and c > 2.5) or (cuts and c - cuts[-1] > 2.5):
                cuts.append(c)
        if not cuts:
            return []
        rng = random.Random(self.seed * 13 + len(self.objs))
        shots = [(0.0, None)]
        kinds = ["close", "angle"] if rng.random() < 0.5 else ["angle", "close"]
        for i, c in enumerate(cuts):
            seen = [o for o in focus if o.appear <= c + 1.0]
            subject = max(seen, key=lambda o: o.appear) if seen else focus[0]
            shot = {"kind": kinds[i % 2], "subject": subject, "side": rng.choice([-1, 1]),
                    "mode": rng.choice(["push", "orbit", "rise", "pull"]),
                    "glide": rng.random() < 0.45}   # some changes glide from the last shot instead of cutting
            shot["az"] = self._clear_angle(shot, c)
            shots.append((c, shot))
        return shots

    def _clear_angle(self, shot, t):
        """A camera angle for this shot from which nothing stands between the camera and what it shows."""
        subj = shot["subject"]
        if shot["kind"] == "close":
            self._obj_meshes(subj, t + 1.0, full=True)          # where it is during the shot
            sp = getattr(subj, "_last_pos", subj.pos)
            tgt = np.array([sp[0], sp[2]])
            h = max(getattr(subj, "height", 1.2), subj.radius * 1.4, 0.6)
            dist = float(np.clip(h * 2.4 + 1.2, 2.2, self.dist * 0.75))
            base = [shot["side"] * a for a in (25, 40, 10, 55)] + [-shot["side"] * a for a in (25, 40, 10, 55)]
            base = [self.base_azim + a for a in base]
        else:
            tgt = np.array([self.target[0], self.target[2]])
            dist = self.dist
            base = [self.base_azim + shot["side"] * a for a in (43, 30, 55)] + \
                   [self.base_azim - shot["side"] * a for a in (43, 30, 55)]
        others = [o for o in self.objs if o is not subj and o.pos[1] < 0.6 and o.action not in
                  ("fly", "drive", "orbit") and (o.meshes_fn is None or o.model in ("text", "easel"))]
        if shot["kind"] != "close":
            return self._best_wide_angle(base, tgt, dist, others)
        best, best_hits = base[0], 1e9
        for az in base:
            a = math.radians(az)
            eye = tgt + dist * np.array([math.sin(a), math.cos(a)])
            hits = 0.0
            view = tgt - eye
            vlen = float(np.linalg.norm(view)) + 1e-9
            for o in others:
                p = np.array([o.pos[0], o.pos[2]])
                to = p - eye
                along = float(np.dot(to, view)) / vlen
                if along <= 0.3 or along >= vlen + o.radius * 0.5:
                    continue  # behind the camera, or behind what we're looking at
                ang = math.degrees(math.acos(float(np.clip(np.dot(to, view) / (np.linalg.norm(to) * vlen + 1e-9),
                                                           -1, 1))))
                half = math.degrees(math.atan2(o.radius + (1.5 if o.action == "launch" else 0.2), along))
                if ang < half + 16 and (shot["kind"] != "close" or getattr(o, "height", 1) > 0.4):
                    hits += 1 + getattr(o, "height", 1)
            if hits < best_hits:
                best, best_hits = az, hits
            if hits == 0:
                break
        return best

    def _best_wide_angle(self, angles, tgt, dist, objs):
        """For wide shots: the angle where the fewest things hide behind other things."""
        best, best_score = angles[0], 1e9
        for az in angles:
            a = math.radians(az)
            eye = tgt + dist * np.array([math.sin(a), math.cos(a)])
            score = 0.0
            for o in objs:
                p = np.array([o.pos[0], o.pos[2]])
                v = p - eye
                dv = float(np.linalg.norm(v)) + 1e-9
                for q in objs:
                    if q is o:
                        continue
                    w = np.array([q.pos[0], q.pos[2]]) - eye
                    dw = float(np.linalg.norm(w)) + 1e-9
                    if dw >= dv - 0.2:
                        continue  # q is not in front of o
                    ang = math.degrees(math.acos(float(np.clip(np.dot(v, w) / (dv * dw), -1, 1))))
                    if ang < math.degrees(math.atan2(q.radius + o.radius * 0.5, dw)) and \
                            getattr(q, "height", 1.0) > getattr(o, "height", 1.0) * 0.6:
                        score += 1.0
            if score < best_score:
                best, best_score = az, score
            if score == 0:
                break
        return best

    def _shot_camera(self, shot, t, t0, t1):
        k = ease((t - t0) / max(0.5, t1 - t0))
        if shot["kind"] == "close":
            o = shot["subject"]
            ms = self._obj_meshes(o, t, full=True)
            ms = [m for m in ms if len(m.v)]
            if ms:
                lo = np.min([m.v.min(axis=0) for m in ms], axis=0)
                hi = np.max([m.v.max(axis=0) for m in ms], axis=0)
            else:
                lo, hi = o.pos - 0.5, o.pos + 1.5
            c = (lo + hi) / 2
            h = float(max(hi[1] - lo[1], (hi[0] - lo[0]) * 0.7, 0.6))
            tg = np.array([c[0], lo[1] + h * 0.55, c[2]], np.float32)
            dist = float(np.clip(h * 2.4 + 1.2, 2.2, self.dist * 0.75))
            az = shot.get("az", self.base_azim + shot["side"] * 25) + shot["side"] * 8 * (k - 0.5)
            return Camera.orbit(tg, dist * (1.05 - 0.08 * k), az, 8 + 6 * k, 36)
        tg = self.target.copy()
        az = shot.get("az", self.base_azim + shot["side"] * 43) + shot["side"] * 10 * (k - 0.5)
        el = {"rise": 6 + 22 * k, "push": 18, "orbit": 14, "pull": 12}[shot["mode"]]
        dist = self.dist * {"push": 1.05 - 0.15 * k, "pull": 0.9 + 0.15 * k}.get(shot["mode"], 1.0)
        return Camera.orbit(tg, dist, az, el, 38)

    def _build_screen(self):
        """A big screen on a stand in a studio; frames.py paints the 2D slide onto it (self.screen["fn"])."""
        self._set_env(self.spec.get("env") or "studio")
        w = 5.2
        h = w * 9 / 16
        cy = 0.62 + h / 2
        bezel = rounded_box(w + 0.28, h + 0.28, 0.14, 0.07, 3, "#262a35", center_y=True, shine=0.6).moved((0, cy, -0.02))
        stand = [cylinder(0.08, cy - h / 2, 16, "#9aa3ad", shine=0.5).moved((0, 0, -0.05)),
                 rounded_box(1.3, 0.06, 0.7, 0.03, 2, "#7d8590", shine=0.4).moved((0, 0, -0.05))]
        parts = [bezel] + stand
        self.objs.append(Obj("screen", (0, 0, 0), 0, 1.0, appear=0.0, focus=True, pop=False,
                             meshes_fn=lambda t: parts))
        z = 0.055
        self.screen = {"corners": np.array([(-w / 2, cy + h / 2, z), (w / 2, cy + h / 2, z),
                                            (w / 2, cy - h / 2, z), (-w / 2, cy - h / 2, z)], np.float32),
                       "fn": None}
        fill = 0.72 if self.aspect >= 1 else 0.94       # how much of the frame's width the screen fills
        half_w = (w + 0.28) / 2
        self.target = np.array([0, cy + (0.12 if self.aspect >= 1 else 0.0), 0], np.float32)
        # the lens angle is measured on the frame's shorter side: wide frames see aspect x more across
        self.dist = float(half_w / (fill * max(self.aspect, 1.0) * math.tan(math.radians(19))))
        self.base_elev, self.base_azim = 3.0, 0.0
        self.fixed_target = True
        self.cam_mode = "gentle"

    def _build_globe(self):
        self._set_env(self.spec.get("env") or "space")
        places = self.spec.get("places") or self.spec.get("highlight") or []
        if isinstance(places, str):
            places = [places]
        found = []
        for p in places[:6]:
            r = find_place(p)
            if r:
                found.append((p, r))
        hl = tuple(r[3]["name"] for _, r in found if r[2] in ("country", "us_state"))
        points = []
        for name, r in found:
            points.append((r[1], r[0], name))
        for pt in (self.spec.get("points") or [])[:6]:
            if isinstance(pt, dict) and "lat" in pt and "lon" in pt:
                points.append((_num(pt["lat"]), _num(pt["lon"]), pt.get("label", "")))
        R, C = 1.6, np.array([0, 1.9, 0], np.float32)
        if points:
            lat0 = float(np.mean([p[0] for p in points]))
            lon0 = float(np.mean([p[1] for p in points]))
        else:
            lat0, lon0 = 20.0, float(self.spec.get("lon", 0) or 0)
        stops = [(p[0], p[1]) for p in points] or [(lat0, lon0)]
        start = stops[0][1] + 70
        seg = max(1.6, self.dur * 0.75 / len(stops))
        # turn to each place when the narrator says it
        when = []
        for i, p in enumerate(points):
            w = self.cue(p[2], default=i * seg) if i else 0.0
            when.append(max(w, when[-1] + 1.2) if when else w)

        def spin(t):
            if not points:
                return -(start - 70) - t * 8, -lat0 * 0.6
            i = max([j for j in range(len(when)) if when[j] <= t + 0.3] or [0])
            k = ease(min(1.0, max(0.0, t + 0.3 - when[i]) / 1.3))
            la0, lo0 = (stops[i - 1] if i else (lat0 * 0.3, start))
            la1, lo1 = stops[i]
            d = (lo1 - lo0 + 540) % 360 - 180
            return -(lo0 + d * k), -(la0 + (la1 - la0) * k) * 0.6

        def globe(t):
            ry, tilt = spin(t)
            m = earth_mesh(R, ry, hl, detail=2).moved((0, 0, 0), (tilt, 0, 0)).moved(tuple(C))
            out = [m]
            out.append(ico_sphere(R * 1.06, 2, "#9bd1ff", alpha=0.18, shadow=False, emissive=True).moved(tuple(C)))
            for i, (la, lo, _) in enumerate(points):
                p = point_on_globe(la, lo, R, ry, tilt)
                n = p / (np.linalg.norm(p) + 1e-9)
                pop = ease_back(min(1.0, max(0.0, t - when[i] - 0.8) / 0.4)) if i < len(when) else 1.0
                if pop <= 0:
                    continue
                top = C + n * (R + 0.35 * pop)
                out.append(tube([C + n * R, top], 0.022, 6, "#ffffff", emissive=True, shadow=False))
                out.append(ico_sphere(0.07 * pop + 0.001, 1, PALETTE[(i + 1) % len(PALETTE)], emissive=True,
                                      shadow=False).moved(tuple(top)))
            return out
        self.dyn.append(globe)

        def labs(t):
            ry, tilt = spin(t)
            out = []
            for i, (la, lo, name) in enumerate(points):
                p = point_on_globe(la, lo, R, ry, tilt)
                if not name or p[2] < R * 0.25:
                    continue
                n = p / (np.linalg.norm(p) + 1e-9)
                a = min(1.0, max(0.0, t - (when[i] if i < len(when) else 0) - 1.1) / 0.4)
                if a > 0:
                    out.append((tuple(C + n * (R + 0.4)), name, a))
            return out
        self.extra_labels.append(labs)
        self.target, self.dist = C + np.array([0, 0.35, 0], np.float32), 7.0 if self.aspect >= 1 else 8.4
        self.base_elev, self.base_azim = 6.0, 0.0
        self.fixed_target = True
        if self.cam_mode not in ("push", "still", "pull"):
            self.cam_mode = "push"
        self.look.floor_on = self.look.floor_on and self.env_name not in ("space",)

    def _bars(self, key="bars"):
        bars = self.spec.get(key) or self.spec.get("data") or self.spec.get("values") or []
        out = []
        for b in bars[:8]:
            if isinstance(b, dict):
                out.append((str(b.get("label", b.get("name", ""))), _num(b.get("value", b.get("y", 0)))))
            elif isinstance(b, (list, tuple)) and len(b) >= 2:
                out.append((str(b[0]), _num(b[1])))
        return out or [("A", 3), ("B", 5), ("C", 8)]

    def _build_bar_chart(self):
        self._set_env(self.spec.get("env") or "studio")
        bars = self._bars()
        unit = self.spec.get("unit", "")
        mx = max(abs(v) for _, v in bars) or 1
        n = len(bars)
        gap = 1.05
        w = 0.7
        width = (n - 1) * gap
        base = rounded_box(width + 1.4, 0.12, 1.4, 0.05, 2, "#e9ecef")
        self.objs.append(Obj("cube", (0, 0, 0), 0, 1.0, appear=0.0, pop=False, meshes_fn=lambda t: [base]))
        for i, (lab, v) in enumerate(bars):
            h = 3.0 * abs(v) / mx + 0.05
            x = -width / 2 + i * gap
            col = self.spec.get("colors", PALETTE)[i % len(PALETTE)] if isinstance(self.spec.get("colors"),
                                                                                    list) else PALETTE[i % 10]
            start = self.cue(lab, default=self._stagger(i, n, 0.3, min(1.6, self.dur * 0.3)))

            def bar(t, h=h, x=x, col=col, start=start):
                k = ease_out(min(1.0, max(0.0, t - start) / 1.1))
                if k <= 0:
                    return []
                return [rounded_box(w, max(0.02, h * k), w, min(0.08, h * k / 2.1), 2, col, shine=0.5).moved(
                    (x, 0.12, 0))]
            self.dyn.append(bar)

            def lab_fn(t, h=h, x=x, start=start, lab=lab, v=v):
                k = ease_out(min(1.0, max(0.0, t - start) / 1.1))
                a = min(1.0, max(0.0, t - start - 0.15) / 0.7)
                shown = v if k > 0.995 else _counted(v, k)          # the number counts up as the bar grows
                return ((x, 0.12 + h * k + 0.25, 0), f"{lab}\n{fmt_value(shown, unit)}" if lab else
                        fmt_value(shown, unit), a) if a > 0 else None
            self.extra_labels.append(lab_fn)
        self.target = np.array([0, 1.5, 0], np.float32)
        self.dist = max(6.5, width * 1.35 + 3.5) * (1.0 if self.aspect >= 1 else 1.05)
        self.base_elev = 12
        self.fixed_target = True

    def _build_pie_chart(self):
        self._set_env(self.spec.get("env") or "studio")
        sl = self._bars("slices")
        tot = sum(max(0, v) for _, v in sl) or 1
        a0 = math.pi / 2
        R = 1.6
        for i, (lab, v) in enumerate(sl):
            frac = max(0, v) / tot
            a1 = a0 - frac * 2 * math.pi
            mid = (a0 + a1) / 2
            pts = [(0, 0)] + [(R * math.cos(a), R * math.sin(a)) for a in np.linspace(a0, a1, max(3, int(frac * 64)))]
            col = PALETTE[i % 10]
            start = self.cue(lab, default=self._stagger(i, len(sl), 0.3, min(1.5, self.dur * 0.3)))
            wedge = extrude(pts, 0.45, col, shine=0.4)

            def fn(t, wedge=wedge, mid=mid, start=start, i=i):
                k = ease_back(min(1.0, max(0.0, t - start) / 0.5))
                if k <= 0:
                    return []
                pop = 0.25 if i == 0 else 0.06
                return [wedge.moved((pop * math.cos(mid), pop * math.sin(mid), 0), (0, 0, 0), (1, 1, k)).moved(
                    (0, 0.25, 0), (-90, 0, 0)).moved((0, 0, 0), (0, t * 6, 0))]
            self.dyn.append(fn)

            def lab_fn(t, mid=mid, start=start, lab=lab, frac=frac):
                a = min(1.0, max(0.0, t - start - 0.4) / 0.4)
                if a <= 0:
                    return None
                p = np.array([R * 1.15 * math.cos(mid), 0.5, -R * 1.15 * math.sin(mid)], np.float32)
                p = rot_matrix((0, t * 6, 0)) @ p
                return (tuple(p), f"{lab}\n{round(frac * 100)}%", a)
            self.extra_labels.append(lab_fn)
            a0 = a1
        self.target = np.array([0, 0.3, 0], np.float32)
        self.dist, self.base_elev = (6.2 if self.aspect >= 1 else 8.0), 38
        self.fixed_target = True
        if self.cam_mode in ("rise", "low", "top", "fly"):
            self.cam_mode = "orbit"

    def _build_timeline(self):
        self._set_env(self.spec.get("env") or "studio")
        evs = self.spec.get("events") or []
        evs = [e if isinstance(e, dict) else {"label": str(e)} for e in evs][:7] or [{"year": "?", "label": "Start"}]
        n = len(evs)
        gap = 3.2
        L = (n - 1) * gap
        road = box(L + 4.0, 0.06, 0.6, "#adb5bd", shadow=False)
        times = []
        self.objs.append(Obj("cube", (0, 0, 0), 0, 1.0, pop=False, focus=False, meshes_fn=lambda t: [road]))
        for i, e in enumerate(evs):
            x = -L / 2 + i * gap
            model = MD.resolve(e.get("model") or "") or "flag"
            st = max(0.2, (i - 0.4) / max(1, n - 1) * self.dur * 0.7 + 0.2) if n > 1 else 0.2
            st = self.cue(str(e.get("year", "")), str(e.get("label", "")), default=st) if i else min(st, 0.3)
            times.append(st)
            disk = cylinder(0.45, 0.1, 24, PALETTE[i % 10], shine=0.6)
            self.objs.append(Obj("cube", (x, 0, 0), 0, 1.0, appear=st, focus=False, meshes_fn=lambda t, d=disk: [d]))
            year, lab = str(e.get("year", e.get("date", ""))), str(e.get("label", e.get("text", "")))
            self.objs.append(Obj(model, (x, 0.1, 0), 0, 1.0, "turn", st, (year + "\n" + lab).strip(),
                                 e.get("color"), focus=False))
        self.fixed_target = True
        self.dist = 7.5 if self.aspect >= 1 else 9.5
        self.base_elev, self.base_azim = 12, -14

        def cam(t):
            # glide to each event as it's mentioned (arrive just as it pops in)
            if n > 1:
                i = max([j for j in range(n) if times[j] - 0.9 <= t] or [0])
                k0 = (i - 1) / (n - 1) if i else 0.0
                k1 = i / (n - 1)
                kk = ease(min(1.0, max(0.0, (t - (times[i] - 0.9)) / 1.1))) if i else 1.0
                k = k0 + (k1 - k0) * kk
            else:
                k = 0.0
            tg = np.array([-L / 2 + L * k, 1.0, 0], np.float32)
            return Camera.orbit(tg, self.dist, self.base_azim + 10 * k, self.base_elev, 38)
        self.camera = cam

    def _build_layers(self, pyramid=False):
        self._set_env(self.spec.get("env") or "studio")
        layers = self.spec.get("layers") or self.spec.get("levels") or self.spec.get("items") or []
        layers = [str(x.get("label", x) if isinstance(x, dict) else x) for x in layers][:7] or ["Top", "Middle",
                                                                                                "Bottom"]
        n = len(layers)
        shape = (self.spec.get("shape") or ("pyramid" if pyramid else "slab")).lower()
        if shape == "sphere":
            self._layers_sphere(layers)
            return
        th = 0.45
        for i, lab in enumerate(reversed(layers)):  # bottom first
            k = i / max(1, n - 1)
            w = 3.4 - (2.6 * k if shape == "pyramid" else 0.0)
            d = 2.2 - (1.6 * k if shape == "pyramid" else 0.0)
            y = i * (th + (0.02 if shape == "pyramid" else 0.12))
            col = PALETTE[(n - 1 - i) % 10]
            st = self.cue(lab, default=self._stagger(i, n, 0.2, min(2.0, self.dur * 0.35)))
            slab = rounded_box(w, th, d, 0.08, 2, col, shine=0.4)

            def fn(t, slab=slab, y=y, st=st):
                k2 = ease_out(min(1.0, max(0.0, t - st) / 0.6))
                if k2 <= 0:
                    return []
                return [slab.moved((0, y + 2.5 * (1 - k2), 0))]
            self.dyn.append(fn)

            def lab_fn(t, y=y, st=st, lab=lab, w=w, d=d):
                a = min(1.0, max(0.0, t - st - 0.4) / 0.4)
                return ((w / 2 - 0.1, y + th * 0.6, d / 2 - 0.1), lab, a) if a > 0 else None
            self.extra_labels.append(lab_fn)
        top = n * (th + 0.12)
        self.target = np.array([0.3, top / 2, 0], np.float32)
        self.dist = max(7.0, top * 2.0) * (1 if self.aspect >= 1 else 1.3)
        self.base_elev, self.base_azim = 18, -20
        self.fixed_target = True

    def _layers_sphere(self, layers):
        """A ball cut in half toward the camera: the cut face shows every layer as a ring (like Earth's layers)."""
        n = len(layers)
        R = 1.9
        C = np.array([0, 2.0, 0], np.float32)
        cols = self.spec.get("colors") or ["#6d4c41", "#e76f51", "#f4a261", "#ffb703", "#fff3b0", "#ffffff"]
        shell = uv_sphere(R, 48, 24, cols[0])
        tri = shell.v[shell.f].mean(axis=1)
        keep = tri[:, 2] < 0.02
        shell.f, shell.c = shell.f[keep], shell.c[keep]
        shell.double = True
        radii = [R * (1 - i / (n + 0.4)) for i in range(n)]
        st0 = 0.2

        def fn(t):
            k0 = ease_back(min(1.0, max(0.0, t - st0) / 0.5))
            out = [shell.moved(tuple(C), (0, 0, 0), max(0.001, k0))] if k0 > 0 else []
            for i, r in enumerate(radii):
                st = self.cue(layers[i], default=self._stagger(i, n, 0.5, min(2.2, self.dur * 0.4)))
                k = ease_out(min(1.0, max(0.0, t - st) / 0.5))
                if k <= 0:
                    continue
                col = cols[i % len(cols)]
                d = disc(r * k, 64, mix(col, "#ffffff", 0.08), shine=0.2, shadow=False)
                d = d.moved((0, 0, 0), (90, 0, 0)).moved((C[0], C[1], C[2] + 0.004 * (i + 1)))
                d.order = 1 + i
                out.append(d)
            return out
        self.dyn.append(fn)
        for i, lab in enumerate(layers):
            r_out = radii[i]
            r_in = radii[i + 1] if i + 1 < n else 0.0
            rm = (r_out + r_in) / 2
            st = self.cue(lab, default=self._stagger(i, n, 0.5, min(2.2, self.dur * 0.4)))

            def lab_fn(t, rm=rm, st=st, lab=lab, i=i):
                a = min(1.0, max(0.0, t - st - 0.4) / 0.4)
                ang = math.radians(28 - 22 * i)
                p = C + np.array([rm * math.cos(ang), rm * math.sin(ang), 0.05], np.float32)
                return (tuple(p), lab, a) if a > 0 else None
            self.extra_labels.append(lab_fn)
        self.target, self.dist = C + np.array([0.5, 0, 0], np.float32), 7.2 if self.aspect >= 1 else 9.0
        self.base_elev, self.base_azim = 8, 10
        self.fixed_target = True
        if self.cam_mode not in ("still", "push", "pull"):
            self.cam_mode = "still"

    def _build_pyramid(self):
        self._build_layers(pyramid=True)

    def _build_process(self):
        self._set_env(self.spec.get("env") or "studio")
        steps = self.spec.get("steps") or []
        steps = [s if isinstance(s, dict) else {"label": str(s)} for s in steps][:5] or [{"label": "Step 1"},
                                                                                         {"label": "Step 2"}]
        n = len(steps)
        gap = 2.6 if self.aspect >= 1 else 2.1
        L = (n - 1) * gap
        for i, s_ in enumerate(steps):
            s = s_
            x = -L / 2 + i * gap
            st = (i / max(1, n - 1)) * min(self.dur * 0.6, 4.0) + 0.2
            st = self.cue(str(s_.get("label", "")), default=st) if i else 0.2
            col = PALETTE[i % 10]
            ped = cylinder(0.75, 0.25, 32, mix(col, "#fff", 0.55))
            self.objs.append(Obj("cube", (x, 0, 0), 0, 1.0, appear=st, meshes_fn=lambda t, p=ped: [p]))
            model = MD.resolve(s.get("model") or "") or ["lightbulb", "gear", "rocket", "trophy", "checkmark"][i % 5]
            self.objs.append(Obj(model, (x, 0.25, 0), 0, 0.75, "turn", st + 0.15, color=None))
            lab = str(s.get("label", ""))

            def lab_fn(t, x=x, st=st, lab=lab, i=i):
                a = min(1.0, max(0.0, t - st - 0.4) / 0.4)
                return ((x, -0.15, 0.9), f"{i + 1}. {lab}", a) if a > 0 else None
            self.extra_labels.append(lab_fn)
            if i < n - 1:
                ar = extrude([(0, -0.08), (0.55, -0.08), (0.55, -0.2), (0.8, 0), (0.55, 0.2), (0.55, 0.08), (0, 0.08)],
                             0.14, "#adb5bd").moved((0, 0, 0), (-90, 0, 0))

                def afn(t, ar=ar, x=x, st=st):
                    k = ease_out(min(1.0, max(0.0, t - st - 0.4) / 0.4))
                    return [ar.moved((x + 0.85, 0.15, 0), (0, 0, 0), (max(0.01, k), 1, 1))] if k > 0 else []
                self.dyn.append(afn)
        self.target = np.array([0, 1.0, 0], np.float32)
        self.dist = max(6.0, L * 1.2 + 3.0) * (1 if self.aspect >= 1 else 1.15)
        self.base_elev = 15
        self.fixed_target = True

    def _build_crowd(self):
        self._set_env(self.spec.get("env") or "studio")
        total = int(np.clip(_num(self.spec.get("total", 20), 20), 2, 60))
        hl = self.spec.get("highlight", 1)
        if isinstance(hl, str) and "in" in hl:
            a, _, b = hl.partition("in")
            hl = round(total * _num(a, 1) / max(1, _num(b, 4)))
        hl = int(np.clip(_num(hl, 1), 0, total))
        cols = int(math.ceil(math.sqrt(total * 1.6)))
        rng = random.Random(total * 31 + hl)
        chosen = set(rng.sample(range(total), hl))
        for i in range(total):
            r, c = divmod(i, cols)
            x = (c - (cols - 1) / 2) * 0.75
            z = -r * 0.85 + 0.9
            on = i in chosen
            st = 0.15 + 0.8 * rng.random()
            o = Obj("person", (x, 0, z), 0, 0.65, "none", st, color="#ef476f" if on else "#adb5bd", focus=True)
            self.objs.append(o)
            if on:
                o2 = Obj("person", (x, 0, z), 0, 0.65, "bob", 1.6 + 0.2 * rng.random(), color="#ef476f",
                         focus=False)
                self.objs[-1] = o
                o.action = "none"
        if self.spec.get("label"):
            lab = str(self.spec["label"])
            rows = (total - 1) // cols + 1
            self.extra_labels.append(lambda t: ((0, 2.0, -rows * 0.4), lab, min(1.0, max(0.0, t - 1.4) / 0.4))
                                     if t > 1.4 else None)
        self.base_elev = 24

    def _build_solar_system(self):
        self._set_env("space")
        self.look.floor_on = False
        planets = [("Mercury", 0.12, "#b5b5b5", 1.6), ("Venus", 0.2, "#e9c46a", 2.2), ("Earth", 0.22, "#4895ef", 2.9),
                   ("Mars", 0.16, "#c1440e", 3.6), ("Jupiter", 0.55, "#d4a373", 5.0), ("Saturn", 0.45, "#e9d8a6", 6.4),
                   ("Uranus", 0.3, "#90e0ef", 7.6), ("Neptune", 0.3, "#4361ee", 8.6)]
        focus = (self.spec.get("focus") or "").lower()
        sun = MD.build("sun")

        def fn(t):
            out = [m.moved((0, 0, 0), (0, 0, 0), 1.0) for m in MD.m_sun(t)]
            out = [m.moved((0, -1.3, 0)) for m in out]
            for i, (name, r, col, R) in enumerate(planets):
                orbit = [(R * math.cos(a), 0, R * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 72, endpoint=False)]
                out.append(tube(orbit, 0.008, 3, "#ffffff", closed=True, emissive=True, alpha=0.35, shadow=False))
                ang = t * 0.9 / math.sqrt(R) + i * 1.7
                p = (R * math.cos(ang), 0, R * math.sin(ang))
                if name == "Earth":
                    out.append(earth_mesh(r, t * 30).moved(p))
                else:
                    out.append(uv_sphere(r, 18, 10, col, shine=0.4).moved(p))
                if name == "Saturn":
                    out.append(disc(r * 1.9, 40, "#e9d8a6", r_in=r * 1.3, double=True, alpha=0.8, shadow=False)
                               .moved(p, (20, 0, 10)))
            return out
        self.dyn.append(fn)

        def labs(t):
            out = []
            for i, (name, r, col, R) in enumerate(planets):
                ang = t * 0.9 / math.sqrt(R) + i * 1.7
                a = min(1.0, max(0.0, t - 0.6 - 0.15 * i) / 0.4)
                if a > 0 and (not focus or focus == name.lower()):
                    out.append(((R * math.cos(ang), r + 0.25, R * math.sin(ang)), name, a))
            return out
        self.extra_labels.append(labs)
        self.target = np.array([0, 0, 0], np.float32)
        self.dist, self.base_elev = (17.0 if self.aspect >= 1 else 22.0), 28
        if focus:
            for i, (name, r, col, R) in enumerate(planets):
                if name.lower() == focus:
                    def cam(t, R=R, i=i, r=r):
                        ang = t * 0.9 / math.sqrt(R) + i * 1.7
                        p = np.array([R * math.cos(ang), 0, R * math.sin(ang)], np.float32)
                        k = ease(min(1.0, t / max(2.0, self.dur * 0.6)))
                        tg = p * k
                        d = self.dist * (1 - k) + max(2.2, r * 9) * k
                        return Camera.orbit(tg, d, -math.degrees(ang) * k + 20, 28 - 14 * k, 38)
                    self.camera = cam
        self.fixed_target = True
        if self.cam_mode in ("pan", "low", "top"):
            self.cam_mode = "orbit"

    def _build_molecule(self):
        from .molecules import molecule_meshes, atoms_of
        self._set_env(self.spec.get("env") or "dark")
        f = self.spec.get("formula") or self.spec.get("name") or "H2O"
        C = np.array([0, 1.8, 0], np.float32)
        sc = 1.4
        self.dyn.append(lambda t: [m.moved((0, 0, 0), (0, 0, 0), sc).moved(tuple(C)) for m in molecule_meshes(f, t)])
        if self.spec.get("labels", True):
            def labs(t):
                out = []
                for i, (el, p) in enumerate(atoms_of(f)):
                    q = rot_matrix((t * 8, t * 25, 0)) @ p * sc + C
                    a = min(1.0, max(0.0, t - 0.6 - 0.12 * i) / 0.4)
                    if a > 0 and i < 8 and el != "H":
                        out.append((tuple(q + np.array([0, 0.45, 0])), el, a))
                return out
            self.extra_labels.append(labs)
        self.target, self.dist = C, 6.0 if self.aspect >= 1 else 7.5
        self.fixed_target = True

    def _build_compare(self):
        self._set_env(self.spec.get("env") or "studio")
        items = self.spec.get("items") or self.spec.get("objects") or []
        items = [it if isinstance(it, dict) else {"model": str(it)} for it in items][:4] or [{"model": "car"},
                                                                                            {"model": "bus"}]
        n = len(items)
        sizes = [float(np.clip(_num(it.get("size", 1), 1), 0.15, 3.5)) for it in items]
        names = [MD.resolve_any(it.get("model") or "") or "cube" for it in items]
        # real widths of each model at its size, so nothing overlaps
        widths = []
        for name, sz in zip(names, sizes):
            try:
                ms = MD.build(name, 0.0)
                lo = np.min([m.v.min(axis=0) for m in ms if len(m.v)], axis=0)
                hi = np.max([m.v.max(axis=0) for m in ms if len(m.v)], axis=0)
                widths.append(float(max(hi[0] - lo[0], (hi[2] - lo[2]) * 0.8)) * sz)
            except Exception:
                widths.append(1.5 * sz)
        peds = [max(0.8, w * 0.55) for w in widths]
        spans = [max(w, p * 2) for w, p in zip(widths, peds)]
        gap = 0.7
        total = sum(spans) + gap * (n - 1)
        x = -total / 2
        for i, it in enumerate(items):
            px = x + spans[i] / 2
            x += spans[i] + gap
            col = PALETTE[i % 10]
            ped = cylinder(peds[i], 0.2, 32, mix(col, "#fff", 0.6))
            st = self.cue(it.get("label", ""), it.get("model", ""), default=self._stagger(i, n, 0.2, 1.0)) if i \
                else 0.2
            o1 = Obj("cube", (px, 0, 0), 0, 1.0, appear=st, meshes_fn=lambda t, p=ped: [p])
            o2 = Obj(names[i], (px, 0.2, 0), 0, sizes[i], it.get("action", "turn"), st + 0.1, it.get("label", ""),
                     it.get("color"))
            o1.group = o2.group = f"item{i}"
            self.objs += [o1, o2]
        self.base_elev = 12

    def _build_big_number(self):
        self._set_env(self.spec.get("env") or "studio")
        model = MD.resolve(self.spec.get("model") or "") or "coins"
        self.objs.append(Obj(model, (2.2 if self.aspect >= 1 else 0, 0, -0.5), -20, 1.3, "turn", 0.2))
        self.big_text = (str(self.spec.get("number", self.spec.get("text", ""))), str(self.spec.get("label", "")),
                         "count")   # the number counts up as it appears
        self.fixed_target = True
        self.target = np.array([0.6 if self.aspect >= 1 else 0, 1.1, 0], np.float32)
        self.dist = 7.0 if self.aspect >= 1 else 9.0
        self.cam_mode = "push" if self.cam_mode not in ("still", "orbit") else self.cam_mode

    def _build_title(self):
        self._set_env(self.spec.get("env") or "studio")
        ms = self.spec.get("models") or self.spec.get("objects") or ["lightbulb", "star", "gear"]
        names = [MD.resolve(m if isinstance(m, str) else m.get("model", "")) for m in ms][:4]
        names = [n for n in names if n] or ["star"]
        spots = [(-4.6, 1.8, -2.5), (4.6, 1.6, -2.5), (-3.6, 0, 0.0), (3.8, 0, 0.0)]
        if self.aspect < 1:
            spots = [(-1.4, 4.2, -2), (1.4, 4.4, -2), (-1.3, 0, 0.6), (1.4, 0, 0.6)]
        for i, n in enumerate(names):
            self.objs.append(Obj(n, spots[i], [25, -25, 20, -20][i], 0.8, "bob" if spots[i][1] > 0 else "turn",
                                 0.15 + 0.25 * i, focus=False, shadow=spots[i][1] == 0))
        self.big_text = (str(self.spec.get("text", "")), str(self.spec.get("subtitle", "")))
        self.fixed_target = True
        self.target = np.array([0, 1.3, 0], np.float32)
        self.dist = 8.0 if self.aspect >= 1 else 9.0
        self.cam_mode = "push"


# ---------------------------------------------------------------- guessing a scene when the writer gave none
KEYWORDS = [
    (("moon landing", "apollo", "armstrong", "lunar"), {"env": "moon", "objects": [
        {"model": "lander", "where": "center"}, {"model": "astronaut", "where": "left", "action": "walk"},
        {"model": "flag", "where": "right"}]}),
    (("mars",), {"env": "mars", "objects": [{"model": "rocket", "where": "left"}, {"model": "rock", "where": "right"}]}),
    (("rocket", "launch", "nasa", "spacex"), {"env": "grass", "objects": [{"model": "rocket", "where": "center",
                                                                           "action": "launch"}]}),
    (("planet", "solar system", "orbit"), {"type": "solar_system"}),
    (("galaxy", "black hole", "universe"), {"env": "space", "objects": [{"model": "black_hole", "where": "center"}]}),
    (("dinosaur", "jurassic", "extinct"), {"env": "jungle", "objects": [{"model": "dinosaur", "where": "center",
                                                                         "action": "walk"}]}),
    (("ocean", "sea ", "whale", "marine"), {"env": "underwater", "objects": [{"model": "whale", "where": "center"},
                                                                             {"model": "fish", "where": "left",
                                                                              "count": 3}]}),
    (("city", "urban", "traffic"), {"env": "city", "objects": [{"model": "car", "where": "front", "action": "drive"},
                                                               {"model": "walker", "where": "left",
                                                                "action": "walk"}]}),
    (("farm", "crop", "agricultur"), {"env": "farm", "objects": [{"model": "worker", "where": "center"}]}),
    (("forest", "tree"), {"env": "forest", "objects": [{"model": "tree", "where": "center"}]}),
    (("money", "dollar", "price", "cost", "save", "invest"), {"env": "studio", "objects": [
        {"model": "coins", "where": "center"}, {"model": "money_bag", "where": "right"}]}),
    (("computer", "software", "internet", "digital", "data"), {"env": "office", "objects": [
        {"model": "laptop", "where": "center"}, {"model": "server", "where": "right"}]}),
    (("brain", "mind", "memory", "think"), {"env": "dark", "objects": [{"model": "brain", "where": "center",
                                                                        "action": "turn"}]}),
    (("virus", "bacteria", "infection", "disease"), {"env": "dark", "objects": [{"model": "virus", "where": "center",
                                                                                 "action": "spin"}]}),
    (("dna", "gene"), {"env": "dark", "objects": [{"model": "dna", "where": "center"}]}),
    (("atom", "particle", "electron"), {"env": "dark", "objects": [{"model": "atom", "where": "center"}]}),
    (("time", "year", "century", "history"), {"env": "history", "objects": [{"model": "hourglass", "where": "center"}]}),
    (("idea", "invent", "discover"), {"env": "studio", "objects": [{"model": "lightbulb", "where": "center"},
                                                                   {"model": "scientist", "where": "left"}]}),
    (("weather", "rain", "storm", "climate"), {"env": "grass", "objects": [{"model": "lightning", "where": "center"}]}),
    (("people", "population", "society"), {"env": "park", "objects": [{"model": "crowd", "where": "center"}]}),
    (("energy", "electric", "power"), {"env": "grass", "objects": [{"model": "wind_turbine", "where": "left"},
                                                                   {"model": "solar_panel", "where": "right"}]}),
]


def guess_scene(text, i=0):
    t = " " + (text or "").lower() + " "
    for keys, spec in KEYWORDS:
        if any(k in t for k in keys):
            return copy.deepcopy(spec)
    picks = ["lightbulb", "question", "book", "globe", "gear", "star", "magnifier", "trophy"]
    return {"env": ["studio", "grass", "city", "studio"][i % 4], "objects": [{"model": picks[i % len(picks)],
                                                                             "where": "center", "action": "turn"},
                                                                            {"model": "teacher", "where": "left"}]}
