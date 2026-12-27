"""Takes pictures of the screen for the local AI, and clicks where it points.

Pictures stay in memory. They are never saved, and only go to the AI on this PC.
"""
from __future__ import annotations

import ctypes
import io
import os
import time
from ctypes import wintypes as w
from dataclasses import dataclass

from . import winapi

WIDTH = 1120  # Wide enough to read text, small enough to be quick.
_HIDDEN, _VISIBLE = 0x11, 0  # Whether a window shows up in screen captures.

user32 = winapi.user32
user32.MonitorFromWindow.argtypes = [w.HWND, w.DWORD]
user32.MonitorFromWindow.restype = w.HANDLE
user32.SetWindowDisplayAffinity.argtypes = [w.HWND, w.DWORD]
user32.WindowFromPoint.argtypes = [w.POINT]
user32.WindowFromPoint.restype = w.HWND
user32.GetAncestor.argtypes = [w.HWND, w.UINT]
user32.GetAncestor.restype = w.HWND


gdi32 = ctypes.WinDLL("gdi32")  # Its own copy, so that these types reach nobody else.
for _function, _gives, _takes in ((user32.GetDC, w.HDC, [w.HWND]), (user32.ReleaseDC, ctypes.c_int, [w.HWND, w.HDC]), (gdi32.CreateCompatibleDC, w.HDC, [w.HDC]),
                                  (gdi32.CreateCompatibleBitmap, w.HBITMAP, [w.HDC, ctypes.c_int, ctypes.c_int]), (gdi32.SelectObject, w.HGDIOBJ, [w.HDC, w.HGDIOBJ]),
                                  (gdi32.DeleteObject, w.BOOL, [w.HGDIOBJ]), (gdi32.DeleteDC, w.BOOL, [w.HDC]), (gdi32.SetStretchBltMode, ctypes.c_int, [w.HDC, ctypes.c_int]),
                                  (gdi32.StretchBlt, w.BOOL, [w.HDC, *[ctypes.c_int] * 4, w.HDC, *[ctypes.c_int] * 4, w.DWORD]),
                                  (gdi32.GetDIBits, ctypes.c_int, [w.HDC, w.HBITMAP, w.UINT, w.UINT, ctypes.c_void_p, ctypes.c_void_p, w.UINT])):
    _function.restype, _function.argtypes = _gives, _takes


class _MonitorInfo(ctypes.Structure):
    _fields_ = [("size", w.DWORD), ("area", w.RECT), ("work", w.RECT), ("flags", w.DWORD)]


user32.GetMonitorInfoW.argtypes = [w.HANDLE, ctypes.c_void_p]  # Not the type of this file: everyday.py and face.py call it with their own.

try:  # Work in real pixels, so clicks land where the picture shows them.
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except OSError:
    pass  # The window toolkit has already set it.


@dataclass
class Picture:
    data: bytes  # a JPEG
    box: tuple[int, int, int, int]  # left, top, right, bottom on the desktop
    full: object = None  # the picture before it was shrunk
    shown: tuple | None = None  # as Claude gets it, once that was needed

    def position(self, x: float, y: float) -> tuple[int, int]:
        """Desktop position of a point given from 0 to 1000 across and down the picture."""
        left, top, right, bottom = self.box
        return (round(left + min(max(x, 0), 1000) / 1000 * (right - left - 1)),
                round(top + min(max(y, 0), 1000) / 1000 * (bottom - top - 1)))

    def relative(self, position: tuple[int, int]) -> tuple[float, float] | None:
        """The other way round: from 0 to 1000 across and down the picture, for a place on the desktop. None if it isn't in the picture."""
        left, top, right, bottom = self.box
        x, y = position
        return ((x - left) * 1000 / max(right - left - 1, 1), (y - top) * 1000 / max(bottom - top - 1, 1)) if left <= x < right and top <= y < bottom else None

    def zoom(self, position: tuple[int, int], width: int = 640, height: int = 400) -> "Picture":
        """The part of this picture around a point, at full sharpness."""
        left, top, right, bottom = self.box
        x = min(max(position[0] - width // 2, left), max(left, right - width))
        y = min(max(position[1] - height // 2, top), max(top, bottom - height))
        part = self.full.crop((x - left, y - top, min(x + width, right) - left, min(y + height, bottom) - top))
        return Picture(_packed(part), (x, y, x + part.width, y + part.height), part)


def _packed(image) -> bytes:
    data = io.BytesIO()
    image.convert("RGB").save(data, "JPEG", quality=90)
    return data.getvalue()


PASSWORD_APPS = {"1password", "bitwarden", "keepass", "keepassxc", "dashlane", "lastpass", "protonpass", "proton pass", "nordpass", "enpass", "roboform", "credentialuibroker"}
only_app = ""  # The process of the only app that may be seen, if the user wants that.


def black_parts(windows: list[tuple[str, tuple]], only: str = "") -> list[tuple[tuple, bool]]:
    """What to paint black in a picture of the screen, given the windows from front to back: (process, place). Password managers always,
    and with only, everything but that app. Returns (place, is it to be seen?) from back to front."""
    return [(place, process == only if only else process not in PASSWORD_APPS) for process, place in reversed(windows) if only or process in PASSWORD_APPS]


def _hide_secrets(image, box):
    """Paint over what the AI must not see."""
    from PIL import Image
    windows = [(window.process, _place_of(window.hwnd)) for window in winapi.list_windows() if not user32.IsIconic(window.hwnd)]
    parts = black_parts([(process, place) for process, place in windows if place], only_app)
    if not parts and not only_app:
        return image
    seen = Image.new("RGB", image.size) if only_app else image.copy()
    for (left, top, right, bottom), visible in parts:
        area = max(0, left - box[0]), max(0, top - box[1]), min(image.width, right - box[0]), min(image.height, bottom - box[1])
        if area[0] < area[2] and area[1] < area[3]:
            seen.paste(image.crop(area) if visible else (0, 0, 0), area if not visible else area[:2])
    return seen


def _place_of(hwnd) -> tuple | None:
    place = w.RECT()
    if winapi.dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(place), ctypes.sizeof(place)):
        return None
    return place.left, place.top, place.right, place.bottom


def _own_windows() -> list[int]:
    return [window.hwnd for window in winapi.list_windows(include_self=True) if window.pid == os.getpid()]


def _monitor_box() -> tuple[int, int, int, int]:
    """The monitor with the window the user is working in."""
    window = winapi.current_window()
    info = _MonitorInfo(size=ctypes.sizeof(_MonitorInfo))
    user32.GetMonitorInfoW(user32.MonitorFromWindow(window.hwnd if window else None, 1), ctypes.byref(info))
    return info.area.left, info.area.top, info.area.right, info.area.bottom


def _tiny(box: tuple[int, int, int, int], wide: int = 720):
    """A very small grey picture of the screen, as numbers. It takes half the time of a real one, and is only good for comparing."""
    import numpy as np
    left, top, right, bottom = box
    high = max(4, round(wide * (bottom - top) / (right - left)) // 4 * 4)
    screen = user32.GetDC(None)
    memory = gdi32.CreateCompatibleDC(screen)
    small = gdi32.CreateCompatibleBitmap(screen, wide, high)
    before = gdi32.SelectObject(memory, small)
    try:
        gdi32.SetStretchBltMode(memory, 3)  # Only every so many dots, which is quickest.
        if not gdi32.StretchBlt(memory, 0, 0, wide, high, screen, left, top, right - left, bottom - top, 0x00CC0020):
            return None
        gdi32.SelectObject(memory, before)
        about = (ctypes.c_uint32 * 10)(40, wide, (-high) & 0xFFFFFFFF, 1 | 32 << 16)
        dots = np.empty((high, wide, 4), np.uint8)
        gdi32.GetDIBits(memory, small, 0, high, dots.ctypes.data, about, 0)
        return dots[:, :, 1].reshape(high // 4, 4, wide // 4, 4).mean(axis=(1, 3), dtype=np.float32)  # Sixteen of them together, so that a blinking cursor doesn't count.
    finally:
        gdi32.SelectObject(memory, before)
        gdi32.DeleteObject(small)
        gdi32.DeleteDC(memory)
        user32.ReleaseDC(None, screen)


class Stillness:
    """Has the screen stopped changing? A video that goes on playing in its own place counts as standing still, because waiting for it is no use."""
    CHANGE, OFTEN, BIG = 24, 4, 0.03  # Of 255 | so many times in a row at the same place | of the screen: less than that can be a sign that something is loading

    def __init__(self, take=None):
        self._take, self._last, self._moving = take or (lambda: _tiny(_monitor_box())), None, None

    def now(self) -> bool:
        import numpy as np
        dots, last = self._take(), self._last
        self._last = dots
        if dots is None or last is None or dots.shape != last.shape:
            self._moving = None
            return False
        changed = np.abs(dots - last) >= self.CHANGE
        if not changed.any():
            return True
        rows, columns = np.nonzero(changed)
        area = rows.min(), rows.max(), columns.min(), columns.max()
        if self._moving is not None and all(abs(one - other) <= 12 for one, other in zip(area, self._moving[0])):
            self._moving = self._moving[0], self._moving[1] + 1
        else:
            self._moving = area, 1
        size = (area[1] - area[0] + 1) * (area[3] - area[2] + 1) / dots.size
        return self._moving[1] >= self.OFTEN and self.BIG <= size <= 0.6


_keeping, _kept = False, set()  # During a longer job this app's windows stay out of the pictures, instead of hiding again for each one.


def keep_out(on: bool) -> None:
    global _keeping
    _keeping = on
    while not on and _kept:
        user32.SetWindowDisplayAffinity(_kept.pop(), _VISIBLE)


def take_picture(box: tuple[int, int, int, int] | None = None) -> Picture:
    """Picture of the monitor in use, without this app's own window in it."""
    from PIL import Image, ImageGrab
    box = box or _monitor_box()
    own = [hwnd for hwnd in _own_windows() if hwnd not in _kept]
    try:
        for hwnd in own:
            user32.SetWindowDisplayAffinity(hwnd, _HIDDEN)
        if own:
            time.sleep(0.06)  # Let Windows redraw without them.
        image = _hide_secrets(ImageGrab.grab(box, all_screens=True), box)
    finally:
        if _keeping:
            _kept.update(own)
        else:
            for hwnd in own:
                user32.SetWindowDisplayAffinity(hwnd, _VISIBLE)
    full = image
    if image.width >= WIDTH * 2:
        image = image.reduce(image.width // WIDTH)
    if image.width > WIDTH:
        image = image.resize((WIDTH, round(image.height * WIDTH / image.width)), Image.BILINEAR)
    return Picture(_packed(image), box, full)


def drag(start: tuple[int, int], end: tuple[int, int], stopped=lambda: False) -> bool:
    """Drag with the mouse, slowly enough for every app to notice. Never leaves the button pressed. False if it was stopped on the way."""
    from pynput.mouse import Button, Controller
    mouse = Controller()
    mouse.position = start
    time.sleep(0.08)
    mouse.press(Button.left)
    try:
        time.sleep(0.12)
        for part in range(1, 26):
            if stopped():
                mouse.position = start  # Dropped where it was, so nothing moves.
                time.sleep(0.05)
                return False
            mouse.position = tuple(round(a + (b - a) * part / 25) for a, b in zip(start, end))
            time.sleep(0.014)
        time.sleep(0.15)  # Folders and tabs need a moment to notice what is held over them.
        return True
    finally:
        mouse.release(Button.left)


def click(position: tuple[int, int], action: str = "click") -> None:
    from pynput.mouse import Button, Controller
    under = user32.GetAncestor(user32.WindowFromPoint(w.POINT(*position)), 2)
    if under in _own_windows():  # This app's window is in the way, so move it out of the way first.
        user32.ShowWindow(under, winapi.SW_MINIMIZE)
        time.sleep(0.4)
    mouse = Controller()
    mouse.position = position
    time.sleep(0.05)
    if action != "hover":
        mouse.click({"right_click": Button.right, "middle_click": Button.middle}.get(action, Button.left), {"double_click": 2, "triple_click": 3}.get(action, 1))
