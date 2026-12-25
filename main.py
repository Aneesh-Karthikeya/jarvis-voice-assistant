"""Start Jarvis.

python main.py                        open the app
python main.py --background           start hidden, listening for "Hey Jarvis"
python main.py --command "volume 30"  run one typed command and print the reply
"""
import argparse
import ctypes
import os
import sys
import traceback
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent


def run_command(text: str) -> None:
    """Run one command without the window or microphone. Risky actions ask in the console."""
    from voicecontrol.engine import Engine
    from voicecontrol.settings import Settings

    class ConsoleEngine(Engine):
        def confirm(self, description):
            return sys.stdin.isatty() and input(f"{description}\nAllow? (yes/no) ").strip().lower() == "yes"

    import comtypes
    comtypes.CoInitialize()
    engine = ConsoleEngine(Settings.load(), lambda event, **data: print(f"[{event}]", *data.values()))
    engine.brain = engine._part("AI model", engine._load_brain)
    try:
        engine._handle(text, spoken=False)
    finally:
        if engine.brain:
            engine.brain.stop()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--command")
    parser.add_argument("--background", action="store_true", help="start hidden, by the clock")
    parser.add_argument("--watch", type=int, help=argparse.SUPPRESS)  # Used by Jarvis himself: start again if he breaks down.
    options = parser.parse_args()
    if options.watch:
        from voicecontrol import startup
        startup.watch(options.watch)
        return
    if options.command:
        run_command(options.command)
        return
    from voicecontrol import startup
    from voicecontrol.settings import Settings
    from voicecontrol.winapi import is_only_instance
    signal = startup.ShowSignal()
    if not is_only_instance():
        signal.send()  # Already running, so just open its window.
        return
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(startup.APP_ID)  # Its own taskbar icon.
    from voicecontrol import face
    from voicecontrol.ui import App
    settings = Settings.load()
    try:
        startup.set_start_with_windows(settings.start_with_windows)
        startup.write_shortcut(face.write_icon())
    except OSError:
        pass  # Jarvis still works without these.
    startup.start_watcher()
    App(settings, options.background, signal).mainloop()
    # Closing the window has already stopped the microphone and the AI. Leave now, because
    # the speech library can crash while Python tears it down.
    os._exit(0)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        # Started without a console, so a crash would otherwise be invisible.
        (APP_DIR / "error.log").write_text(traceback.format_exc(), encoding="utf-8")
        if sys.stderr:
            traceback.print_exc()
        else:
            ctypes.windll.user32.MessageBoxW(None, "Jarvis couldn't start. Details are in error.log.", "Jarvis", 0x10)
        sys.exit(1)
