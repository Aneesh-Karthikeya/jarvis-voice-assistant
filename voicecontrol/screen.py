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


class _MonitorInfo(ctypes.Structure):
    _fields_ = [("size", w.DWORD), ("area", w.RECT), ("work", w.RECT), ("flags", w.DWORD)]


user32.GetMonitorInfoW.argtypes = [w.HANDLE, ctypes.POINTER(_MonitorInfo)]

try:  # Work in real pixels, so clicks land where the picture shows them.
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except OSError:
    pass  # The window toolkit has already set it.


@dataclass
class Picture:
    data: bytes  # a JPEG
    box: tuple[int, int, int, int]  # left, top, right, bottom on the desktop
    full: object = None  # the picture before it was shrunk

    def position(self, x: float, y: float) -> tuple[int, int]:
        """Desktop position of a point given from 0 to 1000 across and down the picture."""
        left, top, right, bottom = self.box
        return (round(left + min(max(x, 0), 1000) / 1000 * (right - left - 1)),
                round(top + min(max(y, 0), 1000) / 1000 * (bottom - top - 1)))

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


def _own_windows() -> list[int]:
    return [window.hwnd for window in winapi.list_windows(include_self=True) if window.pid == os.getpid()]


def _monitor_box() -> tuple[int, int, int, int]:
    """The monitor with the window the user is working in."""
    window = winapi.current_window()
    info = _MonitorInfo(size=ctypes.sizeof(_MonitorInfo))
    user32.GetMonitorInfoW(user32.MonitorFromWindow(window.hwnd if window else None, 1), ctypes.byref(info))
    return info.area.left, info.area.top, info.area.right, info.area.bottom


def take_picture(box: tuple[int, int, int, int] | None = None) -> Picture:
    """Picture of the monitor in use, without this app's own window in it."""
    from PIL import Image, ImageGrab
    box = box or _monitor_box()
    own = _own_windows()
    try:
        for hwnd in own:
            user32.SetWindowDisplayAffinity(hwnd, _HIDDEN)
        if own:
            time.sleep(0.06)  # Let Windows redraw without them.
        image = ImageGrab.grab(box, all_screens=True)
    finally:
        for hwnd in own:
            user32.SetWindowDisplayAffinity(hwnd, _VISIBLE)
    full = image
    if image.width >= WIDTH * 2:
        image = image.reduce(image.width // WIDTH)
    if image.width > WIDTH:
        image = image.resize((WIDTH, round(image.height * WIDTH / image.width)), Image.BILINEAR)
    return Picture(_packed(image), box, full)


def click(position: tuple[int, int], action: str = "click") -> None:
    from pynput.mouse import Button, Controller
    under = user32.GetAncestor(user32.WindowFromPoint(w.POINT(*position)), 2)
    if under in _own_windows():  # This app's window is in the way, so move it out of the way first.
        user32.ShowWindow(under, winapi.SW_MINIMIZE)
        time.sleep(0.4)
    mouse = Controller()
    mouse.position = position
    time.sleep(0.05)
    mouse.click(Button.right if action == "right_click" else Button.left, 2 if action == "double_click" else 1)
