"""2D text drawn on top of the 3D picture: headline caption, object labels, big numbers, title cards and
word-by-word captions for Shorts. Drawn at full resolution so text stays crisp."""
import math
import re

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from .fonts import get_font
from .engine import ease_out

THEMES = {
    # name: (caption bg, caption text, accent, label bg, label text)
    "Clean": ("#ffffff", "#1b1f3b", "#4361ee", "#ffffff", "#1b1f3b"),
    "Dark": ("#14172b", "#ffffff", "#ffb703", "#14172b", "#ffffff"),
    "Bold": ("#ffd60a", "#111111", "#ef476f", "#111111", "#ffffff"),
    "Mint": ("#e9fff7", "#073b4c", "#06d6a0", "#073b4c", "#ffffff"),
}
FONT = "Clean (Segoe UI)"


def _rgba(h, a=255):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) + (int(a),)


def wrap(draw, text, font, max_w):
    lines = []
    for para in str(text).split("\n"):
        words, cur = para.split(), ""
        for w in words:
            test = (cur + " " + w).strip()
            if draw.textlength(test, font=font) <= max_w or not cur:
                cur = test
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
    return [ln for ln in lines if ln is not None]


def _shadowed_box(layer, box, radius, fill, shadow=60):
    x0, y0, x1, y1 = box
    sh = Image.new("RGBA", layer.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle((x0 + 4, y0 + 8, x1 + 4, y1 + 8), radius, fill=(10, 14, 30, shadow))
    sh = sh.filter(ImageFilter.GaussianBlur(10))
    layer.alpha_composite(sh)
    ImageDraw.Draw(layer).rounded_rectangle(box, radius, fill=fill)


def draw_labels(img, labels, cam, theme="Clean", scale=1.0, avoid=()):
    """labels: [((x, y, z) world, text, alpha)]. Each gets a dot, a leader line and a rounded tag."""
    if not labels:
        return img
    W, H = img.size
    th = THEMES.get(theme, THEMES["Clean"])
    s = min(W, H) / 1080 * scale
    font = get_font(int(34 * s), FONT, True)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    placed = list(avoid)
    for pos, text, alpha in labels:
        if not text or alpha <= 0:
            continue
        P, z = cam.project(np.array([pos], np.float32), W, H)
        if z[0] <= 0.2:
            continue
        x, y = float(P[0][0]), float(P[0][1])
        lines = wrap(d, text, font, 420 * s)
        lh = int(font.size * 1.18)
        tw = max(d.textlength(ln, font=font) for ln in lines)
        bw, bh = tw + 36 * s, lh * len(lines) + 22 * s
        lift = 60 * s * ease_out(alpha)
        bx, by = x - bw / 2, y - lift - bh
        bx = min(max(bx, 20 * s), W - bw - 20 * s)
        by = min(max(by, 20 * s), H - bh - 20 * s)
        for _ in range(8):  # nudge away from earlier tags
            hit = [p for p in placed if not (bx + bw < p[0] or bx > p[2] or by + bh < p[1] or by > p[3])]
            if not hit:
                break
            by = hit[0][1] - bh - 10 * s
            if by < 20 * s:
                by = hit[0][3] + 10 * s
        for _ in range(6):
            hit = [p for p in placed if not (bx + bw < p[0] or bx > p[2] or by + bh < p[1] or by > p[3])]
            if not hit:
                break
            by = hit[0][3] + 10 * s
        placed.append((bx, by, bx + bw, by + bh))
        # drawn on in order: the dot pops, the pointer line grows toward the tag, then the tag fades up
        dot_k = min(1.0, alpha / 0.2)
        line_k = ease_out(min(1.0, max(0.0, (alpha - 0.1) / 0.45)))
        box_k = min(1.0, max(0.0, (alpha - 0.4) / 0.6))
        a = int(255 * dot_k)
        ex, ey = bx + bw / 2, by + bh
        if line_k > 0:
            d.line([(x, y), (x + (ex - x) * line_k, y + (ey - y) * line_k)], fill=_rgba(th[2], 255),
                   width=max(2, int(4 * s)))
        r = 9 * s * (0.4 + 0.6 * ease_out(dot_k))
        d.ellipse([x - r, y - r, x + r, y + r], fill=_rgba(th[2], a), outline=_rgba("#ffffff", a), width=max(1, int(3 * s)))
        if box_k > 0:
            box = (bx, by, bx + bw, by + bh)
            _shadowed_box(layer, box, int(16 * s), _rgba(th[3], int(235 * box_k)), int(70 * box_k))
            d = ImageDraw.Draw(layer)
            for i, ln in enumerate(lines):
                d.text((bx + bw / 2, by + 11 * s + i * lh + lh / 2), ln, font=font, fill=_rgba(th[4], int(255 * box_k)),
                       anchor="mm")
    img = img.convert("RGBA")
    img.alpha_composite(layer)
    return img.convert("RGB")


def _caption_layout(W, H, text, vertical):
    s = min(W, H) / 1080
    size = int((52 if not vertical else 66) * s)
    font = get_font(size, FONT, True)
    d = ImageDraw.Draw(Image.new("L", (8, 8)))
    max_w = W * (0.62 if not vertical else 0.86)
    lines = wrap(d, text, font, max_w)[:3]
    lh = int(size * 1.15)
    tw = max(d.textlength(ln, font=font) for ln in lines)
    pad = 28 * s
    bw, bh = tw + pad * 2 + 14 * s, lh * len(lines) + pad * 1.4
    if vertical:
        bx, by = (W - bw) / 2, H * 0.11
    else:
        bx, by = 60 * s, 56 * s
    return s, font, lines, lh, pad, bx, by, bw, bh


def caption_box(W, H, text, vertical=False):
    if not text:
        return None
    s, font, lines, lh, pad, bx, by, bw, bh = _caption_layout(W, H, text, vertical)
    return (bx - 10 * s, by - 10 * s, bx + bw + 10 * s, by + bh + 50 * s)


def draw_caption(img, text, t, theme="Clean", section="", vertical=False):
    """Headline: a rounded bar, top-left (landscape) or upper middle (vertical)."""
    if not text:
        return img
    W, H = img.size
    th = THEMES.get(theme, THEMES["Clean"])
    k = ease_out(min(1.0, max(0.0, t - 0.1) / 0.5))
    if k <= 0:
        return img
    s, font, lines, lh, pad, bx, by, bw, bh = _caption_layout(W, H, text, vertical)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    off = (1 - k) * -40 * s
    box = (bx + off, by, bx + off + bw, by + bh)
    _shadowed_box(layer, box, int(22 * s), _rgba(th[0], int(240 * k)), int(80 * k))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle((box[0], box[1], box[0] + 12 * s, box[3]), int(6 * s), fill=_rgba(th[2], int(255 * k)))
    for i, ln in enumerate(lines):
        x = box[0] + pad + 14 * s if not vertical else (box[0] + box[2]) / 2
        d.text((x, box[1] + pad * 0.7 + i * lh + lh / 2), ln, font=font, fill=_rgba(th[1], int(255 * k)),
               anchor="lm" if not vertical else "mm")
    if section and not vertical:
        sf = get_font(int(26 * s), FONT, True)
        d.text((box[0] + 4 * s, box[3] + 16 * s), section.upper(), font=sf, fill=_rgba("#ffffff", int(220 * k)),
               anchor="lt", stroke_width=max(1, int(3 * s)), stroke_fill=_rgba("#1b1f3b", int(160 * k)))
    img = img.convert("RGBA")
    img.alpha_composite(layer)
    return img.convert("RGB")


_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def counting(text, k):
    """'$4.5 billion' at k = 0.5 -> '$2.3 billion'. Years (a bare 1000-2100) don't count up."""
    m = _NUM.search(text or "")
    if not m or k >= 0.999:
        return text
    raw = m.group(0)
    try:
        v = float(raw.replace(",", ""))
    except ValueError:
        return text
    if text.strip() == raw and 1000 <= v <= 2100 and "." not in raw and "," not in raw:
        return text
    dec = len(raw.split(".")[1]) if "." in raw else 0
    x = v * k
    s = f"{x:,.{dec}f}" if "," in raw else f"{x:.{dec}f}"
    return text[:m.start()] + s + text[m.end():]


def draw_big_text(img, big, t, theme="Clean", vertical=False):
    text, sub = big[0], big[1]
    if len(big) > 2 and big[2] == "count":
        text = counting(text, ease_out(min(1.0, max(0.0, t - 0.3) / 1.5)))
    if not text and not sub:
        return img
    W, H = img.size
    th = THEMES.get(theme, THEMES["Clean"])
    s = min(W, H) / 1080
    k = ease_out(min(1.0, max(0.0, t - 0.3) / 0.7))
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    is_title = len(text) > 14
    size = int((150 if not is_title else 96) * s * (1.0 if not vertical else 1.15))
    font = get_font(size, FONT, True)
    max_w = W * (0.55 if not vertical else 0.88)
    while d.textlength(max(wrap(d, text, font, max_w * 2), key=len) if text else "", font=font) > max_w * 1.9 \
            and size > 40:
        size = int(size * 0.9)
        font = get_font(size, FONT, True)
    lines = wrap(d, text, font, max_w)[:4]
    lh = int(size * 1.08)
    cx = W * (0.32 if not vertical and not is_title else 0.5)
    cy = H * (0.46 if not vertical else 0.42)
    total_h = lh * len(lines)
    y0 = cy - total_h / 2 + (1 - k) * 30 * s
    if is_title:
        tw = max(d.textlength(ln, font=font) for ln in lines)
        pad = 50 * s
        sub_h = 90 * s if sub else 0
        box = (cx - tw / 2 - pad, y0 - pad * 0.7, cx + tw / 2 + pad, y0 + total_h + sub_h + pad * 0.6)
        _shadowed_box(layer, box, int(30 * s), _rgba(th[0], int(225 * k)), int(80 * k))
        d = ImageDraw.Draw(layer)
    for i, ln in enumerate(lines):
        d.text((cx, y0 + i * lh + lh / 2), ln, font=font, fill=_rgba(th[1] if theme != "Dark" else "#ffffff",
                                                                     int(255 * k)),
               anchor="mm", stroke_width=max(2, int(size * 0.06)), stroke_fill=_rgba("#ffffff" if theme != "Dark"
                                                                                     else "#14172b", int(230 * k)))
    if sub:
        sf = get_font(int(46 * s), FONT, True)
        sl = wrap(d, sub, sf, max_w)[:3]
        for i, ln in enumerate(sl):
            d.text((cx, y0 + total_h + 30 * s + i * sf.size * 1.2 + sf.size / 2), ln, font=sf,
                   fill=_rgba(th[2], int(255 * k)), anchor="mm", stroke_width=max(1, int(4 * s)),
                   stroke_fill=_rgba("#ffffff", int(200 * k)))
    img = img.convert("RGBA")
    img.alpha_composite(layer)
    return img.convert("RGB")


def draw_words(img, words, t, theme="Bold"):
    """Shorts captions: 1-3 words at a time, big, centred lower third. words: [(start, end, text)]."""
    cur = [w for w in words if w[0] <= t < w[1]]
    if not cur:
        return img
    W, H = img.size
    s = W / 1080
    text = cur[0][2]
    k = ease_out(min(1.0, (t - cur[0][0]) / 0.12))
    size = int(92 * s * (0.85 + 0.15 * k))
    font = get_font(size, FONT, True)
    d = ImageDraw.Draw(img)
    lines = wrap(d, text.upper(), font, W * 0.86)
    lh = int(size * 1.1)
    y0 = H * 0.70 - lh * len(lines) / 2
    for i, ln in enumerate(lines):
        d.text((W / 2, y0 + i * lh + lh / 2), ln, font=font, fill="#ffd60a" if i == 0 else "#ffffff", anchor="mm",
               stroke_width=max(3, int(9 * s)), stroke_fill="#111111")
    return img


def draw_watermark(img, text):
    if not text:
        return img
    W, H = img.size
    s = min(W, H) / 1080
    d = ImageDraw.Draw(img)
    f = get_font(int(26 * s), FONT, True)
    d.text((W - 30 * s, H - 26 * s), text, font=f, fill=(255, 255, 255), anchor="rb",
           stroke_width=max(1, int(3 * s)), stroke_fill=(20, 24, 40))
    return img


def fade(img, k, color=(0, 0, 0)):
    """k=1: fully visible, 0: fully the colour."""
    if k >= 0.999:
        return img
    return Image.blend(Image.new("RGB", img.size, color), img, max(0.0, k))


def draw_credit(img, text):
    if not text:
        return img
    W, H = img.size
    s = min(W, H) / 1080
    d = ImageDraw.Draw(img)
    f = get_font(max(10, int(18 * s)), FONT, False)
    txt = text if len(text) < 90 else text[:87] + "…"
    d.text((W - 24 * s, H - 70 * s), txt, font=f, fill=(255, 255, 255), anchor="rb",
           stroke_width=max(1, int(2 * s)), stroke_fill=(0, 0, 0))
    return img


def draw_pic_caption(img, text, t):
    """What a full-screen picture shows, in a soft bar near the bottom."""
    if not text:
        return img
    W, H = img.size
    s = min(W, H) / 1080
    k = ease_out(min(1.0, max(0.0, t - 0.6) / 0.5))
    if k <= 0:
        return img
    f = get_font(int(30 * s), FONT, False)
    d0 = ImageDraw.Draw(img)
    lines = wrap(d0, " ".join(str(text).split()[:18]), f, W * 0.7)[:2]
    lh = int(f.size * 1.25)
    tw = max(d0.textlength(ln, font=f) for ln in lines)
    bw, bh = tw + 40 * s, lh * len(lines) + 22 * s
    x0, y0 = (W - bw) / 2, H - bh - 110 * s
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).rounded_rectangle((x0, y0, x0 + bw, y0 + bh), int(14 * s), fill=(15, 18, 30, int(170 * k)))
    d = ImageDraw.Draw(layer)
    for i, ln in enumerate(lines):
        d.text((W / 2, y0 + 11 * s + i * lh + lh / 2), ln, font=f, fill=(255, 255, 255, int(255 * k)), anchor="mm")
    img = img.convert("RGBA")
    img.alpha_composite(layer)
    return img.convert("RGB")
