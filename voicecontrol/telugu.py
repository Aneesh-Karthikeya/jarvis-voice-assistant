"""Commands in Telugu, mostly mixed with English as people speak it: "YouTube open cheyyi", "volume penchu".

The speech model writes them in English letters when it is told to expect them. Here they become the English commands that
phrases.py knows, and Jarvis's answers become Telugu. Everything is exact rules, so nothing is guessed.
"""
from __future__ import annotations

import difflib
import re

from . import dictionary

# For the speech model: how such commands are written.
EXPECT = ("YouTube open cheyyi, Edge close cheyyi, Chrome teruvu, volume penchu, volume koncham tagginchu, volume yabhai cheyyi, brightness penchu, Bluetooth on cheyyi, WiFi off cheyyi, "
          "screenshot teesuko, song pause cheyyi, next song play cheyyi, tarvati pata, mute cheyyi, computer lock cheyyi, aidu nimishalaku timer pettu, ee window close cheyyi, "
          "YouTube lo Telugu songs play cheyyi, samayam entha, battery entha undi, repu weather ela untundi, vinadam aapu")

_NUMBERS = {"okati": 1, "oka": 1, "rendu": 2, "moodu": 3, "mudu": 3, "nalugu": 4, "naalugu": 4, "aidu": 5, "aaidu": 5, "ayidu": 5, "aaru": 6, "aru": 6, "yedu": 7, "edu": 7, "enimidi": 8,
            "tommidi": 9, "padi": 10, "padhi": 10, "padihenu": 15, "padihedu": 17, "iravai": 20, "iruvai": 20, "muppai": 30, "muppay": 30, "nalabhai": 40, "nalabai": 40, "nalubhai": 40,
            "yabhai": 50, "yaabhai": 50, "yabai": 50, "yaabai": 50, "aravai": 60, "aruvai": 60, "debbai": 70, "dabbai": 70, "enabhai": 80, "enabai": 80, "yenabhai": 80, "tombhai": 90, "tombai": 90,
            "vanda": 100, "nooru": 100, "vandha": 100}
_DO = r"(?:ch[aeiy]+(?:y+[ei]*|si|sey+|yandi|yi|i)?(?:ndi)?|cey+i|che|chey|chai|chain|j|jay|cheppu)"  # "cheyyi", "chey", "cheyandi", as they get written down.
_MORE = r"(?:pe[nm]+ch[uai]*(?:ndi|yi)?|pench(?:u|ey|andi)?|pinchu|pincho|ekkuva|ekuva|paiki|up)"
_LESS = r"(?:th?a[gk]+[h]?[iy]?n+ch[iu]*(?:ndi)?|th?aggin?chu|takkuva|thakkuva|down)"
_OPEN = r"(?:open|teruvu|theruvu|teru|theru|terù|teravandi|terandi)"
_CLOSE = r"(?:close|cloge|moose+y*i*|muse+y*i*|moosey+|mooyi|muyyi|band)"
_STOP = r"(?:pause|aapu|apu|aapandi|aapey+|stop|abu)"
_SOUND = r"(?:volume|sound|sh?abda?u?m|sh?abdhamu?|chabdom)"
_LIGHT = r"(?:brightness|veluthuru|veluturu|velu?tur[ui]|velthuru|kanthi|light)"
_SONG = r"(?:song|songs|paata|pata|paatalu|patalu|music|video)"
_THIS = r"(?:ee|e|ii|i|aa|a|idi|this|adi)"
_WORD = {"telego": "telugu", "telegu": "telugu", "sans": "songs", "sanse": "songs", "paatalu": "songs", "patalu": "songs", "paata": "song", "pata": "song", "loo": "lo", "low": "lo"}


def _number(word: str) -> str | None:
    return word if word.isdigit() else str(_NUMBERS[word]) if word in _NUMBERS else _SOUNDS_LIKE.get(_sound(word))


def _name(words: str) -> str:
    """The app or thing that is meant, without the small Telugu words around it."""
    if re.search(r"\b(?:lo|loo|low|loni)\b", words):  # "Chrome lo kotta tab": something in an app, not the app itself.
        return ""
    return re.sub(r"\s+", " ", re.sub(rf"\b(?:ni|nu|ne|ki|ku|koncham|app|naku|naaku|naa|na|kavali|kaavaali|{_THIS})\b", " ", words)).strip()


_LEVEL = r"(\w+)(?: (?:percent|shatam|shaatam|ki|ku))*"
_RULES = [
    # Sound and light.
    (rf"{_SOUND}(?: ni| nu)?(?: koncham| inka| konchem)* {_MORE}(?: {_DO})?|(?:koncham |inka )?{_SOUND}(?: koncham)? {_MORE}(?: {_DO})?", lambda m: "volume up"),
    (rf"{_SOUND}(?: ni| nu)?(?: koncham| inka| konchem)* {_LESS}(?: {_DO})?", lambda m: "volume down"),
    (rf"{_LIGHT}(?: ni| nu)?(?: koncham| inka| konchem)* {_MORE}(?: {_DO})?", lambda m: "brightness up"),
    (rf"{_LIGHT}(?: ni| nu)?(?: koncham| inka| konchem)* {_LESS}(?: {_DO})?", lambda m: "brightness down"),
    (rf"{_SOUND} {_LEVEL} (?:{_DO}|pettu|pettandi)", lambda m: _number(m[1]) and f"volume {_number(m[1])}"),
    (rf"{_LIGHT} {_LEVEL} (?:{_DO}|pettu|pettandi)", lambda m: _number(m[1]) and f"brightness {_number(m[1])}"),
    (rf"(?:sound )?(unmute|mute) {_DO}", lambda m: m[1]),
    (rf"(?:{_SOUND}|(?P<light>{_LIGHT}))(?: ni| nu)? (?:(?P<half>sagam)|full|motham|mottham)(?: ki| ku)?(?: (?P<less>{_LESS})| {_MORE}| {_DO}| pettu)*",
     lambda m: f"{'brightness' if m['light'] else 'volume'} {'half' if m['half'] else 'minimum' if m['less'] else 'maximum'}"),
    (rf"(?:{_SOUND})(?: ni| nu)? (?:off {_DO}|teeseyyi|{_STOP})", lambda m: "mute"),
    # Music.
    (rf"{_SONG} {_STOP}(?: {_DO})?", lambda m: "pause"),
    (rf"(?:next|tarvath?[ai]|th?arvath?[ai]|taruvath?[ai]|maro|inko) {_SONG}(?: (?:play|pettu|{_DO}))*", lambda m: "next song"),
    (rf"(?:previous|mundu|munupati|venakati) {_SONG}(?: (?:play|pettu|{_DO}))*", lambda m: "previous song"),
    (rf"{_SONG} (?:play|resume|continue)(?: {_DO})?", lambda m: "play"),
    (rf"(?:ee )?{_SONG}(?: ni| nu)? maarchu", lambda m: "next song"),
    (rf"youtube (?:lo|loo|la|low|law|willow|willo) (.+?) (?:play|pettu|search|veth?[iu]ku)(?: {_DO}| pettu)*", lambda m: f"play {m[1]} on youtube"),
    (rf"google (?:lo|loo|la|low|law|willow|willo) (.+?) (?:search|veth?[iu]ku)(?: {_DO})?", lambda m: f"search for {m[1]}"),
    (rf"(.+?) (?:search {_DO}|veth?[iu]ku|kosam search {_DO})", lambda m: f"search for {m[1]}"),
    (rf"(?:oka )?(?:k[ou]t+h?a|c[ou]t+a|new) tab (?:{_OPEN}|{_DO}|pettu)(?: {_DO})?", lambda m: "open a new tab"),
    # Switches.
    (rf"(?:dark mode|dark mood) (on|off) {_DO}", lambda m: f"turn {m[1]} dark mode"),
    (rf"(bluetooth|wi-?fi)(?: ni| nu| ne)? (?:(on|off) {_DO}|{_STOP}(?: {_DO})?)", lambda m: f"turn {m[2] or 'off'} {m[1]}"),
    (rf"(?:hand|finger) control (on|off|start|stop) {_DO}", lambda m: f"{'stop' if m[1] in ('off', 'stop') else 'start'} hand control"),
    # The PC.
    (rf"(?:oka )?screen ?(?:shot|short|chat)(?: ni| nu)? (?:th?[ei]+su?ko+(?:ndi)?|teesko|tiyi|teeyi|teey|take|{_DO})", lambda m: "take a screenshot"),
    (rf"(?:computer|pc|laptop|system|screen)(?: ni| nu| ne)? lock(?: {_DO})?|lock {_DO}", lambda m: "lock the computer"),
    (rf"(?:computer|pc|laptop|system)(?: ni| nu| ne)? (?:shut ?down|off|aapu|aapey+)(?: {_DO})?|shut ?down {_DO}", lambda m: "shut down the computer"),
    (rf"(?:computer|pc|laptop|system)(?: ni| nu| ne)? restart(?: {_DO})?|restart {_DO}", lambda m: "restart the computer"),
    (rf"(?:computer|pc|laptop|system)(?: ni| nu| ne)? sleep(?: lo)?(?: {_DO}| pettu)", lambda m: "put the computer to sleep"),
    (r"(?:ippudu )?(?:time|samayam|samay[oa]ng?|tame)[ ,]*(?:y?enth?a|enta)(?: (?:ayindi|ayyindi|aindi))?", lambda m: "what time is it"),
    (r"(?:ee ?roju|ivala|today) (?:date|thed[iy]|tariku)[ ,]*(?:enti|y?enth?a|emiti)", lambda m: "what is the date"),
    (r"battery[ ,]*(?:y?enth?a|enta)(?: (?:undi|vundi))?", lambda m: "battery"),
    (r"(?:ee ?roju |ivala )?(?:weather|vatavaranam)[ ,]*(?:ela|yela|enti)(?: (?:undi|vundi))?", lambda m: "what is the weather"),
    (r"(\w+) (minutes?|nim\w+|niv\w+|gant\w+|hours?|seconds?|kshan\w+)(?: \w+){0,2} (?:timer|time \w+|th?a[iy]\w*m\w*) (?:pet+\w*|set|on)(?: \w+)?",
     lambda m: _number(m[1]) and f"set a timer for {_number(m[1])} {'hour' if m[2][0] in 'gh' else 'second' if m[2][0] in 'sk' else 'minute'}s"),
    (rf"scroll (?:(up|down)(?: {_DO})?|(paiki|kindaki|kinda)(?: {_DO})?)|(paiki|kindaki) scroll(?: {_DO})?", lambda m: f"scroll {'up' if 'up' in m[0] or 'paiki' in m[0] else 'down'}"),
    # Windows and apps. These come last, because anything can be a name.
    (rf"(?:{_THIS} )?(window|tab|app|page|kitiki|kittiki|kiti ki)(?: ni| nu)? (?:{_CLOSE}(?: {_DO}| hai| ee)?)", lambda m: "close this tab" if m[1] == "tab" else "close this window"),
    (rf"(?:{_THIS} )?(?:window|app)(?: ni| nu)? (minimi[sz]e|maximi[sz]e) {_DO}", lambda m: f"{m[1]} this window"),
    (rf"(.+?) (minimi[sz]e|maximi[sz]e) {_DO}", lambda m: f"{m[2]} {_name(m[1])}"),
    (rf"(.+?) (?:{_OPEN}(?: {_DO})?|start {_DO})", lambda m: f"open {_name(m[1])}"),
    (rf"(.+?) {_CLOSE}(?: {_DO})?", lambda m: f"close {_name(m[1])}"),
    (r"(.+?) (?:chupinchu|chupettu)", lambda m: f"show me {_name(m[1])}"),
    (r"(.+?) (?:ki|ku) vellu", lambda m: f"go to {_name(m[1])}"),
    (r"((?:\w+ ){1,3})open(?: \w{1,5}){1,2}", lambda m: f"open {_name(m[1])}"),  # The end is often misheard, but the app has to exist.
    (r"((?:\w+ ){1,3})close(?: \w{1,5}){1,2}", lambda m: f"close {_name(m[1])}"),
    # Enough.
    (rf"(?:vinadam|vinatam|listening) {_STOP}(?: {_DO})?|vinaku|vinakandi|(?:inka )?(?:chalu|chaalu)|aapu|aapey+i?", lambda m: "stop listening"),
]
_RULES = [(re.compile(pattern), build) for pattern, build in _RULES]
_AND = re.compile(r"\s*(?:,| mariyu | tarvata | taruvatha | and |[.;])\s*")


# Whole commands, compared by how they sound, because the speech model spells Telugu differently every time.
_WHOLE = {
    "volume up": "volume penchu|volume ni penchu|volume koncham penchu|shabdam penchu|sound penchu|sound ekkuva cheyyi", "volume down": "volume tagginchu|volume ni tagginchu|volume koncham tagginchu|shabdam tagginchu|sound tagginchu",
    "brightness up": "brightness penchu|veluturu penchu|kanti penchu", "brightness down": "brightness tagginchu|veluturu tagginchu|kanti tagginchu",
    "pause": "song pause cheyyi|pata aapu|song aapu|music aapu|video aapu|video pause cheyyi", "play": "song play cheyyi|music play cheyyi|video play cheyyi",
    "next song": "next song play cheyyi|next song pettu|tarvati pata|tarvata pata|tarvati pata play cheyyi", "previous song": "mundu pata|mundu song play cheyyi|previous song pettu",
    "what time is it": "time enta|time enta ayindi|samayam enta|samayam enta ayindi|ippudu time enta", "what is the date": "ee roju date enti|ee roju tariku enti",
    "battery": "battery enta|battery enta undi|charging enta undi", "what is the weather": "weather ela undi|ee roju weather ela undi", "what is the weather tomorrow": "repu weather ela untundi|repu weather ela undi",
    "take a screenshot": "screenshot teesuko|screenshot teyyi|screenshot tiyyi|screenshot teesukondi", "close this window": "ee window close cheyyi|window close cheyyi|ee kitiki mooseyyi|ee window mooseyyi|kitiki mooseyyi",
    "close this tab": "ee tab close cheyyi|tab mooseyyi", "lock the computer": "computer lock cheyyi|laptop lock cheyyi|pc lock cheyyi|system lock cheyyi|screen lock cheyyi",
    "shut down the computer": "computer off cheyyi|computer ni off cheyyi|laptop off cheyyi|system off cheyyi|computer shutdown cheyyi", "restart the computer": "computer restart cheyyi|laptop restart cheyyi", "mute": "mute cheyyi|sound mute cheyyi|sound aapu",
    "unmute": "unmute cheyyi", "turn on dark mode": "dark mode on cheyyi", "turn off dark mode": "dark mode off cheyyi", "turn on bluetooth": "bluetooth on cheyyi", "turn off bluetooth": "bluetooth off cheyyi",
    "turn on wifi": "wifi on cheyyi", "turn off wifi": "wifi off cheyyi", "scroll up": "scroll up cheyyi|paiki scroll cheyyi", "scroll down": "scroll down cheyyi|kindaki scroll cheyyi",
    "open youtube": "youtube open cheyyi|youtube teruvu", "open chrome": "chrome open cheyyi|chrome teruvu", "open my downloads folder": "downloads folder open cheyyi|downloads open cheyyi",
    "start hand control": "hand control on cheyyi|hand control start cheyyi", "stop hand control": "hand control off cheyyi|hand control aapu", "stop listening": "vinadam aapu|vinaku|listening aapu|inka chalu",
}
_ALIKE = str.maketrans({"b": "p", "d": "t", "g": "k", "c": "k", "q": "k", "w": "v", "z": "s", "j": "s", "e": "i", "y": "i", "o": "u", "f": "p"})


def _sound(words: str) -> str:
    """Letters that sound alike in Telugu become the same, and spaces and doubles go: 'Velo turu' and 'veluturu' are equal."""
    words = re.sub(r"[^a-z0-9]", "", words.lower().replace("\u00f9", "u").replace("ch", "s").replace("sh", "s").replace("th", "t").replace("dh", "t").replace("ph", "p").replace("ck", "k").replace("x", "ks"))
    return re.sub(r"(.)\1+", r"\1", words.translate(_ALIKE))


_SOUNDS_LIKE = {_sound(word): str(number) for word, number in _NUMBERS.items()}
_BY_SOUND = [(_sound(way), english) for english, ways in _WHOLE.items() for way in ways.split("|")]


_NEVER_BY_SOUND = ("shut down the computer", "restart the computer")  # Their sound only keeps them from being taken for something else, such as "lock".


_EXACTLY = dict(_BY_SOUND)


def _by_sound(words: str) -> str | None:
    """The command that sounds most like this, if it is close and no other command is nearly as close."""
    heard = _sound(words)
    if len(heard) < 5:
        return None
    best = {}
    for way, english in _BY_SOUND:
        if abs(len(way) - len(heard)) <= 4:
            best[english] = max(best.get(english, 0.0), difflib.SequenceMatcher(None, heard, way).ratio())
    ranked = sorted(best.items(), key=lambda item: -item[1])[:2]
    if not ranked or ranked[0][1] < 0.8 or len(ranked) == 2 and ranked[0][1] - ranked[1][1] < 0.04:
        return None
    return None if ranked[0][0] in _NEVER_BY_SOUND else ranked[0][0]


# For the last try: which of these does the sound fit best? Ordinary talk fits the first one best, so that one means nothing.
NOTHING = "vinadam aapu"
CHOICES = [(NOTHING, "")] + [(way, english) for english, ways in _WHOLE.items() if english not in ("stop listening", "play", *_NEVER_BY_SOUND) for way in ways.split("|")[:2]]
CHOICES += [(f"{name} {verb} cheyyi", f"{verb} {name}") for verb, names in (("open", "Spotify|WhatsApp|Edge|Word|Excel|Instagram|Gmail|Notepad"), ("close", "Chrome|Edge|Spotify|WhatsApp|Word|Notepad")) for name in names.split("|")]
CHOICES += [(f"volume {word} cheyyi", f"volume {number}") for word, number in (("iravai", 20), ("muppai", 30), ("nalabhai", 40), ("yabhai", 50), ("aravai", 60), ("enabhai", 80), ("vanda", 100))]
CHOICES += [(f"{word} nimishalaku timer pettu", f"set a timer for {number} minutes") for word, number in (("rendu", 2), ("aidu", 5), ("padi", 10), ("padihenu", 15), ("iravai", 20))]


def to_english(text: str) -> str | None:
    """'volume koncham penchu' -> 'volume up'. None if it isn't a Telugu command that is known for sure."""
    words = re.sub(r"[^\w\s,.;'-]", " ", text.lower())
    words = re.sub(r"\b(?:please|dayachesi|anna|bro|boss|ra|roi|kada|andi)\b", " ", words)
    words = re.sub(r"\b(\w+n?ch)andi\b", r"\1u", words)  # The polite form, "penchandi".
    spoken, words = words, " ".join(_WORD.get(word, word) for word in words.split()).strip(" .,;")
    known = _one(words)
    if known:
        return known
    parts = [_one(part.strip()) for part in _AND.split(words) if part.strip()]
    if len(parts) > 1 and all(parts):
        return " and ".join(re.sub(r"^(volume|brightness) (up|down)$", r"turn \1 \2", part) for part in parts)
    return _by_sound(words) or _by_sound(spoken)


def by_heart(text: str) -> str | None:
    """The same for words in Telugu letters. None if a single word of it isn't in the dictionary, or together they aren't a known command."""
    words = dictionary.look_up(text)
    if not words:
        return None
    parts = [part.strip() for part in words.split(",") if part.strip()]
    known = [_one(part) or _EXACTLY.get(_sound(part)) for part in parts]
    if not all(known):
        whole = " ".join(parts)
        return _one(whole) or _EXACTLY.get(_sound(whole))
    return known[0] if len(known) == 1 else " and ".join(re.sub(r"^(volume|brightness) (up|down)$", r"turn \1 \2", part) for part in known)


# Word by word, for requests without a rule. The AI knows too little Telugu: it turned the volume up for "tagginchu".
_MEANS = {
    "open": "open teruvu teravandi", "close": "close mooseyyi moosey", "do": "cheyyi chey cheyandi cheyi", "then": "chesi tarvata taruvata", "turn up": "penchu penchandi", "turn down": "tagginchu tagginchandi",
    "stop": "aapu aapandi aapeyyi", "take": "teesuko teesukondi", "write down": "raasuko raasukondi raayi", "show": "chupinchu choopinchu chupettu", "tell me": "cheppu cheppandi", "search": "vetuku vetukandi vethuku",
    "set": "pettu pettandi", "send": "pampu pampinchu", "delete": "teeseyyi theeseyyi", "in": "lo loo low loni", "to": "ki ku kosam", "new": "kotta kottha kotha cotta kota kutta kutha cutta", "this": "ee", "that": "aa", "a": "oka", "and": "mariyu inka",
    "a little": "koncham konchem", "a lot": "chala", "song": "pata paata", "songs": "patalu paatalu", "sound": "shabdam", "time": "samayam", "tomorrow": "repu", "today": "ivala eeroju", "now": "ippudu", "how much": "enta entha",
    "how": "ela yela", "what": "enti emiti", "where": "ekkada", "is": "undi untundi", "my": "naa na", "me": "naaku naku", "all": "anni antha", "next": "tarvati taruvati", "previous": "mundu", "window": "kitiki", "big": "pedda pedaga", "small": "chinna",
    "first": "modati", "second": "rendava rendo", "minutes": "nimishalu nimishala nimishalaku", "hours": "gantalu gantala gantalaku"}
_MEANS = {word: english for english, words in _MEANS.items() for word in words.split()}
_TELLS = {"open", "close", "do", "turn up", "turn down", "stop", "take", "write down", "show", "tell me", "search", "set", "send", "delete", "how much", "how", "what", "where", "is"}


def gloss(said: str) -> str | None:
    """'Chrome lo kotta tab open cheyyi' -> 'Chrome in new tab open do'. None if it doesn't end like a request to him."""
    words = re.sub(r"[^\w\s.'-]", " ", said.lower()).split()
    if not 3 <= len(words) <= 14 or is_telugu(said):
        return None
    english = [str(_NUMBERS[word]) if word in _NUMBERS else _MEANS.get(word, word) for word in words]
    if english[-1] not in _TELLS or sum(word in _MEANS for word in words) < 2:
        return None
    return " ".join(english[:-1] if english[-1] == "do" else english)


def _one(words: str) -> str | None:
    words = words.replace(",", " ").strip()
    words = re.sub(r"\s+", " ", words)
    for pattern, build in _RULES:
        match = pattern.fullmatch(words)
        if match:
            english = build(match)
            if english and len(english.split()) < 12 and not english.endswith(" "):
                return english.strip()
    return None


# --- Answers in Telugu -------------------------------------------------------

_HOURS = ("పన్నెండు ఒకటి రెండు మూడు నాలుగు ఐదు ఆరు ఏడు ఎనిమిది తొమ్మిది పది పదకొండు").split()
_ANSWERS = [
    (r"I'll be right here.*", "సరే, ఇక్కడే ఉంటాను"),
    (r"Sorry, I didn't catch that.*", "క్షమించండి, అర్థం కాలేదు. మళ్ళీ చెప్పండి?"),
    (r"Okay, I left it alone", "సరే, వదిలేశాను"),
    (r"I don't know that command yet", "ఆ కమాండ్ నాకు ఇంకా తెలియదు"),
    (r"Something went wrong with that", "ఏదో పొరపాటు జరిగింది"),
    (r"Stopped", "ఆపేశాను"),
    (r"Done", "అయిపోయింది"),
    (r"It(?:'s| is) (\d+):(\d+) ?(AM|PM)?.*", lambda m: _time(int(m[1]), int(m[2]))),
    (r"(?:The )?[Bb]attery is at (\d+) ?(?:%|percent)(.*)", lambda m: f"బ్యాటరీ {m[1]} శాతం ఉంది" + (", ఛార్జ్ అవుతోంది" if "charging" in m[2] and "not" not in m[2] else "")),
    (r"Your timer is done", "టైమర్ అయిపోయింది"),
    (r"Timer set for (\d+) (second|minute|hour)s?",
     lambda m: f"సరే, {m[1]} {dict(second='సెకన్లకు', minute='నిమిషాలకు', hour='గంటలకు')[m[2]]} టైమర్ పెట్టాను"),
    (r"(?:Saved a |Took a )?[Ss]creenshot.*|Saved .*[Ss]creenshot.*", "స్క్రీన్‌షాట్ తీశాను"),
    (r"I couldn't find an app called (.+)", lambda m: f"{m[1]} అనే యాప్ దొరకలేదు"),
    (r"(.+) is still open\..*", lambda m: f"{m[1]} ఇంకా మూయలేదు. ఏదో అడుగుతున్నట్టుంది, ఒకసారి చూడండి"),
    (r"(Bluetooth|Wi-?Fi) is (?:now )?(on|off)", lambda m: f"{dict(b='బ్లూటూత్', w='వైఫై')[m[1][0].lower()]} {'ఆన్' if m[2] == 'on' else 'ఆఫ్'} చేశాను"),
    (r"Finger control is on.*", "ఫింగర్ కంట్రోల్ ఆన్ అయింది"),
    (r"Finger control .*off.*", "ఫింగర్ కంట్రోల్ ఆఫ్ అయింది"),
    (r"I can't find a camera|I can't use the camera.*", "కెమెరా వాడలేకపోతున్నాను"),
    (r"I can't hear anything through your microphone.*", "మైక్రోఫోన్ నుంచి ఏమీ వినపడటం లేదు"),
]
_ANSWERS = [(re.compile(pattern, re.S), answer) for pattern, answer in _ANSWERS]


def _time(hour: int, minute: int) -> str:
    said = f"{_HOURS[hour % 12]} గంటలు" if not minute else f"{_HOURS[hour % 12]} గంటల {minute} నిమిషాలు"
    return f"ఇప్పుడు సమయం {said}"


def answer(english: str) -> str | None:
    """One of Jarvis's own answers in Telugu. None if it isn't one of the usual ones."""
    english = english.strip()
    english = re.sub(r",? Boss(?=[.!?]?$)", "", english)
    for pattern, telugu in _ANSWERS:
        match = pattern.fullmatch(english.rstrip(".")) or pattern.fullmatch(english)
        if match:
            return telugu(match) if callable(telugu) else telugu
    return None


def is_telugu(text: str) -> bool:
    """Is it written in Telugu letters?"""
    return bool(re.search(r"[\u0c00-\u0c7f]", text))
