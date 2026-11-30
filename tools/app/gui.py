"""vid2hkx Converter: the window. Video in, Skyrim SE animation mod out.

Start it with vid2hkx.bat (project root), or drag a video onto vid2hkx.bat. All work happens in pipeline.py; this
file is only the interface, so everything it does can also be done from vid2hkx_cli.py (same job format).
Drag-and-drop *into* the window works if the optional package tkinterdnd2 is installed; otherwise use Browse or
drop the video onto vid2hkx.bat.
"""
import json
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pipeline  # noqa: E402

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD  # optional
    HAVE_DND = True
except Exception:  # noqa: BLE001
    HAVE_DND = False

APP_DIR = os.path.dirname(os.path.abspath(__file__))
LAST_JOB = os.path.join(APP_DIR, "last_job.json")
APP_NAME = "Coronerra's Animation Revolution (AR27)"
APP_VERSION = "0.0.2 experimental"
BANNER = os.path.join(APP_DIR, "assets", "ar27_banner.jpg")
BANNER_MAX_H = 150
# dark theme, taken from the banner: near-black panels, AR27 cyan accent, gold for headings
C = dict(bg="#0b0f14", panel="#121820", field="#1a222c", border="#2a3644", text="#e3e8ee", dim="#8b97a5",
         accent="#3cc8f0", accent_dark="#1f8fb3", gold="#d9b45a", warn="#e8a33c", bad="#e5534b")
MODES = [  # (job "output", tab title, what the tab makes, Process button text)
    ("animation", "Animation", "Video -> plain .hkx animation files (one per body). For a vanilla replacer, Blender, "
                               "or your own mods.", "Make animation"),
    ("oar", "OAR mod", "Video -> an Open Animation Replacer mod that replaces a game animation (male and female "
                       "files, priority, who it plays for).", "Make OAR mod"),
    ("ostim", "OStim pack", "Video (1-4 people) or .hkx files you already have -> an AR27 OStim test pack: AR27 menu "
                            "icon, clothes stay on, ready for Pandora.", "Make OStim pack"),
]
TARGETS = [  # (label, file). Any other file name can be typed in.
    ("Standing idle (mt_idle.hkx)", "mt_idle.hkx"),
    ("Idle, weapon out 1-hand (1hm_idle.hkx)", "1hm_idle.hkx"),
    ("Sneak idle (sneakmtidle.hkx)", "sneakmtidle.hkx"),
]
PREV_W, PREV_H = 380, 540            # "Who to convert" preview size (px)
VIDEO_TYPES = [("Video", "*.mp4 *.mov *.mkv *.avi *.webm *.m4v"), ("All files", "*.*")]
TWEAKS = [  # key, label, min, max, resolution, tooltip
    ("floor", "Shoulder height at rest (units vs Skyrim rest)", -4.0, 5.0, 0.5,
     "Raise if shoulders look dropped/sloped; lower if they look shrugged."),
    ("ratio", "Shoulder lift when arms go up", 0.0, 0.6, 0.05,
     "How much the shoulder rises as the arm is raised past 30 degrees."),
    ("ua_cancel", "Upper-arm twist smoothing", 0.0, 1.0, 0.05,
     "Higher = skin near the shoulder twists less (fixes a 'pop' between deltoid and bicep)."),
    ("hinge_max_deg", "Max finger bend (degrees)", 60.0, 120.0, 5.0,
     "Limit on how far finger joints curl toward the palm."),
]


class Tooltip:
    """Dark hover help for a widget."""

    def __init__(self, widget, text):
        self.w, self.text, self.tip = widget, text, None
        widget.bind("<Enter>", self.show, add="+")
        widget.bind("<Leave>", self.hide, add="+")

    def show(self, _e=None):
        if self.tip:
            return
        x = self.w.winfo_rootx() + 10
        y = self.w.winfo_rooty() + self.w.winfo_height() + 4
        self.tip = tk.Toplevel(self.w)
        self.tip.wm_overrideredirect(True)
        self.tip.wm_geometry(f"+{x}+{y}")
        tk.Label(self.tip, text=self.text, bg=C["field"], fg=C["text"], wraplength=340, justify="left",
                 relief="solid", bd=1, padx=6, pady=4, font=("Segoe UI", 9)).pack()

    def hide(self, _e=None):
        if self.tip:
            self.tip.destroy()
            self.tip = None


class App:
    def __init__(self, root, initial_video=None):
        self.root = root
        self.worker = None
        self.job_runner = None
        self.q = queue.Queue()
        self.last_result = None
        self.person = None                # multi-person clips: the chosen person's id (FAB track id), None = only one
        self.person_sex = {}              # {person id: "male" | "female" | "skip"} (OStim scenes)
        self.person_actor = {}            # {person id: OStim actor number, 1-based} (OStim scenes)
        self.person_any = {}              # {person id: True}: either sex can play that role (OStim scenes)
        self.people = None                # people.json of the tracked clip (None = not tracked yet)
        self._pv_video = None             # the video the preview panel shows
        self._pv_cap = None
        self._pv_img = None
        self._pv_geom = None
        self._pv_fps = 30.0
        root.title(f"{APP_NAME}: Converter v{APP_VERSION}")
        root.geometry("1420x1025")      # fits a 1080p screen with the taskbar
        root.minsize(1240, 760)
        self._apply_theme()
        self._build()
        self._load_job_into_form(self._initial_job())
        if initial_video:
            self.var["video"].set(initial_video)
            self._video_changed()
        root.after(100, self._poll)

    # ---------- look ----------
    def _apply_theme(self):
        r = self.root
        r.configure(bg=C["bg"])
        s = ttk.Style(r)
        s.theme_use("clam")
        s.configure(".", background=C["bg"], foreground=C["text"], fieldbackground=C["field"],
                    bordercolor=C["border"], lightcolor=C["border"], darkcolor=C["border"],
                    troughcolor=C["field"], focuscolor=C["accent"], selectbackground=C["accent_dark"],
                    selectforeground="#ffffff", font=("Segoe UI", 10))
        s.configure("TFrame", background=C["bg"])
        s.configure("TLabel", background=C["bg"], foreground=C["text"])
        s.configure("Dim.TLabel", background=C["bg"], foreground=C["dim"])
        s.configure("TLabelframe", background=C["bg"], bordercolor=C["border"], relief="solid")
        s.configure("TLabelframe.Label", background=C["bg"], foreground=C["gold"], font=("Segoe UI Semibold", 11))
        s.configure("TCheckbutton", background=C["bg"], foreground=C["text"], indicatorbackground=C["field"],
                    indicatorforeground=C["accent"])
        s.map("TCheckbutton", background=[("active", C["bg"])], foreground=[("disabled", C["dim"])],
              indicatorbackground=[("selected", C["accent_dark"]), ("active", C["border"])])
        s.configure("TRadiobutton", background=C["bg"], foreground=C["text"], indicatorbackground=C["field"],
                    indicatorforeground=C["accent"])
        s.map("TRadiobutton", background=[("active", C["bg"])],
              indicatorbackground=[("selected", C["accent_dark"]), ("active", C["border"])])
        s.configure("TEntry", fieldbackground=C["field"], foreground=C["text"], insertcolor=C["text"], padding=4)
        s.configure("TCombobox", fieldbackground=C["field"], background=C["field"], foreground=C["text"],
                    arrowcolor=C["accent"], padding=3)
        s.map("TCombobox", fieldbackground=[("readonly", C["field"])], foreground=[("readonly", C["text"])],
              selectbackground=[("readonly", C["field"])], selectforeground=[("readonly", C["text"])])
        r.option_add("*TCombobox*Listbox.background", C["field"])
        r.option_add("*TCombobox*Listbox.foreground", C["text"])
        r.option_add("*TCombobox*Listbox.selectBackground", C["accent_dark"])
        s.configure("TButton", background=C["panel"], foreground=C["text"], bordercolor=C["border"], padding=(10, 5))
        s.map("TButton", background=[("active", C["border"]), ("disabled", C["bg"])],
              foreground=[("disabled", C["dim"])])
        s.configure("Accent.TButton", background=C["accent_dark"], foreground="#ffffff",
                    font=("Segoe UI Semibold", 11), padding=(18, 7))
        s.map("Accent.TButton", background=[("active", C["accent"]), ("disabled", C["panel"])],
              foreground=[("disabled", C["dim"])])
        s.configure("TNotebook", background=C["bg"], bordercolor=C["border"])
        s.configure("TNotebook.Tab", background=C["panel"], foreground=C["dim"], padding=(14, 4))
        s.map("TNotebook.Tab", background=[("selected", C["field"])], foreground=[("selected", C["accent"])])
        s.configure("Horizontal.TProgressbar", background=C["accent"], troughcolor=C["field"], bordercolor=C["border"])
        s.configure("Horizontal.TScale", background=C["accent_dark"], troughcolor=C["field"])
        s.configure("Vertical.TScrollbar", background=C["panel"], troughcolor=C["bg"], arrowcolor=C["dim"])

    def _build_banner(self, parent):
        self.banner_lbl = tk.Label(parent, bg=C["bg"], bd=0, highlightthickness=0)
        self.banner_lbl.pack(fill="x")
        self._banner_src = None
        try:
            from PIL import Image
            self._banner_src = Image.open(BANNER)
        except Exception:  # noqa: BLE001  (no Pillow / no file: text title instead)
            self.banner_lbl.config(text=f"{APP_NAME}  v{APP_VERSION}", fg=C["gold"], font=("Georgia", 22, "bold"))
            return
        self._banner_w = 0
        self.banner_lbl.bind("<Configure>", self._fit_banner)

    def _fit_banner(self, event):
        w = max(200, event.width)
        if abs(w - self._banner_w) < 8:
            return
        self._banner_w = w
        from PIL import Image, ImageTk
        iw, ih = self._banner_src.size
        scale = min(w / iw, BANNER_MAX_H / ih)                  # fit, at most BANNER_MAX_H tall
        img = self._banner_src.resize((max(1, int(iw * scale)), max(1, int(ih * scale))), Image.LANCZOS)
        self._banner_img = ImageTk.PhotoImage(img)              # keep a reference (Tk would drop it)
        self.banner_lbl.config(image=self._banner_img, height=img.size[1])

    # ---------- layout ----------
    def _build(self):
        self.var = {}
        pad = dict(padx=6, pady=3)
        self._build_banner(self.root)
        body = ttk.Frame(self.root)
        body.pack(fill="both", expand=True)
        self._build_people(body)
        main = ttk.Frame(body, padding=8)
        main.pack(side="left", fill="both", expand=True)

        # tabs at the top: one per kind of output. The shared panels (video/output, options, buttons) are
        # children of `main` and get re-packed into whichever tab is open (_on_tab).
        self.tabs = ttk.Notebook(main)
        self.tabs.pack(fill="x")
        self.pages, self.page_mid = {}, {}
        for key, title, what, _btn in MODES:
            pg = ttk.Frame(self.tabs, padding=(6, 4, 6, 0))
            self.tabs.add(pg, text=f"   {title}   ")
            ttk.Label(pg, text=what, style="Dim.TLabel").pack(anchor="w", pady=(0, 4))
            mid = ttk.Frame(pg)
            mid.pack(fill="x", pady=4)
            self.pages[key], self.page_mid[key] = pg, mid

        # input / output (shared)
        io = self.io = ttk.LabelFrame(main, text="1. Video and output", padding=6)
        self.var["video"] = tk.StringVar()
        vlab = ttk.Label(io, text="Video:")
        vlab.grid(row=0, column=0, sticky="w", **pad)
        e = ttk.Entry(io, textvariable=self.var["video"])
        e.grid(row=0, column=1, sticky="ew", **pad)
        e.bind("<FocusOut>", lambda _e: self._video_changed())
        vbr = ttk.Button(io, text="Browse...", command=self._browse_video)
        vbr.grid(row=0, column=2, **pad)
        drop_text = ("Drop a video file here" if HAVE_DND else
                     "Tip: drag a video onto vid2hkx.bat to open it here (in-window drop needs tkinterdnd2)")
        self.drop = tk.Label(io, text=drop_text, height=1, pady=4, bg=C["field"], fg=C["accent"], relief="flat",
                             highlightthickness=1, highlightbackground=C["accent_dark"], font=("Segoe UI", 10, "italic"))
        self.drop.grid(row=1, column=0, columnspan=3, sticky="ew", **pad)
        if HAVE_DND:
            for target in (self.drop, e):         # the drop zone and the video box both accept a dropped file
                target.drop_target_register(DND_FILES)
                target.dnd_bind("<<Drop>>", self._on_drop)
        self.info = ttk.Label(io, text="No video selected.", style="Dim.TLabel")
        self.info.grid(row=2, column=0, columnspan=3, sticky="w", **pad)
        self.video_rows = [vlab, e, vbr, self.drop, self.info]      # hidden when an OStim pack is made from .hkx
        self.var["output_dir"] = tk.StringVar()
        ttk.Label(io, text="Output folder:").grid(row=3, column=0, sticky="w", **pad)
        oe = ttk.Entry(io, textvariable=self.var["output_dir"])
        oe.grid(row=3, column=1, sticky="ew", **pad)
        oe.bind("<FocusOut>", lambda _e: self._people_refresh())
        ttk.Button(io, text="Browse...", command=self._browse_out).grid(row=3, column=2, **pad)
        self.var["mod_name"] = tk.StringVar()
        ttk.Label(io, text="Mod name:").grid(row=4, column=0, sticky="w", **pad)
        ttk.Entry(io, textvariable=self.var["mod_name"]).grid(row=4, column=1, sticky="ew", **pad)
        ttk.Label(io, text="(blank = from the name)", style="Dim.TLabel").grid(row=4, column=2, sticky="w")
        io.columnconfigure(1, weight=1)

        # tab panels ("2. ...")
        self._build_tab_animation(self.page_mid["animation"], pad)
        self._build_tab_oar(self.page_mid["oar"], pad)
        self._build_tab_ostim(self.page_mid["ostim"], pad)

        # options (shared; Blender export is in every tab)
        op = self.op = ttk.LabelFrame(main, text="3. Options", padding=6)
        opts = [("fingers", "Track fingers (FAH)"), ("hand_orient", "Hand orientation from FAH"),
                ("hand_contact", "Hand-to-head contact fix"), ("foot_lock", "Lock planted feet"),
                ("airborne", "Keep jumps"), ("preview", "Make a preview video"),
                ("blender_le", "Also export for Blender (LE)")]
        half = (len(opts) + 1) // 2             # two columns of checkboxes (keeps the window within 1080p)
        for i, (k, lab) in enumerate(opts):
            self.var[k] = tk.BooleanVar()
            ttk.Checkbutton(op, text=lab, variable=self.var[k]).grid(row=i % half, column=i // half, sticky="w",
                                                                    padx=6, pady=1)
        nr = half
        ttk.Label(op, text="Loop blend (s):").grid(row=nr, column=0, columnspan=2, sticky="w", padx=6, pady=(6, 0))
        self.var["loop_blend"] = tk.DoubleVar()
        ttk.Scale(op, from_=0.0, to=1.5, variable=self.var["loop_blend"], orient="horizontal").grid(
            row=nr + 1, column=0, columnspan=2, sticky="ew", padx=6)
        self.loop_lbl = ttk.Label(op, text="")
        self.loop_lbl.grid(row=nr + 2, column=0, columnspan=2, sticky="w", padx=6)
        self.var["loop_blend"].trace_add("write", lambda *_: self.loop_lbl.config(
            text=f"{self.var['loop_blend'].get():.2f} s (0 = not looping)"))
        op.columnconfigure((0, 1), weight=1)

        # actions (shared)
        act = self.act = ttk.Frame(main)
        self.btn_go = ttk.Button(act, text="Process video", command=self._start, style="Accent.TButton")
        self.btn_go.pack(side="left")
        self.btn_cancel = ttk.Button(act, text="Cancel", command=self._cancel, state="disabled")
        self.btn_cancel.pack(side="left", padx=4)
        ttk.Button(act, text="Save job...", command=self._save_job).pack(side="left", padx=(16, 4))
        ttk.Button(act, text="Load job...", command=self._load_job).pack(side="left")
        self.btn_open = ttk.Button(act, text="Open output folder", command=self._open_out, state="disabled")
        self.btn_open.pack(side="right")
        self.btn_prev = ttk.Button(act, text="Open preview", command=self._open_preview, state="disabled")
        self.btn_prev.pack(side="right", padx=4)
        self.tabs.bind("<<NotebookTabChanged>>", self._on_tab)
        self._on_tab()
        self.prog = ttk.Progressbar(main, maximum=len(pipeline.STEPS))
        self.prog.pack(fill="x", pady=(2, 0))
        self.step_lbl = ttk.Label(main, text="Ready.", foreground=C["accent"])
        self.step_lbl.pack(anchor="w")

        # bottom: manual adjustment (left) | log (right)
        bottom = ttk.Frame(main)
        bottom.pack(fill="both", expand=True, pady=(4, 0))
        adj = ttk.LabelFrame(bottom, text="4. Manual adjustment (per body; hover for help)", padding=6)
        adj.pack(side="left", fill="y", padx=(0, 4))
        nb = ttk.Notebook(adj)
        nb.pack(fill="x")
        self.tweak_vars = {}
        for body in ("male", "female"):
            fr = ttk.Frame(nb, padding=4)
            nb.add(fr, text=body.capitalize())
            self.tweak_vars[body] = {}
            for i, (k, lab, lo, hi, res, tip) in enumerate(TWEAKS):
                v = tk.DoubleVar()
                self.tweak_vars[body][k] = v
                lab_w = ttk.Label(fr, text=lab)
                lab_w.grid(row=i, column=0, sticky="w", padx=4, pady=2)
                sc = tk.Scale(fr, from_=lo, to=hi, resolution=res, orient="horizontal", variable=v, length=190,
                              showvalue=False, width=12, sliderlength=18, bg=C["accent_dark"], troughcolor=C["field"],
                              activebackground=C["accent"], highlightthickness=0, bd=0, sliderrelief="flat")
                sc.grid(row=i, column=1, sticky="w", pady=2)
                val = ttk.Label(fr, width=5, foreground=C["accent"])
                val.grid(row=i, column=2, sticky="w")
                v.trace_add("write", lambda *_a, lbl=val, var=v, r=res: lbl.config(
                    text=f"{var.get():.0f}" if r >= 1 else f"{var.get():.2f}"))
                for w in (lab_w, sc):
                    Tooltip(w, tip)
            ttk.Button(fr, text=f"Reset to {body} preset",
                       command=lambda b=body: self._reset_tweaks(b)).grid(row=len(TWEAKS), column=0, sticky="w", pady=4)

        lf = ttk.LabelFrame(bottom, text="Log", padding=4)
        lf.pack(side="left", fill="both", expand=True)
        self.logbox = tk.Text(lf, height=9, wrap="word", font=("Consolas", 9), bg=C["panel"], fg=C["text"],
                              insertbackground=C["text"], relief="flat", highlightthickness=1,
                              highlightbackground=C["border"], selectbackground=C["accent_dark"])
        sb = ttk.Scrollbar(lf, command=self.logbox.yview)
        self.logbox.configure(yscrollcommand=sb.set)
        self.logbox.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

    def _bodies_row(self, parent, row):
        r = ttk.Frame(parent)
        r.grid(row=row, column=0, columnspan=2, sticky="w")
        ttk.Label(r, text="Bodies:").pack(side="left")
        ttk.Checkbutton(r, text="Male", variable=self.var["male"]).pack(side="left", padx=4)
        ttk.Checkbutton(r, text="Female", variable=self.var["female"]).pack(side="left", padx=4)

    def _trim_row(self, parent, row, pad):
        ttk.Label(parent, text="Trim (s): start").grid(row=row, column=0, sticky="w", **pad)
        tr = ttk.Frame(parent)
        tr.grid(row=row, column=1, sticky="w")
        ttk.Entry(tr, textvariable=self.var["trim_start"], width=6).pack(side="left")
        ttk.Label(tr, text=" end").pack(side="left")
        ttk.Entry(tr, textvariable=self.var["trim_end"], width=6).pack(side="left")
        ttk.Label(tr, text=" (0 = full)").pack(side="left")
        return tr

    def _build_tab_animation(self, mid, pad):
        for k in ("male", "female"):
            self.var[k] = tk.BooleanVar(value=True)
        for k in ("trim_start", "trim_end", "target_file", "anim_name"):
            self.var[k] = tk.StringVar()
        an = ttk.LabelFrame(mid, text="2. Animation", padding=6)
        an.pack(side="left", fill="both", expand=True, padx=(0, 4))
        self._bodies_row(an, 0)
        ttk.Label(an, text="Animation name:").grid(row=1, column=0, sticky="w", **pad)
        ttk.Entry(an, textvariable=self.var["anim_name"], width=24).grid(row=1, column=1, sticky="w", **pad)
        self._trim_row(an, 2, pad)
        self.var["vanilla_replace"] = tk.BooleanVar()
        vr = ttk.Checkbutton(an, text="Also place it as a vanilla replacement for:", variable=self.var["vanilla_replace"])
        vr.grid(row=3, column=0, columnspan=2, sticky="w", **pad)
        Tooltip(vr, "Loose files at the game's own path: the male file as meshes/actors/character/animations/<file>, "
                    "the female one under animations/female/<file>. Any OAR mod for the same animation wins over it.")
        ttk.Combobox(an, textvariable=self.var["target_file"], values=[t[1] for t in TARGETS], width=24).grid(
            row=4, column=1, sticky="w", **pad)
        self.var["make_zip"] = tk.BooleanVar()
        zb = ttk.Checkbutton(an, text="Also make a zip (to install with a mod manager)", variable=self.var["make_zip"])
        zb.grid(row=5, column=0, columnspan=2, sticky="w", **pad)
        Tooltip(zb, "Files: <name>_male.hkx / <name>_female.hkx in the output folder (plus the vanilla copies if "
                    "ticked). With this, also <mod name>.zip with everything in it, next to the folder. The OAR and OStim tabs always make a zip.")

    def _build_tab_oar(self, mid, pad):
        an = ttk.LabelFrame(mid, text="2. OAR mod", padding=6)
        an.pack(side="left", fill="both", expand=True, padx=(0, 4))
        self._bodies_row(an, 0)
        ttk.Label(an, text="Replaces:").grid(row=1, column=0, sticky="w", **pad)
        ttk.Combobox(an, textvariable=self.var["target_file"], values=[t[1] for t in TARGETS], width=24).grid(
            row=1, column=1, sticky="w", **pad)
        ttk.Label(an, text="OAR priority:").grid(row=2, column=0, sticky="w", **pad)
        self.var["oar_priority"] = tk.StringVar()
        ttk.Entry(an, textvariable=self.var["oar_priority"], width=14).grid(row=2, column=1, sticky="w", **pad)
        ttk.Label(an, text="Plays for:").grid(row=3, column=0, sticky="w", **pad)
        self.var["oar_conditions"] = tk.StringVar()
        ttk.Combobox(an, textvariable=self.var["oar_conditions"], values=["everyone", "player", "npcs"],
                     state="readonly", width=12).grid(row=3, column=1, sticky="w", **pad)
        self.var["write_loose_files"] = tk.BooleanVar()
        ttk.Checkbutton(an, text="Also write loose (non-OAR) files", variable=self.var["write_loose_files"]).grid(
            row=4, column=0, columnspan=2, sticky="w", **pad)
        self._trim_row(an, 5, pad)

    def _build_tab_ostim(self, mid, pad):
        an = ttk.LabelFrame(mid, text="2. OStim scene", padding=6)
        an.pack(side="left", fill="both", expand=True, padx=(0, 4))
        self.var["ostim_source"] = tk.StringVar(value="video")
        sr = ttk.Frame(an)
        sr.grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(sr, text="From:").pack(side="left")
        for val, lab in (("video", "the video (1-4 people)"), ("hkx", ".hkx files I already have")):
            ttk.Radiobutton(sr, text=lab, value=val, variable=self.var["ostim_source"],
                            command=self._ostim_source_changed).pack(side="left", padx=4)
        ttk.Label(an, text="Scene name:").grid(row=1, column=0, sticky="w", **pad)
        self.var["scene_name"] = tk.StringVar()
        ttk.Entry(an, textvariable=self.var["scene_name"], width=30).grid(row=1, column=1, sticky="ew", **pad)
        ttk.Label(an, text="OStimNet intent:").grid(row=2, column=0, sticky="w", **pad)
        self.var["ostim_intent"] = tk.StringVar(value="platonic")
        ie = ttk.Entry(an, textvariable=self.var["ostim_intent"], width=30)
        ie.grid(row=2, column=1, sticky="ew", **pad)
        Tooltip(ie, "OStimNet intent, typed by you. Default: platonic (kept out of romantic, lustful, dom and "
                    "aggressive scenes). If you change it, you decide what the scene is used for. Commas add "
                    "several; blank = none.")
        ttk.Label(an, text="Scene description:").grid(row=3, column=0, sticky="w", **pad)
        self.var["ostim_description"] = tk.StringVar()
        de = ttk.Entry(an, textvariable=self.var["ostim_description"], width=30)
        de.grid(row=3, column=1, sticky="ew", **pad)
        Tooltip(de, "What happens in the scene, for OStimNet/SkyrimNet (the AI uses it to talk about the scene). "
                    "Blank = OStimNet describes it automatically. {{scenedata.actors.0}} and {{scenedata.actors.1}} "
                    "are the actors' names.")
        # from video: trim + where to mark people
        self.ost_video = ttk.Frame(an)
        self.ost_video.grid(row=4, column=0, columnspan=2, sticky="ew")
        pf = self._trim_row(self.ost_video, 0, pad)       # the couple options share the trim row (1080p height)
        ttk.Label(self.ost_video, text="Mark each person M / F (or - to leave out) under the preview on the right.",
                  style="Dim.TLabel").grid(row=1, column=0, columnspan=2, sticky="w", **pad)
        for col, (k, text, tip) in enumerate((
                ("partner_spacing", "Keep bodies apart",
                 "The tracker guesses how far apart people are toward/away from the camera, and can put two bodies "
                 "inside each other (a hug). This pushes the actors apart just enough that their spines never "
                 "overlap. It allows for slim bodies only: fit your own body shapes with OStim's Align menu in game."),
                ("partner_hands", "Join hands that nearly meet",
                 "Where two actors' hands come close (about 30 cm or less), both arms bend so the hands meet, as in "
                 "a hand-hold. Hands are about the same size on every body, so this works for any BodySlide preset."))):
            self.var[k] = tk.BooleanVar(value=True)
            cb = ttk.Checkbutton(pf, text=text, variable=self.var[k])
            cb.pack(side="left", padx=(12, 0))
            Tooltip(cb, tip)
        # from .hkx: one row per actor
        self.ost_hkx = ttk.Frame(an)
        self.ost_hkx.grid(row=4, column=0, columnspan=2, sticky="ew")
        ttk.Label(self.ost_hkx, text="One .hkx per actor (SE or LE). AR27 files (..._1M.hkx, ..._2F.hkx) fill in "
                                     "the sex. Men go first; between two of the same sex, actor 1 leads. 'any' = "
                                     "either sex can play the role.", style="Dim.TLabel", wraplength=470,
                  justify="left").pack(anchor="w")
        self.hkx_rows_f = ttk.Frame(self.ost_hkx)
        self.hkx_rows_f.pack(fill="x", pady=2)
        self.hkx_rows = []
        b = ttk.Frame(self.ost_hkx)
        b.pack(fill="x")
        ttk.Button(b, text="+ Add actor", command=self._hkx_add).pack(side="left")
        ttk.Button(b, text="Remove last", command=self._hkx_remove).pack(side="left", padx=4)
        an.columnconfigure(1, weight=1)
        self._hkx_add()
        self._hkx_add()

    def _hkx_add(self, path="", sex=""):
        if len(self.hkx_rows) >= 5:
            return
        r = ttk.Frame(self.hkx_rows_f)
        r.pack(fill="x", pady=1)
        pv, sv = tk.StringVar(value=path), tk.StringVar(value=sex)
        ttk.Label(r, text=f"Actor {len(self.hkx_rows) + 1}:", width=8).pack(side="left")
        ttk.Entry(r, textvariable=pv, width=30).pack(side="left", fill="x", expand=True)
        ttk.Button(r, text="Browse...", command=lambda: self._hkx_browse(pv, sv)).pack(side="left", padx=4)
        ttk.Combobox(r, textvariable=sv, values=["male", "female", "any"], state="readonly", width=7).pack(side="left")
        self.hkx_rows.append((r, pv, sv))

    def _hkx_remove(self):
        if len(self.hkx_rows) > 1:
            self.hkx_rows.pop()[0].destroy()

    def _hkx_browse(self, pv, sv):
        import ostim_pack
        p = filedialog.askopenfilename(title="Choose an animation", filetypes=[("Havok animation", "*.hkx"),
                                                                                ("All files", "*.*")])
        if p:
            pv.set(p)
            hint = ostim_pack.sex_from_filename(p)       # ..._2F.hkx -> female
            if hint:
                sv.set(hint[1])

    def _mode(self):
        if not hasattr(self, "tabs"):
            return "oar"
        return MODES[self.tabs.index("current")][0]

    def _from_hkx(self):
        return self._mode() == "ostim" and self.var["ostim_source"].get() == "hkx"

    def _on_tab(self, _e=None):
        """Put the shared panels into the open tab: video/output on top, options next to the tab's panel,
        the buttons under them."""
        key = self._mode()
        pg, mid = self.pages[key], self.page_mid[key]
        for w in (self.io, self.op, self.act):
            w.pack_forget()
        self.io.pack(in_=pg, fill="x", before=mid)
        self.op.pack(in_=mid, side="left", fill="both", expand=True, padx=(4, 0))
        self.act.pack(in_=pg, fill="x", pady=(6, 2), after=mid)
        self._ostim_source_changed()

    def _ostim_source_changed(self):
        hkx = self._from_hkx()
        for w in self.video_rows:
            (w.grid_remove if hkx else w.grid)()
        if hasattr(self, "ost_video"):
            (self.ost_hkx if hkx else self.ost_video).tkraise()
            self.ost_video.grid() if not hkx else self.ost_video.grid_remove()
            self.ost_hkx.grid() if hkx else self.ost_hkx.grid_remove()
        self.btn_go.config(text=MODES[[m[0] for m in MODES].index(self._mode())][3])
        if hasattr(self, "psex"):
            self._people_sex_rows()
            self._people_draw()
            self._people_status()

    def _build_people(self, parent):
        """Right side: the video with a box around each tracked person; click one to choose who is converted."""
        side = ttk.LabelFrame(parent, text="Who to convert", padding=6)
        side.pack(side="right", fill="y", padx=(0, 8), pady=8)
        self.pcanvas = tk.Canvas(side, width=PREV_W, height=PREV_H, bg=C["panel"], highlightthickness=1,
                                 highlightbackground=C["border"], cursor="hand2")
        self.pcanvas.pack()
        self.pcanvas.bind("<Button-1>", self._people_click)
        self.pframe = tk.IntVar(value=0)
        self.pscale = tk.Scale(side, from_=0, to=0, orient="horizontal", variable=self.pframe, length=PREV_W,
                               showvalue=False, width=12, sliderlength=18, bg=C["accent_dark"], troughcolor=C["field"],
                               activebackground=C["accent"], highlightthickness=0, bd=0, sliderrelief="flat",
                               command=lambda _v: self._people_draw())
        self.pscale.pack(fill="x", pady=(6, 0))
        Tooltip(self.pscale, "Scrub through the video.")
        self.ptime = ttk.Label(side, text="", style="Dim.TLabel")
        self.ptime.pack(anchor="w")
        self.pstatus = ttk.Label(side, text="", wraplength=PREV_W, justify="left")
        self.pstatus.pack(anchor="w", fill="x", pady=(4, 4))
        self.psex = ttk.Frame(side)                 # one row per person: "1  [M] [F]" (OStim actor sex)
        self.psex.pack(anchor="w", fill="x")
        ttk.Button(side, text="Clear choice", command=self._people_clear).pack(anchor="w", pady=(4, 0))
        self._people_draw()
        self._people_status()

    def _people_refresh(self, keep_person=True):
        """Show the current video in the panel, with people boxes if this video + trim was already tracked into the
        chosen output folder (the tracking files say who is in it)."""
        vid = self.var["video"].get().strip().strip('"')
        if not keep_person:
            self.person = None
            self.person_sex = {}
            self.person_actor = {}
            self.person_any = {}
        self.people = None
        src = vid if vid and os.path.exists(vid) else None
        if src and self.var["output_dir"].get().strip():
            try:
                self.people = pipeline.tracked_people(self._form_to_job())
            except (ValueError, OSError):
                self.people = None
            if self.people and os.path.exists(self.people.get("clip", "")):
                src = self.people["clip"]          # frame numbers match the tracked (trimmed) clip
        if self._pv_cap is not None:
            self._pv_cap.release()
            self._pv_cap = None
        n = 0
        if src:
            try:
                import cv2
                self._pv_cap = cv2.VideoCapture(src)
                n = int(self._pv_cap.get(cv2.CAP_PROP_FRAME_COUNT))
                self._pv_fps = self._pv_cap.get(cv2.CAP_PROP_FPS) or 30.0
            except Exception:  # noqa: BLE001
                self._pv_cap = None
        self.pscale.config(to=max(0, n - 1))
        if self.people and self.people.get("people"):     # start on a frame where everyone is visible, apart
            ps = self.people["people"]
            T = self.people["frames"]
            self.pframe.set(max(range(T), key=lambda t: (sum(str(t) in p["boxes"] for p in ps),
                                                         -self._overlap(ps, str(t)), -abs(t - T // 2))))
        elif self.pframe.get() >= n:
            self.pframe.set(0)
        self._people_sex_rows()
        self._people_draw()
        self._people_status()

    @staticmethod
    def _overlap(ps, t):
        """Total box overlap (px^2) between people at frame t (the preview prefers frames where they're apart)."""
        bs = [p["boxes"][t] for p in ps if t in p["boxes"]]
        tot = 0.0
        for i in range(len(bs)):
            for k in range(i + 1, len(bs)):
                a, b = bs[i], bs[k]
                tot += max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
        return tot

    def _ostim(self):
        return self._mode() == "ostim"

    def _cast(self):
        """(order of person ids, unmarked people, problem) for the OStim scene (pipeline.ostim_cast)."""
        return pipeline.ostim_cast((self.people or {}).get("people") or [], self.person_sex, self.person_actor)

    def _people_sex_rows(self):
        for w in self.psex.winfo_children():
            w.destroy()
        if not self._ostim():
            return
        order, _, _ = self._cast()
        n_cast = len(order or [])
        for p in (self.people or {}).get("people", []):
            row = ttk.Frame(self.psex)
            row.pack(anchor="w", pady=1)
            ttk.Label(row, text=f"Person {p['label']}:", width=9).pack(side="left")
            for sx, lab in (("male", "M"), ("female", "F"), ("skip", "-")):
                on = self.person_sex.get(p["id"]) == sx
                b = tk.Button(row, text=lab, width=3, relief="sunken" if on else "raised", bd=1,
                              bg=C["gold"] if on else C["panel"], fg=C["bg"] if on else C["text"],
                              activebackground=C["accent"], command=lambda i=p["id"], v=sx: self._set_sex(i, v))
                b.pack(side="left", padx=2)
            if order and p["id"] in order:
                ttk.Label(row, text=" actor").pack(side="left")
                v = tk.StringVar(value=str(order.index(p["id"]) + 1))
                cb = ttk.Combobox(row, textvariable=v, values=[str(k) for k in range(1, n_cast + 1)],
                                  state="readonly", width=2)
                cb.pack(side="left", padx=2)
                cb.bind("<<ComboboxSelected>>", lambda _e, i=p["id"], var=v: self._set_actor(i, int(var.get())))
                av = tk.BooleanVar(value=bool(self.person_any.get(p["id"])))
                ttk.Checkbutton(row, text="any sex", variable=av, command=lambda i=p["id"], var=av: (
                    self.person_any.__setitem__(i, var.get()), self._people_status())).pack(side="left", padx=(4, 0))
            Tooltip(row, "M / F: this person's sex (OStim actor + body preset). -: leave this person out.\n"
                         "Actor: their OStim actor number. OStim puts men first; for two men or two women, "
                         "actor 1 is the one who leads (in game, OStim lets the player pick their role).\n"
                         "Any sex: OStim lets either sex play this role (the scene then also shows for those casts). "
                         "M / F still picks the body shape it's fitted to.")

    def _set_sex(self, pid, sx):
        self.person_sex[pid] = sx
        self.person_actor = {}              # renumber: men first, left to right (change it with the actor boxes)
        order, _, _ = self._cast()
        if order:
            self.person_actor = {i: k + 1 for k, i in enumerate(order)}
        self._people_sex_rows()
        self._people_draw()
        self._people_status()

    def _set_actor(self, pid, n):
        order, _, _ = self._cast()
        if not order:
            return
        cur = {i: k + 1 for k, i in enumerate(order)}
        other = next((i for i, k in cur.items() if k == n), None)
        if other is not None and other != pid:
            cur[other] = cur[pid]                   # swap
        cur[pid] = n
        self.person_actor = cur
        self._people_sex_rows()
        self._people_draw()
        self._people_status()

    def _people_draw(self):
        cv = self.pcanvas
        cv.delete("all")
        self._pv_geom = None
        if self._pv_cap is None:
            cv.create_text(PREV_W // 2, PREV_H // 2, text="Choose a video", fill=C["dim"], font=("Segoe UI", 11))
            self.ptime.config(text="")
            return
        import cv2
        from PIL import Image, ImageTk
        t = int(self.pframe.get())
        self._pv_cap.set(cv2.CAP_PROP_POS_FRAMES, t)
        ok, img = self._pv_cap.read()
        if not ok:
            return
        h, w = img.shape[:2]
        sc = min(PREV_W / w, PREV_H / h)
        dw, dh = max(1, int(w * sc)), max(1, int(h * sc))
        ox, oy = (PREV_W - dw) // 2, (PREV_H - dh) // 2
        pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB)).resize((dw, dh), Image.BILINEAR)
        self._pv_img = ImageTk.PhotoImage(pil)                  # keep a reference (Tk would drop it)
        cv.create_image(ox, oy, anchor="nw", image=self._pv_img)
        self._pv_geom = (sc, ox, oy)
        self.ptime.config(text=f"frame {t}  ({t / (self._pv_fps or 30.0):.1f} s)")
        for p in (self.people or {}).get("people", []):
            b = p["boxes"].get(str(t))
            if not b:
                continue
            sel = p["id"] == self.person
            col = C["gold"] if sel else C["accent"]
            x0, y0, x1, y1 = (ox + b[0] * sc, oy + b[1] * sc, ox + b[2] * sc, oy + b[3] * sc)
            cv.create_rectangle(x0, y0, x1, y1, outline=col, width=4 if sel else 2)
            tag = str(p["label"])
            if self._ostim():
                order, _, _ = self._cast()
                sx = self.person_sex.get(p["id"])
                if order and p["id"] in order:
                    tag += f" A{order.index(p['id']) + 1}{'M' if sx == 'male' else 'F'}"
                elif sx == "skip":
                    tag += " -"
            cv.create_rectangle(x0, y0, x0 + 14 + 13 * len(tag), y0 + 26, fill=col, outline=col)
            cv.create_text(x0 + 7 + 6.5 * len(tag), y0 + 13, text=tag, fill=C["bg"], font=("Segoe UI", 13, "bold"))

    def _people_click(self, e):
        if not self.people or not self.people.get("people") or not self._pv_geom:
            self._people_status("Press the Make button first: the people in the video are found while the body is "
                                "tracked. If there is more than one, the converter stops and asks you to click one.")
            return
        sc, ox, oy = self._pv_geom
        x, y = (e.x - ox) / sc, (e.y - oy) / sc
        t = str(int(self.pframe.get()))
        hits = [p for p in self.people["people"] if t in p["boxes"]
                and p["boxes"][t][0] <= x <= p["boxes"][t][2] and p["boxes"][t][1] <= y <= p["boxes"][t][3]]
        if not hits:
            self._people_status("Click inside a box. (Scrub to another frame if the person you want isn't boxed "
                                "here.)")
            return
        p = min(hits, key=lambda q: (q["boxes"][t][2] - q["boxes"][t][0]) * (q["boxes"][t][3] - q["boxes"][t][1]))
        self.person = p["id"]
        self._people_draw()
        self._people_status()

    def _people_clear(self):
        self.person = None
        self._people_draw()
        self._people_status()

    def _people_status(self, msg=None):
        ps = (self.people or {}).get("people") or []
        if msg is None:
            chosen = next((p for p in ps if p["id"] == self.person), None)
            if not self.people:
                msg = ("People are found while the body is tracked. With more than one person in the video, the "
                       "converter stops and asks you to click the one to convert.")
            elif self._ostim():
                order, need, problem = self._cast()
                label = {p["id"]: p["label"] for p in ps}
                if need:
                    msg = ("OStim scene: mark each person M or F, or - to leave them out (1 to 4 people; more "
                           "than 2 is not advised).")
                elif problem:
                    msg = problem
                else:
                    msg = ("OStim scene: " + ", ".join(f"actor {k + 1} = person {label[i]} "
                                                      f"({'M' if self.person_sex[i] == 'male' else 'F'}"
                                                      f"{', any sex' if self.person_any.get(i) else ''})"
                                                      for k, i in enumerate(order)) + ". Press the Make button below.")
                    if len(order) > 2:
                        msg += (f"\nWarning: {len(order)} people. Beyond two, expect more deformation (overlapping "
                                "bodies confuse the trackers). Not advised.")
            elif chosen:
                msg = f"Converting person {chosen['label']} (gold box). Press the Make button below."
            elif len(ps) > 1:
                msg = f"{len(ps)} people in this video. Click the one to convert."
            else:
                msg = "One person in this video: nothing to choose."
        waiting = (len(ps) > 1 and self.person is None and not self._ostim()) or (
            self._ostim() and bool(self._cast()[1] or self._cast()[2]))
        self.pstatus.config(text=msg, foreground=C["gold"] if waiting else C["text"])

    # ---------- job <-> form ----------
    def _initial_job(self):
        if os.path.exists(LAST_JOB):
            try:
                with open(LAST_JOB, encoding="utf-8-sig") as f:
                    j = pipeline.new_job()
                    j.update(json.load(f))
                    return j
            except Exception:  # noqa: BLE001
                pass
        return pipeline.new_job()

    def _load_job_into_form(self, j):
        for k in ("video", "output_dir", "mod_name", "target_file", "oar_conditions", "anim_name"):
            self.var[k].set(j.get(k) or "")
        self.var["oar_priority"].set(str(j.get("oar_priority", 2000000000)))
        self.var["trim_start"].set(str(j.get("trim_start", 0.0)))
        self.var["trim_end"].set(str(j.get("trim_end", 0.0)))
        self.var["male"].set("male" in j.get("bodies", []))
        self.var["female"].set("female" in j.get("bodies", []))
        for k in ("fingers", "hand_orient", "hand_contact", "foot_lock", "airborne", "preview", "blender_le",
                  "write_loose_files", "vanilla_replace", "make_zip", "partner_spacing", "partner_hands"):
            self.var[k].set(bool(j.get(k)))
        self.var["loop_blend"].set(float(j.get("loop_blend", 0.5)))
        self.person = j.get("person")
        self.person_sex = {int(k): v for k, v in (j.get("person_sex") or {}).items()}
        self.person_actor = {int(k): int(v) for k, v in (j.get("person_actor") or {}).items()}
        self.person_any = {int(k): bool(v) for k, v in (j.get("person_any") or {}).items() if v}
        keys = [m[0] for m in MODES]
        self.tabs.select(keys.index(j.get("output", "oar")) if j.get("output", "oar") in keys else 1)
        self.var["ostim_source"].set(j.get("ostim_source") or "video")
        if j.get("ostim_hkx"):
            while self.hkx_rows:
                self.hkx_rows.pop()[0].destroy()
            for a in j["ostim_hkx"][:5]:
                self._hkx_add(a.get("file", ""), a.get("sex", ""))
        self.var["scene_name"].set(j.get("scene_name") or "")
        self.var["ostim_intent"].set(j.get("ostim_intent", "platonic"))
        self.var["ostim_description"].set(j.get("ostim_description") or "")
        self._pv_video = None              # so _video_changed keeps the job's person
        for body in ("male", "female"):
            self._reset_tweaks(body)
            for k, v in ((j.get("tweaks") or {}).get(body) or {}).items():
                if v is not None and k in self.tweak_vars[body]:
                    self.tweak_vars[body][k].set(v)
        if j.get("video"):
            self._video_changed()
        self._on_tab()

    def _reset_tweaks(self, body):
        import retarget as rt
        p = dict(rt.BODY_PRESETS[body], ua_cancel=0.5, hinge_max_deg=110.0)
        for k, v in self.tweak_vars[body].items():
            v.set(p[k])

    def _form_to_job(self):
        j = pipeline.new_job()
        for k in ("video", "output_dir", "mod_name", "target_file", "oar_conditions", "anim_name"):
            j[k] = self.var[k].get().strip()
        j["oar_priority"] = int(float(self.var["oar_priority"].get() or 2000000000))
        j["trim_start"] = float(self.var["trim_start"].get() or 0)
        j["trim_end"] = float(self.var["trim_end"].get() or 0)
        j["bodies"] = [b for b in ("male", "female") if self.var[b].get()]
        for k in ("fingers", "hand_orient", "hand_contact", "foot_lock", "airborne", "preview", "blender_le",
                  "write_loose_files", "vanilla_replace", "make_zip", "partner_spacing", "partner_hands"):
            j[k] = bool(self.var[k].get())
        j["loop_blend"] = round(float(self.var["loop_blend"].get()), 2)
        j["tweaks"] = {b: {k: round(float(v.get()), 3) for k, v in self.tweak_vars[b].items()} for b in ("male", "female")}
        j["person"] = self.person
        j["output"] = self._mode()
        j["ostim_source"] = self.var["ostim_source"].get()
        j["ostim_hkx"] = [{"file": p.get().strip(), "sex": sx.get()} for _, p, sx in self.hkx_rows]
        j["person_sex"] = {str(k): v for k, v in self.person_sex.items()}
        j["person_actor"] = {str(k): v for k, v in self.person_actor.items()}
        j["person_any"] = {str(k): True for k, v in self.person_any.items() if v}
        j["scene_name"] = self.var["scene_name"].get().strip()
        j["ostim_intent"] = self.var["ostim_intent"].get().strip()
        j["ostim_description"] = self.var["ostim_description"].get().strip()
        return j

    # ---------- actions ----------
    def _browse_video(self):
        p = filedialog.askopenfilename(title="Choose a video", filetypes=VIDEO_TYPES)
        if p:
            self.var["video"].set(p)
            self._video_changed()

    def _on_drop(self, event):
        p = self.root.tk.splitlist(event.data)[0]
        self.var["video"].set(p)
        self._video_changed()

    def _browse_out(self):
        p = filedialog.askdirectory(title="Choose the output folder")
        if p:
            self.var["output_dir"].set(p)

    def _video_changed(self):
        p = self.var["video"].get().strip().strip('"')
        if p != self._pv_video:
            keep = self._pv_video is None            # first load (job/startup) keeps the job's person
            self._pv_video = p
            self._people_refresh(keep_person=keep)   # a different video: choose again
        if not p or not os.path.exists(p):
            self.info.config(text="No video selected." if not p else "File not found.")
            return
        try:
            import cv2
            c = cv2.VideoCapture(p)
            n, fps = int(c.get(cv2.CAP_PROP_FRAME_COUNT)), c.get(cv2.CAP_PROP_FPS) or 0
            w, h = int(c.get(cv2.CAP_PROP_FRAME_WIDTH)), int(c.get(cv2.CAP_PROP_FRAME_HEIGHT))
            dur = n / fps if fps else 0
            tip = "" if dur <= 60 else "  (long clips take a while; consider trimming)"
            self.info.config(text=f"{os.path.basename(p)}: {dur:.1f} s, {fps:.0f} fps, {w}x{h}{tip}")
        except Exception as e:  # noqa: BLE001
            self.info.config(text=f"{os.path.basename(p)} (couldn't read video info: {e})")

    def _save_job(self):
        p = filedialog.asksaveasfilename(title="Save job", defaultextension=".json", filetypes=[("Job", "*.json")])
        if p:
            with open(p, "w", encoding="utf-8") as f:
                json.dump(self._form_to_job(), f, indent=2)

    def _load_job(self):
        p = filedialog.askopenfilename(title="Load job", filetypes=[("Job", "*.json")])
        if p:
            with open(p, encoding="utf-8-sig") as f:
                j = pipeline.new_job()
                j.update(json.load(f))
            self._load_job_into_form(j)

    def _start(self):
        j = self._form_to_job()
        if self._from_hkx():
            return self._start_hkx_pack(j)
        if not j["video"] or not os.path.exists(j["video"]):
            messagebox.showerror("vid2hkx", "Choose a video file first.")
            return
        if not j["output_dir"]:
            messagebox.showerror("vid2hkx", "Choose an output folder first.")
            return
        if not j["bodies"] and j["output"] in ("oar", "animation"):
            messagebox.showerror("vid2hkx", "Tick Male and/or Female.")
            return
        with open(LAST_JOB, "w", encoding="utf-8") as f:
            json.dump(j, f, indent=2)
        self.logbox.delete("1.0", "end")
        self.prog["value"] = 0
        self.btn_go.config(state="disabled")
        self.btn_cancel.config(state="normal")
        self.job_runner = pipeline.Job(j, log=lambda m: self.q.put(("log", m)),
                                       progress=lambda i, n, f: self.q.put(("prog", (i, n, f))))

        def work():
            try:
                res = self.job_runner.run()
                self.q.put(("done", res))
            except pipeline.Cancelled:
                self.q.put(("cancelled", None))
            except pipeline.NeedChoice as e:
                self.q.put(("pick", str(e)))
            except Exception as e:  # noqa: BLE001
                self.q.put(("failed", str(e)))

        self.worker = threading.Thread(target=work, daemon=True)
        self.worker.start()

    def _start_hkx_pack(self, j):
        rows = j["ostim_hkx"]
        if not rows or not all(a["file"] for a in rows):
            messagebox.showerror("vid2hkx", "Pick a .hkx file for every actor (or remove the empty rows).")
            return
        if not all(a["sex"] in ("male", "female", "any") for a in rows):
            messagebox.showerror("vid2hkx", "Choose male, female or any for every actor.")
            return
        if not j["output_dir"]:
            messagebox.showerror("vid2hkx", "Choose an output folder first.")
            return
        with open(LAST_JOB, "w", encoding="utf-8") as f:
            json.dump(j, f, indent=2)
        self.logbox.delete("1.0", "end")
        self.btn_go.config(state="disabled")
        self.job_runner = None

        def work():
            import ostim_pack
            try:
                res = ostim_pack.test_pack_from_hkx(
                    [a["file"] for a in rows], [a["sex"] for a in rows], j["scene_name"], j["output_dir"],
                    pipeline.load_config()["hkxc"], mod_name=j["mod_name"] or None,
                    log=lambda m: self.q.put(("log", m)), intent=j["ostim_intent"],
                    description=j["ostim_description"])
                res["seconds"] = 0
                self.q.put(("done", res))
            except Exception as e:  # noqa: BLE001
                self.q.put(("failed", str(e)))

        self.worker = threading.Thread(target=work, daemon=True)
        self.worker.start()

    def _cancel(self):
        if self.job_runner:
            self.job_runner.cancel()
            self.step_lbl.config(text="Cancelling...")

    def _poll(self):
        try:
            while True:
                kind, data = self.q.get_nowait()
                if kind == "log":
                    self.logbox.insert("end", data + "\n")
                    self.logbox.see("end")
                elif kind == "prog":
                    i, name, f = data
                    self.prog["value"] = i + f
                    labels = {"prepare": "Preparing video", "body": "Tracking the body (FAB)... a few minutes",
                              "hands": "Tracking the hands (FAH)", "retarget": "Fitting to the Skyrim skeleton",
                              "checks": "Checking for pops", "convert": "Writing Havok files",
                              "package": "Building the mod", "extras": "Extras", "done": "Done"}
                    self.step_lbl.config(text=labels.get(name, name))
                elif kind in ("done", "failed", "cancelled", "pick"):
                    self.btn_go.config(state="normal")
                    self.btn_cancel.config(state="disabled")
                    if kind == "pick":
                        self.prog["value"] = 2
                        self.step_lbl.config(text="A choice is needed (panel on the right), then press the Make "
                                                  "button again.")
                        self._people_refresh()
                        if self._ostim():
                            messagebox.showinfo("vid2hkx", "Mark each person M or F (or - to leave them out) under "
                                                "the preview on the right, check the actor numbers, then press "
                                                "the Make button again.\n\nThe tracking is saved, so it continues "
                                                "from there.")
                        else:
                            messagebox.showinfo("vid2hkx", "There is more than one person in this video.\n\nClick "
                                                "the person to convert in the 'Who to convert' panel on the right, "
                                                "then press the Make button again. The tracking is saved, so it "
                                                "continues from there.")
                        continue
                    if kind == "done":
                        self.last_result = data
                        self.btn_open.config(state="normal")
                        self.btn_prev.config(state="normal" if not self._from_hkx() else "disabled")
                        self.step_lbl.config(text=f"Done in {data.get('seconds', '?')} s. Install the mod, then run Pandora.")
                        install = (f"Your mod: {os.path.basename(data['zip'])} (in the output folder). Install it "
                                   "with your mod manager (MO2: 'Install a new mod from an archive'; Vortex: drag "
                                   "it in), then RUN PANDORA (or Nemesis) before playing." if data.get("zip") else
                                   "Install the mod folder with your mod manager, then RUN PANDORA (or Nemesis) "
                                   "before playing.")
                        if data.get("ostim_scene"):
                            where = ("In game: start an OStim scene with these actors, pick the AR27 icon, then "
                                     "the scene." if data.get("ostim_hub") else
                                     f"Start it by its scene id: {data['ostim_scene']}.")
                            msg = (f"Done!\n\n{install}\n\nOStim scene id: {data['ostim_scene']}\n{where}")
                        elif data.get("plain"):
                            msg = ("Done!\n\nYour animation files are in the output folder:\n"
                                   + "\n".join(os.path.basename(p) for p in data["plain"].values())
                                   + ("\n\nThe vanilla replacement is in its meshes folder: install that folder "
                                      "as a mod and RUN PANDORA (or Nemesis)." if data.get("vanilla") else "")
                                   + (f"\n\nZip: {os.path.basename(data['zip'])}" if data.get("zip") else ""))
                        else:
                            msg = f"Done!\n\n{install}"
                        messagebox.showinfo("vid2hkx", msg)
                    elif kind == "failed":
                        self.step_lbl.config(text="Failed. See the log.")
                        messagebox.showerror("vid2hkx", data)
                    else:
                        self.step_lbl.config(text="Cancelled.")
        except queue.Empty:
            pass
        self.root.after(100, self._poll)

    def _open_out(self):
        if self.last_result:
            z = self.last_result.get("zip")
            if z and os.path.exists(z):              # show the zip, selected, in Explorer
                subprocess.Popen(["explorer", "/select,", os.path.normpath(z)])
            else:
                os.startfile(self.last_result["mod_dir"])

    def _open_preview(self):
        if self.last_result:
            d = self.last_result["mod_dir"]
            pv = [f for f in os.listdir(d) if f.endswith("preview.mp4")]
            if pv:
                os.startfile(os.path.join(d, pv[0]))
            else:
                messagebox.showinfo("vid2hkx", "No preview (turn on 'Make a preview video').")


def main():
    initial = sys.argv[1] if len(sys.argv) > 1 and os.path.isfile(sys.argv[1]) else None
    root = TkinterDnD.Tk() if HAVE_DND else tk.Tk()
    App(root, initial)
    if "--selftest" in sys.argv:          # build the window, then close (used by Claude to check it starts)
        shot = sys.argv[sys.argv.index("--screenshot") + 1] if "--screenshot" in sys.argv else None

        def finish():
            if shot:                      # save what the window looks like (Claude reviews the layout this way)
                try:
                    from PIL import ImageGrab
                    root.lift()
                    root.update()
                    x, y = root.winfo_rootx(), root.winfo_rooty()
                    ImageGrab.grab(bbox=(x, y, x + root.winfo_width(), y + root.winfo_height()),
                                   all_screens=True).save(shot)
                except Exception as e:  # noqa: BLE001
                    print("screenshot failed:", e)
            root.destroy()
        root.after(2500, finish)
    root.mainloop()


if __name__ == "__main__":
    main()
