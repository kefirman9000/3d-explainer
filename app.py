"""3D Explainer — informational videos and Shorts with moving 3D scenes, made on your PC.

Topic / Wikipedia link / pasted article / your own script -> Ollama writes the script and plans every 3D scene ->
natural narration -> animated 3D video (MP4) + subtitles + chapters + thumbnail + Shorts.
Same window layout and look as Stick Explainer (light and dark mode).
"""
import copy
import json
import multiprocessing
import os
import queue
import subprocess
import sys
import tempfile
import threading
import traceback
import webbrowser
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

APP_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, APP_DIR)

from vid3d import theme  # noqa: E402

REPO = "kefirman9000/3d-explainer"
SETTINGS_FILE = os.path.join(APP_DIR, "settings.json")
PROJECTS = os.path.join(APP_DIR, "projects")
OUTPUT = os.path.join(APP_DIR, "output")
SAMPLE = os.path.join(APP_DIR, "examples", "sample_project.json")
MUSIC_DIR = os.path.join(APP_DIR, "music")
AUDIO_EXT = (".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac", ".opus")
PIC_FITS = {"fit": "Whole picture, soft blurred edges", "black": "Whole picture, black edges",
            "fill": "Fill the screen (edges cut off)"}
PIC_RULES = {"safe": "Safe for monetized videos (recommended)",
             "relaxed": "Relaxed: also non-commercial / no-derivative licenses, no ad-friendly limits"}
PIC_STYLES = {"mixed": "Mostly full screen, now and then on an easel", "full": "Full screen only (slow zoom)",
              "framed": "On an easel in the 3D scene"}
TONES = ["friendly, clear, a little funny", "calm and documentary", "energetic YouTuber", "serious and factual",
         "storytelling, dramatic", "simple, for kids"]
AUTO_LENGTH = "Auto (natural length)"
LENGTHS = ["Short (under 60 s)", AUTO_LENGTH, "3 minutes", "5 minutes", "8 minutes", "10 minutes", "15 minutes", "20 minutes",
           "30 minutes"]
FORMATS = ["Long video + Shorts", "Long video only", "Short only"]
SCENE_HELP = ("type: world (env + objects), globe, bar_chart, pie_chart, timeline, layers, pyramid, process, crowd, "
              "solar_system, molecule, compare, big_number, title.\n"
              "objects: model, where, action, label, to, effect, size, color, count.\n"
              "actions: walk_to / point_at / talk need \"to\". Things appear when the narration names them.\n"
              "All names are in the 3D kit list (Look tab › 3D kit).")


def load_settings():
    from vid3d.pipeline import DEFAULTS
    s = dict(DEFAULTS)
    s.update({"dark_mode": False, "easy_voice": "Heart — woman, American", "format_choice": FORMATS[0],
              "length_choice": "Auto (natural length)", "last_project": "", "check_updates_on_start": True})
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as f:
            s.update(json.load(f))
    except Exception:
        pass
    return s


def open_path(p):
    if sys.platform == "win32":
        os.startfile(p)  # noqa
    elif sys.platform == "darwin":
        subprocess.Popen(["open", p])
    else:
        subprocess.Popen(["xdg-open", p])


def play_wav(path):
    if sys.platform == "win32":
        import winsound
        winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
    else:
        open_path(path)


def stop_sound():
    if sys.platform == "win32":
        import winsound
        winsound.PlaySound(None, winsound.SND_PURGE)


class Cancelled(Exception):
    pass


class App(tk.Tk):
    EASY_VOICES = {
        "Heart — woman, American": "kokoro:af_heart", "Michael — man, American": "kokoro:am_michael",
        "Emma — woman, British": "kokoro:bf_emma", "George — man, British": "kokoro:bm_george",
        "Bella — woman, American": "kokoro:af_bella", "Fenrir — man, American": "kokoro:am_fenrir",
        "Nicole — woman, American (soft)": "kokoro:af_nicole", "Puck — man, American (playful)": "kokoro:am_puck",
        "Lily — woman, British": "kokoro:bf_lily", "Fable — man, British (storyteller)": "kokoro:bm_fable",
        "Aoede — woman, American": "kokoro:af_aoede", "Adam — man, American (deep)": "kokoro:am_adam",
        "Santa — man, American (jolly)": "kokoro:am_santa", "Onyx — man, American (rich)": "kokoro:am_onyx",
        "Nova — woman, American (bright)": "kokoro:af_nova", "Sarah — woman, American (warm)": "kokoro:af_sarah",
    }
    VOICE_FILTERS = ["Best picks", "Women", "Men", "English (US)", "English (UK)", "Other languages",
                     "Fun & characters", "Premium & cloned", "All"]
    FUN_VOICES = {"am_santa", "em_santa", "pm_santa", "am_puck", "bm_fable", "af_nova", "am_echo", "af_jessica"}
    VOICE_TAB = "(the voice chosen in the Voice tab)"
    SIGNATURE = "★ My signature voice"

    def __init__(self):
        theme.enable_dpi_awareness()
        super().__init__()
        from vid3d import net
        net.use_system_certificates()
        self.title("3D Explainer")
        k = theme.ui_scale(self)
        try:
            sw, sh = int(self.winfo_screenwidth()), int(self.winfo_screenheight())
        except Exception:
            sw, sh = 1920, 1080
        w, h = min(int(1280 * k), sw - 40), min(int(860 * k), sh - 80)
        self.geometry(f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 3)}")
        self.minsize(min(int(1050 * k), sw - 40), min(int(680 * k), sh - 80))
        self.s = load_settings()
        self.project = None
        self.project_path = None
        self.sel = None
        self.q = queue.Queue()
        self.busy = False
        self.cancel_flag = threading.Event()
        self.last_result = None
        self._preview_img = None
        theme.set_dark(bool(self.s.get("dark_mode")))
        theme.apply(self)
        from vid3d import services
        self.ollama_svc = services.OllamaService(self.s.get("ollama_url", "http://localhost:11434"))
        self.comfy_svc = services.ComfyService(self.s.get("comfy_url", "http://127.0.0.1:8188"),
                                               self.s.get("comfy_dir", ""))
        self._build_vars()
        self._build_toolbar()
        self._build_services_bar()
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=14, pady=(4, 0))
        self._build_easy_tab()
        self._build_script_tab()
        self._build_scenes_tab()
        self._build_voice_tab()
        self._build_look_tab()
        self._build_render_tab()
        self._build_batch_tab()
        self.status = tk.StringVar(value="Ready")
        bar = ttk.Frame(self, style="Strip.TFrame", padding=(14, 6))
        bar.pack(fill="x", side="bottom", before=self.nb)
        self.pbar = ttk.Progressbar(bar, length=260, mode="determinate", maximum=1000)
        self.pbar.pack(side="right", pady=2)
        ttk.Label(bar, textvariable=self.status, style="StripMuted.TLabel").pack(side="left")
        self._enable_drop()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(100, self._poll)
        lp = self.s.get("last_project")
        if lp and os.path.isfile(lp):
            try:
                self.load_project(lp)
            except Exception:
                pass
        if self.s.get("check_updates_on_start"):
            self.after(1500, lambda: self.check_updates(quiet=True))
        self._status_loop()

    # ------------------------------------------------------------------ shared variables
    def _build_vars(self):
        s = self.s
        sv, bv, dv = tk.StringVar, tk.BooleanVar, tk.DoubleVar
        self.v = {}

        def var(key, kind=sv):
            val = s.get(key)
            self.v[key] = kind(value=val if val is not None else ("" if kind is sv else 0))
            return self.v[key]
        for key in ("ollama_url", "ollama_model", "audience", "tone", "language", "resolution", "quality", "theme",
                    "encoder", "renderer", "transitions", "watermark", "comfy_mode", "comfy_url", "comfy_workflow",
                    "studiolab_path", "si_api_key", "polypizza_key", "comfy_dir", "pexels_key", "pixabay_key"):
            var(key)
        for key in ("fps", "workers", "shorts_count", "short_seconds"):
            self.v[key] = sv(value=str(s.get(key, "")))
        for key in ("burn_subtitles", "make_thumbnail", "make_shorts", "camera_cuts", "wiki_images",
                    "credits_on_screen", "photo_people", "photo_allow_sa", "src_nasa", "src_openverse", "src_met",
                    "src_pexels", "src_pixabay", "src_loc", "src_wikidata", "src_artic", "src_cleveland",
                    "src_smithsonian", "models_online", "models_allow_ccby", "review_pictures", "photo_captions", "smart_reading", "smart_pacing",
                    "emphasis", "check_updates_on_start", "duck_music", "depth_of_field", "variety", "motion_blur",
                    "review_scenes", "talk_sync", "mood_lighting", "kinetic_3d", "clean_up"):
            var(key, bv)
        self.v["music_volume"] = dv(value=float(s.get("music_volume", 0.1)))
        self.v["tts_speed"] = dv(value=float(s.get("tts_speed", 1.0)))
        self.v["sfx"] = sv(value=s.get("sfx", "subtle"))
        self.pics = sv(value={"off": "Off", "some": "Some", "lots": "Lots"}.get(s.get("pictures"), "Some"))
        from vid3d.flat.convert import STYLES
        self.scene_style = sv(value=STYLES.get(s.get("scene_style", "3d"), STYLES["3d"]))
        self.photo_secs = sv(value=f"{int(s.get('photo_secs', 6))} seconds")
        self.flat_theme = sv(value=s.get("flat_theme", "Paper"))
        self.pic_style = sv(value=PIC_STYLES.get(s.get("picture_style"), PIC_STYLES["mixed"]))
        self.pic_rules = sv(value=PIC_RULES.get(s.get("photo_rules"), PIC_RULES["safe"]))
        self.pic_fit = sv(value=PIC_FITS.get(s.get("picture_fit"), PIC_FITS["fit"]))
        self.fmt = sv(value=s.get("format_choice", FORMATS[0]))
        self.length = sv(value=s.get("length_choice", "8 minutes"))
        self.extra = sv(value="")
        self.src_mode = sv(value="auto")

    def _px(self, n):
        return int(n * theme.ui_scale(self))

    def _scaled(self, w, h):
        k = theme.ui_scale(self)
        try:
            return f"{min(int(w * k), self.winfo_screenwidth() - 40)}x{min(int(h * k), self.winfo_screenheight() - 80)}"
        except Exception:
            return f"{w}x{h}"

    # ------------------------------------------------------------------ header + services strip
    def _build_toolbar(self):
        tb = ttk.Frame(self, style="Header.TFrame", padding=(14, 8))
        tb.pack(fill="x")
        ttk.Label(tb, text="🧊  3D Explainer", style="Brand.TLabel").pack(side="left", padx=(0, 18))
        for txt, cmd in (("New", self.new_project), ("Open…", self.open_project), ("Save", self.save_project),
                         ("Load sample", self.load_sample)):
            ttk.Button(tb, text=txt, style="Header.TButton", command=cmd).pack(side="left", padx=1)
        self.title_var = tk.StringVar(value="(no project)")
        ttk.Label(tb, textvariable=self.title_var, style="HeaderMuted.TLabel").pack(side="left", padx=10)
        ttk.Button(tb, text="⟳ Update", style="Header.TButton", command=self.check_updates).pack(side="right")
        ttk.Button(tb, text="📦 3D packs", style="Header.TButton", command=self.model_sites).pack(side="right", padx=4)
        ttk.Button(tb, text="🗂 Storyboard", style="Header.TButton", command=self.open_storyboard).pack(
            side="right", padx=4)
        ttk.Button(tb, text="📝 YouTube text", style="Header.TButton", command=self.open_desc).pack(side="right",
                                                                                                padx=4)
        ttk.Button(tb, text="☀ Light" if theme.DARK else "🌙 Dark", style="Header.TButton",
                   command=self.toggle_dark).pack(side="right", padx=4)
        ttk.Button(tb, text="🩺 Check my setup", style="Header.TButton", command=self.check_setup).pack(
            side="right", padx=4)
        try:
            from vid3d import updater
            ver = updater.local_version().get("release") or updater.local_version().get("commit", "")[:7]
        except Exception:
            ver = ""
        ttk.Label(tb, text=f"{ver or 'dev'}", style="HeaderMuted.TLabel").pack(side="right", padx=10)

    def _build_services_bar(self):
        sb = ttk.Frame(self, style="Strip.TFrame", padding=(14, 6))
        sb.pack(fill="x")
        ttk.Separator(self).pack(fill="x")
        self._ollama_up = self._comfy_up = False

        def svc(label, dot_w, toggle, free):
            ttk.Label(sb, text=label, style="StripH.TLabel").pack(side="left")
            dot = ttk.Label(sb, text="…", width=dot_w, style="Strip.TLabel")
            dot.pack(side="left", padx=(6, 4))
            btn = ttk.Button(sb, text="▶ Start", style="Small.TButton", width=7, command=toggle)
            btn.pack(side="left")
            ttk.Button(sb, text="Free GPU", style="Small.TButton", width=0, command=free).pack(side="left", padx=(4, 0))
            ttk.Separator(sb, orient="vertical", style="Strip.TSeparator").pack(side="left", fill="y", padx=16)
            return dot, btn
        self.ollama_dot, self.ollama_btn = svc(
            "Ollama  (AI writer)", 22,
            lambda: self.run_side(lambda: (self.ollama_svc.stop if self._ollama_up else self.ollama_svc.start)(
                self.log)),
            lambda: self.run_side(lambda: self.ollama_svc.free_vram(self.log)))
        self.comfy_dot, self.comfy_btn = svc(
            "ComfyUI", 11,
            lambda: self.run_side(lambda: self.comfy_svc.stop(self.log)) if self._comfy_up else self.start_comfy(),
            lambda: self.run_side(lambda: self.comfy_svc.free_vram(self.log)))
        ttk.Label(sb, text="3D", style="StripH.TLabel").pack(side="left")
        self.gpu_dot = ttk.Label(sb, text="… checking", style="Strip.TLabel", width=24)
        self.gpu_dot.pack(side="left", padx=(6, 4))
        ttk.Button(sb, text="🔇 Stop sound", style="Small.TButton", width=0, command=stop_sound).pack(side="left")
        ttk.Button(sb, text="⏹ Stop current job", style="Danger.TButton", width=0, command=self.stop).pack(side="right")
        self.after(1200, self._check_gpu)

    def _check_gpu(self):
        def work():
            from vid3d import engine
            from vid3d.frames import preview
            engine.set_backend(self.s.get("renderer", "auto"))
            engine.BACKEND["failed"] = ""
            try:
                preview({"env": "studio", "objects": [{"model": "cube"}]}, None, 160, 90)
            except Exception:
                pass
            return dict(engine.BACKEND)

        def show(b):
            gpu = b.get("last") == "gpu"
            name = (b.get("info") or "").split(" (")[0][:22]
            self.gpu_dot.configure(text=("● GPU " + name) if gpu else "● CPU (no GPU)",
                                   foreground=theme.OK if gpu else theme.MUTED)
        self.run_side(work, show)

    def _status_loop(self):
        def check():
            o = self.ollama_svc.running()
            c = self.comfy_svc.running()
            return o, c, self.ollama_svc.loaded_models() if o else []

        def show(r):
            o, c, loaded = r
            self._ollama_up, self._comfy_up = o, c
            self.ollama_dot.configure(text="● running" + (f" · {loaded[0]}" if loaded else "") if o
                                      else "○ stopped", foreground=theme.OK if o else theme.OFF)
            self.comfy_dot.configure(text="● running" if c else "○ stopped", foreground=theme.OK if c else theme.OFF)
            self.ollama_btn.configure(text="■ Stop" if o else "▶ Start")
            self.comfy_btn.configure(text="■ Stop" if c else "▶ Start")
            self.after(4000, self._status_loop)
        self.run_side(check, show)

    def start_comfy(self):
        folder = self.v["comfy_dir"].get().strip()
        if not folder:
            folder = filedialog.askdirectory(title="Where is ComfyUI? (the folder with run_nvidia_gpu.bat or main.py)")
            if not folder:
                return
            self.v["comfy_dir"].set(folder)
        self.comfy_svc.folder = folder
        self.run_side(lambda: self.comfy_svc.start(self.log))

    # ------------------------------------------------------------------ ★ Easy
    def _build_easy_tab(self):
        f = ttk.Frame(self.nb, padding=(28, 22))
        self.nb.add(f, text="★  Easy")
        self.tab_easy = f
        ttk.Label(f, text="What should the video be about?", style="Title.TLabel").pack(anchor="w")
        ttk.Label(f, text="Type a topic  ·  or paste a Wikipedia link  ·  or paste a whole article  ·  or your own "
                          "script. The app figures out which one it is.", style="Sub.TLabel").pack(anchor="w",
                                                                                                pady=(2, 10))
        self.easy_text = tk.Text(f, height=6, wrap="word", font=(theme.FAMILY, 12), undo=True, padx=12, pady=10)
        self.easy_text.pack(fill="x")
        ir = ttk.Frame(f)
        ir.pack(fill="x", pady=6)
        ttk.Button(ir, text="🎲  Give me an idea", command=self.easy_idea).pack(side="left")
        ttk.Button(ir, text="💡 Suggest topics", command=self.suggest).pack(side="left", padx=(6, 0))
        ttk.Button(ir, text="Clear", command=lambda: (self.easy_text.delete("1.0", "end"), self._easy_detect())).pack(
            side="left", padx=6)
        self.own_script = tk.BooleanVar(value=False)
        ttk.Checkbutton(ir, text="Read my text as the script", variable=self.own_script,
                        command=self._easy_detect).pack(side="left", padx=(12, 0))
        self.easy_kind = tk.StringVar(value="")
        ttk.Label(ir, textvariable=self.easy_kind, foreground=theme.OK).pack(side="left", padx=12)
        self.easy_text.bind("<KeyRelease>", lambda e: self._easy_detect())
        self.easy_text.bind("<<Paste>>", lambda e: self.after(50, self._easy_detect))

        big = (theme.FAMILY, 11)
        from vid3d.flat.convert import STYLES
        from vid3d.flat.player import THEMES_2D
        grid = ttk.Frame(f)
        grid.pack(fill="x", pady=(12, 4))
        for c in range(3):
            grid.columnconfigure(c, weight=1, uniform="cards")

        def card(col, title):
            outer = ttk.Frame(grid, style="Card.TFrame", padding=(14, 10, 14, 12))
            outer.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 6, 0 if col == 2 else 6))
            ttk.Label(outer, text=title.upper(), style="CardHead.TLabel").grid(row=0, column=0, columnspan=3,
                                                                              sticky="w", pady=(0, 6))
            outer.columnconfigure(1, weight=1)
            return outer

        def row(c, r, label, widget, extra=None):
            ttk.Label(c, text=label, style="Card.TLabel").grid(row=r, column=0, sticky="w", padx=(0, 10), pady=3)
            widget.grid(row=r, column=1, sticky="ew", pady=3)
            if extra is not None:
                extra.grid(row=r, column=2, sticky="w", padx=(6, 0), pady=3)

        # ---- the video
        cv = card(0, "Video")
        row(cv, 1, "What to make", ttk.Combobox(cv, textvariable=self.fmt, state="readonly", values=FORMATS,
                                               width=22))
        row(cv, 2, "How long", ttk.Combobox(cv, textvariable=self.length, state="readonly", values=LENGTHS,
                                           width=22))
        row(cv, 3, "Language", ttk.Combobox(cv, textvariable=self.v["language"], state="readonly", width=22,
                                           values=["English", "Spanish", "French", "German", "Italian",
                                                   "Portuguese", "Hindi", "Dutch", "Polish", "Russian", "Turkish",
                                                   "Chinese"]))
        self.langs_label = tk.StringVar(value=self._langs_text())
        row(cv, 4, "Also in", ttk.Button(cv, text="🌍 Other languages…", style="Card.TButton",
                                        command=self.pick_languages))
        ttk.Label(cv, textvariable=self.langs_label, style="CardMuted.TLabel", wraplength=self._px(360),
                  justify="left").grid(row=5, column=0, columnspan=3, sticky="w", pady=(2, 0))

        # ---- voice and music
        cm = card(1, "Voice & music")
        self.easy_voice = tk.StringVar(value=self.s.get("easy_voice") or next(iter(self.EASY_VOICES)))
        self.easy_vfilter = tk.StringVar(value=self.s.get("easy_voice_filter", "Best picks"))
        self.easy_voice_box = ttk.Combobox(cm, textvariable=self.easy_voice, state="readonly", width=24, height=24,
                                           values=self._easy_voice_names(),
                                           postcommand=lambda: self.easy_voice_box.configure(
                                               values=self._easy_voice_names()))
        row(cm, 1, "Voice", self.easy_voice_box, ttk.Button(cm, text="▶", width=3, style="Card.TButton", command=lambda: self._speak(
            "Hi! This is how I'll sound in your 3D video.", self._easy_voice_id())))
        vfl = ttk.Combobox(cm, textvariable=self.easy_vfilter, values=self.VOICE_FILTERS, state="readonly",
                           width=24)
        row(cm, 2, "Show", vfl)

        def vfilter_changed(e=None):
            names = self._easy_voice_names()
            self.easy_voice_box.configure(values=names)
            if self.easy_voice.get() not in names and names:
                self.easy_voice.set(names[0])
            self.log(f"Voice list: {len(names) - 1} voice(s) — {self.easy_vfilter.get()}")
        vfl.bind("<<ComboboxSelected>>", vfilter_changed)
        self.fmt.trace_add("write", lambda *a: self._fmt_changed())
        self.music_choices = self._music_choices()
        cur = self.s.get("music") or "none"
        self.music_label = tk.StringVar(value=next((l for l, v in self.music_choices.items() if v == cur), cur))
        self._music_boxes = [ttk.Combobox(cm, textvariable=self.music_label, values=list(self.music_choices),
                                          width=24, height=24)]
        row(cm, 3, "Music", self._music_boxes[-1])
        mb = ttk.Frame(cm, style="Card.TFrame", borderwidth=0)
        ttk.Button(mb, text="🎵 My own song…", style="Card.TButton", command=self.pick_music).pack(side="left")
        ttk.Button(mb, text="🎹 More genres…", style="Card.TButton", command=self.pick_genre).pack(side="left",
                                                                                                  padx=6)
        mb.grid(row=4, column=1, columnspan=2, sticky="w", pady=3)
        ttk.Label(cm, text="Tip: drop a song file anywhere on the window", style="CardMuted.TLabel").grid(
            row=5, column=0, columnspan=3, sticky="w", pady=(2, 0))

        # ---- scenes and pictures
        cp = card(2, "Scenes & pictures")
        row(cp, 1, "Scenes", ttk.Combobox(cp, textvariable=self.scene_style, state="readonly", width=24,
                                         values=list(STYLES.values())))
        row(cp, 2, "2D look", ttk.Combobox(cp, textvariable=self.flat_theme, state="readonly", width=24,
                                          values=THEMES_2D))
        look_lbl, look_box = cp.grid_slaves(row=2, column=0)[0], cp.grid_slaves(row=2, column=1)[0]
        row(cp, 2, "Each photo", ttk.Combobox(cp, textvariable=self.photo_secs, state="readonly", width=24,
                                             values=[f"{n} seconds" for n in (3, 4, 5, 6, 8, 10, 12, 15, 20)]))
        secs_lbl = [w for w in cp.grid_slaves(row=2, column=0) if w is not look_lbl][0]
        secs_box = [w for w in cp.grid_slaves(row=2, column=1) if w is not look_box][0]


        def style_changed(*a):
            photos = self.scene_style.get() == STYLES["photos"]
            for w in (look_lbl, look_box):
                w.grid_remove() if photos else w.grid()
            for w in (secs_lbl, secs_box):
                w.grid() if photos else w.grid_remove()
        self.scene_style.trace_add("write", style_changed)
        style_changed()
        pr = ttk.Frame(cp, style="Card.TFrame", borderwidth=0)
        ttk.Combobox(pr, textvariable=self.pics, state="readonly", width=6, values=["Off", "Some", "Lots"]).pack(
            side="left")
        ttk.Combobox(pr, textvariable=self.pic_fit, state="readonly", width=16,
                     values=list(PIC_FITS.values())).pack(side="left", padx=(6, 0), fill="x", expand=True)
        row(cp, 3, "Pictures", pr)
        row(cp, 4, "Shown", ttk.Combobox(cp, textvariable=self.pic_style, state="readonly", width=24,
                                        values=list(PIC_STYLES.values())))
        ap = ttk.Frame(cp, style="Card.TFrame", borderwidth=0)
        ttk.Checkbutton(ap, text="Approve pictures", style="Card.TCheckbutton",
                        variable=self.v["review_pictures"]).pack(side="left")
        ttk.Checkbutton(ap, text="Approve scenes", style="Card.TCheckbutton",
                        variable=self.v["review_scenes"]).pack(side="left", padx=(12, 0))
        ap.grid(row=5, column=0, columnspan=3, sticky="w", pady=(4, 0))
        self._build_easy_more(f)

        b = ttk.Frame(f)
        b.pack(fill="x", pady=10)
        ttk.Button(b, text="🎬  Make my video", style="Huge.TButton", command=self.make_all).pack(side="left")
        ttk.Button(b, text="⚡ Quick 2D draft", command=self.quick_draft).pack(side="left", padx=(12, 0))
        ttk.Button(b, text="＋ Add to queue", command=self.easy_queue).pack(side="left", padx=(12, 0))
        ttk.Button(b, text="Stop", style="Danger.TButton", command=self.stop).pack(side="left", padx=12)
        ttk.Button(b, text="📂  Open my video", command=self.open_video).pack(side="left", padx=(10, 0))
        ttk.Button(b, text="📝  YouTube description", command=self.open_desc).pack(side="left", padx=(10, 0))
        self.easy_step = tk.StringVar(value="")
        ttk.Label(f, textvariable=self.easy_step, font=(theme.FAMILY, 12)).pack(anchor="w", pady=(4, 4))
        self.easy_bar = ttk.Progressbar(f, mode="determinate", maximum=1000)
        self.easy_bar.pack(fill="x")
        ttk.Label(f, text="That's it. The other tabs are optional: edit scenes, more voices, the look and render "
                          "settings.\nThe first video takes longer: the AI writer and the voice download once.",
                  style="Sub.TLabel").pack(anchor="w", pady=(16, 0))
        self._fmt_changed()

    def _build_easy_more(self, f):
        holder = ttk.Frame(f)
        holder.pack(fill="x")
        more = ttk.Frame(f, padding=(0, 4, 0, 4))
        btn = ttk.Button(holder, text="More options ▾", style="Small.TButton")
        btn.pack(anchor="w", pady=(2, 2))
        state = {"open": False}

        def toggle():
            state["open"] = not state["open"]
            if state["open"]:
                more.pack(fill="x", after=holder)
            else:
                more.pack_forget()
            btn.configure(text="Fewer options ▴" if state["open"] else "More options ▾")
            self.s["easy_more_open"] = state["open"]
        btn.configure(command=toggle)
        g = ttk.Frame(more)
        g.pack(fill="x")

        def lab(text, row, col):
            ttk.Label(g, text=text).grid(row=row, column=col, sticky="w", padx=(0 if col == 0 else 24, 8), pady=3)
        lab("Audience", 0, 0)
        ttk.Combobox(g, textvariable=self.v["audience"], width=22, values=[
            "curious adults", "complete beginners", "teenagers", "kids (8-12)", "students", "experts",
            "busy professionals"]).grid(row=0, column=1, sticky="w")
        lab("Tone", 0, 2)
        ttk.Combobox(g, textvariable=self.v["tone"], values=TONES, width=30).grid(row=0, column=3, sticky="w")
        from vid3d.overlay import THEMES
        lab("Look", 1, 0)
        ttk.Combobox(g, textvariable=self.v["theme"], values=list(THEMES), state="readonly", width=22).grid(
            row=1, column=1, sticky="w")
        lab("Between scenes", 2, 0)
        ttk.Combobox(g, textvariable=self.v["transitions"], values=["whip", "fade", "cut"], state="readonly",
                     width=22).grid(row=2, column=1, sticky="w")
        lab("Extra instructions", 2, 2)
        ttk.Entry(g, textvariable=self.extra, width=32).grid(row=2, column=3, sticky="w")
        chk = ttk.Frame(g)
        chk.grid(row=3, column=0, columnspan=4, sticky="w", pady=(4, 0))
        ttk.Checkbutton(chk, text="Camera cuts on long lines", variable=self.v["camera_cuts"]).pack(side="left")
        ttk.Checkbutton(chk, text="Captions on the video", variable=self.v["burn_subtitles"]).pack(side="left",
                                                                                                padx=(16, 0))
        ttk.Checkbutton(chk, text="Thumbnail", variable=self.v["make_thumbnail"]).pack(side="left", padx=(16, 0))
        ttk.Checkbutton(chk, text="Pictures from the Wikipedia article", variable=self.v["wiki_images"]).pack(
            side="left", padx=(16, 0))
        ttk.Label(chk, text="   ·  everything else is on the other tabs", foreground=theme.MUTED).pack(side="left")
        if self.s.get("easy_more_open"):
            toggle()

    def _fmt_changed(self):
        if self.fmt.get() == "Short only" and not self.length.get().startswith("Short"):
            self.length.set(LENGTHS[0])
        elif self.fmt.get() != "Short only" and self.length.get().startswith("Short"):
            self.length.set(AUTO_LENGTH)

    def _music_choices(self):
        from vid3d import studiolab, sfx
        ch = {"No music": "none"}
        songs = [os.path.join(MUSIC_DIR, f) for f in sorted(os.listdir(MUSIC_DIR), key=str.lower)
                 if f.lower().endswith(AUDIO_EXT)] if os.path.isdir(MUSIC_DIR) else []
        cur = self.s.get("music") or ""
        if os.path.isfile(cur) and os.path.abspath(cur) not in map(os.path.abspath, songs):
            songs.insert(0, cur)
        for p in songs:
            ch[self._song_label(p)] = p
        ch["🎹 Studio Lab · Auto (fits the topic)"] = "studiolab:auto"
        if cur.startswith("studiolab:style:"):          # a genre you picked from the full list
            ch[self._genre_label(cur)] = cur
        ch.update({f"🎹 Studio Lab · {v[0]}": "studiolab:" + k for k, v in studiolab.PRESETS.items()})
        ch.update({label: "builtin:" + k for k, label in sfx.MUSIC_TRACKS.items()})
        return ch

    def _genre_label(self, value):
        from vid3d import studiolab
        parts = value.split(":")
        gid, mood = parts[2], (parts[3] if len(parts) > 3 else "chill")
        name = next((lab for _, lab, i in studiolab.all_genres(studiolab.find(self.s.get("studiolab_path", "")))
                     if i == gid), gid.replace("_", " "))
        return f"🎹 Studio Lab · {name} ({mood})"

    def pick_genre(self):
        """Any of Studio Lab's genres (hundreds), searchable, with a mood."""
        from vid3d import studiolab
        folder = studiolab.find(self.s.get("studiolab_path", "") or self.v["studiolab_path"].get())
        genres = studiolab.all_genres(folder)
        win = tk.Toplevel(self)
        win.title("Studio Lab genres")
        win.geometry(self._scaled(620, 640))
        top = ttk.Frame(win, padding=(12, 10))
        top.pack(fill="x")
        ttk.Label(top, text=f"{len(genres)} genres" + ("" if folder else " (Studio Lab not found: presets only — set "
                                                                       "its folder in the Look tab)"),
                  style="H.TLabel").pack(anchor="w")
        sr = ttk.Frame(top)
        sr.pack(fill="x", pady=(6, 0))
        ttk.Label(sr, text="Search").pack(side="left")
        q = tk.StringVar()
        ent = ttk.Entry(sr, textvariable=q, width=26)
        ent.pack(side="left", padx=6)
        cats = ["All"] + sorted({c for c, _, _ in genres})
        cat = tk.StringVar(value="All")
        ttk.Combobox(sr, textvariable=cat, values=cats, state="readonly", width=12).pack(side="left")
        ttk.Label(sr, text="Mood").pack(side="left", padx=(12, 4))
        mood = tk.StringVar(value="chill")
        ttk.Combobox(sr, textvariable=mood, values=studiolab.MOODS, state="readonly", width=11).pack(side="left")
        lb = tk.Listbox(win, activestyle="none", font=(theme.FAMILY, 10), height=24)
        lb.pack(fill="both", expand=True, padx=12, pady=6)
        shown = []

        def fill(*a):
            lb.delete(0, "end")
            shown.clear()
            words = q.get().lower().split()
            for c, lab, gid in genres:
                if cat.get() != "All" and c != cat.get():
                    continue
                if all(w in f"{lab} {gid} {c}".lower() for w in words):
                    shown.append((lab, gid))
                    lb.insert("end", f"{lab}   ·  {c}")
        q.trace_add("write", fill)
        cat.trace_add("write", fill)
        fill()

        def ok(*a):
            sel = lb.curselection()
            if not sel:
                return
            lab, gid = shown[sel[0]]
            value = f"studiolab:style:{gid}:{mood.get()}"
            label = f"🎹 Studio Lab · {lab} ({mood.get()})"
            self.music_choices = {**self.music_choices, label: value}
            for box in getattr(self, "_music_boxes", []):
                box.configure(values=list(self.music_choices))
            self.music_label.set(label)
            self.log(f"Music: Studio Lab will make an original {lab} track ({mood.get()}) for each video")
            win.destroy()
        lb.bind("<Double-Button-1>", ok)
        bar = ttk.Frame(win, padding=(12, 0, 12, 12))
        bar.pack(fill="x")
        ttk.Button(bar, text="✓ Use this genre", style="Accent.TButton", command=ok).pack(side="right")
        ttk.Label(bar, text="Double-click a genre, or pick one and press Use. The lead melody is kept quiet so it "
                            "doesn't fight the voice.", foreground=theme.MUTED, wraplength=self._px(400),
                  justify="left").pack(side="left")
        ent.focus_set()

    @staticmethod
    def _song_label(path):
        return "🎵 My song · " + os.path.splitext(os.path.basename(path))[0]

    def use_song(self, path):
        """Use this audio file as the video's music (from the button, a drop, or the music folder)."""
        path = os.path.abspath(path)
        if not (os.path.isfile(path) and path.lower().endswith(AUDIO_EXT)):
            return False
        label = self._song_label(path)
        if self.music_choices.get(label) not in (None, path):
            label += f" ({os.path.basename(os.path.dirname(path))})"
        self.music_choices = {**{k: v for k, v in self.music_choices.items() if k != label}, label: path}
        order = ["No music", label] + [k for k in self.music_choices if k not in ("No music", label)]
        self.music_choices = {k: self.music_choices[k] for k in order}
        for box in getattr(self, "_music_boxes", []):
            try:
                box.configure(values=list(self.music_choices))
            except tk.TclError:
                pass
        self.music_label.set(label)
        self.log(f"Music: your song “{os.path.basename(path)}” will be used instead of generated music")
        return True

    def _enable_drop(self):
        """Drop a song file anywhere on the window to use it as the music (needs tkinterdnd2; skipped quietly
        if it isn't installed)."""
        try:
            from tkinterdnd2 import TkinterDnD, DND_FILES
            TkinterDnD._require(self)
        except Exception:
            return

        def on_drop(e):
            for p in self.tk.splitlist(e.data):
                if p.lower().endswith(".zip") and os.path.isfile(p):
                    if messagebox.askyesno("3D models", f"Install {os.path.basename(p)} as a 3D model pack? Only "
                                                        "its models and textures are unpacked.", parent=self):
                        self.install_pack_zip(p)
                    break
                if self.use_song(p):
                    break
            else:
                messagebox.showinfo("Drop a file", "Drop an audio file (mp3, wav, m4a, ogg, flac) to use it as the "
                                                   "video's music, or a .zip of 3D models to add them to your "
                                                   "library.", parent=self)
            return e.action

        def walk(w):
            try:
                w.drop_target_register(DND_FILES)
                w.dnd_bind("<<Drop>>", on_drop)
            except Exception:
                pass
            for c in w.winfo_children():
                walk(c)
        walk(self)

    # ------------------------------------------------------------------ voices (all of them, filtered)
    def _voice_catalog(self):
        """(voice id, label) for every voice: your signature blend, your Mynah voices, the free on-PC voices, your cloned voice, and
        premium voices whose key you've added (load them in the Voice tab)."""
        from vid3d import tts
        out = []
        if self.s.get("voice_blend"):
            a, b, w = tts.parse_blend(self.s["voice_blend"])
            if b:
                out.append((tts.blend_id(a, b, w), self.SIGNATURE + " · " + tts.blend_label(a, b, w)))
        out += tts.mynah_voice_choices()
        out += tts.local_voice_choices()
        if self.s.get("clone_sample"):
            out.append(("clone:" + self.s["clone_sample"],
                        f"Cloned · {os.path.basename(self.s['clone_sample'])} · Chatterbox"))
        cache = self.s.get("cloud_voice_cache") or {}
        for prov in tts.CLOUD:
            c = (self.s.get("cloud") or {}).get(prov) or {}
            if cache.get(prov):
                out += [tuple(x) for x in cache[prov]]
            elif prov == "openai" and all(c.get(k) for k in tts.CLOUD[prov]["needs"]):
                out += [(f"openai:{v}", f"{v.title()} · OpenAI") for v in tts.OPENAI_VOICES]
        return out

    def _voice_keep(self, flt, vid, label):
        from vid3d import tts
        low = label.lower()
        kind = vid.split(":")[0]
        if flt in ("All", "Best picks"):
            return True
        if flt == "English (US)":
            return "english (us)" in low
        if flt == "English (UK)":
            return "english (uk)" in low
        if flt == "Women":
            return "female" in low
        if flt == "Men":
            return "· male" in low or " male ·" in low
        if flt == "Other languages":
            return kind in ("kokoro", "piper") and "english" not in low
        if flt == "Fun & characters":
            return vid.split(":", 1)[-1] in self.FUN_VOICES or label.startswith(self.SIGNATURE)
        if flt == "Premium & cloned":
            return kind in tuple(tts.CLOUD) + ("clone", "mynah") or label.startswith(self.SIGNATURE)
        return True

    def _easy_voice_names(self):
        flt = self.easy_vfilter.get() if hasattr(self, "easy_vfilter") else "Best picks"
        sig = [self.SIGNATURE] if self.s.get("voice_blend") else []
        if flt == "Best picks":
            return sig + list(self.EASY_VOICES) + [self.VOICE_TAB]
        return sig + [l for v, l in self._voice_catalog() if self._voice_keep(flt, v, l)
                      and not l.startswith(self.SIGNATURE)] + [self.VOICE_TAB]

    def _easy_name_to_id(self, name):
        if not name or name == self.VOICE_TAB:
            return None
        if name == self.SIGNATURE and self.s.get("voice_blend"):
            return "kokoro:" + self.s["voice_blend"]
        return self.EASY_VOICES.get(name) or dict((l, v) for v, l in self._voice_catalog()).get(name)

    def _easy_voice(self):
        """The Easy tab's voice id, or None to use the Voice tab's choice."""
        return self._easy_name_to_id(self.easy_voice.get())

    def _easy_voice_id(self):
        return self._easy_voice() or self.s.get("voice") or "kokoro:af_heart"

    def _easy_kind(self, text):
        from vid3d import sources, script
        if self.own_script.get() and text:
            return "script", f"✓ Your script ({script.word_count(text):,} words), read as written"
        if sources.is_url(text):
            return "link", "✓ Link: the video will be based on that page"
        if script.word_count(text) > 250:
            return "article", f"✓ Article ({script.word_count(text):,} words): the video will use its facts"
        if text:
            return "topic", "✓ Topic"
        return "", ""

    def _easy_detect(self):
        self.easy_kind.set(self._easy_kind(self.easy_text.get("1.0", "end").strip())[1])

    # ------------------------------------------------------------------ 1 Script
    def _build_script_tab(self):
        f = ttk.Frame(self.nb, padding=(20, 16))
        self.nb.add(f, text="1  Script")
        self.tab_script = f
        top = ttk.LabelFrame(f, text="AI writer (Ollama)")
        top.pack(fill="x")
        ttk.Label(top, text="Address").grid(row=0, column=0, sticky="w")
        ttk.Entry(top, textvariable=self.v["ollama_url"], width=28).grid(row=0, column=1, sticky="w", padx=6)
        ttk.Label(top, text="Model (blank = automatic)").grid(row=0, column=2, sticky="w", padx=(18, 6))
        self.model_box = ttk.Combobox(top, textvariable=self.v["ollama_model"], width=30)
        self.model_box.grid(row=0, column=3, sticky="w")
        ttk.Button(top, text="⟳ List my models", style="Small.TButton", command=self.list_models).grid(
            row=0, column=4, padx=6)
        ttk.Label(top, text="Bigger models (e.g. qwen2.5:14b) plan richer 3D scenes.", foreground=theme.MUTED).grid(
            row=1, column=0, columnspan=5, sticky="w", pady=(4, 0))
        ideas = ttk.LabelFrame(f, text="Ideas")
        ideas.pack(fill="x", pady=10)
        ir = ttk.Frame(ideas)
        ir.pack(fill="x")
        ttk.Label(ir, text="Niche (optional)").pack(side="left")
        self.niche = tk.StringVar(value=self.s.get("niche", ""))
        ttk.Entry(ir, textvariable=self.niche, width=30).pack(side="left", padx=6)
        ttk.Button(ir, text="💡 Suggest topics", command=self.suggest).pack(side="left")
        ttk.Label(ir, text="Double-click an idea to use it", foreground=theme.MUTED).pack(side="right")
        self.idea_list = tk.Listbox(ideas, height=8, activestyle="none", font=(theme.FAMILY, 10))
        self.idea_list.pack(fill="x", pady=(6, 0))
        self.idea_list.bind("<Double-1>", lambda e: self._use_idea())
        self._ideas = []
        w = ttk.LabelFrame(f, text="Write")
        w.pack(fill="x")
        ttk.Label(w, text="The topic, link, article or script comes from the ★ Easy tab.",
                  foreground=theme.MUTED).pack(anchor="w")
        wb = ttk.Frame(w)
        wb.pack(fill="x", pady=(6, 0))
        ttk.Button(wb, text="✍  Write the script only", style="Accent.TButton", command=self.write_only).pack(
            side="left")
        ttk.Button(wb, text="Next: check the scenes ›", command=lambda: self.nb.select(self.tab_scenes)).pack(
            side="left", padx=8)

    # ------------------------------------------------------------------ 2 Scenes
    def _build_scenes_tab(self):
        f = ttk.Frame(self.nb, padding=(14, 12))
        self.nb.add(f, text="2  Scenes")
        self.tab_scenes = f
        left = ttk.Frame(f)
        left.pack(side="left", fill="y")
        ttk.Label(left, text="Slides", style="H.TLabel").pack(anchor="w")
        self.slide_list = tk.Listbox(left, width=46, activestyle="none", font=(theme.FAMILY, 9),
                                     exportselection=False)
        self.slide_list.pack(fill="y", expand=True, pady=(4, 0))
        self.slide_list.bind("<<ListboxSelect>>", lambda e: self.show_slide())
        lb = ttk.Frame(left)
        lb.pack(fill="x", pady=6)
        for txt, cmd in (("＋ Add", self.add_slide), ("Delete", self.del_slide), ("▲", lambda: self.move_slide(-1)),
                         ("▼", lambda: self.move_slide(1))):
            ttk.Button(lb, text=txt, command=cmd, style="Small.TButton", width=7).pack(side="left", padx=1)
        right = ttk.Frame(f, padding=(14, 0, 0, 0))
        right.pack(side="left", fill="both", expand=True)
        self.canvas = tk.Label(right, background=theme.TROUGH, width=self._px(640), height=self._px(360))
        self.canvas.pack(anchor="w")
        info = ttk.Frame(right)
        info.pack(fill="x", pady=(4, 6))
        self.slide_info = tk.StringVar(value="Pick a slide, or write a script first.")
        ttk.Label(info, textvariable=self.slide_info, foreground=theme.MUTED).pack(side="left")
        ed = ttk.Frame(right)
        ed.pack(fill="both", expand=True)
        r1 = ttk.Frame(ed)
        r1.pack(fill="x")
        ttk.Label(r1, text="Section").pack(side="left")
        self.e_section = ttk.Entry(r1, width=26)
        self.e_section.pack(side="left", padx=6)
        ttk.Label(r1, text="Headline").pack(side="left")
        self.e_caption = ttk.Entry(r1)
        self.e_caption.pack(side="left", fill="x", expand=True, padx=6)
        ttk.Label(ed, text="Narration").pack(anchor="w", pady=(6, 0))
        self.e_narr = tk.Text(ed, height=3, wrap="word", font=(theme.FAMILY, 10))
        self.e_narr.pack(fill="x")
        sc = ttk.Frame(ed)
        sc.pack(fill="both", expand=True, pady=(6, 0))
        self.e_scene = tk.Text(sc, height=7, wrap="none", font=(theme.MONO, 9))
        self.e_scene.pack(side="left", fill="both", expand=True)
        ttk.Label(sc, text=SCENE_HELP, foreground=theme.MUTED, wraplength=self._px(300), justify="left",
                  font=(theme.FAMILY, 8)).pack(side="left", padx=8, anchor="n")
        pr = ttk.Frame(ed)
        pr.pack(fill="x", pady=(6, 0))
        ttk.Label(pr, text="Real picture search (your own words work best: a name, place or thing)").pack(side="left")
        self.e_photo = ttk.Entry(pr, width=34)
        self.e_photo.pack(side="left", padx=6)
        self.photo_info = tk.StringVar(value="")
        ttk.Label(pr, textvariable=self.photo_info, foreground=theme.OK).pack(side="left")
        ttk.Button(pr, text="🔎 Find a picture", style="Small.TButton", command=self.find_picture).pack(
            side="left", padx=6)
        ttk.Button(pr, text="📁 My picture", style="Small.TButton", command=self.own_picture).pack(side="left")
        self.real_img = tk.BooleanVar(value=False)
        ttk.Checkbutton(pr, text="ComfyUI picture for this slide", variable=self.real_img).pack(side="right")
        self.slide_look = tk.StringVar(value="Auto")
        ttk.Combobox(pr, textvariable=self.slide_look, values=["Auto", "3D", "2D"], state="readonly",
                     width=6).pack(side="right", padx=(4, 12))
        ttk.Label(pr, text="Look").pack(side="right")
        b = ttk.Frame(ed)
        b.pack(fill="x", pady=6)
        ttk.Button(b, text="✓ Apply", style="Accent.TButton", command=self.apply_slide).pack(side="left")
        ttk.Button(b, text="👁 Preview", command=self.preview_slide).pack(side="left", padx=6)
        ttk.Button(b, text="✨ New scene idea (AI)", command=self.rescene).pack(side="left")
        ttk.Button(b, text="Guess from words", command=self.guess_scene).pack(side="left", padx=6)
        ttk.Button(b, text="▶ Hear it", command=self.hear_slide).pack(side="left")
        ttk.Button(b, text="🗂 Storyboard", command=self.open_storyboard).pack(side="right")
        ttk.Button(b, text="✅ Approve scenes", command=self.approve_scenes_now).pack(side="right", padx=6)

    # ------------------------------------------------------------------ 3 Voice
    def _build_voice_tab(self):
        from vid3d import tts, voicefx
        f = ttk.Frame(self.nb, padding=(20, 16))
        self.nb.add(f, text="3  Voice")
        vf = ttk.LabelFrame(f, text="Narrator")
        vf.pack(fill="x")
        self.voice_choices = self._voice_catalog() + [("silent", "Silent (timing only, for fast tests)")]
        self.voice_var = tk.StringVar(value=dict(self.voice_choices).get(self.s.get("voice"),
                                                                         self.voice_choices[0][1]))
        fr = ttk.Frame(vf)
        fr.grid(row=6, column=1, sticky="w", padx=6, pady=(4, 0))
        self.voice_filter = tk.StringVar(value=self.s.get("voice_filter", "All"))
        ttk.Label(vf, text="Show voices").grid(row=6, column=0, sticky="w")
        vfb = ttk.Combobox(fr, textvariable=self.voice_filter, state="readonly", width=20,
                           values=[x for x in self.VOICE_FILTERS if x != "Best picks"])
        vfb.pack(side="left")
        vfb.bind("<<ComboboxSelected>>", lambda e: self.rebuild_voice_list())
        self.voice_count = tk.StringVar()
        ttk.Label(fr, textvariable=self.voice_count, foreground=theme.MUTED).pack(side="left", padx=10)
        ttk.Label(vf, text="Voice").grid(row=0, column=0, sticky="w")
        self.voice_box = ttk.Combobox(vf, values=[l for _, l in self.voice_choices], textvariable=self.voice_var,
                                      width=60, state="readonly", height=24)
        self.voice_box.grid(row=0, column=1, sticky="w", padx=6, pady=3)
        ttk.Button(vf, text="▶ Preview", command=lambda: self._speak(
            "Hello! This is how your 3D explainer video will sound.", self._voice_id())).grid(row=0, column=2)
        ttk.Label(vf, text="(★ = best. On the ★ Easy tab, pick \"the voice chosen in the Voice tab\" to use this "
                           "one.)", foreground=theme.MUTED).grid(row=1, column=1, sticky="w", padx=6)
        self.style_names = {k: d["name"] for k, d in tts.STYLES.items()}
        self.style_var = tk.StringVar(value=self.style_names.get(self.s.get("voice_style", "documentary"),
                                                                 "Natural"))
        ttk.Label(vf, text="Reading style").grid(row=2, column=0, sticky="w")
        ttk.Combobox(vf, textvariable=self.style_var, values=list(self.style_names.values()), state="readonly",
                     width=24).grid(row=2, column=1, sticky="w", padx=6, pady=3)
        ttk.Label(vf, text="Speed").grid(row=3, column=0, sticky="w")
        spf = ttk.Frame(vf)
        spf.grid(row=3, column=1, sticky="w", padx=6)
        ttk.Scale(spf, from_=0.75, to=1.4, variable=self.v["tts_speed"], length=200).pack(side="left")
        spl = ttk.Label(spf, width=6)
        spl.pack(side="left", padx=6)
        self.v["tts_speed"].trace_add("write", lambda *a: spl.configure(text=f"{self.v['tts_speed'].get():.2f}×"))
        spl.configure(text=f"{self.v['tts_speed'].get():.2f}×")
        self.polish_names = dict(voicefx.PRESETS)
        self.polish_var = tk.StringVar(value=self.polish_names.get(self.s.get("voice_polish", "clean")))
        ttk.Label(vf, text="Voice polish").grid(row=4, column=0, sticky="w")
        ttk.Combobox(vf, textvariable=self.polish_var, values=list(self.polish_names.values()), state="readonly",
                     width=40).grid(row=4, column=1, sticky="w", padx=6, pady=3)
        ck = ttk.Frame(vf)
        ck.grid(row=5, column=1, sticky="w", padx=6, pady=(4, 0))
        ttk.Checkbutton(ck, text="Narrator reading (numbers, dates, pauses)", variable=self.v["smart_reading"]).pack(
            side="left")
        ttk.Checkbutton(ck, text="Smart pacing", variable=self.v["smart_pacing"]).pack(side="left", padx=(16, 0))
        ttk.Checkbutton(ck, text="Emphasis", variable=self.v["emphasis"]).pack(side="left", padx=(16, 0))

        bl = ttk.LabelFrame(f, text="Signature voice — blend two voices into one that's only yours")
        bl.pack(fill="x", pady=(10, 0))
        kv = [(v, f"{n} · {tts.lang_label(l)} · {g}") for v, n, l, g in tts.KOKORO_VOICES]
        self._kokoro_names = {lab: v for v, lab in kv}
        a0, b0, w0 = tts.parse_blend(self.s.get("voice_blend") or "af_heart+af_bella@0.3")
        self.blend_a = tk.StringVar(value=next((lab for v, lab in kv if v == a0), kv[0][1]))
        self.blend_b = tk.StringVar(value=next((lab for v, lab in kv if v == (b0 or "af_bella")), kv[1][1]))
        self.blend_w = tk.DoubleVar(value=w0 or 0.3)
        ttk.Combobox(bl, textvariable=self.blend_a, values=[l for _, l in kv], state="readonly", width=30,
                     height=20).pack(side="left")
        ttk.Label(bl, text="+").pack(side="left", padx=6)
        ttk.Combobox(bl, textvariable=self.blend_b, values=[l for _, l in kv], state="readonly", width=30,
                     height=20).pack(side="left")
        ttk.Scale(bl, from_=0.05, to=0.95, variable=self.blend_w, length=150).pack(side="left", padx=(12, 4))
        blend_lbl = ttk.Label(bl, width=11)
        blend_lbl.pack(side="left")
        upd = lambda *a: blend_lbl.configure(  # noqa: E731
            text=f"{round((1 - self.blend_w.get()) * 100)}% / {round(self.blend_w.get() * 100)}%")
        self.blend_w.trace_add("write", upd)
        upd()
        ttk.Button(bl, text="▶ Hear it", command=lambda: self._speak(
            "Hi! This is my signature voice for the channel.", self._blend_voice())).pack(side="left", padx=6)
        ttk.Button(bl, text="Use it", style="Accent.TButton", command=self.use_blend).pack(side="left")

        cl = ttk.LabelFrame(f, text="Clone a voice (free, on this PC — run install_voice_clone.bat once)")
        cl.pack(fill="x", pady=(10, 0))
        self.clone_var = tk.StringVar(value=self.s.get("clone_sample", ""))
        ttk.Entry(cl, textvariable=self.clone_var, width=70).pack(side="left")
        ttk.Button(cl, text="Choose sample…", command=self.pick_clone).pack(side="left", padx=4)
        ttk.Label(cl, text="10-20 s of your own clean speech, no music", foreground=theme.MUTED).pack(side="left",
                                                                                                   padx=8)

        pk = ttk.LabelFrame(f, text="Premium voices (your own key)")
        pk.pack(fill="x", pady=10)
        self.key_vars = {}
        r = 0
        for prov, info in tts.CLOUD.items():
            for need in info["needs"]:
                ttk.Label(pk, text=f"{info['name']} {need}").grid(row=r, column=0, sticky="w")
                var = tk.StringVar(value=((self.s.get("cloud") or {}).get(prov) or {}).get(need, ""))
                ttk.Entry(pk, textvariable=var, width=50, show="•" if need == "key" else "").grid(
                    row=r, column=1, sticky="w", padx=6, pady=2)
                if need == "key":
                    ttk.Button(pk, text="Get a key", style="Small.TButton",
                               command=lambda u=info["link"]: webbrowser.open(u)).grid(row=r, column=2)
                    ttk.Button(pk, text="Load voices", style="Small.TButton",
                               command=lambda q=prov: self.load_cloud_voices(q)).grid(row=r, column=3, padx=4)
                self.key_vars[(prov, need)] = var
                r += 1
        ttk.Label(pk, text="Add a key, then press Load voices to add that provider's voices to every voice list.",
                  foreground=theme.MUTED).grid(row=r, column=1, sticky="w")

        pr = ttk.LabelFrame(f, text="Pronunciations  (one per line:  word = how to say it)")
        pr.pack(fill="both", expand=True)
        self.pron_box = tk.Text(pr, height=5, wrap="none", font=(theme.MONO, 10))
        self.pron_box.pack(fill="both", expand=True)
        self.pron_box.insert("1.0", "\n".join(f"{k} = {v}" for k, v in (self.s.get("pronunciations") or {}).items()))
        self.rebuild_voice_list()

    def _voice_id(self):
        return next((v for v, l in self.voice_choices if l == self.voice_var.get()), self.s.get("voice"))

    def rebuild_voice_list(self, select=None):
        """Refill the Voice tab's list (after a filter change, a new signature voice, clone or premium voices)."""
        self.voice_choices = self._voice_catalog() + [("silent", "Silent (timing only, for fast tests)")]
        flt = self.voice_filter.get() if hasattr(self, "voice_filter") else "All"
        labels = [l for v, l in self.voice_choices if v == "silent" or self._voice_keep(flt, v, l)]
        if select:
            self.voice_var.set(dict(self.voice_choices).get(select, self.voice_var.get()))
        if self.voice_var.get() not in labels:
            labels.insert(0, self.voice_var.get())
        if hasattr(self, "voice_box"):
            self.voice_box.configure(values=labels)
        if hasattr(self, "voice_count"):
            self.voice_count.set(f"{len(labels) - 1} voices" + ("" if flt == "All" else
                                                                f" of {len(self.voice_choices) - 1}"))
        if hasattr(self, "easy_voice_box"):
            self.easy_voice_box.configure(values=self._easy_voice_names())

    def _blend_voice(self):
        from vid3d import tts
        a = self._kokoro_names.get(self.blend_a.get(), "af_heart")
        b = self._kokoro_names.get(self.blend_b.get(), "af_bella")
        return tts.blend_id(a, b, self.blend_w.get())

    def use_blend(self):
        vid = self._blend_voice()
        self.s["voice_blend"] = vid.split(":", 1)[1]
        self.s["voice"] = vid
        self.rebuild_voice_list(select=vid)
        self.easy_voice.set(self.SIGNATURE)
        self.save_settings()
        self.log("Your signature voice is ready: it's chosen on the ★ Easy tab and in the Voice tab.")

    def pick_clone(self):
        p = filedialog.askopenfilename(title="A 10-20 second recording of the voice to clone",
                                       filetypes=[("Audio", "*.wav *.mp3 *.flac *.m4a"), ("All", "*.*")])
        if p:
            self.clone_var.set(p)
            self.s["clone_sample"] = p
            self.s["voice"] = "clone:" + p
            self.rebuild_voice_list(select="clone:" + p)
            self.easy_voice.set(self.VOICE_TAB)
            self.log("Cloned voice selected (needs install_voice_clone.bat once). The ★ Easy tab now uses the "
                     "Voice tab's voice.")

    def load_cloud_voices(self, pid):
        from vid3d import tts
        s = copy.deepcopy(self.collect())

        def work():
            return tts.cloud_voice_choices(s, pid)

        def done(v):
            if v is None:
                return
            cache = self.s.setdefault("cloud_voice_cache", {})
            cache[pid] = [list(x) for x in v]
            self.rebuild_voice_list()
            self.save_settings()
            self.log(f"{tts.CLOUD[pid]['name']}: {len(v)} voices added to the lists"
                     + ("" if v else " (check the key)"))
        self.run_bg(f"Loading {tts.CLOUD[pid]['name']} voices", work, done)

    # ------------------------------------------------------------------ 4 Look
    def _build_look_tab(self):
        from vid3d.overlay import THEMES
        f = ttk.Frame(self.nb, padding=(20, 16))
        self.nb.add(f, text="4  Look")
        cols = ttk.Frame(f)
        cols.pack(fill="both", expand=True)
        b = ttk.Frame(cols, padding=(18, 0, 0, 0), width=self._px(470))
        b.pack(side="right", fill="y")          # packed first: the 3D models column keeps its width
        b.pack_propagate(False)
        # the settings column scrolls, so nothing is cut off on smaller screens
        holder = ttk.Frame(cols)
        holder.pack(side="left", fill="both", expand=True)
        cv = tk.Canvas(holder, highlightthickness=0, background=theme.BG)
        sb = ttk.Scrollbar(holder, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        cv.pack(side="left", fill="both", expand=True)
        a = ttk.Frame(cv)
        win_id = cv.create_window(0, 0, window=a, anchor="nw")
        a.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
        cv.bind("<Configure>", lambda e: cv.itemconfigure(win_id, width=e.width))

        def wheel(e):
            if cv.bbox("all") and cv.bbox("all")[3] > cv.winfo_height():
                cv.yview_scroll(int(-e.delta / 120) or (-1 if e.num == 4 else 1), "units")
        for w in (cv, a):
            w.bind("<Enter>", lambda e: (cv.bind_all("<MouseWheel>", wheel), cv.bind_all("<Button-4>", wheel),
                                         cv.bind_all("<Button-5>", wheel)))
            w.bind("<Leave>", lambda e: (cv.unbind_all("<MouseWheel>"), cv.unbind_all("<Button-4>"),
                                         cv.unbind_all("<Button-5>")))

        def row(parent, r, label, widget):
            ttk.Label(parent, text=label).grid(row=r, column=0, sticky="w", pady=3)
            widget.grid(row=r, column=1, sticky="w", padx=6, pady=3)
        lk = ttk.LabelFrame(a, text="Text on screen")
        lk.pack(fill="x")
        row(lk, 0, "Headlines and labels", ttk.Combobox(lk, textvariable=self.v["theme"], values=list(THEMES),
                                                        state="readonly", width=14))
        row(lk, 1, "Channel name in the corner", ttk.Entry(lk, textvariable=self.v["watermark"], width=26))
        ttk.Checkbutton(lk, text="Captions burned into the video", variable=self.v["burn_subtitles"]).grid(
            row=2, column=1, sticky="w", padx=6)
        mu = ttk.LabelFrame(a, text="Music and sound")
        mu.pack(fill="x", pady=10)
        mbox = ttk.Combobox(mu, textvariable=self.music_label, values=list(self.music_choices), width=34)
        getattr(self, "_music_boxes", []).append(mbox)
        row(mu, 0, "Background music", mbox)
        ttk.Button(mu, text="🎵 Use my own song…", style="Small.TButton", command=self.pick_music).grid(row=0,
                                                                                                    column=2)
        ttk.Button(mu, text="🎹 More genres…", style="Small.TButton", command=self.pick_genre).grid(row=0, column=3,
                                                                                                 padx=4)
        ttk.Label(mu, text="Or drop a song file anywhere on this window, or put songs in the music folder. "
                           "It loops if it's shorter than the video and fades out at the end.",
                  foreground=theme.MUTED, wraplength=420, justify="left").grid(row=5, column=0, columnspan=3,
                                                                               sticky="w", pady=(4, 0))
        row(mu, 1, "Music volume", ttk.Scale(mu, from_=0, to=0.3, variable=self.v["music_volume"], length=200))
        ttk.Checkbutton(mu, text="Music gets quieter while the narrator talks", variable=self.v["duck_music"]).grid(
            row=2, column=1, sticky="w", padx=6)
        row(mu, 3, "Sound effects", ttk.Combobox(mu, textvariable=self.v["sfx"], values=["off", "subtle"],
                                                 state="readonly", width=10))
        row(mu, 4, "Studio Lab folder", ttk.Entry(mu, textvariable=self.v["studiolab_path"], width=34))
        ttk.Button(mu, text="Browse…", style="Small.TButton",
                   command=lambda: self._browse("studiolab_path", folder=True)).grid(row=4, column=2)
        pc = ttk.LabelFrame(a, text="Real pictures (free for monetized videos)")
        pc.pack(fill="x")
        row(pc, 0, "How many", ttk.Combobox(pc, textvariable=self.pics, values=["Off", "Some", "Lots"],
                                            state="readonly", width=8))
        shown = ttk.Frame(pc)
        ttk.Combobox(shown, textvariable=self.pic_style, values=list(PIC_STYLES.values()), state="readonly",
                     width=30).pack(side="left")
        ttk.Combobox(shown, textvariable=self.pic_fit, values=list(PIC_FITS.values()), state="readonly",
                     width=28).pack(side="left", padx=(6, 0))
        row(pc, 1, "Shown", shown)
        for r, (key, text) in enumerate((
                ("review_pictures", "Let me check the pictures before the video is made (keep, swap, pick or "
                                    "remove each one)"),
                ("wiki_images", "Pictures from the topic's Wikipedia article"),
                ("photo_captions", "Caption saying what each picture shows (from its source)"),
                ("credits_on_screen", "Short credit in the corner of each picture"),
                ("photo_people", "Allow pictures of people (never children, never in the thumbnail)"),
                ("photo_allow_sa", "Also allow CC BY-SA (share-alike) pictures")), start=2):
            ttk.Checkbutton(pc, text=text, variable=self.v[key]).grid(row=r, column=1, sticky="w", padx=6)
        ttk.Label(pc, text="Searched: Wikimedia Commons, then").grid(row=8, column=0, sticky="w")
        src = ttk.Frame(pc)
        src.grid(row=8, column=1, sticky="w", padx=6)
        for n, (key, text) in enumerate((("src_wikidata", "Movies/TV/music/games (Wikidata)"),
                                         ("src_openverse", "Openverse"), ("src_pexels", "Pexels"),
                                         ("src_pixabay", "Pixabay"), ("src_nasa", "NASA"),
                                         ("src_loc", "Library of Congress"), ("src_smithsonian", "Smithsonian"),
                                         ("src_met", "The Met"), ("src_artic", "Art Inst. Chicago"),
                                         ("src_cleveland", "Cleveland Museum"))):
            ttk.Checkbutton(src, text=text, variable=self.v[key]).grid(row=n // 4, column=n % 4, sticky="w",
                                                                         padx=(0, 10))
        for r, (key, label, url) in enumerate((
                ("pexels_key", "Pexels key", "https://www.pexels.com/api/"),
                ("pixabay_key", "Pixabay key", "https://pixabay.com/api/docs/"),
                ("si_api_key", "Smithsonian key", "https://api.data.gov/signup/")), start=9):
            kr = ttk.Frame(pc)
            kr.grid(row=r, column=1, sticky="w", padx=6)
            ttk.Entry(kr, textvariable=self.v[key], width=26, show="•").pack(side="left")
            ttk.Button(kr, text="Get a free key", style="Small.TButton",
                       command=lambda u=url: webbrowser.open(u)).pack(side="left", padx=6)
            ttk.Label(pc, text=label).grid(row=r, column=0, sticky="w")
        ttk.Label(pc, text="Every picture is free for monetized videos (public domain, CC0, CC BY, Pexels and "
                           "Pixabay licenses). NASA is used only for space topics, the museums and the Library of "
                           "Congress only for history and art. Logos, trademarks and children are skipped; each "
                           "render saves picture_licenses.txt.",
                  foreground=theme.MUTED, wraplength=self._px(520), justify="left").grid(row=12, column=0,
                                                                                       columnspan=2, sticky="w")
        rr = ttk.Frame(pc)
        rr.grid(row=13, column=1, sticky="w", padx=6, pady=(8, 0))
        rules = ttk.Combobox(rr, textvariable=self.pic_rules, values=list(PIC_RULES.values()), state="readonly",
                             width=62)
        rules.pack(side="left")
        ttk.Label(pc, text="Picture rules").grid(row=13, column=0, sticky="w", pady=(8, 0))
        rules_note = tk.StringVar()
        ttk.Label(pc, textvariable=rules_note, foreground=theme.OFF, wraplength=self._px(520),
                  justify="left").grid(row=14, column=0, columnspan=2, sticky="w")

        def rules_changed(*a):
            relaxed = self.pic_rules.get() == PIC_RULES["relaxed"]
            rules_note.set("Relaxed: pictures may be non-commercial (CC BY-NC) — don't monetize videos made "
                           "this way. War, weapons and disasters can appear on any slide, so ads may be limited. "
                           "Gore, nudity, children and copyrighted stills/posters are still skipped. To use any "
                           "picture you like, add it from your computer in the Pictures window (📁 My picture)."
                           if relaxed else "")
        self.pic_rules.trace_add("write", rules_changed)
        rules_changed()

        md = ttk.LabelFrame(b, text="3D models (free CC0)")
        md.pack(fill="x")
        ttk.Button(md, text="📦 Free 3D asset packs (download)…", style="Accent.TButton",
                   command=self.model_sites).pack(fill="x", pady=(0, 6))
        mb = ttk.Frame(md)
        mb.pack(fill="x")
        ttk.Button(mb, text="📂 Open my models folder", command=self.open_models).pack(side="left")
        ttk.Button(mb, text="⟳ Rescan", command=self.rescan_models).pack(side="left", padx=4)
        self.models_info = tk.StringVar(value="")
        ttk.Label(md, textvariable=self.models_info, foreground=theme.MUTED).pack(anchor="w", pady=(4, 0))
        ttk.Checkbutton(md, text="Search Poly Pizza for objects the kit doesn't have",
                        variable=self.v["models_online"]).pack(anchor="w")
        pz = ttk.Frame(md)
        pz.pack(fill="x")
        ttk.Label(pz, text="Poly Pizza API key (free)").pack(side="left")
        ttk.Entry(pz, textvariable=self.v["polypizza_key"], width=26, show="•").pack(side="left", padx=6)
        ttk.Button(pz, text="Get a key", style="Small.TButton",
                   command=lambda: webbrowser.open("https://poly.pizza/settings/api")).pack(side="left")
        ttk.Checkbutton(md, text="Also allow CC-BY models (credited in the description)",
                        variable=self.v["models_allow_ccby"]).pack(anchor="w")
        kit = ttk.LabelFrame(b, text="3D kit: every scene type, place, object, action, camera and effect")
        kit.pack(fill="both", expand=True, pady=(10, 0))
        t = tk.Text(kit, wrap="word", font=(theme.FAMILY, 9), height=12)
        t.pack(fill="both", expand=True)
        self._fill_kit(t)

    def _fill_kit(self, t):
        from vid3d import models, envs, scenes, particles
        t.insert("end", "SCENE TYPES\n")
        for k, v in scenes.TYPES.items():
            t.insert("end", f"  {k}: {v}\n")
        t.insert("end", "\nENVIRONMENTS (\"env\")\n")
        for k, v in envs.ENVS.items():
            t.insert("end", f"  {k}: {v[1]}\n")
        t.insert("end", f"\nOBJECTS (\"model\") — {len(models.MODELS)} built in, plus your models3d folder\n")
        for k, v in sorted(models.MODELS.items()):
            t.insert("end", f"  {k}: {v[1]}\n")
        from vid3d import icons
        t.insert("end", f"\nICONS — anything not above and not in your models3d folder is shown as a 3D sign with a "
                        f"matching icon ({len(icons.names()):,} Lucide icons, free for monetized videos), "
                        "e.g. \"gavel\", \"vote\", \"justice\", \"password\", \"wifi\"\n")
        t.insert("end", "\nWHERE: " + ", ".join(scenes.WHERE) + "\n")
        t.insert("end", "ACTION: " + ", ".join(scenes.ACTIONS) + "\n")
        t.insert("end", "CAMERA: " + ", ".join(scenes.CAMERAS) + "\n")
        t.insert("end", "\nEFFECTS (on an object: \"effect\": \"smoke\"; whole scene: \"effects\": [\"rain\"])\n")
        for k, v in particles.EFFECTS.items():
            t.insert("end", f"  {k}: {v}\n")
        t.insert("end", '\nExample:\n{"type": "world", "env": "moon", "camera": "orbit", "objects": [\n'
                        '  {"model": "lander", "where": "center"},\n'
                        '  {"model": "astronaut", "where": "left", "action": "walk_to", "to": "flag", '
                        '"label": "Buzz Aldrin"},\n  {"model": "flag", "where": "right"}]}\n')
        t.configure(state="disabled")

    # ------------------------------------------------------------------ 5 Render
    def _build_render_tab(self):
        f = ttk.Frame(self.nb, padding=(20, 16))
        self.nb.add(f, text="5  Render")
        self.tab_render = f
        top = ttk.Frame(f)
        top.pack(fill="x")
        vid = ttk.LabelFrame(top, text="Video")
        vid.pack(side="left", fill="both", expand=True)

        def row(parent, r, label, widget, note=""):
            ttk.Label(parent, text=label).grid(row=r, column=0, sticky="w", pady=2)
            widget.grid(row=r, column=1, sticky="w", padx=6, pady=2)
            if note:
                ttk.Label(parent, text=note, foreground=theme.MUTED).grid(row=r, column=2, sticky="w")
        row(vid, 0, "Resolution", ttk.Combobox(vid, textvariable=self.v["resolution"],
                                               values=["720p", "1080p", "1440p"], state="readonly", width=10))
        row(vid, 1, "Frames per second", ttk.Combobox(vid, textvariable=self.v["fps"], values=["24", "30", "60"],
                                                      state="readonly", width=10))
        row(vid, 2, "Quality", ttk.Combobox(vid, textvariable=self.v["quality"], values=["draft", "good", "high"],
                                            state="readonly", width=10), "draft = fast tests")
        row(vid, 3, "Renderer", ttk.Combobox(vid, textvariable=self.v["renderer"], values=["auto", "gpu", "cpu"],
                                             state="readonly", width=10), "auto = graphics card if it works")
        row(vid, 4, "Encoder", ttk.Combobox(vid, textvariable=self.v["encoder"], values=["auto", "nvenc", "x264"],
                                            state="readonly", width=10))
        row(vid, 5, "Cores to use", ttk.Entry(vid, textvariable=self.v["workers"], width=6), "0 = automatic")
        row(vid, 6, "Between scenes", ttk.Combobox(vid, textvariable=self.v["transitions"],
                                                   values=["whip", "fade", "cut"], state="readonly", width=10))
        ttk.Checkbutton(vid, text="Camera cuts on long lines", variable=self.v["camera_cuts"]).grid(
            row=7, column=1, sticky="w", padx=6)
        ttk.Checkbutton(vid, text="Depth of field on close-ups (background softly blurred)",
                        variable=self.v["depth_of_field"]).grid(row=8, column=1, columnspan=2, sticky="w", padx=6)
        ttk.Checkbutton(vid, text="Variety: no two scenes in a row alike (new camera moves; a real picture "
                                  "where a scene would repeat)",
                        variable=self.v["variety"]).grid(row=9, column=1, columnspan=2, sticky="w", padx=6)
        ttk.Checkbutton(vid, text="Motion blur on fast movement (graphics card only; a little slower)",
                        variable=self.v["motion_blur"]).grid(row=10, column=1, columnspan=2, sticky="w", padx=6)
        ttk.Checkbutton(vid, text="People talk with the narration (gestures follow the voice)",
                        variable=self.v["talk_sync"]).grid(row=11, column=1, columnspan=2, sticky="w", padx=6)
        ttk.Checkbutton(vid, text="Time of day and weather from the words (dawn, sunset, night, rain, snow, fog)",
                        variable=self.v["mood_lighting"]).grid(row=12, column=1, columnspan=2, sticky="w", padx=6)
        ttk.Checkbutton(vid, text="Kinetic 3D words for the most memorable line of each section",
                        variable=self.v["kinetic_3d"]).grid(row=13, column=1, columnspan=2, sticky="w", padx=6)
        ex = ttk.LabelFrame(top, text="Extras", padding=10)
        ex.pack(side="left", fill="both", expand=True, padx=12)
        ttk.Checkbutton(ex, text="Thumbnail", variable=self.v["make_thumbnail"]).grid(row=0, column=0, sticky="w")
        ttk.Checkbutton(ex, text="Shorts cut from the long video", variable=self.v["make_shorts"]).grid(
            row=1, column=0, sticky="w")
        row(ex, 2, "How many Shorts", ttk.Entry(ex, textvariable=self.v["shorts_count"], width=6))
        row(ex, 3, "Short length (s)", ttk.Entry(ex, textvariable=self.v["short_seconds"], width=6))
        ttk.Checkbutton(ex, text="Delete downloaded photos and cached clips\nafter the video is made",
                        variable=self.v["clean_up"]).grid(row=4, column=0, columnspan=2, sticky="w", pady=(8, 0))
        ttk.Button(ex, text="🧹 Free up space…", style="Small.TButton", command=self.free_space).grid(
            row=5, column=0, columnspan=2, sticky="w", pady=(4, 0))
        cu = ttk.LabelFrame(top, text="ComfyUI (optional)")
        cu.pack(side="left", fill="both", expand=True)
        row(cu, 0, "Use it for", ttk.Combobox(cu, textvariable=self.v["comfy_mode"], values=["off", "flagged", "all"],
                                              state="readonly", width=10), "flagged = slides you tick")
        row(cu, 1, "Address", ttk.Entry(cu, textvariable=self.v["comfy_url"], width=24))
        row(cu, 2, "Workflow (API .json)", ttk.Entry(cu, textvariable=self.v["comfy_workflow"], width=24))
        ttk.Button(cu, text="Browse…", style="Small.TButton", command=lambda: self._browse("comfy_workflow")).grid(
            row=2, column=2)
        row(cu, 3, "ComfyUI folder", ttk.Entry(cu, textvariable=self.v["comfy_dir"], width=24))
        b = ttk.Frame(f)
        b.pack(fill="x", pady=10)
        ttk.Button(b, text="🎞  Render the video", style="Big.TButton", command=self.render).pack(side="left")
        ttk.Button(b, text="Stop", style="Danger.TButton", command=self.stop).pack(side="left", padx=8)
        ttk.Button(b, text="📂 Open output folder", command=self.open_folder).pack(side="right")
        ttk.Button(b, text="▶ Open my video", command=self.open_video).pack(side="right", padx=6)
        self.logbox = tk.Text(f, height=18, state="disabled", wrap="word", font=(theme.MONO, 9),
                              background=theme.LOG_BG, foreground="#d6d9e6", insertbackground="#d6d9e6",
                              highlightthickness=0)
        self.logbox.pack(fill="both", expand=True)

    # ------------------------------------------------------------------ Batch
    def _build_batch_tab(self):
        f = ttk.Frame(self.nb, padding=(20, 16))
        self.nb.add(f, text="Batch")
        self.tab_batch = f
        ttk.Label(f, text="Queue many videos and let them make one after another (for example overnight).",
                  style="Sub.TLabel").pack(anchor="w")
        self.queue = list(self.s.get("queue") or [])
        self.queue_list = tk.Listbox(f, height=14, activestyle="none", font=(theme.FAMILY, 10))
        self.queue_list.pack(fill="both", expand=True, pady=8)
        b = ttk.Frame(f)
        b.pack(fill="x")
        ttk.Button(b, text="＋ Add topics (one per line)…", command=self.add_topics).pack(side="left")
        ttk.Button(b, text="Remove", command=self.remove_queued).pack(side="left", padx=6)
        ttk.Button(b, text="Clear", command=self.clear_queue).pack(side="left")
        ttk.Button(b, text="▶ Make them all", style="Accent.TButton", command=self.run_queue).pack(side="right")
        self._refresh_queue()

    # ------------------------------------------------------------------ plumbing
    def collect(self):
        s = self.s
        for k, var in self.v.items():
            try:
                val = var.get()
            except Exception:
                continue
            if k in ("fps", "workers", "shorts_count", "short_seconds"):
                try:
                    val = int(float(val))
                except (TypeError, ValueError):
                    val = s.get(k)
            s[k] = val
        if hasattr(self, "voice_choices"):
            s["voice"] = self._voice_id()
        if hasattr(self, "style_var"):
            s["voice_style"] = next((k for k, v in self.style_names.items() if v == self.style_var.get()), "natural")
        if hasattr(self, "polish_var"):
            s["voice_polish"] = next((k for k, v in self.polish_names.items() if v == self.polish_var.get()), "clean")
        mv = self.music_label.get()
        s["music"] = self.music_choices.get(mv) or (mv if os.path.isfile(mv) else "none")
        s["music_volume"] = round(float(self.v["music_volume"].get()), 3)
        s["tts_speed"] = round(float(self.v["tts_speed"].get()), 2)
        if hasattr(self, "key_vars"):
            cloud = s.get("cloud") or {}
            for (prov, need), var in self.key_vars.items():
                cloud.setdefault(prov, {})[need] = var.get().strip()
            s["cloud"] = cloud
        if hasattr(self, "pron_box"):
            table = {}
            for line in self.pron_box.get("1.0", "end").splitlines():
                if "=" in line:
                    a, b = line.split("=", 1)
                    if a.strip() and b.strip():
                        table[a.strip()] = b.strip()
            s["pronunciations"] = table
        s["pictures"] = self.pics.get().lower()
        from vid3d.flat.convert import STYLES
        s["scene_style"] = next((k for k, v in STYLES.items() if v == self.scene_style.get()), "3d")
        try:
            s["photo_secs"] = int(self.photo_secs.get().split()[0])
        except (ValueError, IndexError):
            s["photo_secs"] = 6
        s["flat_theme"] = self.flat_theme.get() or "Paper"
        s["picture_style"] = next((k for k, v in PIC_STYLES.items() if v == self.pic_style.get()), "mixed")
        s["photo_rules"] = next((k for k, v in PIC_RULES.items() if v == self.pic_rules.get()), "safe")
        s["picture_fit"] = next((k for k, v in PIC_FITS.items() if v == self.pic_fit.get()), "fit")
        s["format_choice"] = self.fmt.get()
        s["length_choice"] = self.length.get()
        s["easy_voice"] = self.easy_voice.get()
        s["easy_voice_filter"] = self.easy_vfilter.get()
        if hasattr(self, "voice_filter"):
            s["voice_filter"] = self.voice_filter.get()
        if hasattr(self, "clone_var"):
            s["clone_sample"] = self.clone_var.get().strip()
        s["niche"] = self.niche.get() if hasattr(self, "niche") else s.get("niche", "")
        s["queue"] = self.queue if hasattr(self, "queue") else s.get("queue", [])
        L = self.length.get()
        s["minutes"] = int(L.split()[0]) if L[:1].isdigit() else s.get("minutes", 8)
        return s

    def save_settings(self):
        self.collect()
        try:
            with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
                json.dump(self.s, f, indent=2)
        except OSError as e:
            self.log(f"Couldn't save settings: {e}")

    def log(self, msg):
        self.q.put(("log", str(msg)))

    def progress(self, frac, msg=None):
        self.q.put(("progress", (frac, msg)))

    def run_bg(self, label, fn, done=None, quiet=False):
        if self.busy:
            if not quiet:
                messagebox.showinfo("Busy", "Something is already running. Stop it first or wait.")
            return
        self.busy = True
        self.cancel_flag.clear()
        self.status.set(label + "…")
        self.easy_step.set(label + "…")
        self.pbar["value"] = 0
        self.easy_bar["value"] = 0
        self.collect()

        def work():
            try:
                res = fn()
                self.q.put(("done", (done, res)))
            except Exception as e:
                from vid3d.pipeline import Cancelled as PC
                if isinstance(e, (Cancelled, PC)) or "Cancelled" in str(e):
                    self.q.put(("log", "Stopped."))
                else:
                    self.q.put(("log", "ERROR: " + str(e)))
                    self.q.put(("log", traceback.format_exc(limit=3)))
                    self.q.put(("error", str(e)))
                    try:
                        with open(os.path.join(APP_DIR, "crash.log"), "a", encoding="utf-8") as fh:
                            fh.write(traceback.format_exc() + "\n")
                    except OSError:
                        pass
                self.q.put(("done", (None, None)))
        threading.Thread(target=work, daemon=True).start()

    def run_side(self, fn, done=None):
        def work():
            try:
                res = fn()
                if done:
                    self.q.put(("call", lambda: done(res)))
            except Exception as e:
                self.q.put(("log", "ERROR: " + str(e)))
        threading.Thread(target=work, daemon=True).start()

    def _poll(self):
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == "log":
                    self.logbox.configure(state="normal")
                    self.logbox.insert("end", val + "\n")
                    self.logbox.see("end")
                    self.logbox.configure(state="disabled")
                    first = val.splitlines()[0][:140] if val else ""
                    self.status.set(first)
                    if first and not first.startswith(("  ", "Traceback")):
                        self.easy_step.set(first)
                elif kind == "progress":
                    frac, msg = val
                    self.pbar["value"] = self.easy_bar["value"] = int(max(0, min(1, frac)) * 1000)
                    if msg:
                        self.status.set(msg)
                elif kind == "error":
                    messagebox.showerror("3D Explainer", val[:800])
                elif kind == "done":
                    self.busy = False
                    cb, res = val
                    if cb:
                        cb(res)
                    if self.status.get().endswith("…"):
                        self.status.set("Ready")
                elif kind == "call":
                    val()
        except queue.Empty:
            pass
        self.after(100, self._poll)

    def stop(self):
        self.cancel_flag.set()
        self.log("Stopping after the current step…")

    def _cancel(self):
        return self.cancel_flag.is_set()

    def _prog(self, x):
        self.progress(x)

    def on_close(self):
        self.save_settings()
        if self.project:
            self.save_project(quiet=True)
        self.destroy()

    def toggle_dark(self):
        if not messagebox.askyesno("Dark mode", f"Switch to {'light' if theme.DARK else 'dark'} mode? "
                                                "The app restarts (your project is saved first)."):
            return
        self.s["dark_mode"] = not theme.DARK
        self.save_settings()
        if self.project:
            self.save_project(quiet=True)
        self.destroy()
        from vid3d import updater
        updater.restart()

    def _browse(self, key, folder=False):
        p = filedialog.askdirectory() if folder else filedialog.askopenfilename(filetypes=[("Workflow", "*.json")])
        if p:
            self.v[key].set(p)

    def pick_music(self):
        p = filedialog.askopenfilename(title="Pick a song for the video",
                                       initialdir=MUSIC_DIR if os.path.isdir(MUSIC_DIR) else None,
                                       filetypes=[("Audio", " ".join("*" + e for e in AUDIO_EXT))])
        if p:
            self.use_song(p)

    # ------------------------------------------------------------------ writing + rendering
    def _llm(self):
        from vid3d.script import Ollama
        llm = Ollama(self.s.get("ollama_url", "http://localhost:11434"))
        llm.auto_model(self.s.get("ollama_model", ""), self.log, self._cancel)
        return llm

    def _write(self, text=None):
        from vid3d import script, sources
        text = (text if text is not None else self.easy_text.get("1.0", "end")).strip()
        if not text:
            raise RuntimeError("Type a topic, paste an article or a link on the ★ Easy tab first.")
        kind = self._easy_kind(text)[0]
        short = self.fmt.get() == "Short only"
        llm = self._llm()
        self.log(f"AI writer: {llm.model}")
        if kind == "script":
            first = text.split("\n", 1)[0]
            title = first[:80] if len(first.split()) <= 12 else "My video"
            return script.project_from_text(llm, text, title, self.log, self._cancel, True, short)
        source, topic = None, text
        if kind in ("link", "article"):
            self.log("Reading the source…")
            source = sources.load_source(text)
            topic = source["title"]
        extra = self.extra.get().strip()
        if short:
            return script.generate_short(llm, topic + (f" ({extra})" if extra else ""),
                                         int(self.s.get("short_seconds", 50)), log=self.log, cancel=self._cancel,
                                         source=source, language=self.s.get("language"))
        L = self.length.get()
        minutes = int(L.split()[0]) if L[:1].isdigit() else (None if L == AUTO_LENGTH else 8)
        return script.generate_project(llm, topic, minutes, self.s.get("audience"), self.s.get("tone"), extra,
                                       self.log, self._prog, self._cancel, source, self.s.get("language", "English"))

    def write_only(self):
        def done(p):
            if p:
                self.set_project(p)
                self.save_project(quiet=True)
                self.log("Script ready. Check the scenes in 2 Scenes, then render.")
                self.nb.select(self.tab_scenes)
        self.run_bg("Writing the script", self._write, done)

    def make_all(self):
        voice = self._easy_voice()

        def job():
            p = self._write()
            self.q.put(("call", lambda: self.set_project(p)))
            self._save_project_file(p)
            return self._render(p, voice)
        self.run_bg("Making your video", job, self._render_done)

    def _langs_text(self):
        langs = self.s.get("extra_languages") or []
        return (", ".join(langs) + " — translated and re-voiced, each in its own folder") if langs else \
            "only the video's own language"

    def pick_languages(self):
        from vid3d import tts
        win = tk.Toplevel(self)
        win.title("Also make the video in")
        ttk.Label(win, text="Each one is translated by the AI writer, read by a voice for that language and "
                            "rendered with the same scenes and pictures.", wraplength=420,
                  padding=(12, 10)).pack(anchor="w")
        grid = ttk.Frame(win, padding=(12, 0))
        grid.pack(fill="x")
        cur = set(self.s.get("extra_languages") or [])
        own = self.v["language"].get()
        vars_ = {}
        for n, lang in enumerate(l for l in tts.LANGUAGE_VOICES if l != own):
            vars_[lang] = tk.BooleanVar(value=lang in cur)
            ttk.Checkbutton(grid, text=lang, variable=vars_[lang]).grid(row=n // 3, column=n % 3, sticky="w",
                                                                         padx=6, pady=2)

        def ok():
            self.s["extra_languages"] = [l for l, v in vars_.items() if v.get()]
            self.langs_label.set(self._langs_text())
            self.save_settings()
            win.destroy()
        ttk.Button(win, text="✓ OK", style="Accent.TButton", command=ok).pack(pady=10)

    def quick_draft(self):
        """The whole video drawn in 2D at 720p: check the timing, voice and pictures in a fraction of the time.
        Uses the open project (or writes the script first, like Make my video)."""
        voice = self._easy_voice()
        if self.project and self.project.get("slides"):
            self.apply_slide(quiet=True)
            p = copy.deepcopy(self.project)
            self.run_bg("Making a quick 2D draft", lambda: self._render(p, voice, draft=True), self._render_done)
            return

        def job():
            p = self._write()
            self.q.put(("call", lambda: self.set_project(p)))
            self._save_project_file(p)
            return self._render(p, voice, draft=True)
        self.run_bg("Making a quick 2D draft", job, self._render_done)

    def render(self):
        if not self.project:
            messagebox.showinfo("3D Explainer", "Write a script first (or open a project).")
            return
        self.apply_slide(quiet=True)
        p = copy.deepcopy(self.project)
        voice = self._easy_voice()
        self.run_bg("Rendering", lambda: self._render(p, voice), self._render_done)

    def _render(self, p, voice=None, draft=False):
        from vid3d.pipeline import render_project, slugify
        from vid3d.script import finish
        finish(p["slides"], fix=False)
        s = dict(self.s)
        if draft:
            s.update(scene_style="2d", resolution="720p", quality="draft", make_thumbnail=False,
                     motion_blur=False, depth_of_field=False, review_pictures=False)
        if voice:
            s["voice"] = voice
        fmt = self.fmt.get()
        if fmt == "Long video only":
            s["make_shorts"] = False
        elif fmt == "Long video + Shorts":
            s["make_shorts"] = True
        if draft:
            s["make_shorts"] = False
        out = os.path.join(OUTPUT, slugify(p.get("title", "video")) + ("_draft" if draft else ""))
        res = render_project(p, s, out, self.log, self._prog, self._cancel,
                             review_pictures=self._review_pictures if s.get("review_pictures", True) else None,
                             review_scenes=self._review_scenes if s.get("review_scenes") and not draft else None)
        if res and not draft:
            res = self._other_languages(p, s, out, res)
        if res and s.get("clean_up", True):
            self._clean_after(p, out)
        return res

    def _clean_after(self, p, out):
        """The video is made: delete its downloaded photos and cached clips (the video and its files stay)."""
        from vid3d.pipeline import clean_up, forget_photo_files
        clean_up(out, self.log)
        forget_photo_files(p)
        try:   # the saved project shouldn't point at deleted photos either
            for pj in [os.path.join(out, "project.json")] + [os.path.join(out, d, "project.json")
                                                             for d in os.listdir(out)]:
                if os.path.isfile(pj):
                    with open(pj, encoding="utf-8") as f:
                        data = json.load(f)
                    with open(pj, "w", encoding="utf-8") as f:
                        json.dump(forget_photo_files(data), f, indent=2, ensure_ascii=False)
        except Exception:
            pass

    def free_space(self):
        """Render tab: delete the leftovers (photos, cached clips) of every render in the output folder."""
        from vid3d.pipeline import leftovers, clean_up, _tree_size
        if not os.path.isdir(OUTPUT):
            messagebox.showinfo("Free up space", "Nothing to clean up yet.", parent=self)
            return
        dirs = [os.path.join(OUTPUT, d) for d in os.listdir(OUTPUT) if os.path.isdir(os.path.join(OUTPUT, d))]
        size = sum(_tree_size(p) if os.path.isdir(p) else os.path.getsize(p) for d in dirs for p in leftovers(d))
        if size < 1048576:
            messagebox.showinfo("Free up space", "Nothing worth cleaning up — your videos are already tidy.",
                                parent=self)
            return
        if not messagebox.askyesno("Free up space", f"Delete {size / 1048576:.0f} MB of downloaded photos and "
                                   "cached clips from your past videos?\n\nYour videos, Shorts, subtitles, "
                                   "thumbnails and descriptions are kept. A video you render again just takes "
                                   "longer the first time.", parent=self):
            return

        def job():
            return sum(clean_up(d, self.log) for d in dirs)

        def done(n):
            self.log(f"Freed {n / 1048576:.0f} MB")
            messagebox.showinfo("Free up space", f"Freed {n / 1048576:.0f} MB.", parent=self)
        self.run_bg("Freeing up space", job, done)

    def _other_languages(self, p, s, out, res):
        """The same video in each extra language: translated by the AI writer, re-voiced, re-rendered (the
        scenes and pictures stay; nothing needs approving again)."""
        from vid3d import tts
        from vid3d.pipeline import render_project
        from vid3d.script import translate_project
        src = p.get("language") or s.get("language") or "English"
        langs = [l for l in (s.get("extra_languages") or []) if l != src and l in tts.LANGUAGE_VOICES]
        if not langs:
            return res
        res["languages"] = {}
        llm = self._llm()
        for lang in langs:
            if self.cancel_flag.is_set():
                break
            self.log(f"── {lang} version: translating…")
            try:
                p2 = translate_project(llm, p, lang, self.log, self._cancel)
            except Exception as e:
                self.log(f"  {lang} skipped: {str(e)[:160]}")
                continue
            s2 = dict(s, language=lang, voice=tts.LANGUAGE_VOICES[lang][0], review_pictures=False,
                      review_scenes=False, extra_languages=[], pronunciations={})
            out2 = os.path.join(out, lang)
            os.makedirs(out2, exist_ok=True)
            with open(os.path.join(out2, "project.json"), "w", encoding="utf-8") as f:
                json.dump(p2, f, ensure_ascii=False, indent=1)
            r2 = render_project(p2, s2, out2, self.log, self._prog, self._cancel)
            if r2:
                res["languages"][lang] = r2.get("video")
                self.log(f"  ✓ {lang}: {r2.get('video')}")
        return res

    def _render_done(self, res):
        if not res:
            return
        self.last_result = res
        n = len(res.get("shorts") or [])
        msg = f"✓ Done!  {os.path.basename(res['video'])}" + (f"  + {n} Shorts" if n else "")
        if res.get("languages"):
            msg += "  + " + ", ".join(res["languages"])
        self.status.set(msg)
        self.easy_step.set(msg)
        self.progress(1.0)

    def open_video(self):
        if self.last_result:
            open_path(self.last_result["video"])
        else:
            self.open_folder()

    def open_folder(self):
        p = os.path.dirname(self.last_result["video"]) if self.last_result else OUTPUT
        os.makedirs(p, exist_ok=True)
        open_path(p)

    def open_desc(self):
        if self.last_result:
            open_path(self.last_result["description"])
        else:
            messagebox.showinfo("YouTube description", "The description is written when a video is made.")

    def _speak(self, text, voice=None):
        settings = copy.deepcopy(self.collect())
        if voice:
            settings["voice"] = voice

        def work():
            from vid3d import tts
            out = os.path.join(tempfile.gettempdir(), "explainer3d_preview.wav")
            tts.preview(settings, text, out, self.log)
            return out
        self.run_bg("Making a voice preview", work, lambda p: p and play_wav(p))

    # ------------------------------------------------------------------ ideas
    def easy_idea(self):
        cached = getattr(self, "_easy_ideas", [])

        def work():
            import random
            if not cached:
                from vid3d import script
                cached.extend(script.suggest_topics(self._llm(), self.niche.get().strip(), 12, self.log,
                                                    self._cancel, self.fmt.get() == "Short only"))
            random.shuffle(cached)
            return cached.pop() if cached else None

        def done(idea):
            self._easy_ideas = cached
            if idea:
                self.easy_text.delete("1.0", "end")
                self.easy_text.insert("1.0", idea["title"])
                self._easy_detect()
        self.run_bg("Thinking of an idea", work, done)

    def suggest(self):
        niche = self.niche.get().strip() if hasattr(self, "niche") else ""

        def job():
            from vid3d import script
            return script.suggest_topics(self._llm(), niche[:120], 12, self.log, self._cancel,
                                         self.fmt.get() == "Short only")

        def done(topics):
            self._ideas = topics or []
            self.idea_list.delete(0, "end")
            for t in self._ideas:
                self.idea_list.insert("end", t["title"] + (f"  —  {t['hook']}" if t["hook"] else ""))
            self.nb.select(self.tab_script)
        self.run_bg("Suggesting topics", job, done)

    def _use_idea(self):
        sel = self.idea_list.curselection()
        if sel and sel[0] < len(self._ideas):
            self.own_script.set(False)
            self.easy_text.delete("1.0", "end")
            self.easy_text.insert("1.0", self._ideas[sel[0]]["title"])
            self._easy_detect()
            self.nb.select(self.tab_easy)

    def list_models(self):
        def job():
            from vid3d.script import Ollama
            llm = Ollama(self.s.get("ollama_url", "http://localhost:11434"))
            llm.ensure_running(self.log)
            return llm.list_models()

        def done(ms):
            self.model_box.configure(values=ms or [])
            self.log("Models: " + (", ".join(ms) if ms else "none yet (one downloads automatically)"))
        self.run_bg("Listing models", job, done)

    # ------------------------------------------------------------------ setup / updates / storyboard
    def check_setup(self):
        def job():
            import time
            from vid3d import ffmpeg_util, engine, lib3d
            from vid3d.script import Ollama
            from vid3d.frames import preview
            self.log("ffmpeg: " + ffmpeg_util.ffmpeg_exe())
            self.log("NVIDIA encoder: " + ("yes" if ffmpeg_util.nvenc_available() else "no (CPU encoding)"))
            self.log("Ollama: " + ("running" if Ollama(self.s.get("ollama_url")).is_up() else
                                   "not running (it starts when needed)"))
            engine.set_backend(self.s.get("renderer", "auto"))
            engine.BACKEND["failed"] = ""
            preview({"env": "studio", "objects": [{"model": "cube"}]}, None, 320, 180)
            t = time.time()
            preview({"env": "moon", "objects": [{"model": "lander"}, {"model": "astronaut", "where": "left"}]},
                    None, 960, 540)
            if engine.BACKEND["last"] == "gpu":
                self.log(f"3D drawing: graphics card ✓ {engine.BACKEND['info']} ({time.time() - t:.2f} s per frame)")
            else:
                self.log(f"3D drawing: CPU ({time.time() - t:.2f} s per frame)"
                         + (f" — graphics card not used: {engine.BACKEND['failed'][:200]}"
                            if engine.BACKEND["failed"] else ""))
            self.log(f"3D model library: {lib3d.count()} models  ·  CPU cores: {os.cpu_count()}")
            return True
        self.nb.select(self.tab_render)
        self.run_bg("Checking your setup", job)

    def check_updates(self, quiet=False):
        def job():
            from vid3d import updater
            new, changed = updater.check(REPO)
            if not changed:
                if not quiet:
                    self.log("You have the newest version.")
                return None
            return new

        def done(new):
            if not new:
                return
            if messagebox.askyesno("Update available", f"A new version is ready:\n\n{new.get('message', '')}\n\n"
                                                       "Update now? (the app restarts)"):
                def apply():
                    from vid3d import updater
                    updater.apply_update(REPO, log=self.log)
                    return True

                def restart(ok):
                    if ok:
                        self.save_settings()
                        from vid3d import updater
                        updater.restart()
                self.run_bg("Updating", apply, restart)
        self.run_bg("Checking for updates", job, done, quiet=quiet)

    def open_storyboard(self):
        if not self.project or not self.project.get("slides"):
            messagebox.showinfo("Storyboard", "Make or open a project first.")
            return
        self.apply_slide(quiet=True)
        proj = copy.deepcopy(self.project)

        def work():
            from vid3d import storyboard
            return storyboard.make(proj, self.s.get("theme", "Clean"), cols=4,
                                   progress=lambda x: self.progress(x, "Drawing the storyboard…"),
                                   cancel=self._cancel, vertical=proj.get("format") == "short")
        self.run_bg("Drawing the storyboard", work, lambda r: r and self._storyboard_window(*r, proj))

    def _storyboard_window(self, sheet, boxes, flagged, proj):
        from PIL import ImageTk
        win = tk.Toplevel(self)
        win.title(f"Storyboard — {proj.get('title', '')}")
        win.geometry(self._scaled(1180, 760))
        head = ttk.Frame(win, padding=(14, 12, 14, 6))
        head.pack(fill="x")
        n = len(proj.get("slides") or [])
        mins = sum(len((s.get("narration") or "").split()) for s in proj.get("slides") or []) / 150
        ttk.Label(head, text=f"{n} slides  ·  about {mins:.0f} min", style="H.TLabel").pack(side="left")
        ttk.Label(head, text=(f"   ⚠ {flagged} slide(s) flagged in orange" if flagged else "   ✓ nothing flagged")
                  + "   ·   click a slide to open it", foreground=theme.MUTED).pack(side="left")
        outer = ttk.Frame(win)
        outer.pack(fill="both", expand=True, padx=14, pady=(0, 14))
        cv = tk.Canvas(outer, highlightthickness=0, background=theme.SHEET_BG)
        sb = ttk.Scrollbar(outer, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        cv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        state = {"img": None, "scale": 1.0}

        def redraw(e=None):
            w = max(300, cv.winfo_width())
            k = min(1.0, w / sheet.width)
            state["scale"] = k
            im = sheet.resize((int(sheet.width * k), int(sheet.height * k)))
            state["img"] = ImageTk.PhotoImage(im)
            cv.delete("all")
            cv.create_image(0, 0, image=state["img"], anchor="nw")
            cv.configure(scrollregion=(0, 0, im.width, im.height))

        def click(e):
            x, y = cv.canvasx(e.x) / state["scale"], cv.canvasy(e.y) / state["scale"]
            for i, (x0, y0, x1, y1) in boxes:
                if x0 <= x <= x1 and y0 <= y <= y1:
                    self.slide_list.selection_clear(0, "end")
                    self.slide_list.selection_set(i)
                    self.slide_list.see(i)
                    self.show_slide()
                    self.nb.select(self.tab_scenes)
                    self.lift()
                    break
        cv.bind("<Configure>", redraw)
        cv.bind("<Button-1>", click)
        cv.bind("<MouseWheel>", lambda e: cv.yview_scroll(int(-e.delta / 120), "units"))

    # ------------------------------------------------------------------ pictures: review, swap, pick
    def _wait_for(self, show):
        """From a worker thread: open a window on the main thread and wait for its answer."""
        ev, box = threading.Event(), {}
        self.q.put(("call", lambda: show(box, ev)))
        while not ev.wait(0.25):
            if self.cancel_flag.is_set():
                return None
        return box.get("result")

    # ------------------------------------------------------------------ approve the scenes
    def _review_scenes(self, slides):
        return self._wait_for(lambda box, ev: self._scenes_window(slides, box, ev))

    def approve_scenes_now(self):
        """Scenes tab: go through every scene now (no render), keeping or redoing each one."""
        if not self.project or not self.project.get("slides"):
            messagebox.showinfo("3D Explainer", "Write a script first (or open a project).")
            return
        self.apply_slide(quiet=True)
        self._scenes_window(self.project["slides"], {}, threading.Event(), live=True)

    def _scenes_window(self, slides, box, ev, live=False):
        """Every slide's scene with a preview: keep it, ⟳ redo it with the AI writer, 🎲 try an offline idea,
        switch it to 2D or 3D, edit it, or go back to an earlier try. Redo as many times as you like; the video
        is made when you press 'Use these scenes'."""
        from PIL import ImageTk
        from vid3d import script as SCR
        from vid3d.flat.convert import plan_styles
        s = self.collect()
        title = (self.project or {}).get("title", "")
        win = tk.Toplevel(self)
        win.title("Approve the scenes")
        win.geometry(self._scaled(1240, 820))
        head = ttk.Frame(win, padding=(14, 12, 14, 6))
        head.pack(fill="x")
        ttk.Label(head, text=f"{len(slides)} scene(s)", style="H.TLabel").pack(side="left")
        ttk.Label(head, text="   ⟳ Redo asks the AI writer for a different scene, as often as you like · 🎲 Idea "
                             "works offline · ↶ goes back a try · Look picks 2D or 3D · ✎ edits it by hand",
                  foreground=theme.MUTED).pack(side="left")
        outer = ttk.Frame(win)
        outer.pack(fill="both", expand=True, padx=14)
        cv = tk.Canvas(outer, highlightthickness=0, background=theme.SHEET_BG)
        sb = ttk.Scrollbar(outer, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        cv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        inner = ttk.Frame(cv, padding=6)
        cv.create_window(0, 0, window=inner, anchor="nw")
        inner.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
        cv.bind("<MouseWheel>", lambda e: cv.yview_scroll(int(-e.delta / 120), "units"))
        cols, TW, TH = 3, 360, 203
        state = [{"history": [copy.deepcopy(sl.get("scene") or {})], "busy": False, "img": None, "ver": 0,
                  "note": ""} for sl in slides]
        widgets = {}
        llm_box = {}
        work = queue.Queue()
        alive = {"on": True}

        def look_of(k):
            return plan_styles(slides, s.get("scene_style", "3d"))[k]

        def draw_preview(k, ver):
            from vid3d.frames import preview, preview_2d
            sl = copy.deepcopy(slides[k])
            lk = look_of(k)
            if lk != "3d":
                return preview_2d(sl, lk, TW, TH, theme=s.get("theme", "Clean"),
                                  flat_theme=s.get("flat_theme", "Paper"), seed=k)
            return preview(sl.get("scene") or {}, sl, TW, TH, theme=s.get("theme", "Clean"), seed=k)

        def worker():
            while alive["on"]:
                try:
                    job = work.get(timeout=0.3)
                except queue.Empty:
                    continue
                try:
                    job()
                except Exception as e:  # never kill the worker over one slide
                    self.q.put(("call", lambda e=e: self.log(f"Scene preview failed: {str(e)[:120]}")))
        threading.Thread(target=worker, daemon=True).start()

        def want_preview(k):
            st = state[k]
            st["ver"] += 1
            ver = st["ver"]

            def job():
                img = draw_preview(k, ver)
                self.q.put(("call", lambda: show_preview(k, ver, img)))
            work.put(job)

        def show_preview(k, ver, img):
            if not alive["on"] or state[k]["ver"] != ver or k not in widgets:
                return
            state[k]["img"] = ImageTk.PhotoImage(img)
            widgets[k]["pic"].configure(image=state[k]["img"], text="")

        def set_scene(k, scene, note):
            slides[k]["scene"] = scene
            st = state[k]
            st["history"].append(copy.deepcopy(scene))
            st["busy"] = False
            st["note"] = note
            refresh(k)
            want_preview(k)

        def redo(k, offline=False):
            st = state[k]
            if st["busy"]:
                return
            st["busy"] = True
            st["note"] = "🎲 Thinking of another idea…" if offline else "⟳ Asking the AI writer for a new scene…"
            refresh(k)
            tried = list(st["history"])
            sl = copy.deepcopy(slides[k])

            def job():
                llm = None
                if not offline:
                    if "llm" not in llm_box:
                        try:
                            llm_box["llm"] = self._llm()
                        except Exception:
                            llm_box["llm"] = None
                    llm = llm_box["llm"]
                try:
                    sc = SCR.redo_scene(llm, sl, title, tried) if not offline else SCR.another_idea(sl, tried)
                    how = "AI writer" if (llm is not None and not offline) else "offline idea"
                except Exception as e:
                    sc, how = SCR.another_idea(sl, tried), f"offline idea ({str(e)[:40]})"
                self.q.put(("call", lambda: set_scene(k, sc, f"Try {len(tried) + 1} · {how}")))
            threading.Thread(target=job, daemon=True).start()

        def undo(k):
            st = state[k]
            if len(st["history"]) < 2 or st["busy"]:
                return
            st["history"].pop()
            slides[k]["scene"] = copy.deepcopy(st["history"][-1])
            st["note"] = f"Back to try {len(st['history'])}"
            refresh(k)
            want_preview(k)

        def set_look(k, val):
            lk = {"2D": "2d", "3D": "3d"}.get(val, "")
            if lk:
                slides[k]["look"] = lk
            else:
                slides[k].pop("look", None)
            want_preview(k)

        def edit(k):
            ed = tk.Toplevel(win)
            ed.title(f"Scene {k + 1}")
            txt = tk.Text(ed, width=70, height=22, font=(theme.MONO, 10))
            txt.pack(fill="both", expand=True, padx=8, pady=8)
            txt.insert("1.0", json.dumps(slides[k].get("scene") or {}, indent=2, ensure_ascii=False))

            def save():
                try:
                    sc = json.loads(txt.get("1.0", "end"))
                except json.JSONDecodeError as e:
                    messagebox.showerror("Scene", f"That isn't valid JSON: {e}", parent=ed)
                    return
                ed.destroy()
                set_scene(k, sc, f"Try {len(state[k]['history']) + 1} · edited by you")
            ttk.Button(ed, text="✓ Save", style="Accent.TButton", command=save).pack(pady=(0, 8))

        def refresh(k):
            if k not in widgets:
                return
            st, w = state[k], widgets[k]
            busy = st["busy"]
            for b in (w["redo"], w["idea"], w["edit"]):
                b.configure(state="disabled" if busy else "normal")
            w["undo"].configure(state="normal" if len(st["history"]) > 1 and not busy else "disabled")
            sc = slides[k].get("scene") or {}
            objs = ", ".join(str(o.get("model") if isinstance(o, dict) else o) for o in (sc.get("objects") or []))[:60]
            w["what"].configure(text=f"{sc.get('type', 'world')}" + (f" · {sc.get('env')}" if sc.get("env") else "")
                                + (f" · {objs}" if objs else ""))
            w["note"].configure(text=st["note"] or f"Try {len(st['history'])}")

        for k, sl in enumerate(slides):
            r, c = divmod(k, cols)
            fr = ttk.Frame(inner, padding=8)
            fr.grid(row=r, column=c, sticky="nsew", padx=6, pady=6)
            pic = ttk.Label(fr, text="drawing…", width=44, anchor="center")
            pic.pack(anchor="w")
            ttk.Label(fr, text=f"Slide {k + 1} · {sl.get('caption', '')[:44]}",
                      font=(theme.FAMILY, 10, "bold")).pack(anchor="w", pady=(6, 0))
            ttk.Label(fr, text=(sl.get("narration") or "")[:150], foreground=theme.MUTED,
                      wraplength=350).pack(anchor="w")
            what = ttk.Label(fr, text="", wraplength=350)
            what.pack(anchor="w")
            note = ttk.Label(fr, text="", foreground=theme.OK)
            note.pack(anchor="w")
            row = ttk.Frame(fr)
            row.pack(anchor="w", pady=(6, 0))
            b_redo = ttk.Button(row, text="⟳ Redo", style="Small.TButton", command=lambda k=k: redo(k))
            b_redo.pack(side="left")
            b_idea = ttk.Button(row, text="🎲 Idea", style="Small.TButton", command=lambda k=k: redo(k, True))
            b_idea.pack(side="left", padx=4)
            b_undo = ttk.Button(row, text="↶", width=3, style="Small.TButton", command=lambda k=k: undo(k))
            b_undo.pack(side="left")
            b_edit = ttk.Button(row, text="✎", width=3, style="Small.TButton", command=lambda k=k: edit(k))
            b_edit.pack(side="left", padx=4)
            lv = tk.StringVar(value={"2d": "2D", "3d": "3D"}.get(str(sl.get("look") or ""), "Auto"))
            cb = ttk.Combobox(row, textvariable=lv, values=["Auto", "3D", "2D"], state="readonly", width=5)
            cb.pack(side="left", padx=(6, 0))
            cb.bind("<<ComboboxSelected>>", lambda e, k=k, lv=lv: set_look(k, lv.get()))
            widgets[k] = {"pic": pic, "what": what, "note": note, "redo": b_redo, "idea": b_idea, "undo": b_undo,
                          "edit": b_edit}
            refresh(k)
            want_preview(k)

        def finish(result):
            alive["on"] = False
            if result is not None and self.project and self.project.get("slides") is not slides:
                mine = self.project.get("slides") or []
                if len(mine) == len(slides):   # keep the approved scenes in your project too
                    for a, b in zip(mine, slides):
                        a["scene"] = copy.deepcopy(b.get("scene"))
                        if b.get("look"):
                            a["look"] = b["look"]
                        else:
                            a.pop("look", None)
            if result is not None:
                try:
                    self.refresh_list()
                    if self.sel is not None:
                        self.show_slide()
                except Exception:
                    pass
            box["result"] = result
            win.destroy()
            ev.set()

        bar = ttk.Frame(win, padding=12)
        bar.pack(fill="x")
        ttk.Button(bar, text="✓ Done" if live else "🎬  Use these scenes", style="Accent.TButton",
                   command=lambda: finish(slides)).pack(side="right")
        if not live:
            ttk.Button(bar, text="Cancel the video", command=lambda: finish(None)).pack(side="right", padx=8)
        win.protocol("WM_DELETE_WINDOW", lambda: finish(slides if live else None))

    def _review_pictures(self, items, swap, choices=None, free=None):
        return self._wait_for(lambda box, ev: self._pictures_window(items, swap, box, ev, choices, free))

    def _choices_here(self, q, item=None, cancel=None, progress=None):
        from vid3d.pipeline import picture_choices, slugify
        out = os.path.join(OUTPUT, slugify((self.project or {}).get("title", "video")))
        return picture_choices(q, self.collect(), out, item, cancel, progress)

    def _own_picture_candidate(self, parent=None):
        """Pick a picture file from this computer: a picture dict for the review window / a slide, or None."""
        p = filedialog.askopenfilename(parent=parent or self, title="A picture for this slide",
                                       filetypes=[("Pictures", "*.jpg *.jpeg *.png *.webp *.bmp"),
                                                  ("All files", "*.*")])
        if not p:
            return None
        try:
            from PIL import Image
            with Image.open(p) as im:
                im.verify()
        except Exception:
            messagebox.showerror("Picture", "That file isn't a picture this app can read.", parent=parent or self)
            return None
        name = os.path.splitext(os.path.basename(p))[0].replace("_", " ").replace("-", " ")
        return {"path": p, "credit": "", "page": "", "short": "Your own picture", "source": "Your computer",
                "caption": name[:60], "license": "your own", "query": name[:60], "about": name}

    def own_picture(self):
        """Scenes tab: a picture from this computer on the selected slide."""
        i = self.sel
        if i is None or not self.project:
            return
        c = self._own_picture_candidate()
        if not c:
            return
        self.apply_slide(quiet=True)
        sl = self.project["slides"][i]
        sl["photo"] = {"query": c["query"], "_path": c["path"], "_credit": "", "_page": "", "_caption": c["caption"],
                       "_kind": "own"}
        sl["photo_query"] = c["query"]
        self.show_slide()
        self.refresh_list()
        self.slide_list.selection_set(i)

    def find_picture(self):
        """Scenes tab: the picture window, on this slide (every other slide is there too)."""
        i = self.sel
        if i is None or not self.project:
            return
        self.apply_slide(quiet=True)
        from vid3d.pipeline import review_items
        from vid3d.commons import slide_busy
        slides = self.project["slides"]
        topic = self.project.get("topic") or self.project.get("title", "")
        items = review_items(slides, topic)
        photos = self.collect().get("scene_style") == "photos"
        free = [{"slide": k, "headline": sl.get("caption", ""), "narration": sl.get("narration", ""),
                 "query": sl.get("photo_query") or sl.get("caption", ""), "topic": topic, "tried": []}
                for k, sl in enumerate(slides) if photos or not slide_busy(sl) or k == i]
        for x in items + free:
            x["multi"] = photos
        if self.e_photo.get().strip():
            for f in free + items:
                if f["slide"] == i:
                    f["query"] = self.e_photo.get().strip()

        def done(out):
            if out is None:
                return
            from vid3d.pipeline import apply_review
            apply_review(slides, out, self.collect())
            for it in out:
                if it.get("action") != "remove" and it.get("path") and not it.get("part"):
                    slides[it["slide"]]["photo_query"] = it.get("query", "")
            self.show_slide()
            self.refresh_list()
            self.slide_list.selection_set(i)

        def swap(item):
            from vid3d.pipeline import swap_picture, slugify
            return swap_picture(item, self.collect(), os.path.join(OUTPUT, slugify(self.project.get("title",
                                                                                                    "video"))))
        self._picture_review(items, free, swap, self._choices_here, done, live=True, focus=i)

    def _pictures_window(self, items, swap, box, ev, choices=None, free=None):
        """Before a render: every real picture (and every slide that could have one) in one window."""
        def done(result):
            box["result"] = result
            ev.set()
        self._picture_review(items, free or [], swap, choices, done, live=False)

    def _picture_review(self, items, free, swap, choices, on_done, live=False, focus=None):
        """One window for the pictures: slides on the left (thumbnail + status), the selected slide on the right
        with a big preview, what the slide says, the picture's source and license, Keep / No picture / Next
        result, and a search box whose results show right there (click one to use it).
        Keys: ↑ ↓ change slide · Enter keep + next · Delete no picture + next · Ctrl+F search.
        on_done(list of items) or on_done(None) when cancelled."""
        from PIL import Image, ImageTk
        win = tk.Toplevel(self)
        win.title("Pictures")
        win.geometry(self._scaled(1320, 860))
        win.minsize(self._px(1000), self._px(640))
        # every slide that has a picture or could get one, in slide order
        entries = [dict(it) for it in items]
        have = {e["slide"] for e in entries}
        entries += [dict(f, action="none") for f in free if f["slide"] not in have]
        multi = any(e.get("multi") for e in entries)   # Photos only: a slide can have several photos
        entries.sort(key=lambda e: (e["slide"], e.get("part") or 0))
        for e in entries:
            e.setdefault("action", "keep" if e.get("path") else "none")
            e["_orig"] = e.get("path")
        if not entries:
            messagebox.showinfo("Pictures", "No slide in this video can take a picture (charts and diagrams fill "
                                            "them).", parent=win)
            win.destroy()
            on_done([] if not live else None)
            return
        imgs = {}
        sel = {"k": 0}
        if focus is not None:
            sel["k"] = next((k for k, e in enumerate(entries) if e["slide"] == focus), 0)

        def photo(path, size, faded=False):
            key = (path, size, faded)
            if key not in imgs:
                try:
                    im = Image.open(path).convert("RGB")
                    im.thumbnail(size)
                    if faded:
                        im = Image.blend(im, Image.new("RGB", im.size, "#777777"), 0.7)
                    imgs[key] = ImageTk.PhotoImage(im)
                except Exception:
                    imgs[key] = None
            return imgs[key]

        # ---------------- header
        head = ttk.Frame(win, padding=(16, 12, 16, 6))
        head.pack(fill="x")
        ttk.Label(head, text="Pictures", style="H.TLabel").pack(side="left")
        counts = tk.StringVar()
        ttk.Label(head, textvariable=counts, foreground=theme.MUTED).pack(side="left", padx=12)
        ttk.Label(head, text="All free for monetized videos  ·  ↑↓ slides · Enter keep · Delete no picture",
                  foreground=theme.MUTED).pack(side="right")
        body = ttk.Frame(win, padding=(16, 0, 16, 0))
        body.pack(fill="both", expand=True)

        # ---------------- left: the slides
        left = ttk.Frame(body, width=self._px(330))
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        ttk.Button(left, text="＋  Add a photo", style="Accent.TButton",
                   command=lambda: add_photo()).pack(fill="x", padx=(0, 6), pady=(0, 2))
        ttk.Label(left, text="Pick a slide, then search and click a photo to add it. Drag any search result (or "
                        "a slide's photo) onto another slide here to put it there.", foreground=theme.MUTED,
                  font=(theme.FAMILY, 9), wraplength=self._px(310), justify="left").pack(anchor="w", pady=(0, 6))
        lcv = tk.Canvas(left, highlightthickness=0, background=theme.SHEET_BG)
        lsb = ttk.Scrollbar(left, orient="vertical", command=lcv.yview)
        lcv.configure(yscrollcommand=lsb.set)
        lsb.pack(side="right", fill="y")
        lcv.pack(side="left", fill="both", expand=True)
        lst = tk.Frame(lcv, background=theme.SHEET_BG)
        lcv.create_window(0, 0, window=lst, anchor="nw")
        lst.bind("<Configure>", lambda e: lcv.configure(scrollregion=lcv.bbox("all")))
        rows = []

        def status_of(e):
            if e.get("_busy"):
                return "⏳ looking…", theme.MUTED
            if e["action"] == "remove" or (e["action"] == "none" and not e.get("path")):
                return ("✕ no picture" if e.get("_orig") or e["action"] == "remove" else "no picture yet"), theme.OFF
            if e.get("path") and e.get("path") != e.get("_orig"):
                return "★ new pick", theme.ACCENT
            return "✓ keep", theme.OK

        def part_count(slide):
            return sum(1 for x in entries if x["slide"] == slide)

        def draw_row(k):
            e = entries[k]
            fr = rows[k]
            for w in fr.winfo_children():
                w.destroy()
            on = k == sel["k"]
            bg = theme.ACCENT_SOFT if on else theme.SURFACE
            fr.configure(background=bg, highlightbackground=theme.ACCENT if on else theme.BORDER)
            off = e["action"] == "remove" or not e.get("path")
            im = photo(e["path"], (96, 60), off) if e.get("path") else None
            box_ = tk.Frame(fr, background=theme.SHEET_BG, width=96, height=60)
            box_.grid(row=0, column=0, rowspan=2, padx=(6, 8), pady=6)
            box_.pack_propagate(False)
            tk.Label(box_, image=im or "", text="" if im else "no picture", background=theme.SHEET_BG,
                     foreground=theme.MUTED, font=(theme.FAMILY, 8)).pack(expand=True)
            hl = e.get("headline") or ""
            num = f"{e['slide'] + 1}" + (chr(ord("a") + (e.get("part") or 0)) if part_count(e["slide"]) > 1 else "")
            tk.Label(fr, text=f"{num}. {hl[:27] + ('…' if len(hl) > 27 else '')}", background=bg,
                     foreground=theme.TEXT, font=(theme.FAMILY, 10, "bold"), anchor="w").grid(row=0, column=1,
                                                                                              sticky="sw")
            st, col = status_of(e)
            tk.Label(fr, text=st, background=bg, foreground=col, font=(theme.FAMILY, 9), anchor="w").grid(
                row=1, column=1, sticky="nw")
            for w in [fr, box_] + fr.winfo_children() + box_.winfo_children():
                bind_drag(w, "row", k)

        for k in range(len(entries)):
            fr = tk.Frame(lst, background=theme.SURFACE, highlightthickness=1, cursor="hand2")
            fr.pack(fill="x", padx=(0, 6), pady=3)
            fr.columnconfigure(1, weight=1)
            rows.append(fr)

        # ---------------- right: the selected slide
        right = ttk.Frame(body, padding=(18, 0, 0, 0))
        right.pack(side="left", fill="both", expand=True)
        title = tk.StringVar()
        ttk.Label(right, textvariable=title, style="H.TLabel").pack(anchor="w")
        says = tk.StringVar()
        ttk.Label(right, textvariable=says, foreground=theme.MUTED, wraplength=self._px(900),
                  justify="left").pack(anchor="w", pady=(2, 8))
        big = tk.Label(right, background=theme.SHEET_BG, foreground=theme.MUTED, font=(theme.FAMILY, 11),
                       height=1)
        big.pack(fill="x")
        add_btn = ttk.Button(right, text="🔎  Find a photo to add to this slide", style="Accent.TButton",
                             command=lambda: (ent.focus_set(), search()))
        info = tk.StringVar()
        il = ttk.Frame(right)
        il.pack(fill="x", pady=(6, 0))
        ttk.Label(il, textvariable=info, foreground=theme.MUTED, wraplength=self._px(760), justify="left").pack(
            side="left")
        lic_btn = ttk.Button(il, text="License page ↗", style="Small.TButton")
        acts = ttk.Frame(right)
        acts.pack(fill="x", pady=(10, 0))
        b_keep = ttk.Button(acts, text="✓ Keep", style="Accent.TButton", command=lambda: act("keep"))
        b_keep.pack(side="left")
        b_none = ttk.Button(acts, text="✕ No picture", command=lambda: act("remove"))
        b_none.pack(side="left", padx=8)
        b_next = ttk.Button(acts, text="⟳ Next result", command=lambda: next_result())
        b_next.pack(side="left")
        ttk.Button(acts, text="▶", width=3, command=lambda: move(1)).pack(side="right")
        ttk.Button(acts, text="◀", width=3, command=lambda: move(-1)).pack(side="right", padx=4)
        note = tk.StringVar()
        ttk.Label(right, textvariable=note, foreground=theme.OFF).pack(anchor="w", pady=(4, 0))

        # search, with its results right here
        sf = ttk.Frame(right)
        sf.pack(fill="x", pady=(10, 4))
        ttk.Label(sf, text="Search for a photo", font=(theme.FAMILY, 10, "bold")).pack(side="left")
        q = tk.StringVar()
        ent = ttk.Entry(sf, textvariable=q)
        ent.pack(side="left", fill="x", expand=True, padx=8)
        b_search = ttk.Button(sf, text="🔎 Search", command=lambda: search())
        b_search.pack(side="left")
        ttk.Button(sf, text="📁 My picture…", command=lambda: own_picture()).pack(side="left", padx=(6, 0))
        sstat = tk.StringVar()
        ttk.Label(right, textvariable=sstat, foreground=theme.MUTED).pack(anchor="w")
        rwrap = ttk.Frame(right)
        rwrap.pack(fill="both", expand=True, pady=(4, 0))
        rcv = tk.Canvas(rwrap, highlightthickness=0, background=theme.BG, height=1)
        rsb = ttk.Scrollbar(rwrap, orient="vertical", command=rcv.yview)
        rcv.configure(yscrollcommand=rsb.set)
        rsb.pack(side="right", fill="y")
        rcv.pack(side="left", fill="both", expand=True)
        res = ttk.Frame(rcv)
        rcv.create_window(0, 0, window=res, anchor="nw")
        res.bind("<Configure>", lambda e: rcv.configure(scrollregion=rcv.bbox("all")))
        for wdg in (rcv, res):
            wdg.bind("<MouseWheel>", lambda e: rcv.yview_scroll(int(-e.delta / 120), "units"))
            wdg.bind("<Button-4>", lambda e: rcv.yview_scroll(-2, "units"))
            wdg.bind("<Button-5>", lambda e: rcv.yview_scroll(2, "units"))
        busy = {"search": False}

        def update_counts():
            kept = sum(1 for e in entries if e["action"] != "remove" and e.get("path"))
            new = sum(1 for e in entries if e.get("path") and e.get("path") != e.get("_orig")
                      and e["action"] != "remove")
            gone = sum(1 for e in entries if e.get("_orig") and (e["action"] == "remove" or not e.get("path")))
            counts.set(f"{kept} picture(s) in the video" + (f" · {new} new" if new else "")
                       + (f" · {gone} taken out" if gone else ""))
            go_btn.configure(text=("✓ Done" if live else "🎬  Use these pictures") + f"  ({kept})")

        def show_results(found):
            for w in res.winfo_children():
                w.destroy()
            rcv.yview_moveto(0)
            e = entries[sel["k"]]
            if found is None:
                return
            if not found:
                ttk.Label(res, text="Nothing free found for those words. Try simpler words: a name, a place, an "
                                    "object.", foreground=theme.MUTED).grid(row=0, column=0, sticky="w")
                return
            for n, c in enumerate(found[:8]):
                r, col = divmod(n, 4)
                card = tk.Frame(res, background=theme.SURFACE, highlightthickness=1,
                                highlightbackground=theme.ACCENT if c.get("path") == e.get("path") else theme.BORDER,
                                cursor="hand2")
                card.grid(row=r, column=col, padx=4, pady=4, sticky="n")
                im = photo(c["path"], (200, 120))
                pic = tk.Label(card, image=im, background=theme.SURFACE) if im else tk.Label(
                    card, text="(can't show)", background=theme.SURFACE)
                pic.pack(padx=4, pady=(4, 2))
                tk.Label(card, text=(c.get("caption") or c.get("source") or "")[:34], background=theme.SURFACE,
                         foreground=theme.TEXT, font=(theme.FAMILY, 9)).pack(anchor="w", padx=6)
                tk.Label(card, text=c.get("source", ""), background=theme.SURFACE, foreground=theme.MUTED,
                         font=(theme.FAMILY, 8)).pack(anchor="w", padx=6, pady=(0, 4))
                if c.get("warn"):
                    tk.Label(card, text="ⓘ ads may be limited outside this topic", background=theme.SURFACE,
                             foreground=theme.OFF, font=(theme.FAMILY, 8)).pack(anchor="w", padx=6, pady=(0, 4))
                for w in [card] + card.winfo_children():
                    bind_drag(w, "result", c)

        def show():
            k = sel["k"]
            e = entries[k]
            pc = part_count(e["slide"])
            title.set(f"Slide {e['slide'] + 1} of the video" + (f" · photo {(e.get('part') or 0) + 1} of {pc}"
                                                                 if pc > 1 else "") + f" · {e.get('headline') or ''}")
            says.set("It says: “" + (e.get("narration") or "")[:240] + ("…”" if len(e.get("narration") or "") > 240
                                                                        else "”"))
            off = e["action"] == "remove" or not e.get("path")
            im = photo(e["path"], (self._px(620), self._px(300)), off) if e.get("path") else None
            if im:
                big.configure(image=im, text="", height=0)
            else:
                big.configure(image="", text="No photo on this slide — it stays a 3D scene.\nType what it "
                                              "should show below, or press the button.", height=7)
            if not e.get("path") or e["action"] == "remove":
                add_btn.pack(after=big, anchor="w", pady=(8, 0))
            else:
                add_btn.pack_forget()
            if e.get("path"):
                info.set(" · ".join(x for x in (e.get("caption"), e.get("short") or e.get("credit"),
                                                 e.get("source")) if x))
                if e.get("page"):
                    lic_btn.configure(command=lambda u=e["page"]: webbrowser.open(u))
                    lic_btn.pack(side="left", padx=8)
                else:
                    lic_btn.pack_forget()
            else:
                info.set("")
                lic_btn.pack_forget()
            b_keep.configure(state="normal" if e.get("path") and not e.get("_busy") else "disabled")
            b_none.configure(state="normal" if not e.get("_busy") else "disabled")
            b_next.configure(state="normal" if (e.get("query") or e.get("headline")) and not e.get("_busy")
                             else "disabled")
            note.set(e.get("_note") or (e.get("warn", "") if e.get("path") and e["action"] != "remove" else ""))
            q.set(e.get("query") or e.get("headline") or "")
            show_results(e.get("_results"))
            sstat.set(e.get("_sstat", "" if e.get("_results") is None else ""))
            update_counts()

        def select(k):
            old = sel["k"]
            sel["k"] = max(0, min(len(entries) - 1, k))
            draw_row(old)
            draw_row(sel["k"])
            show()
            y = rows[sel["k"]].winfo_y()
            h = lst.winfo_height() or 1
            lcv.yview_moveto(max(0.0, (y - 120) / h))

        def move(d):
            select(sel["k"] + d)

        def act(a, advance=True):
            e = entries[sel["k"]]
            if e.get("_busy"):
                return
            if a == "keep" and not e.get("path"):
                return
            e["action"] = a
            e.pop("_note", None)
            draw_row(sel["k"])
            show()
            if advance and sel["k"] < len(entries) - 1:
                move(1)

        def use(c, k=None):
            k = sel["k"] if k is None else k
            e = entries[k]
            keep_keys = ("slide", "part", "multi", "headline", "narration", "topic", "_orig", "_results")
            entries[k] = dict({x: e[x] for x in keep_keys if x in e}, **{x: v for x, v in c.items()
                                                                  if x not in keep_keys + ("action",)
                                                                  and not x.startswith("_")}, action="keep")
            entries[k]["tried"] = list(set((e.get("tried") or []) + [c.get("page", "")]))
            draw_row(k)
            if sel["k"] == k:
                show()

        # ---------------- drag and drop: results (or a slide's photo) onto any slide in the list
        KEEP = ("slide", "part", "multi", "headline", "narration", "topic", "_orig", "_results", "_sstat")

        def has_pic(e):
            return bool(e.get("path")) and e["action"] != "remove"

        def picture_of(e):
            return {x: v for x, v in e.items() if x not in KEEP + ("action", "tried") and not x.startswith("_")}

        def clear(k, note=""):
            e = entries[k]
            entries[k] = dict({x: e[x] for x in KEEP if x in e}, action="none", query=e.get("query"),
                              tried=e.get("tried") or [])
            if note:
                entries[k]["_note"] = note

        def label_of(k):
            e = entries[k]
            return f"slide {e['slide'] + 1}" + (chr(ord("a") + (e.get("part") or 0))
                                                if part_count(e["slide"]) > 1 else "")

        def drop_result(c, k):
            """A search result dropped on slide k: it goes there. The same photo is never on two slides: if it
            was already on another one, it moves."""
            if entries[k].get("_busy"):
                return
            for j, x in enumerate(entries):
                if j != k and has_pic(x) and x.get("path") == c.get("path"):
                    clear(j, f"Its photo moved to {label_of(k)}.")
                    draw_row(j)
            use(c, k)
            entries[k].pop("_note", None)
            sstat.set(f"✓ Added to {label_of(k)}: {entries[k].get('headline') or ''}"[:120])

        def drop_row(src, k):
            """A slide's photo dropped on another slide: the two swap (or it moves when that slide has none)."""
            if src == k or entries[src].get("_busy") or entries[k].get("_busy") or not has_pic(entries[src]):
                return
            pa = picture_of(entries[src])
            pb = picture_of(entries[k]) if has_pic(entries[k]) else None
            use(pa, k)
            if pb:
                use(pb, src)
            else:
                clear(src, f"Its photo moved to {label_of(k)}.")
            for j in (src, k):
                entries[j].pop("_note", None) if j == k else None
                draw_row(j)
            show()
            sstat.set(f"✓ {'Swapped' if pb else 'Moved'}: {label_of(src)} ↔ {label_of(k)}" if pb else
                      f"✓ Moved the photo from {label_of(src)} to {label_of(k)}")

        drag = {"kind": None, "what": None, "x": 0, "y": 0, "on": False, "ghost": None, "over": None}

        def row_at(xr, yr):
            w = win.winfo_containing(xr, yr)
            for _ in range(40):
                if w is None:
                    break
                if w in rows:
                    return rows.index(w)
                if w is big:
                    return sel["k"]
                w = getattr(w, "master", None)
            return None

        def hover(k):
            old = drag["over"]
            if old == k:
                return
            if old is not None and old < len(rows) and rows[old].winfo_exists():
                rows[old].configure(highlightthickness=1,
                                    highlightbackground=theme.ACCENT if old == sel["k"] else theme.BORDER)
            if k is not None:
                rows[k].configure(highlightthickness=3, highlightbackground=theme.ACCENT)
            drag["over"] = k

        def press(ev, kind, what):
            drag.update(kind=kind, what=what, x=ev.x_root, y=ev.y_root, on=False, over=None)

        def motion(ev):
            if drag["kind"] is None:
                return
            if not drag["on"]:
                if abs(ev.x_root - drag["x"]) + abs(ev.y_root - drag["y"]) < 8:
                    return
                if drag["kind"] == "row" and not has_pic(entries[drag["what"]]):
                    return  # nothing to carry
                drag["on"] = True
                path = drag["what"]["path"] if drag["kind"] == "result" else entries[drag["what"]]["path"]
                g = tk.Toplevel(win)
                g.overrideredirect(True)
                try:
                    g.attributes("-alpha", 0.85)
                    g.attributes("-topmost", True)
                except Exception:
                    pass
                im = photo(path, (140, 90))
                tk.Label(g, image=im or "", text="" if im else "photo", background=theme.ACCENT,
                         borderwidth=2, relief="solid").pack()
                drag["ghost"] = g
                win.configure(cursor="fleur")
            drag["ghost"].geometry(f"+{ev.x_root + 16}+{ev.y_root + 12}")
            hover(row_at(ev.x_root, ev.y_root))
            ly = ev.y_root - lcv.winfo_rooty()
            if 0 <= ev.x_root - lcv.winfo_rootx() <= lcv.winfo_width() + 30:
                if ly < 40:
                    lcv.yview_scroll(-1, "units")
                elif ly > lcv.winfo_height() - 40:
                    lcv.yview_scroll(1, "units")

        def release(ev):
            kind, what, was = drag["kind"], drag["what"], drag["on"]
            target = row_at(ev.x_root, ev.y_root) if was else None
            if drag["ghost"] is not None:
                drag["ghost"].destroy()
            hover(None)
            drag.update(kind=None, what=None, on=False, ghost=None)
            win.configure(cursor="")
            if kind is None:
                return
            if not was:  # a plain click
                if kind == "result":
                    use(what)
                else:
                    select(what)
                return
            if target is None:
                return
            if kind == "result":
                drop_result(what, target)
            else:
                drop_row(what, target)
            update_counts()

        def bind_drag(w, kind, what):
            w.bind("<ButtonPress-1>", lambda ev: press(ev, kind, what))
            w.bind("<B1-Motion>", motion)
            w.bind("<ButtonRelease-1>", release)

        bind_drag(big, "row", None)
        big.bind("<ButtonPress-1>", lambda ev: press(ev, "row", sel["k"]))

        def own_picture():
            """Any picture from your computer, for the slide shown (you decide whether you may use it)."""
            c = self._own_picture_candidate(win)
            if c:
                use(c)
                sstat.set(f"✓ Your picture is on {label_of(sel['k'])}. Drag it to another slide if it fits better.")

        def add_photo():
            """Jump to the next slide without a photo (from the one shown) and search for it."""
            n = len(entries)
            order = [(sel["k"] + d) % n for d in range(n)]
            k = next((j for j in order if not entries[j].get("path") or entries[j]["action"] == "remove"), None)
            if k is None and multi:
                # every slide has a photo: add one more to the slide shown (it changes partway through)
                cur = entries[sel["k"]]
                last = max((j for j, x in enumerate(entries) if x["slide"] == cur["slide"]))
                new = {x: cur.get(x) for x in ("slide", "headline", "narration", "topic", "query", "multi")}
                new.update(part=max((x.get("part") or 0) for x in entries if x["slide"] == cur["slide"]) + 1,
                           action="none", tried=[], _orig=None, _results=None)
                entries.insert(last + 1, new)
                fr_ = tk.Frame(lst, background=theme.SURFACE, highlightthickness=1, cursor="hand2")
                fr_.columnconfigure(1, weight=1)
                rows.insert(last + 1, fr_)
                for w in lst.winfo_children():
                    w.pack_forget()
                for w in rows:
                    w.pack(fill="x", padx=(0, 6), pady=3)
                for j in range(len(entries)):
                    draw_row(j)
                k = last + 1
            elif k is None:
                messagebox.showinfo("Add a photo", "Every slide that can take a photo has one. Pick a slide and "
                                                   "search to swap its photo.", parent=win)
                return
            select(k)
            ent.focus_set()
            ent.select_range(0, "end")
            if entries[k].get("_results") is None:
                search()

        def next_result():
            k = sel["k"]
            e = entries[k]
            if e.get("_busy") or swap is None:
                return
            e["_busy"] = True
            e.pop("_note", None)
            draw_row(k)
            show()
            src = dict(e, query=e.get("query") or e.get("headline") or "")

            def work():
                try:
                    new = swap(src)
                except Exception:
                    new = None

                def done():
                    if not win.winfo_exists():
                        return
                    e.pop("_busy", None)
                    if new:
                        use(dict(new), k)
                    else:
                        e["_note"] = "No other free photo found for this search — try your own words below."
                        draw_row(k)
                        if sel["k"] == k:
                            show()
                self.q.put(("call", done))
            threading.Thread(target=work, daemon=True).start()

        def search(*a):
            k = sel["k"]
            e = entries[k]
            words = q.get().strip()
            if busy["search"] or not words or choices is None:
                return
            busy["search"] = True
            e["query"] = words
            e["_results"] = None
            show_results(None)
            sstat.set("Searching every picture source… (up to a minute)")
            b_search.configure(state="disabled")

            def say(m):
                self.q.put(("call", lambda: win.winfo_exists() and sel["k"] == k and sstat.set(m)))

            def work():
                err = ""
                try:
                    found = choices(words, e, cancel=lambda: not win.winfo_exists(), progress=say)
                except Exception as ex:
                    found, err = [], str(ex)

                def done():
                    busy["search"] = False
                    if not win.winfo_exists():
                        return
                    b_search.configure(state="normal")
                    e["_results"] = found
                    e["_sstat"] = (f"{len(found)} free photo(s) for “{words}” — click one to "
                                   + ("use it instead" if e.get("path") and e["action"] != "remove" else "add it")
                                   + ", or drag it onto any slide on the left"
                                   if not err else f"Search failed: {err[:80]}")
                    if sel["k"] == k:
                        sstat.set(e["_sstat"])
                        show_results(found)
                self.q.put(("call", done))
            threading.Thread(target=work, daemon=True).start()
        ent.bind("<Return>", search)

        # ---------------- bottom bar
        bar = ttk.Frame(win, padding=(16, 10))
        bar.pack(fill="x", side="bottom")

        def finish(ok):
            if ok and any(e.get("_busy") for e in entries):
                messagebox.showinfo("Pictures", "Still looking for a picture — one moment.", parent=win)
                return
            out = None
            if ok:
                out = []
                for e in entries:
                    clean = {x: v for x, v in e.items() if not x.startswith("_")}
                    if e["action"] == "remove" or (not e.get("path") and e.get("_orig")):
                        out.append(dict(clean, action="remove"))
                    elif e.get("path"):
                        out.append(dict(clean, action="keep"))
            on_done(out)
            win.destroy()

        def none_all():
            for k, e in enumerate(entries):
                if not e.get("_busy"):
                    e["action"] = "remove"
                    draw_row(k)
            show()
        go_btn = ttk.Button(bar, text="", style="Accent.TButton", command=lambda: finish(True))
        go_btn.pack(side="right")
        ttk.Button(bar, text="No pictures at all", command=none_all).pack(side="right", padx=8)
        ttk.Button(bar, text="Cancel" if live else "Cancel the render", command=lambda: finish(False)).pack(
            side="left")
        win.protocol("WM_DELETE_WINDOW", lambda: finish(live))

        def key(ev):
            if ev.widget is ent:
                return
            if ev.keysym in ("Down", "j"):
                move(1)
            elif ev.keysym in ("Up", "k"):
                move(-1)
            elif ev.keysym == "Return":
                act("keep")
            elif ev.keysym in ("Delete", "BackSpace"):
                act("remove")
        win.bind("<Key>", key)
        win.bind("<Control-f>", lambda ev: (ent.focus_set(), ent.select_range(0, "end")))
        for k in range(len(entries)):
            draw_row(k)
        select(sel["k"])
        win.focus_set()

    # ------------------------------------------------------------------ 3D models
    def open_models(self):
        from vid3d import lib3d
        os.makedirs(lib3d.FOLDER, exist_ok=True)
        open_path(lib3d.FOLDER)

    def rescan_models(self):
        def job():
            from vid3d import lib3d
            return len(lib3d.build_index(self.log))

        def done(n):
            self.models_info.set(f"{n} models in your library")
            self.log(f"3D model library: {n} models")
        self.run_bg("Scanning your 3D models", job, done)

    def model_sites(self):
        """Free CC0 3D asset packs: download straight into your library, see what's usable, remove, or install a
        zip you downloaded yourself."""
        from vid3d import assetpacks as AP
        win = tk.Toplevel(self)
        win.title("Free 3D asset packs")
        win.geometry(self._scaled(1080, 760))
        head = ttk.Frame(win, padding=(14, 12, 14, 4))
        head.pack(fill="x")
        ttk.Label(head, text="Free 3D asset packs", style="H.TLabel").pack(anchor="w")
        ttk.Label(head, text="All CC0: free for monetized videos, no credit needed. Downloaded only from kenney.nl "
                             "and opengameart.org; only models and textures are unpacked (nothing that runs), into "
                             "your models3d folder. After a download every model is checked, and the AI writer can "
                             "use the ones that work.", foreground=theme.MUTED, wraplength=self._px(1040),
                  justify="left").pack(anchor="w", pady=(2, 0))
        outer = ttk.Frame(win)
        outer.pack(fill="both", expand=True, padx=14, pady=6)
        cv = tk.Canvas(outer, highlightthickness=0, background=theme.SHEET_BG)
        sb = ttk.Scrollbar(outer, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        cv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        inner = ttk.Frame(cv, padding=4)
        cv.create_window(0, 0, window=inner, anchor="nw")
        inner.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
        cv.bind("<MouseWheel>", lambda e: cv.yview_scroll(int(-e.delta / 120), "units"))
        rows, busy = {}, {"pid": None}
        jobs = queue.Queue()
        alive = {"on": True}

        def status_text(pid):
            info = AP.installed().get(pid)
            if pid == busy["pid"]:
                return rows[pid]["status"].cget("text")
            if not info:
                return "Not installed"
            ck = info.get("check") or {}
            txt = f"✓ {ck.get('usable', 0)} models ready"
            if ck.get("broken"):
                txt += f" · {ck['broken']} couldn't be read (left out)"
            if not ck.get("total") and info.get("fbx"):
                txt = "⚠ only FBX models (not readable) — get its glTF/OBJ version"
            return txt

        def size_text(pid):
            dl = AP.human(AP.cached_size(pid)) if pid in AP.PACKS else ""
            disk = AP.human(AP.disk_size(pid)) if pid in AP.installed() else ""
            if disk:
                return f"{disk} on disk" + (f" ({dl} zip)" if dl else "")
            return f"{dl} download" if dl else ("checking size…" if pid in AP.PACKS else "")

        def sizes_job():
            """Read each pack's download size from its site (in the background; cached for a week)."""
            todo = [pid for pid in rows if pid in AP.PACKS and not AP.cached_size(pid)]

            def work():
                for pid in todo:
                    if not alive["on"]:
                        return
                    try:
                        AP.download_size(pid)
                    except Exception:
                        pass
                    self.q.put(("call", lambda pid=pid: (rows[pid]["size"].configure(
                        text=size_text(pid) if AP.cached_size(pid) or pid in AP.installed() else "size unknown")
                        if alive["on"] and pid in rows else None)))
            if todo:
                threading.Thread(target=work, daemon=True).start()

        def refresh():
            if not alive["on"]:
                return
            have = AP.installed()
            for pid, w in rows.items():
                if w.get("size") is not None and (AP.cached_size(pid) or pid in have):
                    w["size"].configure(text=size_text(pid))
                w["status"].configure(text=status_text(pid),
                                      foreground=theme.OK if pid in have else theme.MUTED)
                w["get"].configure(text="⟳ Download again" if pid in have else "⬇ Download",
                                   state="disabled" if busy["pid"] else "normal")
                w["rm"].configure(state="normal" if pid in have and not busy["pid"] else "disabled")
                if w.get("cb") is not None:
                    w["cb"].configure(state="disabled" if busy["pid"] else "normal")
            update_pick()
            n = sum(int((i.get("check") or {}).get("usable", 0)) for i in have.values())
            disk = sum(AP.disk_size(p) for p in have)
            total.set(f"{len(have)} pack(s) installed · {n} models from packs in your library"
                      + (f" · {AP.human(disk)} on disk" if disk else ""))

        def worker():
            while alive["on"]:
                try:
                    fn = jobs.get(timeout=0.3)
                except queue.Empty:
                    continue
                fn()
        threading.Thread(target=worker, daemon=True).start()

        def say(pid, text):
            self.q.put(("call", lambda: (rows[pid]["status"].configure(text=text) if pid in rows and alive["on"]
                                         else None)))

        def run(pid, label, fn):
            if busy["pid"]:
                return
            busy["pid"] = pid
            if pid in rows:
                rows[pid]["status"].configure(text=label)
            refresh()

            def job():
                try:
                    fn()
                    msg = None
                except Exception as e:
                    msg = str(e)[:500]
                busy["pid"] = None

                def after():
                    if msg:
                        self.log(f"Asset pack: {msg}")
                        if alive["on"]:
                            messagebox.showwarning("Asset pack", msg, parent=win)
                    if alive["on"]:
                        refresh()
                        from vid3d import lib3d
                        self.models_info.set(f"{lib3d.count()} models in your library")
                self.q.put(("call", after))
            jobs.put(job)

        def get(pid):
            run(pid, "⬇ Downloading…", lambda: AP.download(
                pid, self.log, progress=lambda f: say(pid, f"⬇ Downloading… {int(f * 100)}%")))

        def rm(pid):
            if messagebox.askyesno("Remove pack", f"Remove {AP.PACKS.get(pid, {}).get('name', pid)} from your "
                                                  "library?", parent=win):
                run(pid, "Removing…", lambda: AP.remove(pid))

        def check_all():
            def fn():
                for pid in AP.installed():
                    say(pid, "Checking…") if pid in rows else None
                    AP.check(pid, self.log)
            run(next(iter(AP.installed()), "_all"), "Checking…", fn)

        def own_zip():
            p = filedialog.askopenfilename(parent=win, title="A 3D model pack you downloaded",
                                           filetypes=[("Zip", "*.zip")])
            if p:
                self.install_pack_zip(p, after=lambda: build_rows() if alive["on"] else None)

        def build_rows():
            for w in inner.winfo_children():
                w.destroy()
            rows.clear()
            entries = list(AP.PACKS.values()) + [dict(i, own=True) for pid, i in AP.installed().items()
                                                  if pid not in AP.PACKS]
            last = None
            for r, pk in enumerate(entries):
                pid = pk["id"]
                if pk["author"] != last:
                    ttk.Label(inner, text=("Your own packs" if pk.get("own") else pk["author"]),
                              font=(theme.FAMILY, 11, "bold")).grid(row=2 * r, column=0, columnspan=4, sticky="w",
                                                                     pady=(10, 2))
                    last = pk["author"]
                fr = ttk.Frame(inner, padding=(6, 3))
                fr.grid(row=2 * r + 1, column=0, sticky="ew")
                pick = tk.BooleanVar(value=picked.get(pid, False))
                cb = ttk.Checkbutton(fr, variable=pick, command=lambda p=pid, v=pick: (picked.__setitem__(p, v.get()),
                                                                                      update_pick()))
                if not pk.get("own"):
                    cb.pack(side="left")
                else:
                    ttk.Label(fr, text="", width=3).pack(side="left")
                ttk.Label(fr, text=pk["name"], width=25, font=(theme.FAMILY, 10, "bold")).pack(side="left")
                about = (pk.get("about") or "") + (f" · ~{pk['models']} models" if pk.get("models") else "")
                ttk.Label(fr, text=about if len(about) <= 46 else about[:44].rstrip(" ,·") + "…", width=46,
                          foreground=theme.MUTED).pack(side="left")
                size = ttk.Label(fr, text="", width=23, foreground=theme.MUTED)
                size.pack(side="left")
                st = ttk.Label(fr, text="", width=34)
                st.pack(side="left", padx=6)
                b_get = ttk.Button(fr, text="⬇ Download", style="Small.TButton", command=lambda p=pid: get(p))
                if not pk.get("own"):
                    b_get.pack(side="left")
                b_rm = ttk.Button(fr, text="🗑", width=3, style="Small.TButton", command=lambda p=pid: rm(p))
                b_rm.pack(side="left", padx=4)
                if pk.get("page"):
                    ttk.Button(fr, text="Page ↗", style="Small.TButton",
                               command=lambda u=pk["page"]: webbrowser.open(u)).pack(side="left")
                rows[pid] = {"status": st, "get": b_get, "rm": b_rm, "size": size, "pick": pick, "cb": cb}
            refresh()
            update_pick()
            sizes_job()

        # ---- batch: tick packs (or "all") and download them one after another
        picked, stop = {}, {"on": False}
        sel_text = tk.StringVar(value="")

        def chosen():
            return [p for p in AP.PACKS if picked.get(p)]

        def update_pick():
            if not alive["on"]:
                return
            ps = chosen()
            sz = sum(AP.cached_size(p) or 0 for p in ps)
            sel_text.set(f"{len(ps)} selected" + (f" · {AP.human(sz)}" if sz else "") if ps else "")
            try:
                b_sel.configure(state="normal" if ps and not busy["pid"] else "disabled",
                                text=f"⬇ Download selected ({len(ps)})" if ps else "⬇ Download selected")
                b_all.configure(state="disabled" if busy["pid"] else "normal")
                b_stop.configure(state="normal" if busy["pid"] == "_batch" else "disabled")
            except NameError:
                pass

        def select_missing():
            have = AP.installed()
            on = not all(picked.get(p) for p in AP.PACKS if p not in have) or not any(picked.values())
            for p, w in rows.items():
                if p in AP.PACKS:
                    picked[p] = on and p not in have
                    w["pick"].set(picked[p])
            update_pick()

        def batch(pids):
            if busy["pid"] or not pids:
                return
            sz = sum(AP.cached_size(p) or 0 for p in pids)
            if not messagebox.askyesno("Download packs", f"Download {len(pids)} pack(s)"
                                       + (f" (about {AP.human(sz)})" if sz else "") + " one after another?\n\n"
                                       "You can keep using the app while they download.", parent=win):
                return
            busy["pid"] = "_batch"
            stop["on"] = False
            refresh()

            def job():
                done, failed, tried = [], [], set()
                for n, pid in enumerate(pids, 1):
                    if stop["on"] or not alive["on"]:
                        break
                    name = AP.PACKS[pid]["name"]
                    say(pid, f"⬇ Waiting… ({n}/{len(pids)})")
                    try:
                        say(pid, f"⬇ Downloading… ({n}/{len(pids)})")
                        AP.download(pid, self.log, cancel=lambda: stop["on"] or not alive["on"],
                                    progress=lambda f, p=pid, n=n: say(p, f"⬇ {int(f * 100)}%  ({n}/{len(pids)})"))
                        done.append(name)
                    except Exception as e:
                        if stop["on"]:
                            break
                        failed.append(f"{name}: {str(e)[:160]}")
                        self.log(f"Asset pack {name}: {e}")
                    tried.add(pid)
                    picked[pid] = False
                    self.q.put(("call", lambda p=pid: (rows[p]["pick"].set(False) if p in rows and alive["on"]
                                                       else None, refresh() if alive["on"] else None)))
                busy["pid"] = None
                left = [p for p in pids if p not in tried]
                for p in left:   # not reached yet: stay ticked, so "Download selected" carries on
                    picked[p] = True
                    self.q.put(("call", lambda p=p: rows[p]["pick"].set(True) if p in rows and alive["on"] else None))

                def after():
                    from vid3d import lib3d
                    self.models_info.set(f"{lib3d.count()} models in your library")
                    if not alive["on"]:
                        return
                    refresh()
                    msg = f"Downloaded {len(done)} pack(s)."
                    if failed:
                        msg += f"\n\n{len(failed)} didn't work:\n" + "\n".join(failed[:8])
                        msg += "\n\nFor those: Page ↗, download the zip in your browser, then 'Install a zip I " \
                               "downloaded…'."
                    if stop["on"] and left:
                        msg = (f"Stopped. Downloaded {len(done)} pack(s); {len(left)} not downloaded yet. They're "
                               "still ticked: press Download selected to carry on.") + msg[len(f"Downloaded {len(done)} pack(s)."):]
                    (messagebox.showwarning if failed else messagebox.showinfo)("Download packs", msg, parent=win)
                self.q.put(("call", after))
            jobs.put(job)

        top = ttk.Frame(win, padding=(14, 0, 14, 0))
        top.pack(fill="x", before=outer)
        ttk.Button(top, text="☑ Select all not installed", style="Small.TButton",
                   command=select_missing).pack(side="left")
        b_sel = ttk.Button(top, text="⬇ Download selected", style="Accent.TButton",
                           command=lambda: batch(chosen()))
        b_sel.pack(side="left", padx=8)
        def get_all():
            missing = [p for p in AP.PACKS if p not in AP.installed()]
            if not missing:
                messagebox.showinfo("Download all", "Every pack is already installed. Tick packs to download "
                                                    "them again.", parent=win)
                return
            batch(missing)
        b_all = ttk.Button(top, text="⬇ Download all", command=get_all)
        b_all.pack(side="left")
        b_stop = ttk.Button(top, text="■ Stop", command=lambda: stop.__setitem__("on", True))
        b_stop.pack(side="left", padx=8)
        ttk.Label(top, textvariable=sel_text, foreground=theme.MUTED).pack(side="left", padx=4)

        bar = ttk.Frame(win, padding=12)
        bar.pack(fill="x")
        total = tk.StringVar(value="")
        ttk.Label(bar, textvariable=total, foreground=theme.MUTED).pack(side="left")

        def close():
            alive["on"] = False
            win.destroy()
        ttk.Button(bar, text="Close", command=close).pack(side="right")
        ttk.Button(bar, text="📂 Open models folder", command=self.open_models).pack(side="right", padx=6)
        ttk.Button(bar, text="✓ Check all packs", command=check_all).pack(side="right")
        ttk.Button(bar, text="📦 Install a zip I downloaded…", command=own_zip).pack(side="right", padx=6)
        win.protocol("WM_DELETE_WINDOW", close)
        build_rows()

    def install_pack_zip(self, path, after=None):
        """A model pack zip you downloaded yourself (or dropped on the window): unpacked safely and checked."""
        def job():
            from vid3d import assetpacks as AP
            return AP.install_zip(path, log=self.log)

        def done(rep):
            if rep is None:
                return
            from vid3d import lib3d
            self.models_info.set(f"{lib3d.count()} models in your library")
            messagebox.showinfo("3D models", f"{rep['usable']} model(s) from {os.path.basename(path)} are ready to "
                                             "use" + (f"; {rep['broken']} couldn't be read" if rep['broken'] else "")
                                + (". This pack has only FBX models, which the app can't read: download its glTF "
                                   "or OBJ version." if not rep['total'] and rep['unsupported'] else "."))
            if after:
                after()
        self.run_bg("Installing the model pack", job, done)

    def new_project(self):
        if self.project and not messagebox.askyesno("New project", "Start a new, empty project? (the current one "
                                                                   "is saved first)"):
            return
        if self.project:
            self.save_project(quiet=True)
        self.set_project({"title": "My video", "format": "long", "slides": []})
        self.project_path = None

    def load_sample(self):
        if os.path.isfile(SAMPLE):
            self.load_project(SAMPLE)
            self.project_path = None

    def set_project(self, p):
        self.project = p
        self.sel = None
        self.title_var.set(p.get("title") or "(untitled)")
        self.refresh_list()
        if p.get("slides"):
            self.slide_list.selection_clear(0, "end")
            self.slide_list.selection_set(0)
            self.show_slide()
        if p.get("format") == "short":
            self.fmt.set("Short only")

    def _save_project_file(self, p):
        from vid3d.pipeline import slugify
        os.makedirs(PROJECTS, exist_ok=True)
        path = os.path.join(PROJECTS, slugify(p.get("title", "video")) + ".json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(p, f, indent=2, ensure_ascii=False)
        self.s["last_project"] = path
        return path

    def save_project(self, quiet=False):
        if not self.project:
            return
        self.apply_slide(quiet=True)
        self.project_path = self._save_project_file(self.project)
        if not quiet:
            self.log(f"Saved {self.project_path}")

    def open_project(self):
        p = filedialog.askopenfilename(initialdir=PROJECTS if os.path.isdir(PROJECTS) else APP_DIR,
                                       filetypes=[("Project", "*.json")])
        if p:
            self.load_project(p)

    def load_project(self, p):
        with open(p, encoding="utf-8") as f:
            self.set_project(json.load(f))
        self.project_path = p
        self.log(f"Opened {os.path.basename(p)}")

    def refresh_list(self):
        self.slide_list.delete(0, "end")
        for i, sl in enumerate((self.project or {}).get("slides", [])):
            sc = sl.get("scene") or {}
            kind = sc.get("type", "world")
            env = sc.get("env", "")
            pic = " 📷" if sl.get("photo_query") or (sl.get("photo") or {}).get("_path") else ""
            self.slide_list.insert("end", f"{i + 1:>3}. [{kind}{'/' + env if env and kind == 'world' else ''}]{pic} "
                                          f"{sl.get('caption') or sl.get('narration', '')[:40]}")

    def _sel(self):
        s = self.slide_list.curselection()
        return s[0] if s else None

    def show_slide(self):
        i = self._sel()
        if i is None or not self.project or i >= len(self.project.get("slides", [])):
            return
        if self.sel is not None and self.sel != i:
            self.apply_slide(quiet=True, refresh=False)
        sl = self.project["slides"][i]
        self.sel = i
        for w, val in ((self.e_section, sl.get("section", "")), (self.e_caption, sl.get("caption", ""))):
            w.delete(0, "end")
            w.insert(0, val)
        self.e_narr.delete("1.0", "end")
        self.e_narr.insert("1.0", sl.get("narration", ""))
        self.e_scene.delete("1.0", "end")
        self.e_scene.insert("1.0", json.dumps(sl.get("scene") or {}, indent=2, ensure_ascii=False))
        self.real_img.set(sl.get("visual") == "comfy")
        self.slide_look.set({"2d": "2D", "3d": "3D"}.get(str(sl.get("look") or "").lower(), "Auto"))
        self.e_photo.delete(0, "end")
        ph = sl.get("photo") or {}
        self.e_photo.insert(0, sl.get("photo_query") or ph.get("query", ""))
        self.photo_info.set("✓ picture found" if ph.get("_path") else "")
        words = len(sl.get("narration", "").split())
        self.slide_info.set(f"Slide {i + 1} of {len(self.project['slides'])}  ·  about {words / 2.5:.0f} s  ·  "
                            "press 👁 Preview to see the 3D scene")

    def apply_slide(self, quiet=False, refresh=True):
        i = self.sel
        if i is None or not self.project or i >= len(self.project.get("slides", [])):
            return
        sl = self.project["slides"][i]
        sl["section"] = self.e_section.get().strip()
        sl["caption"] = self.e_caption.get().strip()
        sl["narration"] = self.e_narr.get("1.0", "end").strip()
        sl["visual"] = "comfy" if self.real_img.get() else "3d"
        lk = {"2D": "2d", "3D": "3d"}.get(self.slide_look.get(), "")
        if lk:
            sl["look"] = lk
        else:
            sl.pop("look", None)
        q = self.e_photo.get().strip()
        if q != (sl.get("photo_query") or (sl.get("photo") or {}).get("query", "")):
            sl.pop("photo", None)
            if q:
                sl["photo_query_own"] = True   # your own words: searched exactly as typed
        sl["photo_query"] = q
        if not q:
            sl.pop("photo", None)
        try:
            new_scene = json.loads(self.e_scene.get("1.0", "end"))
            if new_scene != sl.get("scene"):
                sl["_scene_own"] = True  # your own scene: never tidied automatically
            sl["scene"] = new_scene
        except json.JSONDecodeError as e:
            if not quiet:
                messagebox.showerror("3D Explainer", f"The scene isn't valid JSON: {e}")
            return
        if refresh:
            self.refresh_list()
            self.slide_list.selection_set(i)

    def preview_slide(self):
        self.apply_slide()
        i = self.sel
        if i is None:
            return
        sl = copy.deepcopy(self.project["slides"][i])
        short = self.fmt.get() == "Short only" or self.project.get("format") == "short"

        s = self.collect()
        from vid3d.flat.convert import plan_styles
        look = plan_styles(copy.deepcopy(self.project["slides"]), s.get("scene_style", "3d"))[i]

        def job():
            from vid3d.frames import preview, preview_2d
            W, H = (self._px(338), self._px(600)) if short else (self._px(640), self._px(360))
            if look != "3d":
                return preview_2d(sl, look, W, H, theme=s.get("theme", "Clean"),
                                  flat_theme=s.get("flat_theme", "Paper"), seed=i)
            return preview(sl.get("scene") or {}, sl, W, H, theme=self.s.get("theme", "Clean"), seed=i)

        def done(img):
            from PIL import ImageTk
            self._preview_img = ImageTk.PhotoImage(img)
            self.canvas.configure(image=self._preview_img, width=img.width, height=img.height)
        self.run_bg("Drawing the preview", job, done)

    def guess_scene(self):
        from vid3d.scenes import guess_scene
        self.e_scene.delete("1.0", "end")
        self.e_scene.insert("1.0", json.dumps(guess_scene(self.e_narr.get("1.0", "end"), self.sel or 0), indent=2))

    def rescene(self):
        nar = self.e_narr.get("1.0", "end").strip()
        title = (self.project or {}).get("title", "")

        def job():
            from vid3d import script
            return script.scenes_for_narrations(self._llm(), [nar], title, self.log, self._cancel)

        def done(sls):
            if sls:
                self.e_scene.delete("1.0", "end")
                self.e_scene.insert("1.0", json.dumps(sls[0]["scene"], indent=2, ensure_ascii=False))
                if not self.e_caption.get().strip():
                    self.e_caption.insert(0, sls[0].get("caption", ""))
        self.run_bg("Designing a new scene", job, done)

    def hear_slide(self):
        self._speak(self.e_narr.get("1.0", "end").strip(), self._easy_voice())

    def add_slide(self):
        if self.project is None:
            self.project = {"title": "My video", "format": "long", "slides": []}
        i = (self.sel + 1) if self.sel is not None else len(self.project["slides"])
        self.apply_slide(quiet=True)
        self.project["slides"].insert(i, {"section": self.e_section.get().strip(), "narration": "New slide.",
                                          "caption": "New slide",
                                          "scene": {"type": "world", "env": "studio",
                                                    "objects": [{"model": "lightbulb", "where": "center"}]}})
        self.sel = None
        self.refresh_list()
        self.slide_list.selection_set(i)
        self.show_slide()

    def del_slide(self):
        i = self._sel()
        if i is None or not self.project:
            return
        del self.project["slides"][i]
        self.sel = None
        self.refresh_list()

    def move_slide(self, d):
        i = self._sel()
        if i is None or not self.project:
            return
        j = i + d
        sl = self.project["slides"]
        if 0 <= j < len(sl):
            self.apply_slide(quiet=True, refresh=False)
            sl[i], sl[j] = sl[j], sl[i]
            self.sel = None
            self.refresh_list()
            self.slide_list.selection_set(j)
            self.show_slide()

    # ------------------------------------------------------------------ batch
    def easy_queue(self):
        text = self.easy_text.get("1.0", "end").strip()
        if not text:
            return
        self.queue.append({"text": text, "format": self.fmt.get(), "length": self.length.get()})
        self._refresh_queue()
        self.log(f"Added to the queue ({len(self.queue)} waiting)")

    def add_topics(self):
        win = tk.Toplevel(self)
        win.title("Add topics")
        win.geometry(self._scaled(620, 420))
        ttk.Label(win, text="One topic or link per line:", padding=(12, 10)).pack(anchor="w")
        box = tk.Text(win, wrap="word", font=(theme.FAMILY, 11))
        box.pack(fill="both", expand=True, padx=12)

        def add():
            for line in box.get("1.0", "end").splitlines():
                if line.strip():
                    self.queue.append({"text": line.strip(), "format": self.fmt.get(), "length": self.length.get()})
            self._refresh_queue()
            win.destroy()
        ttk.Button(win, text="Add", style="Accent.TButton", command=add).pack(pady=10)

    def remove_queued(self):
        sel = self.queue_list.curselection()
        if sel:
            del self.queue[sel[0]]
            self._refresh_queue()

    def clear_queue(self):
        self.queue.clear()
        self._refresh_queue()

    def _refresh_queue(self):
        self.queue_list.delete(0, "end")
        for q in self.queue:
            self.queue_list.insert("end", f"{q['text'][:90]}   ·   {q['format']}   ·   {q['length']}")

    def run_queue(self):
        if not self.queue:
            return
        items = list(self.queue)

        def job():
            done = []
            for k, it in enumerate(items):
                if self._cancel():
                    break
                self.log(f"=== Batch {k + 1}/{len(items)}: {it['text'][:70]} ===")
                self.q.put(("call", lambda it=it: (self.fmt.set(it["format"]), self.length.set(it["length"]))))
                import time
                time.sleep(0.3)
                try:
                    p = self._write(it["text"])
                    self._save_project_file(p)
                    done.append(self._render(p))
                    self.q.put(("call", lambda it=it: (self.queue.remove(it) if it in self.queue else None,
                                                       self._refresh_queue())))
                except Exception as e:
                    if "Cancelled" in str(e):
                        raise
                    self.log(f"⚠ {it['text'][:50]}: {e}")
            return done[-1] if done else None
        self.run_bg("Making the queued videos", job, self._render_done)


def main():
    try:
        App().mainloop()
    except Exception:
        with open(os.path.join(APP_DIR, "crash.log"), "a", encoding="utf-8") as f:
            f.write(traceback.format_exc() + "\n")
        raise


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
