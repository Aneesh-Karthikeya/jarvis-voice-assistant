"""How long from the end of speech until Jarvis acts, in real time, and does it do the right thing?

Uses computer speech and made-up screens. Every action is a dummy and nothing is played, saved or shown.
Run it while nothing else uses the graphics card: .\\.venv\\Scripts\\python.exe tests\\check_speed.py
"""
import json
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
from voices import speak, speak_telugu

from voicecontrol import actions, engine, screen, voiceprint
from voicecontrol.settings import Settings

voiceprint.VOICE_PROFILE = Path(tempfile.gettempdir()) / "jarvis-test-voice.dat"  # Never the user's own profile.
Settings.save = lambda self: None
engine.winsound.MessageBeep = lambda _: None
engine.warm_up = lambda: None
mail, spots = sample_screen.mail()
screen.take_picture = lambda box=None: screen.Picture(mail, (0, 0, sample_screen.W, sample_screen.H), sample_screen.full["mail"])  # Never the real screen.
NAMES = [engine.names.Thing(name, (number, number)) for number, name in enumerate(("Stream", "Classwork", "Purushottama Rao K posted a new assignment: PCA", "More options for PCA", "Purushottama Rao K posted a new assignment: SVM", "Lab record submission dates changed",
                                                                                 "Python Tutorial for Beginners", "Java Tutorial for Beginners", "Turn in"))]
engine.names.on_screen = lambda boxes=False, texts=False: [] if boxes or texts else time.sleep(0.2) or NAMES  # As long as it takes for a full page. Never the real screen.
engine.names.bring = lambda name, typing=False: False
acted = []
for name, tool in actions.TOOLS.items():
    tool.run = lambda ctx, _name=name, **args: acted.append((time.monotonic(), _name, args)) or "done"


class Mic:
    """Delivers speech at the speed a real microphone does, in 80 ms pieces."""
    on, level, name, borrowed = True, 0.01, "test", ""

    def __init__(self):
        self.audio, self.start, self.next = np.zeros(0, np.int16), time.monotonic(), 0

    def play(self, clip):
        self.audio, self.start, self.next = np.concatenate([np.zeros(6400, np.int16), clip]), time.monotonic(), 0
        self.speech_ends = self.start + len(self.audio) / 16000

    def pending(self):
        return max(0, int((time.monotonic() - self.start) / 0.08) - self.next)

    def read(self, timeout=0.2):
        time.sleep(max(0.0, self.start + (self.next + 1) * 0.08 - time.monotonic()))
        self.next += 1
        return self.block(self.next - 1)

    def block(self, number):
        block = self.audio[number * 1280:(number + 1) * 1280]
        block = np.concatenate([block, np.zeros(1280 - len(block), np.int16)])
        return (block + np.random.default_rng(number + 1).normal(0, 30, 1280)).clip(-32768, 32767).astype(np.int16)

    def waiting(self):
        return [self.block(number) for number in range(self.next, self.next + self.pending())]

    def flush(self): pass
    def trim(self, most): pass
    def keep(self, blocks): pass
    def silent_for(self): return 0
    def replaced(self): return False
    def deaf(self): return False
    def muted(self, now=False): return ""
    def elsewhere(self, length): return None
    def start_(self): pass
    def stop(self): pass


GROUPS = {
    "simple commands": [("Set the volume to forty percent", "set_volume", 40), ("Open Chrome", "open_app", "chrome"), ("Mute", "set_mute", True),
                        ("Take a screenshot", "take_screenshot", None), ("Turn off Bluetooth", "switch_wireless", False),
                        ("Close Notepad", "close_app", "notepad"), ("Next song", "media", "next"), ("Minimize this window", "window_action", "minimize")],
    "commands for the AI": [("Make it a bit louder and open Notepad", "set_volume", None), ("My eyes hurt, make everything dark", "dark_mode", True),
                            ("Make a new folder called holiday on my desktop", "create_folder", "holiday"),
                            ("I can hardly see the screen, brighten it", "set_brightness", None)],
    "longer sentences, first part": [("Open Chrome and set the volume to thirty percent", "open_app", "chrome"), ("Mute the sound and then take a screenshot please", "set_mute", True),
                                     ("Turn on dark mode, open Notepad and set the brightness to sixty", "dark_mode", True), ("Take a screenshot and remind me in ten minutes to call home", "take_screenshot", None)],
    "by a name on the screen": [("Open the lab record", "click_named", "Lab record submission dates changed"), ("Open the PCA assignment", "click_named", "Purushottama Rao K posted a new assignment: PCA"),
                                ("Play the python tutorial", "click_named", "Python Tutorial for Beginners"), ("Click on classwork", "click_named", "Classwork")],
    "by a name, in Telugu": [("పీసీఏ అసైన్మెంట్ ఓపెన్ చెయ్యి", "click_named", "Purushottama Rao K posted a new assignment: PCA"), ("ల్యాబ్ రికార్డ్ ఓపెన్ చెయ్యి", "click_named", "Lab record submission dates changed"),
                             ("పైథాన్ ట్యుటోరియల్ ప్లే చెయ్యి", "click_named", "Python Tutorial for Beginners"), ("క్లాస్ వర్క్ మీద క్లిక్ చెయ్యి", "click_named", "Classwork")],
    "commands in Telugu": [("వాల్యూమ్ తగ్గించు", "set_volume", -10), ("యూట్యూబ్ ఓపెన్ చెయ్యి", "open_website", None), ("ఈ విండో క్లోజ్ చెయ్యి", "close_app", None), ("బ్లూటూత్ ఆన్ చెయ్యి", "switch_wireless", True),
                           ("స్క్రీన్‌షాట్ తీసుకో", "take_screenshot", None), ("ఐదు నిమిషాలకు టైమర్ పెట్టు", "set_timer", 300)],
    "commands on the screen": [("Open the email from the bank", "click_seen", "the email from Bank"), ("Reply to this", "click_seen", "the green Reply button"),
                               ("Write a new email", "click_seen", "the Compose button"), ("Delete this email", "click_seen", "the red Delete button")],
}


def is_right(expected, detail, done):
    if not done or done[1] != expected:
        return False
    args = done[2]
    if expected in ("click_seen", "work_step"):
        left, top, right, bottom = spots[detail]
        return left <= args["x"] / 1000 * sample_screen.W <= right and top <= args["y"] / 1000 * sample_screen.H <= bottom
    return detail is None or any(value is detail or str(value).lower() == str(detail).lower() for value in args.values())


BIG = [("Open the email from the bank", "the email from Bank"), ("Reply to this", "the green Reply button"), ("Click on the compose button", "the Compose button"), ("Delete this email", "the red Delete button"), ("Click on the mail from the bank please", "the email from Bank")]
big = "claude" in sys.argv  # The big brain, with the user's API key. It sees only the made-up screen.
if big:
    GROUPS = {"with the big brain": [(line, "work_step", spot) for line, spot in BIG if "--tell" not in sys.argv or line.split()[0] in sys.argv]}
mic = Mic()
app = engine.Engine(Settings(voice_replies=False, big_brain=big, use_claude=big, claude_model=next((word for word in sys.argv if word in ("opus", "sonnet", "haiku")), "")),
                    lambda event, **data: print("    ", event, data.get("text") or data) if "--tell" in sys.argv and event not in ("status", "loading") else None)
app.confirm = lambda what: True
engine.exactly_one = lambda name: False  # Never the real screen.
if big:  # The screen never changes here, so it stops after the first step.
    actions.TOOLS["work_step"].run = lambda ctx, **args: (acted.append((time.monotonic(), "work_step", json.loads(args["details"]))), app._stop_now.set()) and "done"
app._load_mic = lambda: mic
app._load()
if big:
    app.brain.load()
    time.sleep(3)
    from voicecontrol import claudebrain
    asked, really = [], claudebrain.ClaudeBrain._start
    claudebrain.ClaudeBrain._start = lambda self, content: (asked.append(time.monotonic()), really(self, content))[1]
    if "--not-ahead" in sys.argv:  # As it was before: he asks only when the sentence is surely over.
        app.brain.big.begin = lambda *args: None
actions.installed_apps()  # The app loads this list when it starts.
english_voice, telugu_voice = [speak(sentence) for sentence in engine.SENTENCES], [speak_telugu(line).astype(np.int16) for line in ("రేపు వెదర్ ఎలా ఉంటుంది బ్యాటరీ ఎంత ఉంది", "ఈ విండో క్లోజ్ చేసి క్రోమ్ ఓపెన్ చెయ్యి", "ఐదు నిమిషాలకు టైమర్ పెట్టు స్క్రీన్‌షాట్ తీసుకో", "వాల్యూమ్ పెంచు", "వినడం ఆపు")]
good = total = 0
for group, lines in GROUPS.items():
    if "--telugu" in sys.argv and "Telugu" not in group:
        continue
    app.matcher.learn(telugu_voice if "Telugu" in group else english_voice)  # Someone else's voice would be ignored.
    delays = []
    for line, expected, detail in lines:
        clip = speak(line) if line.isascii() else speak_telugu(line).astype(np.int16)
        app._start_conversation(skip=0)
        acted.clear()
        mic.play(clip)
        app._listen()
        while time.monotonic() < mic.speech_ends:  # He heard a pause in the middle. The rest comes with the next listening, as in a conversation.
            app._listen()
        done = acted[0] if acted else None
        passed = is_right(expected, detail, done) and (group != "longer sentences, first part" or len(acted) == (3 if "Notepad" in line else 2))
        good, total = good + passed, total + 1
        delay = done[0] - mic.speech_ends if done else None
        delays += [delay] if done else []
        if big and done:
            before = [at for at in asked if at < done[0]]
            print(f"      Claude was asked {len(asked)} times, the last {before[-1] - mic.speech_ends:.2f} s after the last word, and needed {done[0] - before[-1]:.2f} s")
            asked.clear()
        print(f"  {'PASS' if passed else 'FAIL'} {delay if delay is None else round(delay, 2)} s {line!r} -> {[a[1:] for a in acted]}", flush=True)
    if delays:
        print(f"{group}: {sum(delays) / len(delays):.2f} s on average, slowest {max(delays):.2f} s")
print(f"{good} of {total} right")
app.brain.stop()
voiceprint.VOICE_PROFILE.unlink(missing_ok=True)
sys.stdout.flush()
os._exit(0 if good == total else 1)
