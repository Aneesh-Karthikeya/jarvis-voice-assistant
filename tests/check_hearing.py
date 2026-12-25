"""Are spoken commands understood correctly, in several voices and accents, near, in noise and from across a room? Nothing is carried out.

Run: .\\.venv\\Scripts\\python.exe tests\\check_hearing.py        (both parts, or add: near, far)
"""
import os
import sys
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]
import comtypes
import numpy as np

comtypes.CoInitialize()
from voices import far, speak

from voicecontrol import actions, engine, phrases
from voicecontrol.settings import Settings
from voicecontrol.speech import Recognizer

LINES = ["Set the volume to forty percent", "Volume fifteen", "Volume fifty", "Turn the volume down", "Mute", "Unmute", "Open Chrome", "Open Spotify",
         "Open WhatsApp", "Open VS Code", "Open PowerPoint", "Close Notepad", "Close this window", "Minimize this window", "Switch to Word",
         "Show desktop", "Take a screenshot", "Pause the music", "Next song", "Turn off Bluetooth", "Turn on dark mode", "Open my downloads folder",
         "Scroll down", "Press enter", "Lock my computer", "What time is it", "Set a timer for five minutes", "Play the first video", "Stop listening",
         "Increase brightness by twenty"]


def meaning(text):
    request = phrases.clean(text)
    known = "goodbye" if phrases.is_goodbye(request) else phrases.parse(request)
    if known and known != "goodbye":
        return known[0], {key: value.lower().replace(" ", "") if isinstance(value, str) else value for key, value in known[1].items()}
    return known or request.lower()


recognizer, right, total, seconds, slow = Recognizer(Settings()), 0, 0, 0.0, 0
actions._apps[:] = [{"Name": name, "AppID": name} for name in ("Google Chrome", "Spotify", "WhatsApp", "Visual Studio Code", "PowerPoint", "Notepad", "Word")]
random = np.random.default_rng(5)
NEAR = [(0, "David", 40, 0), (1, "Zira", 40, 0), (2, "Alan", 40, 0), (2, "Alan, noisy room", 700, 0), (3, "Heera", 40, 0), (4, "Ravi", 40, 0)]
FAR = [(voice, who + ", across the room", 50, 1500) for voice, who in ((0, "David"), (1, "Zira"), (2, "Alan"), (3, "Heera"), (4, "Ravi"))]
part = sys.argv[1] if len(sys.argv) > 1 else ""


def understands(text):
    request = phrases.clean(text)
    return phrases.is_goodbye(request) or bool(phrases.parse_steps(request)) and engine.is_certain(request)


for voice, who, noise, peak in NEAR * (part != "far") + FAR * (part != "near"):
    wrong = []
    for line in LINES:
        clip = speak(line, voice, 0)
        if peak:
            clip = far(clip)
            clip = clip / np.abs(clip).max() * peak
        clip = np.concatenate([np.zeros(3000), clip, np.zeros(2500)])
        clip = (clip + random.normal(0, noise, len(clip))).clip(-32768, 32767).astype(np.int16)
        began = time.perf_counter()
        heard = recognizer.text(clip, quick=True)  # The same steps as in the app.
        if not (engine.is_complete(phrases.clean(heard)) and engine.is_certain(phrases.clean(heard))):
            heard, slow = recognizer.text(clip), slow + 1
            if not recognizer.sure and not understands(heard):
                heard = recognizer.command(clip, understands) or heard
        seconds += time.perf_counter() - began
        total += 1
        if meaning(heard) == meaning(line):
            right += 1
        else:
            wrong.append((line, heard))
    print(f"{who}: {len(LINES) - len(wrong)} of {len(LINES)} right" + (f", wrong: {wrong}" if wrong else ""), flush=True)
print(f"overall {right} of {total}, {seconds / total * 1000:.0f} ms each, {slow} needed the careful pass")
sys.stdout.flush()
os._exit(0 if right >= total * (0.95 if part == "near" else 0.8) else 1)
