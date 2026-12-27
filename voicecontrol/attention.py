"""What the user does with mouse and keyboard while Jarvis works: Esc twice stops him, and he waits while they are busy.

It only looks at the Esc key and the mouse buttons, and at when something was last pressed or moved. It never sees what is typed.
"""
from __future__ import annotations

import ctypes
import math
import threading
import time
from ctypes import wintypes as w

ESC, LEFT, RIGHT = 0x1B, 0x01, 0x02
_user32 = ctypes.WinDLL("user32")
_user32.GetAsyncKeyState.argtypes, _user32.GetAsyncKeyState.restype = [ctypes.c_int], ctypes.c_short
own_escape = float("-inf")  # When Jarvis himself last pressed Esc, which doesn't count.


class _LastInput(ctypes.Structure):
    _fields_ = [("size", w.UINT), ("tick", w.DWORD)]


def is_down(key: int) -> bool:
    return bool(_user32.GetAsyncKeyState(key) & 0x8000)


def last_input() -> int:
    """When a key was pressed or the mouse was used, in milliseconds. Also counts what Jarvis does himself."""
    info = _LastInput(ctypes.sizeof(_LastInput))
    _user32.GetLastInputInfo(ctypes.byref(info))
    return info.tick


def cursor() -> tuple[int, int]:
    point = w.POINT()
    _user32.GetCursorPos(ctypes.byref(point))
    return point.x, point.y


class Twice:
    """Was a key pressed twice within a second?"""

    def __init__(self, within: float = 1.0):
        self._within, self._was, self._first = within, False, float("-inf")

    def __call__(self, down: bool, now: float) -> bool:
        pressed, self._was = down and not self._was, down
        if not pressed:
            return False
        twice = now - self._first <= self._within
        self._first = float("-inf") if twice else now
        return twice


class EscapeTwice(threading.Thread):
    """Calls stop() when the user presses Esc twice within a second. It looks at that key only while is_active() says so."""

    def __init__(self, is_active, stop):
        super().__init__(daemon=True, name="escape")
        self._is_active, self._stop_him, self._open = is_active, stop, True

    def run(self) -> None:
        twice = Twice()
        while self._open:
            if not self._is_active():
                twice = Twice()
                time.sleep(0.1)
                continue
            now = time.monotonic()
            if twice(is_down(ESC) and now - own_escape > 0.5, now):
                self._stop_him()
            time.sleep(0.015)

    def close(self) -> None:
        self._open = False


class Touch:
    """Has the user used the mouse or keyboard since Jarvis last did something?"""
    NUDGE = 25  # Pixels. Less is only the table shaking.

    def __init__(self):
        self._place, self._tick = None, 0

    def mark(self) -> None:
        """From here on, everything comes from the user."""
        self._place, self._tick = cursor(), last_input()

    def forget(self) -> None:
        self._place = None

    def touched(self) -> bool:
        if self._place is None or (last_input() - self._tick) & 0xFFFFFFFF < 60:  # The end of his own click or typing.
            return False
        moved = math.dist(cursor(), self._place)
        return moved == 0 or moved > self.NUDGE  # Not moved at all means a key, a button or the wheel.

    @staticmethod
    def quiet_for() -> float:
        """Seconds since anything was pressed or moved."""
        return ((ctypes.WinDLL("kernel32").GetTickCount() - last_input()) & 0xFFFFFFFF) / 1000
