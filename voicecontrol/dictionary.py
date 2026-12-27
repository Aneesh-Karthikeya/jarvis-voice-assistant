"""A dictionary for commands written in Telugu letters: "వర్డ్ మూసేసి యూట్యూబ్ తెరువు" becomes "word close , youtube teruvu".

telugu.py knows what to do with those. A sentence only counts if every single word in it is known. Everything else is translated,
and the AI works it out.
"""
from __future__ import annotations

import difflib
import re

# How a word is written for the rules in telugu.py, and the ways it is written in Telugu. "," starts the next command.
_WORDS = {
    # Doing.
    "open": "ఓపెన్", "teruvu": "తెరువు తెరవు తెరు తెరవండి తెరువండి తెరుచు ఓపెన్చెయ్యి", "teruvu ,": "తెరిచి తెరచి", "close": "క్లోజ్ మూసెయ్యి మూసేయ్ మూసేయి మూసెయ్ మూయి మూయండి మూసేయండి మూసివేయి ముయ్యి మూసేసెయ్",
    "close ,": "మూసేసి మూసి మూసివేసి", "cheyyi": "చెయ్యి చేయి చెయి చెయ్ చేయ్ చేసెయ్ చేసేయ్ చేసెయ్యి చేసేయి చేయండి చెయ్యండి చేసేయండి చేసే చేసేయ చేసియ చెయ్యవా చేస్తావా చేయవా", "cheyyi ,": "చేసి చేసేసి",
    "penchu": "పెంచు పెంచండి పెంచవా పెంచెయ్యి పెంచేయ్ పేంచు పంచు", "penchu ,": "పెంచి పెంచేసి", "tagginchu": "తగ్గించు తగ్గించండి తగ్గించవా తగ్గించెయ్యి తగ్గించేయ్", "tagginchu ,": "తగ్గించి తగ్గించేసి",
    "aapu": "ఆపు ఆపండి ఆపెయ్యి ఆపేయ్ ఆపేయి ఆపెయ్ ఆపే ఆపవా ఆపేయండి ఆపివేయి నాపు నాపే నాపేయ్ నాపెయ్యి", "aapu ,": "ఆపేసి ఆపి", "pettu": "పెట్టు పెట్టండి పెట్టవా పెటు పెట్టెయ్యి", "teesuko": "తీసుకో తీసుకోండి తీయి తియ్యి తీయండి తీ",
    "vetuku": "వెతుకు వెతకండి వెతుకండి వెతికిపెట్టు వెదుకు", "chupinchu": "చూపించు చూపించండి చూపెట్టు చూపు చూపించవా", "vellu": "వెళ్ళు వెళ్లు వెళ్ళండి వెళ్లండి", "maarchu": "మార్చు మార్చండి", "teeseyyi": "తీసెయ్యి తీసేయ్ తీసేయి తీసెయ్",
    "on": "ఆన్", "off": "ఆఫ్ ఆఫ", "play": "ప్లే", "pause": "పాజ్ పాస్", "resume": "రెజ్యూమ్", "stop": "స్టాప్", "start": "స్టార్ట్", "mute": "మ్యూట్", "unmute": "అన్మ్యూట్", "lock": "లాక్", "restart": "రీస్టార్ట్ రిస్టార్ట్",
    "shutdown": "షట్డౌన్ షట్‌డౌన్", "sleep": "స్లీప్", "scroll": "స్క్రోల్", "minimize": "మినిమైజ్ మినిమైస్", "maximize": "మాక్సిమైజ్ మ్యాక్సిమైజ్", "search": "సెర్చ్ సెర్చి",
    "malli": "మళ్ళీ మళ్లీ మళ్లి మల్లి మళ్ళి", "inkosari": "ఇంకోసారి మరోసారి", "takkuva": "తక్కువ తక్కువగా", "ekkuva": "ఎక్కువ ఎక్కువగా", "rayi": "రాయి రాయండి రాయవా రాసిపెట్టు", "geeyi": "గీయి గీయండి గియ్యి గీసి",
    "teeseyyi": "తీసెయ్యి తీసేయి తీసెయ్ తీసేయ్ తీసేయండి తుడిచెయ్యి తుడిచేయి చెరిపెయ్యి చెరిపేయి",
    # Things.
    "drawing": "డ్రాయింగ్ డ్రాయింగ్స్", "anni": "అన్ని అన్నీ", "windows": "విండోలు విండోస్ కిటికీలు", "apps": "యాప్స్ యాప్లు యాప్‌లు", "tabs": "ట్యాబ్స్ టాబ్స్ ట్యాబులు",
    "volume": "వాల్యూమ్ వాల్యూం వాల్యుం", "sound": "సౌండ్", "shabdam": "శబ్దం శబ్దము", "brightness": "బ్రైట్నెస్ బ్రైట్‌నెస్", "veluturu": "వెలుతురు వెలుగు కాంతి", "pata": "పాట", "song": "సాంగ్", "songs": "సాంగ్స్ పాటలు", "music": "మ్యూజిక్ సంగీతం",
    "video": "వీడియో", "bluetooth": "బ్లూటూత్", "wifi": "వైఫై", "computer": "కంప్యూటర్", "laptop": "లాప్టాప్ ల్యాప్టాప్", "pc": "పీసీ", "system": "సిస్టమ్ సిస్టం", "screen": "స్క్రీన్ స్క్రీం తెర స్టీన్", "screenshot": "స్క్రీన్షాట్ స్క్రీన్‌షాట్",
    "window": "విండో", "kitiki": "కిటికీ", "tab": "టాబ్ ట్యాబ్", "page": "పేజీ పేజ్", "folder": "ఫోల్డర్", "app": "యాప్", "timer": "టైమర్ టైమార్", "battery": "బ్యాటరీ బాటరీ", "charging": "ఛార్జింగ్ చార్జింగ్", "time": "టైమ్ టైం", "samayam": "సమయం",
    "date": "డేట్", "tariku": "తేదీ తారీఖు తారీకు", "weather": "వెదర్", "vatavaranam": "వాతావరణం", "dark mode": "డార్క్మోడ్", "hand control": "హ్యాండ్కంట్రోల్ హాండ్కంట్రోల్", "finger control": "ఫింగర్కంట్రోల్", "vinadam": "వినడం",
    # Which, when and how much.
    "ee": "ఈ", "tarvati": "తర్వాతి తరువాతి", "next": "నెక్స్ట్ నెక్స్ట", "maro": "మరో వేరే ఇంకో", "previous": "ప్రీవియస్ మునుపటి వెనకటి", "mundu": "ముందు", "kotta": "కొత్త", "koncham": "కొంచెం కొంచం కాస్త", "inka": "ఇంకా ఇంక", "oka": "ఒక",
    "full": "ఫుల్ పూర్తిగా", "sagam": "సగం హాఫ్", "paiki": "పైకి", "kindaki": "కిందకి కిందికి కిందకు", "enta": "ఎంత", "enti": "ఏంటి ఏమిటి", "ela": "ఎలా", "undi": "ఉంది", "untundi": "ఉంటుంది", "ayindi": "అయింది అయ్యింది", "repu": "రేపు", "roju": "రోజు", "ee roju": "ఈరోజు ఇవాళ",
    "ippudu": "ఇప్పుడు", "nimishalaku": "నిమిషాలకు నిమిషాలకి నిమిషాల నిమిషాలు నిమిషానికి నిమిషం", "gantalaku": "గంటలకు గంటలకి గంటల గంటలు గంటకి గంటకు గంట", "secondlaku": "సెకన్లకు సెకన్ల సెకన్లు సెకండ్లకు", "30 nimishalaku": "అరగంటకి అరగంటకు అరగంట",
    "percent": "పర్సెంట్ శాతం", "chalu": "చాలు", "naku": "నాకు", "naa": "నా", "kavali": "కావాలి", "cheppu": "చెప్పు చెప్పండి", ",": "మరియు తర్వాత తరువాత",
    "ni": "ని నీ ను నీని", "ki": "కి కు", "lo": "లో", "ni lock": "నిలాక్ నిల్లాక్", "": "ప్లీజ్ దయచేసి జార్విస్ బాస్ అలాగే",
    # Apps and places. They get their English names.
    "youtube": "యూట్యూబ్ యూట్యూబు", "chrome": "క్రోమ్ క్రోం", "edge": "ఎడ్జ్ ఎడ్జి", "word": "వర్డ్ వార్డ్ బార్డ్ వడ్డం", "excel": "ఎక్సెల్ ఎక్సల్", "powerpoint": "పవర్పాయింట్", "spotify": "స్పాటిఫై స్పోటిఫై", "whatsapp": "వాట్సాప్ వాట్సప్ వాట్సాప్",
    "instagram": "ఇన్స్టాగ్రామ్ ఇన్‌స్టాగ్రామ్", "notepad": "నోట్ప్యాడ్ నోట్‌ప్యాడ్", "gmail": "జీమెయిల్ జిమెయిల్", "google": "గూగుల్", "facebook": "ఫేస్బుక్ ఫేస్‌బుక్", "netflix": "నెట్ఫ్లిక్స్", "telegram": "టెలిగ్రామ్", "calculator": "కాలిక్యులేటర్ క్యాలిక్యులేటర్",
    "settings": "సెట్టింగ్స్", "paint": "పెయింట్", "camera": "కెమెరా", "file explorer": "ఫైల్ఎక్స్ప్లోరర్", "discord": "డిస్కార్డ్", "claude": "క్లాడ్", "teams": "టీమ్స్", "outlook": "అవుట్లుక్ ఔట్లుక్", "zoom": "జూమ్",
    "downloads": "డౌన్లోడ్స్ డౌన్‌లోడ్స్ డౌన్లోడ్", "documents": "డాక్యుమెంట్స్ డాక్యుమెంట్", "pictures": "పిక్చర్స్ ఫోటోలు", "desktop": "డెస్క్టాప్ డెస్క్‌టాప్", "videos": "వీడియోస్ వీడియోలు"}
_NUMBERS = {1: "ఒకటి", 2: "రెండు", 3: "మూడు", 4: "నాలుగు", 5: "ఐదు అయిదు", 6: "ఆరు", 7: "ఏడు", 8: "ఎనిమిది", 9: "తొమ్మిది", 10: "పది", 11: "పదకొండు", 12: "పన్నెండు", 15: "పదిహేను", 20: "ఇరవై", 25: "పాతిక", 30: "ముప్పై",
            40: "నలభై", 45: "నలభైఐదు", 50: "యాభై", 60: "అరవై", 70: "డెబ్బై", 80: "ఎనభై", 90: "తొంభై", 100: "వంద నూరు"}
_ENDINGS = {"ల్లో": "lo", "లో": "lo", "ని": "ni", "ను": "ni", "కి": "ki", "కు": "ki"}

_SAME = str.maketrans({"ా": None, "ీ": "ి", "ూ": "ు", "ే": "ె", "ో": "ొ", "ఆ": "అ", "ఈ": "ఇ", "ఊ": "ఉ", "ఏ": "ఎ", "ఓ": "ఒ", "ఖ": "క", "ఘ": "గ", "ఛ": "చ", "ఝ": "జ", "ఠ": "ట", "ఢ": "డ", "థ": "త", "ధ": "ద", "ఫ": "ప", "భ": "బ",
                       "శ": "స", "ష": "స", "ణ": "న", "ం": "న", "మ": "న", "ళ": "ల", "ఱ": "ర", "\u200c": None, "\u200d": None})


def plain(word: str) -> str:
    """Spellings that differ only a little become the same: వాల్యూమ్, వాల్యూం and వాల్యూము."""
    word = re.sub("్య(?!్|ి)", "", word)  # బ్యాటరీ and బాటరీ
    word = word.translate(_SAME).replace("్", "")
    word = re.sub(r"(.)\1+", r"\1", word)
    return word[:-1] if len(word) > 3 and word[-1] in "ుి" else word


_KNOWN = {}
_LITERAL = {}  # Small words, and pairs such as ఆన్ and ఆఫ్, have to be written exactly like this.
for _roman, _ways in [*_WORDS.items(), *((str(number), ways) for number, ways in _NUMBERS.items())]:
    for _way in _ways.split():
        _LITERAL[_way] = _roman
        _KNOWN.setdefault(plain(_way), _roman)


def _one(word: str) -> str | None:
    """A word as the rules write it. None if it isn't known."""
    if word in _LITERAL:
        return _LITERAL[word]
    form = plain(word)
    if len(form) >= 3 and form in _KNOWN:
        return _KNOWN[form]
    for ending, roman in _ENDINGS.items():
        stem = word[:-len(ending)]
        if word.endswith(ending) and len(plain(stem)) >= 2 and (known := _LITERAL.get(stem) or _KNOWN.get(plain(stem))):
            return f"{known} {roman}"
    if len(form) >= 5:
        near = difflib.get_close_matches(form, _KNOWN, 2, 0.8)
        if near and len({_KNOWN[one] for one in near}) == 1:
            return _KNOWN[near[0]]
    return None


def _split(word: str) -> str | None:
    """Two words written as one, such as వెలుగుపెంచు."""
    for cut in range(3, len(word) - 2):
        first, second = _LITERAL.get(word[:cut]), _LITERAL.get(word[cut:])
        if first and second:
            return f"{first} {second}"
    return None


# Said quickly, short English words run together, and are then written like this. None of it means anything else.
_RUN_TOGETHER = [(re.compile(pattern), words) for pattern, words in (
    (r"^(?:నీ?|మీ) ?[ఊఓయ]\S{0,3} (?=చె|చే)", "మ్యూట్ "), (r"^మీ[యవ]\S? (?=చె|చే)", "మ్యూట్ "), (r"వై ?[ఫప]ై (?:ఆఫర్|రాఫ్?|రాప్?)(?= )", "వైఫై ఆఫ్"), (r"సా(?:ంగ్|న్) పా(?:ర్|త్|చ్)(?= )", "సాంగ్ పాజ్"),
    (r"క్రోము[కఖ]ు?లోజు?", "క్రోమ్ క్లోజ్"), (r"ఎడ్జి\S{0,3}కులో (?=చె|చే)", "ఎడ్జ్ క్లోజ్ "))]


def look_up(text: str) -> str | None:
    """The whole sentence as the rules in telugu.py know it, or None if a single word isn't known."""
    for pattern, words in _RUN_TOGETHER:
        text = pattern.sub(words, text)
    words, found, at = re.sub(r"[^\w\s\u0c00-\u0c7f\u200c]", " ", text).split(), [], 0
    while at < len(words):
        pair = words[at] + words[at + 1] if at + 1 < len(words) else ""
        # "నోట్ ప్యాడు" is one word in two parts. As a pair it has to be a name, not two words that make sense alone.
        joined = pair and not (words[at] in _LITERAL and words[at + 1] in _LITERAL) and len(plain(pair)) >= 4 and (_LITERAL.get(pair) or _KNOWN.get(plain(pair)))
        joined = joined or pair and _one(words[at]) is None and _one(pair) or None
        known = joined or _one(words[at]) or _split(words[at])
        if known is None:
            return None
        found += known.split()
        at += 2 if joined else 1
    numbers = []
    for word in found:  # "twenty five"
        if word.isdigit() and numbers and numbers[-1].isdigit() and int(numbers[-1]) in range(20, 91, 10) and int(word) < 10:
            numbers[-1] = str(int(numbers[-1]) + int(word))
        else:
            numbers.append(word)
    return " ".join(numbers).strip(" ,")
