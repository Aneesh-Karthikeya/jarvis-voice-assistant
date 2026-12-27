"""Clicking by name in the real Edge and Chrome: how long does it take to read the names on a full page, and is the right one found and hit?
On a desktop of its own that nobody sees, with an empty profile.

Run: .\\.venv\\Scripts\\python.exe tests\\check_names.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
SPECIAL = {12: "Purushottama Rao K posted a new assignment: PCA", 13: "Purushottama Rao K posted a new assignment: SVM", 20: "Radhimaa (Music Video) | Sai Abhyankkar", 31: "Lab record submission dates changed", 180: "Far below: Kissik Lyrical"}
ASKS = {"open the PCA assignment": 12, "play Radhimaa": 20, "open the lab record": 31, "open the assignment": None, "open video 77": None, "click on turn in": None}


def page() -> str:
    cards = "".join(f'<a href="#clicked{n}" onclick="document.title=\'clicked {n}\'" style="display:inline-block;width:290px;height:46px;margin:3px;border:1px solid #ccc;overflow:hidden">{SPECIAL.get(n, f"Some video number {n} with a longer title, part {n % 7}")}</a>'
                    f'<button aria-label="More options for {SPECIAL.get(n, f"video {n}")}">...</button>' for n in range(300))
    return f"<title>A full page</title><button>Turn in</button><input><div>{cards}</div>"


def inside(folder: Path) -> None:
    from check_tabs import PROGRAMS

    from voicecontrol import controls, names, winapi

    def tell(words):
        with (folder / "report.txt").open("a", encoding="utf-8") as file:
            file.write(words + "\n")
    (folder / "page.html").write_text(page(), encoding="utf-8")
    for name, places in PROGRAMS.items():
        program = next((place for place in places if Path(place).exists()), None)
        if not program:
            tell(f"{name} isn't on this PC")
            continue
        process = subprocess.Popen([program, f"--user-data-dir={folder / name}", "--no-first-run", "--no-default-browser-check", "--inprivate" if name == "msedge" else "--incognito", "--disable-sync", "--window-size=1400,900",
                                    "--disable-features=msImplicitSignin,msEdgeSyncConsent", (folder / "page.html").as_uri()], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            window, until = None, time.monotonic() + 12
            while time.monotonic() < until and not window:
                window = next((one for one in winapi.list_windows() if one.process == name and "full page" in one.title), None)
                time.sleep(0.2)
            winapi.current_window = lambda: window
            times, things = [], []
            for _ in range(5):
                began, out = time.monotonic(), []
                reading = threading.Thread(target=lambda: out.append(names.on_screen()))  # In another thread, as he does it.
                reading.start()
                reading.join()
                times.append(time.monotonic() - began)
                things = out[0]
                time.sleep(0.3)
            found = {ask: (thing := names.find(ask, things)) and thing.name for ask in ASKS}
            wrong = {ask: got for ask, got in found.items() if got != (SPECIAL[ASKS[ask]] if ASKS[ask] is not None else None)}
            hit = names.find("open the PCA assignment", things)
            label = controls.label_at(hit.place) if hit else ""
            fine = not wrong and "PCA" in label
            tell(f"{'PASS' if fine else 'FAIL'} {name}: {len(things)} names in {', '.join(f'{each:.2f}' for each in times)} s, at its place is {label!r}{f', wrong: {wrong}' if wrong else ''}")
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
        run(sys.executable, str(Path(__file__).resolve()), "--inside", str(folder), seconds=60)
        said = (folder / "report.txt").read_text(encoding="utf-8") if (folder / "report.txt").exists() else "FAIL it didn't finish"
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    print(said)
    return 1 if "FAIL" in said else 0


if __name__ == "__main__":
    if "--inside" in sys.argv:
        inside(Path(sys.argv[-1]))
    sys.exit(main())
