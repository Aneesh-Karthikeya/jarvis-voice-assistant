"""Does he do exactly what is meant, in the right browser, app and place? Sentences the way they are really said, in mixed Telugu and in English.
They come as text, written the way his Telugu ear writes them, with its mistakes. Nothing is carried out.

Run: .\\.venv\\Scripts\\python.exe tests\\check_mixed.py            (or add: telugu, english)
"""
import sys
import time
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
sys.stdout.reconfigure(encoding="utf-8")
from voicecontrol import actions, engine, extras, indic
from voicecontrol.brain import Brain
from voicecontrol.settings import Settings

engine.names.on_screen = lambda: []  # Never the real screen.

# What has to be done: "action detail detail". Several right ways are separated by /, several actions by +. A "!" before a detail: it must not be there.
TELUGU = {
    "గూగుల్ క్రోమ్ంలోనే గూగుల్ క్లాస్రూమ్ ఓపెన్ చెయి": "open_website classroom chrome",
    "గూగుల్ క్రోమ్లో ఓపెన్ చే గూగుల్ క్లాస రూమ్ మైక్రోసాఫ్ట్ ఎడ్జ్లో కాదు": "open_website classroom chrome",
    "గూగుల్ క్లాస్‌రూమ్ ఓపెన్ చెయ్యి": "open_website classroom",
    "క్రోమ్ లో యూట్యూబ్ ఓపెన్ చెయ్యి": "open_website youtube chrome",
    "ఎడ్జ్ లో కాదు క్రోమ్ లో జీమెయిల్ ఓపెన్ చెయ్యి": "open_website mail chrome",
    "ఎడ్జ్ వద్దు క్రోమ్ ఓపెన్ చెయ్యి": "open_app chrome",
    "క్రోమ్ కాదు ఎడ్జ్ ఓపెన్ చెయ్యి": "open_app edge",
    "క్రోమ్ లో క్రికెట్ స్కోర్ సెర్చ్ చెయ్యి": "web_search cricket chrome",
    "క్రోమ్ లో యూట్యూబ్ ఓపెన్ చేసి తెలుగు పాటలు ప్లే చెయ్యి": "web_search youtube telugu chrome",
    "యూట్యూబ్ లో అల్లు అర్జున్ సాంగ్స్ ప్లే చెయ్యి": "web_search youtube songs",
    "క్రోమ్ క్లోజ్ చేసి ఎడ్జ్ ఓపెన్ చెయ్యి": "close_app chrome + open_app edge",
    "క్రోమ్ తప్ప అన్నీ క్లోజ్ చెయ్యి": "close_windows chrome",
    "వాట్సాప్ ఓపెన్ చెయ్యి": "open_app whatsapp / open_website whatsapp",
    "వర్డ్ ఓపెన్ చేసి వాల్యూమ్ తగ్గించు": "open_app word + set_volume -",
    "వాల్యూమ్ ఫుల్ పెట్టు": "set_volume 100",
    "వాల్యూమ్ సగం చెయ్యి": "set_volume 50",
    "వాల్యూమ్ ఇరవై ఐదు పెట్టు": "set_volume 25",
    "సౌండ్ చాలా ఎక్కువగా ఉంది కొంచెం తగ్గించు": "set_volume -",
    "బ్రైట్‌నెస్ ఫుల్ పెట్టు": "set_brightness 100",
    "లైట్ తగ్గించు స్క్రీన్ ది": "set_brightness -",
    "నా డౌన్‌లోడ్స్ ఓపెన్ చెయ్యి": "open_folder downloads",
    "డెస్క్‌టాప్ మీద కొత్త ఫోల్డర్ చెయ్యి ప్రాజెక్ట్ అని": "create_folder project",
    "రేపు ఉదయం ఆరు గంటలకి అలారం పెట్టు": "set_alarm 6",
    "పదిహేను నిమిషాలకి టైమర్ పెట్టు": "set_timer 900",
    "సాయంత్రం ఐదు గంటలకి క్లాస్ ఉందని గుర్తు చెయ్యి": "set_alarm 5 / set_alarm 17",
    "టైం ఎంత అయింది": "system_info time",
    "ఈ రోజు డేట్ ఏంటి": "system_info date",
    "చార్జింగ్ ఎంత ఉంది": "system_info battery",
    "వైఫై ఆఫ్ చెయ్యి": "switch_wireless wifi false",
    "బ్లూటూత్ ఆన్ చెయ్యి": "switch_wireless bluetooth true",
    "స్క్రీన్‌షాట్ తీయి": "take_screenshot",
    "పాట ఆపు": "media pause / media play_pause",
    "తర్వాతి పాట పెట్టు": "media next",
    "ఇంకో పాట పెట్టు": "media next",
    "ఇది మినిమైజ్ చెయ్యి": "window_action minimize",
    "ఈ ట్యాబ్ క్లోజ్ చెయ్యి": "press_keys ctrl+w",
    "కొత్త ట్యాబ్ ఓపెన్ చెయ్యి": "press_keys ctrl+t",
    "వెనక్కి వెళ్ళు": "press_keys alt+left",
    "కిందకి స్క్రోల్ చెయ్యి": "scroll down",
    "కొంచెం పైకి వెళ్ళు": "scroll up",
    "కంప్యూటర్ లాక్ చెయ్యి": "power lock",
    "లాప్‌టాప్ షట్‌డౌన్ చెయ్యి": "power shutdown",
    "డార్క్ మోడ్ ఆన్ చెయ్యి": "dark_mode true",
    "మ్యూట్ తీసెయ్యి": "set_mute false",
    "గూగుల్ మ్యాప్స్ లో చార్మినార్ చూపించు": "web_search maps charminar",
    "చాట్ జిపిటి ఓపెన్ చెయ్యి": "open_website chat / open_app chat",
    "నోట్‌ప్యాడ్ ఓపెన్ చేసి హలో అని టైప్ చెయ్యి": "open_app notepad + type_text hello",
    "సెట్టింగ్స్ ఓపెన్ చెయ్యి": "open_settings / open_app settings",
    "ఇన్‌స్టాగ్రామ్ క్రోమ్ లో ఓపెన్ చెయ్యి": "open_website instagram chrome",
    "గూగుల్ లో ఐపీఎల్ షెడ్యూల్ వెతుకు": "web_search ipl",
}
ENGLISH = {
    "open Google Classroom in Chrome": "open_website classroom chrome", "open Google Classroom in Google Chrome itself": "open_website classroom chrome",
    "open Google Classroom in Chrome not in Edge": "open_website classroom chrome", "not in Edge, open Google Classroom in Chrome": "open_website classroom chrome",
    "open Chrome and go to Google Classroom": "open_website classroom chrome", "go to Classroom on Chrome only": "open_website classroom chrome",
    "open YouTube in Chrome and play lofi beats": "web_search youtube lofi chrome", "in Chrome search for cricket scores": "web_search cricket chrome", "use Chrome to open Gmail": "open_website mail chrome",
    "don't open Edge, open Chrome": "open_app chrome", "open Chrome instead of Edge": "open_app chrome", "I said Chrome, not Edge": "open_app chrome", "open classroom": "open_website classroom",
    "open my classroom in chrome browser": "open_website classroom chrome", "close Edge and open Classroom in Chrome": "close_app edge + open_website classroom chrome",
    "always open websites in Chrome": "set_browser chrome", "make Chrome my default browser": "set_browser chrome / open_settings default", "play Telugu songs on YouTube in Chrome": "web_search youtube telugu chrome",
    "open WhatsApp web in Chrome": "open_website whatsapp chrome", "open instagram in edge": "open_website instagram edge", "search for photosynthesis in Edge": "web_search photosynthesis edge",
    "open LinkedIn and Gmail in Chrome": "open_website linkedin chrome + open_website mail chrome", "launch classroom.google.com with Chrome": "open_website classroom chrome",
}


# A second set, written without looking at the rules, to see how he does with what he wasn't made for.
TELUGU_MORE = {
    "యూట్యూబ్ క్లోజ్ చెయ్యి": "close_app youtube", "గూగుల్ క్లాస్‌రూమ్ క్లోజ్ చెయ్యి": "close_app classroom", "అన్నీ క్లోజ్ చెయ్యి": "close_windows", "ఇది క్లోజ్ చెయ్యి": "close_app / window_action close / press_keys",
    "వాల్యూమ్ పది పెంచు": "set_volume 10", "వాల్యూమ్ కొంచెం పెంచవా": "set_volume change", "సౌండ్ రావట్లేదు": "set_volume change / set_mute false / set_volume change + open_settings sound", "ఫుల్ స్క్రీన్ చెయ్యి": "press_keys f11 / window_action maximize",
    "నాకు కొన్ని తెలుగు పాటలు వినిపించు": "web_search telugu / web_search telugu + open_item video", "యూట్యూబ్ లో డీఎస్పీ పాటలు ప్లే చెయ్యి": "web_search youtube", "యూట్యూబ్ లో పైథాన్ ట్యుటోరియల్ వెతుకు": "web_search youtube python", "వీడియో పాజ్ చెయ్యి": "media p",
    "వీడియో మళ్ళీ ప్లే చెయ్యి": "media p", "నా రెజ్యూమే ఫైల్ ఎక్కడ ఉంది": "find_files resum", "డాక్యుమెంట్స్ ఫోల్డర్ ఓపెన్ చెయ్యి": "open_folder documents", "ఎక్సెల్ ఓపెన్ చెయ్యి": "open_app excel", "పవర్ పాయింట్ తెరువు": "open_app power",
    "కెమెరా ఓపెన్ చెయ్యి": "open_app camera", "క్యాలిక్యులేటర్ తెరువు": "open_app calculator", "స్పాటిఫై లో పాటలు ప్లే చెయ్యి": "open_app spotify / web_search / media p", "పది గంటలకి నన్ను నిద్ర లేపు": "set_alarm 10",
    "ఐదు నిమిషాల తర్వాత చెప్పు నీళ్ళు తాగమని": "set_timer 300", "ఒక గంట తర్వాత లాప్‌టాప్ ఆఫ్ చెయ్యి": "power 60", "హైదరాబాద్ వాతావరణం ఎలా ఉంది": "weather hyderabad", "రేపు వర్షం వస్తుందా": "weather tomorrow",
    "వైఫై సెట్టింగ్స్ ఓపెన్ చెయ్యి": "open_settings wifi", "లాప్‌టాప్ రీస్టార్ట్ చెయ్యి": "power restart", "స్క్రీన్ బ్రైట్‌నెస్ యాభై శాతం పెట్టు": "set_brightness 50", "విండో ఎడమ వైపు పెట్టు": "arrange_window left",
    "చాట్ జీపీటీ క్రోమ్ లో ఓపెన్ చెయ్యి": "open_website chat chrome", "వాట్సాప్ వెబ్ క్రోమ్ లో ఓపెన్ చెయ్యి": "open_website whatsapp chrome", "గూగుల్ లో ఇవాళ బంగారం ధర ఎంత అని వెతుకు": "web_search gold", "నేను చెప్పింది క్రోమ్ లో ఎడ్జ్ లో కాదు": "open_app chrome",
    "నోట్ రాసుకో రేపు ల్యాబ్ రికార్డ్ సబ్మిట్ చెయ్యాలి": "take_note lab", "ట్యాబ్ రిఫ్రెష్ చెయ్యి": "press_keys f5 / press_keys ctrl+r", "పేజీ రీలోడ్ చెయ్యి": "press_keys f5 / press_keys ctrl+r", "జూమ్ చెయ్యి కొంచెం": "press_keys ctrl",
}
ENGLISH_MORE = {
    "close YouTube": "close_app youtube", "close the classroom tab": "close_app classroom", "can you open my classroom": "open_website classroom", "increase the volume a little bit": "set_volume change", "the volume is too low": "set_volume change",
    "make the sound sixty": "set_volume 60", "put some Telugu songs": "web_search telugu / web_search telugu + open_item video", "play Naatu Naatu": "web_search naatu / web_search naatu + open_item video", "I want to watch python tutorials on YouTube": "web_search youtube python", "search what is machine learning": "web_search machine learning",
    "Google the weather in Vizag": "web_search vizag / weather vizag", "open file explorer": "open_app explorer / open_folder", "open my documents folder": "open_folder documents", "show me my recent downloads": "open_folder downloads / find_files", "go back to the previous page": "press_keys alt+left",
    "refresh this page": "press_keys f5 / press_keys ctrl+r", "open a new tab and search for IPL schedule": "web_search ipl / press_keys ctrl+t + web_search ipl", "minimize everything": "window_action show_desktop", "maximize this window": "window_action maximize", "switch to the next window": "press_keys alt+",
    "put Chrome on the left and Word on the right": "arrange_window left chrome + arrange_window right word", "remind me at 6 pm to submit the assignment": "set_alarm 6", "set an alarm for half past seven": "set_alarm 7:30 / set_alarm half", "wake me at 5:45": "set_alarm 5:45",
    "timer for one and a half minutes": "set_timer 90", "take a screenshot and open pictures": "take_screenshot + open_folder pictures", "turn off the wifi and bluetooth": "switch_wireless wifi + switch_wireless bluetooth", "how much battery is left": "system_info battery",
    "make a folder named semester five in documents": "create_folder semester documents", "turn the laptop off in ten minutes": "power 10", "stop the music": "media p", "skip this song": "media next", "open settings and go to bluetooth": "open_settings bluetooth",
    "type good morning everyone": "type_text good morning", "undo": "press_keys ctrl+z", "copy this": "press_keys ctrl+c", "select everything and copy it": "press_keys ctrl+a + press_keys ctrl+c", "what is the capital of Australia": "", "open WhatsApp": "open_app whatsapp",
}


# A third set, again written without looking at the rules.
TELUGU_THIRD = {
    "నాకు యూట్యూబ్ కావాలి": "open_website youtube", "క్లాస్‌రూమ్ చూపించు": "open_website classroom", "క్రోమ్ బ్రౌజర్ లో లింక్డ్ఇన్ తెరువు": "open_website linkedin chrome", "ఎడ్జ్ మూసేసి క్రోమ్ తెరువు": "close_app edge + open_app chrome",
    "వాల్యూమ్ ఎనభై కి పెంచు": "set_volume 80", "పాట వాల్యూమ్ తగ్గించు": "set_volume -", "కొంచెం సౌండ్ పెంచు రా": "set_volume change", "చాలా వెలుతురు ఉంది తగ్గించు": "set_brightness -", "అలారం పెట్టు ఉదయం ఆరున్నరకి": "set_alarm 6:30",
    "పది నిమిషాలు టైమర్ పెట్టవా": "set_timer 600", "ఫోటోలు చూపించు": "open_folder pictures", "గూగుల్ లో వర్చువల్ మెమరీ అంటే ఏంటి అని సెర్చ్ చెయ్యి": "web_search virtual", "పాత ట్యాబ్ మళ్ళీ తెరువు": "press_keys ctrl+shift+t",
    "యూట్యూబ్ లో కీరవాణి పాటలు పెట్టి వాల్యూమ్ ముప్పై చెయ్యి": "web_search youtube + set_volume 30", "స్క్రీన్ ఆఫ్ చెయ్యకుండా లాక్ చెయ్యి": "power lock", "నెట్ ఆన్ చెయ్యి": "switch_wireless wifi true", "ఈ పేజీ ప్రింట్ చెయ్యి": "press_keys ctrl+p",
    "అమ్మకి మెసేజ్ పంపాలి వాట్సాప్ ఓపెన్ చెయ్యి": "open_app whatsapp / open_website whatsapp", "రేపు నాకు ఎగ్జామ్ ఉంది అని గుర్తు పెట్టుకో": "remember exam / set_alarm exam / take_note exam", "ఇవాళ ఏం వారం": "system_info date", "సైలెంట్ లో పెట్టు": "set_mute true",
}
ENGLISH_THIRD = {
    "I need YouTube": "open_website youtube", "bring up my downloads": "open_folder downloads", "get rid of all these windows": "close_windows / window_action show_desktop", "let me see the desktop": "window_action show_desktop", "volume to seventy five percent please": "set_volume 75",
    "louder": "set_volume change", "too bright": "set_brightness -", "wifi off": "switch_wireless wifi false", "reopen the closed tab": "press_keys ctrl+shift+t", "look up virtual memory on Google": "web_search virtual memory",
    "open ChatGPT in Chrome please": "open_website chatgpt chrome", "open Gmail not in Edge but in Chrome": "open_website mail chrome", "search YouTube for binary trees": "web_search youtube binary trees", "open Word and type hello": "open_app word + type_text hello",
    "quit Spotify": "close_app spotify", "remind me tomorrow at nine to call the dentist": "set_alarm 9", "set the timer for 2 hours": "set_timer 7200", "what day is it": "system_info date", "print this page": "press_keys ctrl+p", "snap this window to the right": "arrange_window right",
    "open my pictures and make the window full screen": "open_folder pictures + window_action maximize / open_folder pictures + press_keys f11", "cancel the shutdown": "power cancel", "lower the brightness to twenty": "set_brightness 20", "play the next video": "media next / press_keys shift+n", "switch to Chrome": "window_action chrome",
}


def does(wanted: str, did: list) -> bool:
    if not wanted:
        return not did  # Only an answer.
    for way in wanted.split(" / "):
        steps = way.split(" + ")
        if len(steps) == len(did) and all(fits(step.split(), *one) for step, one in zip(steps, did)):
            return True
    return False


def fits(step: list[str], name: str, args: dict) -> bool:
    details = " ".join(f"{key}={value}" for key, value in args.items()).lower()
    for detail in step[1:]:
        if detail == "-":
            if not any(isinstance(value, int) and value < 0 for value in args.values()):
                return False
        elif detail.startswith("!") == (detail.lstrip("!") in details):
            return False
    return name == step[0]


def main() -> int:
    parts = [(name, part) for name, part in (("telugu", TELUGU), ("english", ENGLISH), ("telugu", TELUGU_MORE), ("english", ENGLISH_MORE), ("telugu", TELUGU_THIRD), ("english", ENGLISH_THIRD), ("more", TELUGU_MORE), ("more", ENGLISH_MORE), ("third", TELUGU_THIRD), ("third", ENGLISH_THIRD)) if (name in sys.argv[1:] if sys.argv[1:] else name not in ("more", "third"))]
    extras.facts = lambda: []
    ear, brain, did = indic.Telugu.__new__(indic.Telugu), Brain(Settings()), []
    if any(part in (TELUGU, TELUGU_MORE, TELUGU_THIRD) for _, part in parts):
        ear._to_english = indic.Translator("english")
    brain.load()
    jarvis = engine.Engine(Settings(voice_replies=False), lambda event, **data: None)
    jarvis.brain, jarvis.settled_look = brain, lambda: None
    jarvis._look = lambda: None
    brain.work = lambda *args, **more: did.append(("work", {})) or ""

    def run(name, args, ctx):
        did.append((name, args))
        return "OK: done"

    exists = lambda name, minimum=0.6: name if name.lower() in ("google chrome", "chrome", "microsoft edge", "edge", "whatsapp", "word", "notepad", "settings", "spotify") else None
    failed = 0
    with mock.patch.object(engine, "run_tool", run), mock.patch.object(engine, "find_app", exists), mock.patch.object(engine, "find_window", side_effect=actions.ActionError("no")), mock.patch.object(extras, "find_routine", lambda _: None):
        for language, sentences in parts:
            language = "telugu" if sentences in (TELUGU, TELUGU_MORE, TELUGU_THIRD) else "english"
            good, wrong, times = 0, [], []
            for said, wanted in sentences.items():
                did.clear()
                brain._plans, brain.history, jarvis._last, jarvis._web, began = [], [], None, None, time.monotonic()
                english = ear.meaning(said) if language == "telugu" else said
                jarvis._reply_to(jarvis._clean(english), said if language == "telugu" else "")
                times.append(time.monotonic() - began)
                good += (passed := does(wanted, did))
                if not passed:
                    wrong.append(f"{said}{f' = {english!r}' if english != said else ''}\n          did {[f'{name} {args}'[:110] for name, args in did]}, not {wanted}")
            print(f"{language}{', second set' if sentences in (TELUGU_MORE, ENGLISH_MORE) else ', third set' if sentences in (TELUGU_THIRD, ENGLISH_THIRD) else ''}: {good} of {len(sentences)} exactly right, {sorted(times)[len(times) // 2]:.2f} s for half of them", *wrong, sep="\n     ", flush=True)
            failed += good < 0.93 * len(sentences)
    brain.stop()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
