"""More places to find real pictures that are free for monetized videos, used when Wikimedia Commons has
nothing good for a slide. Every result says where it came from and under which license, so it can be credited
and checked later (picture_licenses.txt, the description and the photo's corner credit).

- NASA Image and Video Library: NASA pictures are generally not copyrighted. NASA's logos/insignia are
  protected, so those are skipped, as are pictures whose description credits someone else or mentions
  copyright. People (astronauts, scientists) may be shown informationally, never as an endorsement.
- Openverse (WordPress): openly licensed pictures from Flickr and many other sites. Only public domain, CC0
  and CC BY (CC BY-SA when allowed) with commercial use; pictures tagged with logos are skipped.
- Pictures of people can be turned off (Look tab); pictures of children are never used.
- Smithsonian Open Access: CC0 media only (needs a free api.data.gov key). Smithsonian logos are excluded.
- The Met Open Access: public-domain artworks (CC0).
- Pexels and Pixabay (free keys): everyday stock photos under their own licenses (free for commercial use, videos
  included, no credit required; credited anyway). Logos, trademarks and children are skipped as everywhere.
- Library of Congress: only items marked 'No known restrictions on publication'.
- Art Institute of Chicago and Cleveland Museum of Art: public-domain / CC0 artworks.
- NASA only for space topics; the museums and the Library of Congress only for history and art (fits()).

Every hit is {"title", "url", "urls", "page", "credit", "license", "caption", "source"}.
"""
import json
import re

import requests

from .sources import UA

ORDER = ["openverse", "pexels", "pixabay", "nasa", "loc", "smithsonian", "met", "artic", "cleveland"]
NAMES = {"nasa": "NASA Image Library", "openverse": "Openverse", "smithsonian": "Smithsonian Open Access",
         "met": "The Met Open Access", "commons": "Wikimedia Commons", "pexels": "Pexels", "pixabay": "Pixabay",
         "loc": "Library of Congress", "artic": "Art Institute of Chicago", "cleveland": "Cleveland Museum of Art"}
ENABLED = {k: True for k in ORDER}  # set from the settings
SI_KEY = ""          # api.data.gov key for the Smithsonian (free)
PEXELS_KEY = ""      # free key from pexels.com/api
PIXABAY_KEY = ""     # free key from pixabay.com/api/docs
KEYED = {"smithsonian": "SI_KEY", "pexels": "PEXELS_KEY", "pixabay": "PIXABAY_KEY"}
ALLOW_SA = False     # mirrors commons.ALLOW_SA
ALLOW_PEOPLE = True  # mirrors commons.ALLOW_PEOPLE
RELAXED = False      # mirrors commons.RELAXED

PEOPLE = re.compile(r"\b(portrait|people|person|persons|man|men|woman|women|girl|girls|boy|boys|child|children|"
                    r"kid|kids|baby|face|faces|selfie|crowd|astronaut|astronauts|crew|crewmember|"
                    r"administrator|ceremony|meeting|visit|visits|employee|employees|student|students|family|"
                    r"wedding|couple|actor|actress|singer|celebrity|politician|president|senator|governor|"
                    r"athlete|headshot|speaks|speaking|poses|posing|smiling)\b", re.I)
BRANDS = re.compile(r"\b(logo|logos|brand|branding|trademark|insignia|emblem|meatball|worm logo|patch|badge|"
                    r"mascot|advert|advertisement|billboard|packaging)\b", re.I)
OTHER_OWNER = re.compile(r"(©|\(c\)\s*\d|copyright|courtesy of|all rights reserved|used with permission|"
                         r"getty|reuters|associated press|\bAP photo\b)", re.I)


CHILDREN = re.compile(r"\b(child|children|kid|kids|baby|babies|infant|toddler|minor|minors|schoolgirl|schoolboy|"
                      r"schoolchildren|teen|teens|teenager|teenagers|boy|boys|girl|girls|pupil|pupils)\b", re.I)


def risky(*texts, people=True):
    """Logos/brands always; children always; other people only when pictures of people are turned off."""
    t = " ".join(str(x or "") for x in texts)
    return bool(BRANDS.search(t) or CHILDREN.search(t) or (people and not ALLOW_PEOPLE and PEOPLE.search(t)))


def enabled():
    return [k for k in ORDER if ENABLED.get(k) and (k not in KEYED or globals()[KEYED[k]].strip())]


def configure(s):
    """Take the source switches and keys from the settings."""
    global SI_KEY, PEXELS_KEY, PIXABAY_KEY
    ENABLED.update({k: bool(s.get("src_" + k, True)) for k in ORDER})
    ENABLED["wikidata"] = bool(s.get("src_wikidata", True))
    SI_KEY = str(s.get("si_api_key", "") or "")
    PEXELS_KEY = str(s.get("pexels_key", "") or "")
    PIXABAY_KEY = str(s.get("pixabay_key", "") or "")


def signature():
    """Changes when the source settings change (so cached picks are redone)."""
    return ",".join(enabled()) + ("|sa" if ALLOW_SA else "") + ("|ppl" if ALLOW_PEOPLE else "") + (
        "|relaxed" if RELAXED else "")


def _short(t, n=70):
    t = re.sub(r"<[^>]+>", "", str(t or ""))
    t = re.sub(r"\s+", " ", t).strip().rstrip(".;:,")
    t = re.split(r"(?<=[.!?;])\s", t)[0].rstrip(".;:,")
    if len(t) > n:
        t = t[:n].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return t[:1].upper() + t[1:] if t else ""


def _name(t, n=60):
    t = re.sub(r"\s+", " ", str(t or "")).strip()
    return t[:n - 3] + "…" if len(t) > n else t


# ---------------------------------------------------------------- NASA
def nasa(query, limit=20):
    r = requests.get("https://images-api.nasa.gov/search", headers=UA, timeout=12,
                     params={"q": query, "media_type": "image", "page_size": limit})
    r.raise_for_status()
    out = []
    for it in (r.json().get("collection") or {}).get("items") or []:
        d = (it.get("data") or [{}])[0]
        nid = d.get("nasa_id") or ""
        title, desc = d.get("title") or "", d.get("description") or ""
        kws = " ".join(d.get("keywords") or [])
        if not nid or risky(title, desc, kws) or OTHER_OWNER.search(desc + " " + (d.get("secondary_creator") or "")):
            continue
        base = f"https://images-assets.nasa.gov/image/{nid}/{nid}"
        urls = [base + "~large.jpg", base + "~medium.jpg", base + "~orig.jpg"]  # original last (size-capped)
        center = d.get("center") or ""
        who = "NASA" + (f" {center}" if center and center.upper() not in ("HQ",) else "")
        out.append({"title": nid, "url": urls[0], "urls": urls, "about": f"{title} {desc[:400]} {kws}",
                    "page": f"https://images.nasa.gov/details/{nid}", "license": "Public domain (NASA)",
                    "credit": f"{who}, public domain, via NASA Image Library", "caption": _short(title),
                    "source": "nasa"})
    return out


# ---------------------------------------------------------------- Openverse
OV_LICENSES = {"cc0": "CC0", "pdm": "Public domain", "by": "CC BY", "by-sa": "CC BY-SA", "by-nc": "CC BY-NC",
               "by-nc-sa": "CC BY-NC-SA", "by-nd": "CC BY-ND", "by-nc-nd": "CC BY-NC-ND"}
OV_RELAXED = ("by-nc", "by-nc-sa", "by-nd", "by-nc-nd")


def openverse(query, limit=20):
    lic = "cc0,pdm,by" + (",by-sa" if ALLOW_SA or RELAXED else "") + ("," + ",".join(OV_RELAXED) if RELAXED else "")
    params = {"q": query, "license": lic, "page_size": limit, "mature": "false"}
    if not RELAXED:
        params["license_type"] = "commercial"
    r = requests.get("https://api.openverse.org/v1/images/", headers=UA, timeout=12, params=params)
    r.raise_for_status()
    out = []
    for h in r.json().get("results") or []:
        code = (h.get("license") or "").lower()
        if code not in OV_LICENSES or (code == "by-sa" and not (ALLOW_SA or RELAXED)) or (
                code in OV_RELAXED and not RELAXED):
            continue
        if (h.get("source") or "").lower() in ("wikimedia",):   # Commons is searched directly, with its warnings
            continue
        if h.get("mature") or (h.get("filetype") or "jpg").lower() not in ("jpg", "jpeg", "png", ""):
            continue
        if (h.get("width") and h["width"] < 640) or (h.get("height") and h["height"] < 400):
            continue
        tags = " ".join(t.get("name", "") for t in h.get("tags") or [] if isinstance(t, dict))
        if risky(h.get("title"), tags):
            continue
        ver = (h.get("license_version") or "").strip()
        label = OV_LICENSES[code] + (f" {ver}" if ver and code not in ("cc0", "pdm") else "")
        if code == "cc0" and ver:
            label = f"CC0 {ver}"
        provider = (h.get("provider") or h.get("source") or "").replace("_", " ").title()
        creator = _name(h.get("creator") or "Unknown author")
        lic_txt = "public domain" if code == "pdm" else label
        out.append({"title": h.get("id", ""), "url": h.get("url"), "urls": [h.get("url")],
                    "about": f"{h.get('title') or ''} {tags}",
                    "page": h.get("foreign_landing_url") or "", "license": label,
                    "credit": f"{creator}, {lic_txt}, via Openverse ({provider})" if provider else
                              f"{creator}, {lic_txt}, via Openverse",
                    "caption": _short(h.get("title")), "source": "openverse"})
    return out


# ---------------------------------------------------------------- Smithsonian
def smithsonian(query, limit=20):
    if not SI_KEY.strip():
        return []
    r = requests.get("https://api.si.edu/openaccess/api/v1.0/search", headers=UA, timeout=12, params={
        "q": f"{query} AND online_media_type:Images", "rows": limit, "api_key": SI_KEY.strip()})
    r.raise_for_status()
    out = []
    for row in ((r.json().get("response") or {}).get("rows")) or []:
        c = row.get("content") or {}
        dn = c.get("descriptiveNonRepeating") or {}
        title = row.get("title") or (dn.get("title") or {}).get("content", "")
        unit = dn.get("data_source") or "Smithsonian Institution"
        if risky(title, unit, people=True):
            continue
        for m in (dn.get("online_media") or {}).get("media") or []:
            if (m.get("type") or "") != "Images" or (m.get("usage") or {}).get("access") != "CC0":
                continue
            base = m.get("content") or ""
            if not base:
                continue
            urls = [base + ("&" if "?" in base else "?") + "max=1600", base]
            out.append({"title": m.get("idsId") or row.get("id", ""), "url": urls[0], "urls": urls, "about": title,
                        "page": dn.get("record_link") or dn.get("guid") or "", "license": "CC0",
                        "credit": f"{_name(unit)}, CC0, via Smithsonian Open Access", "caption": _short(title),
                        "source": "smithsonian"})
            break
    return out


# ---------------------------------------------------------------- The Met
def met(query, limit=12):
    r = requests.get("https://collectionapi.metmuseum.org/public/collection/v1/search", headers=UA, timeout=12,
                     params={"q": query, "hasImages": "true"})
    r.raise_for_status()
    ids = (r.json().get("objectIDs") or [])[:limit]
    from concurrent.futures import ThreadPoolExecutor

    def obj(oid):
        try:
            return oid, requests.get(f"https://collectionapi.metmuseum.org/public/collection/v1/objects/{oid}",
                                     headers=UA, timeout=8).json()
        except Exception:
            return oid, None
    with ThreadPoolExecutor(max_workers=6) as ex:
        objs = list(ex.map(obj, ids))
    out = []
    for oid, o in objs:
        if not o or not o.get("isPublicDomain") or not (o.get("primaryImage") or o.get("primaryImageSmall")):
            continue
        if risky(o.get("title"), o.get("objectName"), people=False):
            continue
        artist = _name(o.get("artistDisplayName") or "")
        cap = _short(o.get("title"))
        if o.get("objectDate"):
            cap = f"{cap} ({o['objectDate']})" if cap and len(cap) < 55 else cap
        # the web-size image first: the originals can be tens of megabytes
        urls = [u for u in (o.get("primaryImageSmall"), o.get("primaryImage")) if u]
        who = artist or "The Metropolitan Museum of Art"
        out.append({"title": f"met-{oid}", "url": urls[0], "urls": urls, "page": o.get("objectURL") or "",
                    "about": f"{o.get('title') or ''} {o.get('objectName') or ''} {o.get('culture') or ''} "
                             f"{' '.join(t.get('term', '') for t in o.get('tags') or [] if isinstance(t, dict))}",
                    "license": "Public domain (CC0)", "credit": f"{who}, public domain, via The Met Open Access",
                    "caption": cap, "source": "met"})
        if len(out) >= 4:
            break
    return out


# ---------------------------------------------------------------- Pexels (free key)
def pexels(query, limit=20):
    """Pexels License: free for commercial use including videos, no credit required (credited anyway)."""
    if not PEXELS_KEY.strip():
        return []
    r = requests.get("https://api.pexels.com/v1/search", timeout=12,
                     headers=dict(UA, Authorization=PEXELS_KEY.strip()),
                     params={"query": query, "per_page": limit, "orientation": "landscape"})
    r.raise_for_status()
    out = []
    for h in r.json().get("photos") or []:
        alt = h.get("alt") or ""
        src = h.get("src") or {}
        urls = [u for u in (src.get("large2x"), src.get("large"), src.get("original")) if u]
        if not urls or risky(alt, h.get("url")):
            continue
        slug = re.sub(r"[-\d/]+$", "", (h.get("url") or "").rstrip("/").split("/")[-1]).replace("-", " ")
        who = _name(h.get("photographer") or "Unknown photographer")
        out.append({"title": f"pexels-{h.get('id')}", "url": urls[0], "urls": urls, "about": f"{alt} {slug}",
                    "page": h.get("url") or "", "license": "Pexels License",
                    "credit": f"{who}, Pexels License, via Pexels", "caption": _short(alt), "source": "pexels"})
    return out


# ---------------------------------------------------------------- Pixabay (free key)
def pixabay(query, limit=20):
    """Pixabay Content License: free for commercial use including videos, no credit required."""
    if not PIXABAY_KEY.strip():
        return []
    r = requests.get("https://pixabay.com/api/", headers=UA, timeout=12, params={
        "key": PIXABAY_KEY.strip(), "q": query[:100], "image_type": "photo", "safesearch": "true",
        "per_page": max(3, min(limit, 200)), "orientation": "horizontal"})
    r.raise_for_status()
    out = []
    for h in r.json().get("hits") or []:
        tags = h.get("tags") or ""
        urls = [u for u in (h.get("largeImageURL"), h.get("webformatURL")) if u]
        if not urls or risky(tags):
            continue
        who = _name(h.get("user") or "Unknown author")
        out.append({"title": f"pixabay-{h.get('id')}", "url": urls[0], "urls": urls, "about": tags.replace(",", " "),
                    "page": h.get("pageURL") or "", "license": "Pixabay Content License",
                    "credit": f"{who}, Pixabay Content License, via Pixabay", "caption": _short(tags.split(",")[0]),
                    "source": "pixabay"})
    return out


# ---------------------------------------------------------------- Library of Congress
def loc(query, limit=20):
    """Photos and prints the Library of Congress marks 'No known restrictions on publication' (mostly public
    domain history). Anything else is skipped."""
    r = requests.get("https://www.loc.gov/photos/", headers=UA, timeout=15,
                     params={"q": query, "fo": "json", "c": limit})
    r.raise_for_status()
    out = []
    for h in r.json().get("results") or []:
        blob = json.dumps(h).lower()
        if "no known restrictions" not in blob:
            continue
        imgs = [u.split("#")[0] for u in (h.get("image_url") or []) if isinstance(u, str)]
        imgs = ["https:" + u if u.startswith("//") else u for u in imgs]
        if not imgs:
            continue
        title = h.get("title") or ""
        if risky(title, " ".join(h.get("subject") or []) if isinstance(h.get("subject"), list) else ""):
            continue
        page = h.get("url") or h.get("id") or ""
        page = "https:" + page if page.startswith("//") else page
        subj = " ".join(h.get("subject") or []) if isinstance(h.get("subject"), list) else ""
        out.append({"title": f"loc-{page.rstrip('/').split('/')[-1]}", "url": imgs[-1], "urls": imgs[::-1][:3],
                    "about": f"{title} {subj}", "page": page, "license": "No known restrictions (public domain)",
                    "credit": "Library of Congress, no known restrictions, via Library of Congress",
                    "caption": _short(title), "source": "loc"})
    return out


# ---------------------------------------------------------------- Art Institute of Chicago
def artic(query, limit=15):
    """Public-domain artworks (CC0) from the Art Institute of Chicago."""
    r = requests.get("https://api.artic.edu/api/v1/artworks/search", headers=UA, timeout=12, params={
        "q": query, "limit": limit, "query[term][is_public_domain]": "true",
        "fields": "id,title,image_id,artist_title,date_display,is_public_domain,term_titles,classification_title"})
    r.raise_for_status()
    out = []
    for h in r.json().get("data") or []:
        if not h.get("is_public_domain") or not h.get("image_id"):
            continue
        title = h.get("title") or ""
        if risky(title, people=False):
            continue
        iid = h["image_id"]
        urls = [f"https://www.artic.edu/iiif/2/{iid}/full/1686,/0/default.jpg",
                f"https://www.artic.edu/iiif/2/{iid}/full/843,/0/default.jpg"]
        who = _name(h.get("artist_title") or "Art Institute of Chicago")
        cap = _short(title) + (f" ({h['date_display']})" if h.get("date_display") and len(title) < 50 else "")
        out.append({"title": f"artic-{h.get('id')}", "url": urls[0], "urls": urls,
                    "about": f"{title} {h.get('classification_title') or ''} {' '.join(h.get('term_titles') or [])}",
                    "page": f"https://www.artic.edu/artworks/{h.get('id')}", "license": "Public domain (CC0)",
                    "credit": f"{who}, public domain, via Art Institute of Chicago", "caption": cap,
                    "source": "artic"})
    return out


# ---------------------------------------------------------------- Cleveland Museum of Art
def cleveland(query, limit=15):
    """CC0 artworks and photographs from the Cleveland Museum of Art Open Access."""
    r = requests.get("https://openaccess-api.clevelandart.org/api/artworks/", headers=UA, timeout=12, params={
        "q": query, "cc0": 1, "has_image": 1, "limit": limit})
    r.raise_for_status()
    out = []
    for h in r.json().get("data") or []:
        if (h.get("share_license_status") or "").upper() != "CC0":
            continue
        web = ((h.get("images") or {}).get("web") or {}).get("url")
        if not web:
            continue
        title = h.get("title") or ""
        if risky(title, people=False):
            continue
        who = _name(((h.get("creators") or [{}])[0] or {}).get("description") or "Cleveland Museum of Art")
        out.append({"title": f"cma-{h.get('id')}", "url": web, "urls": [web],
                    "about": f"{title} {h.get('type') or ''} {h.get('technique') or ''} {h.get('culture') or ''}",
                    "page": h.get("url") or "", "license": "CC0",
                    "credit": f"{who}, CC0, via Cleveland Museum of Art", "caption": _short(title),
                    "source": "cleveland"})
    return out


SEARCH = {"nasa": nasa, "openverse": openverse, "smithsonian": smithsonian, "met": met, "pexels": pexels,
          "pixabay": pixabay, "loc": loc, "artic": artic, "cleveland": cleveland}


# what each specialist source is good for: asked only when the slide or the video is about that
SPACE = set("""space nasa moon lunar mars martian planet planets rocket rockets astronaut astronauts cosmonaut orbit
orbital satellite satellites galaxy galaxies star stars solar shuttle apollo gemini artemis telescope hubble webb
jupiter saturn venus mercury neptune uranus pluto comet asteroid meteor iss spacecraft spaceflight launch eclipse
nebula universe cosmos aurora earth""".split())
ART = set("""art arts painting paintings painter museum ancient medieval century centuries renaissance sculpture
statue artist artists history historical empire emperor king queen pharaoh roman rome greek greece egypt egyptian
dynasty samurai armor armour knight knights castle manuscript antique antiquity bronze pottery temple mythology""".split())
FITS = {"nasa": SPACE, "met": ART, "artic": ART, "cleveland": ART, "loc": ART}


def fits(source, query, topic=""):
    """Is this source worth asking? NASA only for space, The Met only for art and history (otherwise they
    return astronauts and vases for a video about something else entirely)."""
    want = FITS.get(source)
    if not want:
        return True
    words = set(re.findall(r"[a-z]+", f"{query} {topic}".lower()))
    return bool(words & want)


def search_all(query, log=None, want=3, topic=None):
    """Hits from the enabled extra sources, in order (NASA, Openverse, Smithsonian, The Met), stopping once
    there are `want` of them (want=0: ask every source). With a topic, only the sources that fit it."""
    hits = []
    for k in [k for k in enabled() if topic is None or fits(k, query, topic)]:
        try:
            hits += SEARCH[k](query)
        except Exception as e:
            if log:
                log(f"  {NAMES[k]} search failed for '{query}': {e.__class__.__name__}")
        if want and len(hits) >= want:
            break
    return hits


def source_of(credit):
    """'... via Openverse (Flickr) https://...' -> 'Openverse'."""
    for name in NAMES.values():
        if "via " + name in (credit or ""):
            return name
    return ""
