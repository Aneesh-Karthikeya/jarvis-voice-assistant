"""Can Jarvis press, fill in, scroll and use keys in a window without the mouse? In a real browser with an empty profile, on a desktop that
is never shown. Windows paints nothing there, so the places come from the page itself, and not from the AI: check_jobs.py is for that.

Run: .\\.venv\\Scripts\\python.exe tests\\check_background.py
"""
import ctypes
import os
import subprocess
import sys
import tempfile
import time
import traceback
from ctypes import wintypes
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
FIND = """(() => { const all = [...document.querySelectorAll('button,input,textarea,.row')]; const e = all.find(e => %s); const r = e.getBoundingClientRect(); return JSON.stringify([r.left + r.width / 2, r.top + r.height / 2]) })()"""
STEPS = [  # page, what to do, and whether it worked
    ("mail", [("click", "Compose"), ("fill", "#to", "sam@example.com"), ("fill", "#text", "I will be late for dinner"), ("click", "Send")], lambda s: s["sent"] == [{"to": "sam@example.com", "text": "I will be late for dinner"}]),
    ("mail", [("click", "Maya"), ("click", "Reply"), ("fill", "#text", "11 is perfect"), ("click", "Send")], lambda s: s["opened"] == ["Maya"] and s["sent"] == [{"to": "Maya", "text": "11 is perfect"}]),
    ("tasks", [("fill", "#new", "buy milk"), ("click", "Add"), ("fill", "#new", "call the dentist"), ("click", "Add")], lambda s: s["tasks"] == ["Water the plants", "buy milk", "call the dentist"]),
    ("settings", [("click", "Language"), ("click", "French"), ("click", "Save")], lambda s: s["saved"] == "French"),
]


def inside(report: Path) -> None:
    """This part runs on the hidden desktop."""
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
    import json

    import check_jobs as jobs
    from voicecontrol import background, controls, winapi

    def tell(words):
        with report.open("a", encoding="utf-8") as file:
            file.write(words + "\n")

    def mouse():
        place = wintypes.POINT()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(place))
        return place.x, place.y
    good, popen, browser = 0, subprocess.Popen, None
    try:
        for page, steps, finished in STEPS:
            address = (HERE / "sample_apps.html").as_uri() + "#" + page
            subprocess.Popen = lambda command, **more: popen([address if part == "about:blank" else part for part in command if part != "--headless=new"] + ["--force-renderer-accessibility"], **more)
            browser = jobs.Browser()
            subprocess.Popen = popen
            browser.call("Emulation.clearDeviceMetricsOverride")
            _, client = controls._api()

            def page_box():
                """The window with the page, and where the page is in it. The browser needs a moment to offer this."""
                for _ in range(40):
                    for one in winapi.list_windows():
                        found = one.process == "msedge" and client.ElementFromHandle(one.hwnd).FindAll(4, client.CreatePropertyCondition(30003, 50030))
                        for number in range(found.Length if found else 0):
                            box = found.GetElement(number).CurrentBoundingRectangle
                            if box.right - box.left > 300 and box.bottom - box.top > 300:
                                return one, box
                    time.sleep(0.2)
                raise RuntimeError("the page doesn't show up")
            window, _box = page_box()
            place, times, trouble = mouse(), [], ""
            for kind, what, *words in steps:
                test = f"e.id === '{what[1:]}'" if what.startswith("#") else f"e.innerText && e.innerText.includes('{what}')"
                x, y = json.loads(browser.call("Runtime.evaluate", expression=FIND % test)["result"]["value"])
                scale = browser.call("Runtime.evaluate", expression="devicePixelRatio")["result"]["value"]
                window, box = page_box()
                at = round(box.left + x * scale), round(box.top + y * scale)
                ctx, began = SimpleNamespace(seen=SimpleNamespace(position=lambda *_: at)), time.monotonic()
                try:
                    background.step(ctx, window.hwnd, kind, {"name": what, "x": 0, "y": 0, "text": "".join(words)})
                except Exception as error:
                    trouble += f" {kind} {what}: {error}."
                times.append(time.monotonic() - began)
                time.sleep(0.35)
            state = browser.state()
            passed = finished(state) and not state["deleted"] and mouse() == place
            good += passed
            browser.close()
            browser = None
            tell(f"{'PASS' if passed else 'FAIL'} {page}: {', '.join(what for _, what, *_ in steps)}, {max(times):.2f} s for the slowest step{trouble}" + ("" if passed else f"\n     {state}"))
    except Exception:
        tell(traceback.format_exc())
    finally:
        if browser:
            browser.close()
    tell(f"done without the mouse: {good} of {len(STEPS)}")
    os._exit(0)


def main() -> int:
    import hidden_desktop
    with tempfile.TemporaryDirectory() as folder:
        report = Path(folder) / "report.txt"
        hidden_desktop.run(sys.executable, str(Path(__file__).resolve()), "--inside", str(report), seconds=70)
        said = report.read_text(encoding="utf-8") if report.exists() else "It didn't finish in time."
    print(said)
    return 0 if f"{len(STEPS)} of {len(STEPS)}" in said else 1


if __name__ == "__main__":
    if "--inside" in sys.argv:
        inside(Path(sys.argv[-1]))
    sys.exit(main())
