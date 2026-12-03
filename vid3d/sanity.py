"""Make every 3D scene match what the narration says.

The writer (a local AI model) often adds things that aren't in the narration: a lightbulb "for the idea", a
castle because the setting was 'history', a robot for no reason, a different setting every slide. This pass runs
after the scenes are written and:
- keeps an object only when the narration or headline names it (or a word that means it: "jet" -> plane), or a
  person when the narration is about someone;
- allows at most one symbol prop (lightbulb, trophy, question mark, ...) and only when its word is said;
- keeps the setting when the narration fits it, otherwise carries the setting over within a section (a story
  stays in one place), otherwise a plain studio;
- checks charts, big numbers, globes and comparisons against the narration too;
- when nothing fitting is left, builds the scene from the narration itself: the things it names, the people it
  names (labelled), a year or number, or the headline as solid 3D words. Never a random prop.
"""
import copy
import re

from . import models as MD

PEOPLE_MODELS = {"person", "people", "man", "woman", "walker", "runner", "waver", "scientist", "teacher",
                 "child", "astronaut", "doctor", "worker", "uniformed", "crowd"}
SYMBOLS = {"lightbulb", "question", "exclamation", "checkmark", "gear", "target", "trophy", "magnifier", "star",
           "heart", "shield", "key", "lock", "hourglass", "clock", "arrow", "arrow_up", "arrow_down", "warning",
           "cross", "dice", "crown", "money", "money_bag", "coin", "coins", "signpost", "whiteboard", "chess",
           "cube", "sphere"}
PEOPLE_WORDS = re.compile(
    r"\b(he|she|they|him|her|his|their|we|you|people|person|man|men|woman|women|family|families|kid|kids|boy|"
    r"girl|child|children|parents?|mother|father|mom|dad|brother|sister|friends?|crowd|audience|fans?|workers?|"
    r"scientists?|doctors?|teachers?|students?|actors?|actress|director|crew|team|soldiers?|police|officers?|"
    r"burglars?|thieves|thief|king|queen|president|leader|astronauts?|pilots?|farmers?|kings?|citizens?|"
    r"residents?|neighbou?rs?|visitors?|tourists?|player|players|singer|band)\b", re.I)

# extra words that mean a model (on top of the model's own name and the kit's aliases)
MODEL_WORDS = {
    "plane": "plane planes jet jets airliner airplane aircraft flight flights flew fly flying airport",
    "car": "car cars drive drove driving vehicle vehicles automobile taxi",
    "police_car": "police cop cops squad patrol",
    "house": "house houses home homes mansion cottage",
    "building": "building buildings office offices hotel bank headquarters",
    "skyscraper": "skyscraper skyscrapers tower towers downtown",
    "tree": "tree trees oak forest woods",
    "pine": "pine pines christmas tree fir",
    "ship": "ship ships boat boats vessel sailed sail ferry",
    "train": "train trains railway railroad locomotive",
    "rocket": "rocket rockets launch launched liftoff",
    "money": "money cash dollars bills",
    "coins": "coins coin gold",
    "computer": "computer computers pc",
    "phone": "phone phones smartphone iphone call",
    "tv": "tv television screen broadcast",
    "school": "school schools",
    "hospital": "hospital hospitals",
    "church": "church churches cathedral chapel",
    "castle": "castle castles fortress palace",
    "temple": "temple temples shrine",
    "dog": "dog dogs puppy",
    "cat": "cat cats kitten",
    "horse": "horse horses",
    "bird": "bird birds pigeon pigeons crow",
    "fire": "fire fires flames burning burned",
    "fence": "fence fences",
    "streetlamp": "streetlight lamp",
    "book": "book books novel",
    "globe": "world globe planet earth countries",
    "earth": "earth planet",
    "clock": "clock clocks hour hours minute",
    "hourglass": "hourglass countdown",
    "trophy": "trophy award awards oscar oscars prize won",
    "lightbulb": "lightbulb bulb invention invented",
    "question": "question questions mystery",
    "key": "key keys",
    "lock": "lock locked locks door doors",
    "flag": "flag flags",
    "mountain": "mountain mountains peak",
    "volcano": "volcano volcanoes eruption erupted",
    "bridge": "bridge bridges",
    "truck": "truck trucks van vans lorry",
    "bus": "bus buses",
    "robot": "robot robots",
    "dinosaur": "dinosaur dinosaurs",
}

NOT_NAMING = {"heart_organ": "heart", "heart": "heart", "key": "key", "star": "star stars", "cell": "cell",
              "chip": "chip", "server": "server", "target": "target", "crown": "crown", "rock": "rock",
              "bar_chart": "bar chart", "pie_chart": "pie chart", "arrow_up": "up", "arrow_down": "down",
              "solar_panel": "panel", "wind_turbine": "wind", "water_drop": "water", "iron_tower": "iron",
              "money_bag": "bag", "black_hole": "black hole", "traffic_light": "light traffic",
              "police_car": "car", "heart_": ""}
MODEL_WORDS.update({"heart_organ": "cardiac heartbeat organ organs", "star": "star stars",
                    "key": "key keys"})

ENV_WORDS = {
    "grass": "grass meadow field fields countryside",
    "park": "park parks bench",
    "forest": "forest forests woods pine",
    "jungle": "jungle rainforest tropical amazon",
    "farm": "farm farms farmer barn cows crops",
    "city": "city cities street streets town downtown chicago york london paris tokyo urban airport",
    "night_city": "night nights evening midnight",
    "moon": "moon lunar apollo",
    "mars": "mars martian",
    "desert": "desert deserts sahara dunes sand",
    "egypt": "egypt egyptian pharaoh pharaohs pyramid pyramids",
    "beach": "beach beaches coast shore island",
    "ocean": "ocean oceans sea seas ship sailed",
    "underwater": "underwater reef coral seabed deep sea",
    "snow": "snow snowy winter christmas ice arctic antarctic",
    "mountains": "mountain mountains valley alps himalaya",
    "volcanic": "volcano volcanic lava eruption",
    "space": "space orbit galaxy galaxies stars universe cosmos",
    "room": "room indoors kitchen bedroom attic basement living",
    "classroom": "school class classroom lesson teacher students",
    "lab": "lab laboratory experiment scientists chemistry",
    "office": "office offices company business",
    "savanna": "savanna africa african safari",
    "history": "ancient medieval empire knights",
    "blueprint": "design engineering blueprint plans engineers",
    "dark": "dark mystery crime danger secret",
}
NEUTRAL_ENVS = {"studio", "white", "dark", "blueprint"}


def _stems(text):
    out = set()
    for w in re.findall(r"[a-z0-9]+", (text or "").lower()):
        out.add(w)
        for suf in ("ies", "es", "s", "ing", "ed"):
            if len(w) > len(suf) + 2 and w.endswith(suf):
                out.add(w[: -len(suf)] + ("y" if suf == "ies" else ""))
    return out


_REVERSE = None


def _model_words():
    """{model: set of words that name it}: its own name, the kit's aliases (concrete ones), MODEL_WORDS."""
    global _REVERSE
    if _REVERSE is None:
        rev = {k: set(k.split("_")) | {k.replace("_", "")} for k in MD.MODELS}
        for alias, target in MD.ALIASES.items():
            if target in rev and target not in SYMBOLS:  # 'idea' -> lightbulb is a metaphor: not a naming word
                rev[target] |= set(alias.split("_"))
        for k, words in MODEL_WORDS.items():
            if k in rev:
                rev[k] |= set(words.split())
        for k, words in NOT_NAMING.items():  # words that usually mean something else ("heart" = feelings)
            if k in rev:
                rev[k] -= set(words.split())
        _REVERSE = rev
    return _REVERSE


def _named(raw, model, said):
    """Does the narration name this object?"""
    raw_words = [w for w in re.findall(r"[a-z0-9]+", str(raw).lower()) if len(w) >= 3]
    if raw_words and any(w in said or _stems(w) & said for w in raw_words[-1:]):  # the head noun ("red car")
        return True
    words = _model_words().get(model) or set()
    return bool(words & said)


NOT_PERSON = re.compile(
    r"\b(empire|kingdom|republic|states|union|nations?|company|corporation|inc|university|college|school|church|"
    r"river|ocean|sea|lake|mountains?|island|islands|street|avenue|city|county|province|war|revolution|"
    r"dynasty|age|era|period|act|treaty|bank|party|army|navy|force|team|club|league|museum|park|bridge|tower|"
    r"house|hall|palace|castle|station|airport|hotel|festival|award|awards|day|christmas|easter|monday|tuesday|"
    r"wednesday|thursday|friday|saturday|sunday|january|february|march|april|may|june|july|august|september|"
    r"october|november|december|god|internet|google|apple|microsoft|amazon|netflix|disney|nasa)\b", re.I)


def _is_place(name):
    try:
        from .earth import find_place
        return bool(find_place(name))
    except Exception:
        return False


def _proper_names(text):
    """Names in the narration that look like people: two or three capitalised words ('Joe Pesci'), or one that
    the narration treats as a person (said/played/his/her...), never places, companies, eras or events."""
    from .commons import _proper
    out = []
    personish = re.search(r"\b(he|she|his|her|him|they|them|said|says|played|plays|starred|directed|wrote|"
                          r"invented|born|died|married|named|called|forget|forgot|meets?|met|asked|told|"
                          r"years?[- ]old|boy|girl|kid|mr|mrs|ms|dr|son|daughter|wife|husband)\b", text or "",
                          re.I)
    for p in _proper(text or ""):
        words = p.split()
        if len(p) <= 2 or p in out or NOT_PERSON.search(p) or _is_place(p):
            continue
        at_start = re.search(r"(^|[.!?]\s+)" + re.escape(words[0]) + r"\b", text or "")
        if len(words) == 1 and not personish:
            continue
        if len(words) == 1 and at_start and not re.search(r"\b" + re.escape(words[0]) + r"\s+(and|,)\s+[A-Z]",
                                                           text or ""):
            continue  # 'Photosynthesis turns...' (a capital only because it starts the sentence)
        if len(words) > 3:
            continue
        out.append(p)
    return out


def _places(text):
    from .commons import _proper
    return [p for p in _proper(text or "") if _is_place(p)][:4]


def _person_ok(o, text, said):
    label = str(o.get("label") or "")
    if label and _stems(label) & said:
        return True
    return bool(PEOPLE_WORDS.search(text) or _proper_names(text))


def fallback(text, caption="", env=None):
    """A scene made only from what the narration says."""
    said = _stems(f"{caption} {text}")
    objs = []
    names = [n for n in _proper_names(text) if not re.match(r"^(The|In|On|At|By|And|But)\b", n)][:2]
    # things the narration names that the kit has (whole words only)
    found = []
    for model, words in _model_words().items():
        if model in PEOPLE_MODELS or model in SYMBOLS:
            continue
        hit = [w for w in words if len(w) >= 3 and w in said]
        if hit:
            pos = min(text.lower().find(w) for w in hit if text.lower().find(w) >= 0) if any(
                text.lower().find(w) >= 0 for w in hit) else 999
            found.append((pos, model))
    found = [m for _, m in sorted(found)][:3 - min(2, len(names))]
    for k, m in enumerate(found):
        objs.append({"model": m, "where": ["center", "right", "left"][k % 3]})
    for k, n in enumerate(names):
        objs.append({"model": "person", "where": ["left", "right"][k % 2], "label": n,
                     "action": "talk" if len(names) == 2 else "none",
                     **({"to": names[1 - k]} if len(names) == 2 else {})})
    if len(_places(text)) >= 2 and not names:
        return {"type": "globe", "places": _places(text)}
    if not objs and _places(text):
        return {"type": "globe", "places": _places(text)}
    if not objs:
        year = re.search(r"\b(1[0-9]{3}|20[0-9]{2})\b", text or "")
        if year:
            objs.append({"model": "text", "text": year.group(0), "where": "center"})
        elif PEOPLE_WORDS.search(text or ""):
            objs.append({"model": "person", "where": "center", "action": "talk"})
    if not objs:
        from .commons import _terms
        words = [w for w in re.findall(r"[A-Za-z0-9'’-]+", caption or "") if len(w) > 2][:3] or _terms(text)[:3]
        return {"type": "title", "text": " ".join(words) or "…", "models": []}
    return {"type": "world", "env": env or pick_env(text, caption) or "studio", "objects": _figures(objs, text or "")}


def pick_env(text, caption=""):
    said = _stems(f"{caption} {text}")
    best, score = None, 0
    for env, words in ENV_WORDS.items():
        s = len(set(words.split()) & said)
        if s > score:
            best, score = env, s
    return best


def _env_fits(env, said):
    if env in NEUTRAL_ENVS:
        return True
    words = set(ENV_WORDS.get(env, "").split()) | set(env.split("_"))
    return bool(words & said)


def fix_scene(slide, prev=None, same_section=False, topic=""):
    """Returns a fixed copy of slide['scene'] (and notes what changed in scene['_fixed'])."""
    sc = copy.deepcopy(slide.get("scene") or {})
    text = f"{slide.get('caption', '')} {slide.get('narration', '')}"
    said = _stems(text)
    kind = sc.get("type", "world")
    prev_env = ((prev or {}).get("scene") or {}).get("env") if same_section else None
    notes = []
    if kind == "world":
        keep, symbols = [], 0
        for o in sc.get("objects") or []:
            if not isinstance(o, dict):
                continue
            raw = str(o.get("model") or "")
            if raw == "text":
                if str(o.get("text") or "").lower() in text.lower():
                    keep.append(o)
                else:
                    notes.append(f"dropped 3D text '{o.get('text')}'")
                continue
            model = MD.resolve(raw) or raw.lower().replace(" ", "_")
            if model in PEOPLE_MODELS:
                ok = _person_ok(o, text, said)
            else:
                ok = _named(raw, model, said) or bool(o.get("label") and _stems(o["label"]) & said
                                                      and len(_stems(o["label"]) & said) >= 1
                                                      and model not in SYMBOLS)
                if ok and model in SYMBOLS:
                    symbols += 1
                    ok = symbols <= 1
            if ok:
                keep.append(o)
            else:
                notes.append(f"dropped {raw}")
        if len(keep) > 4:
            keep = keep[:4]
        env = sc.get("env") or "studio"
        if not _env_fits(env, said):
            new = pick_env(text) or (prev_env if prev_env else "studio")
            if new != env:
                notes.append(f"setting {env} -> {new}")
            env = new
        elif prev_env and env != prev_env and env in NEUTRAL_ENVS and prev_env not in NEUTRAL_ENVS:
            env = prev_env  # same place, same section
        if not keep:
            fb = fallback(slide.get("narration", ""), slide.get("caption", ""), env)
            fb.update({k: sc[k] for k in ("camera",) if k in sc and fb.get("type") == "world"})
            fb["_fixed"] = notes + ["rebuilt from the narration"]
            return fb
        sc["objects"], sc["env"] = _figures(keep, text), env
    elif kind == "compare":
        items = [it for it in sc.get("items") or [] if isinstance(it, dict)]
        good = [it for it in items if _named(it.get("label") or it.get("model") or "", MD.resolve(
            str(it.get("model") or "")) or "", said) or (it.get("label") and _stems(it["label"]) & said)]
        if len(good) < 2:
            return dict(fallback(slide.get("narration", ""), slide.get("caption", ""), prev_env),
                        _fixed=["comparison of things the narration doesn't compare"])
        sc["items"] = good
    elif kind == "big_number":
        num = re.sub(r"[^0-9.]", "", str(sc.get("number") or ""))
        if num and num not in re.sub(r"[,]", "", text):
            return dict(fallback(slide.get("narration", ""), slide.get("caption", ""), prev_env),
                        _fixed=["number not in the narration"])
        if sc.get("model"):
            m = MD.resolve(str(sc["model"])) or str(sc["model"])
            if not _named(sc["model"], m, said):
                sc.pop("model")
    elif kind == "title":
        models = [m for m in sc.get("models") or [] if _named(m, MD.resolve(str(m)) or str(m), said)]
        sc["models"] = models[:2]
    elif kind == "process":
        for st in sc.get("steps") or []:
            if isinstance(st, dict) and st.get("model"):
                m = MD.resolve(str(st["model"])) or str(st["model"])
                if not (_named(st["model"], m, said) or _named(st["model"], m, _stems(st.get("label", "")))):
                    st.pop("model")
    elif kind == "timeline":
        for ev in sc.get("events") or []:
            if isinstance(ev, dict) and ev.get("model"):
                m = MD.resolve(str(ev["model"])) or str(ev["model"])
                if not (_named(ev["model"], m, said) or _named(ev["model"], m, _stems(ev.get("label", "")))):
                    ev.pop("model")
    if notes:
        sc["_fixed"] = notes
    return sc


FEMALE = set("""mary anna emma olivia ava sophia isabella mia amelia harper evelyn abigail emily elizabeth sofia
ella madison scarlett victoria aria grace chloe camila penelope riley layla lillian nora zoey hannah lily
eleanor ellie natalie leah hazel violet aurora savannah audrey brooklyn bella claire skylar lucy paisley anna
caroline sarah jessica jennifer linda susan karen nancy lisa betty margaret sandra ashley kimberly donna michelle
dorothy carol amanda melissa deborah stephanie rebecca laura sharon cynthia kathleen amy shirley angela helen
brenda pamela nicole samantha katherine christine debra rachel catherine carolyn janet ruth maria heather diane
virginia julie joyce victoria kelly christina joan evelyn lauren judith megan cheryl andrea hannah martha jacqueline
frances gloria ann teresa kathryn sara janice jean alice madison doris abigail julia judy grace denise amber
marilyn beverly danielle theresa sophia marie diana brittany natalie isabella charlotte rose alexis kayla
catherine kate taylor beyonce rihanna oprah marie cleopatra queen princess lady mrs ms miss madame
""".split())


def _figures(objs, text):
    """Faceless 'person' tokens become real figures (with arms, poses and gestures): a woman when the label is a
    woman's name or the narration says 'she'/'her' about one person, otherwise a man. Several people get
    different colours."""
    colors = ["#457b9d", "#e76f51", "#2a9d8f", "#6a4c93", "#fb8500"]
    she = bool(re.search(r"\b(she|her|hers|herself)\b", text, re.I))
    people = [o for o in objs if (MD.resolve(str(o.get("model") or "")) or "") == "person"]
    kid = re.search(r"\b(boy|girl|kid|child|son|daughter|(\w+[- ])?years?[- ]old)\b", text, re.I)
    young = kid and not re.search(r"\b(\d{2,}|twenty|thirty|forty|fifty|sixty|seventy|eighty)[- ]years?[- ]old",
                                  text, re.I)
    for k, o in enumerate(people):
        first = str(o.get("label") or "").split(" ")[0].lower()
        woman = first in FEMALE or (she and len(people) == 1)
        o["model"] = "child" if (young and len(people) == 1) else "woman" if woman else "man"
        if len(people) > 1 and not o.get("color"):
            o["color"] = colors[k % len(colors)]
    talkers = [o for o in objs if o.get("action") == "talk" and o.get("model") in PEOPLE_MODELS | {"man", "woman",
                                                                                              "child"}]
    if len(talkers) == 2:  # two people talking stand together in front; everything else goes behind them
        talkers[0]["where"], talkers[1]["where"] = "front_left", "front_right"
        for o in objs:
            if o not in talkers:
                o["where"] = "back"
    return objs


def fix_all(slides, topic="", log=None):
    """Fix every slide's scene in order (settings carry over within a section)."""
    changed = 0
    prev = None
    for s in slides:
        if not isinstance(s.get("scene"), dict) or s.get("_scene_own"):
            prev = s
            continue
        same = prev is not None and prev.get("section") == s.get("section")
        new = fix_scene(s, prev, same, topic)
        if new.get("_fixed"):
            changed += 1
        new.pop("_fixed", None)
        s["scene"] = new
        prev = s
    if log and changed:
        log(f"  tidied {changed} scene(s) so they show what the narration says")
    return slides
