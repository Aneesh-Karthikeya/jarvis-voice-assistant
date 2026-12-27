"""Working by name in the real Edge and Chrome, on pages that only open after a click: is each thing found as soon as it is there, and the right one?
On a desktop of its own that nobody sees, with an empty profile. Things are pressed through Windows, not with the mouse.

Run: .\\.venv\\Scripts\\python.exe tests\\check_steps.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
PAGE = """<!doctype html><meta charset="utf-8"><title>Some mailbox</title><style>input,textarea{display:block;width:500px;margin:6px 0 12px}</style>
<button onclick="setTimeout(newMail, 700)">Compose</button> <a href="#inbox">Inbox</a> <a href="#drafts">Drafts</a> <button>Send feedback</button><div id="here"></div>%s
<script>
const here = document.getElementById('here')
function newMail() { document.title = 'New mail'
  here.innerHTML = `<div style="padding:20px">To<input id="to">Copy to<input id="cc"><input id="subject" aria-label="Subject">Message<textarea id="text" rows="5"></textarea><button onclick="setTimeout(sent, 300)">Send</button> <button>Discard draft</button></div>` }
function sent() { document.title = 'Sent'; here.innerHTML = '<div>Your message was sent.</div> <button>Undo</button> <span onclick="1">View message</span>' }
</script>""" % "".join(f'<a href="#mail{n}" style="display:block">Somebody {n}, a message about topic {n}, and more words</a>' for n in range(200))


RESULTS = """<!doctype html><meta charset="utf-8"><title>YouTube</title><a href="https://www.youtube.com/">Home</a> <a href="shorts/5">srivalli status short</a><div id="here"></div><script>
setTimeout(() => { document.title = '(3) srivalli song - YouTube' }, 400)
setTimeout(() => { document.getElementById('here').innerHTML = ['Top 10 Telugu hits of the year', 'Srivalli Lyrical Video | Pushpa | Sid Sriram', 'Srivalli song dance cover'].map((name, n) =>
  `<p><a href="watch?v=${n}" onclick="document.title='playing ${n}';return false">${name}</a> <a href="watch?v=${n}" onclick="return false">4:0${n}</a></p>`).join('') }, 1100)</script>"""


def play(folder: Path, name: str, program: str, tell) -> None:
    """A made-up page with results like YouTube's: is the first video that fits started, as soon as it is there?"""
    from types import SimpleNamespace

    from voicecontrol import actions, winapi
    (folder / "results.html").write_text(RESULTS, encoding="utf-8")
    process = subprocess.Popen([program, f"--user-data-dir={folder / name}2", "--no-first-run", "--no-default-browser-check", "--inprivate" if name == "msedge" else "--incognito", "--disable-sync", "--window-size=1200,800",
                                "--disable-features=msImplicitSignin,msEdgeSyncConsent", (folder / "results.html").as_uri()], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        find = lambda: next((one for one in winapi.list_windows() if one.process == name), None)
        winapi.current_window = find
        until = time.monotonic() + 12
        while time.monotonic() < until and not find():
            time.sleep(0.05)
        began, done = time.monotonic(), actions._start_first(SimpleNamespace(request="play"), "srivalli song", "play")
        spent = time.monotonic() - began
        time.sleep(0.5)
        title = find().title
        tell(f"{'PASS' if done and 'playing 1' in title else 'FAIL'} {name}: started {title[:30]!r} {spent:.2f} s after its window came")
    finally:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True)
        time.sleep(0.5)


def inside(folder: Path) -> None:
    import comtypes
    from check_tabs import PROGRAMS

    from voicecontrol import controls, names, winapi
    comtypes.CoInitialize()

    def tell(words):
        with (folder / "report.txt").open("a", encoding="utf-8") as file:
            file.write(words + "\n")
    (folder / "page.html").write_text(PAGE, encoding="utf-8")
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
                window = next((one for one in winapi.list_windows() if one.process == name and "mailbox" in one.title.lower()), None)
                time.sleep(0.2)
            winapi.current_window = lambda: window
            said, fine, boxes, old = [], True, {}, ()

            def look(texts=False):
                return names.on_screen(boxes=True, texts=texts)

            def step(what, typing=False, perhaps=False, press=False):
                nonlocal old, fine
                began = time.monotonic()
                try:
                    thing, there = names.wait_for(what, look, typing, old, lambda: time.sleep(0.3), perhaps=perhaps, bring=names.bring)
                except names.NotThere as problem:
                    said.append(f"{what}: {str(problem)[:60]} ({time.monotonic() - began:.2f} s)")
                    return None
                said.append(f"{what} ({time.monotonic() - began:.2f} s)")
                old = there if press else ()
                if press:
                    for _, element in controls.named_controls(window.hwnd):
                        box = element.CachedBoundingRectangle
                        if ((box.left + box.right) // 2, (box.top + box.bottom) // 2) == thing.place:
                            comtypes.CoInitialize()
                            controls.quick_press(element) or controls.press(element)
                            break
                    else:
                        fine = False
                return thing
            step("Compose", press=True)
            if "--tell" in os.environ.get("JARVIS_TELL", ""):
                for _ in range(5):
                    time.sleep(0.5)
                    tell(f"   title {[one.title for one in winapi.list_windows() if one.process == name]} " + "; ".join(f"{thing.name!r}{'[box]' if thing.box else ''}{'[text]' if thing.text else ''}" for thing in look(True) if not thing.name.startswith("Somebody"))[:900])
            boxes = {what: step(what, True) for what in ("To", "Subject", "Message")}
            missing = step("Priority", True, True)
            step("Send", press=True)
            undo, words = step("Undo"), step("View message")
            began, brought = time.monotonic(), names.bring("Somebody 150, a message about topic 150, and more words")
            time.sleep(0.3)
            far = step("Somebody 150", press=False) if brought else None
            said.append(f"scrolled there in {time.monotonic() - began - 0.3:.2f} s" if far else "didn't scroll")
            fine = fine and bool(far)
            order = [thing.place[1] for thing in boxes.values() if thing]
            fine = fine and None not in boxes.values() and missing is None and undo and words and order == sorted(order) and len(set(order)) == 3
            tell(f"{'PASS' if fine else 'FAIL'} {name}: {', '.join(said)}{'' if fine else f' {boxes}'}")
        except Exception:
            tell("FAIL " + traceback.format_exc())
        finally:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True)
            time.sleep(0.5)
        try:
            play(folder, name, program, tell)
        except Exception:
            tell("FAIL " + traceback.format_exc())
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
