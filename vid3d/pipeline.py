"""Project -> finished video: voices, 3D frames (in parallel), music, subtitles, chapters, thumbnail, Shorts."""
import concurrent.futures as cf
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import time
import wave

import numpy as np
from PIL import Image, ImageDraw

from .ffmpeg_util import ffmpeg_exe, run_quiet, nvenc_available, CREATE_NO_WINDOW

DEFAULTS = {
    "ollama_url": "http://localhost:11434", "ollama_model": "",
    "voice": "kokoro:af_heart", "voice_style": "documentary", "tts_speed": 1.0, "device": "auto", "cloud": {},
    "openai_style": "", "clone_sample": "", "smart_reading": True, "emphasis": True, "smart_pacing": True,
    "voice_polish": "clean", "pronunciations": {},
    "renderer": "auto",        # auto (graphics card if it works) | gpu | cpu
    "transitions": "whip",     # whip (whip pans, zoom-throughs between sections) | fade | cut
    "camera_cuts": True,       # long lines get 2-3 shots (wide, close-up, another angle)
    "resolution": "1080p", "fps": 30, "quality": "high", "theme": "Clean", "workers": 0, "encoder": "auto",
    "lead_in": 0.35, "pause_after": 0.5, "fade": 0.3,
    "music": "builtin:calm_pad", "music_volume": 0.10, "studiolab_path": "", "duck_music": True,
    "sfx": "subtle", "burn_subtitles": False, "watermark": "",
    "make_thumbnail": True, "make_shorts": True, "shorts_count": 3,
    "depth_of_field": True,   # close-ups: the subject sharp, the background softly blurred
    "motion_blur": True,      # fast movement blurs like a real camera (graphics card only; slower to render)
    "talk_sync": True,        # 3D people gesture and move while the narrator speaks
    "mood_lighting": True,    # dawn / sunset / night and rain / snow / fog, from the words (outdoor scenes)
    "kinetic_3d": True,       # the most memorable line of each section: its key words land in solid 3D
    "review_scenes": False,   # approve every scene before the video is made (redo as often as you like)
    "extra_languages": [],    # also make the video in these languages (translated, re-voiced)
    "clean_up": True,         # after a video is made: delete downloaded photos, cached clips and other leftovers
    "picture_fit": "fit",     # fit: whole picture on soft blurred edges | black: whole picture on black | fill: cropped
    "scene_style": "3d",      # 3d | mixed (2D on a screen where it explains better) | 2d (stick figures) | photos
    "photo_secs": 6,          # Photos only: about how long each photo stays before the next one
    "flat_theme": "Paper",    # the 2D look (Stick Explainer's themes); screens in Mixed use Whiteboard
    "variety": True,          # no two scenes in a row look alike: new camera moves, or a real picture instead
    "pictures": "some",       # off | some (the writer's picks + the Wikipedia article's) | lots (plain slides too)
    "picture_style": "mixed",  # mixed | framed (on an easel in the 3D scene) | full (whole screen, slow zoom)
    "wiki_images": True, "photo_allow_sa": False, "photo_rules": "safe", "photo_people": True, "credits_on_screen": True,
    "review_pictures": True,   # show every real picture before rendering: keep / swap / pick another / remove
    "photo_captions": True,    # a short caption saying what each picture shows
    "src_nasa": True, "src_openverse": True, "src_smithsonian": True, "src_met": True, "si_api_key": "",
    "src_wikidata": True, "src_pexels": True, "src_pixabay": True, "src_loc": True, "src_artic": True, "src_cleveland": True,
    "pexels_key": "", "pixabay_key": "",   # free keys: pexels.com/api, pixabay.com/api/docs
    "models_online": False,    # search poly.pizza for objects the kit and your models3d folder don't have
    "polypizza_key": "", "models_allow_ccby": False,
    "comfy_mode": "off",      # off | flagged (slides marked needs_real_image) | all
    "comfy_url": "http://127.0.0.1:8188", "comfy_workflow": "", "wan_workflow": "",
    "audience": "curious adults", "tone": "friendly, clear, a little funny", "language": "English",
    "minutes": 8, "short_seconds": 50,
}
RES = {"720p": (1280, 720), "1080p": (1920, 1080), "1440p": (2560, 1440)}
SR = 48000


class Cancelled(Exception):
    pass


def slugify(t, limit=60):
    t = re.sub(r"[^\w\s-]", "", t or "video").strip()
    t = re.sub(r"[\s]+", " ", t)
    return (t[:limit].strip() or "video")


def _h(*parts):
    return hashlib.sha1(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:16]


def fmt_ts(sec, srt=False):
    sec = max(0.0, sec)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    if srt:
        return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{int((s % 1) * 1000):03d}"
    return f"{int(h)}:{int(m):02d}:{int(s):02d}" if h else f"{int(m)}:{int(s):02d}"


def wav_read(path):
    with wave.open(path, "rb") as w:
        sr = w.getframerate()
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
        if w.getnchannels() > 1:
            a = a.reshape(-1, w.getnchannels()).mean(axis=1)
    return a, sr


def wav_write(path, a, sr=SR):
    a = np.clip(a, -1, 1)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((a * 32767).astype(np.int16).tobytes())


def to48k(src, dst):
    run_quiet([ffmpeg_exe(), "-y", "-hide_banner", "-i", src, "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s16le", dst])
    return dst


def speech_span(a, sr):
    """(start, end) seconds of the actual speech in a voice clip (silence trimmed)."""
    if not len(a):
        return 0.0, 0.0
    win = max(1, sr // 50)
    n = len(a) // win
    if n < 2:
        return 0.0, len(a) / sr
    rms = np.sqrt((a[:n * win].reshape(n, win) ** 2).mean(axis=1))
    on = np.nonzero(rms > max(1e-3, rms.max() * 0.05))[0]
    if not len(on):
        return 0.0, len(a) / sr
    return on[0] * win / sr, (on[-1] + 1) * win / sr


# ---------------------------------------------------------------- words on screen
def word_times(text, start, end):
    """Spread the words of a line over [start, end], longer words and pauses after punctuation take longer."""
    words = text.split()
    if not words:
        return []
    weights = []
    for w in words:
        k = 0.6 + len(re.sub(r"\W", "", w)) * 0.12
        if re.search(r"[.!?]$", w):
            k += 0.6
        elif re.search(r"[,;:]$", w):
            k += 0.3
        weights.append(k)
    tot = sum(weights)
    out, t = [], start
    for w, k in zip(words, weights):
        d = (end - start) * k / tot
        out.append((t, t + d, w))
        t += d
    return out


def cues_for(text, start, end):
    """[(seconds, word, ends a sentence)] for a line: when the narrator says each word."""
    return [(round(a, 2), re.sub(r"[^\w'-]", "", w.lower()), 1 if re.search(r"[.!?][\"')]*$", w) else 0)
            for a, b, w in word_times(text, start, end)]


def caption_groups(wt, max_words=3):
    """Word timings -> short caption groups for Shorts."""
    out, cur = [], []
    for s, e, w in wt:
        cur.append((s, e, w))
        if len(cur) >= max_words or re.search(r"[.!?,;:]$", w):
            out.append((cur[0][0], cur[-1][1], " ".join(x[2] for x in cur).strip(".,;:")))
            cur = []
    if cur:
        out.append((cur[0][0], cur[-1][1], " ".join(x[2] for x in cur).strip(".,;:")))
    for i in range(len(out) - 1):  # no gaps: each group stays until the next
        out[i] = (out[i][0], out[i + 1][0], out[i][2])
    return out


def srt_chunks(text, start, end, max_words=9):
    words = text.split()
    if not words:
        return []
    groups, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= max_words or (len(cur) >= 5 and re.search(r"[.!?,;:]$", w)):
            groups.append(" ".join(cur))
            cur = []
    if cur:
        groups.append(" ".join(cur))
    tot = sum(len(g) for g in groups)
    out, t = [], start
    for g in groups:
        d = (end - start) * len(g) / tot
        out.append((t, t + d, g))
        t += d
    return out


# ---------------------------------------------------------------- video encoding
def venc_args(encoder, fps):
    if encoder == "nvenc":
        return ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "21", "-b:v", "0", "-pix_fmt", "yuv420p",
                "-r", str(fps)]
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", "-r", str(fps)]


def _open_pipe(out, W, H, fps, encoder):
    cmd = [ffmpeg_exe(), "-y", "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(fps), "-i", "-"] + venc_args(encoder, fps) + ["-an", out]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                            creationflags=CREATE_NO_WINDOW)


_PEOPLE = {"man", "woman", "walker", "runner", "waver", "scientist", "teacher", "child", "astronaut", "doctor",
           "worker", "uniformed", "person", "people", "presenter", "speaker", "professor", "nurse", "police"}


def scene_extras(sl, spec, s, voice, span, mood, kinetic):
    """Talking with the voice, time of day / weather and kinetic words, added to a slide's scene."""
    kind = str(spec.get("type") or "world")
    if kind not in ("world", "compare"):
        return spec
    for k, v in (mood or {}).items():
        spec["_" + k] = v
    if s.get("talk_sync", True) and any(
            str((o.get("model") if isinstance(o, dict) else o) or "").lower() in _PEOPLE
            for o in spec.get("objects") or []):
        try:
            from .flat.animate import loudness_track
            loud = loudness_track(voice)
            spec["_loud"] = [0] * int(round(float(s.get("lead_in", 0.0)) * 12)) + [int(x) for x in loud]
        except Exception:
            pass
    if kinetic:
        from .moods import key_words
        toks = word_times(sl.get("narration") or "", *span)
        picks = key_words(sl.get("narration") or "")
        if picks:
            spec["_kinetic"] = [[round(toks[j][0], 2) if j < len(toks) else 0.5, w] for j, w in picks]
            spec["_cuts"] = False   # stay wide so the words are seen
    return spec


def flat_spec(sl, spec, s, voice, image):
    """(spec, 2D job info or None) for a slide the plan made 2D: a full 2D slide, or 2D on a screen in 3D."""
    look = sl.get("_look2d", "3d")
    if look == "3d" or image or (spec or {}).get("_photo"):   # a real picture keeps its slide as it is
        return spec, None
    from .flat.convert import to_2d
    flat = {"mode": look, "slide": to_2d(sl, figures=look == "flat"), "voice": voice,
            "lead": float(s.get("lead_in", 0.0)),
            "theme": s.get("flat_theme", "Paper") if look == "flat" else "Whiteboard"}
    if look == "screen":
        spec = {"type": "screen", "env": "studio", "_mb": False, "_cuts": False}
    return spec, flat


def render_segment(job):
    """Runs in a worker process: draws every frame of one slide and encodes it. Returns the mp4 path."""
    from .frames import render_frame
    from .scenes import Scene
    from . import overlay, engine
    engine.set_backend(job.get("renderer", "auto"))
    out, W, H, fps = job["out"], job["W"], job["H"], job["fps"]
    if os.path.isfile(out) and os.path.getsize(out) > 1000:
        return out
    tmp = out + ".part.mp4"
    n = max(1, int(round(job["dur"] * fps)))
    dur = n / fps
    words = job.get("words")
    for encoder in ([job["encoder"], "x264"] if job["encoder"] != "x264" else ["x264"]):
        p = _open_pipe(tmp, W, H, fps, encoder)
        try:
            flat = job.get("flat")
            player = None
            if flat and not job.get("image"):
                from .flat.player import FlatPlayer
                player = FlatPlayer(flat["slide"], dur, flat.get("lead", 0.0), flat.get("voice"),
                                    job.get("seed", 0), W, H, flat.get("theme", "Paper"),
                                    screen=flat["mode"] == "screen")
            if job.get("image"):
                _kenburns(p, job, n, W, H, fps, words)
            elif player is not None and flat["mode"] == "flat":
                from .frames import render_flat_frame
                for i in range(n):
                    img = render_flat_frame(player, i / fps, dur, words, job.get("watermark", ""),
                                            job.get("fade_in", 0), job.get("fade_out", 0), job.get("trans_in"),
                                            job.get("trans_out"))
                    p.stdin.write(img.tobytes())
            else:
                sc = Scene(job["spec"], dur, W / H, job.get("seed", 0))
                if player is not None and sc.screen:
                    sc.screen["fn"] = player.raw
                for i in range(n):
                    t = i / fps
                    img = render_frame(sc, t, W, H, job["slide"], job["theme"], job["ss"], words, job.get("watermark", ""),
                                       True, job.get("fade_in", 0), job.get("fade_out", 0), job.get("trans_in"),
                                       job.get("trans_out"), 0.5 / fps if job.get("motion_blur") else 0.0)
                    p.stdin.write(img.tobytes())
            p.stdin.close()
            err = p.stderr.read().decode("utf-8", "replace")
            if p.wait() != 0:
                raise RuntimeError(err[-600:])
            os.replace(tmp, out)
            return out
        except (BrokenPipeError, OSError, RuntimeError) as e:
            try:
                p.kill()
            except Exception:
                pass
            if encoder == "x264":
                raise RuntimeError(f"Encoding slide failed: {e}")
    return out


def _kb_ease(k):
    """Progress 0..1 (a little past 1 is fine) -> eased progress: starts gently, never stops dead, so the
    motion is soft at the cut-in and keeps gliding into the next slide."""
    k = max(0.0, k)
    if k >= 1.0:
        return 1.0 + 0.55 * (k - 1.0)   # the same speed it ended with
    s = k * k * (3 - 2 * k)               # smoothstep
    return 0.45 * k + 0.55 * s


def _kb_prep(path, job, W, H, phase=0):
    """f(k) -> the picture at progress k (0..1, a little past 1 is fine): a slow, smooth push-in (or pull-out
    on every other photo), fitted (blurred or black edges) or filling the frame. Everything is placed with
    sub-pixel precision (no 1-pixel steps or size wobble), the zoom is exponential (the same speed all the way)
    and eased in. `phase` alternates the direction so photos in a row don't all move alike."""
    from PIL import ImageFilter
    src = Image.open(path).convert("RGB")
    sw, sh = src.size
    zoom_in = phase % 2 == 0
    side = 1 if phase % 4 in (0, 3) else -1
    BIC = Image.BICUBIC
    if job.get("fit"):
        cover = max(W / sw, H / sh)
        bg = src.resize((max(1, int(sw * cover / 10)), max(1, int(sh * cover / 10))), Image.BILINEAR)
        bg = bg.filter(ImageFilter.GaussianBlur(4)).resize((int(sw * cover) + 2, int(sh * cover) + 2),
                                                          Image.BILINEAR)
        bx, by = (bg.width - W) // 2, (bg.height - H) // 2
        bg = bg.crop((bx, by, bx + W, by + H))
        bg = Image.blend(bg, Image.new("RGB", bg.size, (18, 20, 28)), 0.45)
        black = job.get("fit") == "black"
        if black:   # plain black around the picture
            bg = Image.new("RGB", (W, H), (0, 0, 0))
        margin = 0.9 if H <= W else 0.94
        fit = min(W * margin / sw, H * margin / sh)
        OVER = 1.12  # the card is made a bit bigger than it's ever shown, so it's always scaled down (sharp)
        cw, ch = max(1, round(sw * fit * OVER)), max(1, round(sh * fit * OVER))
        card = src.resize((cw, ch), Image.LANCZOS).convert("RGBA").convert("RGBa")
        pad = 40
        sh_card = None
        if not black:   # a soft shadow lifts the picture off the blurred copy (made once, moved with the photo)
            m = Image.new("L", (cw + 2 * pad, ch + 2 * pad), 0)
            ImageDraw.Draw(m).rectangle([pad, pad, pad + cw, pad + ch], fill=150)
            m = m.filter(ImageFilter.GaussianBlur(14 * OVER))
            sh_card = Image.new("RGBA", m.size, (0, 0, 0, 0))
            sh_card.putalpha(m)
            sh_card = sh_card.convert("RGBa")
        z0, z1 = (1.0, 1.05) if zoom_in else (1.05, 1.0)

        def place(img, s, dx, dy):
            """img (premultiplied) scaled by s, its centre at the frame centre + (dx, dy), sub-pixel exact."""
            iw, ih = img.size
            a, e = 1.0 / s, 1.0 / s
            c = iw / 2 - (W / 2 + dx) / s
            f_ = ih / 2 - (H / 2 + dy) / s
            out = img.transform((W, H), Image.AFFINE, (a, 0, c, 0, e, f_), resample=BIC)
            return out.convert("RGBA")

        def f(k):
            e = _kb_ease(min(k, 1.15))
            z = z0 * (z1 / z0) ** e
            s = z / OVER
            img = bg.copy()
            if sh_card is not None:
                sh = place(sh_card, s, 6 * z, 10 * z)
                img.paste(sh, (0, 0), sh)
            fg = place(card, s, 0.0, 0.0)
            img.paste(fg, (0, 0), fg)
            return img
        return f
    # fill the frame: a crop window that glides and zooms over a sharper, bigger copy of the photo
    cover = max(W / sw, H / sh)
    over = 1.25                              # detail headroom: the visible part is never upscaled much
    big = src.resize((max(W, round(sw * cover * over)), max(H, round(sh * cover * over))), Image.LANCZOS)
    bw, bh = big.size
    k_scale = bw / (sw * cover)               # big pixels per 'cover' pixel
    cov_w, cov_h = sw * cover, sh * cover     # the photo just covering the frame, in frame pixels
    ZMAX = 1.12
    z0, z1 = (1.0, ZMAX) if zoom_in else (ZMAX, 1.0)

    def f(k):
        e = _kb_ease(min(k, 1.15))
        z = z0 * (z1 / z0) ** e
        vw, vh = W / z, H / z                 # the visible window, in cover pixels
        free_x, free_y = max(0.0, cov_w - vw), max(0.0, cov_h - vh)
        cx = cov_w / 2 + side * (e - 0.5) * 0.7 * free_x
        cy = cov_h / 2 - (e - 0.5) * 0.35 * free_y   # a gentle rise
        cx = min(max(cx, vw / 2), cov_w - vw / 2)
        cy = min(max(cy, vh / 2), cov_h - vh / 2)
        box = ((cx - vw / 2) * k_scale, (cy - vh / 2) * k_scale, (cx + vw / 2) * k_scale, (cy + vh / 2) * k_scale)
        return big.resize((W, H), BIC, box=box)
    return f


def _kenburns(p, job, n, W, H, fps, words):
    """Still picture(s) with a slow push-in, the caption and fades. With "image_seq" (Photos only) the slide's
    photos follow each other, each up for an equal share of the slide, with a short crossfade between them."""
    from . import overlay
    slide = job["slide"]
    seq = job.get("image_seq") or [{"path": job["image"], "credit": job.get("credit", ""),
                                    "caption": job.get("pic_caption", "")}]
    m = len(seq)
    bounds = [round(n * j / m) for j in range(m + 1)]
    xf = min(int(0.5 * fps), max(1, (n // m) // 4)) if m > 1 else 0
    cache = {}

    def fn(j):
        if j not in cache:
            for old in [x for x in cache if x < j - 1]:
                cache.pop(old)
            cache[j] = _kb_prep(seq[j]["path"], job, W, H, j)
        return cache[j]
    for i in range(n):
        t = i / fps
        j = max(0, min(m - 1, next((x for x in range(m) if bounds[x] <= i < bounds[x + 1]), m - 1)))
        a, b = bounds[j], bounds[j + 1]
        k = (i - a) / max(1, b - a - 1)
        img = fn(j)(k)
        if j > 0 and i - a < xf:   # crossfade from the photo before (still drifting on a little)
            pa, pb = bounds[j - 1], bounds[j]
            prev = fn(j - 1)((i - pa) / max(1, pb - pa - 1))
            img = Image.blend(prev, img, (i - a + 1) / (xf + 1))
        img = overlay.draw_caption(img, slide.get("caption", ""), t, job["theme"], "", H > W)
        if words:
            img = overlay.draw_words(img, words, t)
        if seq[j].get("caption"):
            img = overlay.draw_pic_caption(img, seq[j]["caption"], t - a / fps)
        if seq[j].get("credit"):
            img = overlay.draw_credit(img, seq[j]["credit"])
        if job.get("watermark"):
            img = overlay.draw_watermark(img, job["watermark"])
        fi, fo = job.get("fade_in", 0), job.get("fade_out", 0)
        kk = 1.0
        if fi and t < fi:
            kk = t / fi
        if fo and t > n / fps - fo:
            kk = min(kk, (n / fps - t) / fo)
        if kk < 1:
            img = overlay.fade(img, kk)
        p.stdin.write(img.tobytes())


def run_parallel(jobs, workers, check=None, on_done=None):
    if workers <= 1 or len(jobs) == 1:
        for j in jobs:
            if check:
                check()
            render_segment(j)
            if on_done:
                on_done(j)
        return
    with cf.ProcessPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(render_segment, j): j for j in jobs}
        try:
            for f in cf.as_completed(futs):
                f.result()
                if on_done:
                    on_done(futs[f])
                if check:
                    check()
        except BaseException:
            for f in futs:
                f.cancel()
            ex.shutdown(wait=False, cancel_futures=True)
            raise


def concat_videos(paths, out):
    lst = out + ".txt"
    with open(lst, "w", encoding="utf-8") as f:
        for p in paths:
            f.write("file '" + os.path.abspath(p).replace("\\", "/").replace("'", "'\\''") + "'\n")
    run_quiet([ffmpeg_exe(), "-y", "-hide_banner", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", out])
    os.remove(lst)
    return out


# ---------------------------------------------------------------- audio
def music_track(project, s, total, out_dir, log=print, check=None):
    """(wav path or None, credit line)."""
    m = s.get("music") or ""
    if not m or m == "none":
        return None, ""
    if m.startswith("studiolab:"):
        from . import studiolab
        folder = studiolab.find(s.get("studiolab_path", ""))
        if folder:
            try:
                log("Making original music with Studio Lab…")
                return studiolab.music_for_video(folder, m.split(":", 1)[1], total, out_dir, project.get("title", ""),
                                                 log, check)
            except Exception as e:
                log(f"  Studio Lab music failed ({str(e)[:120]}); using the built-in music")
        else:
            log("  Studio Lab wasn't found; using the built-in music")
        m = "builtin:calm_pad"
    if m.startswith("builtin:"):
        from . import sfx
        p = os.path.join(out_dir, f"music_{m.split(':')[1]}.wav")
        sfx.make_music(m.split(":", 1)[1], total + 2, p)
        return p, ""
    if os.path.isfile(m):
        log(f"Music: your song “{os.path.basename(m)}”" + (" (loops to fit the video)" if _audio_len(m) < total - 1
                                                            else ""))
        return m, ""
    log(f"  Your song wasn't found ({m}); the video has no music")
    return None, ""


def _audio_len(path):
    """Length of an audio file in seconds (0 if it can't be read)."""
    try:
        r = subprocess.run([ffmpeg_exe(), "-hide_banner", "-i", path], capture_output=True, text=True,
                           errors="replace", creationflags=CREATE_NO_WINDOW)
        h, mi, se = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr).groups()
        return int(h) * 3600 + int(mi) * 60 + float(se)
    except Exception:
        return 0.0


def mix_audio(voice_wav, music, out_m4a, total, s):
    """Narration + music (ducked under the voice), loudness -16 LUFS, AAC."""
    ff = [ffmpeg_exe(), "-y", "-hide_banner", "-i", voice_wav]
    vol = float(s.get("music_volume", 0.1))
    if music:
        ff += ["-stream_loop", "-1", "-i", music]
        if s.get("duck_music", True):
            fc = (f"[1:a]volume={vol * 2.2:.3f},atrim=0:{total:.3f},afade=t=out:st={max(0, total - 3):.2f}:d=3[m];"
                  f"[0:a]asplit=2[v][sc];[m][sc]sidechaincompress=threshold=0.03:ratio=6:attack=20:release=400[md];"
                  f"[v][md]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11[a]")
        else:
            fc = (f"[1:a]volume={vol:.3f},atrim=0:{total:.3f},afade=t=out:st={max(0, total - 3):.2f}:d=3[m];"
                  f"[0:a][m]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11[a]")
        ff += ["-filter_complex", fc, "-map", "[a]"]
    else:
        ff += ["-af", "loudnorm=I=-16:TP=-1.5:LRA=11"]
    ff += ["-ar", str(SR), "-c:a", "aac", "-b:a", "192k", out_m4a]
    run_quiet(ff)
    return out_m4a


def mux(video, audio, out, srt=None, burn=False):
    cmd = [ffmpeg_exe(), "-y", "-hide_banner", "-i", video, "-i", audio]
    if srt and burn:
        esc = os.path.abspath(srt).replace("\\", "/").replace(":", "\\:")
        cmd += ["-vf", f"subtitles='{esc}':force_style='FontName=Segoe UI,FontSize=20,Outline=2'", "-c:v", "libx264",
                "-preset", "veryfast", "-crf", "19"]
    else:
        cmd += ["-c:v", "copy"]
    cmd += ["-c:a", "copy", "-map", "0:v:0", "-map", "1:a:0", "-shortest", "-movflags", "+faststart", out]
    run_quiet(cmd)
    return out


# ---------------------------------------------------------------- the whole job
def settings_with_defaults(settings):
    s = dict(DEFAULTS)
    s.update({k: v for k, v in (settings or {}).items() if v is not None})
    return s


def render_project(project, settings, out_dir, log=print, progress=None, cancel=None, preview_only=False,
                   review_pictures=None, review_scenes=None):
    """review_pictures(items, swap, choices, free) -> items or None: lets you keep, swap, pick or remove each real
    picture before anything is drawn (None cancels the render)."""
    s = settings_with_defaults(settings)
    t0 = time.time()

    def check():
        if cancel and cancel():
            raise Cancelled()

    def prog(x):
        if progress:
            progress(max(0.0, min(1.0, x)))

    os.makedirs(out_dir, exist_ok=True)
    cache = os.path.join(out_dir, "cache")
    os.makedirs(cache, exist_ok=True)
    slides = [sl for sl in project.get("slides", []) if (sl.get("narration") or "").strip()]
    if not slides:
        raise RuntimeError("The project has no slides with narration.")
    if review_scenes is not None:   # you approve (or redo) every scene before anything slow happens
        if review_scenes(slides) is None:
            raise Cancelled()
    short = project.get("format") == "short"
    W, H = RES.get(s["resolution"], RES["1080p"])
    if short:
        W, H = H, W
    fps = int(s.get("fps", 30))
    ss = {"draft": 1, "good": 1.5, "high": 2}.get(s.get("quality", "high"), 2)
    enc = s.get("encoder", "auto")
    if enc == "auto":
        enc = "nvenc" if nvenc_available() else "x264"
    log(f"Video: {W}×{H} at {fps} fps, {'NVIDIA' if enc == 'nvenc' else 'CPU'} encoder")

    # ---- voices
    from . import tts, voicefx
    log("Recording the narration…")
    engine = None
    voices = []
    table = s.get("pronunciations") or {}
    for i, sl in enumerate(slides):
        check()
        text = tts.apply_pronunciations(sl["narration"], table) if table else sl["narration"]
        key = _h(text, s["voice"], s["voice_style"], s["tts_speed"], s.get("smart_reading"), s.get("voice_polish"),
                 s.get("emphasis"), s.get("smart_pacing"))
        final = os.path.join(cache, f"voice_{key}.wav")
        if not os.path.isfile(final):
            if engine is None:
                engine = tts.make_tts(s, log)
            raw = os.path.join(cache, f"raw_{key}.wav")
            engine.synth(text, raw)
            pol = os.path.join(cache, f"pol_{key}.wav")
            voicefx.polish(raw, pol, s.get("voice_polish", "clean"))
            to48k(pol, final)
            for p in (raw, pol):
                if os.path.isfile(p):
                    os.remove(p)
        voices.append(final)
        prog(0.15 * (i + 1) / len(slides))
    log(f"  {len(voices)} voice clips ready")

    # ---- timing
    lead, pause = float(s["lead_in"]), float(s["pause_after"])
    starts, durs, spans, audio = [], [], [], []
    t = 0.0
    for i, (sl, v) in enumerate(zip(slides, voices)):
        a, sr = wav_read(v)
        sp0, sp1 = speech_span(a, sr)
        n = int(math.ceil((lead + len(a) / sr + pause) * fps))
        dur = n / fps
        buf = np.zeros(int(round(dur * SR)), np.float32)
        off = int(lead * SR)
        buf[off:off + len(a)] = a[: len(buf) - off]
        audio.append(buf)
        starts.append(t)
        durs.append(dur)
        spans.append((lead + sp0, lead + sp1))
        t += dur
    total = t
    log(f"  length {fmt_ts(total)} ({len(slides)} slides)")

    # sound effects: a soft whoosh on every new section
    voice_all = np.concatenate(audio)
    if s.get("sfx", "subtle") != "off" and not short:
        from . import sfx
        wh = sfx.whoosh(SR, 0.5) * 0.16
        for i, sl in enumerate(slides):
            if i and sl.get("_first_in_section", sl.get("section") != slides[i - 1].get("section")):
                p = int(starts[i] * SR)
                voice_all[p:p + len(wh)] += wh[: max(0, len(voice_all) - p)]
    voice_wav = os.path.join(cache, "narration.wav")
    wav_write(voice_wav, voice_all)

    # ---- ComfyUI pictures for slides the kit can't show
    images = {}
    if s.get("comfy_mode", "off") != "off" and s.get("comfy_workflow"):
        from .comfy import ComfyClient, scene_to_prompt
        cc = ComfyClient(s["comfy_url"], s["comfy_workflow"])
        try:
            cc.ping()
            for i, sl in enumerate(slides):
                if s["comfy_mode"] == "all" or sl.get("visual") == "comfy":
                    check()
                    p = os.path.join(cache, f"comfy_{_h(scene_to_prompt(sl), W, H)}.png")
                    if not os.path.isfile(p):
                        log(f"  ComfyUI picture for slide {i + 1}…")
                        cc.generate(scene_to_prompt(sl), seed=int(_h(sl["narration"])[:7], 16), cancel=cancel).save(p)
                    images[i] = p
        except Cancelled:
            raise
        except Exception as e:
            log(f"  ComfyUI isn't available ({str(e)[:140]}); those slides use the 3D kit instead")

    # ---- variety: no two scenes in a row alike (new camera moves; a real picture where a scene would repeat)
    from . import variety
    vplan = variety.plan(slides) if s.get("variety", True) else [{} for _ in slides]
    for sl, v in zip(slides, vplan):
        sl["_vary"] = v
    if any(vplan):
        log("Variety: " + variety.summary(vplan))
    from .flat.convert import plan_styles
    looks = plan_styles(slides, s.get("scene_style", "3d"))
    for sl, lk in zip(slides, looks):
        sl["_look2d"] = lk
    from . import moods
    mplan = moods.plan(slides) if s.get("mood_lighting", True) else [{} for _ in slides]
    kin = moods.kinetic_slides(slides) if s.get("kinetic_3d", True) else set()
    if any(mplan):
        log("Mood: " + ", ".join(f"slide {i + 1} {' + '.join(v.values())}" for i, v in enumerate(mplan) if v))
    if s.get("scene_style") == "photos":
        log("Photos only: every slide is real photos (a plain 2D slide where none is found)")
    elif any(lk != "3d" for lk in looks):
        n2 = sum(1 for lk in looks if lk != "3d")
        log(f"2D scenes: {n2} of {len(slides)} slide(s)" + (" (on a screen in the 3D world)" if "screen" in looks
                                                           else ""))

    # ---- real pictures (free for monetized videos)
    credits = []
    photos_only = s.get("scene_style") == "photos"
    if photos_only and s.get("pictures", "some") == "off":
        s["pictures"] = "some"
    if s.get("pictures", "some") != "off":
        try:
            add_pictures(project, slides, s, out_dir, credits, log, check)
        except Cancelled:
            raise
        except Exception as e:
            log(f"  pictures skipped: {str(e)[:160]}")
        if photos_only:
            try:
                photo_story(project, slides, durs, s, out_dir, log, check)
            except Cancelled:
                raise
            except Exception as e:
                log(f"  more photos skipped: {str(e)[:160]}")
        if review_pictures and s.get("review_pictures", True):
            from .commons import slide_busy, search_query
            topic_ = project.get("topic") or project.get("title", "")
            items = review_items(slides, topic_)
            free = [{"slide": i, "headline": sl.get("caption", ""), "narration": sl.get("narration", ""),
                     "query": search_query(sl, topic_) or sl.get("caption", ""), "topic": topic_, "tried": [],
                     "new": True, "multi": photos_only} for i, sl in enumerate(slides)
                    if photos_only or not slide_busy(sl)]
            for it in items:
                it["multi"] = photos_only
            if items or free:
                log(f"Waiting for you to check {len(items)} picture(s)…")
                got = review_pictures(items, lambda it: swap_picture(it, s, out_dir),
                                      lambda q, it=None, cancel=None, progress=None:
                                      picture_choices(q, s, out_dir, it, cancel, progress), free)
                if got is None:
                    raise Cancelled()
                apply_review(slides, got, s)
            credits[:] = picture_credits(slides)
        if credits:
            with open(os.path.join(out_dir, "picture_licenses.txt"), "w", encoding="utf-8") as f:
                f.write(picture_license_text(credits, s))

    # ---- 3D models from your library / Poly Pizza for things the built-in kit doesn't have
    model_credits = []
    try:
        model_credits = prepare_models(slides, s, log, check)
    except Cancelled:
        raise
    except Exception as e:
        log(f"  3D model library skipped: {str(e)[:160]}")

    # ---- which renderer: test the graphics card once here
    renderer = check_renderer(s.get("renderer", "auto"), log)

    # ---- frames
    theme = s.get("theme", "Clean")
    jobs = []
    n_photo = 0
    for i, sl in enumerate(slides):
        sub = {k: sl.get(k) for k in ("caption", "section", "_first_in_section")}
        words = None
        if short:
            st, en = spans[i]
            words = caption_groups(word_times(sl["narration"], st, en))
        spec = variety.apply(sl.get("scene"), sl.get("_vary"))
        st, en = spans[i]
        spec["_cues"] = cues_for(sl["narration"], st, en)
        spec["_cuts"] = bool(s.get("camera_cuts", True))
        spec["_dof"] = bool(s.get("depth_of_field", True))
        spec["_mb"] = bool(s.get("motion_blur", True))
        tr_in, tr_out = transition_pair(slides, i, s.get("transitions", "whip"))
        image, credit = images.get(i), ""
        fit_pic = False
        ph = sl.get("photo") or {}
        pic_caption = ""
        seq = None
        if photos_only and ph.get("_path") and os.path.isfile(ph["_path"]) and not image:
            seq = [p_ for p_ in [ph] + list(sl.get("photos_more") or [])
                   if p_.get("_path") and os.path.isfile(p_["_path"])]
            image = seq[0]["_path"]
            on_screen = s.get("credits_on_screen", True)
            credit = short_credit(seq[0].get("_credit", "")) if on_screen else ""
            fit_pic = s.get("picture_fit", "fit") if s.get("picture_fit", "fit") != "fill" else False
            if s.get("photo_captions", True):
                pic_caption = ph.get("_caption", "")
            seq = [{"path": p_["_path"], "credit": short_credit(p_.get("_credit", "")) if on_screen else "",
                    "caption": p_.get("_caption", "") if s.get("photo_captions", True) else ""} for p_ in seq]
        elif ph.get("_path") and os.path.isfile(ph["_path"]) and not image and s.get("pictures", "some") != "off":
            spec, image, credit = photo_layout(spec, ph, s, n_photo)
            n_photo += 1
            fit_pic = s.get("picture_fit", "fit") if image and s.get("picture_fit", "fit") != "fill" else False
            if image and s.get("photo_captions", True):
                pic_caption = ph.get("_caption", "")
        spec = scene_extras(sl, spec, s, voices[i], spans[i], mplan[i], i in kin)
        spec, flat = flat_spec(sl, spec, s, voices[i], image)
        key = _h(spec, sub, durs[i], W, H, fps, ss, theme, words, s.get("watermark"), image, credit, i == 0,
                 i == len(slides) - 1, enc, renderer, tr_in, tr_out, flat, fit_pic, seq, "v2")
        jobs.append({"spec": spec, "slide": sub, "dur": durs[i], "W": W, "H": H, "fps": fps, "ss": ss, "theme": theme,
                     "out": os.path.join(cache, f"seg_{key}.mp4"), "encoder": enc, "seed": i, "words": words,
                     "watermark": s.get("watermark", ""), "image": image, "credit": credit,
                     "renderer": renderer, "trans_in": tr_in, "trans_out": tr_out, "pic_caption": pic_caption,
                     "motion_blur": spec["_mb"], "flat": flat, "fit": fit_pic, "image_seq": seq,
                     "fade_in": s["fade"] if i == 0 else 0, "fade_out": s["fade"] if i == len(slides) - 1 else 0})
    todo = [j for j in jobs if not (os.path.isfile(j["out"]) and os.path.getsize(j["out"]) > 1000)]
    workers = int(s.get("workers") or 0) or max(1, min(5 if renderer == "gpu" else (8 if enc == "nvenc" else 12),
                                                       (os.cpu_count() or 2) - 1))
    log(f"Animating {len(todo)} of {len(jobs)} slides" + ("" if photos_only else " in 3D")
        + f" ({workers} at a time)…")
    done = [0]
    t1 = time.time()

    def on_done(j):
        done[0] += 1
        el = time.time() - t1
        left = el / done[0] * (len(todo) - done[0])
        log(f"  slide {jobs.index(j) + 1} done ({done[0]}/{len(todo)}, about {fmt_ts(left)} left)")
        prog(0.15 + 0.75 * done[0] / max(1, len(todo)))
    run_parallel(todo, workers, check, on_done)
    check()

    # ---- assemble
    title = project.get("title") or "video"
    base = slugify(title)
    log("Putting it all together…")
    vid_only = os.path.join(cache, "video_only.mp4")
    concat_videos([j["out"] for j in jobs], vid_only)
    music, credit = music_track(project, s, total, cache, log, check)
    mixed = os.path.join(cache, "audio.m4a")
    mix_audio(voice_wav, music, mixed, total, s)

    srt = os.path.join(out_dir, base + ".srt")
    n = 1
    with open(srt, "w", encoding="utf-8") as f:
        for i, sl in enumerate(slides):
            st, en = spans[i]
            for a, b, txt in srt_chunks(sl["narration"], starts[i] + st, starts[i] + en):
                f.write(f"{n}\n{fmt_ts(a, True)} --> {fmt_ts(b, True)}\n{txt}\n\n")
                n += 1
    out = os.path.join(out_dir, base + ".mp4")
    mux(vid_only, mixed, out, srt, bool(s.get("burn_subtitles")) and not short)
    prog(0.93)

    # chapters + description
    chapters, last = [], None
    for i, sl in enumerate(slides):
        sec = sl.get("section") or ""
        if sec and sec != last:
            if not chapters or starts[i] - _ts_sec(chapters[-1][0]) >= 10:
                chapters.append((fmt_ts(starts[i] if chapters else 0), sec))
            last = sec
    from .script import youtube_description
    desc_path = os.path.join(out_dir, "youtube_description.txt")
    with open(desc_path, "w", encoding="utf-8") as f:
        f.write(project.get("title", "") + "\n\n" + youtube_description(project, None if short else chapters, credit))
        if credits:
            f.write("\nPictures:\n" + "\n".join(c.split(": ", 1)[-1] for c in credits) + "\n")
        if model_credits:
            f.write("\n3D models:\n" + "\n".join(model_credits) + "\n")
    try:
        from . import ytrules
        ai = s.get("comfy_mode", "off") != "off" and bool(s.get("comfy_workflow")) and any(
            s.get("comfy_mode") == "all" or sl.get("visual") == "comfy" for sl in slides)
        clone = "clone" in str(s.get("voice", "")).lower()
        with open(os.path.join(out_dir, "upload_checklist.txt"), "w", encoding="utf-8") as f:
            f.write(ytrules.checklist(ai, clone, str(s.get("photo_rules", "safe")) == "relaxed"))
        if ai:
            log("Reminder: this video has realistic AI pictures — tick 'Altered or synthetic content' when "
                "uploading (see upload_checklist.txt).")
    except Exception:
        pass
    result = {"video": out, "srt": srt, "description": desc_path, "length": total, "shorts": []}

    if s.get("make_thumbnail", True):
        try:
            result["thumbnail"] = make_thumbnail(project, slides, os.path.join(out_dir, base + "_thumbnail.png"),
                                                 theme, vertical=short)
        except Exception as e:
            log(f"  thumbnail skipped: {e}")
    if s.get("make_shorts") and not short and int(s.get("shorts_count", 0)) > 0:
        try:
            result["shorts"] = make_shorts(project, slides, voices, durs, spans, s, out_dir, cache, enc, fps, ss,
                                           theme, music, log, check, workers)
        except Cancelled:
            raise
        except Exception as e:
            log(f"  Shorts skipped: {str(e)[:200]}")
    with open(os.path.join(out_dir, "project.json"), "w", encoding="utf-8") as f:
        json.dump(project, f, indent=2, ensure_ascii=False)
    prog(1.0)
    log(f"Done in {fmt_ts(time.time() - t0)}: {out}")
    return result


# what a finished render leaves behind that isn't needed any more (the video, Shorts, subtitles, thumbnail,
# description, licenses and project.json always stay)
LEFTOVER_DIRS = ("cache", "photos")
LEFTOVER_FILES = re.compile(r"(?i)^(music_.*\.wav|.*\.part(\.mp4)?|.*\.tmp)$")


def _tree_size(path):
    n = 0
    for root, _, files in os.walk(path):
        for f in files:
            try:
                n += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return n


def leftovers(out_dir):
    """Folders and files a finished render no longer needs, in out_dir and its language subfolders."""
    found = []
    if not os.path.isdir(out_dir):
        return found
    for root in [out_dir] + [os.path.join(out_dir, d) for d in sorted(os.listdir(out_dir))
                             if os.path.isdir(os.path.join(out_dir, d)) and d not in LEFTOVER_DIRS + ("shorts",)]:
        for d in LEFTOVER_DIRS:
            p = os.path.join(root, d)
            if os.path.isdir(p):
                found.append(p)
        for f in os.listdir(root):
            p = os.path.join(root, f)
            if os.path.isfile(p) and LEFTOVER_FILES.match(f):
                found.append(p)
    return found


def clean_up(out_dir, log=print):
    """Delete a finished render's downloaded photos, cached clips, voice and music pieces. Returns bytes freed.
    Only ever touches the known leftover folders and files inside out_dir."""
    base = os.path.realpath(out_dir)
    freed = 0
    for p in leftovers(out_dir):
        rp = os.path.realpath(p)
        if not rp.startswith(base + os.sep):
            continue
        try:
            if os.path.isdir(rp):
                n = _tree_size(rp)
                shutil.rmtree(rp)
            else:
                n = os.path.getsize(rp)
                os.remove(rp)
            freed += n
        except OSError as e:
            log(f"  couldn't delete {os.path.basename(rp)}: {e.strerror or e}")
    if freed:
        log(f"Cleaned up {freed / 1048576:.0f} MB of downloaded photos and cached clips")
    return freed


def forget_photo_files(project):
    """After a clean-up the photos are gone: keep each slide's search words (so a new render finds them again)
    and drop the paths to the deleted files."""
    for sl in project.get("slides", []):
        for ph in [sl.get("photo") or {}] + list(sl.get("photos_more") or []):
            if ph.get("_path") and not os.path.isfile(ph["_path"]):
                if ph.get("query") and not sl.get("photo_query") and not str(ph["query"]).lower().startswith("file:"):
                    sl["photo_query"] = ph["query"]
        if (sl.get("photo") or {}).get("_path") and not os.path.isfile(sl["photo"]["_path"]):
            sl.pop("photo", None)
        if sl.get("photos_more"):
            sl["photos_more"] = [p for p in sl["photos_more"] if os.path.isfile(p.get("_path") or "")]
            if not sl["photos_more"]:
                sl.pop("photos_more")
    return project


def scene_model_names(spec):
    """Every object name a scene asks for."""
    spec = spec or {}
    out = []
    for key in ("objects", "items", "steps", "events"):
        for o in spec.get(key) or []:
            if isinstance(o, dict) and o.get("model"):
                out.append(str(o["model"]))
            elif isinstance(o, str) and key == "objects":
                out.append(o)
    if spec.get("model"):
        out.append(str(spec["model"]))
    return out


def prepare_models(slides, s, log=print, check=None):
    """Find (and with Poly Pizza on, download) models the built-in kit lacks. Returns credit lines (CC-BY)."""
    from . import lib3d, models as MD
    lib3d.SETTINGS.update({"key": s.get("polypizza_key", ""), "online": bool(s.get("models_online")),
                           "allow_ccby": bool(s.get("models_allow_ccby"))})
    if os.path.isdir(lib3d.FOLDER):
        lib3d.build_index(lambda m: None)
    credits, done = [], set()
    for sl in slides:
        for name in scene_model_names(sl.get("scene")):
            key = name.strip().lower()
            if not key or key in done or key in ("text", "3d_text", "words", "number"):
                continue
            done.add(key)
            got = MD.resolve_any(name, icons=False)  # Poly Pizza first; icons are the last resort
            if not got and lib3d.SETTINGS["online"]:
                if check:
                    check()
                p = lib3d.online_find(name, log)
                got = "lib:" + os.path.relpath(p, lib3d.FOLDER) if p else None
            if got and got.startswith("lib:"):
                c = lib3d.credit_for(os.path.join(lib3d.FOLDER, got[4:]))
                if c and c not in credits:
                    credits.append(c)
    n = lib3d.count()
    if n:
        log(f"3D model library: {n} models" + (" (+ Poly Pizza)" if lib3d.SETTINGS["online"] else ""))
    return credits


def transition_pair(slides, i, mode="whip"):
    """How slide i comes in and goes out. Inside a section: a whip pan; into a new section: a zoom-through."""
    if mode == "cut":
        return None, None
    n = len(slides)

    def kind(j):  # transition between slide j-1 and slide j
        if j <= 0 or j >= n:
            return None
        if mode == "fade":
            return {"kind": "fade", "dur": 0.25}
        new_sec = slides[j].get("section") != slides[j - 1].get("section")
        return {"kind": "zoom" if new_sec else "whip", "dur": 0.32 if new_sec else 0.28, "dir": 1 if j % 2 else -1}
    return kind(i), kind(i + 1)


def check_renderer(mode, log=print):
    """'gpu' if the graphics card renders a test scene, else 'cpu' (with the reason in the log)."""
    from . import engine
    if mode == "cpu":
        log("Drawing 3D on the CPU (Settings › Renderer)")
        return "cpu"
    engine.set_backend(mode)
    engine.BACKEND["failed"] = ""
    try:
        from .frames import preview
        preview({"env": "studio", "objects": [{"model": "cube"}]}, None, 320, 180)
    except Exception as e:
        engine.BACKEND["failed"] = engine.BACKEND["failed"] or str(e)
    if engine.BACKEND["last"] == "gpu":
        log(f"Drawing 3D on the graphics card: {engine.BACKEND['info']}")
        check_renderer.last = "gpu"
        return "gpu"
    check_renderer.last = "cpu"
    log("Drawing 3D on the CPU (graphics card not available: " + (engine.BACKEND["failed"] or "?")[:160] + ")")
    return "cpu"


def short_credit(c):
    from .commons import short_credit as sc
    return sc(c)


def photo_layout(spec, ph, s, k=0):
    """(scene spec, full-screen image or None, on-screen credit) for a slide with a real picture."""
    style = s.get("picture_style", "mixed")
    credit = short_credit(ph.get("_credit", "")) if s.get("credits_on_screen", True) else ""
    kind = (spec or {}).get("type", "world")
    framed_ok = kind in ("world", "compare", "title") and len((spec or {}).get("objects") or []) <= 3
    # mixed: mostly full screen; now and then (every 4th picture) on an easel inside the 3D scene
    if style == "full" or not framed_ok or (style == "mixed" and k % 4 != 1):
        return spec, ph["_path"], credit
    try:
        with Image.open(ph["_path"]) as im:
            aspect = im.width / im.height
    except Exception:
        return spec, None, ""
    spec = dict(spec or {}, _photo={"path": ph["_path"], "aspect": aspect, "credit": credit,
                                   "caption": ph.get("_caption", "") if s.get("photo_captions", True) else ""})
    return spec, None, ""


def _set_rules(s):
    """'safe' (free for monetized videos, YouTube's ad-friendly picture rules) or 'relaxed'."""
    from . import commons, imagesources, ytrules
    on = str(s.get("photo_rules", "safe")) == "relaxed"
    commons.RELAXED = imagesources.RELAXED = ytrules.RELAXED = on


def add_pictures(project, slides, s, out_dir, credits, log=print, check=None):
    """Real pictures from Wikimedia Commons and the extra sources (imagesources.py) — only ones that are free
    for monetized videos. The writer's photo searches first, then the Wikipedia article's pictures, then (lots)
    plain slides. Never two pictures in a row (except the writer's own picks)."""
    from . import commons, imagesources
    commons.ALLOW_SA = imagesources.ALLOW_SA = bool(s.get("photo_allow_sa", False))
    _set_rules(s)
    commons.ALLOW_PEOPLE = imagesources.ALLOW_PEOPLE = bool(s.get("photo_people", True))
    imagesources.configure(s)
    folder = os.path.join(out_dir, "photos")
    topic = project.get("topic") or project.get("title", "")
    log("Finding real pictures (free for monetized videos)…")

    from . import ytrules

    def put(sl, q, path, credit, page, cap, about="", kind="auto"):
        sl["photo"] = {"query": q, "_path": path, "_credit": credit or "", "_page": page or "",
                       "_caption": cap or "", "_about": (about or "")[:600], "_kind": kind}
        credits.append(f"{q}: {credit or ''} {page or ''}".strip())

    n = 0
    for sl in slides:
        ph = sl.get("photo") or {}
        if ph.get("_path") and os.path.isfile(ph["_path"]):
            credits.append(f"{ph.get('query', '')}: {ph.get('_credit', '')} {ph.get('_page', '')}".strip())
            continue
        q = (sl.get("photo_query") or "").strip()
        if not q or (sl.get("scene") or {}).get("type") in ("bar_chart", "pie_chart"):
            continue
        if check:
            check()
        # your own search words are taken as they are; the writer's are also checked against the video's topic
        path, credit, page = commons.fetch_photo(q, folder, lambda m: None,
                                                 topic="" if sl.get("photo_query_own") else topic)
        if path:
            put(sl, q, path, credit, page, commons.LAST_CAPTION.get(q, ""), commons.LAST_ABOUT.get(q, ""),
                "own" if sl.get("photo_query_own") else "writer")
            n += 1
    if s.get("src_wikidata", True):
        # movies, shows, games, books, bands, famous people: the cast, people and places linked to the topic
        from . import popculture
        try:
            pool = popculture.hits(topic)
            done = {(sl.get("photo") or {}).get("_page") for sl in slides}
            pool = [h for h in pool if h["page"] not in done]
            placed = popculture.place(slides, pool, commons.slide_busy)
            for i, img in placed:
                path = commons.download(img, folder)
                if path:
                    put(slides[i], img["name"] or img["file"], path, img["credit"], img["page"], img["caption"],
                        img.get("about", ""), "wikidata")
                    n += 1
            if pool:
                log(f"  Wikidata: {len(pool)} free picture(s) of people and places linked to the topic, "
                    f"{len(placed)} placed by name")
        except Exception as e:
            log(f"  Wikidata pictures skipped ({e.__class__.__name__})")
    if s.get("wiki_images", True):
        lang = {"Spanish": "es", "French": "fr", "Italian": "it", "Portuguese": "pt", "German": "de", "Dutch": "nl",
                "Polish": "pl", "Russian": "ru", "Turkish": "tr", "Chinese": "zh", "Hindi": "hi"}.get(
            project.get("language") or "", "en")
        src = (project.get("source") or {}).get("url") or ""
        try:
            title, lang = commons.find_article(src or topic, lang)
            imgs = commons.article_images(title, lang) if title else []
            for i, img in commons.assign(slides, imgs, max_share=3):
                ctx = f"{slides[i].get('caption', '')} {slides[i].get('narration', '')}"
                if not ytrules.allowed(img["words"], "", topic, ctx):
                    continue
                path = commons.download(img, folder)
                if path:
                    put(slides[i], img["file"], path, img["credit"], img["page"], img.get("caption", ""),
                        img["words"], "wiki")
                    n += 1
        except Exception as e:
            log(f"  Wikipedia pictures skipped ({e.__class__.__name__})")
    if s.get("pictures") == "lots":
        def has(i):
            return 0 <= i < len(slides) and (slides[i].get("photo") or {}).get("_path")
        for i, sl in enumerate(slides):
            if commons.slide_busy(sl) or has(i - 1) or has(i + 1):
                continue
            q = commons.search_query(sl, topic)
            if not q:
                continue
            if check:
                check()
            path, credit, page = commons.fetch_photo(q, folder, lambda m: None, topic=topic)
            if path:
                put(sl, q, path, credit, page, commons.LAST_CAPTION.get(q, ""), commons.LAST_ABOUT.get(q, ""), "lots")
                n += 1
    # variety: a 3D scene that would look like the one before gets a real picture instead (if one is found)
    for sl in slides:
        if not (sl.get("_vary") or {}).get("picture") or commons.slide_busy(sl):
            continue
        q = commons.search_query(sl, topic)
        if not q:
            continue
        if check:
            check()
        path, credit, page = commons.fetch_photo(q, folder, lambda m: None, topic=topic)
        if path:
            put(sl, q, path, credit, page, commons.LAST_CAPTION.get(q, ""), commons.LAST_ABOUT.get(q, ""), "vary")
            n += 1
    n -= youtube_picture_rules(slides, topic, log)
    credits[:] = picture_credits(slides)
    log(f"  {n} new picture(s); {len(credits)} in the video")
    return n


def youtube_picture_rules(slides, topic, log=print):
    """YouTube's rules for the finished picture list (ytrules.py): nothing sensitive in the first seconds, a
    second check of every picture against its slide, and pictures on at most ~40% of the slides (an image
    slideshow isn't monetizable). Your own picks are only checked, never dropped for the share. Returns how many
    pictures were taken out."""
    from . import ytrules
    out = 0

    def drop(sl, why):
        nonlocal out
        log(f"  picture on '{(sl.get('caption') or '')[:40]}' left out: {why}")
        sl["photo"] = None
        out += 1
    for i, sl in enumerate(slides):
        ph = sl.get("photo") or {}
        if not ph.get("_path") or ph.get("_kind") == "own":
            continue
        verdict, why = ytrules.check(" ".join([ph.get("_about", ""), ph.get("_caption", ""), ph.get("query", "")]),
                                     ph.get("query", ""), topic, f"{sl.get('caption', '')} {sl.get('narration', '')}")
        if verdict == "never":
            drop(sl, why)
        elif verdict == "context" and i == 0 and not ytrules.RELAXED:
            drop(sl, "sensitive pictures stay out of the first seconds (YouTube ad rules)")
    have = [i for i, sl in enumerate(slides) if (sl.get("photo") or {}).get("_path")]
    cap = len(slides) if ytrules.RELAXED else max(1, int(len(slides) * ytrules.MAX_PICTURE_SHARE))
    order = ["vary", "lots", "auto", "wiki", "wikidata", "writer"]
    extra = sorted((i for i in have if slides[i]["photo"].get("_kind") != "own"),
                   key=lambda i: (order.index(slides[i]["photo"].get("_kind", "auto"))
                                  if slides[i]["photo"].get("_kind", "auto") in order else 0, -i))
    while len(have) > cap and extra:
        i = extra.pop(0)
        drop(slides[i], "keeping pictures to about 40% of the video (YouTube's slideshow rule)")
        have.remove(i)
    return out


def photos_needed(dur, secs):
    """How many photos a slide of `dur` seconds gets when each should stay about `secs` seconds."""
    secs = max(2.0, float(secs or 6))
    return max(1, int(dur / secs + 0.35))


def photo_story(project, slides, durs, s, out_dir, log=print, check=None):
    """Photos only: every slide gets enough photos to change about every `photo_secs` seconds. The same photo
    is never used twice in the video; when a search runs dry a slide just keeps each photo up longer."""
    from . import commons, imagesources
    commons.ALLOW_SA = imagesources.ALLOW_SA = bool(s.get("photo_allow_sa", False))
    _set_rules(s)
    commons.ALLOW_PEOPLE = imagesources.ALLOW_PEOPLE = bool(s.get("photo_people", True))
    imagesources.configure(s)
    folder = os.path.join(out_dir, "photos", "story")
    topic = project.get("topic") or project.get("title", "")
    secs = float(s.get("photo_secs", 6) or 6)
    used = set()
    for sl in slides:
        for p_ in [sl.get("photo") or {}] + list(sl.get("photos_more") or []):
            if p_.get("_page"):
                used.add(p_["_page"])
            elif p_.get("_path"):
                used.add(p_["_path"])
    want_total = sum(photos_needed(d, secs) for d in durs)
    log(f"Photos only: about {want_total} photo(s), each up for about {secs:g} s…")
    got_total = 0
    for i, sl in enumerate(slides):
        have = [p_ for p_ in [sl.get("photo") or {}] + list(sl.get("photos_more") or [])
                if p_.get("_path") and os.path.isfile(p_["_path"])]
        need = photos_needed(durs[i] if i < len(durs) else secs, secs) - len(have)
        if need > 0:
            if check:
                check()
            queries = []
            for q in ((sl.get("photo") or {}).get("query"), sl.get("photo_query"),
                      commons.search_query(sl, topic), sl.get("caption")):
                q = (q or "").strip()
                if q and not re.match(r"(?i)^file:", q) and q not in queries:
                    queries.append(q)
            for q in queries:
                if need <= 0:
                    break
                try:
                    found = commons.choices(q, folder, "" if sl.get("photo_query_own") else topic, n=need + 2,
                                            log=lambda m: None, skip=used, limit_s=40)
                except Exception:
                    found = []
                for c in found:
                    if need <= 0:
                        break
                    if c["page"] in used or c["path"] in used:
                        continue
                    used.update((c["page"], c["path"]))
                    have.append({"query": q, "_path": c["path"], "_credit": c.get("credit", ""),
                                 "_page": c.get("page", ""), "_caption": c.get("caption", "")})
                    need -= 1
        if have:
            sl["photo"], sl["photos_more"] = have[0], have[1:]
            got_total += len(have)
        else:
            sl.pop("photos_more", None)
    log(f"  {got_total} photo(s) in the video" + ("" if got_total >= want_total else
                                                 " (fewer found, so some stay up longer)"))
    return got_total


def picture_credits(slides):
    out = []
    for sl in slides:
        for ph in [sl.get("photo") or {}] + list(sl.get("photos_more") or []):
            if not ph.get("_path"):
                continue
            if not ph.get("_credit") and not ph.get("_page"):
                continue  # your own picture: nothing to credit
            line = f"{ph.get('query', '')}: {ph.get('_credit', '')} {ph.get('_page', '')}".strip()
            if line not in out:
                out.append(line)
    return out


def review_items(slides, topic=""):
    """The real pictures, for the review window (Photos only: every photo of a slide, with its "part")."""
    from .commons import short_credit
    from .imagesources import source_of
    items = []
    for i, sl in enumerate(slides):
        phs = [sl.get("photo") or {}] + list(sl.get("photos_more") or [])
        n = sum(1 for ph in phs if ph.get("_path"))
        for part, ph in enumerate(phs):
            if not ph.get("_path"):
                continue
            items.append({"slide": i, "part": part, "parts": n, "headline": sl.get("caption", ""),
                          "narration": sl.get("narration", ""), "path": ph["_path"],
                          "credit": ph.get("_credit", ""), "short": short_credit(ph.get("_credit", "")),
                          "source": source_of(ph.get("_credit", "")) or "Wikimedia Commons",
                          "page": ph.get("_page", ""), "caption": ph.get("_caption", ""),
                          "query": ph.get("query", "") or sl.get("photo_query", ""),
                          "tried": [ph.get("_page", "")], "action": "keep", "topic": topic,
                          "warn": _yt_warn(ph, sl, topic, i)})
    return items


def _yt_warn(ph, sl, topic, i):
    from . import ytrules
    v, why = ytrules.check(" ".join([ph.get("_about", ""), ph.get("_caption", ""), ph.get("query", "")]),
                           ph.get("query", ""), topic, f"{sl.get('caption', '')} {sl.get('narration', '')}")
    if v == "never":
        return "⚠ YouTube: " + why
    if v == "context":
        return "ⓘ YouTube: " + why + (" — move it off the first slide" if i == 0 else "")
    return ""


def picture_choices(query, s, out_dir, item=None, cancel=None, progress=None, limit_s=60, n=8):
    """Up to 8 free pictures for a search from every source that's switched on, best match first."""
    from . import commons, imagesources
    commons.ALLOW_SA = imagesources.ALLOW_SA = bool(s.get("photo_allow_sa", False))
    _set_rules(s)
    commons.ALLOW_PEOPLE = imagesources.ALLOW_PEOPLE = bool(s.get("photo_people", True))
    imagesources.configure(s)
    topic = (item or {}).get("topic", "")
    found = commons.choices(query, os.path.join(out_dir, "photos", "choices"), topic, n=n, log=lambda m: None,
                            skip=(item or {}).get("tried") or (), cancel=cancel, progress=progress, limit_s=limit_s)
    out = []
    for c in found:
        it = dict(item or {}, path=c["path"], credit=c["credit"], page=c["page"], short=c["short"],
                  source=c["source"], caption=c["caption"] if s.get("photo_captions", True) else "", query=query,
                  action="keep", relevance=c["relevance"])
        it["tried"] = list((item or {}).get("tried") or []) + [c["page"]]
        out.append(it)
    return out


def swap_picture(item, s, out_dir):
    """The next free picture for the same search, skipping the ones already tried."""
    q = item.get("query") or ""
    if not q or re.match(r"(?i)^file:", q):
        q = item.get("headline") or ""
    if not q:
        return None
    got = picture_choices(q, s, out_dir, item, limit_s=40, n=1)
    return got[0] if got else None


def apply_review(slides, items, s):
    """Put the reviewed pictures back: kept/swapped/picked ones go on their slide, removed ones are taken off.
    Items with a "part" above 0 are a slide's extra photos (Photos only)."""
    by = {}
    for it in items:
        if 0 <= it.get("slide", -1) < len(slides):
            by.setdefault(it["slide"], []).append(it)
    for i, its in by.items():
        sl = slides[i]
        its.sort(key=lambda it: it.get("part") or 0)
        keep = []
        for it in its:
            if it.get("action") != "remove" and it.get("path"):
                keep.append({"query": it.get("query", ""), "_path": it["path"], "_credit": it.get("credit", ""),
                             "_page": it.get("page", ""),
                             "_caption": it.get("caption", "") if s.get("photo_captions", True) else "",
                             "_about": str(it.get("about", ""))[:600], "_kind": "own"})
        # parts not in the review (shouldn't happen) are left as they were
        reviewed = {it.get("part") or 0 for it in its}
        old = [sl.get("photo") or {}] + list(sl.get("photos_more") or [])
        for part, ph in enumerate(old):
            if part not in reviewed and ph.get("_path"):
                keep.append(ph)
        if keep:
            sl["photo"] = keep[0]
            if len(keep) > 1 or sl.get("photos_more"):
                sl["photos_more"] = keep[1:]
        else:
            sl.pop("photo", None)
            sl.pop("photos_more", None)
            sl["photo_query"] = ""


def picture_license_text(credits, s):
    lic = "public domain, CC0, CC BY or CC BY-SA" if s.get("photo_allow_sa") else "public domain, CC0 or CC BY"
    head = ("Pictures in this video. Every one is free for any use including monetized videos (" + lic + ");\n"
            "the credit lines are also in the YouTube description.\n\n"
            "Sources: Wikimedia Commons (license read from each file; trademarks/insignia skipped), NASA Image\n"
            "Library (NASA logos and anything crediting others skipped), Openverse (CC0 / PD / CC BY with commercial\n"
            "use), Smithsonian Open Access (CC0 only), The Met Open Access (CC0). Pictures of children are never used.\n"
            "People shown are for information only: don't use them in thumbnails or ads, or suggest they endorse you.\n\n")
    if str(s.get("photo_rules", "safe")) == "relaxed":
        head = ("Pictures in this video (RELAXED picture rules). Some may be licensed CC BY-NC (non-commercial)\n"
                "or CC BY-ND (no derivatives): don't monetize this video, and keep every credit below in the\n"
                "description. Pictures you added from your own computer aren't listed; you're responsible for them.\n\n")
    return head + "\n".join(credits) + "\n"


def _ts_sec(ts):
    parts = [int(x) for x in ts.split(":")]
    sec = 0
    for p in parts:
        sec = sec * 60 + p
    return sec


def make_thumbnail(project, slides, path, theme="Clean", vertical=False):
    from .frames import render_frame
    from .scenes import Scene
    from . import overlay
    W, H = (1280, 720) if not vertical else (1080, 1920)
    def score(sl):
        sc = sl.get("scene") or {}
        kind = sc.get("type", "world")
        if kind == "world":
            objs = sc.get("objects") or []
            return 2 + min(3, len(objs)) - sum(1 for o in objs if isinstance(o, dict) and o.get("action") in
                                               ("launch", "fly", "drive"))
        return {"globe": 3, "solar_system": 3, "layers": 2}.get(kind, 0)
    pick = max(slides, key=score)
    spec = json.loads(json.dumps(pick.get("scene") or {}))
    for o in spec.get("objects") or []:
        if isinstance(o, dict):
            o.pop("label", None)
    sc = Scene(spec, 6.0, W / H, 3)
    img = render_frame(sc, 3.0, W, H, None, theme, 2, None, "", False)
    text = project.get("thumbnail_text") or project.get("title", "")
    img = overlay.draw_big_text(img, (text.upper(), ""), 5.0, "Bold" if theme == "Clean" else theme, vertical)
    img.save(path)
    return path


def pick_short_ranges(slides, durs, count=3, max_len=58.0, min_len=15.0):
    """Runs of consecutive slides inside one section, 15-58 s, starting at a section start (a natural hook)."""
    out = []
    i = 0
    n = len(slides)
    starts = [i for i in range(n) if i == 0 or slides[i].get("section") != slides[i - 1].get("section")]
    for st in starts[1:] + starts[:1]:
        tot, j = 0.0, st
        while j < n and slides[j].get("section") == slides[st].get("section") and tot + durs[j] <= max_len:
            tot += durs[j]
            j += 1
        if j > st and tot >= min_len:
            out.append((st, j))
        if len(out) >= count:
            break
    return out


def make_shorts(project, slides, voices, durs, spans, s, out_dir, cache, enc, fps, ss, theme, music, log, check,
                workers):
    ranges = pick_short_ranges(slides, durs, int(s.get("shorts_count", 3)))
    if not ranges:
        return []
    W, H = 1080, 1920
    folder = os.path.join(out_dir, "shorts")
    os.makedirs(folder, exist_ok=True)
    log(f"Making {len(ranges)} vertical Shorts…")
    outs = []
    for k, (a, b) in enumerate(ranges):
        check()
        jobs, audio = [], []
        for i in range(a, b):
            sl = slides[i]
            st, en = spans[i]
            words = caption_groups(word_times(sl["narration"], st, en))
            sub = {"caption": sl.get("caption", ""), "section": "", "_first_in_section": False}
            from . import variety
            spec = variety.apply(sl.get("scene"), sl.get("_vary"))
            spec["_cues"] = cues_for(sl["narration"], st, en)
            spec["_cuts"] = bool(s.get("camera_cuts", True))
            spec["_dof"] = bool(s.get("depth_of_field", True))
            spec["_mb"] = bool(s.get("motion_blur", True))
            tr_in = {"kind": "whip", "dur": 0.28, "dir": 1 if i % 2 else -1} if i > a else None
            tr_out = {"kind": "whip", "dur": 0.28, "dir": -1 if i % 2 else 1} if i < b - 1 else None
            spec, flat = flat_spec(sl, spec, s, voices[i], None)
            key = _h(spec, sub, durs[i], W, H, fps, ss, theme, words, "short", enc, tr_in, tr_out,
                     s.get("renderer"), flat, "v2")
            jobs.append({"spec": spec, "slide": sub, "dur": durs[i], "W": W, "H": H, "fps": fps,
                         "renderer": check_renderer.last if hasattr(check_renderer, "last") else "auto",
                         "trans_in": tr_in, "trans_out": tr_out, "motion_blur": spec["_mb"], "flat": flat,
                         "ss": ss, "theme": theme, "out": os.path.join(cache, f"sseg_{key}.mp4"), "encoder": enc,
                         "seed": i, "words": words, "watermark": s.get("watermark", ""),
                         "fade_in": 0, "fade_out": 0.25 if i == b - 1 else 0})
            aa, _ = wav_read(voices[i])
            buf = np.zeros(int(round(durs[i] * SR)), np.float32)
            off = int(float(s["lead_in"]) * SR)
            buf[off:off + len(aa)] = aa[: len(buf) - off]
            audio.append(buf)
        run_parallel([j for j in jobs if not os.path.isfile(j["out"])], workers, check)
        vid = os.path.join(cache, f"short_{k}_video.mp4")
        concat_videos([j["out"] for j in jobs], vid)
        vw = os.path.join(cache, f"short_{k}_voice.wav")
        wav_write(vw, np.concatenate(audio))
        total = sum(durs[a:b])
        am = os.path.join(cache, f"short_{k}.m4a")
        mix_audio(vw, music, am, total, dict(s, music_volume=float(s.get("music_volume", 0.1)) * 0.8))
        name = slugify(slides[a].get("caption") or slides[a].get("section") or f"short {k + 1}", 40)
        out = os.path.join(folder, f"short_{k + 1:02d}_{name}.mp4")
        mux(vid, am, out)
        outs.append(out)
        log(f"  Short {k + 1}: {fmt_ts(total)}  {os.path.basename(out)}")
    return outs
