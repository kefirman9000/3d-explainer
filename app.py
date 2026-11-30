"""3D Explainer — informational videos and Shorts with moving 3D scenes, made on your PC.

Topic / Wikipedia link / pasted article / your own script -> Ollama writes the script and plans every 3D scene ->
natural narration -> animated 3D video (MP4) + subtitles + chapters + thumbnail + Shorts.
"""
import copy
import json
import multiprocessing
import os
import queue
import subprocess
import sys
import threading
import traceback
import webbrowser
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

APP_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, APP_DIR)

REPO = "kefirman9000/3d-explainer"
PIC_STYLES = {"mixed": "Mixed: full screen + in the 3D scene", "full": "Full screen (slow zoom)",
              "framed": "In the 3D scene (on an easel)"}
SETTINGS_FILE = os.path.join(APP_DIR, "settings.json")
PROJECTS = os.path.join(APP_DIR, "projects")
OUTPUT = os.path.join(APP_DIR, "output")


def load_settings():
    from vid3d.pipeline import DEFAULTS
    s = dict(DEFAULTS)
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as f:
            s.update(json.load(f))
    except Exception:
        pass
    return s


def save_settings(s):
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(s, f, indent=2)
    except Exception:
        pass


def open_path(p):
    if sys.platform == "win32":
        os.startfile(p)  # noqa
    elif sys.platform == "darwin":
        subprocess.Popen(["open", p])
    else:
        subprocess.Popen(["xdg-open", p])


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        from vid3d import net
        net.use_system_certificates()
        self.title("3D Explainer")
        self.geometry("1180x800")
        self.minsize(980, 680)
        self.s = load_settings()
        self.project = None
        self.project_path = None
        self.q = queue.Queue()
        self.busy = False
        self.cancel_flag = False
        self.last_result = None
        self._preview_img = None
        style = ttk.Style(self)
        try:
            style.theme_use("vista" if sys.platform == "win32" else "clam")
        except tk.TclError:
            pass
        style.configure("Big.TButton", font=("Segoe UI", 12, "bold"), padding=10)
        style.configure("H.TLabel", font=("Segoe UI", 11, "bold"))
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True)
        self.tab_make = ttk.Frame(self.nb, padding=10)
        self.tab_edit = ttk.Frame(self.nb, padding=10)
        self.tab_voice = ttk.Frame(self.nb, padding=10)
        self.tab_settings = ttk.Frame(self.nb, padding=10)
        self.tab_kit = ttk.Frame(self.nb, padding=10)
        self.nb.add(self.tab_make, text="★ Make")
        self.nb.add(self.tab_edit, text="Edit scenes")
        self.nb.add(self.tab_voice, text="Voice & music")
        self.nb.add(self.tab_settings, text="Settings")
        self.nb.add(self.tab_kit, text="3D kit")
        self._build_make()
        self._build_edit()
        self._build_voice()
        self._build_settings()
        self._build_kit()
        self.after(100, self._poll)
        self.protocol("WM_DELETE_WINDOW", self._close)

    # ------------------------------------------------------------------ Make tab
    def _build_make(self):
        f = self.tab_make
        top = ttk.Frame(f)
        top.pack(fill="x")
        ttk.Label(top, text="What's the video about?", style="H.TLabel").pack(anchor="w")
        modes = ttk.Frame(top)
        modes.pack(fill="x", pady=(4, 2))
        self.src_mode = tk.StringVar(value="topic")
        for val, txt in (("topic", "A topic"), ("link", "A Wikipedia link or web page"),
                         ("article", "A pasted article"), ("script", "My own script (read as written)")):
            ttk.Radiobutton(modes, text=txt, value=val, variable=self.src_mode).pack(side="left", padx=(0, 14))
        self.src_text = tk.Text(f, height=7, wrap="word", font=("Segoe UI", 11))
        self.src_text.pack(fill="x", pady=4)
        self.src_text.insert("1.0", "How the Apollo 11 Moon landing worked")
        row = ttk.Frame(f)
        row.pack(fill="x", pady=4)
        ttk.Button(row, text="💡 Suggest topics", command=self.suggest).pack(side="left")
        ttk.Label(row, text="   Format:").pack(side="left")
        self.fmt = tk.StringVar(value=self.s.get("format_choice", "both"))
        for val, txt in (("long", "Long video"), ("short", "Short (vertical, <60 s)"),
                         ("both", "Long video + Shorts from it")):
            ttk.Radiobutton(row, text=txt, value=val, variable=self.fmt).pack(side="left", padx=4)
        ttk.Label(row, text="   Minutes:").pack(side="left")
        self.minutes = tk.IntVar(value=int(self.s.get("minutes", 8)))
        ttk.Spinbox(row, from_=1, to=60, width=5, textvariable=self.minutes).pack(side="left")
        rowp = ttk.Frame(f)
        rowp.pack(fill="x", pady=4)
        ttk.Label(rowp, text="Real pictures:").pack(side="left")
        self.pics = tk.StringVar(value={"off": "Off", "some": "Some", "lots": "Lots"}.get(self.s.get("pictures"), "Some"))
        ttk.Combobox(rowp, values=["Off", "Some", "Lots"], textvariable=self.pics, state="readonly", width=6).pack(
            side="left", padx=4)
        ttk.Label(rowp, text="  shown").pack(side="left")
        self.pic_style = tk.StringVar(value=PIC_STYLES.get(self.s.get("picture_style"), PIC_STYLES["mixed"]))
        ttk.Combobox(rowp, values=list(PIC_STYLES.values()), textvariable=self.pic_style, state="readonly",
                     width=34).pack(side="left", padx=4)
        ttk.Label(rowp, text="  (free for monetized videos: Wikimedia Commons, NASA, Openverse, Smithsonian, Met)",
                  foreground="#666").pack(side="left")
        row2 = ttk.Frame(f)
        row2.pack(fill="x", pady=4)
        ttk.Label(row2, text="Extra instructions (optional):").pack(side="left")
        self.extra = ttk.Entry(row2)
        self.extra.pack(side="left", fill="x", expand=True, padx=6)
        btns = ttk.Frame(f)
        btns.pack(fill="x", pady=8)
        ttk.Button(btns, text="▶  Make my video", style="Big.TButton", command=self.make_all).pack(side="left")
        ttk.Button(btns, text="1. Write the script only", command=self.write_only).pack(side="left", padx=8)
        ttk.Button(btns, text="2. Render the video", command=self.render).pack(side="left")
        ttk.Button(btns, text="Stop", command=self.stop).pack(side="left", padx=8)
        ttk.Button(btns, text="Open project…", command=self.open_project).pack(side="right")
        ttk.Button(btns, text="Save project", command=self.save_project).pack(side="right", padx=6)
        self.status = tk.StringVar(value="Ready. Type a topic and press Make my video.")
        ttk.Label(f, textvariable=self.status).pack(anchor="w")
        self.pbar = ttk.Progressbar(f, maximum=1000)
        self.pbar.pack(fill="x", pady=4)
        done = ttk.Frame(f)
        done.pack(fill="x")
        self.btn_open_video = ttk.Button(done, text="Open my video", command=self.open_video, state="disabled")
        self.btn_open_video.pack(side="left")
        self.btn_open_folder = ttk.Button(done, text="Open folder", command=self.open_folder, state="disabled")
        self.btn_open_folder.pack(side="left", padx=6)
        self.btn_desc = ttk.Button(done, text="📝 YouTube description", command=self.open_desc, state="disabled")
        self.btn_desc.pack(side="left")
        ttk.Button(done, text="Check for updates", command=self.update_app).pack(side="right")
        ttk.Button(done, text="Check my setup", command=self.check_setup).pack(side="right", padx=6)
        self.logbox = tk.Text(f, height=12, wrap="word", font=("Consolas", 9), bg="#f6f7fb")
        self.logbox.pack(fill="both", expand=True, pady=(6, 0))

    # ------------------------------------------------------------------ Edit tab
    def _build_edit(self):
        f = self.tab_edit
        left = ttk.Frame(f)
        left.pack(side="left", fill="y")
        ttk.Label(left, text="Slides", style="H.TLabel").pack(anchor="w")
        self.slide_list = tk.Listbox(left, width=42, height=30, exportselection=False, font=("Segoe UI", 9))
        self.slide_list.pack(fill="y", expand=True)
        self.slide_list.bind("<<ListboxSelect>>", lambda e: self.show_slide())
        lb = ttk.Frame(left)
        lb.pack(fill="x", pady=4)
        for txt, cmd in (("＋ Add", self.add_slide), ("Delete", self.del_slide), ("▲", lambda: self.move_slide(-1)),
                         ("▼", lambda: self.move_slide(1))):
            ttk.Button(lb, text=txt, command=cmd, width=7).pack(side="left", padx=1)
        right = ttk.Frame(f, padding=(12, 0, 0, 0))
        right.pack(side="left", fill="both", expand=True)
        r1 = ttk.Frame(right)
        r1.pack(fill="x")
        ttk.Label(r1, text="Section").pack(side="left")
        self.e_section = ttk.Entry(r1, width=30)
        self.e_section.pack(side="left", padx=6)
        ttk.Label(r1, text="Headline").pack(side="left")
        self.e_caption = ttk.Entry(r1)
        self.e_caption.pack(side="left", fill="x", expand=True, padx=6)
        ttk.Label(right, text="Narration").pack(anchor="w", pady=(6, 0))
        self.e_narr = tk.Text(right, height=4, wrap="word", font=("Segoe UI", 10))
        self.e_narr.pack(fill="x")
        sc = ttk.Frame(right)
        sc.pack(fill="x", pady=(6, 0))
        ttk.Label(sc, text="3D scene (see the 3D kit tab for every name)").pack(side="left")
        self.real_img = tk.BooleanVar(value=False)
        ttk.Checkbutton(sc, text="Use a ComfyUI picture for this slide", variable=self.real_img).pack(side="right")
        self.e_scene = tk.Text(right, height=10, wrap="none", font=("Consolas", 9))
        self.e_scene.pack(fill="x")
        pr = ttk.Frame(right)
        pr.pack(fill="x", pady=(6, 0))
        ttk.Label(pr, text="Real picture search (blank = none)").pack(side="left")
        self.e_photo = ttk.Entry(pr)
        self.e_photo.pack(side="left", fill="x", expand=True, padx=6)
        self.photo_info = tk.StringVar(value="")
        ttk.Label(pr, textvariable=self.photo_info, foreground="#666").pack(side="left")
        b = ttk.Frame(right)
        b.pack(fill="x", pady=4)
        ttk.Button(b, text="Apply changes", command=self.apply_slide).pack(side="left")
        ttk.Button(b, text="👁 Preview frame", command=self.preview_slide).pack(side="left", padx=6)
        ttk.Button(b, text="New scene idea (AI)", command=self.rescene).pack(side="left")
        ttk.Button(b, text="Guess from words", command=self.guess_scene).pack(side="left", padx=6)
        ttk.Button(b, text="▶ Hear it", command=self.hear_slide).pack(side="left")
        self.prev_label = ttk.Label(right)
        self.prev_label.pack(pady=6)

    # ------------------------------------------------------------------ Voice tab
    def _build_voice(self):
        from vid3d import tts, studiolab, sfx, voicefx
        f = self.tab_voice
        ttk.Label(f, text="Narrator voice", style="H.TLabel").grid(row=0, column=0, sticky="w")
        self.voice_choices = tts.local_voice_choices()
        for prov in tts.CLOUD:
            c = (self.s.get("cloud") or {}).get(prov) or {}
            if all(c.get(k) for k in tts.CLOUD[prov]["needs"]):
                if prov == "openai":
                    self.voice_choices += [(f"openai:{v}", f"{v.title()} · OpenAI") for v in tts.OPENAI_VOICES]
        self.voice_choices.append(("silent", "Silent (timing only, fast tests)"))
        labels = [l for _, l in self.voice_choices]
        self.voice_var = tk.StringVar(value=self._voice_label(self.s.get("voice")))
        cb = ttk.Combobox(f, values=labels, textvariable=self.voice_var, width=60, state="readonly")
        cb.grid(row=0, column=1, sticky="w", padx=6, pady=4)
        ttk.Button(f, text="▶ Preview", command=self.preview_voice).grid(row=0, column=2)
        ttk.Label(f, text="Style").grid(row=1, column=0, sticky="w")
        self.style_var = tk.StringVar(value=tts.STYLES.get(self.s.get("voice_style"), tts.STYLES["natural"])["name"])
        ttk.Combobox(f, values=[v["name"] for v in tts.STYLES.values()], textvariable=self.style_var,
                     state="readonly", width=30).grid(row=1, column=1, sticky="w", padx=6, pady=4)
        ttk.Label(f, text="Speed").grid(row=2, column=0, sticky="w")
        self.speed_var = tk.DoubleVar(value=float(self.s.get("tts_speed", 1.0)))
        ttk.Spinbox(f, from_=0.7, to=1.4, increment=0.05, textvariable=self.speed_var, width=6).grid(
            row=2, column=1, sticky="w", padx=6)
        ttk.Label(f, text="Voice polish").grid(row=3, column=0, sticky="w")
        self.polish_var = tk.StringVar(value=voicefx.PRESETS.get(self.s.get("voice_polish", "clean")))
        ttk.Combobox(f, values=list(voicefx.PRESETS.values()), textvariable=self.polish_var, state="readonly",
                     width=40).grid(row=3, column=1, sticky="w", padx=6, pady=4)
        ttk.Separator(f).grid(row=4, column=0, columnspan=3, sticky="ew", pady=10)
        ttk.Label(f, text="Background music", style="H.TLabel").grid(row=5, column=0, sticky="w")
        self.music_choices = [("none", "No music")]
        self.music_choices += [(f"builtin:{k}", v) for k, v in sfx.MUSIC_TRACKS.items()]
        self.music_choices += [("studiolab:auto", "🎹 Studio Lab · Auto (fits the topic)")]
        self.music_choices += [(f"studiolab:{k}", f"🎹 Studio Lab · {v[0]}") for k, v in studiolab.PRESETS.items()]
        self.music_var = tk.StringVar(value=dict(self.music_choices).get(self.s.get("music"), "Built-in: Calm pad"))
        ttk.Combobox(f, values=[l for _, l in self.music_choices], textvariable=self.music_var, state="readonly",
                     width=45).grid(row=5, column=1, sticky="w", padx=6)
        ttk.Button(f, text="Use my own file…", command=self.pick_music).grid(row=5, column=2)
        ttk.Label(f, text="Music volume").grid(row=6, column=0, sticky="w")
        self.mvol = tk.DoubleVar(value=float(self.s.get("music_volume", 0.1)))
        ttk.Scale(f, from_=0, to=0.3, variable=self.mvol, length=200).grid(row=6, column=1, sticky="w", padx=6)
        ttk.Label(f, text="Sound effects").grid(row=7, column=0, sticky="w")
        self.sfx_var = tk.StringVar(value=self.s.get("sfx", "subtle"))
        ttk.Combobox(f, values=["off", "subtle"], textvariable=self.sfx_var, state="readonly", width=10).grid(
            row=7, column=1, sticky="w", padx=6, pady=4)
        ttk.Separator(f).grid(row=8, column=0, columnspan=3, sticky="ew", pady=10)
        ttk.Label(f, text="Premium voices (your own key)", style="H.TLabel").grid(row=9, column=0, sticky="w")
        self.key_vars = {}
        r = 10
        for prov, info in tts.CLOUD.items():
            for need in info["needs"]:
                ttk.Label(f, text=f"{info['name']} {need}").grid(row=r, column=0, sticky="w")
                v = tk.StringVar(value=((self.s.get("cloud") or {}).get(prov) or {}).get(need, ""))
                ttk.Entry(f, textvariable=v, width=50, show="•" if need == "key" else "").grid(
                    row=r, column=1, sticky="w", padx=6, pady=2)
                self.key_vars[(prov, need)] = v
                r += 1
        ttk.Label(f, text="Add a key, press Save settings, then restart the app to see those voices.").grid(
            row=r, column=1, sticky="w")
        ttk.Button(f, text="Save settings", command=self.save_all).grid(row=r + 1, column=1, sticky="w", pady=8)

    def _voice_label(self, vid):
        return dict(self.voice_choices).get(vid, self.voice_choices[0][1])

    # ------------------------------------------------------------------ Settings tab
    def _build_settings(self):
        from vid3d.overlay import THEMES
        f = self.tab_settings
        self.v = {}

        def row(r, label, key, kind="entry", values=None, width=30):
            ttk.Label(f, text=label).grid(row=r, column=0, sticky="w", pady=3)
            if kind == "check":
                var = tk.BooleanVar(value=bool(self.s.get(key)))
                ttk.Checkbutton(f, variable=var).grid(row=r, column=1, sticky="w")
            elif kind == "combo":
                var = tk.StringVar(value=str(self.s.get(key)))
                ttk.Combobox(f, values=values, textvariable=var, width=width).grid(row=r, column=1, sticky="w",
                                                                                    padx=6)
            else:
                var = tk.StringVar(value=str(self.s.get(key, "")))
                ttk.Entry(f, textvariable=var, width=width).grid(row=r, column=1, sticky="w", padx=6)
            self.v[key] = var
        ttk.Label(f, text="AI writer (Ollama)", style="H.TLabel").grid(row=0, column=0, sticky="w")
        row(1, "Ollama address", "ollama_url")
        row(2, "Model (blank = pick automatically)", "ollama_model", "combo", [], 34)
        ttk.Button(f, text="List my models", command=self.list_models).grid(row=2, column=2, sticky="w")
        row(3, "Audience", "audience", width=40)
        row(4, "Tone", "tone", width=40)
        row(5, "Language", "language", "combo", ["English", "Spanish", "French", "German", "Italian", "Portuguese",
                                                 "Hindi", "Dutch", "Polish", "Russian", "Turkish", "Chinese"])
        ttk.Label(f, text="Video", style="H.TLabel").grid(row=6, column=0, sticky="w", pady=(10, 0))
        row(7, "Resolution", "resolution", "combo", ["720p", "1080p", "1440p"], 10)
        row(8, "Frames per second", "fps", "combo", ["24", "30", "60"], 10)
        row(9, "Quality (draft = fast tests)", "quality", "combo", ["draft", "good", "high"], 10)
        row(10, "Look", "theme", "combo", list(THEMES.keys()), 10)
        row(11, "CPU cores to use (0 = automatic)", "workers", width=6)
        row(12, "Encoder", "encoder", "combo", ["auto", "nvenc", "x264"], 10)
        row(13, "Short length (seconds)", "short_seconds", width=6)
        row(14, "Shorts made from a long video", "shorts_count", width=6)
        row(15, "Burn subtitles into the video", "burn_subtitles", "check")
        row(16, "Channel name in the corner", "watermark", width=30)
        ttk.Label(f, text="Real pictures", style="H.TLabel").grid(row=0, column=3, sticky="w", padx=(30, 0))
        col = 3

        def row2(r, label, key, kind="check", width=30):
            ttk.Label(f, text=label).grid(row=r, column=col, sticky="w", padx=(30, 0), pady=3)
            if kind == "check":
                var = tk.BooleanVar(value=bool(self.s.get(key)))
                ttk.Checkbutton(f, variable=var).grid(row=r, column=col + 1, sticky="w")
            else:
                var = tk.StringVar(value=str(self.s.get(key, "")))
                ttk.Entry(f, textvariable=var, width=width).grid(row=r, column=col + 1, sticky="w", padx=6)
            self.v[key] = var
        row2(1, "Pictures from the topic's Wikipedia article", "wiki_images")
        row2(2, "Credit in the corner of each picture", "credits_on_screen")
        row2(3, "Allow pictures of people", "photo_people")
        row2(4, "Also allow CC BY-SA pictures", "photo_allow_sa")
        row2(5, "Search NASA Image Library", "src_nasa")
        row2(6, "Search Openverse", "src_openverse")
        row2(7, "Search The Met (artworks)", "src_met")
        row2(8, "Search the Smithsonian", "src_smithsonian")
        row2(9, "Smithsonian key (free, api.data.gov)", "si_api_key", "entry", 24)
        ttk.Label(f, text="Animation", style="H.TLabel").grid(row=10, column=3, sticky="w", padx=(30, 0),
                                                              pady=(10, 0))
        ttk.Label(f, text="Renderer").grid(row=11, column=3, sticky="w", padx=(30, 0))
        self.v["renderer"] = tk.StringVar(value=self.s.get("renderer", "auto"))
        ttk.Combobox(f, values=["auto", "gpu", "cpu"], textvariable=self.v["renderer"], width=8,
                     state="readonly").grid(row=11, column=4, sticky="w", padx=6)
        ttk.Label(f, text="Between scenes").grid(row=12, column=3, sticky="w", padx=(30, 0))
        self.v["transitions"] = tk.StringVar(value=self.s.get("transitions", "whip"))
        ttk.Combobox(f, values=["whip", "fade", "cut"], textvariable=self.v["transitions"], width=8,
                     state="readonly").grid(row=12, column=4, sticky="w", padx=6)
        row2(13, "Camera cuts on long lines", "camera_cuts")
        ttk.Label(f, text="3D models (free CC0)", style="H.TLabel").grid(row=14, column=3, sticky="w",
                                                                        padx=(30, 0), pady=(10, 0))
        mb = ttk.Frame(f)
        mb.grid(row=15, column=3, columnspan=2, sticky="w", padx=(30, 0))
        ttk.Button(mb, text="Open my models folder", command=self.open_models).pack(side="left")
        ttk.Button(mb, text="Rescan", command=self.rescan_models).pack(side="left", padx=4)
        ttk.Button(mb, text="Get free packs…", command=self.model_sites).pack(side="left")
        self.models_info = tk.StringVar(value="")
        ttk.Label(f, textvariable=self.models_info, foreground="#666").grid(row=16, column=3, columnspan=2,
                                                                           sticky="w", padx=(30, 0))
        row2(17, "Search Poly Pizza for missing objects", "models_online")
        row2(18, "Poly Pizza API key (free)", "polypizza_key", "entry", 24)
        row2(19, "Also allow CC-BY models (credited)", "models_allow_ccby")
        ttk.Label(f, text="ComfyUI (optional: AI pictures for slides the 3D kit can't show)",
                  style="H.TLabel").grid(row=17, column=0, columnspan=3, sticky="w", pady=(10, 0))
        row(18, "Use ComfyUI for", "comfy_mode", "combo", ["off", "flagged", "all"], 10)
        row(19, "ComfyUI address", "comfy_url")
        row(20, "Text-to-image workflow (API .json)", "comfy_workflow", width=50)
        ttk.Button(f, text="Browse…", command=lambda: self._browse("comfy_workflow")).grid(row=20, column=2)
        row(21, "Studio Lab folder (blank = find it)", "studiolab_path", width=50)
        ttk.Button(f, text="Browse…", command=lambda: self._browse("studiolab_path", folder=True)).grid(
            row=21, column=2)
        ttk.Button(f, text="Save settings", command=self.save_all).grid(row=22, column=1, sticky="w", pady=10)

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
        self.run_bg(job, done)

    def model_sites(self):
        if messagebox.askyesno("Free 3D models", "Open the free CC0 model sites?\n\nKenney, Quaternius and Poly Pizza "
                               "(CC0 filter). Download packs (.zip is fine) into your models folder, then press "
                               "Rescan. CC0 models are free for monetized videos, no credit needed."):
            for u in ("https://kenney.nl/assets/category:3D", "https://quaternius.com/",
                      "https://poly.pizza/search?license=CC0"):
                webbrowser.open(u)
            self.open_models()

    def _browse(self, key, folder=False):
        p = filedialog.askdirectory() if folder else filedialog.askopenfilename(filetypes=[("Workflow", "*.json")])
        if p:
            self.v[key].set(p)

    # ------------------------------------------------------------------ 3D kit tab
    def _build_kit(self):
        from vid3d import models, envs, scenes
        t = tk.Text(self.tab_kit, wrap="word", font=("Segoe UI", 10))
        t.pack(fill="both", expand=True)
        t.insert("end", "Everything the AI writer (and you, in Edit scenes) can put in a 3D scene.\n\n")
        t.insert("end", "SCENE TYPES\n")
        for k, v in scenes.TYPES.items():
            t.insert("end", f"  {k}: {v}\n")
        t.insert("end", "\nENVIRONMENTS (\"env\")\n")
        for k, v in envs.ENVS.items():
            t.insert("end", f"  {k}: {v[1]}\n")
        t.insert("end", f"\nOBJECTS (\"model\") — {len(models.MODELS)}\n")
        for k, v in sorted(models.MODELS.items()):
            t.insert("end", f"  {k}: {v[1]}\n")
        t.insert("end", "\nWHERE: " + ", ".join(scenes.WHERE) + "\n")
        t.insert("end", "ACTION: " + ", ".join(scenes.ACTIONS) + "\n")
        t.insert("end", "CAMERA: " + ", ".join(scenes.CAMERAS) + "\n")
        from vid3d import particles
        t.insert("end", "\nEFFECTS (on an object: \"effect\": \"smoke\"; for the whole scene: \"effects\": [\"rain\"])\n")
        for k, v in particles.EFFECTS.items():
            t.insert("end", f"  {k}: {v}\n")
        t.insert("end", '\nPeople can interact: {"model": "scientist", "action": "walk_to", "to": "astronaut"}, '
                        '"point_at", "talk", "look_at", "wave". 3D words: {"model": "text", "text": "1969"}.\n'
                        'Anything else ("giraffe", "piano") is looked up in your models3d folder (and Poly Pizza '
                        'if turned on).\nThings appear when the narration names them.\n')
        t.insert("end", '\nExample:\n{"type": "world", "env": "moon", "camera": "orbit", "objects": [\n'
                        '  {"model": "lander", "where": "center"},\n'
                        '  {"model": "astronaut", "where": "left", "action": "walk", "label": "Neil Armstrong"},\n'
                        '  {"model": "flag", "where": "right"}]}\n')
        t.configure(state="disabled")

    # ------------------------------------------------------------------ settings plumbing
    def collect(self):
        from vid3d import tts, voicefx
        s = self.s
        for k, var in self.v.items():
            val = var.get()
            if k in ("fps", "workers", "shorts_count", "short_seconds"):
                try:
                    val = int(float(val))
                except ValueError:
                    val = s.get(k)
            s[k] = val
        s["voice"] = next((v for v, l in self.voice_choices if l == self.voice_var.get()), s.get("voice"))
        s["voice_style"] = next((k for k, v in tts.STYLES.items() if v["name"] == self.style_var.get()), "natural")
        s["tts_speed"] = float(self.speed_var.get())
        s["voice_polish"] = next((k for k, v in voicefx.PRESETS.items() if v == self.polish_var.get()), "clean")
        mv = self.music_var.get()
        s["music"] = next((k for k, l in self.music_choices if l == mv), mv if os.path.isfile(mv) else "none")
        s["music_volume"] = round(float(self.mvol.get()), 3)
        s["sfx"] = self.sfx_var.get()
        cloud = s.get("cloud") or {}
        for (prov, need), var in self.key_vars.items():
            cloud.setdefault(prov, {})[need] = var.get().strip()
        s["cloud"] = cloud
        s["minutes"] = int(self.minutes.get())
        s["pictures"] = self.pics.get().lower()
        s["picture_style"] = next((k for k, v in PIC_STYLES.items() if v == self.pic_style.get()), "mixed")
        s["format_choice"] = self.fmt.get()
        return s

    def save_all(self):
        save_settings(self.collect())
        self.log("Settings saved.")

    def pick_music(self):
        p = filedialog.askopenfilename(filetypes=[("Audio", "*.mp3 *.wav *.m4a *.ogg *.flac")])
        if p:
            self.music_var.set(p)

    # ------------------------------------------------------------------ threading helpers
    def log(self, msg):
        self.q.put(("log", str(msg)))

    def _poll(self):
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == "log":
                    self.logbox.insert("end", val + "\n")
                    self.logbox.see("end")
                    self.status.set(val[:140])
                elif kind == "prog":
                    self.pbar["value"] = val * 1000
                elif kind == "call":
                    val()
        except queue.Empty:
            pass
        self.after(100, self._poll)

    def run_bg(self, fn, done=None):
        if self.busy:
            messagebox.showinfo("3D Explainer", "Still working on the last job. Press Stop first if you want.")
            return
        self.busy = True
        self.cancel_flag = False
        self.collect()

        def worker():
            try:
                res = fn()
                if done:
                    self.q.put(("call", lambda: done(res)))
            except Exception as e:
                from vid3d.pipeline import Cancelled
                if isinstance(e, Cancelled) or "Cancelled" in str(e):
                    self.log("Stopped.")
                else:
                    self.log("⚠ " + str(e))
                    with open(os.path.join(APP_DIR, "crash.log"), "a", encoding="utf-8") as f:
                        f.write(traceback.format_exc() + "\n")
            finally:
                self.busy = False
        threading.Thread(target=worker, daemon=True).start()

    def stop(self):
        self.cancel_flag = True
        self.log("Stopping after the current step…")

    def _cancel(self):
        return self.cancel_flag

    def _prog(self, x):
        self.q.put(("prog", x))

    # ------------------------------------------------------------------ actions
    def _llm(self):
        from vid3d.script import Ollama
        llm = Ollama(self.s.get("ollama_url", "http://localhost:11434"))
        llm.auto_model(self.s.get("ollama_model", ""), self.log, self._cancel)
        return llm

    def _write(self):
        from vid3d import script, sources
        text = self.src_text.get("1.0", "end").strip()
        if not text:
            raise RuntimeError("Type a topic, paste an article or a link first.")
        mode = self.src_mode.get()
        fmt = self.fmt.get()
        llm = self._llm()
        self.log(f"AI writer: {llm.model}")
        if mode == "script":
            title = text.split("\n", 1)[0][:80] if len(text.split("\n", 1)[0].split()) <= 12 else "My video"
            return script.project_from_text(llm, text, title, self.log, self._cancel, True, fmt == "short")
        source = None
        topic = text
        if mode in ("link", "article"):
            self.log("Reading the source…")
            source = sources.load_source(text)
            topic = source["title"]
            extra = self.extra.get().strip()
            if extra:
                topic += f" (focus: {extra})"
        if fmt == "short":
            return script.generate_short(llm, topic, int(self.s.get("short_seconds", 50)), log=self.log,
                                         cancel=self._cancel, source=source, language=self.s.get("language"))
        return script.generate_project(llm, topic, int(self.minutes.get()), self.s.get("audience"),
                                       self.s.get("tone"), self.extra.get().strip(), self.log, self._prog,
                                       self._cancel, source, self.s.get("language", "English"))

    def write_only(self):
        def done(p):
            self.set_project(p)
            self.save_project(quiet=True)
            self.log("Script ready. Check the scenes in 'Edit scenes', then press Render.")
            self.nb.select(self.tab_edit)
        self.run_bg(self._write, done)

    def make_all(self):
        def job():
            p = self._write()
            self.q.put(("call", lambda: self.set_project(p)))
            self._save_project_file(p)
            return self._render(p)
        self.run_bg(job, self._render_done)

    def render(self):
        if not self.project:
            messagebox.showinfo("3D Explainer", "Write a script first (or open a project).")
            return
        self.apply_slide(quiet=True)
        p = copy.deepcopy(self.project)
        self.run_bg(lambda: self._render(p), self._render_done)

    def _render(self, p):
        from vid3d.pipeline import render_project, slugify
        from vid3d.script import finish
        finish(p["slides"])
        s = dict(self.s)
        if self.fmt.get() == "long":
            s["make_shorts"] = False
        elif self.fmt.get() == "both":
            s["make_shorts"] = True
        out = os.path.join(OUTPUT, slugify(p.get("title", "video")))
        return render_project(p, s, out, self.log, self._prog, self._cancel)

    def _render_done(self, res):
        self.last_result = res
        for b in (self.btn_open_video, self.btn_open_folder, self.btn_desc):
            b.configure(state="normal")
        n = len(res.get("shorts") or [])
        self.status.set(f"Done! {os.path.basename(res['video'])}" + (f" + {n} Shorts" if n else ""))
        self._prog(1.0)

    def open_video(self):
        if self.last_result:
            open_path(self.last_result["video"])

    def open_folder(self):
        if self.last_result:
            open_path(os.path.dirname(self.last_result["video"]))

    def open_desc(self):
        if self.last_result:
            open_path(self.last_result["description"])

    def suggest(self):
        niche = self.src_text.get("1.0", "end").strip() if self.src_mode.get() == "topic" else ""

        def job():
            from vid3d import script
            return script.suggest_topics(self._llm(), niche[:120], 12, self.log, self._cancel, self.fmt.get() == "short")

        def done(topics):
            win = tk.Toplevel(self)
            win.title("Pick a topic")
            lb = tk.Listbox(win, width=90, height=14, font=("Segoe UI", 10))
            lb.pack(padx=10, pady=10)
            for t in topics:
                lb.insert("end", t["title"] + (f"  —  {t['hook']}" if t["hook"] else ""))

            def use(_=None):
                sel = lb.curselection()
                if sel:
                    self.src_mode.set("topic")
                    self.src_text.delete("1.0", "end")
                    self.src_text.insert("1.0", topics[sel[0]]["title"])
                    win.destroy()
            lb.bind("<Double-1>", use)
            ttk.Button(win, text="Use this topic", command=use).pack(pady=(0, 10))
        self.run_bg(job, done)

    def list_models(self):
        def job():
            from vid3d.script import Ollama
            llm = Ollama(self.s.get("ollama_url", "http://localhost:11434"))
            llm.ensure_running(self.log)
            return llm.list_models()

        def done(ms):
            for w in self.tab_settings.grid_slaves(row=2, column=1):
                w.configure(values=ms)
            self.log("Models: " + (", ".join(ms) or "none yet (one downloads automatically)"))
        self.run_bg(job, done)

    def check_setup(self):
        def job():
            from vid3d import ffmpeg_util
            from vid3d.script import Ollama
            self.log("ffmpeg: " + ffmpeg_util.ffmpeg_exe())
            self.log("NVIDIA encoder: " + ("yes" if ffmpeg_util.nvenc_available() else "no (CPU encoding)"))
            llm = Ollama(self.s.get("ollama_url"))
            self.log("Ollama: " + ("running" if llm.is_up() else "not running (it starts when needed)"))
            from vid3d.frames import preview
            from vid3d import engine, lib3d
            import time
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
            self.log(f"3D model library: {lib3d.count()} models")
            self.log(f"CPU cores: {os.cpu_count()}")
        self.run_bg(job)

    def update_app(self):
        def job():
            from vid3d import updater
            new, changed = updater.check(REPO)
            if not changed:
                self.log("You have the newest version.")
                return False
            self.log(f"Updating to: {new['message']}")
            updater.apply_update(REPO, log=self.log)
            return True

        def done(changed):
            if changed and messagebox.askyesno("3D Explainer", "Updated. Restart now?"):
                from vid3d import updater
                updater.restart()
        self.run_bg(job, done)

    # ------------------------------------------------------------------ projects
    def set_project(self, p):
        self.project = p
        self.refresh_list()
        if p.get("slides"):
            self.slide_list.selection_clear(0, "end")
            self.slide_list.selection_set(0)
            self.show_slide()
        if p.get("format") == "short":
            self.fmt.set("short")

    def _save_project_file(self, p):
        from vid3d.pipeline import slugify
        os.makedirs(PROJECTS, exist_ok=True)
        path = os.path.join(PROJECTS, slugify(p.get("title", "video")) + ".json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(p, f, indent=2, ensure_ascii=False)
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
            with open(p, encoding="utf-8") as f:
                self.set_project(json.load(f))
            self.project_path = p
            self.log(f"Opened {p}")

    def refresh_list(self):
        self.slide_list.delete(0, "end")
        for i, sl in enumerate((self.project or {}).get("slides", [])):
            kind = (sl.get("scene") or {}).get("type", "world")
            env = (sl.get("scene") or {}).get("env", "")
            self.slide_list.insert("end", f"{i + 1:>3}. [{kind}{'/' + env if env and kind == 'world' else ''}] "
                                          f"{sl.get('caption') or sl.get('narration', '')[:40]}")

    def _sel(self):
        s = self.slide_list.curselection()
        return s[0] if s else None

    def show_slide(self):
        i = self._sel()
        if i is None or not self.project:
            return
        sl = self.project["slides"][i]
        self._shown = i
        for w, val in ((self.e_section, sl.get("section", "")), (self.e_caption, sl.get("caption", ""))):
            w.delete(0, "end")
            w.insert(0, val)
        self.e_narr.delete("1.0", "end")
        self.e_narr.insert("1.0", sl.get("narration", ""))
        self.e_scene.delete("1.0", "end")
        self.e_scene.insert("1.0", json.dumps(sl.get("scene") or {}, indent=2, ensure_ascii=False))
        self.real_img.set(sl.get("visual") == "comfy")
        self.e_photo.delete(0, "end")
        ph = sl.get("photo") or {}
        self.e_photo.insert(0, sl.get("photo_query") or ph.get("query", ""))
        self.photo_info.set("✓ found" if ph.get("_path") else "")

    def apply_slide(self, quiet=False):
        i = getattr(self, "_shown", None)
        if i is None or not self.project or i >= len(self.project["slides"]):
            return
        sl = self.project["slides"][i]
        sl["section"] = self.e_section.get().strip()
        sl["caption"] = self.e_caption.get().strip()
        sl["narration"] = self.e_narr.get("1.0", "end").strip()
        sl["visual"] = "comfy" if self.real_img.get() else "3d"
        q = self.e_photo.get().strip()
        if q != (sl.get("photo_query") or (sl.get("photo") or {}).get("query", "")):
            sl.pop("photo", None)  # a new search: found again when rendering
        sl["photo_query"] = q
        if not q:
            sl.pop("photo", None)
        try:
            sl["scene"] = json.loads(self.e_scene.get("1.0", "end"))
        except json.JSONDecodeError as e:
            if not quiet:
                messagebox.showerror("3D Explainer", f"The scene isn't valid JSON: {e}")
            return
        self.refresh_list()
        self.slide_list.selection_set(i)

    def preview_slide(self):
        self.apply_slide()
        i = getattr(self, "_shown", None)
        if i is None:
            return
        sl = copy.deepcopy(self.project["slides"][i])

        def job():
            from vid3d.frames import preview
            short = self.fmt.get() == "short" or self.project.get("format") == "short"
            W, H = (360, 640) if short else (800, 450)
            return preview(sl.get("scene") or {}, sl, W, H, theme=self.s.get("theme", "Clean"), seed=i)

        def done(img):
            from PIL import ImageTk
            self._preview_img = ImageTk.PhotoImage(img)
            self.prev_label.configure(image=self._preview_img)
        self.run_bg(job, done)

    def guess_scene(self):
        from vid3d.scenes import guess_scene
        self.e_scene.delete("1.0", "end")
        self.e_scene.insert("1.0", json.dumps(guess_scene(self.e_narr.get("1.0", "end"), self._sel() or 0),
                                              indent=2))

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
        self.run_bg(job, done)

    def hear_slide(self):
        text = self.e_narr.get("1.0", "end").strip()
        self._say(text)

    def preview_voice(self):
        self._say("Hello! This is how your 3D explainer video will sound. Let's take a trip to the Moon.")

    def _say(self, text):
        def job():
            from vid3d import tts
            import tempfile
            path = os.path.join(tempfile.gettempdir(), "explainer3d_preview.wav")
            tts.preview(self.s, text, path, self.log)
            return path
        self.run_bg(job, open_path)

    def add_slide(self):
        if self.project is None:
            self.project = {"title": "My video", "format": "long", "slides": []}
        i = (self._sel() if self._sel() is not None else len(self.project["slides"]) - 1) + 1
        self.project["slides"].insert(i, {"section": "", "narration": "New slide.", "caption": "",
                                          "scene": {"type": "world", "env": "studio",
                                                    "objects": [{"model": "lightbulb", "where": "center"}]}})
        self.refresh_list()
        self.slide_list.selection_set(i)
        self.show_slide()

    def del_slide(self):
        i = self._sel()
        if i is None:
            return
        del self.project["slides"][i]
        self._shown = None
        self.refresh_list()

    def move_slide(self, d):
        i = self._sel()
        if i is None:
            return
        j = i + d
        sl = self.project["slides"]
        if 0 <= j < len(sl):
            self.apply_slide(quiet=True)
            sl[i], sl[j] = sl[j], sl[i]
            self.refresh_list()
            self.slide_list.selection_set(j)
            self.show_slide()

    def _close(self):
        try:
            save_settings(self.collect())
        except Exception:
            pass
        self.destroy()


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
