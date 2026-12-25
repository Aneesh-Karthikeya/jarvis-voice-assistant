"""Is "Hey Jarvis" noticed, and are commands heard, with accents, distance, music and people talking? Nothing is played or carried out.

Run: .\\.venv\\Scripts\\python.exe tests\\check_listening.py           (both parts, or add: calls, commands)
"""
import os
import sys
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [os.environ.get("JARVIS_ROOT", str(HERE.parent)), str(HERE)]
import comtypes
import numpy as np

comtypes.CoInitialize()
from voices import speak

from voicecontrol import actions, engine, phrases, speech
from voicecontrol.settings import Settings

RATE, BLOCK = speech.RATE, speech.BLOCK
VOICES = (0, 1, 2, 3, 4)  # American, British and Indian English.
settings, random = Settings(), np.random.default_rng(7)
hearing = speech.Recognizer(settings)
STORY = ("The train had left the station before anyone noticed that the doors were still open",
         "She said that the service was good but the harvest this year had been very poor",
         "We are going to visit Travis and the others in the garden after lunch",
         "Hey guys, welcome back to the channel, today we look at three jars of jam")
people = np.concatenate([speak(text, voice % 2, 0).astype(np.float64) for voice, text in enumerate(STORY)])
people /= np.abs(people).max()
at = np.arange(RATE * 16) / RATE
music = sum(np.sin(2 * np.pi * f * at * (1 + np.floor(at / 2) % 3 / 8)) for f in (220, 277, 330, 440)) * (0.6 + 0.4 * np.exp(-6 * (at % 0.5)))
music /= np.abs(music).max()


def far(clip):
    """Echoes and lost high tones, as from across a room."""
    out = clip.copy()
    for delay, strength in ((400, .5), (900, .35), (1700, .25), (2900, .15)):
        out[delay:] += strength * clip[:-delay]
    return np.convolve(out, np.ones(4) / 4, "same")


def scene(clip, peak, noise, behind=None, loud=0.0, before=1.6, after=2.5):
    clip = np.concatenate([np.zeros(int(before * RATE)), clip / np.abs(clip).max() * peak, np.zeros(int(after * RATE))])
    if behind is not None:
        start = random.integers(0, len(behind))
        clip = clip + np.take(behind, np.arange(start, start + len(clip)), mode="wrap") * loud
    return (clip + random.normal(0, noise, len(clip))).clip(-32768, 32767).astype(np.int16)


def blocks(sound):
    return [sound[i:i + BLOCK] for i in range(0, len(sound) - BLOCK + 1, BLOCK)]


def check_calls():
    asked = []
    wake = speech.WakeWord(settings, lambda sound, at_start=False: asked.append(1) or hearing.called(sound, at_start))
    noticed = total = alone = 0
    missed = []
    for name, peak, noise, loud, shape in (("normal", 6000, 20, 0, None), ("across the room", 1500, 40, 0, far), ("very quiet", 400, 60, 0, far),
                                           ("people talking", 4000, 20, 1300, None), ("people talking, far", 3000, 30, 1300, far)):
        for said in ("Hey Jarvis", "Hey Jarviss", "Hey Jarwis", "Hai Jaarvis", "Hey Jarwees", "Hey, Jarvis", "Jarvis"):
            for voice in VOICES:
                clip = speak(said, voice, 0).astype(np.float64)
                before = len(asked)
                wake.reset()
                heard = any(wake.heard(block) for block in blocks(scene(shape(clip) if shape else clip, peak, noise, people, loud, after=1.2)))
                total, noticed, alone = total + 1, noticed + heard, alone + (heard and len(asked) == before)
                if not heard:
                    missed.append(f"{name}: {said} (voice {voice})")
    print(f"calls noticed: {noticed} of {total}, {alone} of them without a second opinion. Missed: {missed}", flush=True)

    asked.clear()
    talk = ["Hey Travis, come here", "The harvest was good this year", "Hey, how was the service", "Hey Charles, look at this", "Play some music on YouTube", "Stop listening",
            "Hey guys, welcome back to the channel", "Hey everyone, what's up", "Hi, this is Sarah speaking", "Are you coming to the garden", "He drives us there", "Yes, Boss?", "I'll be right here, Boss", "Volume is at 40 percent", *STORY]
    false, seconds = [], 0.0
    for said in talk:
        for voice in (0, 1, 2):
            sound = scene(speak(said, voice, 0).astype(np.float64), 6000, 20, after=1.0)
            seconds += len(sound) / RATE
            wake.reset()
            if any([wake.heard(block) for block in blocks(sound)]):
                false.append(f"{said} (voice {voice})")
    print(f"other talk: {len(false)} false calls in {seconds:.0f} seconds of it, {len(asked)} second opinions. {false}", flush=True)
    return noticed >= total * 0.85 and not [said for said in false if not said.startswith(("Hey Travis", "Hey Charles"))]  # Those two sound almost the same.


def check_commands():
    lines = ["Open YouTube", "Stop listening", "Close Microsoft Edge", "Volume fifty", "Pause the music", "Open Microsoft Edge and open YouTube", "Take a screenshot"]
    actions._apps[:] = [{"Name": name, "AppID": name} for name in ("Microsoft Edge", "Google Chrome", "Spotify")]
    steps = getattr(phrases, "parse_steps", phrases.parse)

    def meaning(text):
        request = phrases.clean(text)
        return "goodbye" if phrases.is_goodbye(request) else steps(request) or request.lower()
    results = {}
    for name, peak, noise, behind, loud in (("quiet room", 5000, 20, None, 0), ("music", 5000, 20, music, 900), ("loud music", 5000, 20, music, 1700),
                                            ("people talking", 5000, 20, people, 800), ("a loud video", 5000, 20, people, 1500)):
        right, waits, wrong = 0, [], []
        for line in lines:
            for voice in (0, 1, 2):
                clip = speak(line, voice, 0).astype(np.float64)
                feed = blocks(scene(clip, peak, noise, behind, loud, after=9))
                ends, position, words = 1.6 + len(clip) / RATE, [0], [""]

                def read(timeout=0.2):
                    position[0] += 1
                    return feed[position[0] - 1] if position[0] <= len(feed) else None

                def early(audio):
                    words[0] = hearing.text(audio, quick=True)
                    if not (engine.is_complete(phrases.clean(words[0])) and engine.is_certain(phrases.clean(words[0]))):
                        words[0] = hearing.text(audio)
                    return True if engine.is_complete(phrases.clean(words[0])) else 0.5
                mic, room = mock.Mock(read=read, pending=lambda: 0), speech.Room()
                with mock.patch.object(speech.time, "monotonic", lambda: position[0] * 0.08):
                    for _ in range(4):  # Like in a conversation: talk in the background is ignored, and he listens on.
                        speech.record_command(mic, lambda: position[0] > len(feed), end_silence=0.6, early=early, room=room)
                        if position[0] * 0.08 >= ends - 0.3 or engine.is_complete(phrases.clean(words[0])):
                            break
                waits.append(position[0] * 0.08 - ends)
                good = meaning(words[0]) == meaning(line)
                right += good
                if not good:
                    wrong.append((line, words[0]))
        results[name] = right / len(waits)
        print(f"commands, {name}: {right} of {len(waits)} right, done {np.median(waits):.2f} s after the last word (slowest {max(waits):.2f}). {wrong[:5]}", flush=True)
    return results["quiet room"] >= 0.95 and results["music"] >= 0.9


parts = {"calls": check_calls, "commands": check_commands}
passed = [parts[name]() for name in (sys.argv[1:] or parts)]
sys.stdout.flush()
os._exit(0 if all(passed) else 1)
