"""The icon and the badge at the top right: the user's own pictures, or else a small robot face drawn in code."""
from __future__ import annotations

import ctypes
import math
import tkinter as tk
from ctypes import wintypes as w

from PIL import Image, ImageDraw, ImageFilter, ImageTk

from . import winapi
from .settings import APP_DIR

ICON_FILE = APP_DIR / "jarvis.ico"
OWN_PICTURE = APP_DIR / "my icon.png"  # If the user puts a picture here, it is used as the icon instead.
OWN_BADGE = APP_DIR / "my badge.png"  # The same, for what appears at the top right.

GLASS, TEAL, VIOLET, AMBER = (20, 18, 48), (64, 224, 208), (150, 110, 255), (255, 184, 77)
COLORS = {"thinking": VIOLET, "confirming": AMBER}
KEY = (1, 1, 1)  # Shown as transparent by the badge window.


def draw_face(size: int, state: str = "listening", moment: float = 0.6, level: float = 0.5) -> Image.Image:
    """One frame. moment is in seconds, level is how loud the speech is from 0 to 1."""
    scale = 3  # Drawn large and shrunk, for smooth edges.
    s = size * scale
    color = COLORS.get(state, TEAL)
    image = Image.new("RGBA", (s, s), (0, 0, 0, 0))

    def box(left, top, right, bottom):
        return tuple(round(v * s) for v in (left, top, right, bottom))

    glow = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    strength = round(110 + 60 * (level if state in ("listening", "speaking") else 0.5 + 0.5 * math.sin(moment * 4)))
    ImageDraw.Draw(glow).rounded_rectangle(box(0.10, 0.18, 0.90, 0.86), round(0.28 * s), outline=(*color, strength), width=round(0.06 * s))
    image.alpha_composite(glow.filter(ImageFilter.GaussianBlur(0.035 * s)))

    draw = ImageDraw.Draw(image)
    for left in (0.055, 0.875):  # ears
        draw.rounded_rectangle(box(left, 0.42, left + 0.07, 0.62), round(0.035 * s), fill=(*VIOLET, 255))
    draw.line(box(0.5, 0.20, 0.5, 0.11), fill=(*VIOLET, 255), width=round(0.025 * s))  # antenna
    draw.ellipse(box(0.465, 0.045, 0.535, 0.115), fill=(*color, 255))
    draw.rounded_rectangle(box(0.12, 0.20, 0.88, 0.84), round(0.26 * s), fill=(*GLASS, 255), outline=(*color, 255), width=round(0.022 * s))

    blink = 0.12 if (moment % 3.4) < 0.13 and state != "confirming" else 1.0
    look = 0.045 * math.sin(moment * 3.2) if state == "thinking" else 0.0
    tall = (0.115 if state == "confirming" else 0.09) * blink
    for center in (0.36, 0.64):
        draw.rounded_rectangle(box(center - 0.045 + look, 0.44 - tall, center + 0.045 + look, 0.44 + tall),
                               round(0.045 * s * min(1.0, blink * 2)), fill=(*color, 255))

    if state == "thinking":
        for i in range(3):
            r = 0.016 + 0.012 * max(0.0, math.sin(moment * 6 - i * 0.9))
            draw.ellipse(box(0.43 + i * 0.07 - r, 0.68 - r, 0.43 + i * 0.07 + r, 0.68 + r), fill=(*color, 255))
    else:
        for i in range(5):  # The mouth is a little sound wave.
            wave = abs(math.sin(moment * 9 + i * 1.3)) * (1 - abs(i - 2) * 0.18)
            half = 0.014 + 0.075 * wave * min(1.0, level)
            x = 0.38 + i * 0.06
            draw.rounded_rectangle(box(x - 0.016, 0.68 - half, x + 0.016, 0.68 + half), round(0.016 * s), fill=(*color, 255))
    return image.resize((size, size), Image.LANCZOS)


_own_badges: dict[int, Image.Image] = {}


def draw_badge(size: int, state: str, moment: float, level: float) -> Image.Image:
    """What appears at the top right: the user's own picture with a status ring around it, or the drawn face."""
    if size not in _own_badges:
        if not OWN_BADGE.exists():
            return draw_face(size, state, moment, level)
        inner = round(size * 0.88)
        placed = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        placed.alpha_composite(Image.open(OWN_BADGE).convert("RGBA").resize((inner, inner), Image.LANCZOS), ((size - inner) // 2,) * 2)
        _own_badges[size] = placed
    image, scale = _own_badges[size].copy(), 2
    ring = Image.new("RGBA", (size * scale, size * scale), (0, 0, 0, 0))
    draw, color, edge = ImageDraw.Draw(ring), COLORS.get(state, TEAL), size * scale
    box = (edge * 0.02, edge * 0.02, edge * 0.98, edge * 0.98)
    if state == "thinking":  # a turning arc
        turn = moment * 260 % 360
        draw.arc(box, turn, turn + 100, fill=(*color, 255), width=round(edge * 0.028))
    else:  # a ring that follows the voice
        pulse = 0.5 + 0.5 * math.sin(moment * 9) if state == "speaking" else min(1.0, level)
        draw.arc(box, 0, 360, fill=(*color, round(130 + 125 * pulse)), width=round(edge * (0.012 + 0.024 * pulse)))
    image.alpha_composite(ring.resize((size, size), Image.LANCZOS))
    return image


def icon_picture(size: int = 256) -> Image.Image:
    if OWN_PICTURE.exists():
        try:
            picture = Image.open(OWN_PICTURE).convert("RGBA")
            side = min(picture.size)
            left, top = (picture.width - side) // 2, (picture.height - side) // 2
            return picture.crop((left, top, left + side, top + side)).resize((size, size), Image.LANCZOS)
        except OSError:
            pass  # Not a picture after all: use the drawn face.
    return draw_face(size)


def write_icon() -> str:
    """Save the icon file if it is missing or older than the user's own picture. Returns its path."""
    own = OWN_PICTURE.stat().st_mtime if OWN_PICTURE.exists() else 0
    if not ICON_FILE.exists() or ICON_FILE.stat().st_mtime < own:
        icon_picture(256).save(ICON_FILE, sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])
    return str(ICON_FILE)


def pass_clicks_through(window) -> None:
    """Make a small window that only shows something: clicks go to what is behind it, and it isn't in pictures of the screen."""
    user32 = ctypes.WinDLL("user32")
    user32.GetAncestor.argtypes, user32.GetAncestor.restype = [w.HWND, w.UINT], w.HWND
    user32.GetWindowLongW.argtypes = [w.HWND, ctypes.c_int]
    user32.SetWindowLongW.argtypes = [w.HWND, ctypes.c_int, ctypes.c_long]
    user32.SetWindowDisplayAffinity.argtypes = [w.HWND, w.DWORD]
    hwnd = user32.GetAncestor(window.winfo_id(), 2)
    layered, through, tool, no_focus = 0x80000, 0x20, 0x80, 0x08000000
    user32.SetWindowLongW(hwnd, -20, user32.GetWindowLongW(hwnd, -20) | layered | through | tool | no_focus)
    user32.SetWindowDisplayAffinity(hwnd, 0x11)


class HandView(tk.Toplevel):
    """Shown at the bottom right while finger control is on: the hand as Jarvis sees it, and what it is doing. Never the camera picture."""

    WIDE, HIGH = 200, 138
    WORDS = {"none": "Show your hand", "rest": "Resting", "point": "Moving", "click": "Click", "drag": "Dragging", "scroll": "Scrolling", "right": "Right click"}
    TINTS = {"none": "#6B7280", "rest": "#6B7280", "point": "#40E0D0", "click": "#FFB84D", "drag": "#FFB84D", "right": "#FF7AA2", "scroll": "#966EFF"}

    def __init__(self, parent):
        super().__init__(parent)
        self.withdraw()
        self.overrideredirect(True)
        self.attributes("-topmost", True, "-alpha", 0.86)
        self._scale = parent._get_window_scaling()  # As large as the rest of the app on every screen.
        self._wide, self._high = round(self.WIDE * self._scale), round(self.HIGH * self._scale)
        self._canvas = tk.Canvas(self, width=self._wide, height=self._high, bg="#141230", highlightthickness=1, highlightbackground="#40E0D0")
        self._canvas.pack()
        self.shown = False
        self.update_idletasks()
        pass_clicks_through(self)

    def follow(self, hands) -> None:
        """Called often. Shows itself while finger control is on."""
        if hands.on != self.shown:
            self.shown = hands.on
            if not self.shown:
                self.withdraw()
                return
            area = w.RECT()
            winapi.user32.SystemParametersInfoW(48, 0, ctypes.byref(area), 0)
            gap = round(12 * self._scale)
            self.geometry(f"+{area.right - self._wide - gap}+{area.bottom - self._high - gap}")
            self.deiconify()
            self.attributes("-topmost", True)
        if self.shown:
            self._draw(hands.points, hands.mode, hands.why)

    def _draw(self, points, mode, why="") -> None:
        from .hands import LINES
        canvas, tint, line = self._canvas, self.TINTS[mode], self._scale
        canvas.delete("all")
        if points is not None:
            spots = [(x * self._wide, y * self._high) for x, y in points]
            for one, other in LINES:
                canvas.create_line(*spots[one], *spots[other], fill=tint, width=2 * line)
            for x, y in (spots[4], spots[8]):
                canvas.create_oval(x - 3 * line, y - 3 * line, x + 3 * line, y + 3 * line, fill="white", outline="")
        canvas.create_text(self._wide / 2, self._high - 11 * line, text=why or self.WORDS[mode], fill="#FFB84D" if why or mode == "none" else tint,
                           font=("Segoe UI Semibold", 9 if why or mode == "none" else 10))


class Badge(tk.Toplevel):
    """Shown at the top right of the screen while Jarvis is active. Mouse clicks go straight through it."""

    ACTIVE = {"listening", "busy", "thinking", "speaking", "confirming", "learning"}
    SIZE = 130

    def __init__(self, parent, get_level):
        super().__init__(parent)
        self.withdraw()
        self.overrideredirect(True)
        self.attributes("-topmost", True, "-transparentcolor", "#%02x%02x%02x" % KEY, "-alpha", 0.0)
        self._get_level = get_level
        self._pixels = round(self.SIZE * self.winfo_fpixels("1i") / 96)
        self._label = tk.Label(self, bd=0, bg="#%02x%02x%02x" % KEY)
        self._label.pack()
        self._state, self._moment, self._alpha, self._running, self._level = "ready", 0.0, 0.0, False, 0.0
        self.update_idletasks()
        pass_clicks_through(self)

    def show_state(self, state: str) -> None:
        self._state = state
        if state in self.ACTIVE and not self._running:
            self._running = True
            area = w.RECT()
            winapi.user32.SystemParametersInfoW(48, 0, ctypes.byref(area), 0)  # screen without the taskbar
            gap = self._pixels // 10
            self.geometry(f"{self._pixels}x{self._pixels}+{area.right - self._pixels - gap}+{area.top + gap}")
            self.deiconify()
            self.attributes("-topmost", True)
            self._frame()

    def _frame(self) -> None:
        active = self._state in self.ACTIVE
        self._alpha = min(1.0, self._alpha + 0.25) if active else self._alpha - 0.2
        if self._alpha <= 0:
            self._running, self._alpha = False, 0.0
            self.withdraw()
            return
        self._moment += 0.045
        target = 0.75 if self._state == "speaking" else min(1.0, self._get_level() * 12)
        self._level += (target - self._level) * 0.4
        face = draw_badge(self._pixels, self._state if active else "listening", self._moment, self._level)
        flat = Image.new("RGBA", face.size, (*KEY, 255))
        flat.alpha_composite(face)
        self._picture = ImageTk.PhotoImage(flat.convert("RGB"), master=self)
        self._label.configure(image=self._picture)
        self.attributes("-alpha", self._alpha)
        self.after(45, self._frame)


class Pointer(tk.Toplevel):
    """A ring around the place he is showing, with a few words beside it. Mouse clicks go straight through it."""

    def __init__(self, parent):
        super().__init__(parent)
        self.withdraw()
        self.overrideredirect(True)
        clear = "#%02x%02x%02x" % KEY
        self.attributes("-topmost", True, "-transparentcolor", clear)
        self._scale = parent._get_window_scaling()
        self._ring = round(34 * self._scale)  # Its radius.
        self._canvas = tk.Canvas(self, bg=clear, highlightthickness=0, bd=0)
        self._canvas.pack(fill="both", expand=True)
        self._moment, self._middle, self._shown = 0.0, (0, 0), False
        self.update_idletasks()
        pass_clicks_through(self)

    @staticmethod
    def layout(place, words: tuple[int, int], ring: int, area: tuple[int, int, int, int]) -> tuple:
        """Where the window goes, the ring in it, and the words in it. The words go above the ring if there is no room below."""
        room, (wide, high) = round(ring * 1.5), words
        x, y = place
        left = min(max(x - wide // 2, area[0]), max(area[0], area[2] - wide))
        left = min(left, x - room)
        right = max(left + wide, x + room)
        below = y + room + high <= area[3]
        top = y - room - (0 if below else high)
        return (left, top, right - left, 2 * room + high), (x - left, y - top), (min(max(x - left, wide // 2), right - left - wide // 2), 2 * room + high // 2 if below else high // 2)

    def show(self, place, text: str) -> None:
        """place is on the desktop, in pixels. Without one, only the words are shown, at the bottom of the screen. Neither: hide it."""
        canvas, edge = self._canvas, round(10 * self._scale)
        canvas.delete("all")
        if not text:
            self._shown = False
            self.withdraw()
            return
        words = canvas.create_text(0, 0, text=text, fill="white", font=("Segoe UI Semibold", 13), width=round(420 * self._scale), justify="center")
        left, top, right, bottom = canvas.bbox(words)
        size = right - left + 2 * edge, bottom - top + 2 * edge
        area = self._screen_around(place)
        if place is None:
            box, self._middle, middle = ((area[0] + area[2] - size[0]) // 2, area[3] - size[1] - 6 * edge, *size), None, (size[0] // 2, size[1] // 2)
        else:
            box, self._middle, middle = self.layout(place, size, self._ring, area)
        half = size[0] // 2, size[1] // 2
        canvas.create_rectangle(middle[0] - half[0] + 1, middle[1] - half[1] + 1, middle[0] + half[0] - 1, middle[1] + half[1] - 1, fill="#141230", outline="#40E0D0", width=max(1, round(self._scale)))
        canvas.coords(words, *middle)
        canvas.tag_raise(words)
        self.geometry(f"{box[2]}x{box[3]}+{box[0]}+{box[1]}")
        self.deiconify()
        self.attributes("-topmost", True)
        if not self._shown:
            self._shown = True
            self._pulse()

    @staticmethod
    def _screen_around(place) -> tuple[int, int, int, int]:
        """The screen this place is on, without the taskbar."""
        info = (w.DWORD * 10)()
        info[0] = ctypes.sizeof(info)
        point = w.POINT(*(place or (0, 0)))
        winapi.user32.MonitorFromPoint.restype, winapi.user32.MonitorFromPoint.argtypes = w.HANDLE, [w.POINT, w.DWORD]
        winapi.user32.GetMonitorInfoW(w.HANDLE(winapi.user32.MonitorFromPoint(point, 2)), ctypes.byref(info))
        return tuple(ctypes.c_long(value).value for value in info[5:9])

    def _pulse(self) -> None:
        if not self._shown:
            return
        self._canvas.delete("ring")
        if self._middle:
            self._moment += 0.09
            x, y = self._middle
            for part, color, line in ((1.0, "#40E0D0", 4), (1.0 + 0.35 * (self._moment % 1), "#8AF3E8", 2)):
                size = self._ring * part
                self._canvas.create_oval(x - size, y - size, x + size, y + size, outline=color, width=line * self._scale, tags="ring")
        self.after(45, self._pulse)


class Board(tk.Toplevel):
    """The layer that marks are drawn on, over all screens. Clicks go through it, except while the user draws by hand."""

    def __init__(self, parent, drawing, changed=lambda: None):
        super().__init__(parent)
        self.withdraw()
        self.overrideredirect(True)
        clear = "#%02x%02x%02x" % KEY
        self.attributes("-topmost", True, "-transparentcolor", clear)
        self._drawing, self._scale, self._parent, self._changed = drawing, parent._get_window_scaling(), parent, changed
        self._canvas = tk.Canvas(self, bg=clear, highlightthickness=0, bd=0)
        self._canvas.pack(fill="both", expand=True)
        self._glow = glow = tk.Toplevel(parent)  # Highlights shine through, so they have a layer of their own.
        glow.withdraw()
        glow.overrideredirect(True)
        glow.attributes("-topmost", True, "-transparentcolor", clear, "-alpha", 0.38)
        self._shine = tk.Canvas(glow, bg=clear, highlightthickness=0, bd=0)
        self._shine.pack(fill="both", expand=True)
        glow.update_idletasks()
        pass_clicks_through(glow)
        self._pad = self._bar = None  # While drawing by hand: what catches the mouse, and the colors to choose from.
        self._color, self._line = "red", None
        self.update_idletasks()
        pass_clicks_through(self)

    @property
    def drawing_by_hand(self) -> bool:
        return self._pad is not None

    @staticmethod
    def _all_screens() -> tuple[int, int, int, int]:
        return tuple(winapi.user32.GetSystemMetrics(number) for number in (76, 77, 78, 79))  # left, top, width, height

    def refresh(self) -> None:
        marks = self._drawing.snapshot()
        bright = [mark for mark in marks if mark.kind == "highlight"]
        if not bright:
            self._glow.withdraw()
        if not marks and not self._pad:
            self.withdraw()
            return
        self._left, self._top, wide, high = self._all_screens()
        self.geometry(f"{wide}x{high}{self._left:+d}{self._top:+d}")
        self._canvas.delete("all")
        for mark in marks:
            if mark.kind != "highlight":
                self.paint(self._canvas, mark, self._left, self._top, self._scale)
        if bright:
            self._shine.delete("all")
            for mark in bright:
                self.paint(self._shine, mark, self._left, self._top, self._scale)
            self._glow.geometry(f"{wide}x{high}{self._left:+d}{self._top:+d}")
            self._glow.deiconify()
            self._glow.attributes("-topmost", True)
        self.deiconify()
        self.attributes("-topmost", True)
        for window in (self._pad, self._bar):
            if window:
                window.lift()

    @staticmethod
    def paint(canvas, mark, left: int, top: int, scale: float) -> None:
        from .ink import COLORS
        color, line = COLORS[mark.color], max(2, round(3 * scale))
        points = [(x - left, y - top) for x, y in mark.points]
        (x1, y1), (x2, y2) = points[0], points[-1]
        shade = {"width": line + round(3 * scale), "outline": "#202020"}
        if mark.kind == "circle":
            canvas.create_oval(x1, y1, x2, y2, **shade)
            canvas.create_oval(x1, y1, x2, y2, outline=color, width=line)
        elif mark.kind == "box":
            canvas.create_rectangle(x1, y1, x2, y2, **shade)
            canvas.create_rectangle(x1, y1, x2, y2, outline=color, width=line)
        elif mark.kind == "highlight":
            canvas.create_rectangle(x1, y1, x2, y2, fill=color, outline="")
        elif mark.kind in ("arrow", "line", "underline", "ink"):
            if len(points) == 1:
                points = points * 2
            flat, tip = [value for point in points for value in point], {"arrow": tk.LAST, "arrowshape": (round(14 * scale), round(18 * scale), round(7 * scale))} if mark.kind == "arrow" else {}
            style = {"capstyle": tk.ROUND, "joinstyle": tk.ROUND, "smooth": mark.kind == "ink" and len(points) > 2}
            if mark.color != "black":
                canvas.create_line(*flat, fill="#202020", width=line + round(2.5 * scale), **style, **tip)
            canvas.create_line(*flat, fill=color, width=line, **style, **tip)
        elif mark.kind == "cross":
            for ends in ((x1, y1, x2, y2), (x1, y2, x2, y1)):
                canvas.create_line(*ends, fill="#202020", width=line + round(3 * scale))
                canvas.create_line(*ends, fill=color, width=line)
        elif mark.kind == "panel":
            canvas.create_rectangle(x1, y1, x2, y2, fill="#141230", outline="#40E0D0", width=line - 1)
            canvas.create_text((x1 + x2) / 2, y1 + 26 * scale, text=mark.words, fill="white", font=("Segoe UI Semibold", 15))
        elif mark.kind == "node":
            canvas.create_rectangle(x1, y1, x2, y2, fill="#1F2A44", outline=color, width=line)
            canvas.create_text((x1 + x2) / 2, (y1 + y2) / 2, text=mark.words, fill="white", font=("Segoe UI", 12), width=x2 - x1 - 12 * scale, justify="center")
        else:  # A label, or the words on an arrow.
            words = canvas.create_text(x1, y1, text=mark.words, fill="white", font=("Segoe UI Semibold", 13 if mark.kind == "label" else 10), width=round(360 * scale), justify="center")
            box, edge = canvas.bbox(words), round((8 if mark.kind == "label" else 3) * scale)
            canvas.create_rectangle(box[0] - edge, box[1] - edge, box[2] + edge, box[3] + edge, fill="#141230", outline=color if mark.kind == "label" else "#141230", width=max(1, line // 2))
            canvas.tag_raise(words)

    # --- Drawing by hand ---

    def pen(self, on: bool) -> None:
        if not on:
            for window in (self._pad, self._bar):
                if window:
                    window.destroy()
            self._pad = self._bar = None
            self.refresh()
            return
        if self._pad:
            return
        left, top, wide, high = self._all_screens()
        self._pad = pad = tk.Toplevel(self._parent, bg="black", cursor="pencil")
        pad.overrideredirect(True)
        pad.attributes("-topmost", True, "-alpha", 0.01)  # Can't be seen, but it gets the mouse instead of the apps below.
        pad.geometry(f"{wide}x{high}{left:+d}{top:+d}")
        pad.bind("<Button-1>", self._begin)
        pad.bind("<B1-Motion>", self._go_on)
        pad.bind("<ButtonRelease-1>", lambda _event: self._finish())
        self._bar = bar = tk.Toplevel(self._parent, bg="#141230")
        bar.overrideredirect(True)
        bar.attributes("-topmost", True)
        from .ink import COLORS
        size, buttons = round(30 * self._scale), []
        for name in ("red", "green", "blue", "yellow", "white", "black"):
            button = tk.Frame(bar, width=size, height=size, bg=COLORS[name], highlightthickness=3, highlightbackground="#141230", cursor="hand2")
            button.pack(side="left", padx=4, pady=8)
            button.bind("<Button-1>", lambda _event, name=name: self._choose(name))
            buttons.append((name, button))
        self._buttons = buttons
        for words, does in (("Eraser", lambda: self._choose("eraser")), ("Clear", self._clear), ("Done", lambda: self.pen(False))):
            tk.Button(bar, text=words, command=does, bg="#1F2A44", fg="white", relief="flat", font=("Segoe UI", 11), padx=12).pack(side="left", padx=4, pady=8)
        bar.update_idletasks()
        bar.geometry(f"+{(bar.winfo_screenwidth() - bar.winfo_reqwidth()) // 2}+{round(18 * self._scale)}")
        self._choose(self._color if self._color != "eraser" else "red")
        self.refresh()

    def _choose(self, name: str) -> None:
        self._color = name
        for other, button in self._buttons:
            button.configure(highlightbackground="#40E0D0" if other == name else "#141230")

    def _clear(self) -> None:
        self._drawing.erase("all")
        self.refresh()

    def _begin(self, event) -> None:
        from .ink import Mark
        if self._color == "eraser":
            self._rub(event)
            return
        self._line = Mark("ink", [(event.x_root, event.y_root)], self._color)

    def _go_on(self, event) -> None:
        if self._color == "eraser":
            self._rub(event)
        elif self._line and math.dist(self._line.points[-1], (event.x_root, event.y_root)) > 2:
            one, other = self._line.points[-1], (event.x_root, event.y_root)
            self._line.points.append(other)
            from .ink import COLORS
            self._canvas.create_line(one[0] - self._left, one[1] - self._top, other[0] - self._left, other[1] - self._top, fill=COLORS[self._color], width=max(2, round(3 * self._scale)), capstyle=tk.ROUND)

    def _finish(self) -> None:
        if self._line:
            self._drawing.add(self._line)
            self._line = None
            self.refresh()

    def _rub(self, event) -> None:
        mark = self._drawing.nearest(event.x_root, event.y_root, 24 * self._scale)
        if mark:
            with self._drawing._lock:
                self._drawing.marks = [other for other in self._drawing.marks if other is not mark]
            self.refresh()
