"""Make every 3D scene match what the narration says, and fit the video as a whole.

The writer (a local AI model) often adds things that aren't in the narration: a lightbulb "for the idea", a
castle because the setting was 'history', a robot for no reason, a different setting every slide. This pass runs
after the scenes are written. It first works out, once per video:
- the THEME (themes.py): Christmas, space, ancient Egypt, ... -> settings, weather and themed props;
- the SUBJECT: the main thing the video is about, from the title (a volcano, the Titanic -> a ship, pizza, a bee,
  the Great Wall), and the place it lives (a volcano -> volcanic land, a ship -> the ocean);
- the CAST: people the video names (Kevin, Harry, Marv), so later slides recognise them by first name.
Then for every slide:
- an object stays only when the narration names it (or a word for it: "jet" -> plane); symbol props
  (lightbulb, trophy...) only when that word is said, at most one; people only when the narration is about
  someone, and a role figure (scientist, astronaut...) only when that role is said;
- slides set long ago (Pompeii in 79, ancient Rome) get no skyscrapers, cars or computers;
- the setting: a place the narration names (in the theme's version: a city at Christmas is snowy), else the
  section's setting, else the theme's or the subject's setting, else a studio; no houses inside rooms;
- a slide with people but no things gets the video's subject ("She left Southampton..." -> the ship);
- charts, big numbers ("three billion", "about half"), comparisons and globes are checked against the narration;
- when nothing fitting is left, the scene is built from the narration: the things and people it names, the
  subject, the places on a globe, a year, or the headline in 3D. Never a random prop.
"""
import copy
import re

from . import models as MD

PEOPLE_MODELS = {"person", "people", "man", "woman", "walker", "runner", "waver", "scientist", "teacher",
                 "child", "astronaut", "doctor", "worker", "uniformed", "crowd"}
FIGURES = PEOPLE_MODELS | {"man", "woman", "child"}
SYMBOLS = {"lightbulb", "question", "exclamation", "checkmark", "gear", "target", "trophy", "magnifier", "star",
           "heart", "shield", "key", "lock", "hourglass", "clock", "arrow", "arrow_up", "arrow_down", "warning",
           "cross", "dice", "crown", "money", "money_bag", "coin", "coins", "signpost", "whiteboard", "chess",
           "cube", "sphere"}
PEOPLE_WORDS = re.compile(
    r"\b(he|she|him|her|his|people|person|man|men|woman|women|family|families|kid|kids|boy|"
    r"girl|child|children|parents?|mother|father|mom|dad|brother|sister|friends?|crowd|audience|fans?|workers?|"
    r"scientists?|doctors?|teachers?|students?|actors?|actress|director|crew|team|soldiers?|police|officers?|"
    r"burglars?|thieves|thief|king|queen|president|leader|astronauts?|pilots?|farmers?|kings?|citizens?|"
    r"residents?|neighbou?rs?|visitors?|tourists?|player|players|singer|band|guards?|passengers?|immigrants?|"
    r"miners?|prisoners?|beekeepers?|lookouts?|sailors?|americans?)\b", re.I)
# role figures: only when the narration says the role
ROLES = {"uniformed": "soldier soldiers guard guards police officer officers army troops lookout lookouts sailor "
                      "sailors captain crew",
         "worker": "worker workers farmer farmers builder builders miner miners laborer laborers prisoners "
                   "beekeeper beekeepers",
         "scientist": "scientist scientists researcher researchers chemist physicist inventor",
         "doctor": "doctor doctors nurse nurses surgeon",
         "teacher": "teacher teachers professor",
         "astronaut": "astronaut astronauts cosmonaut",
         "crowd": "crowd crowds tourists passengers fans audience immigrants visitors spectators protesters"}

# extra words that mean a model (on top of the model's own name and the kit's aliases)
MODEL_WORDS = {
    "plane": "plane planes jet jets airliner airplane aircraft flight flights flew flying airport",
    "car": "car cars drive drove driving vehicle vehicles automobile taxi",
    "police_car": "cop cops squad",
    "house": "house houses home homes mansion cottage",
    "building": "building buildings office offices hotel bank headquarters",
    "skyscraper": "skyscraper skyscrapers downtown",
    "tree": "tree trees oak",
    "pine": "pine pines fir",
    "ship": "ship ships boat boats vessel sailed ferry liner titanic lifeboat lifeboats",
    "train": "train trains railway railroad locomotive",
    "rocket": "rocket rockets liftoff",
    "money": "money cash dollars",
    "coins": "coins coin",
    "computer": "computer computers pc",
    "phone": "phone phones smartphone iphone",
    "tv": "tv television broadcast",
    "school": "school schools",
    "hospital": "hospital hospitals",
    "church": "church churches cathedral chapel",
    "castle": "castle castles palace",
    "temple": "temple temples shrine",
    "dog": "dog dogs puppy",
    "cat": "cat cats kitten",
    "horse": "horse horses",
    "bird": "bird birds pigeon pigeons",
    "fire": "fire fires flames burning burned smoke blowtorch",
    "fence": "fence fences",
    "streetlamp": "streetlight lamp",
    "book": "book books novel ledger",
    "globe": "globe planet countries",
    "earth": "earth",
    "clock": "clock clocks",
    "hourglass": "hourglass countdown",
    "trophy": "trophy award awards oscar oscars prize",
    "lightbulb": "lightbulb bulb",
    "question": "question mystery",
    "key": "key keys",
    "lock": "lock locked locks",
    "flag": "flag flags",
    "mountain": "mountain mountains peak",
    "volcano": "volcano volcanoes eruption erupted erupts vesuvius etna magma lava",
    "bridge": "bridge bridges",
    "truck": "truck trucks van vans lorry delivery",
    "bus": "bus buses",
    "robot": "robot robots",
    "dinosaur": "dinosaur dinosaurs",
    "heart_organ": "cardiac heartbeat organ organs",
    "star": "star stars",
    "flower": "flower flowers blossom blossoms pollen nectar",
    "bee": "bee bees honeybee honeybees hive hives",
    "beehive": "hive hives beehive colony colonies",
    "iceberg": "iceberg icebergs",
    "great_wall": "wall walls watchtower watchtowers",
    "pizza": "pizza pizzas margherita pepperoni",
    "bitcoin": "bitcoin bitcoins crypto cryptocurrency blockchain",
    "christmas_tree": "ornaments ornament",
    "presents": "presents gifts",
    "present": "present gift",
}
# words that usually mean something else ("heart" = feelings, "world" in "World War")
NOT_NAMING = {"heart_organ": "heart", "heart": "heart", "key": "key", "star": "star stars", "cell": "cell",
              "chip": "chip", "server": "server", "target": "target", "crown": "crown", "rock": "rock",
              "arrow_up": "up", "arrow_down": "down", "globe": "world", "road": "street streets food",
              "lightbulb": "idea invented invention", "phone": "call called", "castle": "fortress",
              "police_car": "car police", "magnifier": "glass", "wind_turbine": "wind", "water_drop": "water",
              "money_bag": "bag", "solar_panel": "panel", "iron_tower": "iron", "traffic_light": "light",
              "snowflake": "winter", "coins": "gold", "house_xmas": "house"}
MULTI = {}  # model -> words that must ALL be said ("great wall", "christmas tree")

ENV_WORDS = {
    "grass": "grass meadow field fields countryside",
    "park": "park parks bench",
    "forest": "forest forests woods",
    "jungle": "jungle rainforest tropical amazon",
    "farm": "farm farms barn cows crops harvest",
    "city": "city cities street streets town downtown chicago york london paris tokyo naples urban airport",
    "moon": "moon lunar apollo",
    "mars": "mars martian",
    "desert": "desert deserts sahara dunes",
    "egypt": "egypt egyptian pharaoh pharaohs pyramid pyramids",
    "beach": "beach beaches coast shore",
    "ocean": "ocean oceans sea seas sailed voyage atlantic pacific board",
    "underwater": "underwater reef coral seabed depths wreck",
    "snow": "snow snowy winter ice arctic antarctic",
    "mountains": "mountain mountains valley alps himalaya",
    "volcanic": "volcano volcanic lava eruption erupts erupted magma",
    "space": "space orbit galaxy galaxies universe cosmos",
    "room": "room indoors kitchen bedroom attic basement",
    "classroom": "classroom lesson",
    "lab": "lab laboratory experiment chemistry",
    "office": "office offices company",
    "savanna": "savanna africa african safari",
    "history": "ancient medieval knights roman romans",
    "blueprint": "blueprint engineering",
}
NEUTRAL_ENVS = {"studio", "white", "dark", "blueprint"}
INDOOR_ENVS = {"room", "xmas_room", "office", "lab", "classroom"}
SPECIAL_ENVS = {"space", "moon", "mars", "underwater", "volcanic"}  # a one-off: doesn't carry to the next slide
MODERN = {"skyscraper", "building", "car", "bus", "truck", "plane", "helicopter", "computer", "laptop", "phone",
          "tv", "robot", "server", "chip", "satellite", "rocket", "police_car", "traffic_light", "streetlamp",
          "train", "bitcoin", "solar_panel", "wind_turbine", "factory"}
SUBJECT_ENV = {"volcano": "volcanic", "ship": "ocean", "iceberg": "ocean", "whale": "ocean", "fish": "underwater",
               "bee": "grass", "beehive": "grass", "flower": "grass", "great_wall": "mountains", "pyramid": "egypt",
               "pyramids": "egypt", "castle": "history", "temple": "history", "dinosaur": "jungle",
               "penguin": "snow", "elephant": "savanna", "cow": "farm", "horse": "farm", "tree": "forest",
               "rocket": "space", "satellite": "space", "astronaut": "moon", "lander": "moon", "planet": "space",
               "mars": "mars", "moon": "space", "house": "grass", "lighthouse": "beach", "palm": "beach",
               "mountain": "mountains", "train": "city", "car": "city", "plane": "city", "skyscraper": "city"}

# what naturally belongs in a setting: the writer's pick is kept there even when the narration uses other words
# ("two of them stepped onto the Moon" -> the lander, the astronaut and the flag stay)
BELONGS = {"moon": "lander astronaut flag rocket crater rock moon", "mars": "rover robot rock astronaut lander",
           "space": "planet satellite rocket astronaut comet sun moon earth black_hole star",
           "ocean": "ship whale fish iceberg lighthouse island", "underwater": "fish whale ship anchor",
           "beach": "palm lighthouse ship", "volcanic": "volcano rock", "snow": "pine snowman penguin tent",
           "xmas_town": "christmas_tree snowman house_xmas presents present", "xmas_room":
           "christmas_tree presents present fire", "winter_city": "car bus building", "history": "castle temple",
           "egypt": "pyramid pyramids camel", "savanna": "elephant", "farm": "cow horse barn windmill fence",
           "city": "car bus building skyscraper streetlamp traffic_light", "lab": "flask microscope scientist",
           "classroom": "teacher whiteboard book", "office": "computer laptop desk worker",
           "forest": "tree pine tent", "jungle": "dinosaur", "mountains": "mountain"}

NUM_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
             "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40,
             "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100, "half": 50,
             "quarter": 25, "third": 33, "dozen": 12}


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
    """{model: set of single words that name it}. Two-word names ('great_wall') must be said in full (MULTI)."""
    global _REVERSE
    if _REVERSE is None:
        rev = {}
        for k in MD.MODELS:
            parts = k.split("_")
            rev[k] = {k.replace("_", "")} | (set(parts) if len(parts) == 1 else set())
            if len(parts) > 1:
                MULTI[k] = [tuple(parts)]
        from .commons import ABSTRACT, GENERIC_TOPIC
        abstract = ABSTRACT | GENERIC_TOPIC | {"science", "knowledge", "learning", "education", "study", "studies",
                                               "reading", "literature", "economy", "finance", "business",
                                               "transport", "shipping", "medicine", "health", "nature", "weather",
                                               "religion", "faith", "art", "culture", "news", "media", "space",
                                               "launch", "startup", "ocean", "world", "city", "office", "home"}
        for alias, target in MD.ALIASES.items():
            if target not in rev or target in SYMBOLS or alias in abstract:  # metaphors are not naming words
                continue
            parts = alias.split("_")
            if len(parts) == 1:
                rev[target].add(alias)
            else:
                MULTI.setdefault(target, []).append(tuple(parts))
        for k, words in MODEL_WORDS.items():
            if k in rev:
                rev[k] |= set(words.split())
        for k, words in NOT_NAMING.items():
            if k in rev:
                rev[k] -= set(words.split())
        _REVERSE = rev
    return _REVERSE


def _says_model(model, said):
    words = _model_words().get(model) or set()
    if words & said:
        return True
    return any(all(p in said for p in ph) for ph in MULTI.get(model, []))


def _named(raw, model, said):
    """Does the narration name this object?"""
    raw_words = [w for w in re.findall(r"[a-z0-9]+", str(raw).lower()) if len(w) >= 3]
    if raw_words and any(w in said or _stems(w) & said for w in raw_words[-1:]):  # the head noun ("red car")
        return True
    return _says_model(model, said)


NOT_PERSON = re.compile(
    r"\b(empire|kingdom|republic|states|union|nations?|company|corporation|inc|university|college|school|church|"
    r"river|ocean|sea|lake|mountains?|mount|mt|cape|bay|gulf|port|island|islands|street|avenue|city|county|"
    r"province|war|revolution|dynasty|age|era|period|act|treaty|bank|party|army|navy|force|team|club|league|"
    r"museum|park|bridge|tower|house|hall|palace|castle|station|airport|hotel|festival|award|awards|day|"
    r"christmas|easter|monday|tuesday|wednesday|thursday|friday|saturday|sunday|january|february|march|april|"
    r"may|june|july|august|september|october|november|december|god|internet|google|apple|microsoft|amazon|"
    r"netflix|disney|nasa|wall|ring|fire|great|pacific|atlantic|titanic|bitcoin|margherita pizza)\b", re.I)


def _is_place(name):
    try:
        from .earth import find_place
        return bool(find_place(name))
    except Exception:
        return False


def _proper_names(text, cast=()):
    """Names in the narration that look like people: two or three capitalised words ('Joe Pesci'), a name the
    video already used for a person (cast), or one the narration treats as a person (said/played/his/her...);
    never places, companies, eras, events or landmarks."""
    from .commons import _proper
    out = []
    personish = re.search(r"\b(he|she|his|her|him|they|them|said|says|played|plays|starred|directed|wrote|"
                          r"invented|born|died|married|named|forget|forgot|meets?|met|asked|told|"
                          r"years?[- ]old|boy|girl|kid|mr|mrs|ms|dr|son|daughter|wife|husband)\b", text or "",
                          re.I)
    strong = re.search(r"\b(said|says|played|plays|starred|directed|wrote|born|died|married|named|met|asked|"
                       r"told|years?[- ]old|mr|mrs|ms|dr|his son|her son|his wife|her husband)\b", text or "", re.I)
    castl = {c.lower() for c in cast} | {c.split()[0].lower() for c in cast}
    for p in _proper(text or ""):
        p = re.sub(r"^(Queen|King|President|Saint|St|Sir|Lady|Lord|Captain|Dr|Mr|Mrs|Ms)\s+", lambda m: m.group(0),
                   p)
        words = p.split()
        if len(p) <= 2 or p in out or NOT_PERSON.search(p) or _is_place(p) or len(words) > 3 or \
                any(w.lower() in _UNITS or w.lower() in _SCALES or w[:1].isdigit() for w in words):
            continue  # 'Saturn Five' is a rocket
        if p.lower() in castl:
            out.append(p)
            continue
        at_start = re.search(r"(^|[.!?]\s+)" + re.escape(words[0]) + r"\b", text or "")
        if re.search(r"\b(New|Saint|San|Santa|Los|Las|Fort|Port|North|South|East|West|Upper|Lower)\s+"
                     + re.escape(p), text or ""):
            continue  # 'York' in 'New York'
        if len(words) == 1 and not (strong or re.search(r"\b" + re.escape(p) + r"\s+(and|,)\s+[A-Z]", text or "")):
            continue
        if len(words) == 1 and at_start and not re.search(r"\b" + re.escape(words[0]) + r"\s+(and|,)\s+[A-Z]",
                                                           text or ""):
            continue  # 'Photosynthesis turns...' (a capital only because it starts the sentence)
        out.append(p)
    # 'Queen Margherita' and 'Margherita': keep the longer one
    return [p for p in out if not any(p != q and p in q for q in out)]


def _places(text):
    from .commons import _proper
    out = []
    for p in _proper(text or ""):
        if _is_place(p) and p not in out:
            out.append(p)
    return out[:4]


def _ancient(text):
    """Is this slide set before the modern age? (Pompeii in 79, Rome, the pharaohs, medieval knights)"""
    t = text or ""
    if re.search(r"\b(ancient|roman|romans|medieval|pharaohs?|bc|bce|b\.c\.|knights?|vikings?|spartans?|"
                 r"dynasty|emperor|centuries ago|thousands of years)\b", t, re.I):
        return True
    for m in re.finditer(r"\b(?:in|year|around|by)\s+(?:the\s+year\s+)?(\d{1,4})\b(?!\s*(?:%|percent|people|"
                         r"million|thousand|km|kilometers|miles|feet|meters|degrees))", t, re.I):
        y = int(m.group(1))
        if 1 <= y < 1750:
            return True
    m = re.search(r"\bin the (\d{3,4})s\b", t)
    return bool(m and int(m.group(1)) < 1750)


_UNITS = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
          "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
          "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40,
          "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
_SCALES = {"hundred": 100, "thousand": 1000, "million": 10 ** 6, "billion": 10 ** 9, "trillion": 10 ** 12}


def _spoken_numbers(text):
    """'one hundred and ten' -> 110, 'ninety three' -> 93, 'sixty thousand' -> 60000."""
    out, cur, total, on = [], 0, 0, False
    for w in re.findall(r"[a-z]+", (text or "").lower()) + ["."]:
        if w in _UNITS:
            cur += _UNITS[w]
            on = True
        elif w in _SCALES and on:
            if w == "hundred":
                cur *= 100
            else:
                total += cur * _SCALES[w]
                cur = 0
        elif w in ("and", "a") and on:
            continue
        else:
            if on:
                out.append(total + cur)
            cur, total, on = 0, 0, False
    return out


def _num_tokens(text):
    """Every number in the text, with trailing zeros dropped ('60,000' -> '6', 'sixty thousand' -> '6',
    'about half' -> '5')."""
    out = set()
    for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text or ""):
        n = n.replace(",", "")
        out.add(n.split(".")[0].rstrip("0") or "0")
        out.add(n.replace(".", "").rstrip("0") or "0")
    for w in re.findall(r"[a-z]+", (text or "").lower()):
        if w in NUM_WORDS:
            out.add(str(NUM_WORDS[w]).rstrip("0") or "0")
    for n in _spoken_numbers(text):
        out.add(str(n).rstrip("0") or "0")
    return out


def _number_said(number, text):
    digits = re.sub(r"[^0-9.]", "", str(number or ""))
    if not digits:
        return True
    key = digits.replace(".", "").rstrip("0") or "0"
    whole = digits.split(".")[0].rstrip("0") or "0"
    toks = _num_tokens(text)
    return key in toks or whole in toks


# ---------------------------------------------------------------- the video as a whole
class Video:
    """What the whole video is about: theme, subject (+ its setting), the people it names."""

    def __init__(self, slides, topic="", theme=None):
        self.theme = theme
        self.topic = topic or ""
        self.subject, self.subject_raw = self._subject(topic, slides)
        self.subject_env = SUBJECT_ENV.get(self.subject) if self.subject else None
        self.cast = {}  # label -> figure model ('Kevin' -> child)

    @staticmethod
    def _subject(topic, slides):
        """The main thing in the title: a kit model ('How Volcanoes Work' -> volcano, 'The Titanic' -> ship),
        else one concrete noun the 3D library / Poly Pizza can look up ('octopus')."""
        said = _stems(topic)
        best = None
        for model in _model_words():
            if model in PEOPLE_MODELS or model in SYMBOLS:
                continue
            if _says_model(model, said):
                pos = min([topic.lower().find(w) for w in (_model_words()[model] | {model.replace("_", " ")})
                           if topic.lower().find(w) >= 0] or [999])
                mlen = len(MULTI.get(model, [()])[0]) if model in MULTI else 1
                cand = (-mlen, pos, model)
                if best is None or cand < best:
                    best = cand
        if best:
            return best[2], None
        from .commons import _terms, GENERIC_TOPIC
        words = [w for w in _terms(topic) if w.lower() not in GENERIC_TOPIC and not w[:1].isupper() or
                 (w[:1].isupper() and w.lower() not in GENERIC_TOPIC and len(_terms(topic)) == 1)]
        words = [w for w in words if w.lower() not in ("work", "works", "matter", "matters", "explained", "why",
                                                       "how", "making", "history")]
        if len(words) == 1 and len(words[0]) >= 4:
            return None, words[0].lower()
        return None, None

    def subject_obj(self, env=None):
        if self.subject:
            m = self.subject
            if self.theme and m in self.theme.get("swap", {}):
                m = self.theme["swap"][m]
            if env in INDOOR_ENVS and m in ("house", "house_xmas", "building", "skyscraper", "great_wall", "ship",
                                            "volcano", "iceberg"):
                return None
            return {"model": m, "where": "center"}
        if self.subject_raw:
            return {"model": self.subject_raw, "where": "center"}
        return None


def _no_water_walkers(objs, env):
    """Nobody stands on the open sea: on the ocean / under water, people are left out (they're on the ship)."""
    if env not in ("ocean", "underwater"):
        return objs
    rest = [o for o in objs if (MD.resolve(str(o.get("model") or "")) or o.get("model")) not in FIGURES]
    return rest or objs


def _role_for(text):
    said = _stems(text)
    for role, words in ROLES.items():
        if role != "crowd" and set(words.split()) & said:
            return role
    return None


def _fix_people(objs, text, said, env=None):
    """A role figure only when its role is said (or it belongs in the setting: an astronaut on the Moon);
    otherwise the role the narration names, or a plain figure."""
    for o in objs:
        m = MD.resolve(str(o.get("model") or "")) or ""
        if m in BELONGS.get(env or "", "").split():
            continue
        if m in ROLES and m != "crowd" and not (set(ROLES[m].split()) & said):
            o["model"] = _role_for(text) or "person"
        if m == "crowd" and not (set(ROLES["crowd"].split()) & said) and not PEOPLE_WORDS.search(text):
            o["model"] = "person"
    return objs


def _named_things(text, env=None, video=None, old=False):
    """Kit things the narration names, in the order it names them (themed, no houses indoors)."""
    said = _stems(text)
    theme = (video.theme if video else None) or {}
    found = []
    low = (text or "").lower()
    for model in _model_words():
        if model in PEOPLE_MODELS or model in SYMBOLS or (old and model in MODERN) or (env and model in env):
            continue  # (the Moon on the Moon, a volcano on volcanic ground is fine: 'volcano' isn't 'volcanic')
        if _says_model(model, said):
            pos = min([low.find(w) for w in _model_words()[model] if low.find(w) >= 0] or [999])
            found.append((pos, model))
    found = list(dict.fromkeys(theme.get("swap", {}).get(m, m) for _, m in sorted(found)))
    if env in INDOOR_ENVS:
        found = [m for m in found if m not in ("house", "house_xmas", "building", "skyscraper")]
    return found


def fallback(text, caption="", env=None, video=None, theme=None):
    """A scene made only from what the narration says (and the video's subject)."""
    video = video or Video([], "", theme)
    theme = theme or video.theme
    said = _stems(f"{caption} {text}")
    old = _ancient(text)
    objs = []
    names = [n for n in _proper_names(text, video.cast) if not re.match(r"^(The|In|On|At|By|And|But)\b", n)][:2]
    found = _named_things(f"{caption} {text}" if False else text, env, video, old)[:3 - min(2, len(names))]
    for k, m in enumerate(found):
        objs.append({"model": m, "where": ["center", "right", "left"][k % 3]})
    for k, n in enumerate(names):
        objs.append({"model": "person", "where": ["left", "right"][k % 2], "label": n,
                     "action": "talk" if len(names) == 2 else "none",
                     **({"to": names[1 - k]} if len(names) == 2 else {})})
    places = _places(text)
    if len(places) >= 2 and not names and not found:
        return {"type": "globe", "places": places}
    if not found:  # people but no things, or nothing: the video's subject
        sub = video.subject_obj(env)
        if sub and video.subject and video.subject in (env or ""):
            sub = None  # the Moon on the Moon
        if sub and not any(o["model"] == sub["model"] for o in objs):
            objs.insert(0, sub)
    if objs and not names:
        role = _role_for(text) or ("crowd" if set(ROLES["crowd"].split()) & said else None)
        if role and len(objs) < 4:
            objs.append({"model": role, "where": "left"})
    if not objs and places:
        return {"type": "globe", "places": places}
    if not objs:
        role = _role_for(text)
        if role or PEOPLE_WORDS.search(text or ""):
            objs.append({"model": role or "person", "where": "center", "action": "talk"})
    if not objs:
        year = re.search(r"\b(1[0-9]{3}|20[0-9]{2})\b", text or "")
        if year:
            objs.append({"model": "text", "text": year.group(0), "where": "center"})
    if not objs:
        from .commons import _terms
        words = [w for w in re.findall(r"[A-Za-z0-9'’-]+", caption or "") if len(w) > 2][:3] or _terms(text)[:3]
        if env and env not in NEUTRAL_ENVS:
            return {"type": "world", "env": env, "objects": [{"model": "text", "where": "center",
                                                               "text": " ".join(words) or "…"}]}
        return {"type": "title", "text": " ".join(words) or "…", "models": []}
    env = env or pick_env(text, caption) or video.subject_env or "studio"
    return {"type": "world", "env": env, "objects": _figures(_fix_people(objs, text, said, env), text or "",
                                                              video.cast)}


def pick_env(text, caption="", prefer=None):
    said = _stems(f"{caption} {text}")
    best, score = None, 0
    for env, words in ENV_WORDS.items():
        s = len(set(words.split()) & said)
        if s > score or (s == score and s > 0 and env == prefer):
            best, score = env, s
    if best == "city" and re.search(r"\b(night|midnight|evening)\b", text or "", re.I):
        best = "night_city"
    return best


def _env_fits(env, said):
    if env in NEUTRAL_ENVS:
        return True
    words = set(ENV_WORDS.get(env, "").split()) | set(env.split("_"))
    return bool(words & said)


def _choose_env(sc_env, text, said, prev_env, video):
    """The slide's setting (see the module notes)."""
    from . import themes
    theme = video.theme
    env = sc_env or "studio"
    explicit = env not in NEUTRAL_ENVS and _env_fits(env, said)
    if not explicit:
        named = pick_env(text, prefer=video.subject_env)
        if named:
            env, explicit = named, True
    carry = prev_env if prev_env and prev_env not in SPECIAL_ENVS else None
    if not explicit:
        if theme and themes.indoor(text):
            env = theme["indoor"]
        elif carry:
            env = carry
        elif theme:
            env = theme["outdoor"]
        elif video.subject_env:
            env = video.subject_env
        else:
            env = "studio"
    elif theme and themes.indoor(text) and env in ("room", "studio"):
        env = theme["indoor"]
    if theme:
        env = theme.get("env_map", {}).get(env, env) or env
    if _ancient(text) and env in ("city", "night_city", "winter_city", "office", "skyscraper"):
        env = "history"
    return env


def fix_scene(slide, prev=None, same_section=False, topic="", theme=None, video=None):
    """Returns a fixed copy of slide['scene'] (and notes what changed in scene['_fixed'])."""
    video = video or Video([], topic, theme)
    sc = copy.deepcopy(slide.get("scene") or {})
    text = f"{slide.get('caption', '')}. {slide.get('narration', '')}"
    said = _stems(text)
    kind = sc.get("type", "world")
    prev_env = ((prev or {}).get("scene") or {}).get("env") if same_section else None
    old = _ancient(text)
    notes = []
    if kind == "world":
        env = _choose_env(sc.get("env"), text, said, prev_env, video)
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
                label = str(o.get("label") or "")
                ok = bool(label and _stems(label) & said) or bool(PEOPLE_WORDS.search(text) or
                                                                   _proper_names(text, video.cast))
                if not ok and model in BELONGS.get(env, "").split():
                    ok = True  # an astronaut on the Moon, even if the narration says 'two of them'
            else:
                ok = (_named(raw, model, said) or model in BELONGS.get(env, "").split()) and not (
                    old and model in MODERN)
                if ok and model in SYMBOLS:
                    symbols += 1
                    ok = symbols <= 1
                if ok and env in INDOOR_ENVS and model in ("house", "house_xmas", "building", "skyscraper"):
                    ok = False  # the house is where we are, not a thing in the room
            if ok:
                keep.append(o)
            else:
                notes.append(f"dropped {raw}")
        if video.theme:  # themed versions of things: a house at Christmas has lights, a tree is a Christmas tree
            for o in keep:
                m = MD.resolve(str(o.get("model") or "")) or ""
                if m in video.theme.get("swap", {}):
                    o["model"] = video.theme["swap"][m]
        seen, uniq = set(), []
        for o in keep:  # the same thing twice ('house' and 'home') -> once
            key = (o.get("model"), o.get("label"), o.get("text"))
            if key not in seen:
                seen.add(key)
                uniq.append(o)
        keep = uniq[:4]
        sub = video.subject_obj(env)
        writer_things = [o for o in keep if (MD.resolve(str(o.get("model") or "")) or o.get("model")) not in FIGURES]
        if writer_things and sub and video.subject and _says_model(video.subject, said) and \
                video.subject not in (env or "") and len(keep) < 3 and not any(
                (MD.resolve(str(o.get("model") or "")) or o.get("model")) in (video.subject, sub["model"])
                for o in keep):
            keep.insert(0, dict(sub))  # 'the magma' in a volcano video: show the volcano
            keep = keep[:4]
        things = [o for o in keep if (MD.resolve(str(o.get("model") or "")) or o.get("model")) not in FIGURES]
        if things:  # other things the narration names, and people it names, that the writer left out
            for m in _named_things(text, env, video, old):
                if len(keep) >= 4:
                    break
                if not any((MD.resolve(str(o.get("model") or "")) or o.get("model")) == m for o in keep):
                    keep.append({"model": m})
            have = {str(o.get("label") or "").lower() for o in keep}
            names = [n for n in _proper_names(slide.get("narration", ""), video.cast)
                     if n.lower() not in have][:max(0, min(2, 4 - len(keep)))]
            figs = [o for o in keep if (MD.resolve(str(o.get("model") or "")) or o.get("model")) in FIGURES]
            role = None if names or figs else _role_for(text) or (
                "crowd" if set(ROLES["crowd"].split()) & said else None)
            if role and len(keep) < 4:
                keep.append({"model": role})
            if names and not figs:
                for k, n in enumerate(names):
                    keep.append({"model": "person", "where": ["left", "right"][k % 2], "label": n,
                                 "action": "talk" if len(names) == 2 else "none",
                                 **({"to": names[1 - k]} if len(names) == 2 else {})})
        if not things:
            fb = fallback(slide.get("narration", ""), slide.get("caption", ""), env, video)
            if keep and fb.get("type") == "world":  # keep the writer's people (with their labels)
                labels = {o.get("label") for o in fb["objects"] if o.get("label")}
                fb["objects"] = [o for o in fb["objects"] if (MD.resolve(str(o.get("model") or "")) or
                                                              o.get("model")) not in FIGURES] + \
                    [o for o in keep if o.get("label") not in labels or not o.get("label")] + \
                    [o for o in fb["objects"] if o.get("label") and o.get("label") not in
                     {k.get("label") for k in keep}]
                fb["objects"] = _figures(_fix_people(fb["objects"][:4], text, said, fb.get("env")), text, video.cast)
            if fb.get("type") == "world":
                fb["objects"] = _no_water_walkers(fb["objects"], fb.get("env"))
            fb.update({k: sc[k] for k in ("camera",) if k in sc and fb.get("type") == "world"})
            fb["_fixed"] = notes + ["rebuilt from the narration"]
            return fb
        keep = _no_water_walkers(keep, env)
        if env in ("space", "moon", "mars") and any(o.get("action") == "launch" for o in keep):
            env = "grass" if not video.theme or video.theme.get("key") == "space" else env  # lift-off is from Earth
        sc["objects"], sc["env"] = _figures(_fix_people(keep, text, said, env), text, video.cast), env
    elif kind == "compare":
        items = [it for it in sc.get("items") or [] if isinstance(it, dict)]
        good = [it for it in items if _named(it.get("label") or it.get("model") or "", MD.resolve(
            str(it.get("model") or "")) or "", said) or (it.get("label") and _stems(it["label"]) & said)]
        if len(good) < 2:
            return dict(fallback(slide.get("narration", ""), slide.get("caption", ""),
                                 _choose_env(None, text, said, prev_env, video), video),
                        _fixed=["comparison of things the narration doesn't compare"])
        sc["items"] = good
    elif kind == "big_number":
        if not _number_said(sc.get("number"), text):
            return dict(fallback(slide.get("narration", ""), slide.get("caption", ""),
                                 _choose_env(None, text, said, prev_env, video), video),
                        _fixed=["number not in the narration"])
        if sc.get("model"):
            m = MD.resolve(str(sc["model"])) or str(sc["model"])
            if not _named(sc["model"], m, said):
                sub = video.subject_obj()
                sc["model"] = sub["model"] if sub else None
                if not sc["model"]:
                    sc.pop("model")
        else:
            sub = video.subject_obj()
            if sub:
                sc["model"] = sub["model"]
    elif kind == "globe":
        sc["places"] = list(dict.fromkeys(sc.get("places") or []))
    elif kind == "title":
        models = [m for m in sc.get("models") or [] if _named(m, MD.resolve(str(m)) or str(m), said)]
        sc["models"] = models[:2]
    elif kind in ("process", "timeline"):
        for st in sc.get("steps" if kind == "process" else "events") or []:
            if isinstance(st, dict) and st.get("model"):
                m = MD.resolve(str(st["model"])) or str(st["model"])
                if not (_named(st["model"], m, said) or _named(st["model"], m, _stems(st.get("label", "")))):
                    st.pop("model")
    elif kind in ("bar_chart", "pie_chart"):
        vals = [b.get("value") for b in sc.get("bars" if kind == "bar_chart" else "slices") or []
                if isinstance(b, dict)]
        if vals and sum(1 for v in vals if _number_said(v, text)) < max(1, (len(vals) + 1) // 2):
            return dict(fallback(slide.get("narration", ""), slide.get("caption", ""),
                                 _choose_env(None, text, said, prev_env, video), video),
                        _fixed=["chart numbers not in the narration"])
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
catherine kate taylor beyonce rihanna oprah marie cleopatra queen princess lady mrs ms miss madame ada
margherita elsa anne""".split())


def _figures(objs, text, cast=None):
    """Faceless 'person' tokens become real figures (with arms, poses and gestures): a woman when the label is a
    woman's name or the narration says 'she'/'her' about one person, a child when it's about a child, otherwise
    a man. Several people get different colours; two people talking stand together in front."""
    colors = ["#457b9d", "#e76f51", "#2a9d8f", "#6a4c93", "#fb8500"]
    she = bool(re.search(r"\b(she|her|hers|herself)\b", text, re.I))
    people = [o for o in objs if (MD.resolve(str(o.get("model") or "")) or "") == "person"]
    kid = re.search(r"\b(boy|girl|kid|child|son|daughter|(\w+[- ])?years?[- ]old)\b", text, re.I)
    young = kid and not re.search(r"\b(\d{2,}|twenty|thirty|forty|fifty|sixty|seventy|eighty)[- ]years?[- ]old",
                                  text, re.I)
    for k, o in enumerate(people):
        words = str(o.get("label") or "").split(" ")
        first = words[0].lower()
        woman = first in FEMALE or (she and len(people) == 1)
        o["model"] = "child" if (young and len(people) == 1) else "woman" if woman else "man"
        if cast and o.get("label") in cast and cast[o["label"]] in ("man", "woman", "child"):
            o["model"] = cast[o["label"]]  # the same person looks the same all video long
        if len(people) > 1 and not o.get("color"):
            o["color"] = colors[k % len(colors)]
    talkers = [o for o in objs if o.get("action") == "talk" and o.get("model") in FIGURES]
    if len(talkers) == 2:
        talkers[0]["where"], talkers[1]["where"] = "front_left", "front_right"
        for o in objs:
            if o not in talkers:
                o["where"] = "back"
    else:
        used = set()
        for o in objs:  # nobody on top of anybody
            w = o.get("where") or "center"
            if w in used:
                w = next(x for x in ("left", "right", "front_left", "front_right", "back", "back_left",
                                     "back_right") if x not in used)
            o["where"] = w
            used.add(w)
    return objs


def fix_all(slides, topic="", log=None, project=None):
    """Fix every slide's scene in order (settings carry over within a section, everything fits the video's
    theme and subject, people the video named are remembered)."""
    from . import themes
    proj = project if project is not None else {"title": topic, "topic": topic, "slides": slides}
    theme = themes.get(proj)
    video = Video(slides, topic or proj.get("title", ""), theme)
    if log and theme:
        log(f"  theme: {theme['label']}: settings and props follow it")
    changed = 0
    prev = None
    for s in slides:
        sc0 = s.get("scene") if isinstance(s.get("scene"), dict) else None
        if sc0 is None or s.get("_scene_own"):
            prev = s
            continue
        same = prev is not None and prev.get("section") == s.get("section")
        new = fix_scene(s, prev, same, topic, theme, video)
        if new.get("_fixed"):
            changed += 1
        new.pop("_fixed", None)
        s["scene"] = new
        for o in new.get("objects") or []:
            if o.get("label") and o.get("model") in FIGURES and o["label"] not in video.cast:
                video.cast[o["label"]] = o["model"]
        prev = s
    if log and changed:
        log(f"  tidied {changed} scene(s) so they show what the narration says")
    return slides
