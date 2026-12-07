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
import gui_builder  # noqa: E402
from tips import Tooltip, add_tips, BACK_TIP  # noqa: E402

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD  # optional
    HAVE_DND = True
except Exception:  # noqa: BLE001
    HAVE_DND = False

APP_DIR = os.path.dirname(os.path.abspath(__file__))
LAST_JOB = os.path.join(APP_DIR, "last_job.json")
APP_NAME = "Coronerra's Animation Revolution (AR27)"
APP_VERSION = "0.1.2"
BANNER = os.path.join(APP_DIR, "assets", "ar27_banner.jpg")
BANNER_MAX_H = 150
# dark theme, taken from the banner: near-black panels, AR27 cyan accent, gold for headings
C = dict(bg="#0b0f14", panel="#121820", field="#1a222c", border="#2a3644", text="#e3e8ee", dim="#8b97a5",
         accent="#3cc8f0", accent_dark="#1f8fb3", gold="#d9b45a", warn="#e8a33c", bad="#e5534b")
# "Which way is up?" asked at every Make from a video (job "level"; retarget.LEVEL_MODES). Request, 2026-12-05.
LEVEL_CHOICES = {
    "auto": ("auto", "Automatic (recommended)",
             "Feet flat on the floor are used to find the ground. When no feet are flat (sitting, kneeling, lying), "
             "the camera is used: the bodies stay as filmed."),
    "camera": ("camera", "Camera (as filmed)",
               "Always the camera's own up. Best for lying down, getting up from the floor, getting out of bed, "
               "or when the result comes out tipped."),
    "upright": ("upright", "Sit up straight",
                "Feet flat on the floor when there are any; otherwise each chest is stood upright. For people "
                "sitting or kneeling up straight, filmed from above. It can lift the knees of people who lean "
                "forward."),
}
def studio_limit(row):
    """Slider range of a Studio row: cm for the whole body and the move rows, degrees for the turns."""
    import retarget as rt
    if row == rt.STUDIO_POSITION:
        return STUDIO_POS
    if row in rt.STUDIO_MOVES:
        return STUDIO_HEAD_LIM if row.startswith("NPC Head") else STUDIO_MOVE_LIM
    if row == rt.SWAY_TIMING:
        return 20
    if row in rt.STUDIO_SWAYS:
        return 45
    return STUDIO_TURN_LIM if row == rt.STUDIO_TURN else STUDIO_ROT


MODES = [  # (job "output", tab title, what the tab makes, Process button text)
    ("edit", "Edit animation", "An animation you already have -> turn the body or any bone in the 3D view -> .hkx "
                               "files or an OAR mod. No video needed.", "Save edited animation"),
    ("animation", "Animation", "Video -> plain .hkx animation files (one per body). For a vanilla replacer, Blender, "
                               "or your own mods.", "Make animation"),
    ("oar", "OAR mod", "Video -> an Open Animation Replacer mod that replaces a game animation (male and female "
                       "files, priority, who it plays for).", "Make OAR mod"),
    ("ostim", "OStim pack", "Video (1-4 people) or .hkx files you already have -> an AR27 OStim test pack: AR27 menu "
                            "icon, clothes stay on, ready for Pandora.", "Make OStim pack"),
    ("angle2", "Camera angles", "Two to five videos of the same scene from different camera angles -> one OStim "
                                "pack. The other views fill in what the first can't see (experimental).",
     "Make multi-angle pack"),
    ("builder", "Pack builder", "Finished AR27 scene packs -> one real OStim pack: your own hub and icons, scenes "
                                "in series (Next / Back). No video needed.", "Build OStim pack"),
    ("studio", "Studio", "Bone-by-bone fine-tuning for up to two actors, for the whole clip or a time range. Tick 'Use "
                         "the Studio', set the sliders, then 'Make again' re-runs the tab you came from.", "Make again"),
]
STUDIO_ROT, STUDIO_POS = 45, 150       # slider ranges: degrees for a bone, cm for the whole body (NPC COM; 150:
                                       # turning a couple 180 deg about their centre moves each one ~65 cm)
KEY_ROT = 180                          # a pose key's rings may turn a bone this far (animating from scratch)
STUDIO_TURN_LIM = 180                  # Whole body (turn): degrees
STUDIO_MOVE_LIM = 30                   # move rows (knee, foot, hand ... "(move)"): cm
STUDIO_HEAD_LIM = 15                   # the head's move row: cm (the neck stretches)
STUDIO_AXES = ("X", "Y", "Z")
TARGETS = [  # (label, file). Any other file name can be typed in.
    ("Standing idle (mt_idle.hkx)", "mt_idle.hkx"),
    ("Idle, weapon out 1-hand (1hm_idle.hkx)", "1hm_idle.hkx"),
    ("Sneak idle (sneakmtidle.hkx)", "sneakmtidle.hkx"),
]
PREV_W, PREV_H = 380, 430            # "Who to convert" preview size (px)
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


# hover help for the controls that have none of their own (request, 2026-12-06: "little text describers for each button
# that pops up if you hover over a button and says what it does"): by the control's text, or its variable's name
MAIN_TIPS = {
    "Browse...": "Pick it on your PC (or drop the file on the box).",
    "Male": "Make a version for male characters (fitted to the male body).",
    "Female": "Make a version for female characters (fitted to the female body).",
    "Also make a zip (.hkx files)": "Also pack the files into a .zip, ready to install with your mod manager.",
    "Also export for Blender": "Also save a .glb of each animation in _for_blender: Blender opens it with File > "
                               "Import > glTF 2.0 (no add-on). Edit it, export a .glb, and open that in the Edit "
                               "animation tab to make the game file. The how-to is in the folder.",
    "Also write loose (non-OAR) files": "Also copy the file to the game's own path. It is only used when no OAR "
                                        "replacer wins.",
    "the video (1-4 people)": "Make the scene from the video above (1 to 4 people).",
    ".hkx files I already have": "Make an OStim test pack from animation files you already have (one per actor): "
                                 "no video needed.",
    "+ Add actor": "Add a row for one more actor (up to 5).",
    "Remove last": "Remove the last actor row.",
    "Keep bodies apart": "Where two bodies would go inside each other (a hug), push them apart just enough. "
                         "Allows for slim bodies.",
    "Join hands that nearly meet": "Where two hands come within about 30 cm, bend both arms so they meet "
                                   "(a hand-hold).",
    "Seated stay put": "People sitting on the ground keep their seat instead of sliding when they lean on each "
                       "other.",
    "1 (mark M / F)": "Show camera 1 (the first video) on the right, to mark each person M / F.",
    "2": "Show this camera's video on the right, to say who is who.",
    "3": "Show this camera's video on the right, to say who is who.",
    "4": "Show this camera's video on the right, to say who is who.",
    "5": "Show this camera's video on the right, to say who is who.",
    "AR27 icon": "Use the AR27 icon for your pack instead of a picture of your own.",
    ".zip...": "Pick a finished AR27 scene pack (.zip) for this box.",
    "Pack's": "Use the icon this scene had in its own pack.",
    "Reset all": "Put every slider of the adjustment you are editing back to 0.",
    "+ Add range": "Add a time range with its own sliders: a fix for only part of the clip.",
    "Remove": "Delete the selected time range.",
    "Track fingers (FAH)": "Track the fingers too (and better hand turns). Adds about 30 seconds.",
    "Hand orientation from FAH": "Take how the hands are turned from the hand tracker (a salute that looked like "
                                 "a wave).",
    "Hand-to-head contact fix": "Make hands that touch the head really reach it (salutes, scratching).",
    "Lock planted feet": "Stop the feet sliding while the person isn't stepping.",
    "Keep jumps": "Let the body leave the ground when no foot is planted (jumps aren't flattened).",
    "Make a preview video": "Also make a video of your clip next to the Skyrim skeleton, front and side "
                            "(Open preview).",
    "Cancel": "Stop the job that is running.",
    "Save job...": "Save every setting to a .json file, to redo or share this job later.",
    "Load job...": "Bring back the settings from a saved .json job file.",
    "Open output folder": "Open the folder with what AR27 just made (the mod and its .zip).",
    "Open preview": "Play the preview video: your clip next to the Skyrim skeleton.",
    "Reset to male preset": "Put this body's sliders back to the male defaults.",
    "Reset to female preset": "Put this body's sliders back to the female defaults.",
    "Reset to 0": "Put every actor back where the video has them (all positions to 0).",
    "Clear choice": "Forget your pick of who to convert.",
    "All": "Tick everyone (nobody left out).",
    "None": "Untick everyone, then tick just the people you want.",
    "M": "This person is male (their OStim role and the body the animation is fitted to).",
    "F": "This person is female (their OStim role and the body the animation is fitted to).",
    "-": "Leave this person out of the scene (a bystander).",
    "any sex": "Either sex can play this role: the scene also shows for those mixes of men and women.",
}
MAIN_VAR_TIPS = {
    "oar_conditions": "Who uses the new animation: everyone, only your character, or only other people (NPCs).",
}


class App(gui_builder.BuilderTab):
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
        self.person_ignore = set()        # unticked people (left out everywhere)
        # Camera angles: cameras 2-5, each {"people": people.json, "ignore": unticked ids, "match": {its person id:
        # first-video person id or "skip"}, "pv": the video path last shown}. people_b / person_ignore_b / match_b
        # (properties) are the camera shown in the preview (camera 2 while the preview shows the first video).
        self.cams = {n: {"people": None, "ignore": set(), "match": {}, "pv": None} for n in range(2, 6)}
        self._out_mode = "oar"            # the output tab the Studio's 'Make again' re-runs
        self.level_choice = "auto"        # which way is up (job "level"), asked at every Make from a video
        self.studio_vars = {}             # {(actor 0/1, bone, axis 0-2): DoubleVar} (the selected adjustment)
        self.studio_whole = [{}, {}]      # Studio: whole-clip offsets per actor
        self.studio_ranges = []           # Studio: time ranges [{start, end, fade, actors, partner}]
        self.studio_sel = -1              # -1 = whole clip, else the range being edited
        self._studio_loading = False
        self._mirroring = False
        self._pv_video = None             # the video the preview panel shows
        self._pv_cap = None
        self._pv_img = None
        self._pv_geom = None
        self._pv_fps = 30.0
        root.title(f"{APP_NAME}: Converter v{APP_VERSION}")
        # fits a 1080p screen with the taskbar; wide enough for the Studio's rows (2026-12-06), never wider than the screen
        root.geometry(f"{min(1560, root.winfo_screenwidth() - 20)}x{min(1025, root.winfo_screenheight() - 50)}")
        root.minsize(1240, 760)
        self._apply_theme()
        try:                                # the AR27 icon in the title bar and the taskbar
            root.iconbitmap(default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "ar27.ico"))
        except tk.TclError:
            pass
        self._build()
        self._tips()
        self._load_job_into_form(self._initial_job())
        for seq, redo in (("<Control-z>", False), ("<Control-Z>", False), ("<Control-y>", True),
                          ("<Control-Y>", True), ("<Control-Shift-Z>", True)):
            root.bind_all(seq, lambda e, r=redo: self._undo_key(e, r))
        if initial_video:
            self.var["video"].set(initial_video)
            self._video_changed()
        root.after(100, self._poll)
        root.after(1200, self._check_signups)

    def _tips(self, widget=None):
        """Hover help on every control under widget (default: the whole window) that has none yet."""
        add_tips(widget or self.root, MAIN_TIPS, MAIN_VAR_TIPS, {str(v): k for k, v in self.var.items()})

    def _check_signups(self):
        """A fresh install whose sign-up downloads aren't set up yet: say so once, plainly, at start."""
        try:
            missing = pipeline.missing_signups()
        except Exception:  # noqa: BLE001
            return
        if missing:
            messagebox.showinfo(APP_NAME, pipeline.signups_text(missing) + "\n\nThe Pack builder and OStim packs from "
                                ".hkx files work without them.")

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
        s.configure("Pick.TLabel", background=C["gold"], foreground=C["bg"])     # a bone picked in the 3D preview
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
        s.configure("Bar.TButton", padding=(5, 5))          # the button bar: everything fits at 1560 px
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
        # the version as text, right of the artwork (the banner itself carries no version, so it never needs redoing)
        tk.Label(self.banner_lbl, text=f"Version {APP_VERSION}", bg=C["bg"], fg=C["gold"],
                 font=("Georgia", 20, "bold")).place(relx=0.81, rely=0.5, anchor="center")
        # opposite the version: the disclaimer / "don't get scammed" warning (tools/app/disclaimer.py)
        warn = tk.Button(self.banner_lbl, text="☠  WARNING  ☠", command=self._show_warning,
                         bg=C["bg"], fg="#ff3b30", activebackground="#2a0d0d", activeforeground="#ff6b60",
                         font=("Segoe UI Symbol", 18, "bold"), relief="flat", bd=0, cursor="hand2",
                         highlightthickness=1, highlightbackground="#ff3b30", padx=12, pady=2)
        warn.place(relx=0.19, rely=0.5, anchor="center")
        Tooltip(warn, "Disclaimer, and how to avoid malware hidden in mods. Please read.")

    def _show_warning(self):
        """The disclaimer / public service announcement, with clickable sources."""
        import webbrowser
        import disclaimer
        if getattr(self, "_warn_win", None) and self._warn_win.winfo_exists():
            self._warn_win.lift()
            return
        w = self._warn_win = tk.Toplevel(self.root)
        w.title(f"{APP_NAME}: {disclaimer.TITLE}")
        w.configure(bg=C["bg"])
        w.geometry("780x760")
        top = tk.Label(w, text="☠  WARNING  ☠", bg=C["bg"], fg="#ff3b30", font=("Segoe UI Symbol", 22, "bold"))
        top.pack(pady=(10, 4))
        fr = ttk.Frame(w)
        fr.pack(fill="both", expand=True, padx=12)
        t = tk.Text(fr, wrap="word", bg=C["panel"], fg=C["text"], relief="flat", padx=14, pady=10,
                    font=("Segoe UI", 11), cursor="arrow", highlightthickness=0)
        sb = ttk.Scrollbar(fr, command=t.yview)
        t.configure(yscrollcommand=sb.set)
        t.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        t.tag_configure("h1", font=("Georgia", 22, "bold"), foreground="#ff3b30", justify="center",
                        spacing1=10, spacing3=10)
        t.tag_configure("h2", font=("Georgia", 14, "bold"), foreground=C["gold"], spacing1=10, spacing3=4)
        t.tag_configure("p", spacing3=8)
        t.tag_configure("b", font=("Segoe UI", 12, "bold"), foreground=C["text"], spacing1=6, spacing3=8)
        t.tag_configure("bullet", lmargin1=8, lmargin2=26, spacing3=6)
        t.tag_configure("link", foreground=C["accent"], underline=True, lmargin1=8, lmargin2=26, spacing3=6)
        t.tag_configure("inlink", foreground=C["accent"], underline=True)
        for i, (style, v) in enumerate(disclaimer.CONTENT):
            if style == "link":
                text, url = v
                tag = f"url{i}"
                t.insert("end", "→ " + text + "\n", ("link", tag))
                t.tag_bind(tag, "<Button-1>", lambda _e, u=url: webbrowser.open(u))
                t.tag_bind(tag, "<Enter>", lambda _e: t.config(cursor="hand2"))
                t.tag_bind(tag, "<Leave>", lambda _e: t.config(cursor="arrow"))
            elif style == "bullet":
                t.insert("end", "•  " + v + "\n", "bullet")
            elif style in ("rich", "richp"):          # a bullet / paragraph with inline links (authors, mod sites)
                base = "bullet" if style == "rich" else "p"
                if style == "rich":
                    t.insert("end", "•  ", base)
                for k, part in enumerate(v):
                    if isinstance(part, str):
                        t.insert("end", part, base)
                        continue
                    tag = f"url{i}_{k}"
                    t.insert("end", part[0], (base, "inlink", tag))
                    t.tag_bind(tag, "<Button-1>", lambda _e, u=part[1]: webbrowser.open(u))
                    t.tag_bind(tag, "<Enter>", lambda _e: t.config(cursor="hand2"))
                    t.tag_bind(tag, "<Leave>", lambda _e: t.config(cursor="arrow"))
                t.insert("end", "\n", base)
            else:
                t.insert("end", v + "\n", style)
        t.config(state="disabled")
        ttk.Button(w, text="I understand", command=w.destroy, style="Accent.TButton").pack(pady=10)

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
        main = self.main_frame = ttk.Frame(body, padding=8)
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
        self._build_tab_angle2(self.page_mid["angle2"], pad)
        self._build_tab_studio(self.page_mid["studio"])
        self._build_tab_builder(self.page_mid["builder"], pad, C, Tooltip, HAVE_DND,
                                DND_FILES if HAVE_DND else None)

        # options (shared; Blender export is in every tab)
        op = self.op = ttk.LabelFrame(main, text="3. Options", padding=6)
        opts = [("fingers", "Track fingers (FAH)"), ("hand_orient", "Hand orientation from FAH"),
                ("hand_contact", "Hand-to-head contact fix"), ("foot_lock", "Lock planted feet"),
                ("airborne", "Keep jumps"), ("preview", "Make a preview video"),
                ("blender_le", "Also export for Blender")]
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
        lrow = ttk.Frame(op)
        lrow.grid(row=nr + 2, column=0, columnspan=2, sticky="w", padx=6)
        self.loop_box, _t = self._num_box(lrow, self.var["loop_blend"], 0.0, 1.5, 0.01, width=5)
        self.loop_box.pack(side="left")
        ttk.Label(lrow, text=" s (0 = not looping)").pack(side="left")
        for k in ("cut_start", "cut_end", "hold_start", "hold_end"):
            self.var[k] = tk.StringVar(value="")
        self.var["hold_breathe"] = tk.BooleanVar(value=True)
        self.var["back_to_start"] = tk.BooleanVar(value=False)
        for k in ("chain_from", "chain_into"):           # chaining: files, "|" between them (one per actor)
            self.var[k] = tk.StringVar(value="")
        self.var["chain_blend"] = tk.StringVar(value="0.5")   # seconds it eases from / into the other pose
        for k in ("cut_start", "cut_end", "hold_start", "hold_end", "hold_breathe", "back_to_start", "chain_from",
                  "chain_into", "chain_blend"):
            self.var[k].trace_add("write", lambda *_a: self._preview_dirty())
        for k in ("chain_from", "chain_into"):
            self.var[k].trace_add("write", self._chain_note)
        self._length_rows(op, nr + 3)
        op.columnconfigure((0, 1), weight=1)
        self._build_tab_edit(self.page_mid["edit"], pad)

        # actions (shared)
        act = self.act = ttk.Frame(main)
        self.btn_go = ttk.Button(act, text="Process video", command=self._start, style="Accent.TButton")
        self.btn_go.pack(side="left")
        self.btn_cancel = ttk.Button(act, text="Cancel", command=self._cancel, state="disabled", style="Bar.TButton")
        self.btn_cancel.pack(side="left", padx=4)
        self.var["studio_on"] = tk.BooleanVar(value=False)
        scb = ttk.Checkbutton(act, text="Use the Studio", variable=self.var["studio_on"])
        scb.pack(side="left", padx=(8, 0))
        Tooltip(scb, "Apply the Studio tab's bone-by-bone fine-tuning (e.g. a different shoulder angle, knees "
                     "together for a thinner horse). Off = the animation as tracked.")
        ttk.Button(act, text="Save job...", command=self._save_job, style="Bar.TButton").pack(side="left", padx=(8, 4))
        ttk.Button(act, text="Load job...", command=self._load_job, style="Bar.TButton").pack(side="left")
        bnp = ttk.Button(act, text="New project", command=self._new_project, style="Bar.TButton")
        bnp.pack(side="left", padx=(4, 0))
        Tooltip(bnp, "Start clean: every setting back to the default, and the remembered last job (video, folders, "
                     "names, description, Studio) wiped. Files you already made are not touched.")
        bfr = ttk.Button(act, text="Factory reset...", command=self._factory_reset, style="Bar.TButton")
        bfr.pack(side="left", padx=(4, 0))
        Tooltip(bfr, "AR27 as freshly installed: New project, plus the program's own cache and the New from scratch "
                     "starting poses deleted. Your settings, game folders, downloads and the mods you made are kept.")
        self.btn_open = ttk.Button(act, text="Open output folder", command=self._open_out, state="disabled", style="Bar.TButton")
        self.btn_open.pack(side="right", before=self.btn_go)        # kept whole in a narrow window
        self.btn_prev = ttk.Button(act, text="Open preview", command=self._open_preview, state="disabled", style="Bar.TButton")
        self.btn_prev.pack(side="right", padx=4, before=self.btn_go)
        Tooltip(self.btn_go, "Run this tab's job: make the animation, mod or pack (its name changes with the tab). "
                             "The first run of a video takes a few minutes; later runs take seconds.")
        self.tabs.bind("<<NotebookTabChanged>>", self._on_tab)
        self._on_tab()
        self.prog = ttk.Progressbar(main, maximum=len(pipeline.STEPS))
        self.prog.pack(fill="x", pady=(2, 0))
        self.step_lbl = ttk.Label(main, text="Ready.", foreground=C["accent"])
        self.step_lbl.pack(anchor="w")

        # bottom: manual adjustment (left) | log (right)
        bottom = ttk.Frame(main)
        bottom.pack(fill="both", expand=True, pady=(4, 0))
        adj = self.adj_frame = ttk.LabelFrame(bottom, text="4. Manual adjustment (per body; hover for help)",
                                              padding=6)
        adj.pack(side="left", fill="y", padx=(0, 4))
        # scrolls up and down when the window is too short for it (a 1080 p screen showed 1.5 sliders)
        adj_cv = self.adj_cv = tk.Canvas(adj, bg=C["bg"], highlightthickness=0, height=60)
        adj_sb = ttk.Scrollbar(adj, orient="vertical", command=adj_cv.yview)
        adj_cv.configure(yscrollcommand=adj_sb.set)
        adj_cv.pack(side="left", fill="y")
        nb = ttk.Notebook(adj_cv)
        adj_cv.create_window((0, 0), window=nb, anchor="nw")

        self._adj_sb_on = adj_sb_on = [False]

        def adj_fit(_e=None):
            w, h = nb.winfo_reqwidth(), nb.winfo_reqheight()
            adj_cv.configure(width=w, scrollregion=(0, 0, w, h))
            if h > adj_cv.winfo_height() + 1:
                if not adj_sb_on[0]:
                    adj_sb.pack(side="left", fill="y")
                    adj_sb_on[0] = True
            else:
                if adj_sb_on[0]:
                    adj_sb.pack_forget()
                    adj_sb_on[0] = False
                adj_cv.yview_moveto(0)
        nb.bind("<Configure>", adj_fit, add="+")
        adj_cv.bind("<Configure>", adj_fit, add="+")

        def adj_wheel(e):
            if adj_sb_on[0]:
                adj_cv.yview_scroll(int(-e.delta / 120), "units")

        def adj_leave(e):                   # entering a slider inside also "leaves" the frame: only real exits
            w = adj.winfo_containing(e.x_root, e.y_root)
            if w is None or not str(w).startswith(str(adj)):
                adj.unbind_all("<MouseWheel>")
        adj.bind("<Enter>", lambda _e: adj.bind_all("<MouseWheel>", adj_wheel))
        adj.bind("<Leave>", adj_leave)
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
                val, _t = self._num_box(fr, v, lo, hi, res, width=6)
                val.grid(row=i, column=2, sticky="w", padx=(4, 0))
                for w in (lab_w, sc):
                    Tooltip(w, tip)
            ttk.Button(fr, text=f"Reset to {body} preset",
                       command=lambda b=body: self._reset_tweaks(b)).grid(row=len(TWEAKS), column=0, sticky="w", pady=4)
        # partner position (OStim, 2 people): the user's own fine-tuning after a first run
        fr = ttk.Frame(nb, padding=4)
        nb.add(fr, text="Partners (OStim)")
        self.var["po_on"] = tk.BooleanVar(value=False)
        cb = ttk.Checkbutton(fr, text="Adjust actor positions (OStim)", variable=self.var["po_on"],
                             command=self._po_state)
        cb.grid(row=0, column=0, sticky="w", padx=4, pady=2)
        Tooltip(cb, "Off: everyone stands where the video puts them. On: move them yourself after a first run "
                    "(re-runs take seconds, the tracking is reused). Applied before 'Keep bodies apart' and 'Join "
                    "hands', so untick 'Keep bodies apart' to go closer than it allows.")
        ttk.Button(fr, text="Reset to 0", command=self._po_reset).grid(row=0, column=1, columnspan=2, sticky="e",
                                                                       pady=2)
        # each actor's own X / Y / Z (cm), shown for the actor picked in the list (request, 2026-12-04)
        self.po_actor_vals = [[0.0, 0.0, 0.0] for _ in range(pipeline.MAX_OSTIM_ACTORS)]
        self.var["po_actor"] = tk.StringVar(value="Actor 1")
        self.po_xyz = [tk.DoubleVar(value=0.0) for _ in range(3)]
        self._po_loading = False
        self.po_vars, self.po_scales, self.po_boxes = {}, [], []
        rows = (("distance", "Pair: closer (-) / further apart (+)", -50, 50,
                 "Actors 1 and 2: along the line between them, followed through the whole scene (also when they "
                 "circle each other). Both move half the distance, so the pair stays centred."),
                ("side", "Pair: sideways (+ = actor 1's right)", -40, 40,
                 "Actors 1 and 2: slides them past each other: + moves actor 2 to actor 1's right (as actor 1 faces "
                 "actor 2)."),
                (0, "X: left (-) / right (+) in the video", -50, 50,
                 "Moves only the actor picked in the list, as seen in the video."),
                (1, "Y: away (-) / toward (+) the camera", -50, 50,
                 "Moves only the actor picked in the list, toward or away from the camera of the video."),
                (2, "Z: down (-) / up (+)", -30, 30,
                 "Raises or lowers only the actor picked in the list (e.g. a taller partner, or sitting on a "
                 "step)."))
        for i, (k, lab, lo, hi, tip) in enumerate(rows, start=1):
            if isinstance(k, str):
                v = tk.DoubleVar(value=0.0)
                self.po_vars[k] = v
            else:
                v = self.po_xyz[k]
            lf_ = ttk.Frame(fr)
            lf_.grid(row=i, column=0, sticky="w", padx=4, pady=1)
            if k == 0:                       # the actor list sits in front of the X / Y / Z rows
                ac = ttk.Combobox(lf_, textvariable=self.var["po_actor"], state="readonly", width=7,
                                  values=[f"Actor {n}" for n in range(1, pipeline.MAX_OSTIM_ACTORS + 1)])
                ac.pack(side="left", padx=(0, 4))
                ac.bind("<<ComboboxSelected>>", lambda _e: self._po_show_actor())
                Tooltip(ac, "Which actor the X / Y / Z sliders below move. Each actor keeps its own values.")
                self.po_scales_extra = [ac]
            lw = ttk.Label(lf_, text=lab + ", cm")
            lw.pack(side="left")
            sc = tk.Scale(fr, from_=lo, to=hi, resolution=1, orient="horizontal", variable=v, length=150,
                          showvalue=False, width=12, sliderlength=18, bg=C["accent_dark"], troughcolor=C["field"],
                          activebackground=C["accent"], highlightthickness=0, bd=0, sliderrelief="flat")
            sc.grid(row=i, column=1, sticky="w", pady=1)
            val, _t = self._num_box(fr, v, lo, hi, 1, width=5, signed=True)
            val.grid(row=i, column=2, sticky="w", padx=(4, 0))
            self.po_boxes.append(val)
            self.po_scales.append(sc)
            for w in (lw, sc):
                Tooltip(w, tip)
        for n, v in enumerate(self.po_xyz):
            v.trace_add("write", lambda *_a, n=n: self._po_store(n))
        self._po_state()

        lf = self.log_frame = ttk.LabelFrame(bottom, text="Log", padding=4)
        lf.pack(side="left", fill="both", expand=True)
        self.logbox = tk.Text(lf, height=9, wrap="word", font=("Consolas", 9), bg=C["panel"], fg=C["text"],
                              insertbackground=C["text"], relief="flat", highlightthickness=1,
                              highlightbackground=C["border"], selectbackground=C["accent_dark"])
        sb = ttk.Scrollbar(lf, command=self.logbox.yview)
        self.logbox.configure(yscrollcommand=sb.set)
        self.logbox.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        # the 3D preview follows every setting it shows (Studio bones are traced in _studio_changed)
        self.p3d, self._p3d_after = None, None
        for k in ("po_on", "studio_on", "partner_spacing", "partner_hands", "loop_blend"):
            self.var[k].trace_add("write", lambda *_a: self._preview_dirty())
        for v in list(self.po_vars.values()) + self.po_xyz:
            v.trace_add("write", lambda *_a: self._preview_dirty())

    def _po_state(self):
        on = self.var["po_on"].get()
        for sc in self.po_scales:
            sc.config(state="normal" if on else "disabled", bg=C["accent_dark"] if on else C["border"])
        for e in getattr(self, "po_boxes", []):
            e.config(state="normal" if on else "disabled")
        for w in getattr(self, "po_scales_extra", []):
            w.config(state="readonly" if on else "disabled")

    def _po_actor(self):
        try:
            return max(0, int(self.var["po_actor"].get().split()[-1]) - 1)
        except (ValueError, IndexError):
            return 0

    def _po_store(self, n):
        """An X / Y / Z slider moved: keep the value for the actor shown."""
        if self._po_loading:
            return
        try:
            self.po_actor_vals[self._po_actor()][n] = round(float(self.po_xyz[n].get()), 1)
        except tk.TclError:
            pass

    def _po_show_actor(self):
        """The actor list changed: show that actor's own X / Y / Z."""
        self._po_loading = True
        try:
            for n, v in enumerate(self.po_xyz):
                v.set(self.po_actor_vals[self._po_actor()][n])
        finally:
            self._po_loading = False

    def _po_reset(self):
        for v in self.po_vars.values():
            v.set(0.0)
        self.po_actor_vals = [[0.0, 0.0, 0.0] for _ in self.po_actor_vals]
        self._po_show_actor()
        self._preview_dirty()

    def _num_box(self, parent, var, lo, hi, res=1.0, width=5, signed=False, enabled=True):
        """A small box next to a slider that shows its value and takes a typed one (request, 2026-12-02): Enter, Tab
        or clicking elsewhere applies it; the value is kept within the slider's range and step; anything that
        isn't a number puts the old value back. Returns (entry, trace id) so a rebuilt grid can drop the trace."""
        dec = 0 if res >= 1 else (2 if res >= 0.01 else 3)

        def fmt():
            try:
                x = float(var.get())
            except (tk.TclError, ValueError):
                return ""
            if dec == 0 and abs(x) < 0.5:
                return "0"
            return f"{x:+.{dec}f}" if signed else f"{x:.{dec}f}"
        e = tk.Entry(parent, width=width, justify="right", relief="flat", bd=0, highlightthickness=1,
                     highlightbackground=C["border"], highlightcolor=C["accent"], bg=C["field"],
                     fg=C["accent"] if enabled else C["dim"], insertbackground=C["text"],
                     disabledbackground=C["bg"], disabledforeground=C["dim"], font=("Segoe UI", 9),
                     state="normal" if enabled else "disabled")

        def show(*_a):
            if self.root.focus_get() is e:
                return                                  # don't overwrite what the user is typing
            st = e.cget("state")
            e.config(state="normal")
            e.delete(0, "end")
            e.insert(0, fmt())
            e.config(state=st)

        def apply(_ev=None):
            txt = e.get().strip().replace(",", ".")
            try:
                x = float(txt)
            except ValueError:
                x = None
            if x is not None:
                x = max(lo, min(hi, x))
                x = round(round(x / res) * res, dec)
                var.set(x)
            e.after_idle(lambda: (e.delete(0, "end"), e.insert(0, fmt())))
            if _ev is not None and _ev.keysym in ("Return", "KP_Enter"):
                self.root.focus_set()                   # leave the box so the bar and box agree again
        e.bind("<Return>", apply)
        e.bind("<KP_Enter>", apply)
        e.bind("<FocusOut>", apply)
        e.bind("<FocusIn>", lambda _ev: e.select_range(0, "end"))
        tid = var.trace_add("write", show)
        show()
        Tooltip(e, f"Type a value ({lo:g} to {hi:g}) and press Enter, or drag the bar.")
        return e, tid

    def _bodies_row(self, parent, row, creature=True):
        import skeletons
        r = ttk.Frame(parent)
        r.grid(row=row, column=0, columnspan=2, sticky="w")
        ttk.Label(r, text="Bodies:").pack(side="left")
        for k, text in (("male", "Male"), ("female", "Female")):
            cb = ttk.Checkbutton(r, text=text, variable=self.var[k])
            cb.pack(side="left", padx=4)
            self.body_checks = getattr(self, "body_checks", []) + [cb]
        if "skel_label" not in self.var:
            self.var["skel_label"] = tk.StringVar(value=skeletons.PROFILES["human"]["label"])
            self.var["skel_path"] = tk.StringVar()
        ttk.Label(r, text="Skeleton:").pack(side="left", padx=(12, 2))
        sc = ttk.Combobox(r, textvariable=self.var["skel_label"], state="readonly", width=20,
                          values=[skeletons.PROFILES[k]["label"] for k in skeletons.ORDER])
        sc.pack(side="left")
        sc.bind("<<ComboboxSelected>>", lambda _e: self._skeleton_chosen())
        Tooltip(sc, "Who the animation is for: people (XPMSSE), werewolves and werebears, vampire lords, or a custom "
                    "race (pick its skeleton.hkx). Beasts get one file, in their own animations folder.")
        if "creature_video" not in self.var:
            self.var["creature_video"] = tk.BooleanVar(value=False)
        if not creature:
            return
        cv = ttk.Checkbutton(r, text="Video shows the creature", variable=self.var["creature_video"])
        cv.pack(side="left", padx=(8, 0))
        self.creature_checks = getattr(self, "creature_checks", []) + [cv]   # Animation and OAR tabs: one each
        Tooltip(cv, "Beasts only. Tick it when the video shows the creature itself (e.g. an AI werewolf video): its "
                    "back and neck follow the video's posture. Leave it off when a person acts the part: the beast "
                    "keeps its own hunch.")
        self._creature_state()

    def _creature_state(self):
        for cv in getattr(self, "creature_checks", []):
            cv.configure(state="normal" if self._skel_profile() != "human" else "disabled")

    def _skel_profile(self):
        import skeletons
        lab = self.var["skel_label"].get() if "skel_label" in self.var else ""
        return next((k for k in skeletons.ORDER if skeletons.PROFILES[k]["label"] == lab), "human")

    def _skeleton_chosen(self):
        import skeletons
        prof = self._skel_profile()
        if prof == "custom":
            p = filedialog.askopenfilename(title="The custom race's skeleton (character assets\\skeleton.hkx)",
                                           filetypes=[("Skeleton", "*.hkx *.xml"), ("All files", "*.*")])
            if not p:
                self.var["skel_label"].set(skeletons.PROFILES["human"]["label"])
                prof = "human"
            else:
                self.var["skel_path"].set(p)
        beast = prof != "human"
        for cb in getattr(self, "body_checks", []):
            cb.configure(state="disabled" if beast else "normal")
        self._creature_state()
        self._catalog = None                                 # the animation list depends on the skeleton
        self._match_info()
        if self._mode() == "edit":
            self._edit_file_changed()

    def _length_rows(self, parent, row):
        """Cut / hold (request, 2026-12-05): shorten the made animation without tracking again, and hold the first /
        last pose. In the Options panel and the Edit tab (the same settings); compact for the narrow panel."""
        g = ttk.Frame(parent)
        g.grid(row=row, column=0, columnspan=4, sticky="w", padx=6, pady=(6, 0))
        cut_tip = ("Keep only this part of the animation: from / to, in seconds of the full clip (empty = from the "
                   "start / to the end). Only takes seconds: the tracking is reused. The 3D view's 'Cut before here' "
                   "/ 'Cut after here' fill it in from its timeline.")
        hold_tip = ("Make it longer: hold the first pose (left box) before the motion starts, and / or the last pose "
                    "(right box) after it ends, in seconds (e.g. stay cuddled while the camera pans out). 'breathe': "
                    "the chest rises and falls gently instead of a statue. A Studio time range over the hold can "
                    "pose a follow-through (finish a punch). Holding the last pose turns the Loop blend off, so the "
                    "end stays put instead of easing back to the opening pose.")
        for r, (lab, k1, mid, k2, tip) in enumerate((("Cut (s):", "cut_start", "to", "cut_end", cut_tip),
                                                     ("Hold (s):", "hold_start", "+", "hold_end", hold_tip))):
            l0 = ttk.Label(g, text=lab)
            l0.grid(row=r, column=0, sticky="w")
            e1 = ttk.Entry(g, textvariable=self.var[k1], width=4)
            e1.grid(row=r, column=1, padx=(2, 1), pady=1)
            ttk.Label(g, text=mid).grid(row=r, column=2)
            e2 = ttk.Entry(g, textvariable=self.var[k2], width=4)
            e2.grid(row=r, column=3, padx=(1, 0), pady=1)
            for w in (l0, e1, e2):
                Tooltip(w, tip)
        sub = ttk.Frame(g)
        sub.grid(row=2, column=0, columnspan=4, sticky="w")
        ttk.Label(sub, text="first + last pose", style="Dim.TLabel").pack(side="left")
        cb = ttk.Checkbutton(sub, text="breathe", variable=self.var["hold_breathe"])
        cb.pack(side="left", padx=(2, 0))
        Tooltip(cb, hold_tip)
        cb2 = ttk.Checkbutton(sub, text="back to start", variable=self.var["back_to_start"])
        cb2.pack(side="left", padx=(4, 0))
        Tooltip(cb2, BACK_TIP)
        # Chain (request, 2026-12-05): line this animation up with the one before / after it, exactly
        chain_tip = ("Chain animations (e.g. a wave, then the pull into a cuddle as the next OStim scene). "
                     "'From...': pick the animation that plays before this one (an OStim scene: one file per actor, "
                     "in actor order); this one then starts exactly where it ends: every bone, position and turn. "
                     "'Into...': the one that plays after; this one ends exactly where it starts. The people are "
                     "moved and turned on the floor to meet it, then ease in / out over half a second. Turns the "
                     "Loop blend off. Each Make also writes a pose report (every bone's exact position, first and "
                     "last frame) into the work folder.")
        ch = ttk.Frame(g)
        ch.grid(row=3, column=0, columnspan=4, sticky="w", pady=(2, 0))
        l0 = ttk.Label(ch, text="Chain:")
        l0.pack(side="left")
        for text, which in (("From...", "from"), ("Into...", "into"), ("Clear", "clear")):
            b = ttk.Button(ch, text=text, width=len(text) + 1, command=lambda w=which: self._chain_pick(w))
            b.pack(side="left", padx=(2, 0))
            Tooltip(b, chain_tip)
        e = ttk.Entry(ch, textvariable=self.var["chain_blend"], width=4)
        e.pack(side="left", padx=(4, 0))
        ttk.Label(ch, text="s").pack(side="left")
        Tooltip(e, "Ease (seconds): how long this animation takes to blend from the other one's pose (and into the "
                   "next one's). Longer = softer when the two put the people in different places. Default 0.5.")
        Tooltip(l0, chain_tip)
        note = ttk.Label(g, text="", style="Dim.TLabel")
        note.grid(row=4, column=0, columnspan=4, sticky="w")
        self._chain_notes = getattr(self, "_chain_notes", []) + [note]
        self._chain_note()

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
        self._target_combo(an).grid(
            row=4, column=1, sticky="w", **pad)
        self.var["make_zip"] = tk.BooleanVar()
        zb = ttk.Checkbutton(an, text="Also make a zip (to install with a mod manager)", variable=self.var["make_zip"])
        zb.grid(row=5, column=0, columnspan=2, sticky="w", **pad)
        self._match_rows(an, 6, pad)
        Tooltip(zb, "Files: <name>_male.hkx / <name>_female.hkx in the output folder (plus the vanilla copies if "
                    "ticked). With this, also <mod name>.zip with everything in it, next to the folder. The OAR and OStim tabs always make a zip.")

    def _build_tab_edit(self, mid, pad):
        """Edit animation tab (request, 2026-12-05: "make this an animation studio first"): an animation you already
        have -> the Studio and the 3D view (rings) -> saved as plain .hkx files or an OAR mod (pipeline Job._edit)."""
        self.var["source_anim"] = tk.StringVar()
        self.var["glb_animation"] = tk.StringVar()
        self.var["edit_as"] = tk.StringVar(value="animation")
        self.var["edit_loop_blend"] = tk.DoubleVar(value=0.0)
        self.edit_actors = []                    # Import .glb...: the characters (pipeline job key edit_actors)
        an = ttk.LabelFrame(mid, text="2. The animation to edit", padding=6)
        an.pack(side="left", fill="both", expand=True)
        an.columnconfigure(1, weight=1)
        ttk.Label(an, text="File:").grid(row=0, column=0, sticky="w", **pad)
        e = ttk.Entry(an, textvariable=self.var["source_anim"])
        e.grid(row=0, column=1, columnspan=2, sticky="ew", **pad)
        e.bind("<FocusOut>", lambda _e: self._edit_file_changed())
        ttk.Button(an, text="Browse...", command=self._edit_browse).grid(row=0, column=3, **pad)
        nb = ttk.Button(an, text="New from scratch...", command=self._new_from_scratch)
        nb.grid(row=0, column=4, **pad)
        ib = ttk.Button(an, text="Import .glb...", command=self._glb_import)
        ib.grid(row=0, column=5, **pad)
        Tooltip(ib, "Open one or more .glb files from Blender (or ones AR27 exported) to edit and save as game files. "
                    "For each file AR27 asks who it is (male, female, werewolf, vampire lord, or your own skeleton) "
                    "and whether it is the same character as one already imported (its files then play one after "
                    "the other as one animation) or another character (e.g. the second actor of an OStim scene). "
                    "Bones must keep the game's names.")
        Tooltip(nb, "No video and no file: start from a standing pose, the game's T-pose, or a pose from a file you "
                    "pick, held for a few seconds. Then pose keys in the 3D view make it move (+ Pose key here, "
                    "Ease in from...).")
        drop = tk.Label(an, text="Drop a .hkx or .glb animation here" if HAVE_DND else "Pick a .hkx, .xml or .glb "
                        "animation with Browse...", height=1, pady=4, bg=C["field"], fg=C["accent"], relief="flat",
                        highlightthickness=1, highlightbackground=C["accent_dark"], font=("Segoe UI", 10, "italic"))
        drop.grid(row=1, column=0, columnspan=4, sticky="ew", **pad)
        # a .glb back from Blender with several animations (Blender exports every action): pick one
        self.glb_row = ttk.Frame(an)
        ttk.Label(self.glb_row, text="Animation:").pack(side="left")
        self.glb_combo = ttk.Combobox(self.glb_row, textvariable=self.var["glb_animation"], state="readonly", width=18)
        self.glb_combo.pack(side="left", padx=4)
        self.glb_combo.bind("<<ComboboxSelected>>", lambda _e: self._edit_file_changed())
        Tooltip(self.glb_combo, "This .glb has several animations (Blender exports every action in the file: the "
                                "original and your edited copies). Pick the one to use.")
        self.glb_row.grid(row=1, column=4, sticky="w", **pad)
        self.glb_row.grid_remove()
        if HAVE_DND:
            for target in (drop, e):
                target.drop_target_register(DND_FILES)
                target.dnd_bind("<<Drop>>", self._edit_drop)
        self.edit_info = ttk.Label(an, style="Dim.TLabel", wraplength=640, justify="left", text=self.EDIT_INFO_START)
        self.edit_info.grid(row=2, column=0, columnspan=4, sticky="w", **pad)
        self.actors_clear = ttk.Button(an, text="Clear characters", command=self._actors_clear)
        self.actors_clear.grid(row=2, column=4, sticky="nw", **pad)
        Tooltip(self.actors_clear, "Forget the imported characters: back to one file (File box, Bodies, Skeleton).")
        self.actors_clear.grid_remove()
        self._bodies_row(an, 3, creature=False)
        ttk.Label(an, text="Animation name:").grid(row=4, column=0, sticky="w", **pad)
        ttk.Entry(an, textvariable=self.var["anim_name"], width=24).grid(row=4, column=1, sticky="w", **pad)
        ttk.Label(an, text="Save as:").grid(row=5, column=0, sticky="w", **pad)
        sv = ttk.Frame(an)
        sv.grid(row=5, column=1, columnspan=3, sticky="w", **pad)
        r1 = ttk.Radiobutton(sv, text=".hkx files", value="animation", variable=self.var["edit_as"])
        r1.pack(side="left")
        Tooltip(r1, "<name>_male.hkx / <name>_female.hkx (or <name>_beast.hkx) in the mod folder, for your own mods, "
                    "Blender or a vanilla replacer.")
        r2 = ttk.Radiobutton(sv, text="an OAR mod, replacing:", value="oar", variable=self.var["edit_as"])
        r2.pack(side="left", padx=(12, 4))
        Tooltip(r2, "A ready-to-install Open Animation Replacer mod (zip) that replaces this game animation, with the "
                    "highest priority, for everyone.")
        self._target_combo(sv).pack(side="left")
        r3 = ttk.Radiobutton(sv, text="an OStim scene", value="ostim", variable=self.var["edit_as"])
        r3.pack(side="left", padx=(12, 0))
        Tooltip(r3, "An OStim NG scene (zip, like the OStim pack tab makes): each imported character is one actor, in "
                    "import order (people only, 1 to 4). One file without characters: a one-actor scene.")
        ex = ttk.Frame(an)
        ex.grid(row=6, column=0, columnspan=4, sticky="w", **pad)
        ttk.Checkbutton(ex, text="Also make a zip (.hkx files)", variable=self.var["make_zip"]).pack(side="left")
        ttk.Checkbutton(ex, text="Also export for Blender", variable=self.var["blender_le"]).pack(
            side="left", padx=(12, 0))
        eb = ttk.Button(ex, text="Export .glb...", command=self._glb_export)
        eb.pack(side="left", padx=(12, 0))
        Tooltip(eb, "Save this animation as a .glb for Blender now, with your Studio changes, Cut / Hold and loop "
                    "blend (what Save edited animation would make). In Blender: Frame Rate 30, then File > Import > "
                    "glTF 2.0.")
        lr = ttk.Frame(an)
        lr.grid(row=7, column=0, columnspan=4, sticky="w", **pad)
        ttk.Label(lr, text="Loop blend:").pack(side="left")
        box, _t = self._num_box(lr, self.var["edit_loop_blend"], 0.0, 1.5, 0.01, width=5)
        box.pack(side="left", padx=4)
        ttk.Label(lr, text="s  (0 = keep the animation exactly as it is; more eases the end into the start)",
                  style="Dim.TLabel").pack(side="left")
        self.var["edit_loop_blend"].trace_add("write", lambda *_a: self._preview_dirty())
        b = ttk.Button(an, text="Edit it in the Studio + 3D view", style="Accent.TButton",
                       command=self._edit_open_studio)
        self._length_rows(an, 8)
        b.grid(row=10, column=0, columnspan=4, sticky="w", padx=6, pady=(8, 2))
        Tooltip(b, "Opens the Studio and the 3D view with this animation. Drag the coloured rings to turn the whole "
                   "body or the bone you click, tick Arrows to move it instead (cm), or use the Studio's sliders. "
                   "Then press 'Save edited animation'.")
        ttk.Label(an, style="Dim.TLabel", wraplength=640, justify="left", text=(
            "How: 1. Pick the file and the skeleton it is for.  2. 'Edit it in the Studio + 3D view': drag the red, "
            "green and blue rings around the body (or a bone you click) to turn it, or tick Arrows to move it, for "
            "the whole animation or a time range.  3. Press 'Save edited animation'. Nothing else in the animation changes.")).grid(
            row=11, column=0, columnspan=4, sticky="w", padx=6, pady=(2, 0))

    def _glb_import(self, paths=None):
        """Import .glb...: one or more .glb files back from Blender into the Edit animation tab (request, 2026-12-07:
        "We need to be able to input multiple glb files. Each time you import one it asks if it is male, female,
        werewolf, vampire lord, or other ... It also asks if this is the same character or a different
        character."). Each file: who it is and which character (_glb_ask). Returns the characters."""
        import gltfanim
        if paths is None:
            paths = filedialog.askopenfilenames(title="Import .glb animations (from Blender): one or more",
                                                filetypes=gltfanim.TYPES + [("All files", "*.*")])
        paths = list(paths or [])
        if not paths:
            return None
        self.tabs.select([m[0] for m in MODES].index("edit"))
        self.root.update()
        actors = [dict(a, files=list(a["files"])) for a in self.edit_actors]
        if actors and not messagebox.askyesno(
                "AR27", f"{len(actors)} character(s) are already imported.\n\nYes = add these files to them.\n"
                        "No = start over with these files."):
            actors = []
        for k, p in enumerate(paths):
            ans = self._glb_ask(p, k, len(paths), actors)
            if ans is None:                       # Cancel: stop here, keep what was answered
                break
            if ans.get("skip"):
                continue
            f = {"path": os.path.abspath(p), "anim": ""}
            if ans.get("same") is not None:
                actors[ans["same"]]["files"].append(f)
            else:
                actors.append({"body": ans["body"], "skeleton": ans.get("skeleton", ""),
                               "meshes": ans.get("meshes") or [], "files": [f]})
        if actors:
            self._actors_set(actors)
        return actors

    @staticmethod
    def _glb_tag(path):
        """An actor tag in a file name: AR27's OStim files end in _1M / _2F (or _A0 / _A1): (index, M/F or "")."""
        import re
        m = re.search(r"_(\d+)([MF])$", os.path.splitext(os.path.basename(path))[0], re.I) or \
            re.search(r"_A(\d+)()$", os.path.splitext(os.path.basename(path))[0], re.I)
        return (int(m.group(1)), m.group(2).upper()) if m else None

    def _glb_guess(self, path, actors):
        """(body, same character index or None) suggested for a file."""
        tag = self._glb_tag(path)
        low = os.path.basename(path).lower()
        body = None
        if tag and tag[1]:
            body = "female" if tag[1] == "F" else "male"
        elif "female" in low:
            body = "female"
        elif "male" in low:
            body = "male"
        elif "werewolf" in low or "werebear" in low:
            body = "werewolf"
        elif "vampire" in low:
            body = "vampirelord"
        if body is None:
            try:
                import animfile
                n = animfile.track_count(path, pipeline.load_config()["hkxc"], os.path.join(APP_DIR, "cache", "edit"))
                fits = [k for k, c in (getattr(self, "_skel_counts", None) or {}).items() if c == n and k != "human"]
                body = fits[0] if len(fits) == 1 else None
            except Exception:  # noqa: BLE001
                pass
        if body is None:
            people = [a["body"] for a in actors if a["body"] in ("male", "female")]
            body = "female" if people and people[-1] == "male" else "male"
        same = None
        if actors:
            last = actors[-1]
            tags = {self._glb_tag(f["path"]) for f in last["files"]}
            if tag is None and None in tags:
                same = len(actors) - 1                # untagged files after untagged ones: the next part
            elif tag is not None:
                same = next((i for i, a in enumerate(actors)
                             if any((self._glb_tag(f["path"]) or (None,))[0] == tag[0] for f in a["files"])), None)
        return body, same

    def _glb_ask(self, path, k, n, actors):
        """The question for one imported file: who it is (body) and which character. Returns dict(body, skeleton,
        meshes, same) / dict(skip=True) / None (Cancel). Tests replace it."""
        import animfile
        body0, same0 = self._glb_guess(path, actors)
        dlg = tk.Toplevel(self.root)
        dlg.title(f"Import .glb ({k + 1} of {n})")
        dlg.transient(self.root)
        dlg.configure(bg=C["bg"])
        f = ttk.Frame(dlg, padding=12)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text=os.path.basename(path), foreground=C["gold"]).grid(row=0, column=0, columnspan=3, sticky="w")
        row = 1
        who = tk.StringVar(value="new" if same0 is None else str(same0))
        if actors:
            ttk.Label(f, text="Is this the same character as one already imported?").grid(
                row=row, column=0, columnspan=3, sticky="w", pady=(8, 2))
            row += 1
            for i, a in enumerate(actors):
                ttk.Radiobutton(f, text=f"Same character: {animfile.actor_label(i, a)}  (plays after it, joined into "
                                        "one animation)", value=str(i), variable=who,
                                command=lambda: state()).grid(row=row, column=0, columnspan=3, sticky="w",
                                                              padx=(12, 0))
                row += 1
            ttk.Radiobutton(f, text="A different character (another body)", value="new", variable=who,
                            command=lambda: state()).grid(row=row, column=0, columnspan=3, sticky="w", padx=(12, 0))
            row += 1
        ttk.Label(f, text="Who is it?").grid(row=row, column=0, columnspan=3, sticky="w", pady=(8, 2))
        row += 1
        body = tk.StringVar(value=body0)
        radios = []
        rb = ttk.Frame(f)
        rb.grid(row=row, column=0, columnspan=3, sticky="w", padx=(12, 0))
        row += 1
        for b in animfile.BODIES:
            r = ttk.Radiobutton(rb, text=animfile.BODY_LABELS[b], value=b, variable=body, command=lambda: state())
            r.pack(side="left", padx=(0, 8))
            radios.append(r)
        skel, mesh = tk.StringVar(), tk.StringVar()
        other = ttk.Frame(f)
        other.grid(row=row, column=0, columnspan=3, sticky="ew", padx=(12, 0), pady=(4, 0))
        row += 1
        ttk.Label(other, text="Skeleton:").grid(row=0, column=0, sticky="w")
        ttk.Entry(other, textvariable=skel, width=48).grid(row=0, column=1, padx=4)

        def pick_skel():
            p = filedialog.askopenfilename(parent=dlg, title="Its skeleton (character assets\\skeleton.hkx)",
                                           filetypes=[("Skeleton", "*.hkx *.xml"), ("All files", "*.*")])
            if p:
                skel.set(p)
        ttk.Button(other, text="Browse...", command=pick_skel).grid(row=0, column=2)
        ttk.Label(other, text="Meshes:").grid(row=1, column=0, sticky="w")
        ttk.Entry(other, textvariable=mesh, width=48).grid(row=1, column=1, padx=4)

        def pick_mesh():
            ps = filedialog.askopenfilenames(parent=dlg, title="Its body meshes (.nif), for the 3D view",
                                             filetypes=[("Meshes", "*.nif"), ("All files", "*.*")])
            if ps:
                mesh.set("|".join(ps))
        ttk.Button(other, text="Browse...", command=pick_mesh).grid(row=1, column=2)
        ttk.Label(other, style="Dim.TLabel", text="Meshes are optional: the 3D view shows them (else the skeleton "
                                                  "only).").grid(row=2, column=1, sticky="w")
        done = {}

        def state():
            same = who.get() != "new"
            if same:
                body.set(actors[int(who.get())]["body"])
            for r in radios:
                r.configure(state="disabled" if same else "normal")
            if body.get() == "custom" and not same:
                other.grid()
            else:
                other.grid_remove()

        def ok():
            if who.get() != "new":
                done.update(same=int(who.get()))
            elif body.get() == "custom" and not os.path.exists(skel.get().strip().strip('"')):
                messagebox.showinfo("AR27", "Other: pick its skeleton (.hkx or .xml) with Browse...", parent=dlg)
                return
            else:
                done.update(body=body.get(), same=None, skeleton=skel.get().strip().strip('"') if body.get() ==
                            "custom" else "", meshes=[m for m in mesh.get().split("|") if m.strip()]
                            if body.get() == "custom" else [])
            dlg.destroy()

        def skip():
            done.update(skip=True)
            dlg.destroy()
        state()
        b = ttk.Frame(f)
        b.grid(row=row, column=0, columnspan=3, sticky="e", pady=(12, 0))
        ttk.Button(b, text="Import", style="Accent.TButton", command=ok).pack(side="left", padx=4)
        ttk.Button(b, text="Skip this file", command=skip).pack(side="left", padx=4)
        ttk.Button(b, text="Cancel", command=dlg.destroy).pack(side="left")
        dlg.grab_set()
        self.root.wait_window(dlg)
        return done or None

    def _actors_set(self, actors):
        """The Edit tab's characters (Import .glb...): shown under the drop zone; Bodies / Skeleton then don't
        apply. [] = back to one file."""
        import animfile
        self.edit_actors = actors
        self._edit_cache = None
        on = bool(actors)
        for cb in getattr(self, "body_checks", []):
            if str(cb.winfo_toplevel()) == str(self.root):
                cb.configure(state="disabled" if on else ("disabled" if self._skel_profile() != "human" else
                                                          "normal"))
        if on:
            self.var["glb_animation"].set("")
            self.var["source_anim"].set(actors[0]["files"][0]["path"])
            self.glb_row.grid_remove()
            self.actors_clear.grid()
            lines = []
            for i, a in enumerate(actors):
                try:
                    r, _s = self._actor_read(i)
                    lines.append(f"{animfile.actor_label(i, a)}: {r['frames']} frames, {r['duration']:.2f} s, "
                                 f"{len(r['annotations'])} events" + (f" (note: {r['note']})" if r.get("note") else ""))
                except Exception as e:  # noqa: BLE001
                    lines.append(f"{animfile.actor_label(i, a)}: can't be read: {e}")
            many = len(actors) > 1
            self.edit_info.config(text="\n".join(lines) + (
                "\nSave as .hkx files (one per character) or an OStim scene; the Studio edits characters 1 and 2."
                if many else "\nBodies / Skeleton above don't apply: the character's own body is used."))
        else:
            self.actors_clear.grid_remove()
            self.edit_info.config(text=self.EDIT_INFO_START)
        self._preview_dirty()

    def _actors_clear(self):
        self._actors_set([])
        self._edit_file_changed()

    def _actor_read(self, i):
        """(character i read and joined (animfile.read_actor), its skeleton XML), read once per version."""
        import animfile
        import skeletons
        a = self.edit_actors[i]
        cfg = pipeline.load_config()
        j = animfile.actor_job(a)
        skel = skeletons.skeleton_xml(j, cfg, self._game_res() if skeletons.is_beast(j) and
                                      skeletons.profile(j) != "custom" else None)
        key = (json.dumps(a, sort_keys=True), tuple(os.path.getmtime(f["path"]) for f in a["files"]), skel,
               float(self.var["chain_blend"].get() or 0.5) if "chain_blend" in self.var else 0.5)
        cache = getattr(self, "_actor_cache", None) or {}
        if key not in cache:
            cache[key] = animfile.read_actor(a, skel, cfg["hkxc"], os.path.join(APP_DIR, "cache", "edit"),
                                             blend=key[3])
            if len(cache) > 8:
                cache.pop(next(iter(cache)))
        self._actor_cache = cache
        return cache[key], skel

    def _two_actors(self):
        """The Studio edits two actors: OStim, camera angles, or the Edit tab with two or more characters."""
        return self._out_mode in ("ostim", "angle2") or (self._out_mode == "edit" and len(self.edit_actors) > 1)

    def _glb_export(self):
        """Export .glb...: the Edit tab's animation, edits included, as a .glb for Blender."""
        p = self.var["source_anim"].get().strip().strip('"')
        if not p or not os.path.exists(p):
            messagebox.showerror("AR27", "Pick the animation to export first (File, Browse or Import .glb).")
            return
        name = self.var["anim_name"].get().strip() or os.path.splitext(os.path.basename(p))[0]
        folder = self.var["output_dir"].get().strip() or os.path.dirname(p)
        dst = filedialog.asksaveasfilename(title="Export as .glb (for Blender)", defaultextension=".glb",
                                           initialdir=folder, initialfile=name + ".glb",
                                           filetypes=[("Blender / glTF", "*.glb")])
        if not dst:
            return
        self._job_extra = {"glb_export": dst}
        if not self.var["output_dir"].get().strip():
            self._job_extra["output_dir"] = os.path.dirname(dst)
        self._start()

    def _edit_browse(self):
        import animfile
        p = filedialog.askopenfilename(title="Choose the animation to edit", filetypes=animfile.TYPES)
        if p:
            if self.edit_actors:
                self._actors_set([])
            self.var["source_anim"].set(p)
            self._edit_file_changed()

    def _edit_drop(self, event):
        if self.edit_actors:
            self._actors_set([])
        self.var["source_anim"].set(self.root.tk.splitlist(event.data)[0])
        self._edit_file_changed()

    def _game_res(self):
        """The user's game files (Game folders settings), or None."""
        import gameres
        prefs = gameres.load_prefs(pipeline.CONFIG_PATH)
        if not prefs.get("game_data"):
            return None
        return gameres.GameResources(prefs["game_data"], prefs.get("mo2_mods", ""), prefs.get("mo2_profile", ""))

    def _edit_anim(self):
        """(the animation being edited (animfile.read), its skeleton XML), read once per file + skeleton."""
        import animfile
        import skeletons
        if self.edit_actors:                          # imported characters: character 1 (joined)
            return self._actor_read(0)
        p = self.var["source_anim"].get().strip().strip('"')
        if not p or not os.path.exists(p):
            raise ValueError("Pick the animation to edit first (Edit animation tab).")
        cfg = pipeline.load_config()
        j = {"skeleton": self._skeleton_job()}
        skel = skeletons.skeleton_xml(j, cfg, self._game_res() if skeletons.is_beast(j) else None)
        want = self.var["glb_animation"].get() or None
        key = (os.path.abspath(p), os.path.getmtime(p), skel, want)
        cache = getattr(self, "_edit_cache", None)
        if cache and cache[0] == key:
            return cache[1], skel
        a = animfile.read(p, skel, cfg["hkxc"], os.path.join(APP_DIR, "cache", "edit"), anim_name=want)
        self._edit_cache = (key, a)
        return a, skel

    def _edit_file_changed(self):
        p = self.var["source_anim"].get().strip().strip('"')
        if not p:
            return
        if self.edit_actors:
            if os.path.abspath(p) == self.edit_actors[0]["files"][0]["path"]:
                return                            # the characters' summary stays
            self._actors_set([])                  # another file typed in: one file again
        if not os.path.exists(p):
            self.edit_info.config(text="File not found.")
            return
        self.edit_info.config(text="Reading...")
        self.root.update_idletasks()
        try:
            switched = self._edit_guess_skeleton(p)
            import gltfanim
            if gltfanim.is_gltf(p):
                names, _default = gltfanim.animations(p)
                if self.var["glb_animation"].get() not in names:
                    self.var["glb_animation"].set("")
                self.glb_combo.configure(values=names)
            else:
                names = []
                self.var["glb_animation"].set("")
            a, _skel = self._edit_anim()
            if len(names) > 1:
                self.var["glb_animation"].set(a.get("anim_name") or "")
                self.glb_row.grid()
            else:
                self.glb_row.grid_remove()
            self.edit_info.config(text=(
                f"{os.path.basename(p)}: {a['frames']} frames, {a['duration']:.2f} s ({a['fps']:.0f} fps), "
                f"{a['tracks']} bone tracks, {len(a['annotations'])} events (kept)."
                + (f"\nSkeleton set to {switched}: this file was made for it." if switched else "")
                + (f"\nNote: {a['note']}." if a["note"] else "")))
        except Exception as e:  # noqa: BLE001
            self.edit_info.config(text=f"{os.path.basename(p)} can't be read: {e}")

    def _edit_guess_skeleton(self, p):
        """Pick the skeleton the file was made for, when exactly one fits its bone tracks and the one picked doesn't
        (a werewolf attack opened with Human picked). Returns the label switched to, or None. Custom skeletons are
        never replaced."""
        import animfile
        import retarget as rt
        import skeletons
        cur = self._skel_profile()
        if cur == "custom":
            return None
        cfg = pipeline.load_config()
        n = animfile.track_count(p, cfg["hkxc"], os.path.join(APP_DIR, "cache", "edit"))
        counts = getattr(self, "_skel_counts", None) or {}
        for prof in ("human", "werewolf", "vampirelord"):
            if prof not in counts:
                try:
                    res = self._game_res() if prof != "human" else None
                    skel = skeletons.skeleton_xml({"skeleton": {"profile": prof}}, cfg, res)
                    counts[prof] = len(rt.load_skeleton_rest(skel)[0])
                except Exception:  # noqa: BLE001  (no game folders set: beasts can't be checked)
                    continue
        self._skel_counts = counts
        fits = [k for k, c in counts.items() if c == n]
        if cur in fits or len(fits) != 1:
            return None
        lab = skeletons.PROFILES[fits[0]]["label"]
        self.var["skel_label"].set(lab)
        for cb in getattr(self, "body_checks", []):
            cb.configure(state="disabled" if fits[0] != "human" else "normal")
        self._creature_state()
        self._catalog = None
        return lab

    NEW_DIR = os.path.join(APP_DIR, "new_animations")

    def _new_from_scratch(self):
        """New from scratch (request, 2026-12-05): standing / the game's T-pose / a pose from a file, held for a few
        seconds, written to the new_animations folder and opened in the Studio + 3D view like any file."""
        import animfile
        if str(self.btn_go.cget("state")) == "disabled":
            messagebox.showinfo(APP_NAME, "Something is still running. Wait for it to finish (or Cancel it) first.")
            return
        dlg = tk.Toplevel(self.root)
        dlg.title("New from scratch")
        dlg.transient(self.root)
        dlg.configure(bg=C["bg"])
        f = ttk.Frame(dlg, padding=12)
        f.pack(fill="both", expand=True)
        kind = tk.StringVar(value="stand")
        src = tk.StringVar()
        frame = tk.StringVar(value="last")
        secs = tk.StringVar(value="4")
        ttk.Label(f, text="Start from:").grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Radiobutton(f, text="Standing (relaxed, arms at the sides)", value="stand", variable=kind).grid(
            row=1, column=0, columnspan=3, sticky="w", padx=(12, 0))
        ttk.Radiobutton(f, text="The game's T-pose (the skeleton's own pose)", value="tpose", variable=kind).grid(
            row=2, column=0, columnspan=3, sticky="w", padx=(12, 0))
        ttk.Radiobutton(f, text="A pose from a file:", value="file", variable=kind).grid(
            row=3, column=0, sticky="w", padx=(12, 0))
        ttk.Entry(f, textvariable=src, width=40).grid(row=3, column=1, sticky="ew", padx=4)

        def browse():
            p = filedialog.askopenfilename(parent=dlg, title="The animation to take the pose from",
                                           filetypes=animfile.TYPES)
            if p:
                src.set(p)
                kind.set("file")
        ttk.Button(f, text="Browse...", command=browse).grid(row=3, column=2)
        fr = ttk.Frame(f)
        fr.grid(row=4, column=1, columnspan=2, sticky="w", padx=4)
        ttk.Label(fr, text="its").pack(side="left")
        ttk.Radiobutton(fr, text="first frame", value="first", variable=frame).pack(side="left", padx=4)
        ttk.Radiobutton(fr, text="last frame", value="last", variable=frame).pack(side="left", padx=4)
        lr = ttk.Frame(f)
        lr.grid(row=5, column=0, columnspan=3, sticky="w", pady=(10, 0))
        ttk.Label(lr, text="Length:").pack(side="left")
        ttk.Entry(lr, textvariable=secs, width=6).pack(side="left", padx=4)
        ttk.Label(lr, text="s (Hold last adds more later)", style="Dim.TLabel").pack(side="left")
        ttk.Label(f, style="Dim.TLabel", wraplength=460, justify="left", text=(
            "Then, in the 3D view: go to the time the move should end, '+ Pose key here', pose the bones with the "
            "rings and arrows, and 'Ease in from...' to say when the move starts. AR27 fills in the motion.")).grid(
            row=6, column=0, columnspan=3, sticky="w", pady=(10, 0))
        done = {}

        def ok():
            try:
                s = float(secs.get())
            except ValueError:
                s = 0
            if not 0.5 <= s <= 120:
                messagebox.showinfo("AR27", "Length: between 0.5 and 120 seconds.", parent=dlg)
                return
            if kind.get() == "file" and not os.path.exists(src.get().strip().strip('"')):
                messagebox.showinfo("AR27", "Pick the file to take the pose from (Browse...).", parent=dlg)
                return
            done.update(kind=kind.get(), src=src.get().strip().strip('"'), frame=frame.get(), secs=s)
            dlg.destroy()
        b = ttk.Frame(f)
        b.grid(row=7, column=0, columnspan=3, sticky="e", pady=(12, 0))
        ttk.Button(b, text="Create", style="Accent.TButton", command=ok).pack(side="left", padx=4)
        ttk.Button(b, text="Cancel", command=dlg.destroy).pack(side="left")
        dlg.grab_set()
        self.root.wait_window(dlg)
        if done:
            self._new_from_scratch_make(**done)

    def _new_from_scratch_make(self, kind, secs, src="", frame="last", open_view=True):
        """Write the new animation and open it (also used by the tests)."""
        import animfile
        import skeletons
        cfg = pipeline.load_config()
        j = {"skeleton": self._skeleton_job()}
        skel = skeletons.skeleton_xml(j, cfg, self._game_res() if skeletons.is_beast(j) else None)
        import time
        stamp = time.strftime("%Y%m%d_%H%M%S")
        out = os.path.join(self.NEW_DIR, f"new_{kind}_{stamp}.xml")
        try:
            animfile.new_anim(kind, skel, secs, out, src=src, frame=frame, hkxc=cfg["hkxc"],
                              work=os.path.join(APP_DIR, "cache", "edit"))
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("AR27", f"Couldn't make the new animation: {e}")
            return None
        self.tabs.select([m[0] for m in MODES].index("edit"))
        self.root.update()                                # the Edit tab becomes the job's output
        if self.edit_actors:
            self._actors_set([])
        self.var["source_anim"].set(out)
        if not self.var["anim_name"].get().strip():
            self.var["anim_name"].set("new_animation")
        self.var["edit_loop_blend"].set(0.0)
        self._edit_file_changed()
        if open_view:
            self._edit_open_studio()
        self._undo_reset()                                # a new animation: its history starts here
        return out

    def _edit_open_studio(self):
        p = self.var["source_anim"].get().strip().strip('"')
        if not p or not os.path.exists(p):
            messagebox.showinfo("AR27", "Pick the animation to edit first: Browse..., or drop the file on the box.")
            return
        self.var["studio_on"].set(True)
        self.tabs.select([m[0] for m in MODES].index("studio"))
        self.root.update()
        self._open_preview3d()

    def _actors_view_data(self):
        """The 3D view's data for the imported characters: all of them when they share a skeleton (a scene, played
        together; the shorter ones hold their last pose), else character 1 only (the 3D view draws one skeleton).
        Returns (data, rest, note)."""
        import animfile
        import retarget as rt
        reads = [self._actor_read(i) for i in range(len(self.edit_actors))]
        skel = reads[0][1]
        same = all(s == skel for _a, s in reads)
        use = list(range(len(reads))) if same else [0]
        fps = reads[0][0]["fps"]
        rs = [animfile._resample(reads[i][0], fps) for i in use]
        T = max(r["t"].shape[0] for r in rs)
        acts = [animfile.hold_to(r, T) if len(rs) > 1 else (r["t"].copy(), list(r["q"])) for r in rs]
        a0 = self.edit_actors[0]
        names = max((r["names"] for r in rs), key=len)
        if any(len(r["names"]) != len(names) for r in rs):
            _n, _p, rt_, rq_ = rt.load_skeleton_rest(skel, full=True)
            wid = [animfile._widen(dict(r, t=t, q=q), names, max(rs, key=lambda x: len(x["names"]))["parents"], rt_, rq_)
                   for r, (t, q) in zip(rs, acts)]
            acts = [(w["t"], w["q"]) for w in wid]
        parents = max(rs, key=lambda x: len(x["names"]))["parents"]
        data = dict(names=list(names), parents=list(parents), fps=fps, actors=acts,
                    sexes=[animfile.actor_sex(self.edit_actors[i]) for i in use], ua=[0.5] * len(use),
                    kind="scene" if len(use) > 1 else "bodies", skeleton=skel, profile=animfile.actor_profile(a0),
                    uncut=True, authored=True, meshes=[self.edit_actors[i].get("meshes") or [] for i in use])
        note = "" if same else ("The characters have different skeletons: the 3D view shows character 1; Save makes "
                                "all of them.")
        return data, rt.load_skeleton_rest(skel, full=len(names) > rt.N_TRACKS), note

    def _studio_rotate(self, ai, row, k, total, phase):
        """The 3D view's rings and arrows (request, 2026-12-05): a drag turns `row` (a bone or the whole body) about
        axis k by `total` degrees since the drag began (arrows: moves NPC COM or a "(move)" row by `total` cm). With
        several selected, the 3D view calls once per row. It lands in the Studio adjustment being edited (the whole
        clip or the chosen range), so the sliders, the preview and Make all follow. Returns the value now set."""
        import retarget as rt
        data = self.p3d.data if self.p3d is not None else {}
        actor = ai if data.get("kind") == "scene" else 0
        if actor > 1:
            self.step_lbl.config(text="The Studio covers actors 1 and 2; move actors 3 and 4 with the Partners tab.")
            return None
        key = (actor, row, k)
        if key not in self.studio_vars:
            return None
        if phase == "start":
            if not self.var["studio_on"].get():
                self.var["studio_on"].set(True)
            if row in rt.STUDIO_FINGERS and not self.var["studio_fingers"].get():
                self.var["studio_fingers"].set(True)
                self._studio_rows()
            if row in rt.STUDIO_MOVES and not self.var["studio_moves"].get():
                self.var["studio_moves"].set(True)
                self._studio_rows()
            if row in rt.STUDIO_SWAYS and not self.var["studio_sways"].get():
                self.var["studio_sways"].set(True)
                self._studio_rows()
            base = row[:-len(rt.SWAY_SUFFIX)] if row.endswith(rt.SWAY_SUFFIX) else row
            if base in rt.STUDIO_EXTRA and not self.var["studio_extra"].get():
                self.var["studio_extra"].set(True)
                self._studio_rows()
            if not isinstance(getattr(self, "_gz_base", None), dict) or not getattr(self, "_gz_live", False):
                self._gz_base, self._gz_live = {}, True        # a new drag (one call per selected row)
            self._gz_base[key] = float(self.studio_vars[key].get())
            return self._gz_base[key]
        lim = studio_limit(row)
        if getattr(self, "_studio_key_mode", False) and lim == STUDIO_ROT:
            lim = KEY_ROT                                  # a pose key: animating from scratch needs the full turn
        v = float(max(-lim, min(lim, round(self._gz_base.get(key, 0.0) + total))))
        if float(self.studio_vars[key].get()) != v:
            self.studio_vars[key].set(v)
        if phase == "end" and key == list(self._gz_base)[-1]:
            self._gz_live = False                              # the drag's last row: done
        where = "whole clip" if self.studio_sel < 0 else f"range {self.studio_sel + 1}"
        cm = row == rt.STUDIO_POSITION or row in rt.STUDIO_MOVES
        tool = "Arrows" if cm else ("Sway" if row in rt.STUDIO_SWAYS else "Rings")
        self.step_lbl.config(text=f"{tool}: {row}, actor {actor + 1}, {'XYZ'[k]} = {'+/-' if tool == 'Sway' else ''}"
                                  f"{v:+.0f} {'cm' if cm else 'deg'} ({where})"
                                  + (" - done, Make again / Save to export." if phase == "end" else ""))
        return v

    def _build_tab_oar(self, mid, pad):
        an = ttk.LabelFrame(mid, text="2. OAR mod", padding=6)
        an.pack(side="left", fill="both", expand=True, padx=(0, 4))
        self._bodies_row(an, 0)
        ttk.Label(an, text="Replaces:").grid(row=1, column=0, sticky="w", **pad)
        self._target_combo(an).grid(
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
        self._match_rows(an, 6, pad)

    def _target_combo(self, parent):
        """The animation to replace: the common game animations first; the full list of the user's game
        animations is added when the list opens (needs the game folders)."""
        import gameanims
        common = [f for _, f in gameanims.COMMON]
        cb = ttk.Combobox(parent, textvariable=self.var["target_file"], values=common, width=24)

        def more():
            names = self._game_anim_names()
            human = self._skel_profile() == "human"
            if names:
                cb.configure(values=(common + ["-" * 20] if human else []) +
                             [n + ".hkx" for n in names if not human or n + ".hkx" not in common])
        cb.configure(postcommand=more)
        cb.bind("<<ComboboxSelected>>", lambda _e: self._match_info())
        Tooltip(cb, "The game animation this replaces. Runs, walks, sprints and attacks are in the list; open it "
                    "for every animation in your game (needs the game folders), or type a file name.")
        return cb

    def _game_catalog(self):
        if getattr(self, "_catalog", None) is None:
            import gameanims
            import gameres
            prefs = gameres.load_prefs(pipeline.CONFIG_PATH)
            if not prefs.get("game_data"):
                return None
            try:
                import skeletons
                res = gameres.GameResources(prefs["game_data"], prefs.get("mo2_mods", ""),
                                            prefs.get("mo2_profile", ""))
                self._catalog = gameanims.Catalog(res, pipeline.load_config()["hkxc"],
                                                  anim_dir=skeletons.anim_dir({"skeleton": self._skeleton_job()}))
            except Exception:  # noqa: BLE001
                return None
        return self._catalog

    def _game_anim_names(self):
        cat = self._game_catalog()
        return cat.names() if cat else []

    def _match_rows(self, parent, row, pad):
        """'Match the game's animation' (both the Animation and the OAR tab; shared settings)."""
        if "match_on" not in self.var:
            for k, d in (("match_on", False), ("match_in_place", True), ("match_face", True)):
                self.var[k] = tk.BooleanVar(value=d)
            for k in ("match_start", "match_end", "match_hit", "match_hit_game"):
                self.var[k] = tk.StringVar()
            self.var["match_on"].trace_add("write", lambda *_a: self._match_info())
            self.match_info_lbls = []
        r1 = ttk.Frame(parent)
        r1.grid(row=row, column=0, columnspan=2, sticky="w", **pad)
        cb = ttk.Checkbutton(r1, text="Match the game's animation", variable=self.var["match_on"])
        cb.pack(side="left")
        Tooltip(cb, "Fit your clip to the game's own version of the animation it replaces: its length, the attack's "
                    "hit moment and the footstep sounds, read from your game. Needed for runs, walks and attacks.")
        for k, text, tip in (("match_in_place", "In place", "Remove the travel across the clip (runs, walks: the game "
                                                            "moves the character itself)."),
                             ("match_face", "Face forward", "Turn the whole animation so the body faces the "
                                                            "character's forward.")):
            c = ttk.Checkbutton(r1, text=text, variable=self.var[k])
            c.pack(side="left", padx=(8, 0))
            Tooltip(c, tip)
        lbl = ttk.Label(parent, text="", style="Dim.TLabel", wraplength=470, justify="left")
        lbl.grid(row=row + 2, column=0, columnspan=2, sticky="w", padx=6)
        self.match_info_lbls.append(lbl)
        r2 = ttk.Frame(parent)
        r2.grid(row=row + 1, column=0, columnspan=2, sticky="w", **pad)
        for k, text, tip in (("match_start", "From", "Start of the part of the clip to use (s). For a run or walk: one "
                                                     "full stride, starting when the left foot lands."),
                             ("match_end", "To", "End of that part (s); empty = the clip's end. For a run: when the "
                                                 "left foot lands again."),
                             ("match_hit", "Impact", "Attacks: the moment the blow lands in your clip (s). It is "
                                                     "lined up with the game's HitFrame.")):
            ttk.Label(r2, text=text).pack(side="left", padx=(0, 2))
            e = ttk.Entry(r2, textvariable=self.var[k], width=5)
            e.pack(side="left")
            b = ttk.Button(r2, text="\u25b8", width=2, command=lambda k=k: self._match_set(k))
            b.pack(side="left", padx=(1, 8))
            Tooltip(e, tip)
            Tooltip(b, "Take the time of the frame shown in the video on the right (scrub to it first).")
        ttk.Label(r2, text="Hit in game").pack(side="left", padx=(4, 2))
        e = ttk.Entry(r2, textvariable=self.var["match_hit_game"], width=5)
        e.pack(side="left")
        Tooltip(e, "Only if AR27 can't find the game's hit time for this animation (e.g. unarmed attacks): the "
                   "game's HitFrame in seconds. Empty = from your game's animation data.")

    def _skeleton_job(self):
        return {"profile": self._skel_profile(), "path": self.var["skel_path"].get().strip() if "skel_path" in self.var
                else "", "anim_dir": "",
                "creature_video": bool(self.var["creature_video"].get()) if "creature_video" in self.var else False}

    def _clip_time(self):
        """The video preview's time, in seconds of the tracked (trimmed) clip."""
        t = int(self.pframe.get()) / (self._pv_fps or 30.0)
        if not self.people:                                  # showing the original video, not the trimmed clip
            try:
                t -= float(self.var["trim_start"].get() or 0)
            except ValueError:
                pass
        return max(0.0, t)

    def _match_set(self, k):
        self.var[k].set(f"{self._clip_time():.2f}")

    def _match_info(self):
        """Show what the game's version of the target is (length, loop, events), when Match is ticked."""
        if not getattr(self, "match_info_lbls", None):
            return
        text = ""
        tf = self.var["target_file"].get().strip()
        if self.var["match_on"].get() and tf:
            cat = self._game_catalog()
            if cat is None:
                text = "Set your game folders first (Studio -> 3D preview -> Game folders...)."
            else:
                import tempfile
                info = cat.info(os.path.splitext(os.path.basename(tf))[0].lower(),
                                "male" if self._skel_profile() == "human" else "",
                                os.path.join(tempfile.gettempdir(), "ar27_game"))
                if info is None:
                    text = f"{tf} isn't one of your game's character animations."
                else:
                    ev = ", ".join(f"{n} {t:.2f}" for t, n in info["events"] if n.lower() in
                                   ("hitframe", "weaponswing", "prehitframe", "attackstop")) or "none"
                    steps = ", ".join(f"{x} {t:.2f}" for t, x in info["annotations"]) or "none"
                    text = (f"The game's {tf}: {info['duration']:.3f} s, {'loops' if info['loop'] else 'plays once'}; "
                            f"footsteps: {steps}; attack timing: {ev}.")
        for lbl in self.match_info_lbls:
            lbl.config(text=text)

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
        self._trim_row(self.ost_video, 0, pad)
        self.ost_video.columnconfigure(1, weight=1)        # the wide row below must not widen column 0
        pf = ttk.Frame(self.ost_video)                     # the couple options: their own row (were cut off)
        pf.grid(row=1, column=0, columnspan=2, sticky="w")
        ttk.Label(self.ost_video, text="Mark each person M / F (or - to leave out) under the preview on the right.",
                  style="Dim.TLabel").grid(row=2, column=0, columnspan=2, sticky="w", **pad)
        for col, (k, text, tip) in enumerate((
                ("partner_spacing", "Keep bodies apart",
                 "The tracker guesses how far apart people are toward/away from the camera, and can put two bodies "
                 "inside each other (a hug). This pushes the actors apart just enough that their spines never "
                 "overlap. It allows for slim bodies only: fit your own body shapes with OStim's Align menu in game."),
                ("partner_hands", "Join hands that nearly meet",
                 "Where two actors' hands come close (about 30 cm or less), both arms bend so the hands meet, as in "
                 "a hand-hold. Hands are about the same size on every body, so this works for any BodySlide preset."),
                ("seat_lock", "Seated stay put",
                 "Someone sitting on the ground keeps their seat: hips, legs and feet stay on one spot while the "
                 "upper body moves as filmed. The tracker guesses each person's distance from the camera, and that "
                 "guess jumps when people lean on each other (a cuddle), which made seated people slide. Untick it "
                 "only if someone really scoots along the ground."))):
            self.var[k] = tk.BooleanVar(value=True)
            cb = ttk.Checkbutton(pf, text=text, variable=self.var[k])
            cb.pack(side="left", padx=(6 if col == 0 else 12, 0))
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

    def _build_tab_angle2(self, mid, pad):
        an = ttk.LabelFrame(mid, text="2. Camera angles (OStim)", padding=6)
        an.pack(side="left", fill="both", expand=True, padx=(0, 4))
        self.var["video_b"] = tk.StringVar()
        for n in (3, 4, 5):
            self.var[f"video_{n}"] = tk.StringVar()
        self.var["more_cameras"] = tk.BooleanVar(value=False)

        def cam_box(parent, n):
            """Video box + Browse for camera n (packed into parent)."""
            vr = ttk.Frame(parent)
            e = ttk.Entry(vr, textvariable=self._cam_var(n))
            e.pack(side="left", fill="x", expand=True)
            e.bind("<FocusOut>", lambda _e, n=n: self._cam_changed(n))
            ttk.Button(vr, text="Browse...", command=lambda n=n: self._browse_cam(n)).pack(side="left", padx=(4, 0))
            Tooltip(e, f"Camera {n}: the same scene from another camera angle, same length and timing (a second "
                       "phone, or a MiniMax re-angle of the first video). Everyone head to feet in frame, a still "
                       "camera. The trim below applies to every video." + (" Leave it empty if you don't need it."
                                                                            if n > 2 else ""))
            return vr

        ttk.Label(an, text="Camera 2 video:").grid(row=0, column=0, sticky="w", **pad)
        cam_box(an, 2).grid(row=0, column=1, sticky="ew")
        # cameras 3-5 share one row: pick the camera, then its video (keeps the window inside 1080p)
        mc = ttk.Checkbutton(an, text="More cameras:", variable=self.var["more_cameras"],
                             command=self._more_cams_toggle)
        mc.grid(row=1, column=0, sticky="w", **pad)
        Tooltip(mc, "Up to 5 cameras in all: add cameras 3, 4 and 5 for scenes two cameras can't cover (a group, or "
                    "someone hidden from both). Each camera's video is tracked too (more time; the same GPU memory). "
                    "Real cameras help most; every generated re-angle is another guess.")
        self.more_cams_f = ttk.Frame(an)
        self.more_cams_f.grid(row=1, column=1, sticky="ew")
        self.var["cam_edit"] = tk.StringVar(value="Camera 3")
        cb = ttk.Combobox(self.more_cams_f, textvariable=self.var["cam_edit"], state="readonly", width=9,
                          values=["Camera 3", "Camera 4", "Camera 5"])
        cb.pack(side="left", padx=(0, 4))
        Tooltip(cb, "Which extra camera's video the box beside it shows. Each camera keeps its own video.")
        self.cam_boxes = {n: cam_box(self.more_cams_f, n) for n in (3, 4, 5)}

        def show_box(_e=None):
            n = int(self.var["cam_edit"].get().split()[-1])
            for k, b in self.cam_boxes.items():
                if k == n:
                    b.pack(side="left", fill="x", expand=True)
                else:
                    b.pack_forget()
        cb.bind("<<ComboboxSelected>>", show_box)
        show_box()
        self.more_cams_f.grid_remove()
        for r, (lab, k) in enumerate((("Scene name:", "scene_name"), ("OStimNet intent:", "ostim_intent"),
                                      ("Scene description:", "ostim_description")), start=2):
            ttk.Label(an, text=lab).grid(row=r, column=0, sticky="w", **pad)
            ttk.Entry(an, textvariable=self.var[k], width=30).grid(row=r, column=1, sticky="ew", **pad)
        self._trim_row(an, 5, pad)
        pf = ttk.Frame(an)                                  # the couple options: their own row (were cut off)
        pf.grid(row=6, column=0, columnspan=2, sticky="w")
        for i, (k, text) in enumerate((("partner_spacing", "Keep bodies apart"),
                                       ("partner_hands", "Join hands that nearly meet"), ("seat_lock", "Seated stay put"))):
            ttk.Checkbutton(pf, text=text, variable=self.var[k]).pack(side="left", padx=(6 if i == 0 else 12, 0))
        sw = ttk.Frame(an)
        sw.grid(row=7, column=0, columnspan=2, sticky="w", **pad)
        ttk.Label(sw, text="Preview on the right: camera").pack(side="left")
        self.var["pv_side"] = tk.StringVar(value="A")
        self.cam_radios = {}
        for val, lab in (("A", "1 (mark M / F)"), ("2", "2"), ("3", "3"), ("4", "4"), ("5", "5")):
            rb = ttk.Radiobutton(sw, text=lab, value=val, variable=self.var["pv_side"],
                                 command=lambda: self._people_refresh())
            rb.pack(side="left", padx=4)
            if val in ("3", "4", "5"):
                self.cam_radios[val] = rb
                rb.configure(state="disabled")
        Tooltip(sw, "Camera 1 = the first video: mark each person M / F there. Cameras 2-5: choose who is who.")
        an.columnconfigure(1, weight=1)

    def _build_tab_studio(self, mid):
        import retarget as rt
        top = ttk.Frame(mid)
        top.pack(fill="x")
        self.studio_for = ttk.Label(top, text="", foreground=C["gold"])
        self.studio_for.pack(side="left")
        for k, text, tip in (("studio_mirror", "Mirror L / R", "Setting a left bone sets the right one to match "
                              "(mirrored), and the other way round: e.g. bring both knees together with one slider."),
                             ("studio_fingers", "Show fingers", "Also list the 30 finger bones."),
                             ("studio_moves", "Show moves (cm)", "Also list the move rows: raise, lower or shift a "
                              "knee, foot, elbow, hand, shoulder or head in cm (e.g. so knees don't sink into each "
                              "other with thicker bodies). The 3D preview's Arrows set them too."),
                             ("studio_sways", "Show sways", "Also list the sway rows: a bone swings back and forth "
                              "by that many degrees (a head turning a little while nuzzling, a nod, a foot tap). "
                              "'Sway timing': X = seconds for one back-and-forth (0 = 3 s), Y = offset in seconds. "
                              "The 3D preview's Sway rings set them too."),
                             ("studio_extra", "Show all bones", "Also list the bones the video doesn't move: skirt "
                              "chains, weapons and props, the eye, pauldrons, magic nodes, item chains, wings, belly. "
                              "In the 3D preview tick 'All bones' to see and click them (Select Chain: a whole "
                              "chain). Posing a wing, the belly or an item makes the animation drive 116 bones.")):
            self.var[k] = tk.BooleanVar(value=(k == "studio_mirror"))
            cb = ttk.Checkbutton(top, text=text, variable=self.var[k],
                                 command=self._studio_rows if k in ("studio_fingers", "studio_moves", "studio_sways",
                                                                     "studio_extra")
                                 else None)
            cb.pack(side="left", padx=(14, 0))
            Tooltip(cb, tip)
        # the buttons first in the packing order: a narrow window squeezes the tick boxes, never "3D preview..."
        # (request, 2026-12-06: "I almost thought we lost the preview button")
        ttk.Button(top, text="Reset all", command=self._studio_reset).pack(side="right", before=self.studio_for)
        pb = ttk.Button(top, text="3D preview...", command=self._open_preview3d, style="Accent.TButton")
        pb.pack(side="right", padx=(0, 8), before=self.studio_for)
        Tooltip(pb, "See the animation with these settings, live, before exporting: every Studio and Partners slider "
                    "updates it. Make the animation once first (the preview starts from that run).")
        adj = ttk.Frame(mid)
        adj.pack(fill="x", pady=(4, 0))
        ttk.Label(adj, text="Adjustment:").pack(side="left")
        self.studio_combo = ttk.Combobox(adj, state="readonly", width=24)
        self.studio_combo.pack(side="left", padx=4)
        self.studio_combo.bind("<<ComboboxSelected>>", lambda _e: self._studio_select(self.studio_combo.current() - 1))
        Tooltip(self.studio_combo, "Whole clip: applies all the time. A range applies only between From and To, "
                                   "easing in and out over Fade, on top of the whole-clip values.")
        ttk.Button(adj, text="+ Add range", command=self._studio_add_range).pack(side="left", padx=2)
        self.studio_rm = ttk.Button(adj, text="Remove", command=self._studio_remove_range)
        self.studio_rm.pack(side="left", padx=2)
        self.rng_vars = {k: tk.StringVar() for k in ("start", "end", "fade")}
        self.rng_widgets = [self.studio_rm]
        for k, lab in (("start", "From"), ("end", "To"), ("fade", "Fade")):
            ttk.Label(adj, text=lab).pack(side="left", padx=(8, 2))
            e = ttk.Entry(adj, textvariable=self.rng_vars[k], width=5)
            e.pack(side="left")
            self.rng_widgets.append(e)
            self.rng_vars[k].trace_add("write", lambda *_a: self._studio_range_edited())
        ttk.Label(adj, text="s").pack(side="left", padx=(2, 6))
        for k, text in (("start", "Set From"), ("end", "Set To")):
            b = ttk.Button(adj, text=text, command=lambda k=k: self._studio_from_preview(k))
            b.pack(side="left", padx=2)
            self.rng_widgets.append(b)
            Tooltip(b, "Take the 3D preview's current time (scrub its timeline to the moment first).")
        prow = ttk.Frame(mid)
        prow.pack(fill="x", pady=(2, 0))
        self.rng_partner_lbl = ttk.Label(prow, text="Partners in this range (cm):")
        self.rng_partner_lbl.pack(side="left")
        self.rng_partner = []
        for lab in ("sideways", "closer / further", "actor 2 up"):
            ttk.Label(prow, text=lab, style="Dim.TLabel").pack(side="left", padx=(10, 2))
            v = tk.DoubleVar(value=0.0)
            sc = tk.Scale(prow, from_=-50, to=50, resolution=1, orient="horizontal", variable=v, length=110,
                          showvalue=False, width=10, sliderlength=12, highlightthickness=0, bd=0, sliderrelief="flat",
                          troughcolor=C["field"], bg=C["accent_dark"], fg=C["text"], activebackground=C["accent"],
                          font=("Segoe UI", 8))
            sc.pack(side="left")
            box, _t = self._num_box(prow, v, -50, 50, 1, width=4, signed=True)
            box.pack(side="left", padx=(3, 0))
            v.trace_add("write", lambda *_a: self._studio_range_edited())
            self.rng_partner.append(v)
            self.rng_widgets.extend((sc, box))
        help_ = ttk.Label(mid, style="Dim.TLabel", wraplength=900, justify="left", text=(
            "Easiest: drag the rings in the 3D view (red X, green Y, blue Z). Arms and legs: X + swings forward, Y + "
            "toward the actor's left. Spine and neck: X + bends back, Y + tilts right. Whole body (turn): X + leans "
            "forward, Y + tilts left, Z + turns left. NPC COM moves the body, cm. Knees together: L Thigh Y - (mirrored)."))
        help_.pack(fill="x", pady=(2, 4))
        plant = ttk.Frame(mid)
        plant.pack(fill="x", pady=(0, 4))
        for text, redo, tip in (("Redo", True, "Redo what Undo took back (Ctrl+Y)."),
                                ("Undo", False, "Take back the last change: a drag, a slider, a range, a pose key, "
                                                "a cut (Ctrl+Z, here and in the 3D view).")):
            ub = ttk.Button(plant, text=text, width=6, command=lambda r=redo: self._undo_step(r))
            ub.pack(side="right", padx=(4, 0))
            Tooltip(ub, tip)
        ttk.Label(plant, text="Plant on the ground:").pack(side="left")
        self.plant_vars = {}
        for a in (0, 1):
            ttk.Label(plant, text=f"actor {a + 1}", style="Dim.TLabel").pack(side="left", padx=(12, 2))
            for side, lab in (("L", "left foot"), ("R", "right foot")):
                v = tk.BooleanVar(value=False)
                v.trace_add("write", lambda *_x: self._studio_plant_changed())
                self.plant_vars[(a, side)] = v
                cb = ttk.Checkbutton(plant, text=lab, variable=v)
                cb.pack(side="left", padx=2)
                Tooltip(cb, "Put this foot flat on the floor and keep it still where it stood (on average), for "
                            "the adjustment chosen above: the whole clip, or a range with its fades. The hip and "
                            "knee bend to reach it. For a leg the video only half shows (a far leg sticking out). "
                            "Not mirrored: plant one foot or both.")
        box = ttk.Frame(mid)
        box.pack(fill="both", expand=True)
        self.studio_cv = tk.Canvas(box, height=270, bg=C["bg"], highlightthickness=0)
        sb = ttk.Scrollbar(box, orient="vertical", command=self.studio_cv.yview)
        self.studio_grid = ttk.Frame(self.studio_cv)
        self.studio_grid.bind("<Configure>", lambda _e: self.studio_cv.configure(
            scrollregion=self.studio_cv.bbox("all")))
        self.studio_cv.create_window((0, 0), window=self.studio_grid, anchor="nw")
        self.studio_cv.configure(yscrollcommand=sb.set)
        self.studio_cv.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.studio_cv.bind("<Enter>", lambda _e: self.studio_cv.bind_all(
            "<MouseWheel>", lambda e: self.studio_cv.yview_scroll(int(-e.delta / 120), "units")))
        self.studio_cv.bind("<Leave>", lambda _e: self.studio_cv.unbind_all("<MouseWheel>"))
        for a in (0, 1):
            for b in (rt.STUDIO_BONES + rt.STUDIO_FINGERS + rt.STUDIO_MOVES + rt.STUDIO_EXTRA + rt.STUDIO_SWAYS
                      + [rt.SWAY_TIMING]):
                for k in range(3):
                    v = tk.DoubleVar(value=0.0)
                    v.trace_add("write", lambda *_x, a=a, b=b, k=k: self._studio_changed(a, b, k))
                    self.studio_vars[(a, b, k)] = v
        self._studio_rows()
        self._studio_refresh_combo()
        self._studio_select(-1)

    def _studio_rows(self):
        """(Re)build the grid: one row per bone, X / Y / Z sliders for actor 1 and actor 2."""
        import retarget as rt
        g = self.studio_grid
        for w in g.winfo_children():
            w.destroy()
        two = self._two_actors()
        for a, col in ((0, 1), (1, 7)):
            lab = ttk.Label(g, text=f"Actor {a + 1}" + ("" if two or a == 0 else "  (OStim only)"),
                            foreground=C["gold"] if (two or a == 0) else C["dim"])
            lab.grid(row=0, column=col, columnspan=6, pady=(0, 2))
            for k, ax in enumerate(STUDIO_AXES):
                ttk.Label(g, text=ax, style="Dim.TLabel").grid(row=1, column=col + 2 * k, columnspan=2)
        bones = (rt.STUDIO_BONES + (rt.STUDIO_FINGERS if self.var["studio_fingers"].get() else [])
                 + (rt.STUDIO_MOVES if self.var["studio_moves"].get() else [])
                 + (rt.STUDIO_EXTRA if self.var["studio_extra"].get() else [])
                 + ([rt.SWAY_TIMING] + [b for b in rt.STUDIO_SWAYS if self.var["studio_extra"].get()
                                        or b[:-len(rt.SWAY_SUFFIX)] not in rt.STUDIO_EXTRA]
                    if self.var["studio_sways"].get() else []))
        for var, tid in getattr(self, "_studio_traces", []):      # value labels of the old grid
            var.trace_remove("write", tid)
        self._studio_traces = []
        self._studio_row = {}            # bone -> (name label, {actor: [X, Y, Z boxes]}) for the 3D preview's picks
        self._studio_picked = None
        for r, b in enumerate(bones, start=2):
            moving = b == rt.STUDIO_POSITION or b in rt.STUDIO_MOVES
            nm = ttk.Label(g, text=("Sway timing (X every s, Y offset s)" if b == rt.SWAY_TIMING else
                                    b + ("  (cm)" if moving else "")), width=30)
            nm.grid(row=r, column=0, sticky="w", padx=(0, 6))
            self._studio_row[b] = (nm, {0: [], 1: []})
            lim = studio_limit(b)
            if getattr(self, "_studio_key_mode", False) and lim == STUDIO_ROT:
                lim = KEY_ROT                              # editing a pose key: bones turn up to 180 deg
            for a, col in ((0, 1), (1, 7)):
                on = two or a == 0
                for k in range(3):
                    v = self.studio_vars[(a, b, k)]
                    sc = tk.Scale(g, from_=-lim, to=lim, resolution=1, orient="horizontal", variable=v, length=82,
                                  showvalue=False, width=10, sliderlength=12, highlightthickness=0, bd=0,
                                  sliderrelief="flat", troughcolor=C["field"],
                                  bg=C["accent_dark"] if on else C["border"], activebackground=C["accent"],
                                  state="normal" if on else "disabled")
                    sc.grid(row=r, column=col + 2 * k, padx=(4, 0), pady=1)
                    val, tid = self._num_box(g, v, -lim, lim, 1, width=4, signed=True, enabled=on)
                    val.grid(row=r, column=col + 2 * k + 1, sticky="w", padx=(2, 0))
                    self._studio_traces.append((v, tid))
                    self._studio_row[b][1][a].append(val)
        self.studio_cv.yview_moveto(0)

    def _studio_pick(self, ai, bone):
        """A bone was clicked in the 3D preview (request, 2026-12-04): open the Studio at its row, highlight it and put
        the cursor in that actor's X box. Bones without a row of their own go to the nearest listed parent (twist
        bones -> upper arm / forearm); fingers open 'Show fingers'. ai: the preview's actor (an OStim scene's actor
        number - 1; for Animation / OAR files every body is Studio actor 1)."""
        import retarget as rt
        data = self.p3d.data if self.p3d is not None else {}
        actor = ai if data.get("kind") == "scene" else 0
        names, parents = data.get("names") or [], data.get("parents") or []
        listed = set(rt.STUDIO_BONES) | set(rt.STUDIO_FINGERS)
        if self.p3d is not None and getattr(self.p3d, "all_bones", None) is not None and self.p3d.all_bones.get():
            listed |= set(rt.STUDIO_EXTRA)
        b = bone
        i = names.index(bone) if bone in names else -1
        while b not in listed and i >= 0:
            i = int(parents[i]) if i < len(parents) else -1
            b = names[i] if i >= 0 else None
        if self.p3d is not None and getattr(self.p3d, "sway", None) is not None and self.p3d.sway.get() and b:
            b = (b if b != rt.STUDIO_POSITION else rt.STUDIO_TURN) + rt.SWAY_SUFFIX
            if b not in rt.STUDIO_SWAYS:
                self.step_lbl.config(text=f"3D preview: {bone} has no sway row (fingers don't sway).")
                return
            if not self.var["studio_sways"].get():
                self.var["studio_sways"].set(True)
                self._studio_rows()
        if self.p3d is not None and self.p3d.arrows.get():
            b = self.p3d.move_row(bone) or rt.STUDIO_POSITION       # Arrows: the row they move
            if b in rt.STUDIO_MOVES and not self.var["studio_moves"].get():
                self.var["studio_moves"].set(True)
                self._studio_rows()
        if b is None:
            self.step_lbl.config(text=f"3D preview: {bone} has no Studio row.")
            return
        if actor > 1:
            self.step_lbl.config(text=f"3D preview: actor {actor + 1}'s {b}. The Studio covers actors 1 and 2; "
                                      "move actor 3 or 4 with the Partners (OStim) tab.")
            return
        if b in rt.STUDIO_FINGERS and not self.var["studio_fingers"].get():
            self.var["studio_fingers"].set(True)
            self._studio_rows()
        base = b[:-len(rt.SWAY_SUFFIX)] if b.endswith(rt.SWAY_SUFFIX) else b
        if base in rt.STUDIO_EXTRA and not self.var["studio_extra"].get():
            self.var["studio_extra"].set(True)
            self._studio_rows()
        keys = [m[0] for m in MODES]
        if self._mode() != "studio":
            self.tabs.select(keys.index("studio"))
            self.root.update()       # let the tab change (it rebuilds the Studio rows) finish before highlighting
        if self._studio_picked and self._studio_picked in self._studio_row:
            self._studio_row[self._studio_picked][0].configure(style="TLabel")
        lab, boxes = self._studio_row[b]
        lab.configure(style="Pick.TLabel")
        self._studio_picked = b
        self.root.update_idletasks()
        h = max(1, self.studio_grid.winfo_height())
        self.studio_cv.yview_moveto(max(0.0, (lab.winfo_y() - 60) / h))
        box = boxes[actor][0] if boxes[actor] else None
        if box is not None and str(box.cget("state")) != "disabled":
            box.focus_force()
            box.select_range(0, "end")
        two = self._two_actors()
        note = "" if (two or actor == 0) else " (actor 2 is for OStim scenes only)"
        self.step_lbl.config(text=f"3D preview: {b}, actor {actor + 1}{note}"
                                  + (f" (you clicked {bone})" if b != bone else "") + ". Type a value or drag.")

    def _studio_changed(self, a, b, k):
        """Mirror L/R: a left bone's change is copied to the right one (Y and Z flip sign), and back."""
        self._studio_store()
        self._preview_dirty()
        if self._mirroring or not self.var.get("studio_mirror") or not self.var["studio_mirror"].get():
            return
        import retarget as rt
        other = rt.studio_mirror(b)
        if not other or (a, other, k) not in self.studio_vars:
            return
        if getattr(self, "_gz_live", False) and (a, other, k) in (getattr(self, "_gz_base", None) or {}):
            return                     # both sides are selected in the 3D view: each gets the drag itself
        v = self.studio_vars[(a, b, k)].get()
        self._mirroring = True
        try:
            if b in rt.STUDIO_MOVES:                 # a move: X (sideways) flips, Y and Z stay
                self.studio_vars[(a, other, k)].set(-v if k == 0 else v)
            else:                                    # a turn: X stays, Y and Z flip
                self.studio_vars[(a, other, k)].set(v if k == 0 else -v)
        finally:
            self._mirroring = False

    def _open_preview3d(self):
        """The 3D preview window for the current job (needs a finished Make run: <work>/preview.npz)."""
        import preview3d
        import retarget as rt
        j = self._form_to_job()
        if self.p3d is not None and self.p3d.alive():
            out = j.get("output")
            want = ((j.get("skeleton") or {}).get("profile", "human") if out in ("animation", "oar", "edit")
                    else "human", "scene" if out == "ostim" else "bodies")
            same_src = getattr(self, "_p3d_src", None) == (out, j.get("source_anim") if out == "edit" else j.get("video"),
                                                           tuple(j.get("bodies") or []),
                                                           json.dumps(j.get("edit_actors") or []))
            if (self.p3d.data.get("profile", "human"), self.p3d.data.get("kind")) == want and same_src:
                self.p3d.top.lift()
                return
            self.p3d.top.destroy()           # it shows another skeleton / kind: check and reopen below
            self.p3d = None
        self._p3d_src = (j.get("output"), j.get("source_anim") if j.get("output") == "edit" else j.get("video"),
                         tuple(j.get("bodies") or []), json.dumps(j.get("edit_actors") or []))
        if j.get("output") == "edit" and self.edit_actors:
            try:
                data, rest, note = self._actors_view_data()
                self.p3d = preview3d.PreviewWindow(self.root, data, rest, j,
                                                   title=f"{APP_NAME}: edit {len(self.edit_actors)} character(s)",
                                                   on_pick=self._studio_pick, on_rotate=self._studio_rotate,
                                                   on_adjust=self._p3d_adjust, length_vars=self._length_vars(),
                                                   chain_poses=self._chain_view_poses)
                if note:
                    self.p3d.status.config(text=note)
                self._studio_refresh_combo()
            except Exception as e:  # noqa: BLE001
                messagebox.showerror("AR27", f"The 3D view could not open: {e}")
            return
        if j.get("output") == "edit":
            try:
                import animfile
                import skeletons
                a, skel = self._edit_anim()
                sexes = ["beast"] if skeletons.is_beast(j) else (j.get("bodies") or ["male"])
                data = animfile.preview_data(a, sexes, skel, skeletons.profile(j))
                data["uncut"] = True                     # the file as it is: the view applies Cut / Hold live
                self.p3d = preview3d.PreviewWindow(self.root, data,
                                                   rt.load_skeleton_rest(skel, full=len(data["names"]) > rt.N_TRACKS),
                                                   j,
                                                   title=f"{APP_NAME}: edit {os.path.basename(j['source_anim'])}",
                                                   on_pick=self._studio_pick, on_rotate=self._studio_rotate,
                                                   on_adjust=self._p3d_adjust, length_vars=self._length_vars(),
                                                   chain_poses=self._chain_view_poses)
                self._studio_refresh_combo()
            except Exception as e:  # noqa: BLE001
                messagebox.showerror("AR27", f"The 3D view could not open: {e}")
            return
        if not j.get("video") or not j.get("output_dir"):
            messagebox.showinfo("vid2hkx", "Choose a video and an output folder, and make the animation once first.")
            return
        path = os.path.join(pipeline.job_paths(j)[3], "preview.npz")
        if not os.path.exists(path):
            title = next(m[1] for m in MODES if m[0] == self._job_mode())
            messagebox.showinfo("vid2hkx", f"Make it once first (the {title} tab's Make button). The preview starts "
                                           "from that run, then shows your Studio and Partners changes live.")
            return
        try:
            data = preview3d.load_preview(path)
            # the preview shows the last Make of this video: if the skeleton (human / werewolf / vampire lord /
            # custom) or the kind of output changed since, make it again first (request, 2026-12-04: "There is no
            # preview for the werewolf?" - Werewolf was picked, but the last Make was the human version)
            import skeletons
            sk = j.get("skeleton") or {}
            out = j.get("output")
            want_profile = sk.get("profile", "human") if out in ("animation", "oar", "edit") else "human"
            want_kind = "scene" if out == "ostim" else "bodies"
            if data.get("profile", "human") != want_profile or data.get("kind") != want_kind:
                lab = lambda p: skeletons.PROFILES.get(p, {}).get("label", p)
                was = ("an OStim scene" if data.get("kind") == "scene" else f"for the {lab(data.get('profile', 'human'))}"
                       " skeleton")
                now = ("an OStim scene" if want_kind == "scene" else f"the {lab(want_profile)} skeleton")
                if messagebox.askyesno("vid2hkx", f"The last Make of this video was {was}, but {now} is picked now."
                                                  "\n\nMake it again now and then open the 3D preview? It takes "
                                                  "seconds: the tracking is reused.\n\n(No = show the last Make "
                                                  "as it is.)"):
                    self._p3d_after_make = True
                    self._start(ask_level=False)
                    return
            rest = rt.load_skeleton_rest(data.get("skeleton") or pipeline.load_config()["skeleton_xml"],
                                         full=len(data["names"]) > rt.N_TRACKS)
            self.p3d = preview3d.PreviewWindow(self.root, data, rest, j,
                                               title=f"{APP_NAME}: 3D preview",
                                               on_pick=self._studio_pick, on_rotate=self._studio_rotate,
                                               on_adjust=self._p3d_adjust, length_vars=self._length_vars(),
                                               chain_poses=self._chain_view_poses)
            self._studio_refresh_combo()
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("vid2hkx", f"The 3D preview could not open: {e}")

    # Undo / Redo (request, 2026-12-05: "I drug the wrong bone by accident... an animator would be pissed"). Every
    # change to the Studio (whole clip, ranges, pose keys, sways, plants) and to Cut / Hold is one step; a drag in
    # the 3D view or a slider pull is one step however many values it passes. Ctrl+Z / Ctrl+Y, here and in the 3D view.
    UNDO_MAX = 200

    def _undo_state(self):
        import copy
        self._studio_store()
        return {"whole": copy.deepcopy(self.studio_whole), "ranges": copy.deepcopy(self.studio_ranges),
                "len": {k: v.get() for k, v in self._length_vars().items()}, "sel": self.studio_sel}

    @staticmethod
    def _undo_data(st):
        return None if st is None else {k: v for k, v in st.items() if k != "sel"}

    def _undo_reset(self):
        """A job was loaded / a new project: the history starts here."""
        if getattr(self, "_undo_after", None):
            self.root.after_cancel(self._undo_after)
        self._undo_after = None
        self._undo, self._redo = [], []
        self._undo_snap = self._undo_state() if hasattr(self, "studio_combo") else None

    def _undo_touch(self):
        """Something changed: record it once things are quiet (a drag or a slider pull becomes one step)."""
        if getattr(self, "_undoing", False) or self._studio_loading or not hasattr(self, "studio_combo"):
            return
        if getattr(self, "_undo_after", None):
            self.root.after_cancel(self._undo_after)
        self._undo_after = self.root.after(400, self._undo_capture)

    def _undo_capture(self):
        self._undo_after = None
        if getattr(self, "_gz_live", False):              # a 3D drag still going: wait for the mouse release
            self._undo_after = self.root.after(200, self._undo_capture)
            return
        st = self._undo_state()
        snap = getattr(self, "_undo_snap", None)
        if snap is None:
            self._undo_snap = st
            return
        if self._undo_data(st) != self._undo_data(snap):
            self._undo.append(snap)
            del self._undo[:-self.UNDO_MAX]
            self._redo = []
        self._undo_snap = st

    def _undo_apply(self, st):
        import copy
        self._undoing = True
        try:
            self.studio_whole = copy.deepcopy(st["whole"])
            self.studio_ranges = copy.deepcopy(st["ranges"])
            for k, v in st["len"].items():
                if k in self.var and self.var[k].get() != v:
                    self.var[k].set(v)
            self._studio_loading = True                   # _studio_select must not store the grid over it
            self._studio_select(st["sel"] if st["sel"] < len(self.studio_ranges) else -1)
        finally:
            self._studio_loading = False
            self._undoing = False
        self._undo_snap = self._undo_state()
        self._preview_dirty()

    def _undo_step(self, redo=False):
        """Ctrl+Z (redo=False) / Ctrl+Y (redo=True). Returns the message shown."""
        if not hasattr(self, "studio_combo"):
            return None
        if getattr(self, "_gz_live", False):
            return None                                   # not in the middle of a drag
        if getattr(self, "_undo_after", None):            # a change not recorded yet: record it first
            self.root.after_cancel(self._undo_after)
            self._undo_capture()
        if getattr(self, "_undo_snap", None) is None:
            self._undo_snap = self._undo_state()
        src, dst = (self._redo, self._undo) if redo else (self._undo, self._redo)
        if not src:
            msg = "Nothing to redo." if redo else "Nothing to undo."
        else:
            dst.append(self._undo_snap)
            self._undo_apply(src.pop())
            msg = (f"{'Redo' if redo else 'Undo'}: {len(self._undo)} step(s) left to undo, "
                   f"{len(self._redo)} to redo (Ctrl+Z / Ctrl+Y).")
        self.step_lbl.config(text=msg)
        if getattr(self, "p3d", None) is not None and self.p3d.alive():
            self.p3d.status.config(text=msg)
        return msg

    def _undo_key(self, event, redo):
        w = event.widget
        try:
            if isinstance(w, tk.Text) or str(w.winfo_class()) == "Text":
                return None                               # a text box keeps its own Ctrl+Z
        except Exception:  # noqa: BLE001
            pass
        self._undo_step(redo)
        return "break"

    def _preview_dirty(self):
        """A setting changed: refresh the 3D preview shortly (several slider steps become one refresh)."""
        self._undo_touch()                                # every edit passes here: it is also an undo step
        if getattr(self, "p3d", None) is None or not self.p3d.alive():
            return
        if self._p3d_after:
            self.root.after_cancel(self._p3d_after)

        def go():
            self._p3d_after = None
            if self.p3d is not None and self.p3d.alive():
                try:
                    self.p3d.refresh(self._form_to_job())
                except Exception as e:  # noqa: BLE001
                    self.step_lbl.config(text=f"3D preview: {e}")
        self._p3d_after = self.root.after(150, go)

    def _studio_reset(self):
        """Reset all: every slider of the adjustment being edited back to 0."""
        self._mirroring = True
        try:
            for v in self.studio_vars.values():
                v.set(0.0)
            for v in getattr(self, "plant_vars", {}).values():
                v.set(False)
            if self.studio_sel >= 0:
                for v in self.rng_partner:
                    v.set(0.0)
        finally:
            self._mirroring = False

    def _studio_read_vars(self):
        acts = [{}, {}]
        for (a, b, k), v in self.studio_vars.items():
            if v.get():
                acts[a].setdefault(b, [0.0, 0.0, 0.0])[k] = round(float(v.get()), 1)
        for a in (0, 1):
            sides = [sd for sd in ("L", "R") if self.plant_vars[(a, sd)].get()] if hasattr(self, "plant_vars") else []
            if sides:
                acts[a]["plant"] = sides
        return acts

    def _studio_plant_changed(self):
        if self._mirroring or self._studio_loading:
            return
        self._studio_store()
        self._preview_dirty()

    def _studio_write_vars(self, acts):
        self._mirroring = True
        try:
            for (a, b, k), v in self.studio_vars.items():
                val = ((acts[a] if a < len(acts) else {}) or {}).get(b)
                v.set(float(val[k] or 0.0) if val else 0.0)
            for (a, sd), v in getattr(self, "plant_vars", {}).items():
                v.set(sd in (((acts[a] if a < len(acts) else {}) or {}).get("plant") or []))
        finally:
            self._mirroring = False
        import retarget as rt
        if ("studio_moves" in self.var and not self.var["studio_moves"].get() and hasattr(self, "studio_grid")
                and any(self.studio_vars[(a, b, k)].get() for a in (0, 1) for b in rt.STUDIO_MOVES for k in range(3))):
            self.var["studio_moves"].set(True)           # values in move rows: show them
            self._studio_rows()
        if ("studio_sways" in self.var and not self.var["studio_sways"].get() and hasattr(self, "studio_grid")
                and any(self.studio_vars[(a, b, k)].get() for a in (0, 1) for b in rt.STUDIO_SWAYS for k in range(3))):
            self.var["studio_sways"].set(True)           # values in sway rows: show them
            self._studio_rows()
        ex = set(rt.STUDIO_EXTRA)
        if ("studio_extra" in self.var and not self.var["studio_extra"].get() and hasattr(self, "studio_grid")
                and any(v.get() for (a, b, k), v in self.studio_vars.items()
                        if (b[:-len(rt.SWAY_SUFFIX)] if b.endswith(rt.SWAY_SUFFIX) else b) in ex)):
            self.var["studio_extra"].set(True)           # values in extra bones' rows: show them
            self._studio_rows()

    def _studio_store(self):
        """Keep the grid's values in the adjustment being edited."""
        if self._studio_loading or not hasattr(self, "studio_combo"):
            return
        acts = self._studio_read_vars()
        if self.studio_sel < 0:
            self.studio_whole = acts
            return
        r = self.studio_ranges[self.studio_sel]
        r["actors"] = acts
        for k in ("start", "end", "fade"):
            try:
                r[k] = round(float(self.rng_vars[k].get()), 2)
            except ValueError:
                pass
        r["partner"] = [round(float(v.get()), 1) for v in self.rng_partner]

    def _studio_select(self, idx):
        """Edit the whole clip (-1) or a range."""
        self._studio_store()
        self.studio_sel = idx if 0 <= idx < len(self.studio_ranges) else -1
        key_mode = self.studio_sel >= 0 and self.studio_ranges[self.studio_sel].get("key") is not None
        if key_mode != getattr(self, "_studio_key_mode", False):
            self._studio_key_mode = key_mode               # the sliders' range (45 / 180 deg) before the values
            if hasattr(self, "studio_grid"):
                self._studio_loading, self._mirroring = True, True
                try:                                       # zero first: a narrower slider would clip the old values
                    for v in self.studio_vars.values():
                        v.set(0.0)
                    self._studio_rows()
                finally:
                    self._studio_loading, self._mirroring = False, False
        self._studio_loading = True
        try:
            if self.studio_sel < 0:
                self._studio_write_vars(self.studio_whole)
                for k in self.rng_vars:
                    self.rng_vars[k].set("")
                for v in self.rng_partner:
                    v.set(0.0)
            else:
                r = self.studio_ranges[self.studio_sel]
                self._studio_write_vars(r.get("actors") or [{}, {}])
                for k in self.rng_vars:
                    self.rng_vars[k].set(f"{float(r.get(k, 0)):.2f}")
                for v, x in zip(self.rng_partner, r.get("partner") or [0, 0, 0]):
                    v.set(float(x or 0))
        finally:
            self._studio_loading = False
        rng = self.studio_sel >= 0
        for w in self.rng_widgets:
            w.configure(state="normal" if rng else "disabled")
        self.rng_partner_lbl.configure(text="Partners in this range (cm):" if rng else
                                       "Partners (whole clip): use the Partners (OStim) tab.")
        self._studio_refresh_combo()
        self._preview_dirty()

    def _studio_refresh_combo(self):
        vals = ["Whole clip"] + [(f"Key {i + 1}: moves {r.get('start', 0):.1f}-{r['key']:.1f} s" if r.get("key")
                                  is not None else f"Range {i + 1}: {r.get('start', 0):.1f}-{r.get('end', 0):.1f} s")
                                 for i, r in enumerate(self.studio_ranges)]
        self.studio_combo.configure(values=vals)
        self.studio_combo.current(self.studio_sel + 1)
        if getattr(self, "p3d", None) is not None and self.p3d.alive():       # the 3D view's "Edits apply to"
            self.p3d.show_adjust(vals, self.studio_sel,
                                 self.studio_ranges[self.studio_sel] if self.studio_sel >= 0 else None)

    # Chaining (request, 2026-12-05: "chain animations ... line up the second clip with those coordinates exact")
    def _chain_pick(self, which):
        """From... / Into... / Clear: the animation(s) this one continues or leads into. Returns the message."""
        if which == "clear":
            self.var["chain_from"].set("")
            self.var["chain_into"].set("")
            msg = "Chain cleared: this animation stands on its own again."
        else:
            import animfile
            scene = self._job_mode() == "ostim" or (self._job_mode() == "edit" and len(self.edit_actors) > 1)
            title = ("The animation that plays BEFORE this one" if which == "from" else
                     "The animation that plays AFTER this one") + (" (one file per actor)" if scene else "")
            parent = self.p3d.top if getattr(self, "p3d", None) is not None and self.p3d.alive() else self.root
            ps = filedialog.askopenfilenames(parent=parent, title=title, filetypes=animfile.TYPES)
            if not ps:
                return None
            ps = sorted(ps, key=lambda p: os.path.basename(p).lower())     # an OStim scene's _A0, _A1 ... in order
            self.var["chain_" + which].set("|".join(ps))
            names = ", ".join(os.path.basename(p) for p in ps)
            msg = (f"Starts exactly where {names} ends" if which == "from" else
                   f"Ends exactly where {names} starts") + " (see it in the 3D view; Make to save it)."
        self.step_lbl.config(text=msg)
        if getattr(self, "p3d", None) is not None and self.p3d.alive():
            self.p3d.status.config(text=msg)
        return msg

    def _chain_note(self, *_a):
        nm = lambda k: ", ".join(os.path.basename(p) for p in self.var[k].get().split("|") if p)
        a, b = nm("chain_from"), nm("chain_into")
        txt = " | ".join(x for x in ((f"after {a}" if a else ""), (f"before {b}" if b else "")) if x)
        for w in getattr(self, "_chain_notes", []):
            if w.winfo_exists():
                w.config(text=txt)

    def _chain_view_poses(self, job):
        """For the 3D view: (last poses of the clips before, first poses of the clips after), read once per file."""
        import adjust
        import animfile
        cfg = pipeline.load_config()
        skel = (self.p3d.data.get("skeleton") if getattr(self, "p3d", None) is not None else None) or cfg["skeleton_xml"]
        work = os.path.join(APP_DIR, "cache", "chain")
        out = []
        for which, last in (("from", True), ("into", False)):
            ps = []
            for p in adjust.chain_files(job, which):
                if not os.path.exists(p):
                    raise ValueError(f"{os.path.basename(p)} isn't there any more (pick it again, or Clear)")
                ps.append(animfile.pose_of(p, skel, cfg["hkxc"], work, last=last))
            out.append(ps)
        return out

    def _length_vars(self):
        return {k: self.var[k] for k in ("cut_start", "cut_end", "hold_start", "hold_end", "hold_breathe", "back_to_start",
                                         "chain_from", "chain_into", "chain_blend")}   # the 3D view's rows; undo

    def _p3d_adjust(self, action, val):
        """The 3D view's "Edits apply to" (request, 2026-12-05): the same adjustments as the Studio's Adjustment row."""
        if action == "select":
            self._studio_select(val)
        elif action == "new":
            dur = self.p3d.duration() if getattr(self, "p3d", None) is not None and self.p3d.alive() else val + 2.0
            start = val if dur - val >= 0.5 else max(0.0, dur - 2.0)
            self._studio_store()                          # the grid's values stay with the current adjustment
            self.studio_ranges.append({"start": round(start, 2), "end": round(dur, 2), "fade": 0.3,
                                       "actors": [{}, {}], "partner": [0.0, 0.0, 0.0]})
            self._studio_select(len(self.studio_ranges) - 1)
        elif action == "set" and self.studio_sel >= 0:
            k, t = val
            self.rng_vars[k].set(f"{t:.2f}")
        elif action == "key":                             # 3D view: + Pose key here (val = now)
            return self._pose_key(val)
        elif action == "ease_default":                    # 3D view: where "Ease in from..." suggests the move starts
            return self._ease_default(val)
        elif action == "ease":                            # 3D view: Ease in from... (val = (now, start))
            return self._ease_in(*val)
        elif action == "natural" and self.studio_sel >= 0:
            self.studio_ranges[self.studio_sel]["natural"] = round(min(1.0, max(0.0, float(val))), 2)
            self._studio_refresh_combo()
            self._preview_dirty()
        elif action == "remove":
            self._studio_remove_range()
        elif action in ("chain_from", "chain_into", "chain_clear"):    # 3D view: Chain row
            return self._chain_pick(action[6:])
        elif action in ("undo", "redo"):                  # 3D view: Undo / Redo buttons
            return self._undo_step(action == "redo")
        elif action == "get_sway":                        # 3D view: the sway timing of a (preview) actor
            import retarget as rt
            a = val if (self.p3d is not None and self.p3d.data.get("kind") == "scene") else 0
            if a > 1:
                return None
            return (float(self.studio_vars[(a, rt.SWAY_TIMING, 0)].get()) or rt.SWAY_PERIOD,
                    float(self.studio_vars[(a, rt.SWAY_TIMING, 1)].get()))
        elif action == "sway_timing":                     # 3D view: set it for the selected people
            import retarget as rt
            actors, every, off = val
            scene = self.p3d is not None and self.p3d.data.get("kind") == "scene"
            for a in sorted({ai if scene else 0 for ai in actors}):
                if a > 1:
                    continue
                if not self.var["studio_on"].get():
                    self.var["studio_on"].set(True)
                self.studio_vars[(a, rt.SWAY_TIMING, 0)].set(0.0 if abs(every - rt.SWAY_PERIOD) < 1e-6 else
                                                             round(max(0.2, min(20.0, every)), 1))
                self.studio_vars[(a, rt.SWAY_TIMING, 1)].set(round(max(-20.0, min(20.0, off)), 1))
            if not self.var["studio_sways"].get():
                self.var["studio_sways"].set(True)
                self._studio_rows()
        elif action in ("cut", "uncut"):                  # 3D view: Cut before / after here, Uncut
            import adjust
            live = getattr(self, "p3d", None) is not None and self.p3d.alive() and self.p3d.data.get("uncut")
            if action == "uncut":
                self.var["cut_start"].set("")
                self.var["cut_end"].set("")
                msg = "Uncut: the whole clip again."
            else:
                k, t = val
                # the view shows the current Cut / Hold live (an older view: the last Make's, = the form's then)
                s = round(adjust.src_time(self._form_to_job(), t), 2)
                self.var["cut_start" if k == "start" else "cut_end"].set(f"{s:g}")
                if k == "start" and 0 < float(self.var["cut_end"].get() or 0) <= s:
                    self.var["cut_end"].set("")
                msg = f"Cut {k} set to {s:g} s of the whole clip."
            if not live:
                msg += " Press " + ("Save edited animation" if self._job_mode() == "edit" else "Make again") + \
                       " to see it (seconds; the tracking is reused)."
            if getattr(self, "p3d", None) is not None and self.p3d.alive():
                self.p3d.status.config(text=msg)

    # Pose keys (request, 2026-12-05): a Studio range with "key": the move from its start to the key, then held
    def _ease_default(self, now):
        """The suggested start of a move ending at `now`: the last key before it, else 1 s earlier."""
        prev = [float(r["key"]) for i, r in enumerate(self.studio_ranges)
                if r.get("key") is not None and i != self.studio_sel and float(r["key"]) < now - 0.05]
        return round(max(prev) if prev else max(0.0, now - 1.0), 2)

    def _pose_key(self, now, start=None):
        """+ Pose key here: a new key at `now` (the move from the last key, or 1 s earlier), selected for posing."""
        dur = self.p3d.duration() if getattr(self, "p3d", None) is not None and self.p3d.alive() else now + 1.0
        self._studio_store()
        start = self._ease_default(now) if start is None else start
        self.studio_ranges.append({"start": round(min(start, now), 2), "key": round(now, 2), "end": round(dur, 2),
                                   "fade": 0.3, "natural": 0.5, "actors": [{}, {}], "partner": [0.0, 0.0, 0.0]})
        if not self.var["studio_on"].get():
            self.var["studio_on"].set(True)
        self._studio_select(len(self.studio_ranges) - 1)
        msg = (f"Pose key {len(self.studio_ranges)} at {now:.1f} s (moving from {start:.1f} s): now pose the bones "
               "with the rings and arrows. 'Ease in from...' changes when the move starts.")
        if getattr(self, "p3d", None) is not None and self.p3d.alive():
            self.p3d.status.config(text=msg)
        return msg

    def _ease_in(self, now, start):
        """Ease in from...: the pose being edited is reached at `now`, moving from `start`. On the whole clip, the
        whole-clip pose becomes a new key (the requested order: pose first, then say where the move begins)."""
        start = round(max(0.0, min(float(start), now)), 2)
        dur = self.p3d.duration() if getattr(self, "p3d", None) is not None and self.p3d.alive() else now + 1.0
        self._studio_store()
        if self.studio_sel < 0:
            acts = [dict(a) for a in (self.studio_whole or [{}, {}])]
            if not any(acts):
                return self._pose_key(now, start)
            if not messagebox.askyesno("AR27", f"Turn the pose you set for the whole clip into a move: from "
                                               f"{start:.1f} s to {now:.1f} s, then held?"):
                return None
            self.studio_whole = [{}, {}]
            self.studio_ranges.append({"start": start, "key": round(now, 2), "end": round(dur, 2), "fade": 0.3,
                                       "natural": 0.5, "actors": acts, "partner": [0.0, 0.0, 0.0]})
            self.studio_sel = len(self.studio_ranges) - 1      # the sliders' values now belong to the new key
            self._studio_select(self.studio_sel)
        else:
            r = self.studio_ranges[self.studio_sel]
            r["key"] = round(now, 2)
            r.setdefault("natural", 0.5)
            self.rng_vars["start"].set(f"{start:.2f}")         # through the From / To boxes (they are stored)
            if float(r.get("end", 0)) <= now:
                self.rng_vars["end"].set(f"{dur:.2f}")
            self._studio_store()
            self._studio_refresh_combo()
            self._preview_dirty()
        msg = f"Moves from {start:.1f} s to the pose at {now:.1f} s, then holds it."
        if getattr(self, "p3d", None) is not None and self.p3d.alive():
            self.p3d.status.config(text=msg)
        return msg

    def _studio_preview_time(self):
        if getattr(self, "p3d", None) is not None and self.p3d.alive():
            return self.p3d.frame / self.p3d.data["fps"]
        return None

    def _studio_add_range(self):
        t = self._studio_preview_time() or 0.0
        self._studio_store()                              # the grid's values stay with the current adjustment
        self.studio_ranges.append({"start": round(t, 2), "end": round(t + 2.0, 2), "fade": 0.3,
                                   "actors": [{}, {}], "partner": [0.0, 0.0, 0.0]})
        self._studio_select(len(self.studio_ranges) - 1)

    def _studio_remove_range(self):
        if self.studio_sel < 0:
            return
        del self.studio_ranges[self.studio_sel]
        self.studio_sel = -1
        self._studio_loading = True
        try:
            self._studio_write_vars(self.studio_whole)
        finally:
            self._studio_loading = False
        self._studio_select(-1)

    def _studio_from_preview(self, k):
        t = self._studio_preview_time()
        if t is None:
            messagebox.showinfo("vid2hkx", "Open the 3D preview and scrub its timeline to the moment first.")
            return
        self.rng_vars[k].set(f"{t:.2f}")

    def _studio_range_edited(self):
        if self._studio_loading or self.studio_sel < 0:
            return
        self._studio_store()
        self._studio_refresh_combo()
        self._preview_dirty()

    def _studio_job(self):
        """The job's 'studio' entry: only the non-zero sliders, the whole clip and every range."""
        self._studio_store()
        import copy
        return {"on": bool(self.var["studio_on"].get()), "mirror": bool(self.var["studio_mirror"].get()),
                "actors": copy.deepcopy(self.studio_whole), "ranges": copy.deepcopy(self.studio_ranges)}

    # the camera shown in the preview (camera 2 while it shows the first video)
    people_b = property(lambda self: self.cams[self._cur_cam()]["people"],
                        lambda self, v: self.cams[self._cur_cam()].__setitem__("people", v))
    person_ignore_b = property(lambda self: self.cams[self._cur_cam()]["ignore"],
                               lambda self, v: self.cams[self._cur_cam()].__setitem__("ignore", v))
    match_b = property(lambda self: self.cams[self._cur_cam()]["match"],
                       lambda self, v: self.cams[self._cur_cam()].__setitem__("match", v))

    def _cam_var(self, n):
        return self.var["video_b"] if n == 2 else self.var[f"video_{n}"]

    def _cam_video(self, n):
        return self._cam_var(n).get().strip().strip('"')

    def _browse_cam(self, n):
        p = filedialog.askopenfilename(title=f"Choose camera {n}'s video (the same scene from another angle)",
                                       filetypes=VIDEO_TYPES)
        if p:
            self._cam_var(n).set(p)
            self._cam_changed(n)

    def _cam_changed(self, n):
        p = self._cam_video(n)
        c = self.cams[n]
        if p != c["pv"]:
            if c["pv"] is not None:
                c["match"], c["ignore"] = {}, set()      # a different video for this camera: match again
            c["pv"] = p
            self._people_refresh()

    def _browse_video_b(self):
        self._browse_cam(2)

    def _video_b_changed(self):
        self._cam_changed(2)

    def _more_cams_toggle(self):
        on = bool(self.var["more_cameras"].get())
        if on:
            self.more_cams_f.grid()
        else:
            self.more_cams_f.grid_remove()
            if self.var["pv_side"].get() in ("3", "4", "5"):
                self.var["pv_side"].set("A")
        for n, rb in self.cam_radios.items():
            rb.configure(state="normal" if on else "disabled")
        self._people_refresh()

    def _angle2(self):
        return self._job_mode() == "angle2"

    def _side_b(self):
        """The preview shows another camera's video (Camera angles tab, switched to camera 2-5)."""
        return self._angle2() and self.var["pv_side"].get() != "A"

    def _cur_cam(self):
        """The camera (2-5) whose people the panel shows / edits; 2 while the preview shows the first video."""
        v = self.var["pv_side"].get() if "pv_side" in self.var else "A"
        return int(v) if self._angle2() and v in ("2", "3", "4", "5") else 2

    def _active_cams(self):
        """The cameras (2-5) in use: camera 2, plus 3-5 when 'More cameras' is ticked."""
        return [2] + ([3, 4, 5] if self.var["more_cameras"].get() else [])

    def _hkx_add(self, path="", sex=""):
        if len(self.hkx_rows) >= 5:
            return
        r = ttk.Frame(self.hkx_rows_f)
        r.pack(fill="x", pady=1)
        pv, sv = tk.StringVar(value=path), tk.StringVar(value=sex)
        ttk.Label(r, text=f"Actor {len(self.hkx_rows) + 1}:", width=8).pack(side="left")
        ttk.Entry(r, textvariable=pv, width=30).pack(side="left", fill="x", expand=True)
        ttk.Button(r, text="Browse...", command=lambda: self._hkx_browse(pv, sv)).pack(side="left", padx=4)
        cb = ttk.Combobox(r, textvariable=sv, values=["male", "female", "any"], state="readonly", width=7)
        cb.pack(side="left")
        Tooltip(cb, "Who plays this actor: a man, a woman, or either (any).")
        self._tips(r)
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
        return self._job_mode() == "ostim" and self.var["ostim_source"].get() == "hkx"

    def _job_mode(self):
        """The output tab a Make run uses: the open tab, or (in the Studio) the tab you came from."""
        m = self._mode()
        return self._out_mode if m == "studio" else m

    def _on_tab(self, _e=None):
        """Put the shared panels into the open tab: video/output on top, options next to the tab's panel,
        the buttons under them."""
        key = self._mode()
        pg, mid = self.pages[key], self.page_mid[key]
        for w in (self.io, self.op, self.act):
            w.pack_forget()
        if key == "studio":
            self.act.pack(in_=pg, fill="x", pady=(6, 2), after=mid)
            title = next(m[1] for m in MODES if m[0] == self._out_mode)
            self.studio_for.config(text=f"For: {title} tab" + ("" if self._two_actors() else "  (one actor)"))
            self._studio_rows()
        elif key == "edit":                     # no video: the file is in the tab; output folder + mod name
            self._out_mode = key
            self.io.config(text="1. Output")
            self.io.pack(in_=pg, fill="x", before=mid)
            self.act.pack(in_=pg, fill="x", pady=(6, 2), after=mid)
        elif key == "builder":                  # no video: output folder + mod name (= the pack name) only
            self.io.config(text="1. Output (Mod name = the pack's name)")
            self.io.pack(in_=pg, fill="x", before=mid)
            self.act.pack(in_=pg, fill="x", pady=(6, 2), after=mid)
            self._b_redraw()
        else:
            self._out_mode = key
            self.io.config(text="1. Video and output")
            self.io.pack(in_=pg, fill="x", before=mid)
            # packed first (on the right) so it always gets its full width: its tick boxes were cut off
            first = [w for w in mid.pack_slaves() if w is not self.op]
            self.op.pack(in_=mid, side="right", fill="y", padx=(4, 0), **({"before": first[0]} if first else {}))
            self.act.pack(in_=pg, fill="x", pady=(6, 2), after=mid)
        if hasattr(self, "tweak_vars"):          # the panel follows the tab (Second angle can show the second video)
            self._people_refresh()
        self._video_panels()
        self._ostim_source_changed()

    def _video_panels(self):
        """Editing an animation needs no video: hide 'Who to convert' and the video's manual adjustment (shoulder
        height...) there, so a beginner sees only what applies."""
        if not hasattr(self, "log_frame"):
            return
        edit = self._job_mode() == "edit"
        if edit:
            self.people_side.pack_forget()
            self.adj_frame.pack_forget()
        else:
            if not self.people_side.winfo_manager():
                self.people_side.pack(side="right", fill="y", padx=(0, 8), pady=8, before=self.main_frame)
            if not self.adj_frame.winfo_manager():
                self.adj_frame.pack(side="left", fill="y", padx=(0, 4), before=self.log_frame)

    def _ostim_source_changed(self):
        hkx = self._from_hkx()
        for w in self.video_rows:
            (w.grid_remove if hkx or self._mode() in ("builder", "edit") else w.grid)()
        if hasattr(self, "ost_video"):
            (self.ost_hkx if hkx else self.ost_video).tkraise()
            self.ost_video.grid() if not hkx else self.ost_video.grid_remove()
            self.ost_hkx.grid() if hkx else self.ost_hkx.grid_remove()
        self.btn_go.config(text=MODES[[m[0] for m in MODES].index(self._mode())][3] if self._mode() != "studio" else
                           "Make again (" + next(m[1] for m in MODES if m[0] == self._out_mode) + ")")
        if hasattr(self, "psex"):
            self._people_sex_rows()
            self._people_draw()
            self._people_status()

    def _build_people(self, parent):
        """Right side: the video with a box around each tracked person; click one to choose who is converted."""
        side = self.people_side = ttk.LabelFrame(parent, text="Who to convert", padding=6)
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
        self._build_sysmon(side)
        self._people_draw()
        self._people_status()

    def _build_sysmon(self, side):
        """'This PC' bars at the bottom of the right panel: GPU memory, GPU load, RAM (whole PC, every second)."""
        import sysmon
        box = ttk.LabelFrame(side, text="This PC", padding=4)
        box.pack(side="bottom", fill="x", pady=(6, 0))
        s = ttk.Style(self.root)
        for name, col in (("ok", "#3fb950"), ("high", C["warn"]), ("full", C["bad"])):
            s.configure(f"{name}.Horizontal.TProgressbar", background=col, troughcolor=C["field"],
                        bordercolor=C["border"], lightcolor=col, darkcolor=col)
        self.mon_rows = {}
        for r, (k, lab, tip) in enumerate((
                ("vram", "GPU memory", "Video memory in use on the NVIDIA card (all programs). Body tracking uses the "
                                       "most. If it reaches the end, close other GPU programs or use shorter clips."),
                ("load", "GPU load", "How busy the graphics card is."),
                ("ram", "RAM", "System memory in use (all programs)."))):
            lw = ttk.Label(box, text=lab, width=11)
            lw.grid(row=r, column=0, sticky="w")
            bar = ttk.Progressbar(box, maximum=100, length=200, style="ok.Horizontal.TProgressbar")
            bar.grid(row=r, column=1, sticky="ew", padx=4, pady=1)
            val = ttk.Label(box, text="-", style="Dim.TLabel", width=16)
            val.grid(row=r, column=2, sticky="w")
            for w in (lw, bar):
                Tooltip(w, tip)
            self.mon_rows[k] = (bar, val)
        box.columnconfigure(1, weight=1)
        self.sysmon = sysmon.Monitor(every=1.0)
        self.root.after(1000, self._sysmon_tick)

    def _sysmon_tick(self):
        s = self.sysmon.latest
        g, r = s.get("gpu"), s.get("ram")
        vals = {"vram": (g[1] / g[2] * 100, f"{g[1]:.1f} / {g[2]:.0f} GB") if g else None,
                "load": (g[3], f"{g[3]:.0f}%") if g else None,
                "ram": (r[0] / r[1] * 100, f"{r[0]:.1f} / {r[1]:.0f} GB") if r else None}
        for k, (bar, lab) in self.mon_rows.items():
            v = vals[k]
            if v is None:
                bar["value"], _ = 0, lab.config(text="not readable")
                continue
            pct, txt = v
            bar["value"] = pct
            level = "ok" if pct < 80 or k == "load" else ("high" if pct < 95 else "full")
            bar.config(style=f"{level}.Horizontal.TProgressbar")
            lab.config(text=txt)
        self.root.after(1000, self._sysmon_tick)

    def _people_refresh(self, keep_person=True):
        """Show the current video in the panel, with people boxes if this video + trim was already tracked into the
        chosen output folder (the tracking files say who is in it)."""
        vid = self.var["video"].get().strip().strip('"')
        if not keep_person:
            self.person = None
            self.person_sex = {}
            self.person_actor = {}
            self.person_any = {}
            self.person_ignore = set()
        self.people = None
        if self._angle2():
            self.people_b = None
        src = vid if vid and os.path.exists(vid) else None
        if src and self.var["output_dir"].get().strip():
            try:
                self.people = pipeline.tracked_people(self._form_to_job())
            except (ValueError, OSError):
                self.people = None
            if self.people and os.path.exists(self.people.get("clip", "")):
                src = self.people["clip"]          # frame numbers match the tracked (trimmed) clip
        if self._angle2():
            vb = self._cam_video(self._cur_cam())
            if vb and os.path.exists(vb) and self.var["output_dir"].get().strip():
                try:
                    self.people_b = pipeline.tracked_people(self._form_to_job(), camera=self._cur_cam())
                except (ValueError, OSError):
                    self.people_b = None
            if self._side_b():
                src = vb if vb and os.path.exists(vb) else None
                if self.people_b and os.path.exists(self.people_b.get("clip", "")):
                    src = self.people_b["clip"]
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
        cur = self._cur_people()
        if cur and cur.get("people"):                     # start on a frame where everyone is visible, apart
            ps = cur["people"]
            T = cur["frames"]
            self.pframe.set(max(range(T), key=lambda t: (sum(str(t) in p["boxes"] for p in ps),
                                                         -self._overlap(ps, str(t)), -abs(t - T // 2))))
        elif self.pframe.get() >= n:
            self.pframe.set(0)
        self._people_sex_rows()
        self._people_draw()
        self._people_status()

    def _cur_people(self):
        """people.json shown in the panel (the second video's when the preview is switched to it)."""
        return self.people_b if self._side_b() else self.people

    def _ignored(self):
        return self.person_ignore_b if self._side_b() else self.person_ignore

    def _ticked(self, side_b=False):
        """The ticked people of the first (or second) video."""
        src, ign = (self.people_b, self.person_ignore_b) if side_b else (self.people, self.person_ignore)
        return [p for p in (src or {}).get("people", []) if p["id"] not in ign]

    def _toggle(self, pid, on):
        ign = self._ignored()
        (ign.discard if on else ign.add)(pid)
        if not on and pid == self.person and not self._side_b():
            self.person = None
        self._people_sex_rows()
        self._people_draw()
        self._people_status()

    def _tick_all(self, on):
        ign = self._ignored()
        ign.clear()
        if not on:
            ign.update(p["id"] for p in (self._cur_people() or {}).get("people", []))
            if not self._side_b():
                self.person = None
        self._people_sex_rows()
        self._people_draw()
        self._people_status()

    def _match_choices(self):
        """[(label shown, value)] for matching a second-video person: the first video's scene actors."""
        order, _, _ = self._cast()
        lab = {p["id"]: p["label"] for p in (self.people or {}).get("people", [])}
        out = [(f"person {lab.get(i, i)} (actor {k + 1} {'M' if self.person_sex.get(i) == 'male' else 'F'})", str(i))
               for k, i in enumerate(order or [])]
        return out + [("not in the scene", "skip")]

    def _set_match(self, pid, value):
        self.match_b[pid] = value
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
        return self._job_mode() in ("ostim", "angle2")

    def _cast(self):
        """(order of person ids, unmarked people, problem) for the OStim scene (pipeline.ostim_cast)."""
        return pipeline.ostim_cast(self._ticked(), self.person_sex, self.person_actor)

    def _people_sex_rows(self):
        for w in self.psex.winfo_children():
            w.destroy()
        ps = (self._cur_people() or {}).get("people", [])
        if not ps or (len(ps) == 1 and not self._ostim()):
            return
        if len(ps) > 1 or self._ostim():
            top = ttk.Frame(self.psex)
            top.pack(anchor="w", fill="x")
            ttk.Label(top, text="Untick anyone you don't want:", style="Dim.TLabel").pack(side="left")
            ttk.Button(top, text="All", width=4, command=lambda: self._tick_all(True)).pack(side="left", padx=(6, 2))
            ttk.Button(top, text="None", width=5, command=lambda: self._tick_all(False)).pack(side="left")
        rows = ttk.Frame(self.psex)
        rows.pack(anchor="w", fill="x")
        if len(ps) > 8:                               # a crowd: scroll the rows
            cv = tk.Canvas(rows, height=8 * 27, bg=C["bg"], highlightthickness=0)
            sb = ttk.Scrollbar(rows, orient="vertical", command=cv.yview)
            inner = ttk.Frame(cv)
            inner.bind("<Configure>", lambda _e: cv.configure(scrollregion=cv.bbox("all")))
            cv.create_window((0, 0), window=inner, anchor="nw")
            cv.configure(yscrollcommand=sb.set, width=PREV_W - 20)
            cv.pack(side="left")
            sb.pack(side="left", fill="y")
            rows = inner
        if self._side_b():
            return self._people_match_rows(rows, ps)
        order, _, _ = self._cast()
        n_cast = len(order or [])
        for p in ps:
            row = ttk.Frame(rows)
            row.pack(anchor="w", pady=1)
            on = p["id"] not in self.person_ignore
            tv = tk.BooleanVar(value=on)
            ttk.Checkbutton(row, variable=tv, command=lambda i=p["id"], v=tv: self._toggle(i, v.get())).pack(
                side="left")
            ttk.Label(row, text=f"Person {p['label']}" + (":" if self._ostim() else
                                                         f"  ({p.get('coverage', 1):.0%} of the clip)"),
                      width=9 if self._ostim() else 24).pack(side="left")
            if not self._ostim() or not on:
                continue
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

        self._people_row_tips()

    def _people_row_tips(self):
        """Hover help on the people rows (tick, M / F / -, actor, any sex, All / None)."""
        def walk(w):
            for c in w.winfo_children():
                if c.winfo_class() == "TCheckbutton" and not str(c.cget("text")) and not getattr(c, "_tip", None):
                    Tooltip(c, "Untick to leave this person out (in every tab).")
                elif c.winfo_class() == "TCombobox" and not getattr(c, "_tip", None):
                    Tooltip(c, "Their OStim actor number. Men come first; for two men or two women, actor 1 leads.")
                walk(c)
        walk(self.psex)
        self._tips(self.psex)

    def _people_match_rows(self, rows, ps):
        """Another camera's video: tick + 'is [first-video person]' per person."""
        choices = self._match_choices()
        names = [c[0] for c in choices]
        for p in ps:
            row = ttk.Frame(rows)
            row.pack(anchor="w", pady=1)
            on = p["id"] not in self.person_ignore_b
            tv = tk.BooleanVar(value=on)
            ttk.Checkbutton(row, variable=tv, command=lambda i=p["id"], v=tv: self._toggle(i, v.get())).pack(
                side="left")
            ttk.Label(row, text=f"Person {p['label']} is", width=11).pack(side="left")
            if not on:
                continue
            cur = self.match_b.get(p["id"])
            v = tk.StringVar(value=next((c[0] for c in choices if c[1] == str(cur)), ""))
            cb = ttk.Combobox(row, textvariable=v, values=names, state="readonly", width=24)
            cb.pack(side="left", padx=2)
            cb.bind("<<ComboboxSelected>>", lambda _e, i=p["id"], var=v: self._set_match(
                i, dict(choices)[var.get()]))
            for w in row.winfo_children():
                if w.winfo_class() == "TCheckbutton" and not str(w.cget("text")):
                    Tooltip(w, "Untick to leave this person out (in every tab).")
                elif w.winfo_class() == "TCombobox":
                    Tooltip(w, "Which person from the first video this is ('not in the scene' leaves them out).")
            Tooltip(row, "Which person from the first video this is. The two views of each person are merged; "
                         "'not in the scene' leaves them out.")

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
        side_b = self._side_b()
        for p in (self._cur_people() or {}).get("people", []):
            b = p["boxes"].get(str(t))
            if not b:
                continue
            x0, y0, x1, y1 = (ox + b[0] * sc, oy + b[1] * sc, ox + b[2] * sc, oy + b[3] * sc)
            if p["id"] in self._ignored():                 # unticked: a thin grey box, no tag
                cv.create_rectangle(x0, y0, x1, y1, outline=C["dim"], width=1, dash=(3, 3))
                continue
            sel = p["id"] == self.person and not side_b
            col = C["gold"] if sel else C["accent"]
            cv.create_rectangle(x0, y0, x1, y1, outline=col, width=4 if sel else 2)
            tag = str(p["label"])
            if side_b:
                m = self.match_b.get(p["id"])
                if m == "skip":
                    tag += " -"
                elif m is not None:
                    la = {q["id"]: q["label"] for q in (self.people or {}).get("people", [])}
                    tag += f" = {la.get(int(m), m)}"
            elif self._ostim():
                order, _, _ = self._cast()
                sx = self.person_sex.get(p["id"])
                if order and p["id"] in order:
                    tag += f" A{order.index(p['id']) + 1}{'M' if sx == 'male' else 'F'}"
                elif sx == "skip":
                    tag += " -"
            cv.create_rectangle(x0, y0, x0 + 14 + 13 * len(tag), y0 + 26, fill=col, outline=col)
            cv.create_text(x0 + 7 + 6.5 * len(tag), y0 + 13, text=tag, fill=C["bg"], font=("Segoe UI", 13, "bold"))

    def _people_click(self, e):
        if self._side_b():
            self._people_status(f"Camera {self._cur_cam()}: choose who is who with the boxes under the preview.")
            return
        if not self.people or not self.people.get("people") or not self._pv_geom:
            self._people_status("Press the Make button first: the people in the video are found while the body is "
                                "tracked. If there is more than one, the converter stops and asks you to click one.")
            return
        sc, ox, oy = self._pv_geom
        x, y = (e.x - ox) / sc, (e.y - oy) / sc
        t = str(int(self.pframe.get()))
        hits = [p for p in self.people["people"] if t in p["boxes"] and p["id"] not in self.person_ignore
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
        ps = self._ticked()
        if msg is None and self._side_b():
            pb = self._ticked(side_b=True)
            cam = self._cur_cam()
            if not self._cam_video(cam):
                msg = f"Camera {cam}: choose its video in the Camera angles tab first."
            elif not self.people_b:
                msg = (f"Camera {cam}: its people appear here after the Make button has tracked it. First mark the "
                       "first video's people M / F (camera 1).")
            else:
                order, need, problem = self._cast()
                pairs, missing, prob = pipeline.match_b(self._ticked(), order or [], pb,
                                                        {k: v for k, v in self.match_b.items()})
                if need or problem:
                    msg = "Mark the first video's people M / F first (switch the preview back to camera 1)."
                elif missing:
                    msg = (f"Camera {cam}: for each person, choose which person from the first video they are "
                           "(or 'not in the scene').")
                elif prob:
                    msg = prob
                else:
                    msg = f"Camera {cam} matched ({len(pairs)} people). Press the Make button below."
            waiting = " matched (" not in msg
            self.pstatus.config(text=msg, foreground=C["gold"] if waiting else C["text"])
            return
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
                msg = f"{len(ps)} people ticked in this video. Click the one to convert (or untick the others)."
            elif len(ps) == 1 and len((self.people or {}).get("people") or []) > 1:
                msg = f"Converting person {ps[0]['label']} (the only one ticked). Press the Make button below."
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
        self.level_choice = j.get("level") if j.get("level") in LEVEL_CHOICES else "auto"
        self.var["oar_priority"].set(str(j.get("oar_priority", 2000000000)))
        self.var["trim_start"].set(str(j.get("trim_start", 0.0)))
        self.var["trim_end"].set(str(j.get("trim_end", 0.0)))
        self.var["male"].set("male" in j.get("bodies", []))
        self.var["female"].set("female" in j.get("bodies", []))
        for k in ("fingers", "hand_orient", "hand_contact", "foot_lock", "airborne", "preview", "blender_le",
                  "write_loose_files", "vanilla_replace", "make_zip", "partner_spacing", "partner_hands"):
            self.var[k].set(bool(j.get(k)))
        self.var["seat_lock"].set(bool(j.get("seat_lock", True)))
        for k in ("cut_start", "cut_end", "hold_start", "hold_end"):
            v = float(j.get(k) or 0)
            self.var[k].set(f"{v:g}" if v else "")
        self.var["hold_breathe"].set(bool(j.get("hold_breathe", True)))
        self.var["back_to_start"].set(bool(j.get("back_to_start", False)))
        import adjust
        for k in ("from", "into"):
            self.var["chain_" + k].set("|".join(adjust.chain_files(j, k)))
        self.var["chain_blend"].set(f"{float(j.get('chain_blend') or adjust.CHAIN_BLEND):g}")
        self.var["loop_blend"].set(float(j.get("loop_blend", 0.5)))
        import skeletons
        sk = j.get("skeleton") or {}
        prof = sk.get("profile") or "human"
        self.var["skel_label"].set(skeletons.PROFILES.get(prof, skeletons.PROFILES["human"])["label"])
        self.var["skel_path"].set(sk.get("path") or "")
        if "creature_video" in self.var:
            self.var["creature_video"].set(bool(sk.get("creature_video")))
        for cb in getattr(self, "body_checks", []):
            cb.configure(state="disabled" if prof != "human" else "normal")
        self._creature_state()
        self._catalog = None
        m = j.get("match") or {}
        self.var["match_on"].set(bool(m.get("on")))
        self.var["match_in_place"].set(bool(m.get("in_place", True)))
        self.var["match_face"].set(bool(m.get("face_forward", True)))
        for k, key in (("match_start", "start"), ("match_end", "end"), ("match_hit", "hit"), ("match_hit_game", "hit_game")):
            v = m.get(key)
            self.var[k].set("" if v in (None, 0, 0.0) and key != "start" else ("" if v is None else f"{float(v):.2f}"))
        st = j.get("studio") or {}
        self.var["studio_on"].set(bool(st.get("on")))
        self.var["studio_mirror"].set(bool(st.get("mirror", True)))
        import copy
        acts = [dict(x or {}) for x in (st.get("actors") or [{}, {}])[:2]]
        self.studio_whole = acts + [{}] * (2 - len(acts))
        self.studio_ranges = copy.deepcopy(st.get("ranges") or [])
        self._studio_loading = True
        try:
            self._studio_write_vars(self.studio_whole)
        finally:
            self._studio_loading = False
        self.studio_sel = -1
        self._studio_select(-1)
        po = j.get("partner_offset") or {}
        self.var["po_on"].set(bool(po.get("on")))
        for k, v in self.po_vars.items():
            v.set(float(po.get(k) or 0.0))
        vals = [[float(x or 0) for x in (list(a) + [0, 0, 0])[:3]] for a in (po.get("actors") or [])]
        vals = (vals + [[0.0, 0.0, 0.0] for _ in range(pipeline.MAX_OSTIM_ACTORS)])[:pipeline.MAX_OSTIM_ACTORS]
        if float(po.get("up") or 0):          # jobs before 2026-12-04: "actor 2 up" is now actor 2's Z
            vals[1][2] += float(po["up"])
        self.po_actor_vals = vals
        self.var["po_actor"].set("Actor 1")
        self._po_show_actor()
        self._po_state()
        self.person = j.get("person")
        self.person_sex = {int(k): v for k, v in (j.get("person_sex") or {}).items()}
        self.person_actor = {int(k): int(v) for k, v in (j.get("person_actor") or {}).items()}
        self.person_any = {int(k): bool(v) for k, v in (j.get("person_any") or {}).items() if v}
        self.person_ignore = {int(i) for i in j.get("person_ignore") or []}
        self.cams[2] = {"people": None, "ignore": {int(i) for i in j.get("person_ignore_b") or []},
                        "match": {int(k): v for k, v in (j.get("match_b") or {}).items()}, "pv": j.get("video_b") or ""}
        self.var["video_b"].set(j.get("video_b") or "")
        views = (j.get("more_views") or []) + [{}] * 3
        for n in (3, 4, 5):
            v = views[n - 3] or {}
            self.cams[n] = {"people": None, "ignore": {int(i) for i in v.get("ignore") or []},
                            "match": {int(k): x for k, x in (v.get("match") or {}).items()}, "pv": v.get("video") or ""}
            self.var[f"video_{n}"].set(v.get("video") or "")
        self.var["more_cameras"].set(bool(j.get("more_cameras")))
        self.var["pv_side"].set("A")
        if self.var["more_cameras"].get():
            self.more_cams_f.grid()
        else:
            self.more_cams_f.grid_remove()
        for rb in self.cam_radios.values():
            rb.configure(state="normal" if self.var["more_cameras"].get() else "disabled")
        keys = [m[0] for m in MODES]
        out = "angle2" if j.get("output") == "ostim" and j.get("video_b") else j.get("output", "oar")
        self._out_mode = out if out in keys else "oar"
        self.tabs.select(keys.index(out) if out in keys else keys.index("oar"))
        self.var["source_anim"].set(j.get("source_anim") or "")
        self.var["glb_animation"].set(j.get("glb_animation") or "")
        self.edit_actors = [dict(a, files=list(a.get("files") or [])) for a in (j.get("edit_actors") or [])
                            if a.get("files")]
        if hasattr(self, "actors_clear"):
            try:
                self._actors_set(self.edit_actors)
            except Exception:  # noqa: BLE001  (files gone: the summary says so when read)
                pass
        self.var["edit_as"].set(j.get("edit_as") or "animation")
        self.var["edit_loop_blend"].set(float(j.get("loop_blend", 0.0)) if out == "edit" else 0.0)
        self.var["ostim_source"].set(j.get("ostim_source") or "video")
        self._b_load(j.get("builder"))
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
        else:                                             # no video: no old video's name, length or people
            self.info.config(text="No video selected.")
            if self._pv_video:
                self._pv_video = None
                self._people_refresh(keep_person=False)
        self._on_tab()
        self._undo_reset()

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
                  "write_loose_files", "vanilla_replace", "make_zip", "partner_spacing", "partner_hands", "seat_lock"):
            j[k] = bool(self.var[k].get())
        j["loop_blend"] = round(float(self.var["loop_blend"].get()), 2)
        for k in ("cut_start", "cut_end", "hold_start", "hold_end"):
            try:
                j[k] = max(0.0, round(float(self.var[k].get() or 0), 2))
            except ValueError:
                j[k] = 0.0
        j["hold_breathe"] = bool(self.var["hold_breathe"].get())
        j["back_to_start"] = bool(self.var["back_to_start"].get())
        for k in ("chain_from", "chain_into"):
            j[k] = [p for p in self.var[k].get().split("|") if p.strip()]
        try:
            j["chain_blend"] = min(5.0, max(0.05, round(float(self.var["chain_blend"].get() or 0.5), 2)))
        except ValueError:
            j["chain_blend"] = 0.5
        j["level"] = self.level_choice
        j["studio"] = self._studio_job()
        j["skeleton"] = self._skeleton_job()

        def num(k):
            try:
                v = self.var[k].get().strip()
                return float(v) if v else None
            except ValueError:
                return None
        j["match"] = {"on": bool(self.var["match_on"].get()), "start": num("match_start") or 0.0,
                      "end": num("match_end") or 0.0, "hit": num("match_hit"), "hit_game": num("match_hit_game"),
                      "in_place": bool(self.var["match_in_place"].get()), "face_forward": bool(self.var["match_face"].get())}
        j["partner_offset"] = dict(on=bool(self.var["po_on"].get()), up=0.0,
                                   **{k: round(float(v.get()), 1) for k, v in self.po_vars.items()},
                                   actors=[list(a) for a in self.po_actor_vals])
        j["tweaks"] = {b: {k: round(float(v.get()), 3) for k, v in self.tweak_vars[b].items()} for b in ("male", "female")}
        j["person"] = self.person
        j["output"] = "ostim" if self._job_mode() == "angle2" else self._job_mode()
        j["video_b"] = self.var["video_b"].get().strip().strip('"') if self._job_mode() == "angle2" else ""
        j["match_b"] = {str(k): str(v) for k, v in self.cams[2]["match"].items()}
        j["person_ignore"] = sorted(self.person_ignore)
        j["person_ignore_b"] = sorted(self.cams[2]["ignore"])
        j["more_cameras"] = bool(self.var["more_cameras"].get()) and self._job_mode() == "angle2"
        j["more_views"] = [{"video": self._cam_video(n) if self._job_mode() == "angle2" else "",
                            "match": {str(k): str(v) for k, v in self.cams[n]["match"].items()},
                            "ignore": sorted(self.cams[n]["ignore"])} for n in (3, 4, 5)]
        j["ostim_source"] = self.var["ostim_source"].get()
        j["ostim_hkx"] = [{"file": p.get().strip(), "sex": sx.get()} for _, p, sx in self.hkx_rows]
        j["person_sex"] = {str(k): v for k, v in self.person_sex.items()}
        j["person_actor"] = {str(k): v for k, v in self.person_actor.items()}
        j["person_any"] = {str(k): True for k, v in self.person_any.items() if v}
        j["scene_name"] = self.var["scene_name"].get().strip()
        j["ostim_intent"] = self.var["ostim_intent"].get().strip()
        j["ostim_description"] = self.var["ostim_description"].get().strip()
        j["builder"] = self._b_job()
        j["source_anim"] = self.var["source_anim"].get().strip().strip('"')
        j["glb_animation"] = self.var["glb_animation"].get()
        j["edit_as"] = self.var["edit_as"].get() or "animation"
        j["edit_actors"] = [dict(a, files=[dict(f) for f in a["files"]]) for a in self.edit_actors] \
            if j["output"] == "edit" else []
        if j["output"] == "edit":                    # an animation you have: no loop blend unless asked
            j["loop_blend"] = round(float(self.var["edit_loop_blend"].get()), 2)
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

    EDIT_INFO_START = ("No animation chosen yet. Any Skyrim animation file works: from your game, a mod, the web, or "
                       "one AR27 made (.hkx, SE or LE, or its .xml), or a .glb back from Blender.")

    def _new_project(self, ask=True):
        """New project (request, 2026-12-05: "scrub my data saved ... a reset to default button for between projects"):
        the form back to pipeline.new_job(), last_job.json overwritten with the defaults (no video, folders, names or
        description left in it), the log, results and 3D view cleared. Mods, work folders, saved job files and
        the game folders (config.json) are not touched."""
        if str(self.btn_go.cget("state")) == "disabled":
            messagebox.showinfo(APP_NAME, "Something is still running. Wait for it to finish (or Cancel it) first.")
            return False
        if ask and not messagebox.askyesno(APP_NAME, (
                "Start a new project?\n\nEvery setting goes back to the default, and AR27 forgets the last job: the "
                "video, folders, names, description, people picks and Studio values.\n\nThe mods and files you "
                "already made stay where they are. To keep this job, press No and use Save job... first.")):
            return False
        if getattr(self, "p3d", None) is not None and self.p3d.alive():
            self.p3d.top.destroy()
        self.p3d, self._p3d_src = None, None
        j = pipeline.new_job()
        while self.hkx_rows:
            self.hkx_rows.pop()[0].destroy()
        for a in (j.get("ostim_hkx") or [{"file": "", "sex": ""}, {"file": "", "sex": ""}]):
            self._hkx_add(a.get("file", ""), a.get("sex", ""))
        self._load_job_into_form(j)
        self._video_changed()                          # empty video: clears the people panel
        self.edit_info.config(text=self.EDIT_INFO_START)
        self._edit_cache = None
        self.last_result = None
        self.btn_open.config(state="disabled")
        self.btn_prev.config(state="disabled")
        self.logbox.delete("1.0", "end")
        self.prog["value"] = 0
        self.step_lbl.config(text="Ready.")
        with open(LAST_JOB, "w", encoding="utf-8") as f:
            json.dump(pipeline.new_job(), f, indent=2)
        return True

    def _factory_reset(self):
        """Factory reset (request, 2026-12-06: "a factory reset button ... so I don't have to keep asking you to scrub
        it"): New project + last_job.json removed + the program's cache (tools/app/cache: edit / chain / skeleton
        caches) and new_animations/ (New from scratch's starting poses) deleted, back on the first tab: the window
        as a fresh install opens it. Kept: config.json (settings, game folders), the downloads (FAB / FAH, models),
        the venvs, and every mod, work folder and saved job the user made."""
        if str(self.btn_go.cget("state")) == "disabled":
            messagebox.showinfo(APP_NAME, "Something is still running. Wait for it to finish (or Cancel it) first.")
            return False
        if not messagebox.askyesno(APP_NAME, (
                "Factory reset?\n\nAR27 goes back to how it was when freshly installed:\n"
                "  - every job setting back to its default, and the last job forgotten (as New project)\n"
                "  - the program's own cache deleted (it is rebuilt when needed)\n"
                "  - the starting poses made by New from scratch deleted (new_animations)\n\n"
                "Kept: your program settings and game folders, the downloaded models, and every mod, work folder and saved "
                "job you made.\n\nThis can't be undone."), icon="warning"):
            return False
        self._new_project(ask=False)
        import shutil
        failed = []
        # only the program's own rebuildable caches (never the toolchain's cache with the downloaded models)
        cache = os.path.join(APP_DIR, "cache")
        for path in [os.path.join(cache, d) for d in ("edit", "chain", "skeletons")] + [self.NEW_DIR]:
            if os.path.isdir(path):
                shutil.rmtree(path, ignore_errors=True)
                if os.path.isdir(path):
                    failed.append(path)
        try:
            if os.path.exists(LAST_JOB):
                os.remove(LAST_JOB)
        except OSError:
            failed.append(LAST_JOB)
        import animfile
        animfile._POSES.clear()
        self._edit_cache, self._catalog = None, None
        self._undo_reset()
        self.tabs.select(0)
        self._on_tab()
        msg = "Factory reset done: AR27 is as freshly installed (your settings, game folders and mods are kept)."
        if failed:
            msg += " Couldn't delete (in use?): " + ", ".join(failed)
        self.step_lbl.config(text=msg)
        return True

    def _load_job(self):
        p = filedialog.askopenfilename(title="Load job", filetypes=[("Job", "*.json")])
        if p:
            with open(p, encoding="utf-8-sig") as f:
                j = pipeline.new_job()
                j.update(json.load(f))
            self._load_job_into_form(j)

    def _ask_level(self):
        """Before every Make from a video: which way is up for the bodies (job "level"). Returns the choice, or None
        when the window is closed / Cancel."""
        w = tk.Toplevel(self.root)
        w.title(f"{APP_NAME}: level the body from")
        w.configure(bg=C["bg"])
        w.transient(self.root)
        w.resizable(False, False)
        tk.Label(w, text="Which way is up?", bg=C["bg"], fg=C["gold"], font=("Georgia", 16, "bold")).pack(
            anchor="w", padx=16, pady=(12, 2))
        tk.Label(w, text="AR27 stands the bodies up before it makes the animation. Pick how it finds the floor.",
                 bg=C["bg"], fg=C["text"], font=("Segoe UI", 10), wraplength=560, justify="left").pack(
            anchor="w", padx=16, pady=(0, 8))
        var = tk.StringVar(value=self.level_choice)
        for key, title, text in LEVEL_CHOICES.values():
            fr = tk.Frame(w, bg=C["panel"], highlightthickness=1, highlightbackground=C["border"])
            fr.pack(fill="x", padx=16, pady=4)
            tk.Radiobutton(fr, text=title, variable=var, value=key, bg=C["panel"], fg=C["text"],
                           selectcolor=C["field"], activebackground=C["panel"], activeforeground=C["accent"],
                           font=("Segoe UI", 11, "bold"), anchor="w").pack(fill="x", padx=8, pady=(6, 0))
            tk.Label(fr, text=text, bg=C["panel"], fg=C["dim"], font=("Segoe UI", 10), wraplength=520,
                     justify="left").pack(anchor="w", padx=34, pady=(0, 8))
        tk.Label(w, text="Whatever is still tipped afterwards: turn it with the rings in the 3D preview, or the "
                         "Studio row Whole body (turn).", bg=C["bg"], fg=C["dim"], font=("Segoe UI", 9),
                 wraplength=560, justify="left").pack(anchor="w", padx=16, pady=(6, 4))
        out = {"v": None}

        def ok(_e=None):
            out["v"] = var.get()
            w.destroy()

        bar = tk.Frame(w, bg=C["bg"])
        bar.pack(fill="x", padx=16, pady=(4, 12))
        ttk.Button(bar, text="Cancel", command=w.destroy).pack(side="right")
        ttk.Button(bar, text="Make it", command=ok, style="Accent.TButton").pack(side="right", padx=(0, 8))
        w.bind("<Return>", ok)
        w.bind("<Escape>", lambda _e: w.destroy())
        w.update_idletasks()
        x = self.root.winfo_rootx() + max(0, (self.root.winfo_width() - w.winfo_width()) // 2)
        y = self.root.winfo_rooty() + max(0, (self.root.winfo_height() - w.winfo_height()) // 3)
        w.geometry(f"+{x}+{y}")
        w.grab_set()
        w.focus_set()
        self._level_win = w
        self.root.wait_window(w)
        self._level_win = None
        return out["v"]

    def _start(self, ask_level=True):
        j = self._form_to_job()
        extra, self._job_extra = getattr(self, "_job_extra", None) or {}, {}
        if extra.get("output_dir"):
            j["output_dir"] = extra["output_dir"]
        if self._from_hkx():
            return self._start_hkx_pack(j)
        if j["output"] == "builder":
            with open(LAST_JOB, "w", encoding="utf-8") as f:
                json.dump(j, f, indent=2)
            self.logbox.delete("1.0", "end")
            self.job_runner = None
            if self._start_builder(j, self.q.put):
                self.btn_go.config(state="disabled")
                self.step_lbl.config(text="Building the OStim pack...")
            return
        if j["output"] == "edit":
            if not j["source_anim"] or not os.path.exists(j["source_anim"]):
                messagebox.showerror("AR27", "Pick the animation to edit first (Edit animation tab).")
                return
            if j["edit_as"] == "oar" and len(j.get("edit_actors") or []) > 1 and not extra.get("glb_export"):
                messagebox.showerror("AR27", "An OAR mod replaces one game animation for everyone: with several "
                                             "characters, save as .hkx files or an OStim scene.")
                return
            if j["edit_as"] == "oar" and not j["target_file"] and not extra.get("glb_export"):
                messagebox.showerror("AR27", "Pick the game animation the OAR mod replaces (Save as: an OAR mod, "
                                             "replacing).")
                return
        elif not j["video"] or not os.path.exists(j["video"]):
            messagebox.showerror("vid2hkx", "Choose a video file first.")
            return
        if not j["output_dir"]:
            messagebox.showerror("vid2hkx", "Choose an output folder first.")
            return
        if self._angle2() and (not j["video_b"] or not os.path.exists(j["video_b"])):
            messagebox.showerror("vid2hkx", "Choose camera 2's video (the other camera angle) in the Camera angles "
                                            "tab.")
            return
        if self._angle2():
            for n in (3, 4, 5):
                v = j["more_views"][n - 3]["video"] if j["more_cameras"] else ""
                if v and not os.path.exists(v):
                    messagebox.showerror("vid2hkx", f"Camera {n}'s video can't be found. Pick it again, or empty "
                                                    "its box.")
                    return
        if not j["bodies"] and j["output"] in ("oar", "animation", "edit") and (j.get("skeleton") or {}).get(
                "profile", "human") == "human":
            messagebox.showerror("vid2hkx", "Tick Male and/or Female.")
            return
        if j["output"] != "edit" and ask_level:
            choice = self._ask_level()
            if choice is None:
                return
            self.level_choice = j["level"] = choice
        with open(LAST_JOB, "w", encoding="utf-8") as f:
            json.dump(j, f, indent=2)
        if extra.get("glb_export") and j["output"] == "edit":
            j["glb_export"] = extra["glb_export"]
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
            except pipeline.NeedMatch as e:
                self.q.put(("pick", f"match:{e.camera}"))
            except pipeline.NeedChoice as e:
                self.q.put(("pick", str(e)))
            except BaseException as e:  # noqa: BLE001  (SystemExit too: a silent thread death left the window waiting)
                self.q.put(("failed", str(e) or type(e).__name__))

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
            except BaseException as e:  # noqa: BLE001  (SystemExit too: a silent thread death left the window waiting)
                self.q.put(("failed", str(e) or type(e).__name__))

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
                        if data.startswith("match:"):
                            cam = data.split(":")[1]
                            self.var["pv_side"].set(cam)
                            self._people_refresh()
                            messagebox.showinfo("vid2hkx", f"Camera {cam}'s video is tracked. In the panel on the "
                                                f"right (now showing camera {cam}), choose for each person which "
                                                "person from the first video they are, then press the Make button "
                                                "again.\n\nThe tracking is saved, so it continues from there.")
                            continue
                        if self._angle2():
                            self.var["pv_side"].set("A")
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
                        self.btn_prev.config(state="disabled" if self._from_hkx() or self._job_mode() == "edit"
                                             else "normal")
                        self.step_lbl.config(text=f"Done in {data.get('seconds', '?')} s. Install the mod, then run Pandora.")
                        # a 3D preview shows the last Make: reopen it on the new one (or open it when the Make was
                        # started from the preview button)
                        wanted = getattr(self, "_p3d_after_make", False)
                        self._p3d_after_make = False
                        if self.p3d is not None and self.p3d.alive():
                            self.p3d.top.destroy()
                            self.p3d = None
                            wanted = True
                        if wanted and not data.get("builder"):
                            self.root.after(100, self._open_preview3d)
                            continue
                        install = (f"Your mod: {os.path.basename(data['zip'])} (in the output folder). Install it "
                                   "with your mod manager (MO2: 'Install a new mod from an archive'; Vortex: drag "
                                   "it in), then RUN PANDORA (or Nemesis) before playing." if data.get("zip") else
                                   "Install the mod folder with your mod manager, then RUN PANDORA (or Nemesis) "
                                   "before playing.")
                        if data.get("glb"):
                            gl = data.get("glbs") or [data["glb"]]
                            self.step_lbl.config(text=f"Done in {data.get('seconds', '?')} s: "
                                                      + ", ".join(os.path.basename(p) for p in gl))
                            messagebox.showinfo("AR27", "Saved for Blender:\n" + "\n".join(gl) + "\n\nIn Blender: Output "
                                                "Properties > Frame Rate 30, then File > Import > glTF 2.0 (tick "
                                                "Disable Bone Shape). After editing: File > Export > glTF 2.0 (.glb), "
                                                "tick Include > Custom Properties, then Import .glb... here.")
                            continue
                        if data.get("builder"):
                            msg = (f"Done!\n\n{install}\n\nYour pack: {data['series']} series, {data['scenes']} "
                                   f"scenes, {data['icons']} icons.\nIn game: start an OStim scene with these actors, "
                                   "pick your pack's icon from the standing idle, then a series.")
                        elif data.get("ostim_scene"):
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
            d = self.last_result.get("work_dir") or self.last_result["mod_dir"]   # previews live in the work folder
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
