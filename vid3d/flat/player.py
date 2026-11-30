"""A 2D slide over time: the same timing as Stick Explainer (graphics come in as they're mentioned, charts and
diagrams build themselves, figures talk while the narrator speaks and blink), drawn on demand and cached.

frame(t) -> (PIL image, key). The key changes only when the drawing changes (for texture caches).
"""
import math
from collections import OrderedDict

from PIL import Image, ImageFilter

from . import animate
from .slide import render_slide

THEMES_2D = ["Paper", "Whiteboard", "Chalkboard", "Night", "Sunny", "Pastel", "Mint", "Blueprint"]


class FlatPlayer:
    def __init__(self, slide2d, dur, lead=0.0, wav=None, seed=0, W=1920, H=1080, theme="Paper", screen=False,
                 reveal="early"):
        self.slide, self.dur, self.lead = slide2d, float(dur), float(lead)
        self.W, self.H, self.screen = W, H, screen
        # the drawing is always laid out at 1920x1080; it's scaled to the video, a screen or a vertical frame
        self.style = {"theme": theme, "width": 1920, "height": 1080,
                      "show_captions": not screen, "show_section": not screen}
        speech = max(0.5, self.dur - self.lead - 0.3)
        self.reveals = animate.reveal_schedule(slide2d, speech, reveal)
        self.order = [i for _, i in self.reveals]
        talks = wav is not None and animate.talker_index(slide2d) >= 0
        try:
            self.tl = animate.timeline(wav, max(0.1, self.dur - self.lead), talks=talks, seed=seed,
                                       reveals=self.reveals, grow=animate.growable(slide2d))
        except Exception:
            self.tl = animate.timeline(None, max(0.1, self.dur - self.lead), talks=False, seed=seed,
                                       reveals=self.reveals, grow=animate.growable(slide2d))
        self.starts, acc = [], 0.0
        for _, d in self.tl:
            self.starts.append(acc)
            acc += d
        self._cache = OrderedDict()
        self.uid = id(self)

    def state(self, t):
        u = t - self.lead
        if u <= 0:
            return self.tl[0][0]
        lo, hi = 0, len(self.starts) - 1
        while lo < hi:            # last segment starting at or before u
            mid = (lo + hi + 1) // 2
            if self.starts[mid] <= u:
                lo = mid
            else:
                hi = mid - 1
        return self.tl[lo][0]

    def drawing(self, st):
        if st in self._cache:
            self._cache.move_to_end(st)
            return self._cache[st]
        k = st[3]
        gi, gs = st[4], st[5]
        anim = {"talk": st[0], "blink": st[1], "alt": st[2], "hidden": set(self.order[k:])}
        if gi >= 0 and gs < animate.GROW_STEPS:
            anim["grow"] = {self.order[gi]: gs / animate.GROW_STEPS}
        try:
            img = render_slide(self.slide, self.style, anim=anim)
        except Exception:  # an odd slide must never stop a render: show it without animation
            img = render_slide({k: self.slide.get(k) for k in ("caption", "section")}, self.style)
        self._cache[st] = img
        while len(self._cache) > 32:
            self._cache.popitem(last=False)
        return img

    def raw(self, t):
        st = self.state(t)
        return self.drawing(st), f"flat{self.uid}_{hash(st)}"

    def frame(self, t):
        """The finished full-screen 2D frame at time t (W x H): a slow push-in, fitted to vertical videos."""
        img, key = self.raw(t)
        k = 0.5 - 0.5 * math.cos(math.pi * min(1.0, max(0.0, t / max(0.5, self.dur))))
        z = 1.0 + 0.045 * k
        w, h = img.size
        cw, ch = w / z, h / z
        x0, y0 = (w - cw) / 2, (h - ch) * 0.6
        size = (self.W, int(round(self.W * 9 / 16))) if self.W < self.H else (self.W, self.H)
        img = img.resize(size, Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch))
        if self.W < self.H:   # vertical: the 16:9 drawing in the middle, a soft blown-up copy behind it
            bg = img.resize((max(1, self.W // 8), max(1, self.H // 8)), Image.BILINEAR,
                            box=(img.width * 0.2, 0, img.width * 0.8, img.height))
            bg = bg.filter(ImageFilter.GaussianBlur(3)).resize((self.W, self.H), Image.BILINEAR)
            bg = Image.blend(bg, Image.new("RGB", bg.size, (255, 255, 255)), 0.35)
            bg.paste(img, (0, (self.H - img.height) // 2))
            img = bg
        return img, key
