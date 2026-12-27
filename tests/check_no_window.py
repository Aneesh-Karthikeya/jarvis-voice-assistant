"""Does getting Claude ready open a black window? Started without a console, as Jarvis is. It only counts windows, and nothing is asked. It has to run on the
real desktop: on an invisible one Windows never shows such a window, so the test would always pass.

Run: .\\.venv\\Scripts\\python.exe tests\\check_no_window.py
"""
import ctypes
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]


def windows() -> set[int]:
    user32, found = ctypes.WinDLL("user32"), set()

    def visit(hwnd, _):
        name = ctypes.create_unicode_buffer(80)
        user32.GetClassNameW(wintypes.HWND(hwnd), name, 80)
        if user32.IsWindowVisible(wintypes.HWND(hwnd)) and name.value in ("ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS", "PseudoConsoleWindow"):
            found.add(hwnd)
        return True
    user32.EnumWindows(ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(visit), 0)
    return found


def inside(out: Path) -> None:
    import os
    try:
        from voicecontrol import assist, claudebrain, engine, extras  # noqa: F401
        before, new, brain = windows(), set(), claudebrain.ClaudeBrain()
        brain.warm_up()
        until = time.monotonic() + 7
        while time.monotonic() < until:
            new |= windows() - before
            time.sleep(0.03)
        ready = brain._waiting_room.done() and not brain._waiting_room.exception()
        if ready:
            brain._waiting_room.result().calls  # It is really connected.
        out.write_text(f"{len(new)} new windows, Claude ready: {ready}", encoding="utf-8")
    except BaseException as error:
        out.write_text(f"error {type(error).__name__}: {error}", encoding="utf-8")
    os._exit(0)


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="jarvis-test-") as folder:
        out = Path(folder) / "out.txt"
        subprocess.run([str(Path(sys.executable).with_name("pythonw.exe")), str(Path(__file__).resolve()), "--inside", str(out)], timeout=60)
        said = out.read_text(encoding="utf-8") if out.exists() else "it never got that far"
    print(said)
    return 0 if said == "0 new windows, Claude ready: True" else 1


if __name__ == "__main__":
    if "--inside" in sys.argv:
        inside(Path(sys.argv[-1]))
    sys.exit(main())
