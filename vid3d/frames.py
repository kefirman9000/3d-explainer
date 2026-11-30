"""One finished frame = 3D scene + text on top."""
import numpy as np

from . import overlay
from .engine import render
from .scenes import Scene


def _transition(trans_in, trans_out, t, dur):
    """(kind, amount 0-1, direction) of the transition happening at time t, or None."""
    if trans_in and t < trans_in.get("dur", 0.3):
        k = t / trans_in["dur"]
        return trans_in["kind"], (1 - k) ** 2, trans_in.get("dir", 1), "in"
    if trans_out and t > dur - trans_out.get("dur", 0.3):
        k = (t - (dur - trans_out["dur"])) / trans_out["dur"]
        return trans_out["kind"], k * k, trans_out.get("dir", 1), "out"
    return None


def _move_camera(cam, kind, amount, direction, side):
    import math
    import numpy as np
    from .engine import Camera
    off = cam.eye - cam.target
    if kind == "whip":
        a = math.radians(75 * amount * direction * (1 if side == "out" else -1))
        c, s = math.cos(a), math.sin(a)
        off = np.array([c * off[0] + s * off[2], off[1], -s * off[0] + c * off[2]], np.float32)
    elif kind == "zoom":
        off = off * ((1 - 0.85 * amount) if side == "out" else (1 + 1.8 * amount))
    return Camera(cam.target + off, cam.target, cam.fov)


def _motion_blur(img, kind, amount):
    from PIL import Image
    if amount < 0.03:
        return img
    W, H = img.size
    if kind == "whip":
        f = 1 + amount * 28
        return img.resize((max(8, int(W / f)), H), Image.BOX).resize((W, H), Image.BILINEAR)
    if kind == "zoom":
        out = img
        for k, wgt in ((1.05, 0.5), (1.12, 0.35), (1.22, 0.25)):
            s = 1 + (k - 1) * amount
            w2, h2 = int(W / s), int(H / s)
            crop = img.crop(((W - w2) // 2, (H - h2) // 2, (W - w2) // 2 + w2, (H - h2) // 2 + h2)).resize((W, H))
            out = Image.blend(out, crop, wgt * amount)
        return out
    return img


def _draw3d(scene, t, W, H, ss, trans_in, trans_out):
    meshes, cam, look, labels = scene.frame(t)
    tr = _transition(trans_in, trans_out, t, scene.dur)
    if tr and tr[0] in ("whip", "zoom"):
        cam = _move_camera(cam, tr[0], tr[1], tr[2], tr[3])
    quads = photo_quads(scene, t) or []
    scr = getattr(scene, "screen", None)
    shown = scr["fn"](t) if scr and scr.get("fn") else None
    if shown is not None:
        quads.append((scr["corners"], shown[0], shown[1], 1.0))
    img = render(meshes, cam, W, H, look, ss=ss, quads=quads or None)
    from .engine import BACKEND
    if getattr(scene, "photo", None):
        img = draw_photo(img, scene, t, cam, warp=BACKEND["last"] != "gpu")
    if shown is not None and BACKEND["last"] != "gpu":
        img = _warp_onto(img, shown[0], scr["corners"], cam)
    return img, meshes, cam, look, labels, tr


def grade(img, gain, sat=1.0):
    """Colour grade: per-channel gain and saturation (sunset warmth, night blue, grey rain)."""
    from PIL import Image
    a = np.asarray(img, np.float32)
    if abs(sat - 1.0) > 1e-3:
        lum = (a @ np.array([0.299, 0.587, 0.114], np.float32))[..., None]
        a = lum + (a - lum) * sat
    a = a * np.asarray(gain, np.float32)
    return Image.fromarray(np.clip(a + 0.5, 0, 255).astype(np.uint8), "RGB")


def _warp_onto(img, src, corners, cam):
    """Paint a picture onto a flat quad in the scene (the CPU renderer's way of texturing)."""
    from PIL import Image, ImageDraw
    W, H = img.size
    P, z = cam.project(corners, W, H)
    if (z <= 0.1).any():
        return img
    dst = [tuple(p) for p in P.tolist()]
    sw, sh = src.size
    try:
        c = _coeffs(dst, [(0, 0), (sw, 0), (sw, sh), (0, sh)])
    except Exception:
        return img
    warped = src.transform((W, H), Image.PERSPECTIVE, c, Image.BILINEAR)
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).polygon(dst, fill=255)
    return Image.composite(warped, img, mask)


def render_flat_frame(player, t, dur, words=None, watermark="", fade_in=0.0, fade_out=0.0, trans_in=None,
                      trans_out=None):
    """A full-screen 2D slide frame with the same transitions, words, watermark and fades as the 3D ones."""
    img, _ = player.frame(t)
    tr = _transition(trans_in, trans_out, t, dur)
    if tr and tr[0] in ("whip", "zoom"):
        from PIL import Image
        W, H = img.size
        if tr[0] == "whip":   # slide the drawing sideways, blurred, like a camera whip
            off = int(W * 0.35 * tr[1] * tr[2] * (-1 if tr[3] == "out" else 1))
            moved = Image.new("RGB", (W, H), img.getpixel((2, 2)))
            moved.paste(img, (off, 0))
            img = moved
        img = _motion_blur(img, tr[0], tr[1])
    elif tr and tr[0] == "fade":
        img = overlay.fade(img, 1 - tr[1], (255, 255, 255))
    if words:
        img = overlay.draw_words(img, words, t)
    if watermark:
        img = overlay.draw_watermark(img, watermark)
    k = 1.0
    if fade_in > 0 and t < fade_in:
        k = t / fade_in
    if fade_out > 0 and t > dur - fade_out:
        k = min(k, (dur - t) / fade_out)
    if k < 1.0:
        img = overlay.fade(img, k, (0, 0, 0))
    return img


def render_frame(scene, t, W, H, slide=None, theme="Clean", ss=2, words=None, watermark="", show_caption=True,
                 fade_in=0.0, fade_out=0.0, trans_in=None, trans_out=None, shutter=0.0):
    """shutter > 0 (seconds, e.g. half a frame): fast movement gets real motion blur (a few in-between moments
    blended), on the graphics card only. Transitions have their own blur."""
    subs = []
    if shutter > 0 and t > shutter and not _transition(trans_in, trans_out, t, scene.dur):
        from .engine import BACKEND
        if BACKEND.get("last") == "gpu" or (BACKEND.get("mode") == "gpu" and not BACKEND.get("failed")):
            px = scene.motion(t, shutter, W, H)
            n = int(min(5, 1 + px // max(4.0, W / 240)))     # a sample for every ~8 px moved (at 1080p)
            if n >= 2:
                subs = [t - shutter * (k + 1) / n for k in range(n - 1)][::-1]
    acc = None
    for st in subs:   # the earlier moments first, so the scene ends up in its state at t
        a = np.asarray(_draw3d(scene, st, W, H, ss, trans_in, trans_out)[0], np.float32)
        acc = a if acc is None else acc + a
    img, meshes, cam, look, labels, tr = _draw3d(scene, t, W, H, ss, trans_in, trans_out)
    if acc is not None:
        from PIL import Image
        img = Image.fromarray(np.clip((acc + np.asarray(img, np.float32)) / (len(subs) + 1) + 0.5, 0, 255)
                              .astype(np.uint8), "RGB")
    if getattr(scene, "grade", None):  # time of day / weather colour
        img = grade(img, *scene.grade)
    if getattr(scene, "dof", None):  # close-up: background softly out of focus (labels and text stay sharp)
        from . import dof
        try:
            dep = dof.depth_map(meshes, cam, max(16, W // 4), max(16, H // 4), look)
            img = dof.apply(img, dep, *scene.dof)
        except Exception:
            pass  # never lose a frame over the blur
    vertical = H > W
    avoid = []
    if slide and show_caption and not scene.big_text:
        box = overlay.caption_box(W, H, slide.get("caption", ""), vertical)
        if box:
            avoid.append(box)
    img = overlay.draw_labels(img, labels, cam, theme, 1.15 if vertical else 1.0, avoid)
    if scene.big_text:
        img = overlay.draw_big_text(img, scene.big_text, t, theme, vertical)
    if slide and show_caption and not scene.big_text:
        img = overlay.draw_caption(img, slide.get("caption", ""), t, theme, slide.get("section", "")
                                   if slide.get("_first_in_section") else "", vertical)
    if tr and tr[0] in ("whip", "zoom"):
        img = _motion_blur(img, tr[0], tr[1])
    elif tr and tr[0] == "fade":
        from .engine import rgb
        img = overlay.fade(img, 1 - tr[1], tuple(int(x * 255) for x in rgb(look.bg_bottom)))
    if words:
        img = overlay.draw_words(img, words, t)
    if watermark:
        img = overlay.draw_watermark(img, watermark)
    k = 1.0
    if fade_in > 0 and t < fade_in:
        k = t / fade_in
    if fade_out > 0 and t > scene.dur - fade_out:
        k = min(k, (scene.dur - t) / fade_out)
    if k < 1.0:
        from .engine import rgb
        c = tuple(int(x * 255) for x in rgb(look.bg_bottom))
        img = overlay.fade(img, k, c)
    return img


def preview(spec, slide=None, W=960, H=540, t=None, dur=8.0, theme="Clean", seed=0):
    sc = Scene(spec, dur, W / H, seed)
    return render_frame(sc, dur * 0.65 if t is None else t, W, H, slide, theme, ss=2)


def preview_2d(slide, look, W=960, H=540, theme="Clean", flat_theme="Paper", seed=0):
    """A 2D slide as it will look: full screen ("flat") or on a screen in the 3D world ("screen")."""
    from .flat.convert import to_2d
    from .flat.player import FlatPlayer
    fp = FlatPlayer(to_2d(slide, figures=look == "flat"), 8.0, 0.3, None, seed, W, H,
                    flat_theme if look == "flat" else "Whiteboard", screen=look == "screen", reveal="all")
    if look == "flat":
        return fp.frame(6.0)[0]
    sc = Scene({"type": "screen"}, 8.0, W / H, seed)
    sc.screen["fn"] = fp.raw
    return render_frame(sc, 5.0, W, H, slide, theme, ss=2)


_PHOTO_CACHE = {}


def _coeffs(dst, src):
    """Perspective coefficients mapping output (dst quad) back to input (src rect) for PIL."""
    import numpy as np
    A, B = [], []
    for (x, y), (u, v) in zip(dst, src):
        A.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        A.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        B += [u, v]
    return np.linalg.solve(np.array(A, float), np.array(B, float)).tolist()


def _photo_image(scene):
    """The picture cropped to its frame's shape (cached)."""
    from PIL import Image
    path = scene.photo["path"]
    target = round(scene.photo["w"] / scene.photo["h"], 3)
    key = (path, target)
    if key not in _PHOTO_CACHE:
        if len(_PHOTO_CACHE) > 8:
            _PHOTO_CACHE.clear()
        im = Image.open(path).convert("RGB")
        im.thumbnail((1600, 1600))
        sw, sh = im.size
        if sw / sh > target:
            cw = sh * target
            box = ((sw - cw) / 2, 0, (sw + cw) / 2, sh)
        else:
            ch = sw / target
            box = (0, (sh - ch) / 2, sw, (sh + ch) / 2)
        _PHOTO_CACHE[key] = im.crop(tuple(int(round(x)) for x in box))
    return _PHOTO_CACHE[key], key


def photo_quads(scene, t):
    if not getattr(scene, "photo", None):
        return None
    q = scene.photo_quad(t)
    if not q:
        return None
    img, key = _photo_image(scene)
    return [(q[0], img, str(key), 1.0)]


def draw_photo(img, scene, t, cam, warp=True):
    from PIL import Image, ImageDraw
    from .fonts import get_font
    q = scene.photo_quad(t)
    if not q:
        return img
    corners, k = q
    W, H = img.size
    P, z = cam.project(corners, W, H)
    if (z <= 0.1).any():
        return img
    dst = [tuple(p) for p in P.tolist()]
    if warp:
        src, _ = _photo_image(scene)
        sw, sh = src.size
        srcq = [(0, 0), (sw, 0), (sw, sh), (0, sh)]
        try:
            c = _coeffs(dst, srcq)
        except Exception:
            return img
        warped = src.transform((W, H), Image.PERSPECTIVE, c, Image.BICUBIC)
        mask = Image.new("L", (W, H), 0)
        ImageDraw.Draw(mask).polygon(dst, fill=255)
        img = Image.composite(warped, img, mask)
    cr = scene.photo.get("credit")
    if cr and k > 0.9:
        d = ImageDraw.Draw(img)
        s = min(W, H) / 1080
        f = get_font(max(10, int(15 * s)), "Clean (Segoe UI)", False)
        txt = cr if len(cr) < 70 else cr[:67] + "…"
        x, y = dst[2]
        d.text((x - 6 * s, y - 6 * s), txt, font=f, fill=(255, 255, 255), anchor="rd",
               stroke_width=max(1, int(2 * s)), stroke_fill=(0, 0, 0))
    return img
