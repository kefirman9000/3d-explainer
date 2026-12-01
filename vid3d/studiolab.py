"""Background music made by Studio Lab (github.com/kefirman9000/studio-lab), your own music generator.

Every video gets new, original music, so there's nothing to license and nothing for Content ID to match.
3D Explainer runs Studio Lab's command line:
    <Studio Lab>\\runtime\\python\\python.exe studiolab.py generate --style lofi --mood chill ... --out <folder>
(the installer's own Python), or the Python you run Studio Lab with if it isn't installed with the installer.

Tracks are made to cover the whole video: one long track, or a few joined with crossfades for long videos, so
the music never stops and restarts.
"""
import glob
import hashlib
import os
import shutil
import subprocess
import sys
import time
import wave

# label -> (style id, mood, energy, leave out the lead melody?)
PRESETS = {
    "lofi": ("Lo-fi chill", "lofi", "chill", 0.3, True),
    "ambient": ("Calm ambient", "ambient", "dreamy", 0.2, False),
    "cinematic": ("Cinematic documentary", "cinematic", "mysterious", 0.35, True),
    "piano": ("Soft piano", "film_piano", "melancholic", 0.25, False),
    "uplifting": ("Uplifting", "hopecore", "happy", 0.4, True),
    "downtempo": ("Downtempo", "downtempo", "chill", 0.3, True),
    "jazzhop": ("Jazz hop", "jazz_hop", "chill", 0.3, True),
    "synthwave": ("Retro synthwave", "synthwave", "dreamy", 0.35, True),
    "neoclassical": ("Neoclassical strings", "neoclassical", "romantic", 0.3, False),
    "bossa": ("Bossa nova", "bossa_nova", "chill", 0.3, True),
    # more background-friendly genres (all real Studio Lab ids)
    "triphop": ("Trip hop", "trip_hop", "mysterious", 0.3, True),
    "deephouse": ("Deep house", "deep_house", "chill", 0.35, True),
    "tropical": ("Tropical house", "tropical_house", "happy", 0.35, True),
    "futuregarage": ("Future garage", "future_garage", "melancholic", 0.3, True),
    "vaporwave": ("Vaporwave", "vaporwave", "dreamy", 0.25, True),
    "smoothjazz": ("Smooth jazz", "smooth_jazz", "chill", 0.3, True),
    "jazz": ("Jazz", "jazz", "chill", 0.3, True),
    "funk": ("Funk", "funk", "happy", 0.4, True),
    "motown": ("Motown soul", "motown", "happy", 0.35, True),
    "folk": ("Acoustic folk", "folk", "happy", 0.3, True),
    "country": ("Country", "country", "happy", 0.35, True),
    "western": ("Wild west", "western", "mysterious", 0.35, True),
    "blues": ("Blues", "blues", "melancholic", 0.3, True),
    "reggae": ("Reggae", "reggae", "chill", 0.3, True),
    "afrobeat": ("Afrobeat", "afrobeat", "energetic", 0.4, True),
    "bollywood": ("Bollywood", "bollywood", "happy", 0.4, True),
    "tango": ("Tango", "tango", "romantic", 0.35, True),
    "samba": ("Samba", "samba", "happy", 0.4, True),
    "epicchoir": ("Epic choir", "epic_choir", "epic", 0.45, True),
    "trailer": ("Hybrid trailer", "hybrid_trailer", "epic", 0.5, True),
    "adventure": ("Adventure orchestra", "adventure", "epic", 0.4, True),
    "tension": ("Tension / suspense", "tension", "dark", 0.3, True),
    "journey": ("Cinematic journey", "cinematic_journey", "dreamy", 0.35, True),
    "baroque": ("Baroque", "baroque", "happy", 0.3, False),
    "classical": ("Classical (Mozart era)", "classical_period", "happy", 0.3, False),
    "pianominiature": ("Piano miniature", "piano_miniature", "melancholic", 0.2, False),
    "electroswing": ("Electro swing", "electro_swing", "happy", 0.4, True),
    "citypop": ("City pop", "city_pop", "happy", 0.35, True),
    "chiptune": ("Chiptune / 8-bit", "chiptune", "happy", 0.4, True),
    "ps1": ("90s video game", "ps1_game", "dreamy", 0.35, True),
    "postrock": ("Post-rock", "post_rock", "melancholic", 0.35, True),
    "boombap": ("Boom bap", "boombap", "chill", 0.35, True),
    "phonk": ("Phonk", "phonk", "dark", 0.45, True),
    "horror": ("Horror / dread", "horror", "dark", 0.3, True),
    "spookytv": ("Spooky TV theme", "spooky_tv_theme", "mysterious", 0.35, True),
    "christmas": ("Christmas orchestral (joyful)", "christmas_joyful", "happy", 0.4, True),
    "christmaslofi": ("Christmas lo-fi", "christmas_lofi", "chill", 0.3, True),
    "christmasmagic": ("Christmas magic (celesta)", "christmas_magic", "dreamy", 0.3, True),
    "gamelan": ("Gamelan", "gamelan", "dreamy", 0.3, True),
}
MOODS = ["chill", "happy", "dreamy", "mysterious", "melancholic", "romantic", "epic", "energetic", "dark",
         "aggressive"]
AUTO = "auto"
_TOPIC_HINTS = [  # words in the title/topic -> preset, for "Auto (fits the topic)"
    (("war", "battle", "empire", "ancient", "history", "medieval", "king", "queen", "revolution", "mystery",
      "unsolved", "disaster", "titanic", "pyramid"), "cinematic"),
    (("space", "planet", "galaxy", "universe", "star", "black hole", "ocean", "deep sea", "quantum", "brain",
      "sleep", "dream", "physics"), "ambient"),
    (("money", "invest", "business", "productivity", "habit", "career", "economy", "tech", "ai ", "startup",
      "success", "learn"), "uplifting"),
    (("art", "painting", "music", "poet", "love", "life of", "biography"), "neoclassical"),
    (("food", "travel", "coffee", "city", "culture"), "bossa"),
    (("christmas", "santa", "holiday", "winter", "snow"), "christmas"),
    (("horror", "haunted", "ghost", "murder", "serial", "creepy"), "tension"),
    (("game", "gaming", "nintendo", "retro", "arcade", "console"), "chiptune"),
    (("jazz", "blues", "new orleans", "harlem"), "jazz"),
    (("cowboy", "wild west", "frontier", "outlaw"), "western"),
    (("india", "bollywood"), "bollywood"), (("africa", "nigeria", "ghana"), "afrobeat"),
    (("brazil", "rio", "carnival"), "samba"), (("argentina", "buenos aires"), "tango"),
    (("japan", "tokyo", "anime"), "citypop"),
]
SECONDS_PER_LENGTH = 240.0  # roughly: --length 0.5 ran 131 s, 2.0 ran 464 s (lo-fi, 75 bpm)


def choose(preset, title=""):
    if str(preset).startswith("style:"):    # any Studio Lab genre: "style:<id>" or "style:<id>:<mood>"
        return preset
    if preset != AUTO:
        return preset if preset in PRESETS else "lofi"
    t = f" {title.lower()} "
    for words, key in _TOPIC_HINTS:
        if any(w in t for w in words):
            return key
    return "lofi"


def preset_info(preset):
    """(label, style id, mood, energy, mute the lead) for a preset or any genre ("style:<id>[:<mood>]")."""
    if str(preset).startswith("style:"):
        parts = preset.split(":")
        style = parts[1]
        mood = parts[2] if len(parts) > 2 and parts[2] in MOODS else "chill"
        return (style.replace("_", " "), style, mood, 0.32, True)
    return PRESETS.get(preset, PRESETS["lofi"])


def all_genres(folder=""):
    """[(category, label, id)] for every genre your Studio Lab can make (from its docs/GENRES.md); the presets
    if Studio Lab isn't found."""
    import re
    folder = folder or find("")
    path = os.path.join(folder, "docs", "GENRES.md") if folder else ""
    out, cat = [], ""
    if path and os.path.isfile(path):
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.startswith("## "):
                    cat = re.sub(r"\s*\(\d+\)\s*$", "", line[3:].strip())
                m = re.match(r"\|\s*(.+?)\s*\|\s*`([a-z0-9_]+)`\s*\|", line)
                if m:
                    out.append((cat, m.group(1), m.group(2)))
    if not out:
        out = [("Presets", v[0], v[1]) for v in PRESETS.values()]
    return out


def candidates(custom=""):
    """Folders where Studio Lab may be (the one you chose first)."""
    home = os.path.expanduser("~")
    out = [custom] if custom else []
    la = os.environ.get("LOCALAPPDATA") or os.path.join(home, "AppData", "Local")
    out += [os.path.join(la, "Programs", "Studio Lab")]
    for base in ("Desktop", "Downloads", "Documents", ""):
        root = os.path.join(home, base) if base else home
        out += sorted(glob.glob(os.path.join(root, "studio-lab*"))) + sorted(glob.glob(os.path.join(root, "Studio Lab*")))
    here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # next to this app
    out += sorted(glob.glob(os.path.join(here, "studio-lab*")))
    return out


def find(custom=""):
    """The Studio Lab folder (with studiolab.py), or ''."""
    for d in candidates(custom):
        if d and os.path.isfile(os.path.join(d, "studiolab.py")):
            return os.path.abspath(d)
        if d and os.path.isdir(d):  # a zip unpacked one level deeper (studio-lab-main\studio-lab-main)
            inner = [x for x in glob.glob(os.path.join(d, "*", "studiolab.py"))]
            if inner:
                return os.path.dirname(os.path.abspath(inner[0]))
    return ""


def python_for(folder):
    """The Python that runs Studio Lab: its own (installer), its venv, or the system one."""
    for p in (os.path.join(folder, "runtime", "python", "python.exe"),
              os.path.join(folder, ".venv", "Scripts", "python.exe"), os.path.join(folder, "venv", "Scripts", "python.exe"),
              os.path.join(folder, ".venv", "bin", "python"), os.path.join(folder, "venv", "bin", "python")):
        if os.path.isfile(p):
            return [p]
    if sys.platform == "win32" and shutil.which("py"):
        return ["py", "-3"]
    for name in ("python", "python3"):
        if shutil.which(name):
            return [shutil.which(name)]
    return [sys.executable]


def _duration(path):
    with wave.open(path, "rb") as w:
        return w.getnframes() / float(w.getframerate())


def generate(folder, preset, seconds, out_dir, seed, log=print, cancel=None, timeout=1800):
    """One track (WAV) from Studio Lab. Returns its path."""
    label, style, mood, energy, no_lead = preset_info(preset)
    length = max(0.3, min(2.0, seconds / SECONDS_PER_LENGTH))
    tmp = os.path.join(out_dir, f"_studiolab_{seed}")
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp, exist_ok=True)
    cmd = python_for(folder) + [os.path.join(folder, "studiolab.py"), "generate", "--style", style, "--mood", mood,
                                "--seed", str(seed), "--length", f"{length:.2f}", "--energy", str(energy),
                                "--ending", "fade", "--builds", "subtle", "--out", tmp, "--formats", "wav"]
    if no_lead:
        cmd += ["--mute", "lead"]  # the melody would fight the voice; chords, bass and drums stay
    log(f"Studio Lab: making {label.lower()} music (about {int(seconds // 60)}:{int(seconds % 60):02d})…")
    flags = 0x08000000 if sys.platform == "win32" else 0  # no console window
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    p = subprocess.Popen(cmd, cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         encoding="utf-8", errors="replace", creationflags=flags, env=env)
    t0, tail = time.time(), []
    for line in p.stdout:
        tail = (tail + [line.rstrip()])[-15:]
        if cancel and cancel():
            p.kill()
            raise RuntimeError("stopped")
        if time.time() - t0 > timeout:
            p.kill()
            raise RuntimeError("Studio Lab took too long")
    p.wait()
    wavs = [w for w in glob.glob(os.path.join(tmp, "*.wav")) if "_stem" not in os.path.basename(w).lower()]
    if p.returncode != 0 or not wavs:
        raise RuntimeError("Studio Lab couldn't make the music:\n" + "\n".join(tail[-8:]))
    wav = max(wavs, key=os.path.getsize)
    log(f"  Studio Lab: {os.path.basename(wav)} ({_duration(wav):.0f}s, {time.time() - t0:.0f}s to make)")
    return wav


def music_for_video(folder, preset, total, out_dir, title="", log=print, cancel=None, max_tracks=4):
    """Music covering the whole video (cached in the project folder). Returns (wav path, credit line)."""
    from .ffmpeg_util import ffmpeg_exe, run_quiet
    key = choose(preset, title)
    seed = int(hashlib.sha1((title or "video").encode()).hexdigest()[:6], 16) % 100000
    need = total + 3
    dst = os.path.join(out_dir, f"music_studiolab_{key}_{seed}.wav")
    if os.path.isfile(dst) and _duration(dst) >= need - 0.5:
        return dst, credit(key)
    tracks, have = [], 0.0
    while have < need and len(tracks) < max_tracks:  # tracks run longer or shorter than asked: measure as we go
        left = need - have + (6 if tracks else 0)
        tracks.append(generate(folder, key, min(left + 8, 2.0 * SECONDS_PER_LENGTH), out_dir,
                               seed + len(tracks) * 101, log, cancel))
        have += _duration(tracks[-1]) - (6 if len(tracks) > 1 else 0)
    if len(tracks) == 1:
        shutil.copyfile(tracks[0], dst)
    else:  # join with 6 s crossfades
        ins = sum((["-i", t] for t in tracks), [])
        chain, last = [], "[0:a]"
        for k in range(1, len(tracks)):
            out = f"[x{k}]" if k < len(tracks) - 1 else "[out]"
            chain.append(f"{last}[{k}:a]acrossfade=d=6:c1=tri:c2=tri{out}")
            last = out
        run_quiet([ffmpeg_exe(), "-y", "-hide_banner"] + ins + ["-filter_complex", ";".join(chain), "-map", "[out]",
                                                              "-c:a", "pcm_s16le", dst])
    for t in tracks:
        shutil.rmtree(os.path.dirname(t), ignore_errors=True)
    got = _duration(dst)
    if got < need - 1:
        log(f"  the music is {got:.0f}s for a {total:.0f}s video — it will repeat once it ends")
    return dst, credit(key)


def credit(key):
    return f"Music: original {preset_info(key)[0].lower()} track made with Studio Lab"
