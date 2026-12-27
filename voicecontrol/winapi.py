"""Thin wrappers around the Windows functions the app needs."""
from __future__ import annotations

import ctypes
import os
import threading
import time
from ctypes import wintypes as w
from dataclasses import dataclass
from pathlib import Path

import psutil

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
ole32 = ctypes.WinDLL("ole32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi")
powrprof = ctypes.WinDLL("powrprof", use_last_error=True)

_EnumProc = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
user32.EnumWindows.argtypes = [_EnumProc, w.LPARAM]
user32.IsWindowVisible.argtypes = [w.HWND]
user32.IsWindow.argtypes = [w.HWND]
user32.IsIconic.argtypes = [w.HWND]
user32.GetWindowTextLengthW.argtypes = [w.HWND]
user32.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
user32.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
user32.GetWindowThreadProcessId.restype = w.DWORD
user32.GetWindowLongW.argtypes = [w.HWND, ctypes.c_int]
user32.GetWindowLongW.restype = ctypes.c_long
user32.ShowWindow.argtypes = [w.HWND, ctypes.c_int]
user32.SetForegroundWindow.argtypes = [w.HWND]
user32.GetForegroundWindow.restype = w.HWND
user32.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
user32.RegisterHotKey.argtypes = [w.HWND, ctypes.c_int, w.UINT, w.UINT]
user32.GetMessageW.argtypes = [ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT]
user32.PostThreadMessageW.argtypes = [w.DWORD, w.UINT, w.WPARAM, w.LPARAM]
user32.keybd_event.argtypes = [w.BYTE, w.BYTE, w.DWORD, ctypes.c_size_t]
dwmapi.DwmGetWindowAttribute.argtypes = [w.HWND, w.DWORD, ctypes.c_void_p, w.DWORD]
kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, w.BOOL, w.LPCWSTR]
kernel32.CreateMutexW.restype = w.HANDLE

SW_MAXIMIZE, SW_MINIMIZE, SW_RESTORE = 3, 6, 9
WM_CLOSE, WM_QUIT, WM_HOTKEY = 0x0010, 0x0012, 0x0312


# --- Windows on screen -------------------------------------------------------

@dataclass(frozen=True)
class Window:
    hwnd: int
    title: str
    pid: int
    process: str  # for example "chrome"


def list_windows(include_self: bool = False) -> list[Window]:
    """Visible app windows, front-most first."""
    found: list[Window] = []

    def visit(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if not length or user32.GetWindowLongW(hwnd, -20) & 0x80:  # tool window
            return True
        cloaked = w.DWORD(0)
        dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
        if cloaked.value:
            return True
        buffer = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buffer, length + 1)
        pid = w.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == os.getpid() and not include_self:
            return True
        try:
            process = Path(psutil.Process(pid.value).name()).stem.lower()
        except psutil.Error:
            process = ""
        if process == "explorer" and buffer.value == "Program Manager":
            return True  # the desktop itself
        found.append(Window(hwnd, buffer.value, pid.value, process))
        return True

    user32.EnumWindows(_EnumProc(visit), 0)
    return found


def fills_screen(hwnd: int) -> bool:
    """Does the window cover its whole screen, as a video does in full screen?"""
    class Screen(ctypes.Structure):
        _fields_ = [("size", w.DWORD), ("all", w.RECT), ("work", w.RECT), ("flags", w.DWORD)]
    place, screen = w.RECT(), Screen()
    screen.size = ctypes.sizeof(screen)
    user32.MonitorFromWindow.restype = w.HMONITOR
    if not user32.GetWindowRect(w.HWND(hwnd), ctypes.byref(place)) or not user32.GetMonitorInfoW(w.HMONITOR(user32.MonitorFromWindow(w.HWND(hwnd), 2)), ctypes.byref(screen)):
        return False
    return place.left <= screen.all.left and place.top <= screen.all.top and place.right >= screen.all.right and place.bottom >= screen.all.bottom


def current_window() -> Window | None:
    """The window the user is working in, ignoring this app's own window."""
    front = user32.GetForegroundWindow()
    windows = list_windows()
    for window in windows:
        if window.hwnd == front:
            return window
    for window in windows:
        if not user32.IsIconic(window.hwnd):
            return window
    return None


def focus(window: Window) -> bool:
    if user32.IsIconic(window.hwnd):
        user32.ShowWindow(window.hwnd, SW_RESTORE)
    if user32.GetForegroundWindow() == window.hwnd:
        return True
    # Windows only lets a background app change focus right after a key press.
    user32.keybd_event(0x12, 0, 0, 0)
    user32.keybd_event(0x12, 0, 2, 0)
    user32.SetForegroundWindow(window.hwnd)
    for _ in range(10):
        time.sleep(0.05)
        if user32.GetForegroundWindow() == window.hwnd:
            return True
    return False


def show(window: Window, command: int) -> None:
    user32.ShowWindow(window.hwnd, command)


def ask_to_close(window: Window) -> None:
    """Same as clicking X, so the app can still offer to save work."""
    user32.PostMessageW(window.hwnd, WM_CLOSE, 0, 0)


# --- Folders -----------------------------------------------------------------

class _GUID(ctypes.Structure):
    _fields_ = [("a", w.DWORD), ("b", w.WORD), ("c", w.WORD), ("d", w.BYTE * 8)]


_FOLDER_IDS = {
    "desktop": "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}",
    "documents": "{FDD39AD0-238F-46AF-ADB4-6C85480369C7}",
    "downloads": "{374DE290-123F-4565-9164-39C4925E467B}",
    "pictures": "{33E28130-4E1E-4676-835A-98395C3BC3BB}",
    "music": "{4BD8D571-6D19-48D3-BE97-422220080E43}",
    "videos": "{18989B1D-99B5-455B-841C-AB7C74E4DDFC}",
}
shell32.SHGetKnownFolderPath.argtypes = [
    ctypes.POINTER(_GUID), w.DWORD, w.HANDLE, ctypes.POINTER(ctypes.c_void_p)]
ole32.CLSIDFromString.argtypes = [w.LPCWSTR, ctypes.POINTER(_GUID)]
ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]


def known_folder(name: str) -> Path:
    """Real location of Documents, Desktop and so on, even if OneDrive moved it."""
    guid, pointer = _GUID(), ctypes.c_void_p()
    ole32.CLSIDFromString(_FOLDER_IDS[name], ctypes.byref(guid))
    if shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(pointer)) != 0:
        return Path.home() / name.title()
    try:
        return Path(ctypes.wstring_at(pointer.value))
    finally:
        ole32.CoTaskMemFree(pointer)


KNOWN_FOLDERS = tuple(_FOLDER_IDS)


# --- System ------------------------------------------------------------------

shell32.SHEmptyRecycleBinW.argtypes = [w.HWND, w.LPCWSTR, w.DWORD]
shell32.SHEmptyRecycleBinW.restype = ctypes.c_long
user32.SendMessageTimeoutW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPCWSTR, w.UINT, w.UINT, ctypes.c_void_p]


def empty_recycle_bin() -> None:
    result = shell32.SHEmptyRecycleBinW(None, None, 1 | 2 | 4)  # no Windows question, progress or sound
    if result not in (0, -2147418113):  # The second one means it was already empty.
        raise OSError("Windows couldn't empty the Recycle Bin")


def announce_theme_change() -> None:
    """Tell open windows to pick up a light or dark theme change."""
    user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, "ImmersiveColorSet", 2, 200, None)


# --- Power -------------------------------------------------------------------

def lock_pc() -> None:
    if not user32.LockWorkStation():
        raise OSError("Windows refused to lock the screen")


def sleep_pc() -> None:
    if not powrprof.SetSuspendState(0, 0, 0):
        raise OSError("Windows refused to sleep")


# --- Global hotkey -----------------------------------------------------------

_MODIFIERS = {"alt": 1, "ctrl": 2, "shift": 4, "win": 8}


def parse_hotkey(text: str) -> tuple[int, int]:
    modifiers, key = 0, None
    for part in text.lower().replace(" ", "").split("+"):
        if part in _MODIFIERS:
            modifiers |= _MODIFIERS[part]
        elif part == "space":
            key = 0x20
        elif len(part) == 1 and part.isascii() and part.isalnum():
            key = ord(part.upper())
        elif part.startswith("f") and part[1:].isdigit() and 1 <= int(part[1:]) <= 24:
            key = 0x6F + int(part[1:])
        else:
            raise ValueError(f"unknown key '{part}' in hotkey '{text}'")
    if key is None or not modifiers:
        raise ValueError(f"hotkey '{text}' needs a modifier and a key, such as ctrl+alt+j")
    return modifiers, key


class Hotkey(threading.Thread):
    """Registers one system-wide shortcut. It does not see any other typing."""

    def __init__(self, text: str, on_press, on_error):
        super().__init__(daemon=True, name="hotkey")
        self.text, self.on_press, self.on_error = text, on_press, on_error
        self._thread_id = 0

    def run(self) -> None:
        self._thread_id = kernel32.GetCurrentThreadId()
        try:
            modifiers, key = parse_hotkey(self.text)
        except ValueError as error:
            self.on_error(str(error))
            return
        if not user32.RegisterHotKey(None, 1, modifiers | 0x4000, key):
            self.on_error(f"The shortcut {self.text} is already used by another app.")
            return
        message = w.MSG()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == WM_HOTKEY:
                self.on_press()
        user32.UnregisterHotKey(None, 1)

    def stop(self) -> None:
        if self._thread_id:
            user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)


_mutex = None


def is_only_instance() -> bool:
    global _mutex
    _mutex = kernel32.CreateMutexW(None, False, "VoiceControl-single-instance")
    return ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS
