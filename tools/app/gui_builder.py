"""The window's Pack builder tab (mixed into gui.App): finished AR27 scene packs -> one OStim pack with its own hub,
icons and series of scenes. The engine is pack_builder.py (via pipeline.build_pack); this file is the tab only.

The tree is drawn on a canvas like the design sketch: the hub on the left, one row per series, scenes left to right.
Click a box to edit it; drop a pack folder / .zip on a box (or on empty space: a new series)."""
import copy
import os
import tempfile
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import pack_builder

BOX_W, BOX_H, GAP_X, GAP_Y, HUB_W = 170, 50, 34, 14, 130
THUMB = 34


class BuilderTab:
    # ---------- layout ----------
    def _build_tab_builder(self, mid, pad, C, Tooltip, have_dnd, dnd_files):
        self._bC, self._bTip = C, Tooltip
        self.builder = pack_builder.new_plan()
        self.b_sel = (0, 0)
        self._b_scenes_cache, self._b_thumbs = {}, {}
        lf = ttk.LabelFrame(mid, text="2. Pack builder (OStim)", padding=6)
        lf.pack(side="left", fill="both", expand=True)
        top = ttk.Frame(lf)
        top.pack(fill="x")
        ttk.Label(top, text="Hub icon:").pack(side="left")
        self.b_hub_thumb = tk.Label(top, bg=C["panel"], width=THUMB, height=THUMB)
        self.b_hub_thumb.pack(side="left", padx=4)
        b = ttk.Button(top, text="Choose...", command=self._b_hub_icon)
        b.pack(side="left")
        Tooltip(b, "The icon of your pack in OStim's menu (from the standing idle). A .png / .jpg / .dds; it is made "
                   "into a 128x128 OStim icon. Not chosen: the AR27 icon.")
        ttk.Button(top, text="AR27 icon", command=lambda: self._b_set_hub_icon("")).pack(side="left", padx=(4, 0))
        self.var["b_back_start"] = tk.BooleanVar(value=True)
        cb = ttk.Checkbutton(top, text="Last scene of each series: 'Back to the start'",
                             variable=self.var["b_back_start"], command=self._b_redraw)
        cb.pack(side="left", padx=(18, 0))
        Tooltip(cb, "At the end of a series, a button back to its first scene (as well as Back).")
        ttk.Label(top, text="Pack name = Mod name above", style="Dim.TLabel").pack(side="right")

        cf = ttk.Frame(lf)
        cf.pack(fill="both", expand=True, pady=(6, 4))
        self.b_canvas = tk.Canvas(cf, height=150, bg=C["panel"], highlightthickness=1, highlightbackground=C["border"])
        xs = ttk.Scrollbar(cf, orient="horizontal", command=self.b_canvas.xview)
        ys = ttk.Scrollbar(cf, orient="vertical", command=self.b_canvas.yview)
        self.b_canvas.configure(xscrollcommand=xs.set, yscrollcommand=ys.set)
        self.b_canvas.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        cf.columnconfigure(0, weight=1)
        cf.rowconfigure(0, weight=1)
        self.b_canvas.bind("<Button-1>", self._b_click)
        self.b_canvas.bind("<MouseWheel>", lambda e: self.b_canvas.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        self.b_canvas.bind("<Shift-MouseWheel>",
                           lambda e: self.b_canvas.xview_scroll(-1 if e.delta > 0 else 1, "units"))
        if have_dnd:
            self.b_canvas.drop_target_register(dnd_files)
            self.b_canvas.dnd_bind("<<Drop>>", self._b_drop)

        ed = ttk.Frame(lf)
        ed.pack(fill="x")
        self.b_where = ttk.Label(ed, text="", foreground=C["gold"], width=18)
        self.b_where.grid(row=0, column=0, sticky="w")
        b1 = ttk.Button(ed, text="Scene pack...", command=lambda: self._b_choose_source(False))
        b1.grid(row=0, column=1, padx=2)
        Tooltip(b1, "A finished AR27 OStim pack folder (made in the OStim pack or Camera angles tab, or an earlier "
                    "builder pack). You can also drop a folder or .zip on a box.")
        ttk.Button(ed, text=".zip...", command=lambda: self._b_choose_source(True)).grid(row=0, column=2, padx=2)
        self.var["b_scene"] = tk.StringVar()
        self.b_scene_cb = ttk.Combobox(ed, textvariable=self.var["b_scene"], state="readonly", width=26)
        self.b_scene_cb.grid(row=0, column=3, padx=4, sticky="ew")
        self.b_scene_cb.bind("<<ComboboxSelected>>", self._b_scene_picked)
        Tooltip(self.b_scene_cb, "The scene from that pack (a pack built into one folder can hold several).")
        ttk.Label(ed, text="Name:").grid(row=1, column=0, sticky="e", pady=(4, 0))
        self.var["b_name"] = tk.StringVar()
        ne = ttk.Entry(ed, textvariable=self.var["b_name"])
        ne.grid(row=1, column=1, columnspan=3, sticky="ew", padx=2, pady=(4, 0))
        ne.bind("<KeyRelease>", self._b_name_changed)
        Tooltip(ne, "The button text in OStim's menu (blank = the scene's own name).")
        icf = ttk.Frame(ed)
        icf.grid(row=0, column=4, rowspan=2, padx=(10, 0), sticky="w")
        ttk.Label(icf, text="Icon:").pack(side="left")
        self.b_scene_thumb = tk.Label(icf, bg=C["panel"], width=THUMB, height=THUMB)
        self.b_scene_thumb.pack(side="left", padx=4)
        bi = ttk.Button(icf, text="Choose...", command=self._b_scene_icon)
        bi.pack(side="left")
        Tooltip(bi, "The icon on the button that leads to this scene (from the hub for a first scene, from the "
                    "scene before otherwise). Not chosen: the icon its pack used. The same picture used twice is "
                    "packed once.")
        ttk.Button(icf, text="Pack's", command=lambda: self._b_set_scene_icon("")).pack(side="left", padx=(4, 0))
        ed.columnconfigure(3, weight=1)

        bt = ttk.Frame(lf)
        bt.pack(fill="x", pady=(6, 0))
        for text, cmd, tip in (
                ("+ Add after", self._b_add_after, "A new scene after this one in the same series (Next / Back)."),
                ("+ Add below (new series)", self._b_add_below, "A new series under the others, starting from the hub."),
                ("Remove", self._b_remove, "Remove this scene (an emptied series disappears)."),
                ("< Move", lambda: self._b_move(-1), "Move this scene one place earlier in its series."),
                ("Move >", lambda: self._b_move(1), "Move this scene one place later in its series.")):
            w = ttk.Button(bt, text=text, command=cmd)
            w.pack(side="left", padx=(0, 6))
            Tooltip(w, tip)
        self.b_status = ttk.Label(bt, text="", style="Dim.TLabel", wraplength=420, justify="left")
        self.b_status.pack(side="left", fill="x", expand=True, padx=(6, 0))
        self._b_set_hub_icon("")
        self._b_select(0, 0)

    # ---------- helpers ----------
    def _b_work(self):
        out = self.var["output_dir"].get().strip()
        base = os.path.join(out, "_vid2hkx_work") if out and os.path.isdir(out) else tempfile.gettempdir()
        return os.path.join(base, "builder_read")

    def _b_scenes(self, source):
        """Scenes in a source pack (cached by path + modification time); [] with a message on errors."""
        if not source:
            return []
        try:
            key = (source, os.path.getmtime(source))
        except OSError:
            return []
        if key not in self._b_scenes_cache:
            try:
                self._b_scenes_cache[key] = pack_builder.read_pack(source, self._b_work())
            except Exception as e:  # noqa: BLE001
                self._b_scenes_cache[key] = []
                self.b_status.config(text=str(e), foreground=self._bC["gold"])
        return self._b_scenes_cache[key]

    def _b_entry(self, si=None, ki=None):
        si, ki = self.b_sel if si is None else (si, ki)
        return self.builder["series"][si]["scenes"][ki]

    def _b_scene_info(self, e):
        scenes = self._b_scenes(e.get("source"))
        if not scenes:
            return None
        if e.get("scene"):
            return next((s for s in scenes if s["id"] == e["scene"]), None)
        return scenes[0] if len(scenes) == 1 else None

    def _b_thumb(self, path):
        """A small Tk image of an icon (.dds / .png / .jpg); None if unreadable."""
        path = path or pack_builder.DEFAULT_ICON
        if path in self._b_thumbs:
            return self._b_thumbs[path]
        img = None
        try:
            from PIL import Image, ImageTk
            if path.lower().endswith(".dds"):
                import dds
                pil = Image.fromarray(dds.read_dds(path), "RGBA")
            else:
                pil = Image.open(path).convert("RGBA")
            pil.thumbnail((THUMB, THUMB), Image.LANCZOS)
            img = ImageTk.PhotoImage(pil)
        except Exception:  # noqa: BLE001
            img = None
        self._b_thumbs[path] = img
        return img

    def _b_icon_of(self, e):
        if e.get("icon"):
            return e["icon"]
        info = self._b_scene_info(e)
        return (info or {}).get("icon_file") or ""

    # ---------- drawing ----------
    def _b_redraw(self):
        cv, C = self.b_canvas, self._bC
        cv.delete("all")
        series = self.builder["series"]
        y0 = 10
        hub_y = y0 + max(0, (len(series) * (BOX_H + GAP_Y) - GAP_Y) / 2 - BOX_H / 2)
        cv.create_rectangle(10, hub_y, 10 + HUB_W, hub_y + BOX_H, outline=C["accent"], width=2, fill=C["field"])
        ht = self._b_thumb(self.builder.get("hub_icon"))
        if ht:
            cv.create_image(14, hub_y + BOX_H / 2, image=ht, anchor="w")
        name = self.var["mod_name"].get().strip() or "Main hub"
        cv.create_text(14 + THUMB + 6, hub_y + BOX_H / 2, text=name[:16], fill=C["text"], anchor="w",
                       font=("Segoe UI", 9, "bold"))
        trunk_x = 10 + HUB_W + GAP_X / 2
        for si, s in enumerate(series):
            y = y0 + si * (BOX_H + GAP_Y)
            cy = y + BOX_H / 2
            cv.create_line(10 + HUB_W, hub_y + BOX_H / 2, trunk_x, hub_y + BOX_H / 2, fill=C["dim"], width=2)
            cv.create_line(trunk_x, hub_y + BOX_H / 2, trunk_x, cy, fill=C["dim"], width=2)
            cv.create_line(trunk_x, cy, 10 + HUB_W + GAP_X, cy, fill=C["dim"], width=2, arrow="last")
            for ki, e in enumerate(s["scenes"]):
                x = 10 + HUB_W + GAP_X + ki * (BOX_W + GAP_X)
                if ki:
                    cv.create_line(x - GAP_X, cy, x, cy, fill=C["dim"], width=2, arrow="both")
                sel = (si, ki) == self.b_sel
                info = self._b_scene_info(e)
                empty = not e.get("source")
                cv.create_rectangle(x, y, x + BOX_W, y + BOX_H, outline=C["gold"] if sel else C["accent"],
                                    width=3 if sel else 1, fill=C["field"], dash=(4, 3) if empty else None,
                                    tags=(f"box{si}_{ki}",))
                t = self._b_thumb(self._b_icon_of(e)) if not empty else None
                if t:
                    cv.create_image(x + 4, cy, image=t, anchor="w")
                tx = x + 4 + (THUMB + 4 if t else 0)
                title = (e.get("name") or (info or {}).get("name") or ("Drop a scene pack" if empty else
                                                                       "Choose the scene"))
                cv.create_text(tx, y + 15, text=title[:20], fill=C["text"] if not empty else C["dim"], anchor="w",
                               font=("Segoe UI", 9, "bold" if not empty else "italic"))
                sub = f"Series {si + 1} · scene {ki + 1}"
                if info:
                    sub += "  " + "/".join(info["casts"])
                cv.create_text(tx, y + 34, text=sub, fill=C["dim"], anchor="w", font=("Segoe UI", 8))
            if s["scenes"] and self.var["b_back_start"].get() and len(s["scenes"]) > 1:
                x_end = 10 + HUB_W + GAP_X + (len(s["scenes"]) - 1) * (BOX_W + GAP_X) + BOX_W
                cv.create_text(x_end + 6, cy, text="↺ start", fill=C["dim"], anchor="w", font=("Segoe UI", 8))
        cv.configure(scrollregion=cv.bbox("all"))
        self._b_status()

    def _b_status(self):
        n = sum(len(s["scenes"]) for s in self.builder["series"])
        filled = sum(1 for s in self.builder["series"] for e in s["scenes"] if e.get("source"))
        casts = []
        for si, s in enumerate(self.builder["series"]):
            infos = [self._b_scene_info(e) for e in s["scenes"] if e.get("source")]
            infos = [i for i in infos if i]
            if infos:
                common = set(infos[0]["casts"])
                for i in infos[1:]:
                    common &= set(i["casts"])
                if not common:
                    casts.append(f"series {si + 1} mixes casts")
        msg = f"{len(self.builder['series'])} series, {filled} of {n} scenes filled."
        if casts:
            msg += " Problem: " + ", ".join(casts) + " (every scene in a series needs the same actors)."
        elif filled == n and n:
            msg += " Press 'Build OStim pack' below."
        self.b_status.config(text=msg, foreground=self._bC["gold"] if casts or filled < n else self._bC["text"])

    # ---------- selection + editing ----------
    def _b_click(self, ev):
        x, y = self.b_canvas.canvasx(ev.x), self.b_canvas.canvasy(ev.y)
        hit = self._b_box_at(x, y)
        if hit:
            self._b_select(*hit)

    def _b_box_at(self, x, y):
        for si, s in enumerate(self.builder["series"]):
            by = 10 + si * (BOX_H + GAP_Y)
            for ki in range(len(s["scenes"])):
                bx = 10 + HUB_W + GAP_X + ki * (BOX_W + GAP_X)
                if bx <= x <= bx + BOX_W and by <= y <= by + BOX_H:
                    return si, ki
        return None

    def _b_select(self, si, ki):
        self.b_sel = (si, ki)
        e = self._b_entry()
        self.b_where.config(text=f"Series {si + 1}, scene {ki + 1}")
        self.var["b_name"].set(e.get("name", ""))
        scenes = self._b_scenes(e.get("source"))
        self._b_scene_choices = [(f"{s['name']}  ({s['id']})", s["id"]) for s in scenes]
        self.b_scene_cb.configure(values=[c[0] for c in self._b_scene_choices])
        cur = next((c[0] for c in self._b_scene_choices if c[1] == e.get("scene")), "")
        if not cur and len(scenes) == 1:
            cur = self._b_scene_choices[0][0]
        self.var["b_scene"].set(cur if e.get("source") else "(no pack yet)")
        t = self._b_thumb(self._b_icon_of(e))
        self.b_scene_thumb.configure(image=t or "")
        self._b_redraw()

    def _b_set_source(self, si, ki, path):
        e = self._b_entry(si, ki)
        e["source"], e["scene"] = path, ""
        scenes = self._b_scenes(path)
        if len(scenes) == 1:
            e["scene"] = scenes[0]["id"]
        elif scenes:
            self.b_status.config(text=f"That pack has {len(scenes)} scenes: choose one in the list.")
        self._b_select(si, ki)

    def _b_choose_source(self, zipped):
        if zipped:
            p = filedialog.askopenfilename(title="Choose a finished AR27 scene pack (.zip)",
                                           filetypes=[("Zip", "*.zip"), ("All files", "*.*")])
        else:
            p = filedialog.askdirectory(title="Choose a finished AR27 scene pack folder")
        if p:
            self._b_set_source(*self.b_sel, os.path.normpath(p))

    def _b_drop(self, event):
        paths = self.root.tk.splitlist(event.data)
        if not paths:
            return
        x = self.b_canvas.canvasx(event.x_root - self.b_canvas.winfo_rootx())
        y = self.b_canvas.canvasy(event.y_root - self.b_canvas.winfo_rooty())
        hit = self._b_box_at(x, y)
        for i, p in enumerate(paths):
            if i == 0 and hit:
                self._b_set_source(*hit, os.path.normpath(p))
                continue
            # empty space (or several files): each becomes a new series' first scene
            self.builder["series"].append({"scenes": [pack_builder.blank_scene()]})
            self._b_set_source(len(self.builder["series"]) - 1, 0, os.path.normpath(p))

    def _b_scene_picked(self, _e=None):
        lab = self.var["b_scene"].get()
        sid = dict(getattr(self, "_b_scene_choices", [])).get(lab)
        if sid:
            self._b_entry()["scene"] = sid
            self._b_select(*self.b_sel)

    def _b_name_changed(self, _e=None):
        self._b_entry()["name"] = self.var["b_name"].get()
        self._b_redraw()

    def _b_pick_icon(self, title):
        return filedialog.askopenfilename(title=title, filetypes=[("Pictures", "*.png *.jpg *.jpeg *.dds *.bmp *.webp"),
                                                                  ("All files", "*.*")])

    def _b_hub_icon(self):
        p = self._b_pick_icon("Choose the pack's hub icon")
        if p:
            self._b_set_hub_icon(os.path.normpath(p))

    def _b_set_hub_icon(self, path):
        self.builder["hub_icon"] = path
        t = self._b_thumb(path)
        self.b_hub_thumb.configure(image=t or "")
        self._b_redraw()

    def _b_scene_icon(self):
        p = self._b_pick_icon("Choose this scene's icon")
        if p:
            self._b_set_scene_icon(os.path.normpath(p))

    def _b_set_scene_icon(self, path):
        self._b_entry()["icon"] = path
        self._b_select(*self.b_sel)

    def _b_add_after(self):
        si, ki = self.b_sel
        self.builder["series"][si]["scenes"].insert(ki + 1, pack_builder.blank_scene())
        self._b_select(si, ki + 1)

    def _b_add_below(self):
        self.builder["series"].append({"scenes": [pack_builder.blank_scene()]})
        self._b_select(len(self.builder["series"]) - 1, 0)

    def _b_remove(self):
        si, ki = self.b_sel
        sc = self.builder["series"][si]["scenes"]
        sc.pop(ki)
        if not sc:
            self.builder["series"].pop(si)
        if not self.builder["series"]:
            self.builder["series"] = [{"scenes": [pack_builder.blank_scene()]}]
        si = min(si, len(self.builder["series"]) - 1)
        ki = min(ki, len(self.builder["series"][si]["scenes"]) - 1)
        self._b_select(si, max(0, ki))

    def _b_move(self, d):
        si, ki = self.b_sel
        sc = self.builder["series"][si]["scenes"]
        k2 = ki + d
        if 0 <= k2 < len(sc):
            sc[ki], sc[k2] = sc[k2], sc[ki]
            self._b_select(si, k2)

    # ---------- job ----------
    def _b_job(self):
        plan = copy.deepcopy(self.builder)
        plan["back_to_start"] = bool(self.var["b_back_start"].get())
        return plan

    def _b_load(self, plan):
        self.builder = copy.deepcopy(plan) if plan and plan.get("series") else pack_builder.new_plan()
        self.var["b_back_start"].set(bool(self.builder.get("back_to_start", True)))
        self._b_set_hub_icon(self.builder.get("hub_icon", ""))
        self._b_select(0, 0)

    def _start_builder(self, j, queue_put):
        if not j["output_dir"]:
            messagebox.showerror("vid2hkx", "Choose an output folder first.")
            return False
        if not j["mod_name"]:
            messagebox.showerror("vid2hkx", "Give the pack a name: type it in 'Mod name' (it is also the name in "
                                            "OStim's menu).")
            return False
        import pipeline

        def work():
            try:
                queue_put(("done", pipeline.build_pack(j, log=lambda m: queue_put(("log", m)))))
            except Exception as e:  # noqa: BLE001
                queue_put(("failed", str(e)))
        threading.Thread(target=work, daemon=True).start()
        return True
