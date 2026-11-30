"""One finished frame = 3D scene + text on top."""
from . import overlay
from .engine import render
from .scenes import Scene


def render_frame(scene, t, W, H, slide=None, theme="Clean", ss=2, words=None, watermark="", show_caption=True,
                 fade_in=0.0, fade_out=0.0):
    meshes, cam, look, labels = scene.frame(t)
    img = render(meshes, cam, W, H, look, ss=ss)
    if getattr(scene, "photo", None):
        img = draw_photo(img, scene, t, cam)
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
        import numpy as np
        from .engine import rgb
        c = tuple(int(x * 255) for x in rgb(look.bg_bottom))
        img = overlay.fade(img, k, c)
    return img


def preview(spec, slide=None, W=960, H=540, t=None, dur=8.0, theme="Clean", seed=0):
    sc = Scene(spec, dur, W / H, seed)
    return render_frame(sc, dur * 0.65 if t is None else t, W, H, slide, theme, ss=2)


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


def draw_photo(img, scene, t, cam):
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
    path = scene.photo["path"]
    if path not in _PHOTO_CACHE:
        if len(_PHOTO_CACHE) > 8:
            _PHOTO_CACHE.clear()
        im = Image.open(path).convert("RGB")
        im.thumbnail((1600, 1600))
        _PHOTO_CACHE[path] = im
    src = _PHOTO_CACHE[path]
    sw, sh = src.size
    target = scene.photo["w"] / scene.photo["h"]
    if sw / sh > target:  # crop to the frame's shape
        cw = sh * target
        box = ((sw - cw) / 2, 0, (sw + cw) / 2, sh)
    else:
        ch = sw / target
        box = (0, (sh - ch) / 2, sw, (sh + ch) / 2)
    srcq = [(box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3])]
    dst = [tuple(p) for p in P.tolist()]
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
