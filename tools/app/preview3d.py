"""AR27 3D preview (Studio): see the animation, with the Studio's bone offsets and the Partners sliders applied live,
before exporting. Toggles: Skeleton, Meshes (the user's own Skyrim bodies, hands, feet and heads, found like
BodySlide does: gameres.py) and Textures; skinning.py makes the meshes follow the bones.

How it is fed: every Make run saves the animation as it is *before* the user's adjustments (pipeline ->
save_preview -> <work>/preview.npz). The preview re-applies, in the same order as the pipeline:
OStim scene: partner position -> keep bodies apart -> join hands -> Studio -> loop blend; Animation/OAR: Studio.
So what you see is what Make again exports."""
import os
import re

import numpy as np
import tkinter as tk
from tkinter import ttk
from scipy.spatial.transform import Rotation as R

import retarget as rt

COLORS = [(0.24, 0.78, 0.94), (0.85, 0.71, 0.35), (0.55, 0.85, 0.45), (0.9, 0.45, 0.6)]
RING_COLORS = [(0.93, 0.33, 0.31), (0.40, 0.85, 0.40), (0.35, 0.55, 1.00)]   # X red, Y green, Z blue
RING_HOT = (1.0, 0.85, 0.3)
RING_STEPS = 72
FLAT_RING = 0.5          # a ring this slanted (|cos| of axis vs view) drags in a straight line
WHOLE_BODY_RING = 42.0              # units (~60 cm) around the hips
WHOLE_BODY_ARROW, BONE_ARROW = 34.0, 14.0   # arrow lengths (units)
SKIN = [(0.80, 0.72, 0.66), (0.88, 0.76, 0.70), (0.78, 0.70, 0.62), (0.86, 0.74, 0.68)]   # untextured bodies


# ---------------- data: saved by the pipeline, re-applied here ----------------
def save_preview(path, names, parents, fps, actors, sexes, ua_cancel, kind, skeleton="", profile="human",
                 uncut=False):
    """actors: [(out_t (T, B, 3), out_q [B Rotation stacks])] before the user's adjustments. kind: 'scene' (OStim:
    the actors play together) or 'bodies' (Animation / OAR: the same person as male and female). uncut: the
    animation before Cut / Hold, which the view then applies live (2026-12-05)."""
    d = dict(names=np.array(names), parents=np.array(parents), fps=float(fps), n=len(actors),
             sexes=np.array(sexes), ua=np.array(ua_cancel, float), kind=kind, skeleton=str(skeleton or ""),
             profile=str(profile or "human"), uncut=bool(uncut))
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
                else "human", uncut=bool(z["uncut"]) if "uncut" in z else False)


def compute(data, job, rest, chain=None, rests=None):
    """World bone positions per actor (T, B, 3), with the job's Cut / Hold (when the data is uncut), partner and
    Studio settings applied. chain: (last poses of the clips before, first poses of the clips after) per actor
    (adjust.apply_chain), as the export lines them up. data["skels"] (characters on different skeletons, e.g. a person
    and a werewolf): [dict(names, parents)] per actor, rests their rest poses; each is computed on its own."""
    if data.get("skels"):
        return _compute_each(data, job, rests, chain)
    names, parents, fps = data["names"], data["parents"], data["fps"]
    acts = [(t.copy(), list(q)) for t, q in data["actors"]]
    _, _, rest_t, rest_q = rest
    import adjust
    if data.get("uncut") and adjust.length_on(job):
        acts = [adjust.apply_length(rt, names, parents, t, q, fps, job, rest=(rest_t, rest_q))[:2] for t, q in acts]
    if data["kind"] == "scene" and len(acts) > 1 and not data.get("authored"):   # (imported characters: as made)
        adjust.apply_partner(rt, names, parents, acts, fps, job)
        if job.get("partner_spacing", True):
            rt.partner_spacing(names, parents, acts, fps)
        if job.get("partner_hands", True):
            rt.partner_hands(names, parents, acts, rest_t, rest_q, data["ua"])
    for i, (t, q) in enumerate(acts):
        a = i if data["kind"] == "scene" else 0
        adjust.apply_studio(rt, names, parents, t, q, rest_t, rest_q, job, a, data["ua"][i], fps)
    lb = adjust.loop_frames(job, fps)
    if lb > 0:
        acts = [rt.blend_to_start(q, t, lb)[::-1] for t, q in acts]
    if chain and (chain[0] or chain[1]):
        if data["kind"] == "scene":
            adjust.apply_chain(rt, names, parents, acts, fps, job, chain[0], chain[1])
        else:                                       # one person in several bodies: each lines up the same way
            for i in range(len(acts)):
                one = [acts[i]]
                adjust.apply_chain(rt, names, parents, one, fps, job, chain[0][:1], chain[1][:1])
                acts[i] = one[0]
    return [rt.fk_world(names, parents, t, q) for t, q in acts]


def _compute_each(data, job, rests, chain=None):
    """compute() for actors on their own skeletons (imported characters: no partner corrections, as made)."""
    import adjust
    fps, out = data["fps"], []
    for i, (t, q) in enumerate(data["actors"]):
        sk = data["skels"][i]
        names, parents = sk["names"], sk["parents"]
        _, _, rest_t, rest_q = rests[i]
        t, q = t.copy(), list(q)
        if data.get("uncut") and adjust.length_on(job):
            t, q = adjust.apply_length(rt, names, parents, t, q, fps, job, rest=(rest_t, rest_q))[:2]
        adjust.apply_studio(rt, names, parents, t, q, rest_t, rest_q, job, i, data["ua"][i], fps)
        lb = adjust.loop_frames(job, fps)
        if lb > 0:
            q, t = rt.blend_to_start(q, t, lb)
        if chain and (chain[0] or chain[1]):
            one = [(t, q)]
            adjust.apply_chain(rt, names, parents, one, fps, job, chain[0][i:i + 1] or [None],
                               chain[1][i:i + 1] or [None])
            t, q = one[0]
        out.append(rt.fk_world(names, parents, t, q))
    return out


def extra_bones(names, parents):
    """(child, parent) pairs of the bones FAB doesn't drive (rt.STUDIO_EXTRA: skirt, weapons, wings, belly ...), drawn
    and clickable when "All bones" is ticked."""
    ex = set(rt.STUDIO_EXTRA)
    return [(i, int(p)) for i, (n, p) in enumerate(zip(names, parents)) if int(p) >= 0 and n in ex]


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
                    sk = o.sk(ai)
                    GL.glLineWidth(3.0)
                    GL.glColor3f(*col)
                    GL.glBegin(GL.GL_LINES)
                    for i, p in sk["pairs"]:
                        GL.glVertex3f(*P[p])
                        GL.glVertex3f(*P[i])
                    GL.glEnd()
                    GL.glPointSize(5.0)
                    GL.glColor3f(1, 1, 1)
                    GL.glBegin(GL.GL_POINTS)
                    for i, _ in sk["pairs"]:
                        GL.glVertex3f(*P[i])
                    GL.glEnd()
                    if o.all_bones.get() and sk["xpairs"]:     # All bones: the extra bones in violet
                        GL.glLineWidth(2.0)
                        GL.glColor3f(0.78, 0.55, 1.0)
                        GL.glBegin(GL.GL_LINES)
                        for i, p in sk["xpairs"]:
                            GL.glVertex3f(*P[p])
                            GL.glVertex3f(*P[i])
                        GL.glEnd()
                        GL.glPointSize(6.0)
                        GL.glBegin(GL.GL_POINTS)
                        for i, _ in sk["xpairs"]:
                            GL.glVertex3f(*P[i])
                        GL.glEnd()
                self._draw_pick(o, f)
                GL.glEnable(GL.GL_DEPTH_TEST)

            def _draw_rings(self, o):
                """The rotation rings (gizmo): red X, green Y, blue Z around the whole body or the picked bone; the
                one under the mouse or being dragged in gold. Drawn on top of everything. Arrows mode: three move
                arrows instead."""
                g = o.gz_geom()
                if g is None:
                    return
                GL.glDisable(GL.GL_DEPTH_TEST)
                hot = o._gzd["k"] if o._gzd else o._gz_hover
                if g["mode"] == "arrows":
                    for k in range(3):
                        a, b = o.arrow_ends(g, k)
                        col = RING_HOT if k == hot else RING_COLORS[k]
                        GL.glLineWidth(5.0 if k == hot else 3.0)
                        GL.glColor3f(*col)
                        GL.glBegin(GL.GL_LINES)
                        GL.glVertex3f(*a)
                        GL.glVertex3f(*b)
                        GL.glEnd()
                        GL.glPointSize(14.0 if k == hot else 11.0)
                        GL.glBegin(GL.GL_POINTS)
                        GL.glVertex3f(*b)
                        GL.glEnd()
                    GL.glPointSize(8.0)
                    GL.glColor3f(1, 1, 1)
                    GL.glBegin(GL.GL_POINTS)
                    GL.glVertex3f(*g["pivot"])
                    GL.glEnd()
                    GL.glEnable(GL.GL_DEPTH_TEST)
                    return
                for k in range(3):
                    pts = o.ring_points(g, k)
                    GL.glLineWidth(4.0 if k == hot else 2.5)
                    GL.glColor3f(*(RING_HOT if k == hot else RING_COLORS[k]))
                    if g.get("sway"):                      # sway rings: dashed
                        GL.glBegin(GL.GL_LINES)
                        for i in range(0, len(pts) - 1, 4):
                            GL.glVertex3f(*pts[i])
                            GL.glVertex3f(*pts[i + 2])
                        GL.glEnd()
                    else:
                        GL.glBegin(GL.GL_LINE_LOOP)
                        for p in pts:
                            GL.glVertex3f(*p)
                        GL.glEnd()
                GL.glPointSize(8.0)
                GL.glColor3f(1, 1, 1)
                GL.glBegin(GL.GL_POINTS)
                GL.glVertex3f(*g["pivot"])
                GL.glEnd()
                GL.glEnable(GL.GL_DEPTH_TEST)

            def _draw_pick(self, o, f):
                self._draw_pick_dot(o, f)
                self._draw_rings(o)

            def _draw_pick_dot(self, o, f):
                """The bone picked with a click: a big gold dot (on top of everything)."""
                dots = [(ai, o.sk(ai)["idx"].get(bn)) for ai, bn in o.sel if bn and ai < len(o.world)]
                if o.sel_mode.get() == "person" and len(o.sel) > 1:     # several people: a dot on each one's hips
                    dots = [(ai, o.sk(ai)["idx"].get("NPC Pelvis [Pelv]")) for ai, _b in o.sel if ai < len(o.world)]
                dots = [(ai, b) for ai, b in dots if b is not None]
                if not dots:
                    return
                GL.glDisable(GL.GL_DEPTH_TEST)
                GL.glPointSize(13.0)
                GL.glColor3f(0.85, 0.71, 0.35)
                GL.glBegin(GL.GL_POINTS)
                for ai, b in dots:
                    wp = o.world[ai]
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


# hover help for every control in the 3D view (request, 2026-12-06: "little text describers for each button that pops
# up if you hover over a button and says what it does"), by the control's text; entries by their variable (below)
TIPS = {
    "Play": "Play or pause the animation. Drag the timeline under it to go to any moment (scrubbing).",
    "Skeleton": "Show the bones as lines and dots. Click a dot to pick that bone.",
    "Meshes": "Show the bodies, read from your own game (set Game folders... first).",
    "Textures": "Show the bodies with their skin textures (a little darker than in game).",
    "male": "Show this version of the animation.",
    "female": "Show this version of the animation.",
    "werewolf": "Show the werewolf's body.",
    "werebear": "Show the werebear's body (it uses the werewolf's animations).",
    "Rings": "Red / green / blue rings: drag one to TURN the whole body, or the bone you clicked.",
    "Arrows": "Red / green / blue arrows: drag one to MOVE the whole body, or the knee, foot, hand, elbow, "
              "shoulder or head you clicked (in cm).",
    "Sway": "Dashed rings: drag one and the bone swings gently back and forth (a nod, a head turning, a foot tap). "
            "Set how fast in the row below.",
    "Person": "A click picks a whole person: the rings turn them, the arrows move them.",
    "Bones": "A click picks one bone (a white dot).",
    "Chain": "A click picks a bone and everything below it (a whole arm, a hand's fingers, a wing): one drag "
             "curls them all.",
    "All bones": "Also show (in violet) and pose the bones the video doesn't move: skirts, weapons, the eye, "
                 "wings, belly.",
    "Own hips": "Several people picked: each turns where they stand.",
    "Group": "Several people picked: they turn together, round the point between them.",
    "+ New range from here": "Start a time range at this moment (to the end of the clip). From then on your "
                             "drags change only that range; the start of the clip stays as it was.",
    "Start here": "Move the start of the selected range to the moment you're on.",
    "End here": "Move the end of the selected range to the moment you're on.",
    "Remove": "Delete the selected time range (and its changes).",
    "+ Pose key here": "Make a pose key at this moment: pose the bones, then Ease in from... says when the move "
                       "starts. AR27 fills in the motion.",
    "Ease in from...": "Type when the move to this key's pose starts (in seconds). AR27 fills in a smooth, "
                       "natural motion up to the key.",
    "Undo": "Take back the last change (Ctrl+Z).",
    "Redo": "Put back what Undo took away (Ctrl+Y).",
    "Cut before here": "Cut off everything BEFORE this moment: the animation now starts here. Uncut brings it back.",
    "Cut after here": "Cut off everything AFTER this moment: the animation now ends here. Uncut brings it back.",
    "Uncut": "Bring back the whole clip (undo both cuts).",
    "breathe": "While a pose is held, the chest rises and falls gently, so it doesn't look like a statue.",
    "Continue from...": "Pick the animation that plays BEFORE this one (one file per actor): this one then starts "
                        "exactly where that one ends.",
    "Lead into...": "Pick the animation that plays AFTER this one (one file per actor): this one then ends exactly "
                    "where that one starts.",
    "Clear": "Unchain: this animation no longer starts or ends where another one does.",
    "Game folders...": "Where your Skyrim Data folder is (and Mod Organizer 2's mods folder and profile): needed "
                       "for the bodies, textures and beast skeletons. Nolvus is found by itself.",
}
VAR_TIPS = {
    "sway_every": "How long one swing there and back takes, in seconds (3 if empty).",
    "sway_off": "Start the swing this many seconds later, so two people (or a head and a hand) don't move in step.",
    "adj_fade": "How gently the range eases in and out, in seconds. Press Enter to apply.",
    "key_natural": "0 = smooth but mechanical. Higher = like a person: the body leads, the hands follow a moment "
                   "later, with a small settle. Press Enter to apply.",
    "hold_start": "Hold the first pose this many seconds before the motion starts (a longer animation).",
    "hold_end": "Hold the last pose this many seconds after the motion ends (for a camera pan).",
    "chain_blend": "How many seconds the join blends from the other animation's pose into this one's own motion.",
}


class PreviewWindow:
    """Toplevel: 3D view, timeline, play; refresh(job) re-applies the adjustments (called by the main window)."""

    def __init__(self, root, data, rest, job, colors=None, title="AR27 3D preview", on_pick=None, on_rotate=None,
                 on_adjust=None, length_vars=None, chain_poses=None):
        self.data, self.rest = data, rest
        # chaining (request, 2026-12-05): chain_poses(job) -> (poses before, poses after) or None, read by the main
        # window; the view lines the clip up exactly as the export does
        self.chain_poses = chain_poses
        # what the rings / arrows change (request, 2026-12-05: "choose between the whole scene or individual segments in
        # time"): the Studio's adjustments. on_adjust(action, value): "select" index (-1 = whole clip), "new" time s,
        # "set" (start | end | fade, seconds), "remove" None. The main window answers with show_adjust().
        self.on_adjust = on_adjust
        self._adj_sel = -1
        # Cut / Hold live in the view (request, 2026-12-05): the main window's tk variables (cut_start, cut_end,
        # hold_start, hold_end, hold_breathe), shared, so a change here is the job's setting
        self.length_vars = length_vars
        self.on_pick = on_pick            # on_pick(actor index, bone name): a bone was clicked (the Studio jumps to it)
        # rings (request, 2026-12-05): on_rotate(actor index, Studio row, axis 0-2, degrees since the drag began, phase
        # "start" / "move" / "end") -> the value now shown (or None). The Studio row: rt.STUDIO_TURN (whole body) or
        # a bone with a Studio row.
        self.on_rotate = on_rotate
        self.rings = tk.BooleanVar(value=on_rotate is not None)
        # arrows (request, 2026-12-05): move the whole body (NPC COM row) or a knee / foot / elbow / hand / shoulder /
        # head ("<bone> (move)" rows), cm, through the same on_rotate callback. Rings and Arrows: one at a time.
        self.arrows = tk.BooleanVar(value=False)
        # sway (request, 2026-12-05): a second set of rings (dashed) for repeating motion: the drag sets how far the bone
        # swings back and forth ("<row> (sway)" rows); the Sway row below sets every ___ s / offset ___ s.
        self.sway = tk.BooleanVar(value=False)
        self.sway_every = tk.StringVar(value="3")
        self.sway_off = tk.StringVar(value="0")
        self.gz = [0, None]               # [actor, clicked bone name]; None = the whole body (the last one picked)
        # selection (request, 2026-12-05): "Whole person" or "Bones"; Ctrl+click adds / removes. sel = [(actor, bone name
        # or None = the whole person)], the last one is gz. A drag changes every selected row by the same amount.
        self.sel_mode = tk.StringVar(value="bones")
        # All bones (request, 2026-12-05): the bones FAB doesn't drive (skirt, weapons, eye, wings, belly ...), shown and
        # posable when ticked; Select "Chain" picks a bone and everything below it (a wing, a skirt panel, fingers)
        self.all_bones = tk.BooleanVar(value=False)
        self._job = None
        self.sel = [(0, None)]
        # several whole people on the rings (request, 2026-12-05): each about its own hips, or the group about the point
        # between them (each turns, and its NPC COM row moves it round that point)
        self.turn_about = tk.StringVar(value="own")
        self._gzd, self._gz_hover = None, None
        names, parents, _rt, rest_q = rest
        self._rest_w = [None] * len(names)       # rest-pose world rotations (the Studio's axes for each bone)
        for i in range(len(names)):
            self._rest_w[i] = rest_q[i] if parents[i] < 0 else self._rest_w[parents[i]] * rest_q[i]
        self._idx = {n: i for i, n in enumerate(data["names"])}
        self.picked = None                # (actor index, bone index) shown in gold
        self.top = tk.Toplevel(root)
        self.top.title(title)
        sw, sh = self.top.winfo_screenwidth(), self.top.winfo_screenheight()
        self.top.geometry(f"{min(1100, sw - 40)}x{min(920, sh - 80)}")     # every row fits (2026-12-06)
        self.top.configure(bg="#0b0f14")
        # the rows under the view (request, 2026-12-06: "maybe a scroll bar at the bottom of the preview section ... an up
        # and down scroll bar as well with a word wrap style setup"): one panel at the bottom; its rows wrap onto the
        # next line when the window is narrow (_flow), and it scrolls up and down when it is taller than the room left
        # under the view (the view keeps at least VIEW_MIN pixels)
        outer = tk.Frame(self.top, bg="#0b0f14")
        outer.pack(side="bottom", fill="x")
        cv = tk.Canvas(outer, bg="#0b0f14", highlightthickness=0, height=10)
        ys = ttk.Scrollbar(outer, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=ys.set)
        cv.pack(side="left", fill="x", expand=True)
        self.ctl = tk.Frame(cv, bg="#0b0f14")
        self._ctl_win = cv.create_window(0, 0, window=self.ctl, anchor="nw")
        self._ctl_cv, self._ctl_ys, self._ys_on, self._flow_bars, self._flow_after = cv, ys, False, [], None
        self.ctl.bind("<Configure>", lambda _e: self._panel_fit())
        cv.bind("<Configure>", lambda _e: self._flow_soon())
        self.top.bind("<Configure>", lambda e: self._panel_fit() if e.widget is self.top else None, add="+")
        cv.bind("<Enter>", lambda _e: self.top.bind_all("<MouseWheel>", self._panel_wheel))
        cv.bind("<Leave>", lambda _e: self.top.unbind_all("<MouseWheel>"))
        self.world, self.frame, self.playing = None, 0, False
        self.pairs = drawn_bones(data["names"], data["parents"])
        self.xpairs = extra_bones(data["names"], data["parents"])
        self._skels = None
        if data.get("skels"):                  # characters on different skeletons: one each (request, 2026-12-07:
            self._set_skels()                  # "If they can't see the characters bodies, they can't edit them.")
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
        bar = ttk.Frame(self.ctl)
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
        self.marks = tk.Canvas(tl, height=9, bg="#0b0f14", highlightthickness=0)   # the Studio's time ranges
        self.marks.pack(fill="x")
        self.marks.bind("<Configure>", lambda _e: self._draw_marks())
        self._ranges = []
        self.lbl = ttk.Label(bar, text="", width=24)
        self.lbl.pack(side="left")
        if data["kind"] == "bodies":
            for i, sx in enumerate(data["sexes"]):
                ttk.Radiobutton(bar, text=sx, value=str(i), variable=self.show,
                                command=self.redraw).pack(side="left", padx=2)
        bar2 = ttk.Frame(self.ctl)
        bar2.pack(fill="x", padx=8, pady=(0, 4))
        ttk.Label(bar2, text="Show:").pack(side="left")
        for var, text in ((self.show_skel, "Skeleton"), (self.show_mesh, "Meshes"), (self.show_tex, "Textures")):
            ttk.Checkbutton(bar2, text=text, variable=var, command=lambda t=text: self._toggled(t)).pack(
                side="left", padx=6)
        alts = {"werewolf": ("werewolf", "werebear"), "vampirelord": ("male", "female")}.get(data.get("profile"))
        if alts:
            ttk.Label(bar2, text="Body:").pack(side="left", padx=(12, 2))
            for i, a in enumerate(alts):
                ttk.Radiobutton(bar2, text=a, value="" if i == 0 else a, variable=self.variant,
                                command=self._variant_changed).pack(side="left", padx=2)
        if on_rotate is not None:
            ttk.Checkbutton(bar2, text="Rings", variable=self.rings, command=lambda: self._gizmo("rings")).pack(
                side="left", padx=(12, 2))
            ttk.Checkbutton(bar2, text="Arrows", variable=self.arrows, command=lambda: self._gizmo("arrows")).pack(
                side="left", padx=2)
            ttk.Checkbutton(bar2, text="Sway", variable=self.sway, command=lambda: self._gizmo("sway")).pack(
                side="left", padx=2)
            self._bar2 = bar2
            self.sway_bar = ttk.Frame(self.ctl)        # shown under bar2 while Sway is on
            ttk.Label(self.sway_bar, text="Sway (dashed rings: drag = how far it swings back and forth):").pack(
                side="left")
            ttk.Label(self.sway_bar, text="every").pack(side="left", padx=(8, 2))
            for var, w in ((self.sway_every, None), (self.sway_off, None)):
                en = ttk.Entry(self.sway_bar, textvariable=var, width=5)
                en.pack(side="left")
                en.bind("<Return>", lambda _e: self._sway_timing_done())
                en.bind("<FocusOut>", lambda _e: self._sway_timing_done())
                ttk.Label(self.sway_bar, text="s" if var is self.sway_every else "s (start the swing later)").pack(
                    side="left", padx=(2, 0))
                if var is self.sway_every:
                    ttk.Label(self.sway_bar, text="offset").pack(side="left", padx=(10, 2))
            ttk.Label(bar2, text="Select:").pack(side="left", padx=(10, 2))
            for val, text in (("person", "Person"), ("bones", "Bones"), ("chain", "Chain")):
                ttk.Radiobutton(bar2, text=text, value=val, variable=self.sel_mode,
                                command=self._sel_mode_changed).pack(side="left", padx=2)
            ttk.Checkbutton(bar2, text="All bones", variable=self.all_bones, command=self._all_bones_toggled).pack(
                side="left", padx=(8, 2))
            ttk.Label(bar2, text="Turn about:").pack(side="left", padx=(10, 2))
            for val, text in (("own", "Own hips"), ("group", "Group")):
                ttk.Radiobutton(bar2, text=text, value=val, variable=self.turn_about,
                                command=self.redraw).pack(side="left", padx=2)
        if on_rotate is not None and on_adjust is not None:
            bar3 = ttk.Frame(self.ctl)
            bar3.pack(fill="x", padx=8, pady=(0, 4))
            ttk.Label(bar3, text="Edits apply to:").pack(side="left")
            self.adj_combo = ttk.Combobox(bar3, state="readonly", width=24, values=["Whole clip"])
            self.adj_combo.current(0)
            self.adj_combo.pack(side="left", padx=4)
            self.adj_combo.bind("<<ComboboxSelected>>",
                                lambda _e: self.on_adjust("select", self.adj_combo.current() - 1))
            ttk.Button(bar3, text="+ New range from here",
                       command=lambda: self.on_adjust("new", self.now())).pack(side="left", padx=2)
            self.adj_widgets = []
            for key, text in (("start", "Start here"), ("end", "End here")):
                b = ttk.Button(bar3, text=text, command=lambda k=key: self.on_adjust("set", (k, self.now())))
                b.pack(side="left", padx=2)
                self.adj_widgets.append(b)
            ttk.Label(bar3, text="Fade").pack(side="left", padx=(8, 2))
            self.adj_fade = tk.StringVar(value="")
            e = ttk.Entry(bar3, textvariable=self.adj_fade, width=5)
            e.pack(side="left")
            ttk.Label(bar3, text="s").pack(side="left", padx=(2, 6))
            e.bind("<Return>", lambda _e: self._adj_fade_done())
            e.bind("<FocusOut>", lambda _e: self._adj_fade_done())
            self.adj_widgets.append(e)
            b = ttk.Button(bar3, text="Remove", command=lambda: self.on_adjust("remove", None))
            b.pack(side="left", padx=2)
            self.adj_widgets.append(b)
            # pose keys (request, 2026-12-05): pose the bones at a moment, say when the move starts, AR27 fills it in
            bar5 = ttk.Frame(self.ctl)
            bar5.pack(fill="x", padx=8, pady=(0, 4))
            ttk.Label(bar5, text="Pose keys:").pack(side="left")
            ttk.Button(bar5, text="+ Pose key here", command=lambda: self.on_adjust("key", self.now())).pack(
                side="left", padx=2)
            ttk.Button(bar5, text="Ease in from...", command=self._ease_in).pack(side="left", padx=2)
            ttk.Label(bar5, text="Natural").pack(side="left", padx=(10, 2))
            self.key_natural = tk.StringVar(value="")
            self.key_nat_entry = ttk.Entry(bar5, textvariable=self.key_natural, width=4, state="disabled")
            self.key_nat_entry.pack(side="left")
            self.key_nat_entry.bind("<Return>", lambda _e: self._natural_done())
            self.key_nat_entry.bind("<FocusOut>", lambda _e: self._natural_done())
            ttk.Label(bar5, text="%  (0 = mechanical; more: the body leads, the hands follow)",
                      foreground="#8b97a5").pack(side="left", padx=(2, 0))
            # Undo / Redo (request, 2026-12-05): also Ctrl+Z / Ctrl+Y anywhere in AR27
            ttk.Button(bar5, text="Redo", command=lambda: self.on_adjust("redo", None)).pack(side="right", padx=2)
            ttk.Button(bar5, text="Undo", command=lambda: self.on_adjust("undo", None)).pack(side="right", padx=2)
        if on_adjust is not None and length_vars is not None:
            bar4 = ttk.Frame(self.ctl)
            bar4.pack(fill="x", padx=8, pady=(0, 4))
            ttk.Label(bar4, text="Length:").pack(side="left")
            for key, text in (("start", "Cut before here"), ("end", "Cut after here")):
                ttk.Button(bar4, text=text, command=lambda k=key: self.on_adjust("cut", (k, self.now()))).pack(
                    side="left", padx=2)
            ttk.Button(bar4, text="Uncut", command=lambda: self.on_adjust("uncut", None)).pack(side="left", padx=2)
            ttk.Label(bar4, text="Hold first").pack(side="left", padx=(12, 2))
            ttk.Entry(bar4, textvariable=length_vars["hold_start"], width=5).pack(side="left")
            ttk.Label(bar4, text="last").pack(side="left", padx=(6, 2))
            ttk.Entry(bar4, textvariable=length_vars["hold_end"], width=5).pack(side="left")
            ttk.Label(bar4, text="s").pack(side="left", padx=(2, 6))
            ttk.Checkbutton(bar4, text="breathe", variable=length_vars["hold_breathe"]).pack(side="left")
            if "back_to_start" in length_vars:
                from tips import Tooltip, BACK_TIP
                bts = ttk.Checkbutton(bar4, text="Back to start", variable=length_vars["back_to_start"])
                bts.pack(side="left", padx=(6, 0))
                Tooltip(bts, BACK_TIP)
            # a held last pose turns the loop blend off (adjust.loop_frames): say so where the hold is set
            lb_note = ttk.Label(bar4, text="", foreground="#8b97a5")
            lb_note.pack(side="left", padx=8)

            def _lb_note(*_a):
                held = False
                for k in ("hold_end", "cut_end"):             # a held or cut end: no blend back to the start
                    try:
                        held = held or float(length_vars[k].get() or 0) > 0
                    except (ValueError, tk.TclError):
                        pass
                back = "back_to_start" in length_vars and bool(length_vars["back_to_start"].get())
                if lb_note.winfo_exists():
                    lb_note.config(text="(the end eases back to the start pose)" if back else
                                   "(loop blend off: the end stays put)" if held else "")
            lb_traces = [(k, length_vars[k].trace_add("write", _lb_note))
                         for k in ("hold_end", "cut_end", "back_to_start") if k in length_vars]
            lb_note.bind("<Destroy>", lambda _e: [length_vars[k].trace_remove("write", tr) for k, tr in lb_traces])
            _lb_note()
            if not data.get("uncut"):
                ttk.Label(bar4, text="(this view: Make again to see changes)", foreground="#8b97a5").pack(
                    side="left", padx=8)
        # chaining + where the bone is (request, 2026-12-05: "exact coordinates of all bones with a zero, zero, zero
        # being at the middle of the scene on the ground ... show the coordinate somewhere while they are working")
        bar6 = ttk.Frame(self.ctl)
        bar6.pack(fill="x", padx=8, pady=(0, 4))
        if on_adjust is not None and length_vars is not None and "chain_from" in length_vars:
            ttk.Label(bar6, text="Chain:").pack(side="left")
            for key, text in (("chain_from", "Continue from..."), ("chain_into", "Lead into..."),
                              ("chain_clear", "Clear")):
                ttk.Button(bar6, text=text, command=lambda k=key: self.on_adjust(k, None)).pack(side="left", padx=2)
            if "chain_blend" in length_vars:
                ttk.Label(bar6, text="ease").pack(side="left", padx=(8, 2))
                ttk.Entry(bar6, textvariable=length_vars["chain_blend"], width=4).pack(side="left")
                ttk.Label(bar6, text="s").pack(side="left", padx=(2, 0))
            self.chain_lbl = ttk.Label(bar6, text="", foreground="#8b97a5")
            self.chain_lbl.pack(side="left", padx=6)

            def _chain_note(*_a):
                if not self.chain_lbl.winfo_exists():
                    return
                nm = lambda k: ", ".join(os.path.basename(p) for p in (length_vars[k].get() or "").split("|") if p)
                a, b = nm("chain_from"), nm("chain_into")
                self.chain_lbl.config(text=" | ".join(x for x in ((f"after {a}" if a else ""),
                                                                  (f"before {b}" if b else "")) if x)
                                      or "(not chained)")
            traces = [(k, length_vars[k].trace_add("write", _chain_note)) for k in ("chain_from", "chain_into")]
            self.chain_lbl.bind("<Destroy>", lambda _e: [length_vars[k].trace_remove("write", tr) for k, tr in traces])
            _chain_note()
        self.coord_lbl = ttk.Label(bar6, text="", foreground="#d9b45a", font=("Consolas", 9), width=62)
        self.coord_lbl.pack(side="right")
        # messages on their own line (the rows above are full at the window's usual width)
        msg = ttk.Frame(self.ctl)
        msg.pack(fill="x", padx=8, pady=(0, 2))
        ttk.Button(msg, text="Game folders...", command=self._settings).pack(side="right")
        self.adj_info = ttk.Label(msg, text="", foreground="#d9b45a")
        self.adj_info.pack(side="left")
        self.status = ttk.Label(msg, text="", foreground="#8b97a5")
        self.status.pack(side="left", padx=12)
        names = {str(v): k for k, v in (("sway_every", self.sway_every), ("sway_off", self.sway_off))}
        for k in ("adj_fade", "key_natural"):
            if hasattr(self, k):
                names[str(getattr(self, k))] = k
        for k, v in (length_vars or {}).items():
            names[str(v)] = k
        from tips import add_tips
        add_tips(self.ctl, TIPS, VAR_TIPS, names)
        if hasattr(self, "adj_combo"):
            from tips import Tooltip
            Tooltip(self.adj_combo, "What your ring and arrow drags change: the whole clip, or one time range "
                                    "(the gold marks under the timeline). The same list as the Studio's Adjustment.")
        hint = ("Rings: drag red (X), green (Y) or blue (Z) to turn  |  Arrows: drag one to move (red: sideways, green: "
                "forward / back, blue: up / down)  |  Sway (dashed rings): drag = how far it swings back and forth  |  "
                "wheel over a ring or arrow: 1 per notch, Shift 5  |  Select Person: click a person; Bones: a bone; Chain: a bone and all below it  |  All bones: the "
                "bones the video doesn't move (violet)  |  Gold numbers: where the picked bone is, cm from the scene "
                "centre on the floor (X right, Y forward, Z up)  |  Chain: start where another animation ends, or end "
                "where one starts  |  "
                "Ctrl+click: add or remove more  |  Turn people about: each one's own hips, or the group's centre  |  "
                "click empty space: the whole person  |  drag elsewhere: look "
                "around  |  middle- or right-drag: pan (up / down, side to side)  |  wheel elsewhere: zoom"
                if on_rotate is not None else
                "Click a bone: the Studio jumps to it  |  drag: turn  |  middle- or right-drag: move  |  wheel: zoom  |  Studio "
                "and Partners sliders update this view")
        self._hint = ttk.Label(self.ctl, text=hint, foreground="#8b97a5", background="#0b0f14", wraplength=980,
                               justify="left")
        self._hint.pack(anchor="w", padx=8, pady=(0, 6))
        self._flow_setup()
        if self.view is not None:
            v = self.view
            v.bind("<ButtonPress-1>", self._press)
            v.bind("<B1-Motion>", self._orbit)
            v.bind("<ButtonRelease-1>", self._release)
            v.bind("<ButtonPress-3>", self._press)
            v.bind("<B3-Motion>", self._pan)
            v.bind("<ButtonPress-2>", self._press)      # middle button held: pan, like NifSkope (request, 2026-12-05)
            v.bind("<B2-Motion>", self._pan)
            v.bind("<MouseWheel>", self._zoom)
            v.bind("<Motion>", self._hover)
        self.refresh(job, recenter=True)

    # the bottom panel: rows that wrap, scrolled up and down
    VIEW_MIN = 300                       # pixels the 3D view keeps; the panel scrolls below that

    @property
    def _linespace(self):
        import tkinter.font as tkfont
        try:
            return tkfont.nametofont("TkDefaultFont").metrics("linespace")
        except tk.TclError:
            return 16

    def _flow_setup(self):
        """Turn every row of buttons under the timeline into a wrapping row: its widgets are placed left to right
        and continue on the next line when the window is narrower (like word wrap)."""
        rows = [w for w in self.ctl.winfo_children() if isinstance(w, ttk.Frame)][1:]      # not the timeline
        for bar in rows:
            kids = bar.pack_slaves()
            left, right = [], []
            for w in kids:
                info = w.pack_info()
                px = [int(float(x)) for x in re.findall(r"-?[0-9.]+", str(info.get("padx", 0)))] or [0]
                (right if info.get("side") == "right" else left).append((w, px[0], px[-1]))
                w.pack_forget()
            items = left + right[::-1]                     # right-packed ones read left to right at the end
            items.sort(key=lambda it: it[0] is self.status)    # the messages: last, on a line of their own
            for w, _a, _b in items:
                w.bind("<Configure>", lambda _e: self._flow_soon(), add="+")
            bar.pack_propagate(False)
            self._flow_bars.append((bar, items))
        self._flow()

    def _flow_soon(self):
        if self._flow_after is None:
            self._flow_after = self.top.after_idle(self._flow)

    def _flow(self):
        self._flow_after = None
        if not self.alive():
            return
        avail = max(200, self._ctl_cv.winfo_width() - 16)
        self._ctl_cv.itemconfigure(self._ctl_win, width=avail + 16)
        for bar, items in self._flow_bars:
            lines, line, x = [], [], 0
            for w, pa, pb in items:
                if w is getattr(self, "chain_lbl", None):
                    w.configure(wraplength=max(150, avail - 40))   # a long name wraps inside its own label
                if w is self.status:                       # its own line, room for two lines of text, so a longer
                    w.configure(wraplength=max(150, avail - pa))   # message never resizes the panel (or the view)
                    if line:
                        lines.append(line)
                        line, x = [], 0
                rw = w.winfo_reqwidth()
                if line and x + pa + rw > avail:
                    lines.append(line)
                    line, x = [], 0
                line.append((w, x + pa))
                x += pa + rw + pb
            lines.append(line)
            y = lh = 0
            for i, line in enumerate(lines):
                if i:
                    y += lh + 3
                lh = max([w.winfo_reqheight() for w, _x in line] or [0])
                if any(w is self.status for w, _x in line):
                    lh = max(lh, 2 * self._linespace + 2)
                for w, wx in line:                         # centred on the line, as the packed rows were
                    w.place(x=wx, y=y + (lh - w.winfo_reqheight()) // 2)
            if int(float(str(bar.cget("height")) or 0)) != y + lh or int(float(str(bar.cget("width")) or 0)) != avail:
                bar.configure(width=avail, height=y + lh)
        self._hint.configure(wraplength=avail)
        self._panel_fit()

    def _panel_fit(self):
        """The panel as tall as its rows, but never squeezing the view under VIEW_MIN: then it scrolls."""
        if not self.alive():
            return
        cv = self._ctl_cv
        h = self.ctl.winfo_reqheight()
        room = max(80, self.top.winfo_height() - self.VIEW_MIN)
        want = min(h, room) if self.top.winfo_height() > 1 else h
        if int(float(str(cv.cget("height")))) != want:
            cv.configure(height=want)
        cv.configure(scrollregion=(0, 0, cv.winfo_width(), h))
        need = h > want + 2
        if need != self._ys_on:
            self._ys_on = need
            if need:
                self._ctl_ys.pack(side="right", fill="y", before=cv)
            else:
                self._ctl_ys.pack_forget()
                cv.yview_moveto(0)

    def _panel_wheel(self, e):
        if self._ys_on:
            self._ctl_cv.yview_scroll(-1 if e.delta > 0 else 1, "units")

    # meshes
    def _all_bones_toggled(self):
        """All bones on: bones 99-115 join the view (rest pose until posed) and every extra bone can be clicked."""
        if self.all_bones.get():
            self._extend_full()
            if self._job is not None:
                self.refresh(self._job)
            self.status.config(text="All bones: the violet bones are the ones the video doesn't move (skirt, weapons, "
                                    "eye, wings, belly ...). Click one to pose it; Select Chain picks a whole chain.")
        else:
            self.sel = [it for it in self.sel if it[1] not in set(rt.STUDIO_EXTRA)] or [(self.gz[0], None)]
            self.gz = list(self.sel[-1])
        self._gz_hover = None
        self.redraw()

    def _set_skels(self):
        """Each actor's skeleton (data["skels"]): names, parents, rest pose, bone index, drawn bones, rest rotations."""
        import pipeline
        out, rests = [], {}
        for sk in self.data["skels"]:
            path = sk.get("skeleton") or pipeline.load_config()["skeleton_xml"]
            full = len(sk["names"]) > rt.N_TRACKS
            if (path, full) not in rests:
                rests[(path, full)] = rt.load_skeleton_rest(path, full=full)
            rest = rests[(path, full)]
            rn, rp, _rt, rq = rest
            rw = [None] * len(rn)
            for i in range(len(rn)):
                rw[i] = rq[i] if rp[i] < 0 else rw[rp[i]] * rq[i]
            out.append(dict(sk, rest=rest, rest_w=rw, idx={n: i for i, n in enumerate(sk["names"])},
                            pairs=drawn_bones(sk["names"], sk["parents"]), xpairs=extra_bones(sk["names"], sk["parents"])))
        self._skels = out

    def sk(self, ai):
        """Actor ai's skeleton: dict(names, parents, rest, rest_w, idx, pairs, xpairs) (shared unless data["skels"])."""
        if self._skels:
            return self._skels[min(ai, len(self._skels) - 1)]
        return dict(names=self.data["names"], parents=self.data["parents"], rest=self.rest, rest_w=self._rest_w,
                    idx=self._idx, pairs=self.pairs, xpairs=self.xpairs, profile=self.data.get("profile", "human"),
                    skeleton=self.data.get("skeleton", ""))

    def _extend_full(self):
        """The data on 116 bones (human skeleton only; no change for others or when already there)."""
        if self._skels:                                  # per actor: the human ones
            import pipeline
            acts, skels, changed = list(self.data["actors"]), [dict(s) for s in self.data["skels"]], False
            for i, sk in enumerate(skels):
                if "x_NPC LookNode [Look]" not in sk["names"] or len(sk["names"]) >= rt.N_TRACKS_FULL:
                    continue
                path = sk.get("skeleton") or pipeline.load_config()["skeleton_xml"]
                n2, p2, t2, q2 = rt.extend_to_full(sk["names"], sk["parents"], acts[i][0], acts[i][1], path)
                if len(n2) > len(sk["names"]):
                    acts[i], skels[i], changed = (t2, q2), dict(sk, names=n2, parents=p2), True
            if changed:
                self.data = dict(self.data, actors=acts, skels=skels)
                self._set_skels()
                self._mats = {}
            return
        names = list(self.data["names"])
        if "x_NPC LookNode [Look]" not in names or len(names) >= rt.N_TRACKS_FULL:
            return
        import pipeline
        skel = self.data.get("skeleton") or pipeline.load_config()["skeleton_xml"]
        acts = []
        for t, q in self.data["actors"]:
            n2, p2, t2, q2 = rt.extend_to_full(names, self.data["parents"], t, q, skel)
            acts.append((t2, q2))
        if len(n2) <= len(names):
            return
        self.data = dict(self.data, names=n2, parents=p2, actors=acts)
        self.rest = rt.load_skeleton_rest(skel, full=True)
        rn, rp, _rt, rq = self.rest
        self._rest_w = [None] * len(rn)
        for i in range(len(rn)):
            self._rest_w[i] = rq[i] if rp[i] < 0 else self._rest_w[rp[i]] * rq[i]
        self._idx = {n: i for i, n in enumerate(n2)}
        self.pairs = drawn_bones(n2, p2)
        self.xpairs = extra_bones(n2, p2)
        self._mats = {}

    def chain_of(self, bone, ai=0):
        """A bone and every bone below it that has a Studio row (Select: Chain)."""
        sk = self.sk(ai)
        names, parents = sk["names"], sk["parents"]
        b = sk["idx"].get(bone)
        if b is None:
            return [bone]
        out, todo = [], [b]
        while todo:
            i = todo.pop(0)
            if self.ring_row(names[i], ai) == names[i]:
                out.append(names[i])
            todo += [c for c in range(len(names)) if int(parents[c]) == i]
        return out or [bone]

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
        self.meshes, said = [], []
        import skeletons
        for ai, sx in enumerate(self.data["sexes"]):
            sk = self.sk(ai)
            names, parents = sk["names"], sk["parents"]
            _, _, rest_t, rest_q = sk["rest"]
            rest = skinning.rest_world(names, parents, rest_t, rest_q)
            prof = sk.get("profile") or self.data.get("profile", "human")
            sex = "female" if sx == "female" else "male"
            files = None
            own = (self.data.get("meshes") or [])[ai:ai + 1]
            if sx == "beast":
                variant = self.variant.get() if prof == self.data.get("profile") else ""
                files = (own[0] if own and own[0] else None) or skeletons.mesh_files(prof, variant)
                if not files:
                    said.append("custom race: no body mesh to show (skeleton only)")
                    self.meshes.append(None)
                    continue
                sex = variant or prof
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
            names = self.sk(ai)["names"]
            self._mats[key] = {n: _mat(wq[b][f], wp[f, b]) for b, n in enumerate(names)}
            if len(self._mats) > 600:
                self._mats.clear()
        return self._mats[key]

    # data
    def now(self):
        """The timeline's time, seconds."""
        return self.frame / self.data["fps"]

    def duration(self):
        return (self.length() - 1) / self.data["fps"]

    def length(self):
        """Frames shown (after a live Cut / Hold)."""
        return len(self.world[0]) if self.world else len(self.data["actors"][0][0])

    def _adj_fade_done(self):
        try:
            v = float(self.adj_fade.get())
        except ValueError:
            return
        self.on_adjust("set", ("fade", max(0.0, v)))

    def show_adjust(self, labels, sel, rng=None):
        """The main window's adjustments: labels (["Whole clip", "Range 1: ..."]), the one being edited (-1 = whole
        clip) and its range dict."""
        self._adj_sel = sel
        if getattr(self, "adj_combo", None) is None:
            return
        self.adj_combo.configure(values=labels)
        self.adj_combo.current(sel + 1)
        for w in self.adj_widgets:
            w.configure(state="normal" if rng else "disabled")
        key = rng.get("key") if rng else None
        if getattr(self, "key_nat_entry", None) is not None:
            self.key_nat_entry.configure(state="normal" if key is not None else "disabled")
            if self.focus_get_safe() is not self.key_nat_entry:
                self.key_natural.set(f"{float(rng.get('natural', 0.5)) * 100:.0f}" if key is not None else "")
        if key is not None:
            a, k = float(rng.get("start", 0) or 0), float(key)
            if self.focus_get_safe() is not self.adj_widgets[2]:
                self.adj_fade.set(f"{float(rng.get('fade', 0) or 0):.2f}")
            txt = (f"Key {sel + 1}: moves from {a:.1f} s to the pose at {k:.1f} s, then holds it. Rings and arrows "
                   f"set the pose")
        elif rng:
            a, b, f = (float(rng.get(k, 0) or 0) for k in ("start", "end", "fade"))
            if self.focus_get_safe() is not self.adj_widgets[2]:
                self.adj_fade.set(f"{f:.2f}")
            end = "the end" if b >= self.duration() - 0.5 / self.data["fps"] else f"{b:.1f} s"
            txt = (f"Range {sel + 1}: rings and arrows change {a:.1f} s to {end} only"
                   + (f", easing {'in' if end == 'the end' else 'in and out'} over {f:.1f} s" if f > 0 else "") if b > a else
                   f"Range {sel + 1}: the end must be after the start ({a:.1f} s - {b:.1f} s)")
        else:
            self.adj_fade.set("")
            txt = "Whole clip: rings and arrows change the whole animation"
        self.adj_info.configure(text=txt)
        self._draw_marks()

    def _ease_in(self):
        """Ease in from...: the pose being edited is reached now; ask when the move starts."""
        from tkinter import simpledialog
        now = self.now()
        default = self.on_adjust("ease_default", now)
        start = simpledialog.askfloat("Ease in from", f"The pose is reached at {now:.2f} s.\nThe move starts at "
                                      "(seconds):", parent=self.top, initialvalue=default, minvalue=0.0,
                                      maxvalue=now)
        if start is not None:
            self.on_adjust("ease", (now, start))

    def _natural_done(self):
        try:
            v = float(self.key_natural.get())
        except ValueError:
            return
        self.on_adjust("natural", min(100.0, max(0.0, v)) / 100.0)

    def focus_get_safe(self):
        try:
            return self.top.focus_get()
        except (KeyError, tk.TclError):
            return None

    def visible(self):
        s = self.show.get()
        return range(len(self.world or [])) if s == "all" else [int(s)]

    def _draw_marks(self):
        c = self.marks
        c.delete("all")
        T = self.length()
        dur = max(1e-6, (T - 1) / self.data["fps"])
        w = max(1, c.winfo_width())
        for i, r in enumerate(self._ranges):
            x0, x1 = (min(1.0, max(0.0, float(r.get(k, 0)) / dur)) * w for k in ("start", "end"))
            on = i == self._adj_sel                    # the range being edited: bright, the others dim
            c.create_rectangle(x0, 0 if on else 2, x1, 8 if on else 6, fill="#ffd25e" if on else "#7d6a3c",
                               outline="")
            if r.get("key") is not None:               # a pose key: a diamond where the pose is reached
                xk = min(1.0, max(0.0, float(r["key"]) / dur)) * w
                c.create_polygon(xk - 5, 4, xk, -1, xk + 5, 4, xk, 9, fill="#ffffff" if on else "#c9c9c9",
                                 outline="#000000")

    def refresh(self, job, recenter=False):
        self._job = job
        if not self.all_bones.get():
            import adjust
            if adjust.uses_full(rt, job):                  # the job poses wings / belly / items: show them
                self.all_bones.set(True)
                self._extend_full()
        st = job.get("studio") or {}
        self._ranges = list(st.get("ranges") or []) if st.get("on") else []
        self._draw_marks()
        chain = None
        import adjust
        if self.chain_poses is not None and adjust.chain_on(job):
            try:
                chain = self.chain_poses(job)
            except Exception as e:  # noqa: BLE001  (a missing / unreadable file: show it, keep the view)
                self.status.config(text=f"Chain: {e}")
        res = compute(self.data, job, self.rest, chain, rests=[s["rest"] for s in self._skels or []])
        self.world, self.rots = [r[0] for r in res], [r[1] for r in res]
        T = self.length()                              # a live Cut / Hold changes the length
        self.scale.configure(to=max(1, T - 1))
        if self.frame > T - 1:
            self.frame = T - 1
            self.scale.set(self.frame)
        self._mats = {}
        if recenter:
            allp = np.concatenate([w[:, self.sk(ai)["idx"].get("NPC Pelvis [Pelv]", 0)]
                                   for ai, w in enumerate(self.world)])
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
        self._coords()
        if self.view is not None and self.view.winfo_ismapped():
            self.view._display()

    def _coords(self):
        """The readout: where the picked bone is (else the person's hips, and which way they face), cm from the
        scene centre on the floor, at this frame. The same numbers as the pose report the export writes."""
        lbl = getattr(self, "coord_lbl", None)
        if lbl is None or not self.world:
            return
        import adjust
        f = min(self.frame, len(self.world[0]) - 1)
        if self.picked is not None and self.picked[1] is not None:
            ai, b = self.picked
        else:
            ai, b = self.gz[0], self.sk(self.gz[0])["idx"].get("NPC Pelvis [Pelv]")
        if b is None or ai >= len(self.world):
            lbl.config(text="")
            return
        x, y, z = self.world[ai][f, b] * rt.CM_PER_UNIT
        who = (f"actor {ai + 1}" if self.data["kind"] == "scene" else self.data["sexes"][ai]
               if ai < len(self.data.get("sexes") or []) else "")
        idx = self.sk(ai)["idx"]
        name = self.sk(ai)["names"][b]
        name = name.split(" [")[0].replace("NPC ", "")
        txt = f"{who}, {name}: X {x:+.1f}  Y {y:+.1f}  Z {z:+.1f} cm"
        if self.picked is None and all(s in idx for s in adjust.CHAIN_SIDE):
            txt += f", facing {int(round(adjust.facing_deg(self.world[ai][f], idx))):+d} deg"
        lbl.config(text=txt)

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

    # rings (the rotation gizmo) and arrows (the move gizmo)
    def _gizmo(self, which):
        """Rings and Arrows: ticking one unticks the other."""
        tools = {"rings": self.rings, "arrows": self.arrows, "sway": self.sway}
        if tools[which].get():
            for name, var in tools.items():
                if name != which:
                    var.set(False)
        if hasattr(self, "sway_bar"):
            if self.sway.get():
                self._sway_timing_load()
                self.sway_bar.pack(fill="x", padx=8, pady=(0, 4), after=self._bar2)
            else:
                self.sway_bar.pack_forget()
        self._gz_hover = None
        self.redraw()

    def _sway_timing_load(self):
        """The Sway row shows the timing of the person being edited (the Studio's 'Sway timing' row)."""
        if self.on_adjust is None:
            return
        try:
            got = self.on_adjust("get_sway", self.gz[0])
        except Exception:
            got = None
        if got:
            self.sway_every.set(f"{got[0]:g}")
            self.sway_off.set(f"{got[1]:g}")

    def _sway_timing_done(self):
        """Every / offset typed: to the Studio for the selected people."""
        if self.on_adjust is None:
            return
        try:
            every = float(self.sway_every.get())
        except ValueError:
            every = rt.SWAY_PERIOD
        try:
            off = float(self.sway_off.get())
        except ValueError:
            off = 0.0
        every = max(0.2, min(20.0, every))
        self.sway_every.set(f"{every:g}")
        self.on_adjust("sway_timing", (sorted({ai for ai, _b in self.sel} | {self.gz[0]}), every, off))
        self.status.config(text=f"Sway: one back-and-forth every {every:g} s, offset {off:g} s "
                                "(for the selected people, in the adjustment being edited).")

    def move_row(self, bone, ai=0):
        """The Studio move row for a clicked bone: the bone itself or its nearest parent that can be moved (knee,
        foot, elbow, hand, shoulder, head), else None (= the whole body)."""
        sk = self.sk(ai)
        names, parents = sk["names"], sk["parents"]
        if bone == "NPC Neck [Neck]":
            bone = "NPC Head [Head]"                     # a click on the neck means the head
        i = sk["idx"].get(bone, -1) if bone else -1
        while i >= 0 and names[i] not in rt.STUDIO_MOVE_BONES:
            i = int(parents[i])
        return names[i] + rt.MOVE_SUFFIX if i >= 0 else None

    @staticmethod
    def arrow_ends(g, k):
        a = g["axes"][k] / np.linalg.norm(g["axes"][k])
        return g["pivot"] + a * g["radius"] * 0.12, g["pivot"] + a * g["radius"]

    def ring_whole_body(self):
        self._select([(self.gz[0], None)])
        self.picked = None
        self.redraw()

    def _select(self, items):
        self.sel = list(items) or [(self.gz[0], None)]
        self.gz = list(self.sel[-1])

    def _sel_mode_changed(self):
        """Whole person: every selected bone becomes its person; Bones: only the bones stay selected."""
        if self.sel_mode.get() == "person":
            seen = []
            for ai, _b in self.sel:
                if (ai, None) not in seen:
                    seen.append((ai, None))
            self._select(seen)
            self.picked = None
        else:
            self._select([it for it in self.sel if it[1]] or [(self.gz[0], None)])
        self._gz_hover = None
        self.redraw()

    def ring_row(self, bone, ai=0):
        """The Studio row a clicked bone is edited with: the bone itself or its nearest parent with a row (twist
        bones -> the arm); the hips (NPC COM) or anything above them -> the whole body (None)."""
        listed = set(rt.STUDIO_BONES) | set(rt.STUDIO_FINGERS) | (set(rt.STUDIO_EXTRA) if self.all_bones.get() else
                                                                    set())
        sk = self.sk(ai)
        names, parents = sk["names"], sk["parents"]
        i = sk["idx"].get(bone, -1)
        while i >= 0 and names[i] not in listed:
            i = int(parents[i])
        if i < 0 or names[i] in (rt.STUDIO_POSITION, rt.STUDIO_TURN):
            return None
        return names[i]

    def gz_geom(self):
        """Where the rings / arrows are: dict(mode, ai, row, pivot, axes [3 world unit vectors, the Studio's X / Y / Z
        for that row], radius, targets [(actor, Studio row)]) or None (off, nothing to change, or only actors the
        Studio doesn't cover). Several selected: centred between them, axes of the last one picked; a drag changes
        every target's row by the same amount."""
        arrows = self.arrows.get()
        if not (self.rings.get() or arrows or self.sway.get()) or not self.world or self.on_rotate is None:
            return None
        vis = list(self.visible())
        items = [it for it in self.sel if it[0] in vis]
        if not items:
            self._select([(vis[0], None)])
            items = list(self.sel)
        geoms, seen = [], set()
        for ai, clicked in items:
            if self.data["kind"] == "scene" and ai >= 6:          # the Studio's actors (adjust.STUDIO_ACTORS)
                continue
            g = self._item_geom(ai, clicked, arrows)
            if g is not None and (g["ai"], g["row"]) not in seen:
                seen.add((g["ai"], g["row"]))
                geoms.append(g)
        if not geoms:
            return None
        g = dict(geoms[-1])
        g["targets"] = [(x["ai"], x["row"]) for x in geoms]
        if len(geoms) > 1 and self.sel_mode.get() != "chain":     # a chain: the rings stay on its first bone
            pts = np.array([x["pivot"] for x in geoms])
            g["pivot"] = pts.mean(0)
            spread = float(np.linalg.norm(pts - g["pivot"], axis=1).max())
            g["radius"] = max(x["radius"] for x in geoms) + (0.0 if arrows else spread)
        return g

    def _item_geom(self, ai, clicked, arrows):
        """The rings / arrows of one selected item (actor, clicked bone or None)."""
        sk = self.sk(ai)
        if arrows:
            mrow = self.move_row(clicked, ai)
            bone = mrow[:-len(rt.MOVE_SUFFIX)] if mrow else rt.STUDIO_POSITION
            b = sk["idx"].get(bone)
            if b is None:
                return None
            f = min(self.frame, len(self.world[ai]) - 1)
            return dict(mode="arrows", ai=ai, row=mrow or rt.STUDIO_POSITION, pivot=self.world[ai][f, b],
                        axes=[np.eye(3)[k] for k in range(3)], radius=BONE_ARROW if mrow else WHOLE_BODY_ARROW)
        row = self.ring_row(clicked, ai) if clicked else None
        bone = row or rt.STUDIO_POSITION
        b = sk["idx"].get(bone)
        if b is None:
            return None
        names, parents = sk["names"], sk["parents"]
        f = min(self.frame, len(self.world[ai]) - 1)
        pivot = self.world[ai][f, b]
        p = int(parents[b])
        frame = (self.rots[ai][p][f] * sk["rest_w"][p].inv()) if p >= 0 else R.identity()
        sign = rt.TURN_SIGN if row is None else (1.0, 1.0, 1.0)
        axes = [frame.apply(np.eye(3)[k]) * sign[k] for k in range(3)]
        if row is None:
            radius = WHOLE_BODY_RING
        else:
            kids = [c for c in range(len(names)) if int(parents[c]) == b and names[c].startswith("NPC ")]
            ln = max([float(np.linalg.norm(self.world[ai][f, c] - pivot)) for c in kids] or [6.0])
            radius = float(np.clip(0.6 * ln, 2.5 if "Finger" in bone else 5.0, 16.0))
        row = row or rt.STUDIO_TURN
        if self.sway.get():
            row += rt.SWAY_SUFFIX
            if row not in rt.STUDIO_SWAYS:
                return None                              # fingers don't sway
        return dict(mode="rings", ai=ai, row=row, pivot=pivot, axes=axes, radius=radius, sway=self.sway.get())

    @staticmethod
    def ring_points(g, k):
        a = g["axes"][k] / np.linalg.norm(g["axes"][k])
        u = np.cross(a, [0.0, 0.0, 1.0] if abs(a[2]) < 0.9 else [1.0, 0.0, 0.0])
        u /= np.linalg.norm(u)
        v = np.cross(a, u)
        th = np.linspace(0, 2 * np.pi, RING_STEPS, endpoint=False)
        return g["pivot"] + g["radius"] * (np.cos(th)[:, None] * u + np.sin(th)[:, None] * v)

    def _ring_hit(self, x, y, g=None, px=8.0):
        """The ring (0 X, 1 Y, 2 Z) within px pixels of (x, y), or None."""
        g = g or self.gz_geom()
        if g is None or self.view is None:
            return None
        best = None
        if g["mode"] == "arrows":
            for k in range(3):
                (a, b), depth = self.project(np.array(self.arrow_ends(g, k)))
                if (depth <= 0).any():
                    continue
                ab = b - a
                t = float(np.clip(np.dot([x - a[0], y - a[1]], ab) / max(1e-9, float(np.dot(ab, ab))), 0, 1))
                dist = float(np.hypot(*(a + t * ab - [x, y])))
                if dist <= px + 3 and (best is None or dist < best[0]):
                    best = (dist, k)
            return None if best is None else best[1]
        for k in range(3):
            scr, depth = self.project(self.ring_points(g, k))
            d = np.hypot(scr[:, 0] - x, scr[:, 1] - y)
            d[depth <= 0] = np.inf
            i = int(np.argmin(d))
            if d[i] <= px and (best is None or d[i] < best[0]):
                best = (d[i], k)
        return None if best is None else best[1]

    def _hover(self, e):
        if self._gzd is not None:
            return
        k = self._ring_hit(e.x, e.y)
        if k != self._gz_hover:
            self._gz_hover = k
            self.redraw()

    def _ring_angle(self, x, y):
        c = self._gzd["center"]
        return float(np.arctan2(-(y - c[1]), x - c[0]))       # screen y points down: + = counter-clockwise

    def _ring_start(self, e):
        g = self.gz_geom()
        k = self._ring_hit(e.x, e.y, g)
        if k is None:
            return False
        scr, _ = self.project(g["pivot"][None])
        facing = float(np.dot(g["axes"][k] / np.linalg.norm(g["axes"][k]), self._eye() - g["pivot"]) /
                       max(1e-6, np.linalg.norm(self._eye() - g["pivot"])))
        self._gzd = dict(k=k, ai=g["ai"], row=g["row"], center=scr[0], facing=facing, total=0.0, x=e.x,
                         mode=g["mode"], start=(e.x, e.y))
        if g["mode"] == "arrows":
            # the arrow on screen: pixels per unit along it (seen end-on: drag up / down)
            a, b = (self.project(np.array([g["pivot"], g["pivot"] + g["axes"][k]]))[0])
            sv = b - a
            if np.hypot(*sv) < 0.15 * self._px_per_unit(g["pivot"]):
                sv = np.array([0.0, -1.0]) * self._px_per_unit(g["pivot"])
            self._gzd["screen"] = sv
        elif abs(facing) < FLAT_RING:
            self._gzd["tangent"] = self._ring_tangent(g, k, e.x, e.y)
        self._gzd["last"] = self._ring_angle(e.x, e.y)
        self._gzd["targets"] = g["targets"]
        self._gzd["orbit"] = self._orbit_arms(g, k)
        for ai, row in g["targets"]:
            self.on_rotate(ai, row, k, 0.0, "start")
        for ai in (self._gzd["orbit"] or {}):
            for kk in range(3):
                self.on_rotate(ai, rt.STUDIO_POSITION, kk, 0.0, "start")
        self.redraw()
        return True

    def _ring_tangent(self, g, k, x, y):
        """A ring seen at a slant (request, 2026-12-05: "at an angle, it's a bit fiddlesome"): the screen direction the
        grabbed point moves in per radian (positive about the ring's axis), so a drag works like a slider along the
        ring where it was grabbed. None when that point moves (almost) straight at the camera."""
        pts = self.ring_points(g, k)
        scr, depth = self.project(pts)
        d = np.hypot(scr[:, 0] - x, scr[:, 1] - y)
        d[depth <= 0] = np.inf
        near = np.flatnonzero(d <= d.min() + 4.0)
        i = int(near[np.argmin(depth[near])])           # the front of the ring when both sides are under the mouse
        a = g["axes"][k] / np.linalg.norm(g["axes"][k])
        eps = 0.05
        p2 = pts[i] + eps * np.cross(a, pts[i] - g["pivot"])
        sv = (self.project(p2[None])[0][0] - scr[i]) / eps
        r_px = self._px_per_unit(g["pivot"]) * g["radius"]
        if np.hypot(*sv) < 0.25 * r_px:
            return None
        # pixels per radian: the ring's own speed, but never faster than 0.5 deg per pixel (small rings: fine control)
        return sv / np.hypot(*sv), max(float(np.hypot(*sv)), 0.6 * r_px, np.degrees(1.0) / 0.5)

    def _px_per_unit(self, at):
        """Screen pixels per world unit at a point (for arrows seen end-on)."""
        sc, _ = self.project(np.array([at, at + self._side() ]))
        return max(1e-3, float(np.hypot(*(sc[1] - sc[0]))))

    def _side(self):
        f = self.target - self._eye()
        s = np.cross(f, [0.0, 0.0, 1.0])
        return s / max(1e-9, np.linalg.norm(s))

    def _ring_drag(self, e):
        d = self._gzd
        if d["mode"] == "arrows":
            sv = d["screen"]
            units = float(np.dot([e.x - d["start"][0], e.y - d["start"][1]], sv) / max(1e-9, float(np.dot(sv, sv))))
            d["total"] = units * rt.CM_PER_UNIT
            val = self._send(d, "move")
            if val is not None:
                self.status.config(text=f"{self._what(d)}  {'XYZ'[d['k']]} = {val:+.0f} cm")
            return
        if d.get("tangent") is not None:      # a slanted ring: drag along it like a slider
            u, scale = d["tangent"]
            d["total"] = float(np.degrees(np.dot([e.x - d["start"][0], e.y - d["start"][1]], u) / scale))
        elif abs(d["facing"]) > 0.2:           # the ring faces the camera enough: follow the mouse around it
            a = self._ring_angle(e.x, e.y)
            step = (a - d["last"] + np.pi) % (2 * np.pi) - np.pi
            d["last"] = a
            d["total"] += np.degrees(step) * (1.0 if d["facing"] > 0 else -1.0)
        else:                                  # seen edge-on: left / right drag
            d["total"] += (e.x - d["x"]) * 0.5
        d["x"] = e.x
        val = self._send(d, "move")
        if val is not None:
            self.status.config(text=f"{self._what(d)}  {'XYZ'[d['k']]} = {val:+.0f} deg")

    def _orbit_arms(self, g, k):
        """Group centre: {actor: (axis, arm)} for a ring drag that turns several whole people, or None. axis = the
        world axis the ring turns about (unit); arm = the person's hips (NPC COM, averaged over the clip) minus the
        group's centre, in world units."""
        if (g["mode"] != "rings" or self.turn_about.get() != "group" or len(g["targets"]) < 2
                or any(row != rt.STUDIO_TURN for _a, row in g["targets"])):
            return None
        hips = {}
        for ai, _row in g["targets"]:
            b = self.sk(ai)["idx"].get(rt.STUDIO_POSITION)
            if b is None:
                return None
            hips[ai] = self.world[ai][:, b].mean(0)
        centre = np.mean(list(hips.values()), 0)
        axis = g["axes"][k] / np.linalg.norm(g["axes"][k])
        return {ai: (axis, p - centre) for ai, p in hips.items()}

    def _send(self, d, phase):
        """The drag to every selected row; returns the last one picked's value. Group centre: each person also moves
        (NPC COM row, cm) round the group's centre by the same turn."""
        val = None
        for ai, row in d["targets"]:
            v = self.on_rotate(ai, row, d["k"], d["total"], phase)
            if (ai, row) == (d["ai"], d["row"]):
                val = v
        for ai, (axis, arm) in (d.get("orbit") or {}).items():
            turn = R.from_rotvec(axis * np.radians(round(d["total"])))      # the Studio keeps whole degrees
            off = (turn.apply(arm) - arm) * rt.CM_PER_UNIT
            for kk in range(3):
                self.on_rotate(ai, rt.STUDIO_POSITION, kk, float(off[kk]), phase)
        return val

    def _wheel_nudge(self, e):
        """Mouse wheel over a ring / arrow (request, 2026-12-05): turn it 1 deg (move 1 cm) per notch, Shift 5. Elsewhere
        the wheel zooms."""
        if self._gzd is not None:
            return True
        g = self.gz_geom()
        if g is None:
            return False
        k = self._ring_hit(e.x, e.y, g, px=10.0)
        if k is None:
            return False
        step = (5.0 if getattr(e, "state", 0) & 0x0001 else 1.0) * (1.0 if e.delta > 0 else -1.0)
        d = dict(k=k, ai=g["ai"], row=g["row"], targets=g["targets"], total=0.0, mode=g["mode"],
                 orbit=self._orbit_arms(g, k))
        for ai, row in d["targets"]:
            self.on_rotate(ai, row, k, 0.0, "start")
        for ai in (d["orbit"] or {}):
            for kk in range(3):
                self.on_rotate(ai, rt.STUDIO_POSITION, kk, 0.0, "start")
        d["total"] = step
        self._send(d, "move")
        val = self._send(d, "end")
        if val is not None:
            unit = "cm" if g["mode"] == "arrows" else "deg"
            self.status.config(text=f"{self._what(d)}  {'XYZ'[k]} = {'+/-' if g.get('sway') else ''}{val:+.0f} {unit}"
                                    " (wheel: 1 per notch, Shift+wheel 5)")
        self._gz_hover = k
        self.redraw()
        return True

    @staticmethod
    def _what(d):
        n = len(d["targets"])
        return d["row"] if n == 1 else (f"{n} people about the group centre" if d.get("orbit")
                                        else f"{n} selected (last: {d['row']})")

    # mouse
    def _press(self, e):
        """A press on a ring / arrow becomes its drag only once the mouse moves: a click without moving always picks
        the joint under it (a joint under a ring was unclickable; 2026-12-05)."""
        self._last = (e.x, e.y)
        self._down, self._dragged = (e.x, e.y), False
        self._gz_pending = None
        if e.num == 1 and self._ring_hit(e.x, e.y) is not None:
            from types import SimpleNamespace
            self._gz_pending = SimpleNamespace(x=e.x, y=e.y, state=getattr(e, "state", 0))

    def _release(self, e):
        """A click (no drag): pick the bone under the mouse (the rings move to it); empty space: the whole body."""
        if self._gzd is not None:
            d, self._gzd = self._gzd, None
            self._send(d, "end")
            self.redraw()
            return
        self._gz_pending = None
        if getattr(self, "_dragged", True):
            return
        ctrl = bool(e.state & 0x0004)
        hit = self.pick(e.x, e.y)
        if hit is None:
            if not ctrl and (self.picked is not None or self.gz[1] is not None or len(self.sel) > 1):
                self.ring_whole_body()
            return
        person = self.sel_mode.get() == "person"
        hnames = self.sk(hit[0])["names"]
        item = (hit[0], None if person else hnames[hit[1]])
        if ctrl:                                        # Ctrl+click: add, or take away when already selected
            sel = [it for it in self.sel if it != item] if item in self.sel and len(self.sel) > 1 else (
                self.sel if item in self.sel else self.sel + [item])
            if not person:
                sel = [it for it in sel if it[1]] or [item]    # the whole-person fallback isn't a pick
            self._select(sel)
        elif self.sel_mode.get() == "chain" and item[1]:   # Chain: the bone and everything below it
            root = self.ring_row(item[1], hit[0]) or item[1]
            chain = [(hit[0], n) for n in self.chain_of(root, hit[0]) if n != root]
            self._select(chain + [(hit[0], root)])
        else:
            self._select([item])
        self.picked = None if person else (self.gz[0], self.sk(self.gz[0])["idx"].get(self.gz[1])) if self.gz[1] \
            else None
        if self.arrows.get() and not person and self.move_row(item[1], hit[0]) is None:
            self.status.config(text=f"{item[1]} can't be moved on its own: the arrows move the whole person. "
                                    "Movable: head, shoulders, elbows, hands, knees, feet.")
        self.redraw()
        if self.on_pick and not person and item in self.sel:
            self.on_pick(hit[0], hnames[hit[1]])

    def _eye(self):
        cy, sy, cp, sp = np.cos(self.yaw), np.sin(self.yaw), np.cos(self.pitch), np.sin(self.pitch)
        return self.target + self.dist * np.array([sy * cp, -cy * cp, sp])

    def project(self, pts):
        """(N, 3) world points -> (N, 2) widget pixels + (N,) depth in front of the camera, with the same camera
        and perspective as the view draws (gluPerspective 40 deg, gluLookAt with Z up)."""
        W, H = max(1, self.view.winfo_width()), max(1, self.view.winfo_height())
        eye = self._eye()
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
        for ai in self.visible():
            sk = self.sk(ai)
            pairs = sk["pairs"] + (sk["xpairs"] if self.all_bones.get() else [])
            joints = sorted({i for i, _ in pairs} | {p for _, p in pairs})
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
        if self._gzd is not None:
            self._ring_drag(e)
            return
        pend = getattr(self, "_gz_pending", None)
        if pend is not None and abs(e.x - pend.x) + abs(e.y - pend.y) > 3:
            self._gz_pending = None
            if self._ring_start(pend):
                self._dragged = True          # not a click: no bone pick on release
                self._ring_drag(e)
                return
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
        """Middle- or right-drag: slide the scene in the screen's plane (up / down, side to side) so the point
        under the mouse stays under it, at any zoom or tilt (like NifSkope)."""
        dx, dy = e.x - self._last[0], e.y - self._last[1]
        self._last = (e.x, e.y)
        eye = self._eye()
        fwd = (self.target - eye) / np.linalg.norm(self.target - eye)
        side = np.cross(fwd, [0.0, 0.0, 1.0])
        side /= np.linalg.norm(side)
        up = np.cross(side, fwd)
        H = max(1, self.view.winfo_height())
        per_px = 2 * self.dist * np.tan(np.radians(20.0)) / H        # world units per pixel at the target's depth
        self.target = self.target - side * dx * per_px + up * dy * per_px
        self.redraw()

    def _zoom(self, e):
        if self._wheel_nudge(e):
            return
        self.dist = float(np.clip(self.dist * (0.9 if e.delta > 0 else 1.1), 40, 3000))
        self.redraw()
