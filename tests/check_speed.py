"""How long from the end of speech until Jarvis acts, in real time, and does it do the right thing?

Uses computer speech and made-up screens. Every action is a dummy and nothing is played, saved or shown.
Run it while nothing else uses the graphics card: .\\.venv\\Scripts\\python.exe tests\\check_speed.py
"""
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]
import comtypes
import numpy as np

comtypes.CoInitialize()
import sample_screen
from voices import speak

from voicecontrol import actions, engine, screen, voiceprint
from voicecontrol.settings import Settings

voiceprint.VOICE_PROFILE = Path(tempfile.gettempdir()) / "jarvis-test-voice.dat"  # Never the user's own profile.
Settings.save = lambda self: None
engine.winsound.MessageBeep = lambda _: None
engine.warm_up = lambda: None
mail, spots = sample_screen.mail()
screen.take_picture = lambda box=None: screen.Picture(mail, (0, 0, sample_screen.W, sample_screen.H), sample_screen.full["mail"])  # Never the real screen.
acted = []
for name, tool in actions.TOOLS.items():
    tool.run = lambda ctx, _name=name, **args: acted.append((time.monotonic(), _name, args)) or "done"


class Mic:
    """Delivers speech at the speed a real microphone does, in 80 ms pieces."""
    on, level, name = True, 0.01, "test"

    def __init__(self):
        self.audio, self.start, self.next = np.zeros(0, np.int16), time.monotonic(), 0

    def play(self, clip):
        self.audio, self.start, self.next = np.concatenate([np.zeros(6400, np.int16), clip]), time.monotonic(), 0
        self.speech_ends = self.start + len(self.audio) / 16000

    def pending(self):
        return max(0, int((time.monotonic() - self.start) / 0.08) - self.next)

    def read(self, timeout=0.2):
        time.sleep(max(0.0, self.start + (self.next + 1) * 0.08 - time.monotonic()))
        block = self.audio[self.next * 1280:(self.next + 1) * 1280]
        self.next += 1
        block = np.concatenate([block, np.zeros(1280 - len(block), np.int16)])
        return (block + np.random.default_rng(self.next).normal(0, 30, 1280)).clip(-32768, 32767).astype(np.int16)

    def flush(self): pass
    def trim(self, most): pass
    def keep(self, blocks): pass
    def silent_for(self): return 0
    def replaced(self): return False
    def deaf(self): return False
    def start_(self): pass
    def stop(self): pass


GROUPS = {
    "simple commands": [("Set the volume to forty percent", "set_volume", 40), ("Open Chrome", "open_app", "chrome"), ("Mute", "set_mute", True),
                        ("Take a screenshot", "take_screenshot", None), ("Turn off Bluetooth", "switch_wireless", False),
                        ("Close Notepad", "close_app", "notepad"), ("Next song", "media", "next"), ("Minimize this window", "window_action", "minimize")],
    "commands for the AI": [("Make it a bit louder and open Notepad", "set_volume", None), ("My eyes hurt, make everything dark", "dark_mode", True),
                            ("Make a new folder called holiday on my desktop", "create_folder", "holiday"),
                            ("I can hardly see the screen, brighten it", "set_brightness", None)],
    "commands on the screen": [("Open the email from the bank", "click_seen", "the email from Bank"), ("Reply to this", "click_seen", "the green Reply button"),
                               ("Write a new email", "click_seen", "the Compose button"), ("Delete this email", "click_seen", "the red Delete button")],
}


def is_right(expected, detail, done):
    if not done or done[1] != expected:
        return False
    args = done[2]
    if expected == "click_seen":
        left, top, right, bottom = spots[detail]
        return left <= args["x"] / 1000 * sample_screen.W <= right and top <= args["y"] / 1000 * sample_screen.H <= bottom
    return detail is None or any(value is detail or str(value).lower() == str(detail).lower() for value in args.values())


mic = Mic()
app = engine.Engine(Settings(voice_replies=False), lambda event, **data: None)
app._load_mic = lambda: mic
app._load()
actions.installed_apps()  # The app loads this list when it starts.
app.matcher.learn([speak(sentence) for sentence in engine.SENTENCES])
good = total = 0
for group, lines in GROUPS.items():
    delays = []
    for line, expected, detail in lines:
        clip = speak(line)
        app._start_conversation(skip=0)
        acted.clear()
        mic.play(clip)
        app._listen()
        done = acted[0] if acted else None
        passed = is_right(expected, detail, done)
        good, total = good + passed, total + 1
        delay = done[0] - mic.speech_ends if done else None
        delays += [delay] if done else []
        print(f"  {'PASS' if passed else 'FAIL'} {delay if delay is None else round(delay, 2)} s {line!r} -> {[a[1:] for a in acted]}", flush=True)
    if delays:
        print(f"{group}: {sum(delays) / len(delays):.2f} s on average, slowest {max(delays):.2f} s")
print(f"{good} of {total} right")
app.brain.stop()
voiceprint.VOICE_PROFILE.unlink(missing_ok=True)
sys.stdout.flush()
os._exit(0 if good == total else 1)
