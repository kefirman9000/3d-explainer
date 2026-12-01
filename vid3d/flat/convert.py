"""3D scene description -> 2D slide (Stick Explainer's format), and which slides go 2D.

The AI writer only writes 3D scenes; this turns any of them into a 2D slide:
  world        -> stick figures for the people (2D only), icons for the things
  bar/pie_chart, timeline -> 2D charts          globe -> a flat map with the places marked
  process      -> steps diagram                 layers, pyramid -> pyramid diagram
  crowd        -> pictogram ("1 in 4")          big_number -> gauge (for %) or a big number
  compare, solar_system, molecule, title -> icons / big text
"""
from .. import models as MD

POSE_FOR = {"walk": "walk", "run": "run", "walk_to": "walk", "point_at": "point", "talk": "explain", "wave": "wave",
            "shake": "scared", "jump": "jump"}
DEFAULT_POSES = ["present", "explain", "point", "think"]
PEOPLE = set(MD.PEOPLE_STYLE) | {"person", "people", "crowd", "man", "woman", "child"}
STYLES = {"3d": "3D only", "mixed": "Mixed (3D, with 2D where it explains better)", "2d": "2D only (stick figures)",
          "photos": "Photos only (real photos, no 3D)"}


def _num(v, default=None):
    try:
        return float(str(v).replace(",", "").replace("%", "").replace("$", "").strip())
    except (TypeError, ValueError):
        return default


def _objects(spec):
    out = []
    for o in (spec.get("objects") or spec.get("items") or []):
        if isinstance(o, str):
            o = {"model": o}
        if isinstance(o, dict):
            out.append(o)
    return out


def _thing_name(o):
    raw = str(o.get("model") or o.get("name") or "").strip()
    if raw.lower() in ("text", "3d_text", "number", "words") or (o.get("text") and not raw):
        return "text"
    for pre in ("lib:", "icon:"):
        if raw.startswith(pre):
            raw = raw[len(pre):]
    raw = raw.replace("\\", "/").split("/")[-1].rsplit(".", 1)[0]
    return raw.replace("_", " ")


def _data(spec, *keys):
    for k in keys:
        rows = spec.get(k)
        if rows:
            out = []
            for r in rows[:8]:
                if isinstance(r, dict):
                    v = _num(r.get("value"))
                    if v is not None:
                        out.append({"label": str(r.get("label") or "")[:30], "value": v})
            return out
    return []


def _labels(rows, key="label"):
    out = []
    for r in rows or []:
        t = r.get(key) if isinstance(r, dict) else r
        if t:
            out.append(str(t)[:40])
    return out


def to_2d(slide, figures=True):
    """A Stick-Explainer slide for this slide. figures=False: no stick figures (for Mixed, where they'd sit
    next to 3D people)."""
    spec = slide.get("scene") or {}
    kind = str(spec.get("type") or "world").lower()
    out = {k: slide.get(k) for k in ("caption", "section", "narration") if slide.get(k)}
    figs, props = [], []
    host = lambda pose="present": {"pose": pose, "expression": "happy", "position": "left"}  # noqa: E731

    if kind in ("bar_chart", "pie_chart"):
        data = _data(spec, "bars", "slices", "data")
        if data:
            props.append({"name": "chart", "type": "bar" if kind == "bar_chart" else "pie",
                          "title": str(spec.get("title") or slide.get("caption") or "")[:40],
                          "unit": str(spec.get("unit") or ""), "data": data})
    elif kind == "timeline":
        rows = []
        for e in (spec.get("events") or [])[:8]:
            if isinstance(e, dict) and _num(e.get("year")) is not None:
                rows.append({"label": str(e.get("label") or "")[:30], "value": _num(e.get("year"))})
        if rows:
            props.append({"name": "chart", "type": "timeline", "title": str(slide.get("caption") or "")[:40],
                          "data": rows})
    elif kind == "globe":
        places = spec.get("places") or spec.get("highlight") or []
        if isinstance(places, str):
            places = [places]
        p = {"name": "map", "places": [str(x) for x in places[:6]]}
        pts = [q for q in (spec.get("points") or []) if isinstance(q, dict) and "lat" in q and "lon" in q]
        if pts:
            p["points"] = pts[:6]
        props.append(p)
    elif kind == "process":
        items = _labels(spec.get("steps"))
        if items:
            props.append({"name": "steps", "items": items[:5]})
    elif kind in ("layers", "pyramid"):
        items = _labels(spec.get("layers") or spec.get("levels"))
        if items:
            props.append({"name": "pyramid", "items": items[:5]})
    elif kind == "crowd":
        total = int(_num(spec.get("total"), 10) or 10)
        hi = int(_num(spec.get("highlight"), 1) or 1)
        props.append({"name": "pictogram", "value": f"{hi} in {total}", "label": str(spec.get("label") or "")[:40]})
    elif kind == "big_number":
        num = str(spec.get("number") or spec.get("text") or "")
        if "%" in num:
            props.append({"name": "gauge", "value": num, "label": str(spec.get("label") or "")[:40]})
        elif num:
            props.append({"name": "text", "label": num[:20]})
    elif kind == "title":
        txt = str(spec.get("text") or slide.get("caption") or "")
        if txt:
            props.append({"name": "kinetic", "label": " ".join(txt.split()[:12])})
    elif kind == "molecule":
        props += [{"name": "atom", "position": "center_right"},
                  {"name": "text", "label": str(spec.get("formula") or "")[:12], "position": "right"}]
    elif kind == "solar_system":
        props += [{"name": "sun", "position": "center_right"}, {"name": "globe", "position": "right",
                                                                "label": str(spec.get("focus") or "")[:20]}]
    else:  # world, compare
        people, things = [], []
        for o in _objects(spec):
            n = str(o.get("model") or o.get("name") or "").lower().replace(" ", "_")
            (people if (MD.resolve(n) or n) in PEOPLE else things).append(o)
        if figures:
            for i, o in enumerate(people[:2]):
                act = str(o.get("action") or "none").lower()
                f = {"pose": POSE_FOR.get(act, DEFAULT_POSES[i % len(DEFAULT_POSES)]), "expression": "happy"}
                figs.append(f)
        for o in things[:2]:
            name = _thing_name(o)
            p = {"name": name}
            if name == "text":
                p["label"] = str(o.get("text") or o.get("label") or "")[:20]
            elif o.get("label"):
                p["label"] = " ".join(str(o["label"]).split()[:4])
            props.append(p)
        if not props and not figs and people:   # people only, no figures allowed: show them as an icon
            props.append({"name": "people", "label": str(people[0].get("label") or "")[:30]})
    if figures and not figs:
        big = any(p.get("name") in ("chart", "map", "steps", "pyramid", "pictogram", "gauge", "kinetic")
                  for p in props)
        if not (big and len(props) > 1):
            figs.append(host("present" if props else "explain"))
    # positions: figures on the left, things on the right (never in the same spot)
    fig_slots = ["left", "center_left"]
    for f, s in zip(figs, fig_slots):
        f.setdefault("position", s)
    free = ["center_right", "right"] if figs else (["center"] if len(props) == 1 else ["center_left", "center_right"])
    for p, s in zip([p for p in props if "position" not in p], free):
        p["position"] = s
    out["figures"] = figs[:2]
    out["props"] = props[:2]
    return out


# ---------------------------------------------------------------- which slides go 2D
def fits_2d(slide):
    """How much better this slide explains in 2D (0 = keep 3D). Diagrams, maps of several places, 'x in y',
    timelines and abstract ideas the 3D kit can only show as icon signs."""
    spec = slide.get("scene") or {}
    kind = str(spec.get("type") or "world").lower()
    if kind in ("process", "layers", "pyramid", "crowd"):
        return 3
    if kind == "timeline":
        return 2
    if kind == "globe":
        places = spec.get("places") or []
        return 2 if isinstance(places, list) and len(places) >= 2 else 0
    if kind == "world":
        objs = _objects(spec)
        if not objs:
            return 0
        icons = sum(1 for o in objs if str(MD.resolve_any(str(o.get("model") or ""), icons=True) or "")
                    .startswith("icon:"))
        return 2 if icons * 2 >= len(objs) else 0
    return 0


def plan_styles(slides, mode="3d", share=3):
    """Per slide: "3d", "screen" (2D on a screen in the 3D world) or "flat" (a full 2D slide).
    Mixed: the slides that fit 2D best, at most one in `share`, never two in a row. A slide's own "look"
    ("2d" / "3d", set in the Scenes tab) always wins."""
    n = len(slides)
    out = []
    for sl in slides:
        own = str(sl.get("look") or "").lower()
        if mode == "photos":     # photos fill every slide; a slide no photo is found for is a plain 2D slide
            out.append("flat")
        elif mode == "2d":
            out.append("3d" if own == "3d" else "flat")
        elif own == "2d":
            out.append("screen")
        else:
            out.append("3d")
    if mode != "mixed":
        return out
    budget = max(0, n // max(1, share)) - sum(1 for s in out if s != "3d")
    cands = sorted(((fits_2d(sl), -i, i) for i, sl in enumerate(slides)
                    if out[i] == "3d" and not str(sl.get("look") or "") and fits_2d(sl) > 0), reverse=True)
    for _, _, i in cands:
        if budget <= 0:
            break
        if (i > 0 and out[i - 1] != "3d") or (i + 1 < n and out[i + 1] != "3d"):
            continue
        out[i] = "screen"
        budget -= 1
    return out

