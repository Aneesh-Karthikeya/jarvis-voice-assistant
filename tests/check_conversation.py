"""A whole conversation through the real engine, wake word and speech model. The microphone is fed made-up speech, and actions are dummies.

Run: .\\.venv\\Scripts\\python.exe tests\\check_conversation.py        (takes a minute, because it runs in real time)
"""
import os
import sys
import threading
import time
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import comtypes
import numpy as np

comtypes.CoInitialize()
from voices import speak

from voicecontrol import actions, engine, speech
from voicecontrol.settings import Settings

engine.names.on_screen = lambda: []  # Never the real screen.

RATE = 16000
gap = lambda seconds: np.zeros(int(RATE * seconds), np.int16)
marks, parts, length = [], [gap(1.0)], RATE


def say(text, voice=0, pause=2.5):
    global length
    clip = speak(text, voice, 0)
    marks.append((length / RATE, text))
    parts.extend([clip, gap(pause)])
    length += len(clip) + int(RATE * pause)


say("Hey Jarvis", pause=0.95)
say("Open YouTube")                          # Starts while he is still saying "Yes, Boss?".
say("Hey Jarvis", pause=1.25)
say("Set the volume to forty percent")       # Starts during the greeting, ends well after it.
say("Open Microsoft Edge", pause=0.35)
say("and open YouTube")
say("Open Microsoft Edge and open YouTube")
say("Hey Jarvis", pause=3)                   # Again, during the conversation.
say("Tell me a long story", pause=2.2)
say("Hey Jarvis", pause=0.3)                 # Over his own voice.
say("Mute")
say("Stop listening, Jarvis", pause=4)
say("Take a screenshot", pause=2)            # Must be ignored: the conversation is over.
say("Hey Jervis, volume fifty", 1)
sound = np.concatenate(parts).astype(float)
sound = (sound * 0.35 + np.random.default_rng(1).normal(0, 25, len(sound))).clip(-32768, 32767).astype(np.int16)

settings = Settings(voice_replies=True)
start, did = [0.0], []
# "Open Microsoft Edge and open YouTube" said in one go: Edge opens while he is still being spoken to, then YouTube in it.
EXPECTED = ["open_website", "set_volume", "open_app", "open_website", "open_app", "open_website", "set_mute", "set_volume"]


def emit(event, **data):
    if event == "action":
        did.append(data["name"])
    if event in ("heard", "reply", "action", "error", "info"):
        print(f"  {time.monotonic() - start[0]:5.1f} s  {event}: {data.get('text') or data}", flush=True)


class Voice:
    def say(self, text, stopped):
        ends = time.monotonic() + 0.35 + len(text) / 16
        while time.monotonic() < ends:
            if stopped():
                print(f"  {time.monotonic() - start[0]:5.1f} s  (he stops talking)", flush=True)
                return
            time.sleep(0.05)


jarvis = engine.Engine(settings, emit)
jarvis.recognizer = speech.Recognizer(settings)
jarvis.wake, jarvis.voice = jarvis._load_wake(), Voice()
jarvis.mic = speech.Microphone("made-up speech")
jarvis.mic._stream = object()
jarvis.brain = mock.Mock(ask=lambda request, *_: "Once upon a time there was a very long story that went on and on and on, for ever and ever" if "story" in request else None)
actions._apps[:] = [{"Name": "Microsoft Edge", "AppID": "e"}, {"Name": "Google Chrome", "AppID": "c"}]
for name, tool in actions.TOOLS.items():
    object.__setattr__(tool, "run", lambda ctx, _name=name, **args: f"{args}")
engine.winsound = mock.Mock(MB_OK=0, MB_ICONASTERISK=0, MessageBeep=lambda kind: print(f"  {time.monotonic() - start[0]:5.1f} s  (beep)", flush=True))


def feed():
    for i in range(0, len(sound) - 1279, 1280):
        due = start[0] + (i + 1280) / RATE
        time.sleep(max(0, due - time.monotonic()))
        jarvis.mic._receive(sound[i:i + 1280].reshape(-1, 1), 1280, None, None)


print("said:", [(round(at, 1), text) for at, text in marks], flush=True)
start[0] = time.monotonic()
threading.Thread(target=feed, daemon=True).start()


def finish():
    print("PASS" if did == EXPECTED else f"FAIL: expected {EXPECTED}, but got {did}", flush=True)
    os._exit(did != EXPECTED)


threading.Timer(len(sound) / RATE + 1, finish).start()
while True:
    jarvis._step()
