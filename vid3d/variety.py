"""Variety: no two scenes in a row should look alike.

Before rendering, plan() walks the slides and, for each one, decides:
- a camera move that differs from the last two slides' moves (the writer's choice is kept unless it repeats);
- when a 3D scene would repeat (same place and mostly the same things as the slide before, or the third slide in a
  row in the same place):
    * in a plain studio-type place (studio, white, dark, blueprint), a different one of those;
    * in a place the story needs (the Moon, a forest, Egypt…), a real picture for that slide instead, plus a
      different viewing angle in case no picture is found.

Nothing in the project is changed: the plan is applied to a copy of each scene when it's drawn.
"""
import random

from . import envs

GENERIC = ["studio", "white", "dark", "blueprint"]
CAMERAS = ["orbit", "push", "rise", "pan", "pull", "low", "fly", "still"]
MOVING = ("world", "compare", "title")   # scene types whose camera move is free to change


def _models(spec):
    names = set()
    for o in (spec.get("objects") or spec.get("items") or []):
        if isinstance(o, str):
            names.add(o.lower())
        elif isinstance(o, dict):
            names.add(str(o.get("model") or o.get("name") or "").lower())
    names.discard("")
    return names


def _similar(a, b):
    if not a or not b:
        return not a and not b
    return len(a & b) / len(a | b) >= 0.5


def plan(slides):
    """[dict per slide]: {"camera": ..., "env": ..., "azim": degrees, "picture": True}; {} = leave it as it is."""
    out = []
    cams = []
    prev = None            # (kind, env, models) of the slide before, as it will be drawn
    run = 0                # world slides in a row in the same place
    flip = 1
    for i, sl in enumerate(slides):
        spec = sl.get("scene") or {}
        kind = str(spec.get("type") or "world").lower()
        v = {}
        if kind in MOVING:
            cam = str(spec.get("camera") or "").lower()
            recent = cams[-2:]
            if cam not in CAMERAS or cam in recent:
                rng = random.Random(i * 31 + len(slides))
                choices = [c for c in CAMERAS if c not in recent and c != cam]
                cam = rng.choice(choices)
                v["camera"] = cam
            cams.append(cam)
        else:
            cams.append(kind)       # a chart or globe between two worlds breaks the pattern by itself
        if kind != "world":
            prev, run = (kind, None, set()), 0
            out.append(v)
            continue
        env = envs.resolve(spec.get("env") or "studio")
        models = _models(spec)
        same_place = prev is not None and prev[0] == "world" and prev[1] == env
        run = run + 1 if same_place else 1
        stale = same_place and (_similar(models, prev[2]) or run >= 3)
        if stale:
            if env in GENERIC:
                avoid = {env} | ({prev[1]} if prev else set())
                env = next(e for e in GENERIC[i % len(GENERIC):] + GENERIC if e not in avoid)
                v["env"] = env
                run = 1
            else:
                v["picture"] = True
                v["azim"] = 32.0 * flip
                flip = -flip
        prev = ("world", env, models)
        out.append(v)
    return out


def apply(spec, v):
    """A copy of the scene spec with the plan for its slide applied."""
    spec = dict(spec or {})
    if not v:
        return spec
    if v.get("camera"):
        spec["camera"] = v["camera"]
    if v.get("env"):
        spec["env"] = v["env"]
    if v.get("azim"):
        spec["_azim"] = float(v["azim"])
    return spec


def summary(p):
    cams = sum(1 for v in p if v.get("camera"))
    places = sum(1 for v in p if v.get("env"))
    pics = sum(1 for v in p if v.get("picture"))
    bits = []
    if cams:
        bits.append(f"{cams} new camera move(s)")
    if places:
        bits.append(f"{places} studio look(s) swapped")
    if pics:
        bits.append(f"{pics} repeated scene(s) get a real picture or a new angle")
    return ", ".join(bits)
