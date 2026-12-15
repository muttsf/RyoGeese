"""Per-window sizing for the borderless display. Never change global Tk scaling."""
import json
import os
import tempfile
import tkinter as tk
from tkinter import font as tkfont


BASE = {"standard": (600, 280), "mini": (174, 94)}
MINIMUM = {"standard": 50, "mini": 70}
MAXIMUM = 200


def load_sizes(path):
    try:
        values = json.loads(path.read_bytes())
    except (OSError, ValueError):
        values = {}
    sizes = dict.fromkeys(BASE, 100)
    for mode in BASE:
        value = values.get(mode) if isinstance(values, dict) else None
        if type(value) is int and MINIMUM[mode] <= value <= MAXIMUM:
            sizes[mode] = value
    return sizes


def save_sizes(path, sizes):
    # The overlay is shared by both Evoker specs. Keep their exports and bindings separate.
    path.parent.mkdir(parents=True, exist_ok=True)
    f = tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False)
    try:
        with f:
            json.dump(sizes, f)
        os.replace(f.name, path)
    finally:
        if os.path.exists(f.name):
            os.unlink(f.name)


class OverlayScale:
    def __init__(self, window, path):
        self.w, self.path = window, path
        self.sizes = load_sizes(path)
        self.icon_key = self.image = self.last = None
        self.pending = None
        self.next_percent = None
        self.fonts = {}
        for label in (window.skill, window.key, window.auxiliary_label, window.movement_label,
                      window.mini_key, window.hint_labels[1]):
            face = tkfont.Font(window.root, font=label.cget("font"))
            self.fonts[label] = face
            label.configure(font=face, padx=0, pady=0, bd=0)
        grip = self.grip = tk.Canvas(window.root, width=16, height=16, bg=window.normal["bg"],
                                     highlightthickness=0, bd=0, cursor="bottom_right_corner")
        for n in (3, 8):
            grip.create_line(n, 14, 14, n, fill="#806694", width=2)
        grip.bind("<Enter>", lambda _: grip.itemconfigure("all", fill="#e2c5ff"))
        grip.bind("<Leave>", lambda _: grip.itemconfigure("all", fill="#806694"))
        grip.bind("<ButtonPress-1>", self._press)
        grip.bind("<B1-Motion>", self._motion)
        grip.bind("<ButtonRelease-1>", self._release)
        grip.bind("<Double-Button-1>", self._reset)
        window.root.minsize(1, 1)
        self.switch()

    def switch(self):
        self._cancel_pending()
        self.drag = None
        self.grip.place(relx=1, rely=1, x=-2, y=-2, anchor="se")
        tk.Misc.tkraise(self.grip)
        self._apply()

    def _press(self, event):
        self.drag = event.x_root, event.y_root, self.sizes[self.w.mode]

    def _motion(self, event):
        if self.drag is None:
            return
        x, y, start = self.drag
        mode = self.w.mode
        width, height = BASE[mode]
        change = max((event.x_root - x) / width, (event.y_root - y) / height, key=abs)
        self.next_percent = start + round(100 * change)
        if self.pending is None:
            self.pending = self.grip.after(16, self._flush)

    def _cancel_pending(self):
        if self.pending is not None:
            self.grip.after_cancel(self.pending)
            self.pending = None

    def _flush(self):
        self.pending = None
        self._resize(self.next_percent)

    def _resize(self, percent):
        mode = self.w.mode
        percent = max(MINIMUM[mode], min(MAXIMUM, percent))
        if percent != self.sizes[mode]:
            self.sizes[mode] = percent
            self._apply()
            self.w.render(self.w.last_rendered_view)

    def _release(self, _event):
        if self.pending is not None:
            self._cancel_pending()
            self._flush()
        if self.drag is not None and self.sizes[self.w.mode] != self.drag[2]:
            self._save()
        self.drag = None

    def _reset(self, _event):
        self._cancel_pending()
        self.drag = None
        self._resize(100)
        self._save()
        return "break"

    def _save(self):
        try:
            save_sizes(self.path, self.sizes)
        except OSError:
            self.w.runtime_status.set("当前尺寸已生效，未能保存。")

    def _px(self, n):
        return max(1, round(self.sizes[self.w.mode] * n / 100))

    def _apply(self):
        w, px = self.w, self._px
        width, height = BASE[w.mode]
        self.last = None
        w.root.geometry(f"{px(width)}x{px(height)}")
        if w.mode == "mini":
            w.mini_key.pack_configure(pady=(0, px(44)))
            return
        w.normal.configure(padx=px(20), pady=px(14))
        w.icon.master.configure(pady=px(18))
        w.trinket_badge.configure(font=("Microsoft YaHei UI",-px(16),"bold"),padx=px(4),pady=px(1))
        self.side = round(px(96) / 4) * 4
        w.icon.configure(width=self.side, height=self.side)
        w.icon.grid_configure(padx=(0, px(20)))
        w.key.configure(wraplength=0)
        w.close_frame.grid_configure(padx=(px(12), 0), pady=(px(22), 0))
        w.burst_label.grid_configure(padx=(px(10), px(14)))
        for widget, size, x, y, weight in (
            (w.spec_label, 15, 0, 0, "bold"), (w.burst_label, 14, 0, 0, "normal"),
            (w.loading, 18, 0, 0, "normal"), (w.mode_button, 14, 12, 4, "normal"),
            (w.close_button, 20, 22, 10, "normal"), (w.burst_button, 24, 40, 11, "bold"),
            (w.locate_button, 14, 10, 6, "normal"), (w.hint_labels[0], 20, 2, 0, "bold")):
            widget.configure(font=("Microsoft YaHei UI", -px(size), weight),
                             padx=px(x) if x else 0, pady=px(y) if y else 0)

    def _fit(self, label, text, size, width, height):
        face = self.fonts[label]
        face.configure(size=-size)
        rows = text.splitlines()
        longest = max((face.measure(line) for line in rows), default=0)
        lines = text.count("\n") + 1
        ratio = min(1, width / max(1, longest), height / (lines * face.metrics("linespace")))
        if ratio < 1:
            size = max(5, int(size * ratio))
            face.configure(size=-size)
            # Font hinting rounds individual glyphs, especially on long key combinations.
            while size > 5 and (any(face.measure(line) > width for line in rows)
                                or lines * face.metrics("linespace") > height):
                size -= 1
                face.configure(size=-size)

    def _icon(self, skill):
        w = self.w
        source = w.icons.get(skill, 96)
        side = self.side
        if self.icon_key == (source, side):
            return
        self.icon_key = source, side
        image = source
        if source is not w.icons.get(None, 96):
            # Match the 96px centered crop. Scale one axis at a time to bound temporary bitmaps.
            crop = tk.PhotoImage(master=w.root, width=96, height=96)
            x, y = (source.width() - 96) // 2, (source.height() - 96) // 2
            crop.tk.call(str(crop), "copy", str(source), "-from", x, y, x + 96, y + 96)
            image = crop
            if side != 96:
                image = crop.zoom(side // 4, 1).subsample(24, 1)
                image = image.zoom(1, side // 4).subsample(1, 24)
        self.image = image
        w.icon.configure(image=image)

    def fit(self, view, text):
        w, px = self.w, self._px
        key = (view.skill, view.skill_name, view.key, text, w.auxiliary_hint,
               w.movement_hint, w.delayed, w.trinket_visible, w.burst_status.get())
        if key == self.last:
            return
        self.last = key
        if w.mode == "mini":
            hint = w.hint_labels[1]
            lines = "上一条" if w.delayed else "\n".join(filter(None, (w.auxiliary_hint, w.movement_hint)))
            if w.trinket_visible and not w.delayed:
                lines = " · ".join(filter(None,("主动",lines)))
            if lines:
                hint.configure(text=lines)
                hint.place(relx=.5, rely=1, anchor="s", y=-px(3))
            else:
                hint.place_forget()
            self._fit(hint, lines, px(15), px(174) - 38, px(40))
            self._fit(w.mini_key, text or "", px(40), px(164), px(48))
            return
        self._icon(view.skill)
        self._fit(w.skill, view.skill_name or "", px(34), px(320 if view.skill else 430), px(51))
        self._fit(w.key, view.key or "", px(38), px(320), px(52))
        self._fit(w.auxiliary_label, w.auxiliary_hint, px(19), px(320), px(30))
        self._fit(w.movement_label, w.movement_hint, px(22), px(172), px(46))
