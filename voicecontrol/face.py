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

    ACTIVE = {"listening", "thinking", "speaking", "confirming", "learning"}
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
