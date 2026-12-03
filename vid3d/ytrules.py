"""YouTube's rules for pictures, in one place (checked December 2026).

Sources (YouTube Help Center):
- Advertiser-friendly content guidelines (support.google.com/youtube/answer/6162278): what earns full, limited
  or no ads. Graphic injury, gore, graphic dead bodies, nudity and sexual content lose ads; violence, war, dead
  bodies (non-graphic), disasters and hate symbols are fine in a news/educational/documentary video ABOUT them,
  but the same picture without that context is "shocking". Graphic images in the thumbnail or the first seconds
  are treated more strictly.
- Community Guidelines and thumbnail policy (answer/9229980): the same rules apply to thumbnails.
- Privacy guidelines (answer/7671399): a uniquely identifiable person can have a video removed; public interest
  and newsworthiness count, so famous people in an informational video are fine, random private people are not.
- Child safety and the ad guidelines: no minors in distress, no pictures of children at all here.
- YouTube Partner Program: monetized videos need commercial rights to everything in them (answer/97527), and the
  inauthentic/reused content policy (answer/1311392) rules out image slideshows with little narration or value.
- Altered or synthetic content (answer/14328491): realistic AI pictures must be disclosed when uploading.

How the app follows them:
- NEVER: gore, injuries, graphic death, nudity/sexual content, self-harm, drug use, executions, children,
  copyrighted media (stills, posters, covers, screenshots, fan art, cosplay), unnamed private people from stock
  and Flickr-type sources.
- ONLY IN CONTEXT: war, soldiers, weapons, disasters, ruins, funerals, police, protests, hate symbols, prisons,
  historical atrocities: used only when the video or the slide is about that subject, and never on the opening
  slide (the first seconds) or in the thumbnail.
- Pictures are at most about 40% of the slides, always with narration over them, and each one is credited.
"""
import re

NEVER = re.compile(
    r"\b(gore|gory|bloody|blood[- ]?(stain|soaked|covered|pool)|wound(s|ed)?|injur(y|ies|ed)|mutilat\w*|"
    r"dismember\w*|decapitat\w*|behead\w*|corpses?|cadavers?|dead bod(y|ies)|bod(y|ies) of (the )?(dead|victims?)|"
    r"autopsy|morgue|carcass(es)?|roadkill|massacre victims?|execution of|executed|hanged|hanging bod|lynch\w*|"
    r"nude|nudes|nudity|naked|topless|erotic\w*|sexual|sex act|genitals?|pornograph\w*|lingerie|bikini|"
    r"self[- ]harm|suicide|overdose|syringe|injecting|heroin|crack pipe|cocaine use|"
    r"child|children|kid|kids|baby|babies|infant|toddler|minor|minors|schoolgirl|schoolboy|schoolchildren|"
    r"teen|teens|teenager|teenagers|boy|boys|girl|girls|pupil|pupils)\b", re.I)

# copyrighted media that sometimes carries a wrong free license on Flickr/Openverse ("license laundering")
MEDIA = re.compile(
    r"\b(screen ?shot|screen ?cap\w*|screen ?grab|film still|movie still|still from|promo(tional)? (still|photo|"
    r"image|shot)|press (still|photo|kit)|movie poster|film poster|theatrical poster|one[- ]sheet|dvd|blu[- ]?ray|"
    r"album (cover|art)|cover art|book cover|box art|game cover|trailer|fan ?art|fanart|cosplay\w*|"
    r"action figure|funko|lego minifig\w*|key art|wallpaper)\b", re.I)

# fine only when the video is about it (educational/documentary context), never in the first seconds
CONTEXT = re.compile(
    r"\b(war|wars|wartime|warfare|battle|battles|battlefield|combat|soldiers?|troops?|army|armies|military|"
    r"infantry|marines?|militia|guerrilla|insurgents?|terroris\w*|bomb(s|ing|ings|ed|er|ers)?|air raid|"
    r"missiles?|explosions?|shelling|artillery|tanks? (crew|battalion|column)|guns?|rifles?|pistols?|firearms?|"
    r"weapons?|ammunition|ruins|rubble|destroyed|devastation|wreckage|disaster|earthquake|tsunami|hurricane "
    r"damage|flood(ed|ing)? (damage|victims)|famine|refugees?|casualt\w*|killed|victims?|graves?|cemetery|"
    r"funeral|coffins?|memorial service|prisoners?|pows?|prison|jail|concentration camp|holocaust|genocide|"
    r"atrocit\w*|nazis?|swastika|ss officers?|wehrmacht|kkk|klan|confederate flag|police|riot|riots|protest(s|ers)?|"
    r"arrest(ed)?|crime scene|propaganda|slaves?|slavery|plague|epidemic|pandemic|hospital|surgery)\b", re.I)

# generic people words: from stock / Flickr-type sources these are usually private people (privacy rules)
PERSON = re.compile(
    r"\b(portrait|person|people|man|men|woman|women|guy|lady|couple|face|faces|selfie|crowd|tourists?|"
    r"family|friends|student|students|worker|workers|businessman|businesswoman|model|smiling|posing|poses)\b",
    re.I)
STOCK_SOURCES = {"openverse", "pexels", "pixabay"}


def _hit_text(hit):
    if isinstance(hit, str):
        return hit
    return " ".join(str(hit.get(k) or "") for k in ("about", "title", "caption", "words", "file"))


def _names(text):
    """Capitalised names in a search ('Joe Pesci', 'Winnetka')."""
    return {w.lower() for w in re.findall(r"\b[A-Z][a-z]{2,}\b", text or "")}


RELAXED = False  # 'Relaxed' picture rules: war, weapons, disasters... allowed anywhere (not ad-friendly)


def check(hit, query="", topic="", context="", source=""):
    """('ok' | 'context' | 'never', reason). 'context' means: fine for this video, but it may limit ads anywhere
    the subject isn't the point, so keep it out of the first seconds and the thumbnail.
    context: the slide's narration and headline."""
    text = _hit_text(hit)
    source = (source or (hit.get("source") if isinstance(hit, dict) else "") or "").lower()
    m = NEVER.search(text)
    if m:
        return "never", f"shows '{m.group(0)}' (not ad-friendly / not allowed)"
    m = MEDIA.search(text)
    if m:
        return "never", f"looks like copyrighted media ('{m.group(0)}')"
    if source in STOCK_SOURCES and PERSON.search(text):
        named = _names(query) & {w.lower() for w in re.findall(r"[A-Za-z]{3,}", text)}
        if not named:
            return "never", "an unnamed private person (privacy)"
    found = {x.group(0).lower() for x in CONTEXT.finditer(text)}
    if found and RELAXED:
        return "context", "shows " + ", ".join(sorted(found)[:3]) + " — ads may be limited (relaxed rules)"
    if found:
        about = f"{query} {topic} {context}"
        if CONTEXT.search(about):
            return "context", "about " + ", ".join(sorted(found)[:3]) + " — fine here, ads may be limited elsewhere"
        return "never", "shows " + ", ".join(sorted(found)[:3]) + ", which this video isn't about"
    return "ok", ""


def allowed(hit, query="", topic="", context="", source=""):
    return check(hit, query, topic, context, source)[0] != "never"


MAX_PICTURE_SHARE = 0.4  # pictures on at most ~40% of the slides (the rest is the 3D you made)

UPLOAD_CHECKLIST = """Before you upload (YouTube's rules):
- Paste youtube_description.txt as the description: it credits every picture (CC BY needs the credit).
- Keep picture_licenses.txt with this video. If a claim ever comes in, it shows where each picture came from
  and its license.
- "Altered or synthetic content" / AI use: {ai}
- Audience: choose "No, it's not made for kids" unless you really made it for kids.
- The thumbnail is the app's 3D render with the title. If you make your own, don't use war, injury, weapons
  or real people's faces in it.
"""


RELAXED_NOTE = """- RELAXED picture rules were on: some pictures may be non-commercial (CC BY-NC) or no-derivatives
  (CC BY-ND), and sensitive pictures weren't limited. Don't monetize this video (NC licenses forbid it),
  keep every credit in the description, and check picture_licenses.txt. Pictures you added from your own
  computer are your responsibility.
"""


def checklist(used_ai_pictures, cloned_voice=False, relaxed=False):
    if used_ai_pictures or cloned_voice:
        ai = ("YES. This video has " + " and ".join(x for x in (
            "realistic AI-made pictures (ComfyUI)" if used_ai_pictures else "",
            "a cloned voice" if cloned_voice else "") if x) + ". Disclosure doesn't affect ads.")
    else:
        ai = ("No. The 3D scenes are clearly animated and the photos are real. A standard AI narrator voice "
              "doesn't need it.")
    return UPLOAD_CHECKLIST.format(ai=ai) + (RELAXED_NOTE if relaxed else "")
