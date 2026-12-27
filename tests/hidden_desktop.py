"""Runs a program on a Windows desktop of its own that is never shown, so tests can use real windows without anyone seeing them."""
import ctypes
import subprocess
import sys
from ctypes import wintypes as w


class _Start(ctypes.Structure):
    _fields_ = [("size", w.DWORD), ("_1", w.LPWSTR), ("desktop", w.LPWSTR), ("title", w.LPWSTR), *[(name, w.DWORD) for name in ("x", "y", "wide", "high", "columns", "rows", "fill", "flags")],
                ("show", w.WORD), ("_2", w.WORD), ("_3", ctypes.c_void_p), ("input", w.HANDLE), ("output", w.HANDLE), ("error", w.HANDLE)]


class _Started(ctypes.Structure):
    _fields_ = [("process", w.HANDLE), ("thread", w.HANDLE), ("pid", w.DWORD), ("tid", w.DWORD)]


def run(*command: str, seconds: int = 100) -> int:
    user32, kernel32 = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    user32.CreateDesktopW.restype, user32.CreateDesktopW.argtypes = ctypes.c_void_p, [w.LPCWSTR, ctypes.c_void_p, ctypes.c_void_p, w.DWORD, w.DWORD, ctypes.c_void_p]
    desktop = user32.CreateDesktopW("JarvisTest", None, None, 0, 0x10000000, None)
    if not desktop:
        raise OSError(ctypes.get_last_error())
    start, started = _Start(), _Started()
    start.size, start.desktop = ctypes.sizeof(start), "winsta0\\JarvisTest"
    line = ctypes.create_unicode_buffer(subprocess.list2cmdline(command))
    if not kernel32.CreateProcessW(None, line, None, None, False, 0x08000000, None, None, ctypes.byref(start), ctypes.byref(started)):
        raise OSError(ctypes.get_last_error())
    code = w.DWORD()
    if kernel32.WaitForSingleObject(started.process, seconds * 1000):
        kernel32.TerminateProcess(started.process, 1)
    kernel32.GetExitCodeProcess(started.process, ctypes.byref(code))
    return code.value


if __name__ == "__main__":
    sys.exit(run(*sys.argv[1:]))
