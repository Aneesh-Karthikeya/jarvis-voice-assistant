"""Does "close YouTube" close only that tab, in the real Edge and Chrome? On a desktop of its own that nobody sees, with an empty profile.

Run: .\\.venv\\Scripts\\python.exe tests\\check_tabs.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
PROGRAMS = {"msedge": [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"],
            "chrome": [r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe", os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe")]}
TITLES = ("Lofi beats - YouTube", "Home - Classroom", "Weather")


def inside(folder: Path) -> None:
    from voicecontrol import actions, controls, winapi

    def tell(words):
        with (folder / "report.txt").open("a", encoding="utf-8") as file:
            file.write(words + "\n")
    pages = []
    for number, title in enumerate(TITLES):
        pages.append(folder / f"{number}.html")
        pages[-1].write_text(f"<title>{title}</title><h1>{title}</h1><p>1. Explain PCA in five sentences.</p><input><button>Close</button>", encoding="utf-8")
    for name, places in PROGRAMS.items():
        program = next((place for place in places if Path(place).exists()), None)
        if not program:
            tell(f"{name} isn't on this PC")
            continue
        profile = folder / f"profile {name}"
        process = subprocess.Popen([program, f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check", "--inprivate" if name == "msedge" else "--incognito", "--disable-sync",
                                    "--disable-features=msImplicitSignin,msEdgeSyncConsent", *(page.as_uri() for page in pages)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            def titles():
                for window in winapi.list_windows():
                    if window.process == name:
                        return [(title, front) for title, _, front in controls.tabs(window.hwnd)]
                return []
            until = time.monotonic() + 15
            while time.monotonic() < until and sum(any(title in found for found, _ in titles()) for title in TITLES) < 3:
                time.sleep(0.3)
            before, results = titles(), []
            began, words = time.monotonic(), ""
            while time.monotonic() - began < 6 and "Explain PCA" not in words:  # The browser needs a moment to offer it the first time.
                words = next((controls.page_text(window.hwnd) for window in winapi.list_windows() if window.process == name), "")
                time.sleep(0.1)
            results.append("Explain PCA" in words)
            tell(f"{'PASS' if results[-1] else 'FAIL'} {name}: reads the text of the page, {time.monotonic() - began:.1f} s, {words[:80]!r}")
            with mock.patch.object(actions.winapi, "ask_to_close", side_effect=AssertionError("it would have closed the whole browser")):
                for said, gone in (("YouTube", "YouTube"), ("Google Classroom", "Classroom")):
                    began = time.monotonic()
                    try:
                        said_back = actions.close_app(None, said)
                    except Exception as error:
                        said_back = f"{type(error).__name__}: {error}"
                    spent = time.monotonic() - began
                    time.sleep(0.8)
                    left = [title for title, _ in titles()]
                    fine = not any(gone in title for title in left) and any("Weather" in title for title in left)
                    results.append(fine)
                    tell(f"{'PASS' if fine else 'FAIL'} {name}: close {said}, {spent:.2f} s, he says {said_back!r}, left {left}")
            if not all(results):
                tell(f"     at first {before}")
        except Exception:
            tell("FAIL " + traceback.format_exc())
        finally:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True)
            time.sleep(0.5)
    os._exit(0)


def main() -> int:
    from hidden_desktop import run
    folder = Path(tempfile.mkdtemp(prefix="jarvis-test-"))
    try:
        run(sys.executable, str(Path(__file__).resolve()), "--inside", str(folder), seconds=75)
        said = (folder / "report.txt").read_text(encoding="utf-8") if (folder / "report.txt").exists() else "FAIL it didn't finish"
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    print(said)
    return 1 if "FAIL" in said else 0


if __name__ == "__main__":
    if "--inside" in sys.argv:
        inside(Path(sys.argv[-1]))
    sys.exit(main())
