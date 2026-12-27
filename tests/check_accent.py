"""English commands with an Indian accent: spoken by the two Telugu voices, from the English words written in Telugu letters. Nothing is played or carried out.

Run: .\\.venv\\Scripts\\python.exe tests\\check_accent.py            (or add 1 or 2 for one half)
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
part = sys.argv[1] if len(sys.argv) > 1 else ""
sys.argv = [str(HERE / "check_telugu.py"), "nothing"]
source = (HERE / "check_telugu.py").read_text(encoding="utf-8").split("\npassed = ")[0]
exec(compile(source.replace("Path(__file__)", f"Path(r'{HERE / 'check_telugu.py'}')"), "check_telugu.py", "exec"))

SAID = {"ఓపెన్ క్రోమ్": "open_app chrome", "ఓపెన్ యూట్యూబ్": "open_website youtube", "వాల్యూమ్ ఫిఫ్టీ": "set_volume 50", "క్లోజ్ దిస్ విండో": "close_app", "టేక్ ఎ స్క్రీన్‌షాట్": "take_screenshot", "స్క్రోల్ డౌన్": "scroll down",
        "గో బ్యాక్": "press_keys alt+left", "మినిమైజ్ దిస్ విండో": "window_action minimize", "సెర్చ్ ఫర్ క్రికెట్ స్కోర్స్": "web_search cricket", "ఓపెన్ మై డౌన్‌లోడ్స్ ఫోల్డర్": "open_folder downloads", "టర్న్ ఆన్ బ్లూటూత్": "switch_wireless bluetooth true",
        "టర్న్ ఆఫ్ వైఫై": "switch_wireless wifi false", "ఇంక్రీజ్ ద వాల్యూమ్": "set_volume up", "డిక్రీజ్ ద బ్రైట్‌నెస్": "set_brightness down", "పాజ్ ద మ్యూజిక్": "media play_pause", "నెక్స్ట్ సాంగ్": "media next", "ఓపెన్ వాట్సాప్": "open_app whatsapp",
        "క్లోజ్ క్రోమ్": "close_app chrome", "ఓపెన్ నోట్‌ప్యాడ్": "open_app notepad", "లాక్ మై కంప్యూటర్": "power lock", "టర్న్ ఆన్ డార్క్ మోడ్": "dark_mode true", "సెట్ ఎ టైమర్ ఫర్ ఫైవ్ మినిట్స్": "set_timer 300", "వాట్ టైమ్ ఈజ్ ఇట్": "system_info time",
        "ఓపెన్ గూగుల్ క్లాస్‌రూమ్": "open_website classroom", "మ్యూట్": "set_mute true", "ఫుల్ వాల్యూమ్": "set_volume 100", "ఓపెన్ సెట్టింగ్స్": "open_settings", "ఓపెన్ ఎడ్జ్ అండ్ ఓపెన్ యూట్యూబ్": "open_website youtube", "క్లోజ్ ద ట్యాబ్": "press_keys ctrl+w",
        "ఓపెన్ స్పాటిఫై": "open_app spotify", "ప్లే నాటు నాటు": "web_search youtube", "రీఫ్రెష్ దిస్ పేజ్": "press_keys", "ఓపెన్ ఇన్‌స్టాగ్రామ్": "open_website instagram", "బ్యాటరీ లెవెల్": "system_info battery", "వాల్యూమ్ అప్": "set_volume up", "స్టాప్ లిజనింగ్": ""}
items = list(SAID.items())
chosen = dict(items[int(part) - 1::2]) if part else SAID
sys.exit(0 if count("English with an Indian accent", {said: want for said, want in chosen.items() if want}, load_brain(), need=0.85) else 1)
