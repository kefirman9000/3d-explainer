"""Pictures for movies, TV shows, games, books, bands and famous people, free for monetized videos.

Stills, posters, covers and screenshots are copyrighted (and get Content ID claims), so they are never used.
Instead Wikidata says who and what a topic is linked to: the cast, director, writer, composer, band members,
author, creator, filming locations and where the story takes place, plus the topic's own Wikimedia Commons
category. Their pictures come from Wikimedia Commons and go through the same license checks as every other
picture (public domain, CC0, CC BY; CC BY-SA when allowed). People born less than 18 years ago are skipped.

Every hit is {"title", "url", "urls", "page", "credit", "license", "caption", "about", "source", "file", "words",
"name", "role"} — it works both as a search hit (commons.relevant / choices) and as a Wikipedia-article picture
(commons.assign).
"""
import datetime
import re

import requests

from .sources import UA

WD = "https://www.wikidata.org/w/api.php"
NAME = "Wikidata (cast, people & places)"

# property -> what the linked thing is to the topic
ROLES = [("P161", "cast member"), ("P725", "voice actor"), ("P57", "director"), ("P58", "screenwriter"),
         ("P170", "creator"), ("P50", "author"), ("P175", "performer"), ("P527", "member"), ("P86", "composer"),
         ("P162", "producer"), ("P1029", "crew member"), ("P710", "participant"), ("P915", "filming location"),
         ("P840", "setting"), ("P276", "location"), ("P131", "location"), ("P112", "founder"),
         ("P26", "spouse"), ("P166", "award")]
PER_ROLE = {"P161": 8, "P725": 4, "P527": 6}
_CACHE = {}


def _get(params, timeout=20):
    r = requests.get(WD, headers=UA, timeout=timeout, params=dict(params, format="json"))
    r.raise_for_status()
    return r.json()


def _ids(claims, prop):
    out = []
    for c in claims.get(prop) or []:
        v = ((c.get("mainsnak") or {}).get("datavalue") or {}).get("value")
        if isinstance(v, dict) and v.get("id"):
            out.append(v["id"])
    return out


def _str(claims, prop):
    for c in claims.get(prop) or []:
        v = ((c.get("mainsnak") or {}).get("datavalue") or {}).get("value")
        if isinstance(v, str):
            return v
    return ""


def _born_recently(claims):
    for c in claims.get("P569") or []:
        v = ((c.get("mainsnak") or {}).get("datavalue") or {}).get("value") or {}
        m = re.match(r"[+-](\d{4})", str(v.get("time") or ""))
        if m and datetime.date.today().year - int(m.group(1)) < 18:
            return True
    return False


def search_term(topic):
    from .commons import GENERIC_TOPIC
    words = [w for w in re.findall(r"[\w'’.-]+", topic or "") if w.lower() not in GENERIC_TOPIC]
    while words and words[0].lower() in ("the", "of", "a", "an") and len(words) > 1:
        words = words[1:]
    return " ".join(words) or (topic or "")


def find_entity(topic, lang="en"):
    """The Wikidata item a topic is about: {"id", "label", "description", "claims"} or None."""
    term = search_term(topic)
    if not term:
        return None
    hits = _get({"action": "wbsearchentities", "search": term[:120], "language": lang, "uselang": lang,
                 "type": "item", "limit": 5}).get("search") or []
    if not hits:
        return None
    norm = lambda t: re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()
    best = next((h for h in hits if norm(h.get("label")) == norm(term)), hits[0])
    ent = (_get({"action": "wbgetentities", "ids": best["id"], "props": "labels|descriptions|claims",
                 "languages": lang}).get("entities") or {}).get(best["id"]) or {}
    return {"id": best["id"], "label": best.get("label", term), "description": best.get("description", ""),
            "claims": ent.get("claims") or {}}


def _entities(ids, lang="en"):
    out = {}
    for i in range(0, len(ids), 50):
        data = _get({"action": "wbgetentities", "ids": "|".join(ids[i:i + 50]),
                     "props": "labels|descriptions|claims", "languages": lang})
        out.update(data.get("entities") or {})
    return out


def _label(e, lang="en"):
    return ((e.get("labels") or {}).get(lang) or {}).get("value", "")


def related(topic, lang="en", limit=40):
    """[(file name on Commons, name, role, description)] for the topic: its linked people and places, then
    its own picture."""
    ent = find_entity(topic, lang)
    if not ent:
        return [], None
    claims, wanted = ent["claims"], []
    for prop, role in ROLES:
        for q in _ids(claims, prop)[:PER_ROLE.get(prop, 3)]:
            if q not in [w[0] for w in wanted]:
                wanted.append((q, role))
    found = []
    own = _str(claims, "P18")
    if own:
        found.append((own, ent["label"], "", ent["description"]))
    ents = _entities([q for q, _ in wanted], lang) if wanted else {}
    for q, role in wanted:
        e = ents.get(q) or {}
        c = e.get("claims") or {}
        f = _str(c, "P18")
        if not f or _born_recently(c):
            continue
        desc = ((e.get("descriptions") or {}).get(lang) or {}).get("value", "")
        found.append((f, _label(e, lang), role, desc))
        if len(found) >= limit:
            break
    return found, ent


def _category_files(category, limit=30):
    from .commons import API
    r = requests.get(API, headers=UA, timeout=20, params={
        "action": "query", "list": "categorymembers", "cmtitle": "Category:" + category, "cmtype": "file",
        "cmlimit": limit, "format": "json", "formatversion": 2})
    r.raise_for_status()
    return [m["title"][5:] for m in r.json().get("query", {}).get("categorymembers", [])
            if re.search(r"\.(jpe?g|png)$", m.get("title", ""), re.I)]


def hits(topic, lang="en"):
    """Free pictures linked to a topic (cached per topic). [] when Wikidata knows nothing useful."""
    key = (topic or "").strip().lower() + "|" + lang
    if key in _CACHE:
        return _CACHE[key]
    from . import commons
    from .imagesources import CHILDREN, BRANDS
    try:
        found, ent = related(topic, lang)
    except Exception:
        found, ent = [], None
    title = ent["label"] if ent else search_term(topic)
    files = {f: (name, role, desc) for f, name, role, desc in found}
    cat = _str(ent["claims"], "P373") if ent else ""
    if cat:
        try:
            for f in _category_files(cat):
                files.setdefault(f, ("", "", ""))
        except Exception:
            pass
    out = []
    for f, info in commons.file_infos(list(files)).items():
        name, role, desc = files.get(f, ("", "", ""))
        about = f"{name} {role} {desc} {info['about']} {title}"
        if CHILDREN.search(f"{name} {desc} {info['about']}") or BRANDS.search(f"{f} {info['caption']}"):
            continue
        from . import ytrules
        if not ytrules.allowed(f"{f} {desc} {info['about']}", name, f"{title} {topic}"):
            continue
        if role:
            caption = f"{name}, {role} ({title})" if role != "setting" else f"{name}, where {title} is set"
        else:
            caption = info["caption"] or name or title
        out.append(dict(info, about=about, caption=caption, words=f"{name} {role} {info['words']}",
                        name=name, role=role, source="wikidata", file=f, urls=[info["url"]]))
    _CACHE[key] = out
    return out


def _name_terms(name):
    """Words of a name that identify it in a narration: the full name, and the surname when it's long enough."""
    parts = re.findall(r"[A-Za-z][A-Za-z'’.-]+", name or "")
    terms = [" ".join(parts)] if parts else []
    if len(parts) >= 2 and len(parts[-1]) >= 4:
        terms.append(parts[-1])
    return [t for t in terms if t]


def place(slides, pool, busy, max_share=3):
    """[(slide index, picture)]: a person's or place's picture on the slide that names them (full name or
    surname), at most one per slide, never two slides in a row, at most one slide in `max_share`."""
    taken = set()
    out, used = [], set()
    cap = max(1, len(slides) // max(1, max_share))
    for i, sl in enumerate(slides):
        if len(out) >= cap:
            break
        if busy(sl) or (i - 1) in taken or (i + 1) in taken:
            continue
        text = f" {sl.get('caption', '')} {sl.get('narration', '')} "
        for k, img in enumerate(pool):
            if k in used or not img.get("name"):
                continue
            if any(re.search(r"\b" + re.escape(t) + r"\b", text, re.I) for t in _name_terms(img["name"])):
                out.append((i, img))
                used.add(k)
                taken.add(i)
                break
    return out
