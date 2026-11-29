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
APP_VERSION = "0.0.1"
BANNER = os.path.join(APP_DIR, "assets", "ar27_banner.jpg")
BANNER_MAX_H = 190
# dark theme, taken from the banner: near-black panels, AR27 cyan accent, gold for headings
C = dict(bg="#0b0f14", panel="#121820", field="#1a222c", border="#2a3644", text="#e3e8ee", dim="#8b97a5",
         accent="#3cc8f0", accent_dark="#1f8fb3", gold="#d9b45a", warn="#e8a33c", bad="#e5534b")
TARGETS = [  # (label, file). Any other file name can be typed in.
    ("Standing idle (mt_idle.hkx)", "mt_idle.hkx"),
    ("Idle, weapon out 1-hand (1hm_idle.hkx)", "1hm_idle.hkx"),
    ("Sneak idle (sneakmtidle.hkx)", "sneakmtidle.hkx"),
]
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
        root.title(f"{APP_NAME}: Converter v{APP_VERSION}")
        root.geometry("1000x1025")      # fits a 1080p screen with the taskbar
        root.minsize(880, 760)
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
        main = ttk.Frame(self.root, padding=8)
        main.pack(fill="both", expand=True)

        # input / output
        io = ttk.LabelFrame(main, text="1. Video and output", padding=6)
        io.pack(fill="x")
        self.var["video"] = tk.StringVar()
        ttk.Label(io, text="Video:").grid(row=0, column=0, sticky="w", **pad)
        e = ttk.Entry(io, textvariable=self.var["video"])
        e.grid(row=0, column=1, sticky="ew", **pad)
        e.bind("<FocusOut>", lambda _e: self._video_changed())
        ttk.Button(io, text="Browse...", command=self._browse_video).grid(row=0, column=2, **pad)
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
        self.var["output_dir"] = tk.StringVar()
        ttk.Label(io, text="Output folder:").grid(row=3, column=0, sticky="w", **pad)
        ttk.Entry(io, textvariable=self.var["output_dir"]).grid(row=3, column=1, sticky="ew", **pad)
        ttk.Button(io, text="Browse...", command=self._browse_out).grid(row=3, column=2, **pad)
        self.var["mod_name"] = tk.StringVar()
        ttk.Label(io, text="Mod name:").grid(row=4, column=0, sticky="w", **pad)
        ttk.Entry(io, textvariable=self.var["mod_name"]).grid(row=4, column=1, sticky="ew", **pad)
        ttk.Label(io, text="(blank = from video name)", style="Dim.TLabel").grid(row=4, column=2, sticky="w")
        io.columnconfigure(1, weight=1)

        mid = ttk.Frame(main)
        mid.pack(fill="x", pady=4)
        # animation
        an = ttk.LabelFrame(mid, text="2. Animation", padding=6)
        an.pack(side="left", fill="both", expand=True, padx=(0, 4))
        self.var["male"] = tk.BooleanVar(value=True)
        self.var["female"] = tk.BooleanVar(value=True)
        r = ttk.Frame(an)
        r.grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(r, text="Bodies:").pack(side="left")
        ttk.Checkbutton(r, text="Male", variable=self.var["male"]).pack(side="left", padx=4)
        ttk.Checkbutton(r, text="Female", variable=self.var["female"]).pack(side="left", padx=4)
        ttk.Label(an, text="Replaces:").grid(row=1, column=0, sticky="w", **pad)
        self.var["target_file"] = tk.StringVar()
        cb = ttk.Combobox(an, textvariable=self.var["target_file"], values=[t[1] for t in TARGETS], width=24)
        cb.grid(row=1, column=1, sticky="w", **pad)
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
        ttk.Label(an, text="Trim (s): start").grid(row=5, column=0, sticky="w", **pad)
        tr = ttk.Frame(an)
        tr.grid(row=5, column=1, sticky="w")
        self.var["trim_start"] = tk.StringVar()
        self.var["trim_end"] = tk.StringVar()
        ttk.Entry(tr, textvariable=self.var["trim_start"], width=6).pack(side="left")
        ttk.Label(tr, text=" end").pack(side="left")
        ttk.Entry(tr, textvariable=self.var["trim_end"], width=6).pack(side="left")
        ttk.Label(tr, text=" (0 = full)").pack(side="left")

        # options
        op = ttk.LabelFrame(mid, text="3. Options", padding=6)
        op.pack(side="left", fill="both", expand=True, padx=(4, 0))
        opts = [("fingers", "Track fingers (FAH)"), ("hand_orient", "Hand orientation from FAH"),
                ("hand_contact", "Hand-to-head contact fix"), ("foot_lock", "Lock planted feet"),
                ("airborne", "Keep jumps"), ("preview", "Make a preview video"),
                ("blender_le", "Also export for Blender (LE)")]
        for i, (k, lab) in enumerate(opts):
            self.var[k] = tk.BooleanVar()
            ttk.Checkbutton(op, text=lab, variable=self.var[k]).grid(row=i, column=0, sticky="w", padx=6, pady=1)
        ttk.Label(op, text="Loop blend (s):").grid(row=len(opts), column=0, sticky="w", padx=6, pady=(6, 0))
        self.var["loop_blend"] = tk.DoubleVar()
        ttk.Scale(op, from_=0.0, to=1.5, variable=self.var["loop_blend"], orient="horizontal").grid(
            row=len(opts) + 1, column=0, sticky="ew", padx=6)
        self.loop_lbl = ttk.Label(op, text="")
        self.loop_lbl.grid(row=len(opts) + 2, column=0, sticky="w", padx=6)
        self.var["loop_blend"].trace_add("write", lambda *_: self.loop_lbl.config(
            text=f"{self.var['loop_blend'].get():.2f} s (0 = not looping)"))
        op.columnconfigure(0, weight=1)

        # actions + progress (right under the settings, always visible)
        act = ttk.Frame(main)
        act.pack(fill="x", pady=(6, 2))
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
        for k in ("video", "output_dir", "mod_name", "target_file", "oar_conditions"):
            self.var[k].set(j.get(k) or "")
        self.var["oar_priority"].set(str(j.get("oar_priority", 2000000000)))
        self.var["trim_start"].set(str(j.get("trim_start", 0.0)))
        self.var["trim_end"].set(str(j.get("trim_end", 0.0)))
        self.var["male"].set("male" in j.get("bodies", []))
        self.var["female"].set("female" in j.get("bodies", []))
        for k in ("fingers", "hand_orient", "hand_contact", "foot_lock", "airborne", "preview", "blender_le",
                  "write_loose_files"):
            self.var[k].set(bool(j.get(k)))
        self.var["loop_blend"].set(float(j.get("loop_blend", 0.5)))
        for body in ("male", "female"):
            self._reset_tweaks(body)
            for k, v in ((j.get("tweaks") or {}).get(body) or {}).items():
                if v is not None and k in self.tweak_vars[body]:
                    self.tweak_vars[body][k].set(v)
        if j.get("video"):
            self._video_changed()

    def _reset_tweaks(self, body):
        import retarget as rt
        p = dict(rt.BODY_PRESETS[body], ua_cancel=0.5, hinge_max_deg=110.0)
        for k, v in self.tweak_vars[body].items():
            v.set(p[k])

    def _form_to_job(self):
        j = pipeline.new_job()
        for k in ("video", "output_dir", "mod_name", "target_file", "oar_conditions"):
            j[k] = self.var[k].get().strip()
        j["oar_priority"] = int(float(self.var["oar_priority"].get() or 2000000000))
        j["trim_start"] = float(self.var["trim_start"].get() or 0)
        j["trim_end"] = float(self.var["trim_end"].get() or 0)
        j["bodies"] = [b for b in ("male", "female") if self.var[b].get()]
        for k in ("fingers", "hand_orient", "hand_contact", "foot_lock", "airborne", "preview", "blender_le",
                  "write_loose_files"):
            j[k] = bool(self.var[k].get())
        j["loop_blend"] = round(float(self.var["loop_blend"].get()), 2)
        j["tweaks"] = {b: {k: round(float(v.get()), 3) for k, v in self.tweak_vars[b].items()} for b in ("male", "female")}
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
        if not j["video"] or not os.path.exists(j["video"]):
            messagebox.showerror("vid2hkx", "Choose a video file first.")
            return
        if not j["output_dir"]:
            messagebox.showerror("vid2hkx", "Choose an output folder first.")
            return
        if not j["bodies"]:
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
                elif kind in ("done", "failed", "cancelled"):
                    self.btn_go.config(state="normal")
                    self.btn_cancel.config(state="disabled")
                    if kind == "done":
                        self.last_result = data
                        self.btn_open.config(state="normal")
                        self.btn_prev.config(state="normal")
                        self.step_lbl.config(text=f"Done in {data.get('seconds', '?')} s. Install the mod, then run Pandora.")
                        messagebox.showinfo("vid2hkx", "Done!\n\nInstall the mod folder with your mod manager, "
                                                      "then RUN PANDORA (or Nemesis) before playing.")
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
            os.startfile(self.last_result["mod_dir"])

    def _open_preview(self):
        if self.last_result:
            d = self.last_result["mod_dir"]
            pv = [f for f in os.listdir(d) if f.endswith("_preview.mp4")]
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
