"""Does he understand what is meant by Telugu sentences for everything he can do? They come as text, so this is not about hearing.

Run: .\\.venv\\Scripts\\python.exe tests\\check_telugu_sense.py
"""
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
sys.stdout.reconfigure(encoding="utf-8")
from voicecontrol import engine, extras, indic, phrases, telugu
from voicecontrol.brain import Brain
from voicecontrol.settings import Settings

# What is said, and the action, or several that are right. "again", "how", "where", "stop" and "job" are things he does without an action of their own.
SENTENCES = {
    "మళ్ళీ చెయ్యి": "again", "ఇంకొంచెం": "again", "ఇంకా కొంచెం పెంచు": "again set_volume", "కొంచెం తగ్గించు": "again set_volume", "ఆపు": "stop",
    "వాల్‌పేపర్ ఎలా మార్చాలి": "how", "బ్లూటూత్ ఎలా ఆన్ చేయాలో చూపించు": "how", "ప్రింటర్ ఎలా కనెక్ట్ చేయాలి": "how", "సేవ్ బటన్ ఎక్కడ ఉంది": "where",
    "ధర చుట్టూ సర్కిల్ గీయి": "mark_screen", "సేవ్ బటన్ కి బాణం గుర్తు వెయ్యి": "mark_screen", "ఆ పేరు హైలైట్ చెయ్యి": "mark_screen", "డ్రాయింగ్ తీసెయ్యి": "change_drawing", "నన్ను గీయనివ్వు": "draw_by_hand",
    "నీటి చక్రం డయాగ్రామ్ గీయి": "draw_diagram", "డౌన్‌లోడ్ అయిపోయాక చెప్పు": "watch_for", "ఇన్‌స్టాలేషన్ పూర్తయితే నాకు చెప్పు": "watch_for", "ఎలక్ట్రిక్ కార్ల గురించి రీసెర్చ్ చేసి సారాంశం రాయి": "research",
    "వాతావరణ మార్పుల గురించి ఒక వ్యాసం రాయి": "write_document", "ప్రిన్సిపాల్ కి లీవ్ లెటర్ రాయి": "write_document", "సోమవారం పది గంటలకి డెంటిస్ట్ అపాయింట్‌మెంట్ క్యాలెండర్ లో పెట్టు": "add_event",
    "ఇప్పుడు నువ్వు ఏం చేశావు": "what_i_did", "ఇప్పటి నుంచి చిన్నగా సమాధానం చెప్పు": "standing_wish", "ఏ ప్రోగ్రామ్ ఎక్కువ మెమరీ వాడుతోంది": "system_info", "నా డౌన్‌లోడ్స్ ఫోల్డర్ ఎంత పెద్దది": "folder_info",
    "క్రోమ్ ఎడమ వైపు పెట్టు": "arrange_window", "అన్ని విండోలు మూసెయ్యి": "close_windows", "ఉదయం ఏడు గంటలకి నన్ను లేపు": "set_alarm", "అరగంట తర్వాత కంప్యూటర్ షట్‌డౌన్ చెయ్యి": "power", "రిపోర్ట్ అనే ఫైల్ వెతుకు": "find_files",
    "హెడ్‌ఫోన్స్ లో సౌండ్ పెట్టు": "sound_output", "మైక్ మ్యూట్ చెయ్యి": "microphone", "ఇన్‌కాగ్నిటో విండో తెరువు": "private_window", "స్క్రీన్ చాలా చీకటిగా ఉంది": "set_brightness", "నాకు ఏమీ వినిపించడం లేదు": "set_volume",
    "అమ్మకి ఫోన్ చేయాలని పది నిమిషాల్లో గుర్తు చెయ్యి": "set_timer set_alarm", "హైదరాబాద్ లో రేపు వర్షం పడుతుందా": "weather", "కొత్త ఫోల్డర్ చెయ్యి పేరు కాలేజ్": "create_folder", "యూట్యూబ్ లో తెలుగు పాటలు పెట్టు": "web_search",
    "ఈ పేజీ కిందకి జరుపు": "scroll", "క్రోమ్ తెరిచి వాల్యూమ్ ముప్పై పెట్టు": "open_app", "బ్యాటరీ ఎంత ఉంది": "system_info", "భారతదేశ రాజధాని ఏది": "say", "ఒక జోక్ చెప్పు": "say", "మరోసారి చెయ్యి": "again", "అన్ని యాప్స్ క్లోజ్ చెయ్యి": "close_windows", "గూగుల్ లో క్రికెట్ స్కోర్ వెతుకు": "web_search", "నా ఫోటోలు ఉన్న ఫోల్డర్ తెరువు": "open_folder", "ఈ విండో కుడి వైపు పెట్టు": "arrange_window",
    "వైఫై ఆఫ్ చేసి బ్లూటూత్ ఆన్ చెయ్యి": "switch_wireless", "స్క్రీన్‌షాట్ తీసి పిక్చర్స్ ఫోల్డర్ తెరువు": "take_screenshot", "రేపు సాయంత్రం ఐదు గంటలకి మీటింగ్ గుర్తు చెయ్యి": "set_alarm add_event", "ఈ ఎర్రర్ ఏంటి": "look think say", "నెక్స్ట్ పాట పెట్టు": "media", "చివరిగా డిలీట్ చేసిన ఫైల్ తిరిగి తీసుకురా": "restore_deleted",
}


def main() -> int:
    extras.facts = lambda: []
    ear = indic.Telugu.__new__(indic.Telugu)
    ear._to_english = indic.Translator("english")
    brain, good, times, wrong = Brain(Settings()), 0, [], []
    brain.load()
    for said, wanted in SENTENCES.items():
        began, brain._plans = time.monotonic(), []
        known = telugu.by_heart(said)
        english = known or indic.keep_verb(said, indic.keep_city(said, ear._to_english.translate(said)))
        request = phrases.clean(english)
        steps = phrases.parse_steps(request)
        if phrases.is_stop(request) or phrases.is_goodbye(request):
            got = "stop"
        elif steps:
            got = " ".join(name for name, _ in steps)
        elif phrases.asks_again(request):
            got = "again"
        elif wish := phrases.asks_to_show(request):
            got = wish[0]
        else:
            thought = brain._first_thought(engine.Engine._for_ai(request, said), lambda: None)
            got = " ".join(name for name, _ in thought["value"]) if thought["do"] == "steps" else thought["do"]
        times.append(time.monotonic() - began)
        passed = any(part in wanted.split() for part in got.split())
        good += passed
        if not passed:
            wrong.append(f"{said} -> {english!r}{' (by heart)' if known else ''} -> {got}, not {wanted}")
    print(f"understood {good} of {len(SENTENCES)}, {sorted(times)[len(times) // 2]:.2f} s for half of them", *wrong, sep="\n     ")
    brain.stop()
    return 0 if good >= 0.9 * len(SENTENCES) else 1


if __name__ == "__main__":
    sys.exit(main())
