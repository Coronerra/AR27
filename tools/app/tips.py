"""Hover help (Tooltip) shared by the main window, the Pack builder and the 3D view: a short dark note under a
widget while the mouse is over it. Each widget gets ._tip (its text), which tools/checks/tooltip_check.py uses to
list buttons that have none."""
import tkinter as tk

FIELD, TEXT = "#1a222c", "#e3e8ee"


class Tooltip:
    """Dark hover help for a widget."""

    def __init__(self, widget, text):
        self.w, self.text, self.tip = widget, text, None
        widget._tip = text
        widget.bind("<Enter>", self.show, add="+")
        widget.bind("<Leave>", self.hide, add="+")
        widget.bind("<ButtonPress>", self.hide, add="+")

    def show(self, _e=None):
        if self.tip or not self.text:
            return
        x = self.w.winfo_rootx() + 10
        y = self.w.winfo_rooty() + self.w.winfo_height() + 4
        self.tip = tk.Toplevel(self.w)
        self.tip.wm_overrideredirect(True)
        self.tip.wm_geometry(f"+{x}+{y}")
        tk.Label(self.tip, text=self.text, bg=FIELD, fg=TEXT, wraplength=340, justify="left",
                 relief="solid", bd=1, padx=6, pady=4, font=("Segoe UI", 9)).pack()

    def hide(self, _e=None):
        if self.tip:
            self.tip.destroy()
            self.tip = None


def tip(widget, text):
    """Tooltip(widget, text), returning the widget (for one-line pack / grid chains)."""
    Tooltip(widget, text)
    return widget


def add_tips(widget, by_text, by_var=None, var_names=None):
    """Hover help on every control under widget that has none yet: by its text (by_text), or (entries, lists,
    ticks without text) by the name of its variable (var_names: str(tk variable) -> name; by_var: name -> help)."""
    by_var, var_names = by_var or {}, var_names or {}
    for c in widget.winfo_children():
        if not getattr(c, "_tip", None):
            try:
                text = str(c.cget("text"))
            except tk.TclError:
                text = ""
            if text and text in by_text:
                Tooltip(c, by_text[text])
            else:
                for opt in ("textvariable", "variable"):
                    try:
                        name = var_names.get(str(c.cget(opt)))
                    except tk.TclError:
                        continue
                    if name in by_var:
                        Tooltip(c, by_var[name])
                        break
        add_tips(c, by_text, by_var, var_names)


# Back to start (request, 2026-12-06): shared by the main window and the 3D view
BACK_TIP = ("Back to start: the end eases smoothly back into the opening pose, so the loop joins with no jump. With "
            "'Hold last' set it happens during the hold (e.g. cut where they lean in, hold 2 s breathing, then they "
            "settle back to where they began); without a hold, over the last half second. Off: the animation ends "
            "on the last pose (where you cut).")
