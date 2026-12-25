"""Does he hear you in a room full of people talking, and does he leave their talk alone? Nothing is played or carried out.

Run: .\\.venv\\Scripts\\python.exe tests\\check_classroom.py           (all parts, or add: calls, others, voice, or how loud you are above the room: 15 10 5 2)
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
from voices import crowd, speak, speak_telugu

from voicecontrol import actions, engine, phrases, speech
from voicecontrol.settings import Settings

RATE, BLOCK = speech.RATE, speech.BLOCK
VOICES = (0, 1, 2, 3, 4)  # American, British and Indian English.
LOUD = 1200  # How loud the room is, on average. Loud talk nearby is about 3000.
settings, random = Settings(voice_replies=False), np.random.default_rng(7)
hearing = speech.Recognizer(settings)
room = crowd()
actions._apps[:] = [{"Name": name, "AppID": name} for name in ("Microsoft Edge", "Google Chrome", "Spotify", "WhatsApp", "Word")]


def scene(clip, above, before=2.0, after=1.5):
    """above: how many decibels louder than the room the voice is."""
    clip = clip.astype(np.float64)
    clip = np.concatenate([np.zeros(int(before * RATE)), clip / np.sqrt(np.mean(clip ** 2)) * LOUD * 10 ** (above / 20), np.zeros(int(after * RATE))])
    start = random.integers(len(room))
    return (clip + np.take(room, np.arange(start, start + len(clip)), mode="wrap") * LOUD).clip(-32768, 32767).astype(np.int16)


def blocks(sound):
    return [sound[i:i + BLOCK] for i in range(0, len(sound) - BLOCK + 1, BLOCK)]


def check_calls():
    asked, passed = [], True
    wake = speech.WakeWord(settings, lambda sound, at_start=False: asked.append(1) or hearing.called(sound, at_start))
    calls = [(said, speak(said, voice, 0)) for said in ("Hey Jarvis", "Hey Jarviss", "Hai Jaarvis") for voice in VOICES] + [("హే జార్విస్", speak_telugu("హే జార్విస్", who)) for who in ("padmavathi", "venkatesh")]
    for above, need in ((15, 0.85), (10, 0.75), (5, 0.5), (0, 0)):
        noticed = 0
        for _, clip in calls:
            wake.reset()
            noticed += any([wake.heard(block) for block in blocks(scene(clip, above))])
        print(f"calls {above} dB above the room: {noticed} of {len(calls)} noticed", flush=True)
        passed &= noticed >= need * len(calls)
    asked.clear()
    wake.reset()
    alone = np.concatenate([room, room[::1][RATE * 7:], room[:RATE * 7]]) * LOUD
    false = sum(wake.heard(block) for block in blocks(alone.clip(-32768, 32767).astype(np.int16)))
    print(f"only the room: {false} false calls in {len(alone) / RATE:.0f} seconds, {len(asked)} second opinions", flush=True)
    return passed and not false


def converse(sound, brain=None):
    """A conversation with this sound coming in, through the real engine. Returns [(action, arguments, second at which it was done)] and what he said."""
    feed, position, did, said = blocks(sound), [0], [], []
    jarvis = engine.Engine(settings, lambda event, **data: said.append((event, data.get("text"))) if event in ("heard", "reply", "info") else None)

    def read(timeout=0.2):
        position[0] += 1
        return feed[position[0] - 1] if position[0] <= len(feed) else None
    jarvis.recognizer, jarvis.brain, jarvis._in_conversation, jarvis._listen_until = hearing, brain, True, 1e12
    jarvis.mic = mock.Mock(on=True, silent_for=lambda: 0, replaced=lambda: False, deaf=lambda: False, read=read, pending=lambda: 0, keep=lambda found: None, trim=lambda most: None, flush=lambda: None)
    for block in blocks((room[-5 * RATE:] * LOUD).astype(np.int16)):  # He has been waiting there for a while.
        jarvis._room.hear(block)
    act = lambda name, args, ctx=None: did.append((name, args, position[0] * BLOCK / RATE)) or "OK: done"
    jarvis._act = act
    jarvis._look = lambda: None  # Never the real screen.
    with mock.patch.object(speech.time, "monotonic", lambda: position[0] * BLOCK / RATE), mock.patch.object(engine, "run_tool", act):
        jarvis._stop_now.is_set = lambda: position[0] > len(feed)
        while position[0] <= len(feed):
            jarvis._stop_now.clear = lambda: None
            jarvis._listen()
    return did, said


def meaning(name, args):
    change = args.get("change")
    return f"{name} {'up' if change and change > 0 else 'down' if change else ' '.join(str(value) for value in args.values())}".lower().strip()


COMMANDS = {"Open YouTube": "open_website youtube.com", "Close Microsoft Edge": "close_app microsoft edge", "Volume fifty": "set_volume 50", "Pause the music": "media play_pause", "Take a screenshot": "take_screenshot",
            "Turn the volume down": "set_volume down", "Lock my computer": "power lock"}
TELUGU = {"యూట్యూబ్ ఓపెన్ చెయ్యి": "open_website youtube.com", "వాల్యూమ్ తగ్గించు": "set_volume down", "స్క్రీన్‌షాట్ తీసుకో": "take_screenshot", "కంప్యూటర్ లాక్ చెయ్యి": "power lock", "బ్లూటూత్ ఆన్ చెయ్యి": "switch_wireless bluetooth true"}


def check_commands(above, need):
    passed = True
    for language, tests in (("English", COMMANDS), ("Telugu", TELUGU)):
        right, extra, waits, wrong, total = 0, 0, [], [], 0
        for said, want in tests.items():
            for voice in ((0, 3, 4) if language == "English" else ("padmavathi", "venkatesh")):
                clip = speak(said, voice, 0) if language == "English" else speak_telugu(said, voice)
                ends, total = 2.0 + len(clip) / RATE, total + 1
                did, events = converse(scene(clip, above, after=4))
                found = [at for name, args, at in did if meaning(name, args) == want]
                right, extra = right + bool(found), extra + len(did) - bool(found)
                if found:
                    waits.append(found[0] - ends)
                else:
                    wrong.append(f"{said}: {[text for event, text in events if event == 'heard']}")
        print(f"{language} commands {above} dB above the room: {right} of {total}, {extra} wrong actions, done {np.median(waits or [9]):.2f} s after the last word (slowest {max(waits or [9]):.2f})", *wrong[:6], sep="\n     ", flush=True)
        passed &= right >= need * total * (1 if language == "English" else 0.8)
    return passed


def check_others():
    """Nobody talks to him, but the room does, during a conversation."""
    from voicecontrol.brain import Brain
    brain = Brain(settings)
    brain.load()
    did, events = converse((room[:RATE * 24] * LOUD).clip(-32768, 32767).astype(np.int16), brain)
    near = np.concatenate([part for n, text in enumerate(("Did you finish the assignment for Monday", "She closed the door and left", "I have a class at nine tomorrow", "Pass me the charger when you are done"))
                           for part in (scene(speak(text, (0, 1, 3, 4)[n], 0), 8, 0.5, 1.5),)])
    also, more = converse(near, brain)
    print(f"only the room, 24 s: did {did}, heard {[text for event, text in events if event == 'heard']}\nsomeone near talking to others: did {also}, heard {[text for event, text in more if event == 'heard']}", flush=True)
    return not did and not also


def check_voice():
    """Is a learned voice still known in the room, and are other people still refused? Never touches the user's own voice profile."""
    import tempfile
    from voicecontrol import voiceprint
    voiceprint.VOICE_PROFILE = Path(tempfile.gettempdir()) / f"jarvis-test-voice-{os.getpid()}.dat"
    quiet = lambda clip: np.concatenate([np.zeros(4000), clip.astype(np.float64), np.zeros(4000)]).astype(np.int16)
    passed = True
    lines = [*COMMANDS, "Stop listening", "Open Chrome and search for the weather tomorrow", "What time is it"]
    owners = {}
    for voice in (0, 1, 3, 4):
        owners[voice] = voiceprint.VoiceMatcher()
        owners[voice].learn([quiet(speak(text, voice, 0)) for text in engine.SENTENCES])
    print("thresholds:", {voice: round(matcher.threshold, 2) for voice, matcher in owners.items()}, flush=True)
    for above in (None, 15, 10, 5):
        own, other = [], []
        for voice, matcher in owners.items():
            for speaker in owners:
                for line in lines if speaker == voice else lines[::3]:
                    clip = speak(line, speaker, 0)
                    sound = quiet(clip) if above is None else scene(clip, above, 0.6, 0.4)
                    (own if speaker == voice else other).append((*matcher.is_owner(sound), len(clip) / RATE))
        accepted, wrong = sum(ok for ok, *_ in own), sum(ok for ok, *_ in other)
        print(f"{'quiet room' if above is None else f'{above} dB above the room'}: own voice accepted {accepted} of {len(own)} (scores {np.percentile([s for _, s, _ in own], [5, 25, 50]).round(2)}), "
              f"other people {wrong} of {len(other)} (highest scores {np.sort([s for _, s, _ in other])[-4:].round(2)})", flush=True)
        passed &= accepted >= len(own) * (0.9 if above != 5 else 0.75) and wrong <= len(other) * 0.05
    voiceprint.VOICE_PROFILE.unlink(missing_ok=True)
    return passed


parts = {"calls": check_calls, "others": check_others, "voice": check_voice, "15": lambda: check_commands(15, 0.9), "10": lambda: check_commands(10, 0.9), "5": lambda: check_commands(5, 0.8), "2": lambda: check_commands(2, 0.5)}
passed = [parts[name]() for name in (sys.argv[1:] or parts)]
sys.stdout.flush()
os._exit(0 if all(passed) else 1)
