"""The AI writer (your local Ollama): outline -> narration + a 3D scene for every slide.

A project is plain JSON:
  {"title", "topic", "description", "format": "long"|"short", "tags", "slides": [
     {"section", "narration", "caption", "scene": {...}, "image_prompt", "visual": "3d"|"comfy"}]}
"""
import json
import random
import re

import requests

from . import envs, models as MD, scenes as SC
from . import sources as src_mod
from .filler import PROMPT_RULE as FILLER_RULE, strip_filler

WORDS_PER_MIN = 150


class OllamaError(RuntimeError):
    pass


class Ollama:
    def __init__(self, url="http://localhost:11434", model="", temperature=0.7, num_ctx=8192, timeout=600):
        self.url = url.rstrip("/")
        self.model = model
        self.temperature = temperature
        self.num_ctx = num_ctx
        self.timeout = timeout

    def list_models(self):
        r = requests.get(self.url + "/api/tags", timeout=10)
        r.raise_for_status()
        return [m["name"] for m in r.json().get("models", [])]

    def is_up(self):
        try:
            requests.get(self.url + "/api/tags", timeout=3).raise_for_status()
            return True
        except Exception:
            return False

    def ensure_running(self, log=print, wait=25):
        import os
        import shutil
        import subprocess
        import sys
        import time
        if self.is_up():
            return True
        exe = shutil.which("ollama") or os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama",
                                                     "ollama.exe")
        if not exe or not os.path.isfile(exe):
            raise OllamaError("Ollama isn't installed. Run 'Start 3D Explainer.bat' again and say Y when it offers "
                              "to install Ollama, or get it from ollama.com.")
        log("Starting Ollama…")
        subprocess.Popen([exe, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=0x08000000 if sys.platform == "win32" else 0)
        for _ in range(wait * 2):
            time.sleep(0.5)
            if self.is_up():
                return True
        raise OllamaError("Ollama didn't start. Open the Ollama app from the Start menu, then try again.")

    def pull(self, model, log=print, cancel=None):
        log(f"Downloading the AI writer model {model} (one time, a few GB)…")
        with requests.post(self.url + "/api/pull", json={"model": model, "stream": True}, stream=True,
                           timeout=None) as r:
            r.raise_for_status()
            last = -10
            for line in r.iter_lines():
                if cancel and cancel():
                    raise OllamaError("Cancelled")
                if not line:
                    continue
                j = json.loads(line)
                if j.get("error"):
                    raise OllamaError("Model download failed: " + j["error"])
                if j.get("total") and j.get("completed") is not None:
                    pct = int(j["completed"] * 100 / j["total"])
                    if pct >= last + 10:
                        last = pct
                        log(f"  {model}: {pct}%")
        log(f"{model} is ready")

    def auto_model(self, preferred="", log=print, cancel=None, default="qwen2.5:7b"):
        self.ensure_running(log)
        models = self.list_models()
        if preferred and preferred in models:
            self.model = preferred
            return self.model
        for key in ("qwen2.5", "qwen3", "gemma3", "llama3", "mistral"):
            hit = [m for m in models if key in m and "embed" not in m]
            if hit:
                self.model = hit[0]
                return self.model
        usable = [m for m in models if "embed" not in m]
        if usable:
            self.model = usable[0]
            return self.model
        self.pull(default, log, cancel)
        self.model = default
        return self.model

    def chat_json(self, system, user, retries=4, log=print, cancel=None, num_ctx=None):
        """Ask for JSON and get a dict/list back, whatever the model does: thinking models (qwen3, deepseek-r1,
        gpt-oss…) are asked not to think out loud, an answer left in the "thinking" part is used, a reply cut off
        by the context limit is retried with more room, and small JSON slips are repaired."""
        last, ctx, bad = None, max(self.num_ctx, num_ctx or 0), ""
        think = getattr(self, "_think_ok", True)   # False once the server says it doesn't know "think"
        use_format = True
        for attempt in range(retries):
            if cancel and cancel():
                raise OllamaError("Cancelled")
            msgs = [{"role": "system", "content": system + "\nReply with ONE JSON value only: no text before or "
                                                           "after it, no comments, no markdown."},
                    {"role": "user", "content": user}]
            if attempt and last:
                if bad:
                    msgs.append({"role": "assistant", "content": bad[:1500]})
                msgs.append({"role": "user", "content": f"That reply wasn't valid JSON ({last}). Reply again with "
                                                        "ONLY the complete JSON, nothing else."})
            body = {"model": self.model, "messages": msgs, "stream": False,
                    "options": {"temperature": self.temperature if attempt < 2 else 0.2, "num_ctx": ctx}}
            if use_format:
                body["format"] = "json"
            if think:
                body["think"] = False
            try:
                r = requests.post(self.url + "/api/chat", json=body, timeout=self.timeout)
                if r.status_code == 400 and "think" in r.text.lower() and think:
                    think = self._think_ok = False      # an older Ollama: ask again without it
                    body.pop("think", None)
                    r = requests.post(self.url + "/api/chat", json=body, timeout=self.timeout)
                if r.status_code == 404:
                    raise OllamaError(f"Ollama doesn't have the model '{self.model}'. Pick another in the Script "
                                      "tab, or leave it on automatic.")
                if r.status_code >= 400:
                    try:
                        msg = r.json().get("error") or r.text
                    except ValueError:
                        msg = r.text
                    raise ValueError(f"Ollama error {r.status_code}: {str(msg)[:160]}")
                j = r.json()
                m = j.get("message") or {}
                text = (m.get("content") or "").strip()
                if not text and (m.get("thinking") or "").strip():
                    text = m["thinking"]                # some thinking models put the answer here
                if j.get("done_reason") == "length" and ctx < 32768:
                    ctx = min(32768, ctx * 2)            # cut off: give it more room next time
                    if not _looks_complete(text):
                        raise ValueError("the reply was cut off before the JSON finished")
                if not text:
                    raise ValueError("the model sent back an empty reply")
                return parse_json(text)
            except requests.ConnectionError as e:
                raise OllamaError(f"Can't reach Ollama at {self.url}. Is it running? ({e})")
            except requests.Timeout:
                last, bad = "it took too long to answer", ""
                log(f"  the AI writer took too long, retrying ({attempt + 1}/{retries})")
                continue
            except (ValueError, KeyError, TypeError) as e:
                last = str(e)[:120]
                try:
                    bad = text
                except NameError:
                    bad = ""
                if attempt == 1:
                    use_format = False   # some models do better without Ollama's JSON mode
                log(f"  model reply wasn't usable JSON ({last}), retrying ({attempt + 1}/{retries})")
            finally:
                text = ""
        raise OllamaError(f"The AI writer ({self.model}) kept sending back something that isn't JSON ({last}). "
                          "Try again, or pick another model in the Script tab: qwen2.5:7b or llama3.1:8b are "
                          "the most reliable. Very small models (under 3B) often can't do this.")


def _looks_complete(text):
    t = (text or "").strip()
    return bool(t) and t[-1] in "}]" and t.count("{") <= t.count("}") and t.count("[") <= t.count("]")


def _strip_noise(text):
    """Take away what isn't JSON: <think> blocks, code fences, text around the first {…} or […]."""
    text = re.sub(r"(?is)<think>.*?</think>", "", text or "")
    text = re.sub(r"(?is)^.*?</think>", "", text)          # an unclosed opening think tag
    text = re.sub(r"^```(?:json|JSON)?\s*|```\s*$", "", text.strip(), flags=re.M).strip()
    return text


def _repair(text):
    """Fix the slips models make: curly quotes, comments, trailing commas, Python words, unclosed brackets."""
    t = text.replace("\u201c", '"').replace("\u201d", '"').replace("\ufeff", "")
    out, i, n, in_str, esc = [], 0, len(t), False, False
    while i < n:                         # drop // and /* */ comments outside strings
        c = t[i]
        if in_str:
            out.append(c)
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True
            out.append(c)
        elif t.startswith("//", i):
            j = t.find("\n", i)
            i = n if j < 0 else j
            continue
        elif t.startswith("/*", i):
            j = t.find("*/", i + 2)
            i = n if j < 0 else j + 2
            continue
        else:
            out.append(c)
        i += 1
    t = "".join(out)
    t = re.sub(r",\s*([}\]])", r"\1", t)                  # trailing commas
    t = re.sub(r"(?<=[:\[,\s])True\b", "true", t)
    t = re.sub(r"(?<=[:\[,\s])False\b", "false", t)
    t = re.sub(r"(?<=[:\[,\s])None\b", "null", t)
    # close what a cut-off reply left open (drop a half-written last item first)
    stack, in_str, esc = [], False, False
    for c in t:
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True
        elif c in "{[":
            stack.append("}" if c == "{" else "]")
        elif c in "}]" and stack:
            stack.pop()
    if stack or in_str:
        if in_str:
            t += '"'
        t = re.sub(r',\s*"[^"]*"\s*:\s*("[^"]*"?)?\s*$', "", t)   # a key with no value yet
        t = re.sub(r",\s*$", "", t)
        t += "".join(reversed(stack))
        t = re.sub(r",\s*([}\]])", r"\1", t)
    return t


def parse_json(text):
    text = _strip_noise(text)
    if not text:
        raise ValueError("no JSON found")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    starts = [k for k in (text.find("{"), text.find("[")) if k >= 0]
    if not starts:
        raise ValueError("no JSON found")
    body = text[min(starts):]
    end = max(body.rfind("}"), body.rfind("]"))
    for cand in ([body[:end + 1]] if end > 0 else []) + [body]:
        for fix in (lambda x: x, _repair):
            try:
                return json.loads(fix(cand))
            except json.JSONDecodeError:
                continue
    try:   # several JSON values in a row: use the first whole one
        return json.JSONDecoder().raw_decode(body)[0]
    except json.JSONDecodeError as e:
        raise ValueError(f"broken JSON ({e.msg} at character {e.pos})")


def word_count(t):
    return len(re.findall(r"\b[\w'’-]+\b", t or ""))


def ctx_for(prompt, out_words):
    need = len(prompt) / 3.2 + out_words * 4.0 + 800
    for size in (8192, 12288, 16384, 24576, 32768):
        if need <= size:
            return size
    return 32768


def lang_rule(language):
    if not language or language.lower().startswith("english"):
        return ""
    return (f"\nWrite ALL viewer-facing text (title, description, narration, captions, labels) in {language}. "
            "Keep JSON keys, model names, env names and scene types in English.\n")


# ---------------------------------------------------------------- the scene catalogue the writer sees
def catalogue():
    model_names = ", ".join(sorted(MD.MODELS.keys()))
    try:
        from . import lib3d, particles
        extra = lib3d.names(250)
        effects = ", ".join(particles.EFFECTS)
    except Exception:
        extra, effects = [], "confetti, smoke, sparks, rain, snow, explosion, fireworks"
    lib_line = (f"\n   ALSO from the user's 3D library: {', '.join(extra)}" if extra else "")
    env_names = "; ".join(f"{k} ({v[1]})" for k, v in envs.ENVS.items())
    return f"""Every slide has a "scene": a moving 3D picture built from a kit. Pick ONE scene type:

1. "world" (use for most slides: places, people, objects, events, stories):
   {{"type": "world", "env": ENV, "camera": CAMERA, "objects": [OBJECT, ...]}}  (1-5 objects)
   OBJECT = {{"model": MODEL, "where": WHERE, "action": ACTION, "label": "optional 1-4 words",
             "count": 1, "size": 1.0, "color": "#rrggbb optional", "to": "another object's model or label (for
             walk_to/point_at/talk/look_at)", "effect": "optional EFFECT on this object"}}
   ENV: {env_names}
   MODEL: {model_names}{lib_line}
   Any other simple real-world object or animal the narration names, in 1-2 words, is also allowed ("giraffe",
   "piano"): it is looked up in a free 3D model library. Use "text" with "text": "1969" for big solid 3D words or
   numbers.
   WHERE: center, left, right, front, back, front_left, front_right, back_left, back_right, far_left, far_right,
          far, sky, sky_left, sky_right, above
   ACTION: none, spin, turn, bob, pulse, shake, drive (vehicles cross), walk / run (people/animals cross), fly
           (planes, birds, comets cross the sky), launch (rockets take off, with smoke), orbit, fall (drops in),
           grow (rises up), explode (blows up), walk_to (a person walks over to "to"), point_at, talk (two people
           facing each other, gesturing), look_at, wave
   EFFECT: {effects}. Scene-wide: "effects": ["rain"] (weather, celebrations, fireworks).
   Timing is automatic: each object pops in when the narration first names it (so name things in the narration
   and use the same words in "model" or "label"); launches/explosions happen when the narration says so.
   Example (Moon landing): {{"type": "world", "env": "moon", "camera": "orbit", "objects": [
     {{"model": "lander", "where": "center"}}, {{"model": "astronaut", "where": "left", "action": "walk_to",
      "to": "flag", "label": "Buzz Aldrin"}}, {{"model": "flag", "where": "right"}}]}}
   Example (a celebration): {{"type": "world", "env": "city", "effects": ["fireworks"], "objects": [
     {{"model": "crowd", "where": "center", "effect": "confetti"}}, {{"model": "text", "text": "2000", "where": "back"}}]}}
2. "globe": WHERE in the world. {{"type": "globe", "places": ["Japan", "Brazil", "Paris"]}} (countries, US states,
   big cities; the globe turns to each one)
3. "bar_chart": ONLY real numbers the narration says. {{"type": "bar_chart", "unit": "%|$|km|people|...",
   "bars": [{{"label": "2010", "value": 12.5}}, ...]}} (2-8 bars, same unit)
4. "pie_chart": parts of a whole. {{"type": "pie_chart", "slices": [{{"label": "Coal", "value": 35}}, ...]}}
5. "timeline": WHEN things happened. {{"type": "timeline", "events": [{{"year": "1903", "label": "First flight",
   "model": "plane"}}, ...]}} (2-6 events)
6. "layers": things stacked in layers. {{"type": "layers", "shape": "slab" or "sphere", "layers": ["Crust",
   "Mantle", "Core"]}} (sphere = a cutaway ball like Earth's or the Sun's layers)
7. "pyramid": levels, smallest at top. {{"type": "pyramid", "levels": ["Top", "...", "Bottom"]}}
8. "process": steps in order. {{"type": "process", "steps": [{{"label": "Idea", "model": "lightbulb"}}, ...]}} (2-5)
9. "crowd": a share of people. {{"type": "crowd", "total": 20, "highlight": "1 in 4", "label": "1 in 4 adults"}}
10. "solar_system": planets. {{"type": "solar_system", "focus": "Mars"}} (focus optional)
11. "molecule": {{"type": "molecule", "formula": "H2O|CO2|CH4|NH3|O2|N2|NaCl|C6H6|glucose|ethanol"}}
12. "compare": sizes or options side by side. {{"type": "compare", "items": [{{"model": "person", "label": "You",
    "size": 1}}, {{"model": "elephant", "label": "Elephant", "size": 2.2}}]}}
13. "big_number": one striking number. {{"type": "big_number", "number": "93%", "label": "of ...", "model": MODEL}}
14. "title": only for the very first slide or a big chapter start. {{"type": "title", "text": "...",
    "models": [MODEL, MODEL]}}
CAMERA (any type): orbit, push, pull, rise, pan, still, fly, low, top.

Rules (most important):
- Show ONLY what the narration says: every object must be a thing, animal or person the narration names. No
  decorations, no symbols "for the idea" (no lightbulb for an idea, no trophy for success, no question mark)
  unless the narration says that word. 1-3 objects is best.
- The setting (env) is where the narration takes place. Slides in the same section stay in the same setting
  unless the story moves. Use "studio" when there's no real place.
- People: use a person model with the person's name as the label ("label": "Joe Pesci"). Two people talking:
  "action": "talk" with "to".
- When nothing physical fits: "big_number" for a number, "timeline" for dates, "globe" for places, or "title"
  with 1-3 key words. Never invent numbers for charts. Labels are short."""


def slide_rules(min_w=25, max_w=60):
    return f"""Each slide:
- "narration": what the narrator says ({min_w}-{max_w} words, 1-3 sentences). Spoken, natural, no stage directions,
  no emojis, numbers written as they are spoken.
- "caption": short on-screen headline (max 7 words).
- "scene": the 3D scene (see the kit below).
- "image_prompt": one sentence describing a realistic picture of this moment (used only if the 3D kit can't show
  it and the user has ComfyUI).
- "photo_query": a short search for a REAL photo that fits this slide (a real place, object, animal, event,
  artwork or famous person, e.g. "Saturn V launch", "Colosseum Rome", "humpback whale"), or "" when a photo
  wouldn't help. Use it on about one slide in three, never for abstract ideas. The photo is shown next to the 3D.
  For a movie, TV show, book or game, search for REAL things only: the filming location or real place, the
  actor's or author's name, the director, the real event it's based on (e.g. "Macaulay Culkin",
  "Home Alone house Winnetka") — never a plot moment or a character's name alone.
- "needs_real_image": true only if the 3D kit truly cannot show it (a specific famous person's face, a famous
  painting or landmark, an exact historical photo). Usually false.

{catalogue()}"""


# ---------------------------------------------------------------- cleaning what the model returns
NARRATION_KEYS = ("narration", "text", "voiceover", "voice_over", "script", "line", "spoken", "speech", "content")


def find_slides(data):
    def looks(v):
        return isinstance(v, list) and v and all(isinstance(x, (dict, str)) for x in v)
    if looks(data):
        return [x if isinstance(x, dict) else {"narration": x} for x in data]
    if isinstance(data, dict):
        for k in ("slides", "scenes", "items", "lines", "section", "script", "content"):
            v = data.get(k)
            if looks(v):
                return [x if isinstance(x, dict) else {"narration": x} for x in v]
        for v in data.values():
            if isinstance(v, (dict, list)):
                f = find_slides(v)
                if f:
                    return f
    return []


def clean_scene(sc, narration="", i=0):
    """Make any scene the model wrote safe to render. Unknown names are mapped or dropped."""
    if not isinstance(sc, dict):
        return SC.guess_scene(narration, i)
    sc = dict(sc)
    kind = str(sc.get("type") or "world").lower().replace(" ", "_").replace("-", "_")
    kind = {"chart": "bar_chart", "bar": "bar_chart", "bars": "bar_chart", "pie": "pie_chart", "map": "globe",
            "earth": "globe", "steps": "process", "stack": "layers", "people": "crowd", "number": "big_number",
            "stat": "big_number", "planets": "solar_system", "scene": "world", "objects": "world",
            "comparison": "compare", "intro": "title"}.get(kind, kind)
    if kind not in SC.TYPES:
        kind = "world"
    sc["type"] = kind
    if sc.get("camera") and str(sc["camera"]).lower() not in SC.CAMERAS:
        sc.pop("camera")
    if sc.get("env"):
        sc["env"] = envs.resolve(sc["env"])
    if kind == "world":
        objs = []
        for o in (sc.get("objects") or [])[:6]:
            if isinstance(o, str):
                o = {"model": o}
            if not isinstance(o, dict):
                continue
            raw = str(o.get("model") or o.get("name") or o.get("object") or "").strip()
            if raw.lower() in ("text", "3d_text", "number", "words") or (o.get("text") and not raw):
                name = "text"
            else:
                name = MD.resolve(raw)
                if not name or (name != raw.lower().replace(" ", "_") and raw.lower() not in MD.ALIASES):
                    # not an exact kit name: keep the writer's words, so the 3D library / Poly Pizza can find it
                    lib = MD.resolve_any(raw)
                    name = raw if (lib and str(lib).startswith("lib:")) or (not name and len(raw.split()) <= 3
                                                                          and raw) else (name or raw)
            if not name:
                continue
            o = dict(o, model=name)
            if str(o.get("action", "none")).lower() not in SC.ACTIONS:
                o["action"] = "none"
            if str(o.get("where", "")).lower().replace(" ", "_") not in SC.WHERE:
                o.pop("where", None)
            if o.get("label"):
                o["label"] = " ".join(str(o["label"]).split()[:5])
            objs.append(o)
        if not objs:
            g = SC.guess_scene(narration, i)
            g.update({k: sc[k] for k in ("camera",) if k in sc})
            if sc.get("env") and "env" in g:
                g["env"] = sc["env"]
            return g
        sc["objects"] = objs
        if not sc.get("env"):
            sc["env"] = "studio"
    elif kind in ("bar_chart", "pie_chart"):
        key = "bars" if kind == "bar_chart" else "slices"
        data = sc.get(key) or sc.get("data") or sc.get("bars") or sc.get("slices") or []
        good = []
        for b in data[:8]:
            if isinstance(b, dict):
                v = SC._num(b.get("value"), None)
                if v is not None:
                    good.append({"label": str(b.get("label", ""))[:20], "value": v})
        if len(good) < 2 or not _numbers_said(good, narration):
            return clean_scene(SC.guess_scene(narration, i), narration, i)
        sc[key] = good
    elif kind == "globe":
        pl = sc.get("places") or []
        if isinstance(pl, str):
            pl = [pl]
        from .earth import find_place
        sc["places"] = [p for p in pl if isinstance(p, str) and find_place(p)][:5]
        if not sc["places"] and not sc.get("points"):
            sc["places"] = []
    return sc


def _numbers_said(items, narration):
    """At least half of the chart's numbers should appear in the narration (no invented charts)."""
    if not narration:
        return True
    text = narration.lower().replace(",", "")
    from .speechtext import words as num_words
    hits = 0
    for it in items:
        v = it["value"]
        forms = {f"{v:g}", str(int(v)) if v == int(v) else f"{v:g}"}
        try:
            if v == int(v) and abs(v) < 1e7:
                forms.add(num_words(int(v)).lower())
        except Exception:
            pass
        from .sanity import _number_said
        if any(f and f in text for f in forms) or _number_said(v, narration):
            hits += 1
    return hits >= max(1, len(items) // 2)


def clean_slide(s, section="", i=0):
    if not isinstance(s, dict):
        return None
    nar = s.get("narration") or next((s[k] for k in NARRATION_KEYS if isinstance(s.get(k), str)), "")
    nar = re.sub(r"\s+", " ", str(nar)).strip()
    if not nar:
        return None
    cap = str(s.get("caption") or s.get("headline") or s.get("title") or "").strip()
    if len(cap.split()) > 9:
        cap = " ".join(cap.split()[:8])
    out = {"section": str(s.get("section") or section), "narration": nar, "caption": cap,
           "scene": clean_scene(s.get("scene"), nar, i), "image_prompt": str(s.get("image_prompt") or "")[:300],
           "visual": "comfy" if s.get("needs_real_image") is True else "3d",
           "photo_query": str(s.get("photo_query") or "").strip()[:80]}
    return out


# ---------------------------------------------------------------- writing
AUTO_MIN, AUTO_MAX = 2.0, 20.0   # Auto length: never shorter or longer than this (minutes)


def auto_guide(source=None):
    """A rough natural length for Auto (minutes), from how much source material there is (None = topic only)."""
    if not source:
        return None
    return max(3.0, min(AUTO_MAX, src_mod.source_words(source) / 320))


def make_outline(llm, topic, minutes, audience, tone, extra, log=print, cancel=None, source=None, language=""):
    auto = not minutes
    n_sections = max(2, min(16, round((minutes or 8) / 2.2)))
    src_block = ""
    if source:
        src_block = (f"\nResearch source: \"{source['title']}\" ({src_mod.source_words(source)} words). Numbered "
                     f"sections with their openings:\n{src_mod.source_digest(source)}\n\nBase the video on this "
                     "source. For every section add \"source_sections\": the numbers of the source sections it "
                     "draws from.\n")
    if auto:
        g = auto_guide(source)
        length_line = ("Length: choose the length this topic naturally needs: long enough to explain it properly with "
                       "specific facts and examples, with no padding, no repeating and no rushing. Most topics need "
                       "3-12 minutes; a big or deep one up to 20; a simple one 2-4."
                       + (f" The source has material for roughly {g:.0f} minutes." if g else "")
                       + f" Narration runs about {WORDS_PER_MIN} words a minute.")
    else:
        length_line = f"Length: about {minutes} minutes of narration (~{int(minutes * WORDS_PER_MIN)} words)."
    user = f"""Plan a 3D animated explainer video.
Topic: {topic}
{length_line}
Audience: {audience}
Tone: {tone}
{('Extra instructions: ' + extra) if extra else ''}
{src_block}{lang_rule(language)}
Return JSON: {{"title": "catchy YouTube title", "description": "2-3 sentence YouTube description",
"thumbnail_text": "2-4 punchy words", "tags": ["8-15 YouTube tags"],
"sections": [{{"title": "...", "summary": "what this section covers", "key_points": ["...", "..."]{', "words": 250' if auto else ''}{', "source_sections": [0, 2]' if source else ''}}}]}}
{('Use as many sections as the topic needs (2-14). For each give "words": how many words of narration it '
  'deserves (hook and recap 60-150, others 120-600), so the whole video is as long as it naturally should be.')
 if auto else f'Use exactly {n_sections} sections.'} The first is a hook that sparks curiosity; the last is a short recap with a
closing thought. Points must be factual and specific; no filler."""
    data = llm.chat_json("You are an expert YouTube scriptwriter for educational explainer videos. Reply with JSON "
                         "only.", user, log=log, cancel=cancel)
    secs = [s for s in data.get("sections", []) if isinstance(s, dict) and s.get("title")]
    if not secs:
        raise OllamaError("The outline had no sections. Try again or pick a bigger model.")
    tags = [str(t)[:40] for t in data.get("tags", []) if str(t).strip()] if isinstance(data.get("tags"), list) else []
    return {"title": str(data.get("title") or topic), "description": str(data.get("description", "")),
            "sections": secs, "thumbnail_text": str(data.get("thumbnail_text", ""))[:40], "tags": tags[:15]}


# The writer works in small pieces so no reply gets long enough to be cut off: the words first, about
# PART_WORDS at a time (no 3D catalogue in those requests), then the 3D scenes, SCENE_BATCH slides at a time.
PART_WORDS = 200
SCENE_BATCH = 3


def narration_rules(min_w=25, max_w=60):
    return f"""Each slide:
- "narration": what the narrator says ({min_w}-{max_w} words, 1-3 sentences). Spoken, natural, no stage directions,
  no emojis, numbers written as they are spoken.
- "caption": short on-screen headline (max 7 words).
- "photo_query": a short search for a REAL photo that fits this slide (a real place, object, animal, event,
  artwork or famous person, e.g. "Saturn V launch", "Colosseum Rome"), or "" when a photo wouldn't help. Use it on
  about one slide in three, never for abstract ideas. For a movie, TV show, book or game, search for REAL
  things only (the filming location, the actor's or author's name, the director) — never a plot moment."""


def _split_points(points, parts):
    """Share a section's key points out over its parts, in order."""
    points = [str(p) for p in points or []]
    if parts <= 1 or not points:
        return [points] * max(1, parts)
    out = [[] for _ in range(parts)]
    for k, p in enumerate(points):
        out[min(parts - 1, k * parts // len(points))].append(p)
    return out


def _write_part(llm, outline, idx, words, tone, prev_tail, part, parts, points, log, cancel, src_block, language):
    """One small request: the narration and captions of a few slides (no scenes)."""
    sec = outline["sections"][idx]
    n_slides = max(1, round(words / 40))
    others = "; ".join(f"{i + 1}. {s['title']}" for i, s in enumerate(outline["sections"]))
    last_sec = idx == len(outline["sections"]) - 1
    first = idx == 0 and part == 0
    end_of_video = last_sec and part == parts - 1
    where = (f"This is part {part + 1} of {parts} of this section." if parts > 1 else "")
    user = f"""Video title: {outline['title']}
All sections: {others}
Section {idx + 1}: "{sec['title']}" — {sec.get('summary', '')}
{where}
Cover in this part: {json.dumps(points)}
Tone: {tone}
Write about {words} words of narration split into about {n_slides} slide(s).
{('The narration so far ended with: "' + prev_tail + '". Continue smoothly; do not repeat it or re-introduce the video.') if prev_tail else 'This is the very start: open with a strong hook (a surprising fact or a vivid moment).'}
{'This is the end of the video: finish with a short closing thought. No "thanks for watching", no like/subscribe.' if end_of_video else 'Do not wrap up yet.'}
{FILLER_RULE}
{src_block}{lang_rule(language)}
{narration_rules()}

Return JSON: {{"slides": [{{"narration": "...", "caption": "...", "photo_query": ""}}, ...]}}"""
    best = []
    for attempt in range(2):
        try:
            data = llm.chat_json("You write narration for animated explainer videos. Reply with JSON only.", user,
                                 log=log, cancel=cancel, num_ctx=ctx_for(user, words * 1.6))
        except OllamaError as e:
            if "Cancelled" in str(e) or "Can't reach" in str(e):
                raise
            log(f"  section {idx + 1}{f' part {part + 1}' if parts > 1 else ''}: {e}")
            data = None
        out = [clean_slide(dict(x, scene=None) if isinstance(x, dict) else x, sec["title"], k)
               for k, x in enumerate(find_slides(data))]
        out = [x for x in out if x]
        got = sum(word_count(x["narration"]) for x in out)
        if got > sum(word_count(x["narration"]) for x in best):
            best = out
        if got >= words * 0.6 or attempt == 1:
            break
        log(f"  only {got} of ~{words} words, asking for more detail")
        user += (f"\n\nYour previous attempt had only {got} words. Write about {words} words across about "
                 f"{n_slides} slide(s), with concrete facts and examples.")
    if first and best:
        best[0]["_title_ok"] = True
    return best


def write_section(llm, outline, idx, words, tone, prev_tail, log=print, cancel=None, source=None, language=""):
    """A section's slides: the words in parts of about PART_WORDS, then the scenes a few slides at a time."""
    sec = outline["sections"][idx]
    src_block = ""
    if source:
        txt = src_mod.source_text_for(source, sec.get("source_sections"),
                                      sec["title"] + " " + " ".join(map(str, sec.get("key_points", []))))
        if txt:
            src_block = ("\nSource material for this section (stick to these facts; explain them in your own words, "
                         f"do not mention 'the article'):\n<<<\n{txt}\n>>>\n")
    parts = max(1, round(words / PART_WORDS))
    shares = [words // parts + (1 if k < words % parts else 0) for k in range(parts)]
    points = _split_points(sec.get("key_points", []), parts)
    slides, tail = [], prev_tail
    for k in range(parts):
        if cancel and cancel():
            raise OllamaError("Cancelled")
        if parts > 1:
            log(f"  part {k + 1}/{parts}")
        got = _write_part(llm, outline, idx, shares[k], tone, tail, k, parts, points[k], log, cancel, src_block,
                          language)
        slides += got
        if got:
            tail = got[-1]["narration"][-200:]
    if slides:
        add_scenes(llm, slides, outline["title"], log, cancel)
    return slides


def add_scenes(llm, slides, title, log=print, cancel=None, batch=None):
    """Give slides (already written) their 3D scenes, a few at a time; the words stay exactly as they are. A slide
    the writer gives no usable scene keeps the scene picked from its own words."""
    batch = batch or SCENE_BATCH
    for b in range(0, len(slides), batch):
        if cancel and cancel():
            raise OllamaError("Cancelled")
        chunk = slides[b:b + batch]
        numbered = "\n".join(f"{i + 1}. [{s.get('caption', '')}] {s['narration']}" for i, s in enumerate(chunk))
        title_ok = any(s.get("_title_ok") for s in chunk)
        need_cap = any(not s.get("caption") for s in chunk)
        user = f"""Video: {title}
Design the 3D scene for each numbered slide below (its caption in [brackets], then what the narrator says).
{numbered}
{'Slide 1 opens the video and may use a "title" scene.' if title_ok else ''}
For each slide also give "image_prompt": one sentence describing a realistic picture of that moment, and
"needs_real_image": true only if the 3D kit truly cannot show it (a specific famous face, painting or landmark).

{catalogue()}

Return JSON: {{"scenes": [{{"scene": {{...}}, "image_prompt": "...", "needs_real_image": false{', "caption": "max 7 words"' if need_cap else ''}}}, ...]}}
with exactly {len(chunk)} items, in the same order as the slides."""
        try:
            data = llm.chat_json("You design 3D scenes for explainer videos. Reply with JSON only.", user, log=log,
                                 cancel=cancel, num_ctx=ctx_for(user, 160 * len(chunk)))
        except OllamaError as e:
            if "Cancelled" in str(e) or "Can't reach" in str(e):
                raise
            log(f"  scenes {b + 1}-{b + len(chunk)}: {e} (using scenes from the words)")
            data = None
        got = _scene_items(data)
        for i, sl in enumerate(chunk):
            it = got[i] if i < len(got) else {}
            sc = it.get("scene") if isinstance(it.get("scene"), dict) else (it if it.get("type") else None)
            if sc:
                sl["scene"] = clean_scene(sc, sl["narration"], b + i)
            if it.get("image_prompt"):
                sl["image_prompt"] = str(it["image_prompt"])[:300]
            if it.get("needs_real_image") is True:
                sl["visual"] = "comfy"
            if not sl.get("caption") and isinstance(it.get("caption"), str) and it["caption"].strip():
                sl["caption"] = " ".join(it["caption"].split()[:8])
            sl.pop("_title_ok", None)
    return slides


def _scene_items(data):
    """The list of scene items in whatever shape the writer used."""
    if isinstance(data, list):
        return [x if isinstance(x, dict) else {} for x in data]
    if isinstance(data, dict):
        for k in ("scenes", "slides", "items", "results"):
            if isinstance(data.get(k), list):
                return [x if isinstance(x, dict) else {} for x in data[k]]
        if isinstance(data.get("scene"), dict):
            return [data]
    return []


def scenes_for_narrations(llm, narrations, title, log=print, cancel=None, batch=None):
    """Pick a 3D scene for lines that are already written (your own script, or a fallback)."""
    slides = [x for x in (clean_slide({"narration": t}, "", i) for i, t in enumerate(narrations)) if x]
    add_scenes(llm, slides, title, log, cancel, batch)
    from . import sanity
    sanity.fix_all(slides, title, log)
    for s in slides:   # your own script has no captions yet: a short one from the scene or the words
        if not s.get("caption"):
            words = re.findall(r"[\w'’-]+", s["narration"])
            s["caption"] = " ".join(words[:5])
    log(f"  scenes {len(slides)}/{len(slides)}")
    return slides


def split_text(text, target=40, max_words=65):
    sents = re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", text.strip()))
    chunks, cur = [], ""
    for s in sents:
        if cur and word_count(cur + " " + s) > max_words:
            chunks.append(cur.strip())
            cur = s
        else:
            cur = (cur + " " + s).strip()
            if word_count(cur) >= target:
                chunks.append(cur)
                cur = ""
    if cur:
        chunks.append(cur)
    return [c for c in chunks if c]


def project_from_text(llm, text, title="My video", log=print, cancel=None, use_llm=True, short=False):
    """Your own script, read as written. Blank lines or '## Section' lines start new sections."""
    slides = []
    section = "Intro"
    for block in re.split(r"\n\s*\n", text.strip()):
        b = block.strip()
        if not b:
            continue
        m = re.match(r"^#+\s*(.+)$", b.split("\n", 1)[0])
        if m:
            section = m.group(1).strip()
            b = b.split("\n", 1)[1].strip() if "\n" in b else ""
            if not b:
                continue
        for c in split_text(b, 30 if short else 40, 50 if short else 65):
            slides.append({"section": section, "narration": c})
    if not slides:
        raise OllamaError("The script is empty.")
    if use_llm and llm:
        log(f"Designing 3D scenes for {len(slides)} slides with {llm.model}…")
        done = scenes_for_narrations(llm, [s["narration"] for s in slides], title, log, cancel)
        for s, d in zip(slides, done):
            d["section"] = s["section"]
        slides = done
    else:
        slides = [clean_slide({"narration": s["narration"], "caption": ""}, s["section"], i)
                  for i, s in enumerate(slides)]
    return {"title": title, "topic": title, "description": "", "format": "short" if short else "long",
            "tags": [], "slides": slides}


def auto_plan(secs, source=None):
    """Words per section for Auto length: the writer's own estimate for each section (sensible defaults when it
    gives none), kept between AUTO_MIN and AUTO_MAX minutes in total."""
    n = len(secs)
    plan = []
    for i, sec in enumerate(secs):
        edge = i in (0, n - 1)
        try:
            w = int(float(str(sec.get("words", "")).split()[0]))
        except (ValueError, IndexError):
            w = 0
        if w <= 0:
            w = 110 if edge else 300
        plan.append(max(50, min(160 if edge else 700, w)))
    total = sum(plan)
    lo, hi = AUTO_MIN * WORDS_PER_MIN, AUTO_MAX * WORDS_PER_MIN
    g = auto_guide(source)
    if g:   # with a source, don't stray far from how much material there is
        lo, hi = max(lo, g * 0.5 * WORDS_PER_MIN), min(hi, g * 1.6 * WORDS_PER_MIN)
    if total and not lo <= total <= hi:
        k = (lo if total < lo else hi) / total
        plan = [max(40, int(w * k)) for w in plan]
    return plan


def generate_project(llm, topic, minutes=10, audience="curious adults", tone="friendly, clear, a little funny",
                     extra="", log=print, progress=None, cancel=None, source=None, language="English",
                     no_filler=True):
    if source:
        log(f"Source: {source['title']} — {len(source['sections'])} sections, {src_mod.source_words(source)} words")
        topic = topic or source["title"]
    log(f"Planning the outline with {llm.model}…")
    outline = make_outline(llm, topic, minutes, audience, tone, extra, log, cancel, source, language)
    secs = outline["sections"]
    n = len(secs)
    log(f"Title: {outline['title']}  ({n} sections)")
    if minutes:
        weights = [0.7 if i in (0, n - 1) else 1.0 for i in range(n)]
        total = minutes * WORDS_PER_MIN
        plan = [int(total * w / sum(weights)) for w in weights]
    else:
        plan = auto_plan(secs, source)
        log(f"Auto length: about {sum(plan) / WORDS_PER_MIN:.1f} minutes ({sum(plan)} words)")
    slides = []
    for i, sec in enumerate(secs):
        if cancel and cancel():
            raise OllamaError("Cancelled")
        log(f"Writing section {i + 1}/{n}: {sec['title']} (~{plan[i]} words)")
        prev = slides[-1]["narration"][-200:] if slides else ""
        got = write_section(llm, outline, i, plan[i], tone, prev, log, cancel, source, language)
        if not got:
            log(f"⚠ Skipped section {i + 1}: the AI writer didn't return anything usable.")
        slides.extend(got)
        if progress:
            progress((i + 1) / n)
    if no_filler:
        for s in slides:
            s["narration"] = strip_filler(s["narration"])
        slides = [s for s in slides if s["narration"].strip()]
    if not slides:
        raise OllamaError("The AI writer didn't return any usable slides. Check that Ollama is running, or pick a "
                          "bigger model.")
    finish(slides, topic=f"{outline.get('title', '') if isinstance(outline, dict) else ''} {topic}".strip())
    words = sum(word_count(s["narration"]) for s in slides)
    log(f"Script done: {len(slides)} slides, {words} words (~{words / WORDS_PER_MIN:.1f} min)")
    desc = outline["description"]
    if source and source.get("url"):
        desc += f"\n\nSource: {source['title']} — {source['url']}"
        if "wikipedia.org" in source["url"]:
            desc += " (text available under CC BY-SA 4.0)"
    return {"title": outline["title"], "topic": topic, "description": desc, "format": "long",
            "thumbnail_text": outline.get("thumbnail_text", ""), "tags": outline.get("tags", []),
            "language": language, "slides": slides,
            "source": {"title": source.get("title", ""), "url": source.get("url", "")} if source else None}


def generate_short(llm, topic, seconds=50, tone="punchy, surprising, clear", log=print, cancel=None, source=None,
                   language="English"):
    """A vertical YouTube Short: a hook in the first line, one idea, about 50 seconds."""
    words = int(seconds * 2.6)
    src_block = ""
    if source:
        src_block = f"\nUse only facts from this source:\n<<<\n{src_mod.source_digest(source, 5000)}\n>>>\n"
    user = f"""Write a YouTube Short (vertical, under 60 seconds) about: {topic or (source or {}).get('title', '')}
About {words} words in total, split into 5-8 slides of 12-25 words each.
Slide 1 is the hook: a surprising fact or question in the first 3 seconds. One clear idea, fast pace, a satisfying
payoff at the end. Tone: {tone}.
{FILLER_RULE}
{src_block}{lang_rule(language)}
{narration_rules(12, 25)}

Return JSON: {{"title": "Short title with #shorts", "description": "1-2 sentences", "tags": ["..."],
"slides": [{{"narration": "...", "caption": "...", "photo_query": ""}}]}}"""
    data = llm.chat_json("You write viral but accurate YouTube Shorts with 3D animation. Reply with JSON only.", user,
                         log=log, cancel=cancel, num_ctx=ctx_for(user, words * 1.6))
    slides = [clean_slide(dict(s, scene=None) if isinstance(s, dict) else s, "Short", i)
              for i, s in enumerate(find_slides(data))]
    slides = [s for s in slides if s]
    if not slides:
        raise OllamaError("The AI writer didn't return a usable Short. Try again or pick a bigger model.")
    slides[0]["_title_ok"] = True
    add_scenes(llm, slides, str(data.get("title") or topic) if isinstance(data, dict) else topic, log, cancel)
    for s in slides:
        s["narration"] = strip_filler(s["narration"])
    finish(slides, topic=str(data.get("title") or topic) if isinstance(data, dict) else topic)
    title = str(data.get("title") or topic) if isinstance(data, dict) else topic
    return {"title": title, "topic": topic, "description": str(data.get("description", "")) if isinstance(data, dict)
            else "", "format": "short", "tags": data.get("tags", []) if isinstance(data, dict) else [],
            "language": language, "slides": slides}


def finish(slides, fix=True, topic=""):
    """Small fixes after writing: every scene checked against its narration (sanity.py), first slide of every
    section marked, cameras vary."""
    if fix:
        from . import sanity
        sanity.fix_all(slides, topic, log=None)
    prev_sec, prev_cam = None, None
    rng = random.Random(len(slides))
    for i, s in enumerate(slides):
        s["_first_in_section"] = s.get("section") != prev_sec
        prev_sec = s.get("section")
        sc = s.get("scene") or {}
        cam = sc.get("camera")
        if not cam or cam == prev_cam:
            sc["camera"] = rng.choice([c for c in ("orbit", "push", "rise", "pan", "fly", "low", "pull")
                                       if c != prev_cam])
        prev_cam = sc["camera"]
        if not s.get("caption"):
            s["caption"] = " ".join(s["narration"].split()[:6]).rstrip(",.;:") + "…"
        s["scene"] = sc
    return slides


def suggest_topics(llm, niche="", n=12, log=print, cancel=None, short=False):
    kind = "YouTube Shorts (one surprising idea each)" if short else "educational explainer videos"
    user = f"""Suggest {n} topics for 3D animated {kind}{(' about: ' + niche) if niche else ' across space, science, history, nature, money, technology and the human body'}.
Favour topics that look great in 3D: places, machines, space, animals, cities, how things work, big numbers.
Return JSON: {{"topics": [{{"title": "the video title", "hook": "one sentence on why people will click"}}]}}"""
    data = llm.chat_json("You are a YouTube content strategist. Reply with JSON only.", user, log=log, cancel=cancel)
    out = []
    for t in (data.get("topics", []) if isinstance(data, dict) else data) or []:
        if isinstance(t, dict) and t.get("title"):
            out.append({"title": str(t["title"]).strip(), "hook": str(t.get("hook", "")).strip()})
        elif isinstance(t, str):
            out.append({"title": t.strip(), "hook": ""})
    return out


def youtube_description(project, chapters=None, music_credit=""):
    lines = [project.get("description", "").strip()]
    if chapters and len(chapters) >= 3:
        lines.append("\nChapters:")
        lines += [f"{ts} {name}" for ts, name in chapters]
    if music_credit:
        lines.append("\n" + music_credit)
    tags = [t for t in project.get("tags", []) if t][:3]
    if tags:
        lines.append("\n" + " ".join("#" + re.sub(r"\W+", "", t) for t in tags))
    return "\n".join(l for l in lines if l is not None).strip() + "\n"


# ---------------------------------------------------------------- redo one scene (scene approval)
def _brief(scene):
    sc = scene or {}
    objs = [str(o.get("model") if isinstance(o, dict) else o) for o in (sc.get("objects") or [])][:4]
    return f"{sc.get('type', 'world')} in {sc.get('env', '?')} with {', '.join(objs) or 'no objects'}"


def redo_scene(llm, slide, title, tried=(), log=print, cancel=None):
    """A NEW 3D scene for this slide's line, different from the ones already tried. Falls back to an offline
    idea (another_idea) if the AI writer isn't available, so a redo always gives something new."""
    avoid = "\n".join("- " + _brief(t) for t in list(tried)[-5:])
    user = f"""Video: {title}
Narration: {slide.get('narration', '')}
Design ONE new 3D scene for this line. It must look clearly different from these earlier tries (another scene
type, place, objects or camera):
{avoid or '- (none yet)'}

{catalogue()}

Return JSON: {{"caption": "max 7 words", "scene": {{...}}}}"""
    try:
        if llm is None:
            raise OllamaError("no AI writer")
        data = llm.chat_json("You design 3D scenes for explainer videos. Reply with JSON only.", user, log=log,
                             cancel=cancel, num_ctx=ctx_for(user, 120))
        s = clean_slide(dict(data if isinstance(data, dict) else {}, narration=slide.get("narration") or "x"))
        if s and s.get("scene") and _brief(s["scene"]) not in {_brief(t) for t in tried}:
            return s["scene"]
    except OllamaError as e:
        if "Cancelled" in str(e):
            raise
    return another_idea(slide, tried)


def another_idea(slide, tried=()):
    """An offline scene idea from the line's words, varied (place, camera, layout) so each try differs."""
    import random
    from . import envs
    seen = {_brief(t) for t in tried}
    rng = random.Random()
    places = [e for e in envs.ENVS if e not in ("space",)]
    sc = None
    text = slide.get("narration") or ""
    num = re.search(r"\d[\d,.]*\s*(%|percent|million|billion|thousand)?", text)
    words = [w for w in re.findall(r"[A-Za-z][a-z]{4,}", text) if w.lower() not in SC._STOP]
    for _ in range(12):
        roll = rng.random()
        if num and roll < 0.25:
            sc = {"type": "big_number", "number": num.group(0).replace("percent", "%").strip(),
                  "label": " ".join(words[:3])}
        elif roll < 0.4 and words:
            sc = {"type": "title", "text": " ".join(rng.sample(words, min(3, len(words))))}
        else:
            sc = dict(SC.guess_scene(text, rng.randrange(1000)))
            if sc.get("type", "world") == "world":
                sc["env"] = rng.choice(places)
                objs = [dict(o) if isinstance(o, dict) else {"model": o} for o in (sc.get("objects") or [])]
                rng.shuffle(objs)
                slots = rng.sample(["center", "left", "right", "back_left", "back_right", "front_left"], len(objs)) \
                    if len(objs) <= 6 else []
                for o, w in zip(objs, slots):
                    o["where"] = w
                    if rng.random() < 0.3:
                        o["action"] = rng.choice(["spin", "bob", "turn", "pulse"])
                sc["objects"] = objs
        sc["camera"] = rng.choice(SC.CAMERAS)
        if _brief(sc) not in seen:
            break
    return sc


# ---------------------------------------------------------------- other languages
LABEL_KEYS = ("objects", "steps", "bars", "slices", "events", "items")


def scene_texts(scene):
    """[(getter path, text)] for every bit of text shown in a scene (labels, steps, chart names, big text)."""
    out = []
    sc = scene or {}
    for key in LABEL_KEYS:
        for j, o in enumerate(sc.get(key) or []):
            if isinstance(o, dict) and o.get("label"):
                out.append(((key, j, "label"), str(o["label"])))
            if isinstance(o, dict) and key == "objects" and o.get("text"):
                out.append(((key, j, "text"), str(o["text"])))
    for key in ("layers", "levels"):
        for j, o in enumerate(sc.get(key) or []):
            if isinstance(o, str) and o.strip():
                out.append(((key, j, None), o))
    for key in ("label", "text", "subtitle", "title"):
        if isinstance(sc.get(key), str) and sc[key].strip() and not re.fullmatch(r"[\d.,%$€£ ]+", sc[key]):
            out.append(((key, None, None), sc[key]))
    return out


def _set_text(scene, path, value):
    key, j, field = path
    if j is None:
        scene[key] = value
    elif field is None:
        scene[key][j] = value
    else:
        scene[key][j][field] = value


def translate_project(llm, project, language, log=print, cancel=None, batch=6):
    """A copy of the project with narration, captions, sections and every on-screen label in `language`.
    Scenes, pictures and timing choices stay the same."""
    import copy
    p = copy.deepcopy(project)
    p["language"] = language
    slides = p.get("slides") or []
    for b in range(0, len(slides), batch):
        if cancel and cancel():
            raise OllamaError("Cancelled")
        chunk = slides[b:b + batch]
        items = []
        for sl in chunk:
            items.append({"narration": sl.get("narration", ""), "caption": sl.get("caption", ""),
                          "section": sl.get("section", ""),
                          "labels": [t for _, t in scene_texts(sl.get("scene"))]})
        user = (f"Translate this explainer video's text into {language}. Natural spoken {language} for the "
                "narration (numbers written as they are spoken), short captions, labels kept as short as the "
                "originals. Keep names of people and places as they are usually written in "
                f"{language}.\n\n" + json.dumps({"slides": items}, ensure_ascii=False) +
                f'\n\nReturn JSON in the same shape: {{"slides": [...]}} with exactly {len(chunk)} slides and the '
                "same number of labels in each.")
        try:
            data = llm.chat_json(f"You are a professional translator into {language}. Reply with JSON only.", user,
                                 log=log, cancel=cancel, num_ctx=ctx_for(user, 120 * len(chunk)))
            got = (data or {}).get("slides") if isinstance(data, dict) else None
        except OllamaError as e:
            if "Cancelled" in str(e):
                raise
            got = None
        if not got or len(got) != len(chunk):
            raise OllamaError(f"The translation into {language} didn't come back complete; try again.")
        for sl, tr in zip(chunk, got):
            if not isinstance(tr, dict) or not str(tr.get("narration") or "").strip():
                raise OllamaError(f"A line of the {language} translation is missing; try again.")
            sl["narration"] = str(tr["narration"]).strip()
            for k in ("caption", "section"):
                if tr.get(k) is not None:
                    sl[k] = str(tr[k]).strip()
            labels = tr.get("labels") or []
            for (path, _), new in zip(scene_texts(sl.get("scene")), labels):
                if isinstance(new, str) and new.strip():
                    _set_text(sl["scene"], path, new.strip())
            for k in ("_cues", "photo_query"):
                sl.pop(k, None)
        log(f"  {language}: {min(len(slides), b + batch)}/{len(slides)} slides translated")
    if p.get("title"):
        try:
            t = llm.chat_json(f"Translate into {language}. Reply with JSON only.",
                              json.dumps({"title": p["title"]}, ensure_ascii=False) + ' -> {"title": "..."}',
                              log=log, cancel=cancel)
            if isinstance(t, dict) and str(t.get("title") or "").strip():
                p["title"] = str(t["title"]).strip()
        except OllamaError:
            pass
    return p
