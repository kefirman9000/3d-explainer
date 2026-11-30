"""Mood from the words: time of day and weather for outdoor scenes, and which line of each section gets kinetic
3D words. The writer can also set them in a scene ("time": dawn | sunset | night, "weather": rain | snow | fog).
"""
import re

from . import envs

OUTDOOR = {"grass", "park", "forest", "jungle", "farm", "city", "beach", "mountains", "desert", "egypt", "savanna",
           "history", "snow", "ocean"}
TIME_WORDS = {
    "night": "night nights midnight dark darkness nocturnal moonlight stars starry overnight",
    "sunset": "sunset evening dusk twilight farewell goodbye legacy ending ended",
    "dawn": "dawn sunrise morning daybreak beginning began begins birth born",
}
WEATHER_WORDS = {
    "rain": "rain raining rainy storm storms stormy thunder flood floods flooding hurricane monsoon tragedy "
            "disaster disasters gloomy grief crisis collapse",
    "snow": "snow snowy winter winters blizzard freezing frozen glacier glaciers",
    "fog": "fog foggy mist misty mystery mysterious haunted unknown vanished",
}
STOP = set("""the and for are was were its his her one two new old but not you all any can had has him how may now
our out own say she too use who why yes yet get got let put see set way day big top end try ask this that with from
they their there which what when where would could should about into than then them these those have been also more
most other such only over very some many much just like will your said each because while after before during
every of to in a an is it on at by as or be he we us""".split())
NUMBER_WORDS = set("""one two three four five six seven eight nine ten eleven twelve fifteen twenty thirty forty
fifty sixty seventy eighty ninety hundred thousand million billion trillion half""".split())
PUNCH = set("""first only never biggest largest smallest fastest slowest most least every nobody nothing forever
million billion trillion percent record deadliest oldest youngest highest lowest""".split())


def _words(text):
    return re.findall(r"[a-z']+", (text or "").lower())


def _hit(words, table):
    for k, ws in table.items():
        if set(ws.split()) & set(words):
            return k
    return None


def plan(slides):
    """Per slide {"time": ..., "weather": ...} (only for outdoor world scenes the writer didn't set)."""
    out = []
    for sl in slides:
        sc = sl.get("scene") or {}
        v = {}
        env = envs.resolve(sc.get("env") or "studio")
        if str(sc.get("type") or "world") == "world" and env in OUTDOOR:
            words = _words((sl.get("narration") or "") + " " + (sl.get("caption") or ""))
            if not sc.get("time") and env != "night_city":
                tm = _hit(words, TIME_WORDS)
                if tm:
                    v["time"] = tm
            if not sc.get("weather"):
                wx = _hit(words, WEATHER_WORDS)
                if wx and not (wx == "snow" and env == "snow"):
                    v["weather"] = wx
        out.append(v)
    return out


def punch(text):
    """How memorable a line is: numbers, 'first / biggest / never', short and sharp."""
    words = _words(text)
    s = 0
    if re.search(r"\d", text or "") or re.search(r"\b(hundred|thousand|million|billion|trillion|percent)\b",
                                                (text or "").lower()):
        s += 2
    s += len(set(words) & PUNCH)
    if len(words) <= 16:
        s += 1
    if "!" in (text or ""):
        s += 1
    return s


def key_words(text, limit=3):
    """The words to show big: the number and what it counts, else the strongest few words, in spoken order."""
    toks = (text or "").split()
    clean = [re.sub(r"[^\w%$.,'-]", "", t).strip(".,") for t in toks]
    for i, c in enumerate(clean):
        if re.search(r"\d", c) or (c.lower() in NUMBER_WORDS and i + 1 < len(clean) and
                                   clean[i + 1].lower() in NUMBER_WORDS | {"percent"}):
            pick = [i]
            if i + 1 < len(clean) and clean[i + 1].lower() not in STOP and clean[i + 1]:
                pick.append(i + 1)
            if i + 2 < len(clean) and clean[i + 1].lower() in ("million", "billion", "thousand", "percent") and \
                    clean[i + 2].lower() not in STOP:
                pick.append(i + 2)
            return [(j, clean[j]) for j in pick[:limit]]
    cand = [(i, c) for i, c in enumerate(clean) if len(c) >= 4 and c.lower() not in STOP]
    best = sorted(cand, key=lambda ic: (ic[1].lower() in PUNCH, ic[1][:1].isupper(), len(ic[1])), reverse=True)[:limit]
    return sorted(best)


def kinetic_slides(slides):
    """One slide per section (the most memorable line) gets kinetic 3D words; only 3D world/compare scenes."""
    best = {}
    for i, sl in enumerate(slides):
        kind = str((sl.get("scene") or {}).get("type") or "world")
        if kind not in ("world", "compare") or sl.get("_look2d", "3d") != "3d":
            continue
        sec = sl.get("section") or ""
        sc = punch(sl.get("narration"))
        if sc >= 2 and (sec not in best or sc > best[sec][0]):
            best[sec] = (sc, i)
    return {i for _, i in best.values()}
