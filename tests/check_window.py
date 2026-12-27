"""Does his window open, point, draw and show messages? On a desktop of its own that nobody sees, without the microphone, the AI or your Jarvis.

Run: .\\.venv\\Scripts\\python.exe tests\\check_window.py
"""
import sys
import tempfile
import time
import traceback
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]


def inside(out: Path) -> None:
    log = []
    try:
        from voicecontrol import everyday, ink, ui, winapi
        from voicecontrol.engine import Engine
        from voicecontrol.settings import Settings
        with mock.patch.object(Engine, "start"), mock.patch.object(ui, "Hotkey"), mock.patch.object(ui, "EscapeTwice"), mock.patch.object(ui.App, "_start_tray"):
            app, errors = ui.App(Settings()), []
            app._write = lambda text, kind=None, *rest: errors.append(text) if kind == "error" and "your key" not in text else None
            app.report_callback_exception = lambda *error: errors.append("".join(traceback.format_exception(*error)))

            def show(what, seconds=0.4, **events):
                for event, data in events.items():
                    app.events.put((event, data))
                until = time.monotonic() + seconds
                while time.monotonic() < until:
                    app.update()
                    time.sleep(0.02)
                if not app.events.empty():
                    errors.append(" (the window doesn't react any more)")
                log.append(f"{'FAIL' if errors else 'PASS'} {what} " + "".join(errors[:2]))
                errors.clear()

            show("opens")
            show("points at a place", point={"place": (400, 300), "text": "Click here"})
            show("shows what he is about to send", point={"place": None, "text": "Send in 2 seconds"})
            show("hides the pointer", point={"place": None, "text": ""})
            for shape in ink.SHAPES:
                app.engine.drawing.add(ink.Mark(shape, [(300, 300), (500, 380)], words="look here"))
                show(f"draws: {shape}", drawing={})
            app.engine.drawing.marks.clear()
            show("clears the drawing", drawing={})
            show("lets the user draw", pen={"on": True})
            show("ends drawing", pen={"on": False})
            show("asks something", confirm={"text": "Send this?"})
            show("ends the question", confirm_done={})
            app._ask_brain()
            show("asks for the key", seconds=0.6)
            show("says that a key is wrong", big={"on": False, "text": "Gemini doesn't accept your key."})
            show("takes a key that works", big={"on": True, "text": "My big brain works."})
            if app.key_box.winfo_exists() or not app.big_switch.get():
                log.append("FAIL the window for the key stays open, or the switch stays off")
            app.destroy()
    except BaseException:
        log.append("FAIL " + traceback.format_exc())
    out.write_text("\n".join(log), encoding="utf-8")


def main() -> int:
    from hidden_desktop import run
    with tempfile.TemporaryDirectory(prefix="jarvis-test-") as folder:
        out = Path(folder) / "log.txt"
        run(sys.executable, __file__, "--inside", str(out), seconds=60)
        log = out.read_text(encoding="utf-8") if out.exists() else "FAIL it never got that far"
    print(log)
    return 1 if "FAIL" in log else 0


if __name__ == "__main__":
    if "--inside" in sys.argv:
        inside(Path(sys.argv[-1]))
    else:
        sys.exit(main())
