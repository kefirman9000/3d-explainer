"""Storyboard: every slide's 3D scene as a small picture on one sheet, numbered, with problems flagged.
Takes seconds (no voice, no video), so mistakes get fixed before a long render."""
from PIL import Image, ImageDraw

from .fonts import get_font

WORDS_PER_SEC = 2.5


def problems(slides, i):
    sl = slides[i]
    out = []
    words = len((sl.get("narration") or "").split())
    if not words:
        out.append("no narration")
    elif words / WORDS_PER_SEC > 40:
        out.append(f"on screen ~{round(words / WORDS_PER_SEC)} s")
    sc = sl.get("scene") or {}
    if sc.get("type", "world") == "world" and not sc.get("objects"):
        out.append("empty scene")
    if len(sl.get("caption") or "") > 60:
        out.append("long headline")
    if i > 0 and (slides[i - 1].get("scene") or {}) == sc and sc:
        out.append("same scene as before")
    return out


def make(project, theme="Clean", cols=4, thumb_w=400, progress=None, cancel=None, vertical=False):
    """(sheet image, [(slide index, box)], number of flagged slides)."""
    from .frames import preview
    slides = project.get("slides") or []
    tw = thumb_w if not vertical else thumb_w * 9 // 16
    th = thumb_w * 9 // 16 if not vertical else thumb_w
    pad, info_h = 16, 56
    rows = max(1, (len(slides) + cols - 1) // cols)
    W = pad + cols * (tw + pad)
    H = pad + rows * (th + info_h + pad)
    sheet = Image.new("RGB", (W, H), "#e9ebf1")
    d = ImageDraw.Draw(sheet)
    fnum = get_font(20, "Clean (Segoe UI)", True)
    fsm = get_font(15, "Clean (Segoe UI)", False)
    fwarn = get_font(14, "Clean (Segoe UI)", True)
    boxes, flagged, t = [], 0, 0.0
    for i, sl in enumerate(slides):
        if cancel and cancel():
            break
        r, c = divmod(i, cols)
        x0, y0 = pad + c * (tw + pad), pad + r * (th + info_h + pad)
        try:
            img = preview(sl.get("scene") or {}, sl, tw, th, theme=theme, seed=i)
        except Exception as e:
            img = Image.new("RGB", (tw, th), "#fde2e2")
            ImageDraw.Draw(img).text((10, 10), f"Can't draw: {str(e)[:50]}", font=fsm, fill="#9b1c1c")
        sheet.paste(img, (x0, y0))
        warn = problems(slides, i)
        flagged += bool(warn)
        d.rectangle([x0, y0 + th, x0 + tw, y0 + th + info_h], fill="#ffffff")
        if warn:
            d.rectangle([x0 - 3, y0 - 3, x0 + tw + 3, y0 + th + info_h + 3], outline="#e85d04", width=3)
        d.rounded_rectangle([x0 + 8, y0 + th - 38, x0 + 60, y0 + th - 8], radius=12, fill="#1e2235")
        d.text((x0 + 34, y0 + th - 23), str(i + 1), font=fnum, fill="#ffffff", anchor="mm")
        secs = len((sl.get("narration") or "").split()) / WORDS_PER_SEC
        kind = (sl.get("scene") or {}).get("type", "world")
        d.text((x0 + 10, y0 + th + 15), f"{int(t // 60)}:{int(t % 60):02d}  ·  {kind}  ·  "
                                        f"{(sl.get('section') or '')[:28]}", font=fsm, fill="#6b7285", anchor="lm")
        t += secs
        if warn:
            d.text((x0 + 10, y0 + th + 38), "⚠ " + " · ".join(warn), font=fwarn, fill="#c2410c", anchor="lm")
        else:
            nar = (sl.get("narration") or "").replace("\n", " ")
            while d.textlength(nar, font=fsm) > tw - 20 and len(nar) > 8:
                nar = nar[: int(len(nar) * 0.9)].rstrip() + "…"
            d.text((x0 + 10, y0 + th + 38), nar, font=fsm, fill="#1f2430", anchor="lm")
        boxes.append((i, (x0, y0, x0 + tw, y0 + th + info_h)))
        if progress:
            progress((i + 1) / max(1, len(slides)))
    return sheet, boxes, flagged
