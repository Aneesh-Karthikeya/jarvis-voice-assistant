"""Are commands in Telugu understood, mixed with English as people say them, and is other Telugu left alone? Nothing is played or carried out.

Run: .\\.venv\\Scripts\\python.exe tests\\check_telugu.py           (all parts, or add: commands, noise, others, free, names, names2, talk)
"""
import os
import sys
import time
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [os.environ.get("JARVIS_ROOT", str(HERE.parent)), str(HERE)]
import comtypes
import numpy as np

comtypes.CoInitialize()
from voices import CHATTER, TELUGU_CHATTER, crowd, speak, speak_telugu

from voicecontrol import actions, engine, indic, phrases, speech
from voicecontrol.settings import Settings

engine.names.on_screen = lambda: []  # Never the real screen.

RATE, WHO = 16000, ("padmavathi", "venkatesh")
MIXED = {
    "యూట్యూబ్ ఓపెన్ చెయ్యి": "open_website youtube", "క్రోమ్ ఓపెన్ చెయ్యి": "open_app chrome", "క్రోమ్ క్లోజ్ చెయ్యి": "close_app chrome", "వాల్యూమ్ పెంచు": "set_volume up",
    "వాల్యూమ్ తగ్గించు": "set_volume down", "వాల్యూమ్ యాభై చెయ్యి": "set_volume 50", "బ్రైట్‌నెస్ పెంచు": "set_brightness up", "బ్రైట్‌నెస్ తగ్గించు": "set_brightness down",
    "బ్లూటూత్ ఆన్ చెయ్యి": "switch_wireless bluetooth true", "వైఫై ఆఫ్ చెయ్యి": "switch_wireless wifi false", "స్క్రీన్‌షాట్ తీసుకో": "take_screenshot", "సాంగ్ పాజ్ చెయ్యి": "media play_pause",
    "నెక్స్ట్ సాంగ్ ప్లే చెయ్యి": "media next", "స్పాటిఫై ఓపెన్ చెయ్యి": "open_app spotify", "వాట్సాప్ ఓపెన్ చెయ్యి": "open_app whatsapp", "కంప్యూటర్ లాక్ చెయ్యి": "power lock",
    "మ్యూట్ చెయ్యి": "set_mute true", "డౌన్‌లోడ్స్ ఫోల్డర్ ఓపెన్ చెయ్యి": "open_folder downloads", "ఐదు నిమిషాలకు టైమర్ పెట్టు": "set_timer 300", "ఈ విండో క్లోజ్ చెయ్యి": "close_app",
    "డార్క్ మోడ్ ఆన్ చెయ్యి": "dark_mode true", "యూట్యూబ్ లో తెలుగు సాంగ్స్ ప్లే చెయ్యి": "web_search youtube"}
PURE = {"శబ్దం పెంచు": "set_volume up", "శబ్దం తగ్గించు": "set_volume down", "పాట ఆపు": "media play_pause", "తర్వాతి పాట": "media next", "సమయం ఎంత": "system_info time",
        "ఈ కిటికీ మూసెయ్యి": "close_app", "క్రోమ్ తెరువు": "open_app chrome", "వెలుతురు తగ్గించు": "set_brightness down"}
OTHERS = {"క్రోమ్ లో కొత్త టాబ్ ఓపెన్ చెయ్యి": "", "వర్డ్ ఓపెన్ చేసి వాల్యూమ్ తగ్గించు": "open_app word", "యూట్యూబ్ లో అరిజిత్ సింగ్ సాంగ్స్ ప్లే చెయ్యి": "web_search songs youtube",
          "గూగుల్ లో క్రికెట్ స్కోర్ సెర్చ్ చెయ్యి": "web_search cricket", "రేపు వెదర్ ఎలా ఉంటుంది": "weather tomorrow", "బ్యాటరీ ఎంత ఉంది": "system_info battery", "ఇన్‌స్టాగ్రామ్ ఓపెన్ చెయ్యి": "open_website instagram",
          "పది నిమిషాలకు టైమర్ పెట్టు": "set_timer 600", "వాల్యూమ్ కొంచెం తగ్గించు": "set_volume down", "ఎడ్జ్ క్లోజ్ చెయ్యి": "close_app edge"}
FREE = {"ఇక్కడ చాలా చీకటిగా ఉంది స్క్రీన్ వెలుగు పెంచు": "set_brightness up", "ఈ శబ్దం చాలా ఎక్కువగా ఉంది తగ్గించు": "set_volume down", "అమ్మకి ఫోన్ చేయాలని గుర్తు చెయ్యి పది నిమిషాల తర్వాత": "set_timer 600",
        "కంప్యూటర్ ని ఆఫ్ చెయ్యి": "power shutdown", "హైదరాబాద్ లో వాతావరణం ఎలా ఉంది": "weather hyderabad", "గూగుల్ లో ఇంజనీరింగ్ ఉద్యోగాలు వెతుకు": "web_search", "నాకు నోట్‌ప్యాడ్ కావాలి తెరువు": "open_app notepad",
        "వర్డ్ మూసేసి యూట్యూబ్ తెరువు": "close_app word", "బ్లూటూత్ ని ఆపేయ్": "switch_wireless bluetooth false", "స్క్రీన్ ని లాక్ చేసెయ్": "power lock"}
TALK = (*TELUGU_CHATTER, "ఎగ్జామ్ కి ఏం చదివావు", "ఈ ప్రాబ్లం ఎలా సాల్వ్ చెయ్యాలి", "నా పెన్ను ఇటు ఇవ్వు", "క్యాంటీన్ కి వెళ్దాం పద")
ENGLISH_TALK = CHATTER[:5]

settings, random = Settings(voice_replies=False), np.random.default_rng(5)
hearing = speech.Recognizer(settings)
free = indic.Telugu() if indic.installed() else None  # As in the app.
actions._apps[:] = [{"Name": name, "AppID": name} for name in ("Microsoft Edge", "Google Chrome", "Spotify", "WhatsApp", "Word", "Excel", "Visual Studio Code", "Notepad", "File Explorer")]


def scene(clip, noise=25, behind=None, below=10.0):
    """below: how many decibels softer the people behind are."""
    clip = np.concatenate([np.zeros(4000), clip / np.abs(clip).max() * 5000, np.zeros(4800)])
    if behind is not None:
        other = np.take(behind, np.arange(at := random.integers(len(behind)), at + len(clip)), mode="wrap")
        clip = clip + other * (np.sqrt(np.mean(clip[4000:-4800] ** 2) / np.mean(other ** 2)) * 10 ** (-below / 20))
    return (clip + random.normal(0, noise, len(clip))).clip(-32768, 32767).astype(np.int16)


def understand(sound, brain=None):
    """The real way from a recording to actions, without the waiting. Returns what he would do, and how long the hearing took."""
    did, took = [], []
    jarvis = engine.Engine(settings, lambda event, **data: None)
    jarvis.recognizer, jarvis.brain, jarvis._in_conversation, jarvis._listen_until, jarvis.free_telugu = hearing, brain, True, 1e12, free
    jarvis.mic = mock.Mock(on=True, silent_for=lambda: 0, replaced=lambda: False, deaf=lambda: False, muted=lambda now=False: "")
    jarvis._act = lambda name, args: did.append((name, args)) or "OK: done"
    jarvis._look = lambda: None  # Never the real screen.

    def record(mic, stopped, early=None, during=None, **_):
        start = time.perf_counter()
        during([], True)  # The names on the screen are read while the user speaks.
        early(sound)
        took.append(time.perf_counter() - start)
        return sound
    words = []
    jarvis.emit = lambda event, **data: event == "heard" and words.append(data["text"])
    with mock.patch.object(engine.speech, "record_command", record), mock.patch.object(engine, "run_tool", lambda name, args, ctx: did.append((name, args)) or "OK: done"):
        jarvis._listen()
    return did, took[0], (words or [""])[0], jarvis.telugu


def meaning(step):
    name, args = step
    change = args.get("change")
    return f"{name} {'up' if change and change > 0 else 'down' if change else ' '.join(str(value) for value in args.values())}".lower().strip()


def right(did, want):
    wanted = want.split()
    return bool(did) and (not wanted or (got := meaning(did[0])).split()[0] == wanted[0] and all(word in got for word in wanted[1:]))


def count(name, tests, brain=None, behind=None, below=10.0, need=0.0):
    good, times, wrong, total = 0, [], [], 0
    for said, want in tests.items():
        for who in WHO:
            did, took, words, _ = understand(scene(speak_telugu(said, who), behind=behind, below=below), brain)
            ok, total = right(did, want), total + 1
            good += ok
            times.append(took)
            if not ok:
                wrong.append(f"{said} -> {words!r} {[meaning(step) for step in did]}")
    print(f"{name}: {good} of {total} right, heard in {1000 * np.median(times):.0f} ms", *wrong, sep="\n     ", flush=True)
    return good >= need * total


def load_brain():
    from voicecontrol.brain import Brain
    brain = Brain(settings)
    brain.load()
    return brain


def check_commands():
    return all([count("mixed with English", MIXED, need=0.8), count("all in Telugu", PURE, need=0.7)])


def check_noise():
    behind = crowd()
    return all([count(f"in a room full of people, {below} dB softer than you", MIXED, behind=behind, below=below, need=need) for below, need in ((15, 0.75), (8, 0.6))])


def check_others():
    return count("less usual ones, with the AI", OTHERS, load_brain(), need=0.6)


def check_free():
    return count("free sentences", FREE, load_brain(), need=0.75)


NAMED = {"పీసీఏ అసైన్మెంట్ ఓపెన్ చెయ్యి": "assignment: PCA", "ఎస్వీఎం అసైన్మెంట్ ఓపెన్ చెయ్యి": "assignment: SVM", "ల్యాబ్ రికార్డ్ ఓపెన్ చెయ్యి": "Lab record", "క్లాస్ వర్క్ మీద క్లిక్ చెయ్యి": "Classwork", "యూనిట్ ఫైవ్ నోట్స్ ఓపెన్ చెయ్యి": "Unit 5",
         "పైథాన్ ట్యుటోరియల్ ప్లే చెయ్యి": "Python", "రాధిమా సాంగ్ ప్లే చెయ్యి": "Radhimaa", "కిస్సిక్ సాంగ్ ప్లే చెయ్యి": "Kissik", "బుట్టబొమ్మ సాంగ్ ప్లే చెయ్యి": "Butta", "మెషిన్ లెర్నింగ్ కోర్స్ ఓపెన్ చెయ్యి": "Machine", "మాయా మెయిల్ ఓపెన్ చెయ్యి": "Maya",
         "డీబీఎంఎస్ ల్యాబ్ ఓపెన్ చెయ్యి": "DBMS", "చికెన్ బిర్యానీ వీడియో ప్లే చెయ్యి": "chicken"}
UNNAMED = ("యూనిట్ సిక్స్ నోట్స్ ఓపెన్ చెయ్యి", "థర్డ్ వీడియో ప్లే చెయ్యి", "అసైన్మెంట్ ఓపెన్ చెయ్యి", "వర్డ్ ఓపెన్ చెయ్యి", "యూట్యూబ్ ఓపెన్ చెయ్యి", "పుష్ప సాంగ్ ప్లే చెయ్యి", "వాల్యూమ్ పెంచు", "పీసీఏ అసైన్మెంట్ చాలా కష్టం")
PAGE = ["Classwork", "People", "Stream", "Posted a new assignment: PCA", "More options for PCA", "Posted a new assignment: SVM", "Posted a new material: Unit 5 notes", "Posted a new material: Unit 4 notes", "Lab record submission dates changed", "Turn in",
        "Radhimaa (Music Video) | Sai Abhyankkar", "Kissik (Lyrical Video) | Pushpa 2 The Rule", "Peelings Video Song | Pushpa 2", "Butta Bomma Video Song", "Python Tutorial for Beginners", "Machine Learning full course in 10 hours", "How to make chicken biryani at home",
        "Maya, Meeting tomorrow, Can we meet at 11?", "DBMS lab.zip", "Subscribe"]

# A second page, with sentences that the rules were never tuned for.
NAMED_TOO = {"బయాలజీ నోట్స్ ఓపెన్ చెయ్యి": "Biology", "హాస్టల్ ఫీజు రిసిప్ట్ ఓపెన్ చెయ్యి": "Hostel", "డేటా మైనింగ్ ప్రెజెంటేషన్ ఓపెన్ చెయ్యి": "Data Mining", "ఇంటర్న్‌షిప్ సర్టిఫికెట్ ఓపెన్ చెయ్యి": "Internship", "ప్రియాంక మెయిల్ ఓపెన్ చెయ్యి": "Priyanka",
             "గేమ్ ఛేంజర్ ట్రైలర్ ప్లే చెయ్యి": "Game Changer", "ఏఐ ల్యాబ్ ఓపెన్ చెయ్యి": "AI Lab", "మిడ్ మార్క్స్ ఓపెన్ చెయ్యి": "Mid Marks", "బాహుబలి వీడియో ప్లే చెయ్యి": "Baahubali", "నోటిఫికేషన్స్ మీద క్లిక్ చెయ్యి": "Notifications", "యూనిట్ టూ ఓపెన్ చెయ్యి": "Unit 2",
             "లైబ్రరీ బుక్స్ ఓపెన్ చెయ్యి": "Library"}
UNNAMED_TOO = ("కెమిస్ట్రీ నోట్స్ ఓపెన్ చెయ్యి", "యూనిట్ ఫోర్ ఓపెన్ చెయ్యి", "సలార్ ట్రైలర్ ప్లే చెయ్యి", "ప్రశాంత్ మెయిల్ ఓపెన్ చెయ్యి", "ఎంఎల్ ల్యాబ్ ఓపెన్ చెయ్యి", "క్రోమ్ ఓపెన్ చెయ్యి")
PAGE_TOO = ["Home", "Biology notes.docx", "Hostel fee receipt.pdf", "Data Mining presentation", "Internship certificate 2026", "Priyanka, Group project, Please check the slides", "Game Changer Trailer | Ram Charan", "AI Lab", "Mid Marks", "Baahubali - The Epic", "Notifications", "Unit 2", "Unit 3",
            "Library books due", "Account", "Help", "Delete"]


def check_names(page=PAGE, named=NAMED, unnamed=UNNAMED):
    """Clicking by a name on the screen. It is clicked only if it is clear, and never something else."""
    things, right, slow, wrong = [engine.names.Thing(name, (n, n)) for n, name in enumerate(page)], 0, [], []
    with mock.patch.object(engine.names, "on_screen", lambda: things):
        for said, want in [*named.items(), *((said, "") for said in unnamed)]:
            for who in WHO:
                did, _, words, _ = understand(scene(speak_telugu(said, who)))
                clicked = did[0][1]["name"] if did and did[0][0] == "click_named" else ""
                if bool(want) == bool(clicked) and want in clicked:
                    right += 1
                elif clicked:
                    wrong.append(f"WRONG {said} -> {words!r} {clicked!r}")
                elif want and did and (did[0][0] not in ("open_app", "click_on") or engine._exists(*did[0]) and did[0][0] == "open_app"):  # What doesn't exist goes on to the big brain.
                    wrong.append(f"SOMETHING ELSE {said} -> {words!r} {meaning(did[0])}")
                else:
                    slow.append(f"left to the big brain: {said} -> {words!r}")
    print(f"by a name on the screen: {right} right, {len(slow)} left to the big brain, {len(wrong)} wrong", *wrong, *slow, sep="\n     ", flush=True)
    return not wrong and right >= 0.8 * (right + len(slow))


def check_talk():
    brain, acted, total = load_brain(), [], 0
    for said in TALK:
        for who in WHO:
            did, _, words, _ = understand(scene(speak_telugu(said, who)), brain)
            total += 1
            if did:
                acted.append(f"{said} -> {words!r} {[meaning(step) for step in did]}")
    for said in ENGLISH_TALK:
        for voice in (0, 3, 4):
            did, _, words, spoke_telugu = understand(scene(speak(said, voice, 0).astype(float)), brain)
            total += 1
            if did or spoke_telugu:
                acted.append(f"{said} -> {words!r} {[meaning(step) for step in did]}")
    print(f"other talk: acted on {len(acted)} of {total}", *acted, sep="\n     ", flush=True)
    return len(acted) <= total * 0.1


parts = {"commands": check_commands, "noise": check_noise, "others": check_others, "free": check_free, "names": check_names, "names2": lambda: check_names(PAGE_TOO, NAMED_TOO, UNNAMED_TOO), "talk": check_talk}
passed = [parts[name]() for name in (sys.argv[1:] or parts)]
sys.stdout.flush()
os._exit(0 if all(passed) else 1)
