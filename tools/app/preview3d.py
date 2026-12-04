"""AR27 3D preview (Studio): see the animation, with the Studio's bone offsets and the Partners sliders applied live,
before exporting. Toggles: Skeleton, Meshes (the user's own Skyrim bodies, hands, feet and heads, found like
BodySlide does: gameres.py) and Textures; skinning.py makes the meshes follow the bones.

How it is fed: every Make run saves the animation as it is *before* the user's adjustments (pipeline ->
save_preview -> <work>/preview.npz). The preview re-applies, in the same order as the pipeline:
OStim scene: partner position -> keep bodies apart -> join hands -> Studio -> loop blend; Animation/OAR: Studio.
So what you see is what Make again exports."""
import numpy as np
import tkinter as tk
from tkinter import ttk
from scipy.spatial.transform import Rotation as R

import retarget as rt

COLORS = [(0.24, 0.78, 0.94), (0.85, 0.71, 0.35), (0.55, 0.85, 0.45), (0.9, 0.45, 0.6)]
SKIN = [(0.80, 0.72, 0.66), (0.88, 0.76, 0.70), (0.78, 0.70, 0.62), (0.86, 0.74, 0.68)]   # untextured bodies


# ---------------- data: saved by the pipeline, re-applied here ----------------
def save_preview(path, names, parents, fps, actors, sexes, ua_cancel, kind, skeleton="", profile="human"):
    """actors: [(out_t (T, B, 3), out_q [B Rotation stacks])] before the user's adjustments. kind: 'scene' (OStim:
    the actors play together) or 'bodies' (Animation / OAR: the same person as male and female)."""
    d = dict(names=np.array(names), parents=np.array(parents), fps=float(fps), n=len(actors),
             sexes=np.array(sexes), ua=np.array(ua_cancel, float), kind=kind, skeleton=str(skeleton or ""),
             profile=str(profile or "human"))
    for i, (t, q) in enumerate(actors):
        d[f"t{i}"] = np.asarray(t, np.float32)
        d[f"q{i}"] = np.stack([r.as_quat() for r in q]).astype(np.float32)
    np.savez_compressed(path, **d)


def load_preview(path):
    z = np.load(path, allow_pickle=False)
    n = int(z["n"])
    actors = [(z[f"t{i}"].astype(float), [R.from_quat(q) for q in z[f"q{i}"].astype(float)]) for i in range(n)]
    return dict(names=[str(x) for x in z["names"]], parents=[int(x) for x in z["parents"]], fps=float(z["fps"]),
                actors=actors, sexes=[str(x) for x in z["sexes"]], ua=list(z["ua"]), kind=str(z["kind"]),
                skeleton=str(z["skeleton"]) if "skeleton" in z else "", profile=str(z["profile"]) if "profile" in z
                else "human")


def compute(data, job, rest):
    """World bone positions per actor (T, B, 3), with the job's partner + Studio settings applied."""
    names, parents, fps = data["names"], data["parents"], data["fps"]
    acts = [(t.copy(), list(q)) for t, q in data["actors"]]
    _, _, rest_t, rest_q = rest
    import adjust
    if data["kind"] == "scene" and len(acts) > 1:
        adjust.apply_partner(rt, names, parents, acts, fps, job)
        if job.get("partner_spacing", True):
            rt.partner_spacing(names, parents, acts, fps)
        if job.get("partner_hands", True):
            rt.partner_hands(names, parents, acts, rest_t, rest_q, data["ua"])
    for i, (t, q) in enumerate(acts):
        a = i if data["kind"] == "scene" else 0
        adjust.apply_studio(rt, names, parents, t, q, rest_t, rest_q, job, a, data["ua"][i], fps)
    out = []
    lb = int(round(float(job.get("loop_blend", 0.0)) * fps))
    for t, q in acts:
        if lb > 0:
            q, t = rt.blend_to_start(q, t, lb)
        out.append(rt.fk_world(names, parents, t, q))
    return out


def drawn_bones(names, parents):
    """(child, parent) index pairs to draw: the body and finger bones (no weapons, cameras, magic nodes)."""
    keep = [n.startswith("NPC ") and not any(k in n for k in ("MagicNode", "Pauldron", "Root")) for n in names]
    return [(i, p) for i, p in enumerate(parents) if p >= 0 and keep[i] and keep[p]]


def _mat(rot, pos):
    m = np.eye(4)
    m[:3, :3] = rot.as_matrix()
    m[:3, 3] = pos
    return m


# ---------------- the window ----------------
class _View:
    """The OpenGL frame (made lazily so the window still opens without PyOpenGL, with a message)."""

    @staticmethod
    def make(parent, owner):
        from OpenGL import GL, GLU
        from pyopengltk import OpenGLFrame

        class View(OpenGLFrame):
            def initgl(self):
                GL.glClearColor(0.07, 0.09, 0.12, 1.0)
                GL.glEnable(GL.GL_DEPTH_TEST)
                GL.glEnable(GL.GL_LINE_SMOOTH)
                GL.glViewport(0, 0, max(1, self.width), max(1, self.height))

            def redraw(self):
                o = owner
                GL.glClear(GL.GL_COLOR_BUFFER_BIT | GL.GL_DEPTH_BUFFER_BIT)
                GL.glMatrixMode(GL.GL_PROJECTION)
                GL.glLoadIdentity()
                GLU.gluPerspective(40.0, max(1, self.width) / max(1, self.height), 2.0, 6000.0)
                GL.glMatrixMode(GL.GL_MODELVIEW)
                GL.glLoadIdentity()
                cy, sy = np.cos(o.yaw), np.sin(o.yaw)
                cp, sp = np.cos(o.pitch), np.sin(o.pitch)
                eye = o.target + o.dist * np.array([sy * cp, -cy * cp, sp])
                GLU.gluLookAt(*eye, *o.target, 0, 0, 1)          # Skyrim: Z up
                # ground grid (10 u squares around the scene)
                GL.glLineWidth(1.0)
                GL.glColor3f(0.18, 0.22, 0.28)
                GL.glBegin(GL.GL_LINES)
                c, g = o.center, 200
                for k in range(-g, g + 1, 20):
                    GL.glVertex3f(c[0] + k, c[1] - g, o.floor)
                    GL.glVertex3f(c[0] + k, c[1] + g, o.floor)
                    GL.glVertex3f(c[0] - g, c[1] + k, o.floor)
                    GL.glVertex3f(c[0] + g, c[1] + k, o.floor)
                GL.glEnd()
                if not o.world:
                    return
                f = min(o.frame, len(o.world[0]) - 1)
                meshes = o.show_mesh.get() and o.meshes
                if meshes:
                    self._draw_meshes(o, f)
                if not o.show_skel.get():
                    self._draw_pick(o, f)
                    GL.glEnable(GL.GL_DEPTH_TEST)
                    return
                if meshes:
                    GL.glDisable(GL.GL_DEPTH_TEST)           # bones on top of the bodies
                for ai, wp in enumerate(o.world):
                    if ai not in o.visible():
                        continue
                    col = COLORS[ai % len(COLORS)]
                    P = wp[min(f, len(wp) - 1)]
                    GL.glLineWidth(3.0)
                    GL.glColor3f(*col)
                    GL.glBegin(GL.GL_LINES)
                    for i, p in o.pairs:
                        GL.glVertex3f(*P[p])
                        GL.glVertex3f(*P[i])
                    GL.glEnd()
                    GL.glPointSize(5.0)
                    GL.glColor3f(1, 1, 1)
                    GL.glBegin(GL.GL_POINTS)
                    for i, _ in o.pairs:
                        GL.glVertex3f(*P[i])
                    GL.glEnd()
                self._draw_pick(o, f)
                GL.glEnable(GL.GL_DEPTH_TEST)

            def _draw_pick(self, o, f):
                """The bone picked with a click: a big gold dot (on top of everything)."""
                if not o.picked or o.picked[0] >= len(o.world):
                    return
                ai, b = o.picked
                wp = o.world[ai]
                GL.glDisable(GL.GL_DEPTH_TEST)
                GL.glPointSize(13.0)
                GL.glColor3f(0.85, 0.71, 0.35)
                GL.glBegin(GL.GL_POINTS)
                GL.glVertex3f(*wp[min(f, len(wp) - 1), b])
                GL.glEnd()

            def _draw_meshes(self, o, f):
                GL.glEnable(GL.GL_LIGHTING)
                GL.glEnable(GL.GL_LIGHT0)
                GL.glEnable(GL.GL_NORMALIZE)
                GL.glEnable(GL.GL_COLOR_MATERIAL)
                GL.glLightModeli(GL.GL_LIGHT_MODEL_TWO_SIDE, 1)
                GL.glPushMatrix()
                GL.glLoadIdentity()                          # a light from over the viewer's shoulder
                GL.glLightfv(GL.GL_LIGHT0, GL.GL_POSITION, (0.4, 0.6, 1.0, 0.0))
                GL.glPopMatrix()
                bright = 1.6 if o.show_tex.get() else 1.0     # skin textures are dark until the game tints them
                GL.glLightfv(GL.GL_LIGHT0, GL.GL_DIFFUSE, (0.8 * bright,) * 3 + (1.0,))
                GL.glLightModelfv(GL.GL_LIGHT_MODEL_AMBIENT, (0.45 * bright,) * 3 + (1.0,))
                use_tex = o.show_tex.get()
                GL.glEnableClientState(GL.GL_VERTEX_ARRAY)
                GL.glEnableClientState(GL.GL_NORMAL_ARRAY)
                for ai, am in enumerate(o.meshes):
                    if am is None or ai not in o.visible():
                        continue
                    for part, v, n in am.pose(o.bone_mats(ai, f)):
                        tex = use_tex and part.tex_image is not None
                        if tex:
                            if part.gl_tex is None:
                                part.gl_tex = self._upload(part.tex_image)
                            GL.glEnable(GL.GL_TEXTURE_2D)
                            GL.glBindTexture(GL.GL_TEXTURE_2D, part.gl_tex)
                            GL.glColor3f(1, 1, 1)
                            GL.glEnableClientState(GL.GL_TEXTURE_COORD_ARRAY)
                            GL.glTexCoordPointer(2, GL.GL_FLOAT, 0, part.uv32)
                        else:
                            GL.glDisable(GL.GL_TEXTURE_2D)
                            GL.glColor3f(*SKIN[ai % len(SKIN)])
                        v32 = np.ascontiguousarray(v, np.float32)
                        n32 = np.ascontiguousarray(n, np.float32)
                        GL.glVertexPointer(3, GL.GL_FLOAT, 0, v32)
                        GL.glNormalPointer(GL.GL_FLOAT, 0, n32)
                        GL.glDrawElements(GL.GL_TRIANGLES, part.tris.size, GL.GL_UNSIGNED_INT, part.tris)
                        if tex:
                            GL.glDisableClientState(GL.GL_TEXTURE_COORD_ARRAY)
                GL.glDisableClientState(GL.GL_VERTEX_ARRAY)
                GL.glDisableClientState(GL.GL_NORMAL_ARRAY)
                GL.glDisable(GL.GL_TEXTURE_2D)
                GL.glDisable(GL.GL_LIGHTING)

            def _upload(self, im):
                tid = GL.glGenTextures(1)
                GL.glBindTexture(GL.GL_TEXTURE_2D, tid)
                GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MIN_FILTER, GL.GL_LINEAR_MIPMAP_LINEAR)
                GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MAG_FILTER, GL.GL_LINEAR)
                GL.glTexEnvi(GL.GL_TEXTURE_ENV, GL.GL_TEXTURE_ENV_MODE, GL.GL_MODULATE)
                w, h = im.size
                GLU.gluBuild2DMipmaps(GL.GL_TEXTURE_2D, GL.GL_RGBA, w, h, GL.GL_RGBA, GL.GL_UNSIGNED_BYTE,
                                      im.tobytes())
                return tid

        return View(parent, width=860, height=560)


class PreviewWindow:
    """Toplevel: 3D view, timeline, play; refresh(job) re-applies the adjustments (called by the main window)."""

    def __init__(self, root, data, rest, job, colors=None, title="AR27 3D preview", on_pick=None):
        self.data, self.rest = data, rest
        self.on_pick = on_pick            # on_pick(actor index, bone name): a bone was clicked (the Studio jumps to it)
        self.picked = None                # (actor index, bone index) shown in gold
        self.top = tk.Toplevel(root)
        self.top.title(title)
        self.top.geometry("900x720")
        self.top.configure(bg="#0b0f14")
        self.world, self.frame, self.playing = None, 0, False
        self.pairs = drawn_bones(data["names"], data["parents"])
        self.yaw, self.pitch, self.dist = 0.0, 0.25, 320.0
        self.target, self.center, self.floor = np.zeros(3), np.zeros(3), 0.0
        self.show = tk.StringVar(value="all" if data["kind"] == "scene" else "0")
        self.show_skel, self.show_mesh, self.show_tex = (tk.BooleanVar(value=True), tk.BooleanVar(value=False),
                                                         tk.BooleanVar(value=False))
        self.meshes, self._mats = None, {}
        self.variant = tk.StringVar(value="")             # beasts: werebear instead of werewolf, female vampire lord
        try:
            self.view = _View.make(self.top, self)
            self.view.pack(fill="both", expand=True)
        except Exception as e:  # noqa: BLE001  (no PyOpenGL / no OpenGL driver)
            self.view = None
            tk.Label(self.top, text=f"3D preview needs PyOpenGL + pyopengltk (re-run the installer).\n{e}",
                     bg="#0b0f14", fg="#e5534b").pack(fill="both", expand=True)
        bar = ttk.Frame(self.top)
        bar.pack(fill="x", padx=8, pady=6)
        self.btn = ttk.Button(bar, text="Play", width=7, command=self.toggle)
        self.btn.pack(side="left")
        self.fvar = tk.IntVar(value=0)
        T = len(data["actors"][0][0])
        tl = ttk.Frame(bar)
        tl.pack(side="left", fill="x", expand=True, padx=8)
        self.scale = ttk.Scale(tl, from_=0, to=max(1, T - 1), orient="horizontal",
                               command=lambda v: self.goto(int(float(v))))
        self.scale.pack(fill="x")
        self.marks = tk.Canvas(tl, height=8, bg="#0b0f14", highlightthickness=0)   # the Studio's time ranges
        self.marks.pack(fill="x")
        self.marks.bind("<Configure>", lambda _e: self._draw_marks())
        self._ranges = []
        self.lbl = ttk.Label(bar, text="", width=24)
        self.lbl.pack(side="left")
        if data["kind"] == "bodies":
            for i, sx in enumerate(data["sexes"]):
                ttk.Radiobutton(bar, text=sx, value=str(i), variable=self.show,
                                command=self.redraw).pack(side="left", padx=2)
        bar2 = ttk.Frame(self.top)
        bar2.pack(fill="x", padx=8, pady=(0, 4))
        ttk.Label(bar2, text="Show:").pack(side="left")
        for var, text in ((self.show_skel, "Skeleton"), (self.show_mesh, "Meshes"), (self.show_tex, "Textures")):
            ttk.Checkbutton(bar2, text=text, variable=var, command=lambda t=text: self._toggled(t)).pack(
                side="left", padx=6)
        ttk.Button(bar2, text="Game folders...", command=self._settings).pack(side="right")
        alts = {"werewolf": ("werewolf", "werebear"), "vampirelord": ("male", "female")}.get(data.get("profile"))
        if alts:
            ttk.Label(bar2, text="Body:").pack(side="left", padx=(12, 2))
            for i, a in enumerate(alts):
                ttk.Radiobutton(bar2, text=a, value="" if i == 0 else a, variable=self.variant,
                                command=self._variant_changed).pack(side="left", padx=2)
        self.status = ttk.Label(bar2, text="", foreground="#8b97a5")
        self.status.pack(side="left", padx=12)
        ttk.Label(self.top, text="Click a bone: the Studio jumps to it  |  drag: turn  |  right-drag: move  |  "
                                 "wheel: zoom  |  Studio and Partners sliders update this view", foreground="#8b97a5",
                  background="#0b0f14").pack(anchor="w", padx=8, pady=(0, 6))
        if self.view is not None:
            v = self.view
            v.bind("<ButtonPress-1>", self._press)
            v.bind("<B1-Motion>", self._orbit)
            v.bind("<ButtonRelease-1>", self._release)
            v.bind("<ButtonPress-3>", self._press)
            v.bind("<B3-Motion>", self._pan)
            v.bind("<MouseWheel>", self._zoom)
        self.refresh(job, recenter=True)

    # meshes
    def _toggled(self, which):
        if which == "Textures" and self.show_tex.get():
            self.show_mesh.set(True)                     # textures need the meshes
        if which == "Meshes" and not self.show_mesh.get():
            self.show_tex.set(False)
        if self.show_mesh.get() and self.meshes is None:
            self._load_meshes()
        self.redraw()

    def _load_meshes(self):
        import gameres
        import pipeline
        import skinning
        prefs = gameres.load_prefs(pipeline.CONFIG_PATH)
        if not prefs.get("game_data"):
            self.status.config(text="Set your game folders first (Game folders...).")
            self.show_mesh.set(False)
            self.show_tex.set(False)
            return
        self.status.config(text="Loading your bodies...")
        self.top.update_idletasks()
        res = gameres.GameResources(prefs["game_data"], prefs.get("mo2_mods", ""), prefs.get("mo2_profile", ""))
        names, parents = self.data["names"], self.data["parents"]
        _, _, rest_t, rest_q = self.rest
        rest = skinning.rest_world(names, parents, rest_t, rest_q)
        self.meshes, said = [], []
        import skeletons
        for sx in self.data["sexes"]:
            sex = "female" if sx == "female" else "male"
            files = None
            if sx == "beast":
                files = skeletons.mesh_files(self.data.get("profile", "human"), self.variant.get())
                if not files:
                    said.append("custom race: no body mesh to show (skeleton only)")
                    self.meshes.append(None)
                    continue
                sex = self.variant.get() or self.data.get("profile", "beast")
            am = skinning.load_actor(res, sex, names, rest, files=files)
            if am is not None:
                for part in am.parts:
                    part.uv32 = np.ascontiguousarray(part.uvs, np.float32)
                    part.tex_image = res.texture(part.texture_path)
                said.append(f"{sex}: {len(am.parts)} parts")
            else:
                said.append(f"{sex}: no body found")
            self.meshes.append(am)
        self.status.config(text="Meshes from your game: " + ", ".join(said))

    def _variant_changed(self):
        self.meshes = None
        if self.show_mesh.get():
            self._load_meshes()
        self.redraw()

    def _settings(self):
        """Game folders: Skyrim Data, MO2 mods folder and profile (like BodySlide's settings)."""
        import gameres
        import pipeline
        from tkinter import filedialog
        prefs = gameres.load_prefs(pipeline.CONFIG_PATH)
        w = tk.Toplevel(self.top)
        w.title("Game folders for the 3D preview")
        w.configure(bg="#0b0f14")
        vs = {k: tk.StringVar(value=prefs.get(k, "")) for k in gameres.PREFS}
        rows = (("game_data", "Skyrim Data folder:", "The game's Data folder (with Skyrim - Meshes0.bsa)."),
                ("mo2_mods", "Mod Organizer mods folder:", "Optional: MO2's 'mods' folder (where BodySlide Output "
                                                           "is). Leave empty if you use Vortex / loose files."),
                ("mo2_profile", "MO2 profile:", "Optional: the profile whose load order to use."))
        for r, (k, lab, tip) in enumerate(rows):
            ttk.Label(w, text=lab).grid(row=r, column=0, sticky="w", padx=8, pady=4)
            if k == "mo2_profile":
                cb = ttk.Combobox(w, textvariable=vs[k], width=70,
                                  values=gameres.profiles(vs["mo2_mods"].get()))
                cb.grid(row=r, column=1, sticky="ew", padx=4)
            else:
                ttk.Entry(w, textvariable=vs[k], width=72).grid(row=r, column=1, sticky="ew", padx=4)
                ttk.Button(w, text="Browse...", command=lambda v=vs[k]: v.set(
                    filedialog.askdirectory(parent=w, initialdir=v.get() or None) or v.get())).grid(
                    row=r, column=2, padx=4)
            ttk.Label(w, text=tip, foreground="#8b97a5").grid(row=r, column=3, sticky="w", padx=4)

        def save():
            gameres.save_prefs(pipeline.CONFIG_PATH, {k: v.get().strip() for k, v in vs.items()})
            self.meshes = None
            w.destroy()
            if self.show_mesh.get():
                self._load_meshes()
            self.redraw()
        ttk.Button(w, text="Save", command=save).grid(row=3, column=1, sticky="e", pady=8)

    def bone_mats(self, ai, f):
        """{bone name: 4x4 world matrix} of actor ai at frame f."""
        key = (ai, f)
        if key not in self._mats:
            wp, wq = self.world[ai], self.rots[ai]
            names = self.data["names"]
            self._mats[key] = {n: _mat(wq[b][f], wp[f, b]) for b, n in enumerate(names)}
            if len(self._mats) > 600:
                self._mats.clear()
        return self._mats[key]

    # data
    def visible(self):
        s = self.show.get()
        return range(len(self.world or [])) if s == "all" else [int(s)]

    def _draw_marks(self):
        c = self.marks
        c.delete("all")
        T = len(self.data["actors"][0][0])
        dur = max(1e-6, (T - 1) / self.data["fps"])
        w = max(1, c.winfo_width())
        for r in self._ranges:
            x0, x1 = (min(1.0, max(0.0, float(r.get(k, 0)) / dur)) * w for k in ("start", "end"))
            c.create_rectangle(x0, 1, x1, 7, fill="#d9b45a", outline="")

    def refresh(self, job, recenter=False):
        st = job.get("studio") or {}
        self._ranges = list(st.get("ranges") or []) if st.get("on") else []
        self._draw_marks()
        res = compute(self.data, job, self.rest)
        self.world, self.rots = [r[0] for r in res], [r[1] for r in res]
        self._mats = {}
        if recenter:
            idx = {n: i for i, n in enumerate(self.data["names"])}
            pel = idx.get("NPC Pelvis [Pelv]", 0)
            allp = np.concatenate([w[:, pel] for w in self.world])
            self.center = allp.mean(0)
            self.target = self.center.copy()
            self.floor = float(min(w[..., 2].min() for w in self.world))
        self.redraw()

    def alive(self):
        try:
            return bool(self.top.winfo_exists())
        except tk.TclError:
            return False

    # drawing / time
    def redraw(self):
        T = len(self.world[0]) if self.world else 1
        self.lbl.config(text=f"frame {self.frame} / {T - 1}  ({self.frame / self.data['fps']:.1f} s)")
        if self.view is not None and self.view.winfo_ismapped():
            self.view._display()

    def goto(self, f):
        self.frame = int(f)
        self.redraw()

    def toggle(self):
        self.playing = not self.playing
        self.btn.config(text="Pause" if self.playing else "Play")
        if self.playing:
            self._tick()

    def _tick(self):
        if not self.playing or not self.alive():
            return
        T = len(self.world[0])
        self.frame = (self.frame + 1) % T
        self.scale.set(self.frame)
        self.redraw()
        self.top.after(int(1000 / self.data["fps"]), self._tick)

    # mouse
    def _press(self, e):
        self._last = (e.x, e.y)
        self._down, self._dragged = (e.x, e.y), False

    def _release(self, e):
        """A click (no drag): pick the bone under the mouse."""
        if getattr(self, "_dragged", True):
            return
        hit = self.pick(e.x, e.y)
        if hit is None:
            return
        self.picked = hit
        self.redraw()
        if self.on_pick:
            self.on_pick(hit[0], self.data["names"][hit[1]])

    def project(self, pts):
        """(N, 3) world points -> (N, 2) widget pixels + (N,) depth in front of the camera, with the same camera
        and perspective as the view draws (gluPerspective 40 deg, gluLookAt with Z up)."""
        W, H = max(1, self.view.winfo_width()), max(1, self.view.winfo_height())
        cy, sy, cp, sp = np.cos(self.yaw), np.sin(self.yaw), np.cos(self.pitch), np.sin(self.pitch)
        eye = self.target + self.dist * np.array([sy * cp, -cy * cp, sp])
        fwd = self.target - eye
        fwd /= np.linalg.norm(fwd)
        side = np.cross(fwd, [0.0, 0.0, 1.0])
        side /= np.linalg.norm(side)
        up = np.cross(side, fwd)
        d = np.asarray(pts, float) - eye
        xc, yc, zc = d @ side, d @ up, d @ fwd
        fl = 1.0 / np.tan(np.radians(40.0) / 2)
        zs = np.maximum(zc, 1e-6)
        sx = (fl / (W / H) * xc / zs + 1) / 2 * W
        sy_ = (1 - fl * yc / zs) / 2 * H
        return np.stack([sx, sy_], 1), zc

    def pick(self, x, y, radius=14.0):
        """(actor index, bone index) of the drawn joint nearest to (x, y) within `radius` pixels (the closest to the
        camera when several are that near), or None."""
        if not self.world or self.view is None:
            return None
        f = self.frame
        best = None
        joints = sorted({i for i, _ in self.pairs} | {p for _, p in self.pairs})
        for ai in self.visible():
            wp = self.world[ai]
            P = wp[min(f, len(wp) - 1)][joints]
            scr, depth = self.project(P)
            dist = np.hypot(scr[:, 0] - x, scr[:, 1] - y)
            for n in np.where((dist <= radius) & (depth > 0))[0]:
                # the dot nearest the mouse on screen; dots within 3 px of each other: the one in front
                key = (int(dist[n] // 3), depth[n])
                if best is None or key < best[0]:
                    best = (key, ai, joints[n])
        return None if best is None else (best[1], best[2])

    def _orbit(self, e):
        if getattr(self, "_down", None) and abs(e.x - self._down[0]) + abs(e.y - self._down[1]) > 3:
            self._dragged = True
        if not getattr(self, "_dragged", True):
            return
        dx, dy = e.x - self._last[0], e.y - self._last[1]
        self._last = (e.x, e.y)
        self.yaw -= dx * 0.01
        self.pitch = float(np.clip(self.pitch + dy * 0.01, -1.3, 1.4))
        self.redraw()

    def _pan(self, e):
        dx, dy = e.x - self._last[0], e.y - self._last[1]
        self._last = (e.x, e.y)
        right = np.array([np.cos(self.yaw), np.sin(self.yaw), 0.0])
        self.target = self.target - right * dx * self.dist * 0.002 + np.array([0, 0, 1.0]) * dy * self.dist * 0.002
        self.redraw()

    def _zoom(self, e):
        self.dist = float(np.clip(self.dist * (0.9 if e.delta > 0 else 1.1), 40, 3000))
        self.redraw()
