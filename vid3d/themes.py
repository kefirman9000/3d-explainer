"""The world a whole video takes place in, so every slide fits it.

A video about Home Alone is a Christmas story: its outdoor slides should be a snowy street with lights, its
indoor slides a living room with a tree, houses get lights and snow, trees are Christmas trees. A video about
the Moon landing lives in space; one about the pharaohs in Egypt. The theme is worked out once from the title,
topic, description (and Wikidata's one-line description of the topic, when it's a film, book, etc.) and all the
narration, then sanity.py uses it on every slide.
"""
import re

THEMES = {
    "christmas": {
        "words": "christmas xmas santa claus holiday holidays december sleigh reindeer snowman ornaments presents "
                 "gifts mistletoe noel elf elves grinch carol carols stocking stockings nativity yuletide eve "
                 "chimney gingerbread nutcracker wreath",
        "outdoor": "xmas_town", "indoor": "xmas_room",
        "env_map": {"grass": "xmas_town", "park": "xmas_town", "city": "winter_city", "night_city": "winter_city",
                    "forest": "snow", "mountains": "snow", "farm": "snow", "room": "xmas_room", "snow": "xmas_town",
                    "studio": None},
        "swap": {"house": "house_xmas", "tree": "christmas_tree", "pine": "christmas_tree",
                 "present": "present", "money_bag": "presents"},
        "label": "Christmas",
    },
    "winter": {
        "words": "winter snow snowy ice icy frozen blizzard arctic antarctic antarctica polar ski skiing glacier "
                 "frost cold",
        "outdoor": "snow", "indoor": "room",
        "env_map": {"grass": "snow", "park": "snow", "forest": "snow", "city": "winter_city", "farm": "snow",
                    "mountains": "snow"},
        "swap": {"tree": "pine"}, "label": "Winter",
    },
    "space": {
        "words": "space nasa planet planets rocket orbit astronaut astronauts galaxy galaxies moon lunar mars "
                 "apollo spacecraft satellite universe cosmos star stars telescope solar",
        "outdoor": "space", "indoor": "lab", "env_map": {"grass": "moon", "studio": None}, "swap": {},
        "label": "Space",
    },
    "ocean": {
        "words": "ocean oceans sea seas marine whale whales shark sharks coral reef reefs fish ship ships sailing "
                 "sailor sailors navy titanic island islands underwater",
        "outdoor": "ocean", "indoor": "room", "env_map": {"grass": "beach", "park": "beach"}, "swap": {},
        "label": "Ocean",
    },
    "egypt": {
        "words": "egypt egyptian pharaoh pharaohs pyramid pyramids nile sphinx mummy mummies tutankhamun cleopatra",
        "outdoor": "egypt", "indoor": "history", "env_map": {"grass": "egypt", "desert": "egypt", "city": "egypt",
                                                             "park": "egypt"},
        "swap": {}, "label": "Ancient Egypt",
    },
    "ancient": {
        "words": "rome roman romans greek greece empire emperor caesar gladiator medieval knight knights castle "
                 "castles king kingdom ancient spartan viking vikings",
        "outdoor": "history", "indoor": "history", "env_map": {"grass": "history", "city": "history",
                                                               "park": "history"},
        "swap": {}, "label": "History",
    },
    "wildlife": {
        "words": "animal animals wildlife safari africa african lion lions elephant elephants jungle rainforest "
                 "species predator predators",
        "outdoor": "savanna", "indoor": "studio", "env_map": {"grass": "savanna", "park": "savanna"}, "swap": {},
        "label": "Wildlife",
    },
    "science": {
        "words": "science scientist scientists experiment experiments lab laboratory chemistry physics biology "
                 "molecule molecules atom atoms cell cells dna",
        "outdoor": "grass", "indoor": "lab", "env_map": {"room": "lab"}, "swap": {}, "label": "Science",
    },
    "tech": {
        "words": "computer computers internet software code coding ai robot robots app apps tech technology "
                 "silicon startup chip chips data",
        "outdoor": "city", "indoor": "office", "env_map": {"room": "office"}, "swap": {}, "label": "Technology",
    },
    "halloween": {
        "words": "halloween ghost ghosts haunted witch witches spooky pumpkin pumpkins horror monster monsters "
                 "vampire zombie zombies",
        "outdoor": "night_city", "indoor": "dark", "env_map": {"grass": "dark", "city": "night_city",
                                                               "room": "dark", "park": "dark"},
        "swap": {}, "label": "Spooky",
    },
}

INDOOR = re.compile(r"\b(inside|indoors|living room|kitchen|bedroom|attic|basement|stairs|"
                    r"staircase|fireplace|dinner|table|sofa|couch|bed|bathroom|hallway|upstairs|downstairs)\b",
                    re.I)


def _count(words, text):
    t = " " + re.sub(r"[^a-z0-9 ]+", " ", (text or "").lower()) + " "
    return sum(t.count(" " + w + " ") for w in words.split())


def detect(project, extra=""):
    """(theme key or None, scores). Title/topic count 4x, the description 2x, the narration once per mention."""
    slides = project.get("slides") or []
    head = f"{project.get('title', '')} {project.get('topic', '')}"
    desc = f"{project.get('description', '')} {extra}"
    body = " ".join(f"{s.get('caption', '')} {s.get('narration', '')}" for s in slides)
    n = max(1, len(slides))
    scores = {}
    for key, th in THEMES.items():
        sc = 4 * _count(th["words"], head) + 2 * _count(th["words"], desc) + _count(th["words"], body)
        scores[key] = sc
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    best, top = ranked[0]
    second = ranked[1][1] if len(ranked) > 1 else 0
    # strong enough: in the title, or mentioned on a good share of the slides
    if top >= max(4, 0.25 * n) and top >= 1.4 * second:
        if best == "winter" and scores["christmas"] >= 0.6 * top and scores["christmas"] >= 3:
            best = "christmas"
        return best, scores
    return None, scores


def wikidata_hint(topic):
    """Wikidata's one-line description of the topic ('1990 American Christmas comedy film'), or ''."""
    try:
        from .popculture import find_entity
        ent = find_entity(topic)
        return (ent or {}).get("description", "") or ""
    except Exception:
        return ""


def get(project, use_web=True):
    """The project's theme dict (with 'key'), or None. Your choice in project['theme'] wins ('none' = off)."""
    own = str(project.get("theme") or "").strip().lower()
    if own == "none":
        return None
    if own in THEMES:
        return dict(THEMES[own], key=own)
    hint = project.get("_theme_hint")
    if hint is None and use_web:
        hint = wikidata_hint(project.get("topic") or project.get("title") or "")
        project["_theme_hint"] = hint
    key, _ = detect(project, hint or "")
    return dict(THEMES[key], key=key) if key else None


def indoor(text):
    return bool(INDOOR.search(text or ""))
