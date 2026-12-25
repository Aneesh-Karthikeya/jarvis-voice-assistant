"""Starting with Windows, the shortcut, and bringing a running Jarvis to the front."""
from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import time
import winreg
from ctypes import wintypes as w
from pathlib import Path

from .settings import APP_DIR

NAME = "Jarvis"
AGAIN = 77  # Jarvis ends with this code if he wants to be started again.
APP_ID = "Jarvis.VoiceAssistant"
SHORTCUT = APP_DIR / "Jarvis.lnk"
_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.CreateEventW.argtypes = [ctypes.c_void_p, w.BOOL, w.BOOL, w.LPCWSTR]
_kernel32.CreateEventW.restype = w.HANDLE
_kernel32.SetEvent.argtypes = [w.HANDLE]
_kernel32.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]


def _python() -> Path:
    return Path(sys.prefix) / "Scripts" / "pythonw.exe"


def set_start_with_windows(on: bool) -> None:
    """Add or remove Jarvis in the user's own list of apps that start with Windows."""
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as key:
        if on:
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, f'"{_python()}" "{APP_DIR / "main.py"}" --background')
        else:
            try:
                winreg.DeleteValue(key, NAME)
            except FileNotFoundError:
                pass


def write_shortcut(icon: str) -> None:
    """A shortcut with the Jarvis icon, inside the app folder."""
    from comtypes.client import CreateObject
    shortcut = CreateObject("WScript.Shell", dynamic=True).CreateShortcut(str(SHORTCUT))
    shortcut.TargetPath = str(_python())
    shortcut.Arguments = f'"{APP_DIR / "main.py"}"'
    shortcut.WorkingDirectory = str(APP_DIR)
    shortcut.IconLocation = f"{icon},0"
    shortcut.Description = "Jarvis voice assistant"
    shortcut.Save()


def brand_window(hwnd: int, icon: str) -> None:
    """Make the taskbar treat this window as Jarvis instead of Python, also when it is pinned."""
    from win32com.propsys import propsys, pscon
    store = propsys.SHGetPropertyStoreForWindow(hwnd, propsys.IID_IPropertyStore)
    for name, value in ((pscon.PKEY_AppUserModel_RelaunchCommand, f'"{_python()}" "{APP_DIR / "main.py"}"'),
                        (pscon.PKEY_AppUserModel_RelaunchDisplayNameResource, NAME),
                        (pscon.PKEY_AppUserModel_RelaunchIconResource, f"{icon},0"),
                        (pscon.PKEY_AppUserModel_ID, APP_ID)):  # The ID goes last, as Windows requires.
        store.SetValue(name, propsys.PROPVARIANTType(value))
    store.Commit()


def crashed(code: int) -> bool:
    """Did a program that ended with this code break down? Quitting it, or ending it in the Task Manager, gives other codes."""
    return code & 0xFFFFFFFF >= 0xC0000000 and code & 0xFFFFFFFF not in (0xFFFFFFFF, 0xC000013A)  # The last one is Ctrl+C, or Windows closing it.


_watcher: subprocess.Popen | None = None
_began = time.monotonic()


def can_start_again() -> bool:
    """Not right after starting, because then it would only happen again and again."""
    return _watcher is not None and time.monotonic() - _began > 90


def start_again() -> None:
    """End this program. The watcher starts it anew."""
    if _watcher.poll() is not None:
        start_watcher()
        time.sleep(3)  # Until it is watching.
    os._exit(AGAIN)


def start_watcher() -> None:
    """A tiny second program that starts Jarvis again if he breaks down, for example because the graphics memory is full."""
    global _watcher
    _watcher = subprocess.Popen([str(_python()), str(APP_DIR / "main.py"), "--watch", str(os.getpid())], cwd=APP_DIR, close_fds=True,
                     creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)


def watch(pid: int, again=None) -> int | None:
    """Wait until that program ends. If it asked for it, or broke down after more than a minute, start Jarvis again, in the background."""
    _kernel32.OpenProcess.restype, _kernel32.OpenProcess.argtypes = w.HANDLE, [w.DWORD, w.BOOL, w.DWORD]
    handle = _kernel32.OpenProcess(0x00100000 | 0x1000, False, pid)  # To wait for it, and to ask how it ended.
    if not handle:
        return None
    began, code = time.monotonic(), w.DWORD()
    _kernel32.WaitForSingleObject(handle, 0xFFFFFFFF)
    _kernel32.GetExitCodeProcess.argtypes = [w.HANDLE, ctypes.POINTER(w.DWORD)]
    _kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
    if code.value == AGAIN or crashed(code.value) and time.monotonic() - began > 60:  # Sooner, it would only happen again and again.
        (again or (lambda: subprocess.Popen([str(_python()), str(APP_DIR / "main.py"), "--background"], cwd=APP_DIR)))()
    return code.value


class ShowSignal:
    """Lets a second start tell the running Jarvis to open its window."""

    def __init__(self):
        self._event = _kernel32.CreateEventW(None, False, False, "Jarvis-show-window")

    def send(self) -> None:
        _kernel32.SetEvent(self._event)

    def received(self) -> bool:
        return _kernel32.WaitForSingleObject(self._event, 0) == 0
