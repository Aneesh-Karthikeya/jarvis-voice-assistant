"""Instant handling of common phrases, without the AI model.

parse() returns (action name, arguments), or None when the AI should decide.
"""
from __future__ import annotations

import difflib
import re

_UNITS = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
          "fifteen sixteen seventeen eighteen nineteen").split()
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
         "eighty": 80, "ninety": 90}

SITES = {
    "youtube": "youtube.com", "google": "google.com", "gmail": "mail.google.com", "github": "github.com",
    "instagram": "instagram.com", "facebook": "facebook.com", "twitter": "x.com", "x": "x.com", "reddit": "reddit.com",
    "netflix": "netflix.com", "amazon": "amazon.com", "chatgpt": "chatgpt.com", "claude": "claude.ai",
    "linkedin": "linkedin.com", "wikipedia": "wikipedia.org", "google classroom": "classroom.google.com",
    "google drive": "drive.google.com", "google maps": "maps.google.com",
}
FOLDERS = ("desktop", "documents", "downloads", "pictures", "music", "videos")


# How "Jarvis" gets written down when it is said with an accent, or from far away.
_NAME = r"(?:(?:d?j|ch|sh|g|z|y)h?[aeou]+h?r*[vwbf]+[aeiouy]+[sz]+h?e?|j[aeou]+r+[aeiouy]+[sz]+h?e?|jarvi\w*)"


def names_me(text: str) -> bool:
    """Does it contain the name Jarvis, or something that sounds like it?"""
    return bool(re.search(rf"\b{_NAME}\b", text, re.I))


def words_to_digits(text: str) -> str:
    """'volume twenty five' -> 'volume 25'"""
    out: list[str] = []
    tens = None
    # "one" is usually not a number: "play the first one", "open the one with the dog".
    text = re.sub(r"\bone(?= (?:second|minute|hour|hundred|percent)\b)|(?<=\b(?:to|at|by) )one\b(?! \w)", "1", text, flags=re.I)
    for word in re.sub(rf"\b({'|'.join(_TENS)})-", r"\1 ", text, flags=re.I).split():
        low = word.lower()
        if low == "one" and tens is None:
            out.append(word)
            continue
        if low in _TENS:
            if tens is not None:
                out.append(str(tens))
            tens = _TENS[low]
            continue
        if low in _UNITS:
            value = _UNITS.index(low)
            if tens is not None and 1 <= value <= 9:
                value, tens = tens + value, None
            elif tens is not None:
                out.append(str(tens))
                tens = None
            out.append(str(value))
            continue
        if tens is not None:
            out.append(str(tens))
            tens = None
        out.append("100" if low == "hundred" and not (out and out[-1].isdigit()) else word)
    if tens is not None:
        out.append(str(tens))
    return re.sub(r"\b1 hundred\b", "100", " ".join(out))


def clean(text: str, wake: str = "jarvis") -> str:
    """Drop the wake word, polite words and end punctuation."""
    text = text.strip()
    text = re.sub(r"^(Open|Close|Play|Start)(?=[A-Z])", r"\1 ", text)  # "OpenWhatsApp"
    text = re.sub(r"\b(ask|tell|have|let|get|in|my|this) (?:cloud|clod|claud|clawed|clode)\b", r"\1 Claude", text, flags=re.I)  # Often misheard.
    text = re.sub(r"^(.{4,}?)[,.!]* \1[.!]*$", r"\1", text, flags=re.I)  # Said twice, to be sure.
    text = re.sub(r"^(increase|decrease|mute|unmute|pause|minimize|maximize)d\b", r"\1", text, flags=re.I)
    text = re.sub(r"\btwent\b", "twenty", text, flags=re.I)  # A clipped last sound.
    text = re.sub(r"\b(?:you|u|yu|your)[ -]?(?:tubes?|tub|toob|chube)\b", "YouTube", text, flags=re.I)
    name = _NAME if wake.lower() == "jarvis" else re.escape(wake)
    text = re.sub(rf"^(?:(?:(?:hey|hi|hay|hai|ok|okay|a)\W+)?{name}\b\W*)+", "", text, flags=re.I)
    text = re.sub(rf",\s*(?:hey )?{name}\W*$", "", text, flags=re.I)
    text = re.sub(r"^(?:(?:ok|okay|alright|so|now|and|then|also)\b\W+(?=\w))+", "", text, flags=re.I)
    text = re.sub(r"^((can|could|would|will) you|please|just)\b\W*", "", text, flags=re.I)
    text = re.sub(r"^please\b\W*", "", text, flags=re.I)
    text = re.sub(r"\W*\b(please|for me|thanks|thank you)\W*$", "", text, flags=re.I)
    return text.strip().rstrip(".!?,").strip()


_YES = re.compile(r"\b(yes|yeah|yep|yup|sure|confirm|go ahead|do it|avunu)\b", re.I)
_NO = re.compile(r"\b(no|nope|nah|cancel|stop|don'?t|do not|never ?mind|wait|vaddu|voddu|oddu|kaadu)\b", re.I)  # The last ones are Telugu.


def yes_or_no(text: str) -> bool | None:
    """True or False only when the answer is clear."""
    yes, no = bool(_YES.search(text)), bool(_NO.search(text))
    return yes if yes != no else None


_GOODBYE = re.compile(
    r"(?:(?:ok|okay|alright|no|please|just|you can)\W+)*(?:(?:(?:stop|stopped|stops|top|quit|don't)\W+(?:the )?(?:listening|listenin|listen|listing|listning|lessening|glistening)(?: to me)?\W*)+"
    r"|stop|good ?bye|bye(?:\W+bye)?|nothing else|(?:i'm|i am) done"
    r"|that(?:'s| is| will be|'ll be) (?:all|it)(?: for now)?|(?:stop|go|rest) now|go away|dismissed|stand ?by)(?:\W+(?:now|please|thanks|thank you|jarvis))*", re.I)


def is_goodbye(text: str) -> bool:
    """Is this cleaned request asking the assistant to stop listening?"""
    return bool(_GOODBYE.fullmatch(text.replace("\u2019", "'").strip(" .!?,")))


def address(reply: str, name: str) -> str:
    """'Volume is at 40 percent' -> 'Volume is at 40 percent, Boss'"""
    reply = reply.strip()
    if not name or not reply or re.search(rf"\b{re.escape(name)}\b", reply, re.I):
        return reply
    ending = re.search(r"[.!?]*$", reply)[0]
    return f"{reply[:len(reply) - len(ending)]}, {name}{ending}"


# Is a request about something the user sees? Checked in this order.
_THINGS = r"(?:e?mails?|messages?|chats?|videos?|songs?|pictures?|photos?|links?|results?|posts?|buttons?|icons?|items?|tabs?|pages?|popups?|ones?|box|menu)"
_SURELY_SCREEN = re.compile(
    rf"\b(?:on|in|from) (?:the|my|this) (?:screen|page|video|e?mail|picture|chat)\b|\b(?:this|that|these|those|first|second|third|"
    rf"fourth|fifth|last|next|top|bottom) (?:\w+ )?{_THINGS}\b|\b(?:search|text|address) (?:box|bar|field)\b|\baccording to\b", re.I)
_SURELY_PC = re.compile(
    r"\b(?:volume|brightness|sound|loud\w*|quiet\w*|mute|unmute|bright\w*|dark\w*|dim\w*|bluetooth|wi-?fi|timer|remind\w*|"
    r"shut ?down|restart|reboot|sign out|log out|lock|sleep|battery|storage|disk|memory|processor|settings|recycle bin|"
    r"screenshot|computer|pc|laptop|mic|microphone|wireless|airplane|hotspot|wallpaper|alarm|clipboard|incognito|internet)\b", re.I)
_MAYBE_PC = re.compile(
    r"\b(?:services?|spooler|drivers?|dns|temp(?:orary)? files|read.?only|(?:in|from|of) (?:my |the )?(?:downloads|documents|desktop|pictures|music|videos)(?: folder)?)\b|"
    r"\b(?:note|folders?|files?|trash|apps?|programs?|windows|desktop|time|date|search|google)\b", re.I)
_QUESTION = re.compile(r"^(?:who|what|when|where|why|how|which|is|are|was|were|do|does|did|can|could|tell me)\b", re.I)
_REQUEST = re.compile(  # An instruction, at the start or after a comma, or a wish.
    r"(?:^|[,.;] *|\b(?:and|then|now|please) )(?:accept|add|answer|book|buy|cancel|check|choose|clear|click|close|confirm|decline|"
    r"delete|download|expand|find|get|go|hide|join|like|log|make|move|open|pause|pick|play|post|press|put|read|remove|reply|save|"
    r"scroll|select|send|share|show|sign|skip|start|stop|submit|subscribe|switch|take|tap|turn|type|watch|write|zoom)\b"
    r"|^(?:i (?:want|need|would like|'d like|wanna)|i'd like|let'?s|let me)\b", re.I)


_SUBJECT = (r"(?:he|she|they|we|there|it|his|her|hers|their|our|your|my|the|a|an|this|that|these|those|some|every\w+|some\w+|no ?body|dad|mom|mum|mummy|daddy|sir|madam|amma|nanna|"
            r"i(?! (?:want|need|would|wanna|wish|can'?t|cannot|couldn'?t|hate|don'?t want|don'?t like|must|have to|'d))|i'(?:ve|m|ll))")
_TELLING = re.compile(rf"^(?:(?:and|but|so|then|because|yeah|yes|no|well|oh|hey|yesterday|today|tomorrow|now|last \w+|when)[, ]+)*{_SUBJECT}\b", re.I)


_TO_OTHERS = re.compile(r"\b(?:everyone|everybody|guys|students|your (?:books?|notebooks?|pens?|jackets?|bags?|seats?|hands?|homework|assignments?|copies))\b"
                        r"|^(?:come on,? |okay,? |so )?let'?s (?!play|watch|listen|open|start|hear|see|put|turn|search|find|make|write|close|try|do|look|check|use)", re.I)
_PAST = re.compile(r"\b(?:was|were|had|did|didn'?t|said|told|went|came|took|got|slept|\w{3,}ed|yesterday|last (?:week|night|month|year|time)|ago)\b", re.I)


def is_to_others(request: str) -> bool:
    """"Open your books, everyone" and "let's meet at four" are said to people. "Let's go to YouTube" isn't."""
    request = request.partition(" (translated from")[0].strip()
    if not _TO_OTHERS.search(request):
        return False
    known = parse(re.sub(r"^.*?let'?s ", "", request, flags=re.I))
    return not (known and known[0] in ("open_website", "open_folder", "open_settings"))


def is_only_told(request: str) -> bool:
    """Is it told, and not even a complaint that he could do something about, such as "the letters are too small" or "my laptop is slow"?"""
    return is_telling(request) and (bool(_PAST.search(request)) or not re.search(r"\btoo\b|\b(?:my|this|the) (?:laptop|pc|computer|screen|internet|wi-?fi|sound|mouse|battery)\b", request, re.I))


def is_telling(request: str) -> bool:
    """Does someone tell something, rather than ask for it? "She closed all the windows because it was cold."

    If the last part asks for something, it is a request: "I deleted the wrong file, get it back"."""
    request = request.partition(" (translated from")[0].strip()
    if request.endswith("?") or re.search(r"\b(?:please|jarvis|should (?:be|come|go|play))\b", request, re.I):
        return False
    if is_to_others(request):
        return True
    parts = [part.strip() for part in re.split(r"[,.;]\s+(?:and |so |then )?|\b(?:so|and) (?=please)", request) if part.strip()]
    return bool(parts) and all(_TELLING.match(part) or len(part.split()) < 2 for part in parts)


def wants_doing(request: str) -> bool:
    """Is something asked of the PC? Not in "did you finish the assignment"."""
    return not is_telling(request) and not is_to_others(request) and any(rule.search(request) for rule in (_REQUEST, _SURELY_PC, _MAYBE_PC))


def about_screen(request: str) -> bool | None:
    """Should the AI look at the screen for this? None for a question that could go either way.

    Plain statements never are, so overheard talk can't make Jarvis click anything.
    """
    question, asks = _QUESTION.search(request), _REQUEST.search(request)
    if _SURELY_PC.search(request) or not (question or asks):
        return False
    if _SURELY_SCREEN.search(request):
        return True
    if _MAYBE_PC.search(request):
        return False
    return True if asks and not question else None


_SECONDS = {"second": 1, "minute": 60, "hour": 3600}
_DURATION = r"(?:(\d+)|an?) (second|minute|hour)s?"


def _seconds(amount: str | None, unit: str) -> int:
    return int(amount or 1) * _SECONDS[unit.lower()]


def _level(kind):
    def build(m):
        return f"set_{kind}", {"level": int(m[1])}
    return build


def _step(kind):
    def build(m):
        groups = m.groupdict()
        up = groups["way"].lower() in ("up", "increase", "raise", "higher", "louder", "brighter")
        amount = int(groups.get("by") or 10)
        return f"set_{kind}", {"change": amount if up else -amount}
    return build


_ORDER = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7, "eighth": 8,
          "ninth": 9, "tenth": 10, "last": -1}
_POSITION = rf"({'|'.join(_ORDER)}|\d+(?:st|nd|rd|th))"


def _item(position, noun):
    position = _ORDER.get(position.lower()) or int(re.match(r"\d+", position)[0])
    kinds = {"video": "video", "song": "video", "link": "link", "result": "link"}
    return "open_item", {"position": position, "kind": kinds.get(noun.lower().rstrip("s"), "any")}


def _go(m):
    """'go to' can mean a website or an open window."""
    site = _open(m)
    return site if site and site[0] in ("open_website", "open_folder", "open_settings") else \
        ("window_action", {"action": "switch_to", "name": m[1]})


def _wireless(device, state):
    return "switch_wireless", {"device": device.lower().replace("-", ""), "on": state.lower() == "on"}


_BROWSER = r"(?:microsoft |google |mozilla )?(edge|chrome|firefox|brave)"


def _site(name: str) -> str | None:
    """The address of a well-known site, also when its name was heard a little wrong."""
    if name == "claude":  # An app here. open_app still finds the website without it.
        return None
    close = difflib.get_close_matches(name, SITES, 1, 0.86) if len(name) > 4 else []
    return SITES.get(name) or (SITES[close[0]] if close and close[0] != "claude" else None)


def _open(m):
    if re.match(r"(?:your|his|her|their|our)\b", m[1], re.I):  # "Open your books, everyone."
        return None
    name = re.sub(r"^(the|my)\s+", "", m[1].strip(), flags=re.I)
    name = re.sub(r"\s+(app|application|website)$", "", name, flags=re.I)
    low = name.lower()
    folder = re.sub(r"\s+folder$", "", low)
    if folder in FOLDERS or (folder != low and folder + "s" in FOLDERS):  # "my download folder"
        return "open_folder", {"name": folder if folder in FOLDERS else folder + "s"}
    inside = re.fullmatch(rf"(.+?)(?: website| app)? (?:in|on|with|using) (?:the |my )?{_BROWSER}(?: browser)?", low)
    if inside and _site(inside[1]):
        return "open_website", {"url": _site(inside[1]), "browser": inside[2]}
    if _site(low):
        return "open_website", {"url": _site(low)}
    if re.fullmatch(r"[\w-]+(\.[\w-]+)*\.(com|org|net|in|io|ai|edu|gov|dev)", low):
        return "open_website", {"url": low}
    if low in ("settings", "windows settings"):
        return "open_settings", {"page": "home"}
    page = re.fullmatch(r"(wi-?fi|bluetooth|display|sound|battery|notifications?) settings", low)
    if page:
        names = {"wi-fi": "wifi", "notification": "notifications"}
        return "open_settings", {"page": names.get(page[1], page[1])}
    if len(low.split()) > 4 or re.search(rf"\b(file|folder|this|that|these|those|here|first|second|third|last|from|{_THINGS})\b", low):
        return None  # Needs more understanding than a name lookup.
    return "open_app", {"name": name}


_LEVELS = {"max": 100, "maximum": 100, "full": 100, "highest": 100, "up": 100, "half": 50, "halfway": 50, "min": 0, "minimum": 0, "lowest": 0, "down": 0}


def _named_level(kind):
    def build(m):
        return f"set_{kind}", {"level": _LEVELS[next(word for word in m.groups() if word).lower()]}
    return build


def _take_me(m):
    """Folders, websites and settings are clear. Anything else can mean a window, a place on a map, or something on the screen."""
    if re.fullmatch(r"(?:the |my )?desktop", m[1], re.I):
        return "window_action", {"action": "show_desktop"}
    found = _open(m)
    return found if found and found[0] in ("open_website", "open_folder", "open_settings") else None


def _rules(kind: str, words: str) -> list:
    named = r"(max|maximum|full|highest|half|min|minimum|lowest)"
    return [
        (rf"(?:set |change |turn |put |make )?(?:the |my )?{words}(?: level)?(?: up| down)?(?: to| at| on)?(?: the| its)? {named}(?: level| volume| brightness)?", _named_level(kind)),
        (rf"(?:set |give me |i want )?(?:the )?{named} {words}", _named_level(kind)),
        (rf"(?:turn |put |set |crank )?(?:the |my )?{words} (?:all the way|fully|completely) (up|down)|(?:turn|crank) (up|down) (?:the |my )?{words} (?:all the way|fully|completely)", _named_level(kind)),
        (rf"(?:set |change |turn |put )?(?:the )?{words}(?: level)? ?(?:to|at)? ?(\d+) ?(?:%|percent)?", _level(kind)),
        (rf"(?:turn |bring )?(?:(?:the |my )?{words} (?:up|down)|(?:up|down) (?:the |my )?{words}) to (\d+) ?(?:%|percent)?", _level(kind)),
        (rf"(?:turn )?(?:the )?{words} (?P<way>up|down)(?: by (?P<by>\d+))?(?: ?%| percent)?", _step(kind)),
        (rf"turn (?P<way>up|down) (?:the )?{words}(?: by (?P<by>\d+))?(?: ?%| percent)?", _step(kind)),
        (rf"(?P<way>increase|decrease|raise|lower|reduce) (?:the )?{words}(?: by (?P<by>\d+))?(?: ?%| percent)?",
         _step(kind)),
    ]


_VERBS = (r"(?:open|close|turn|set|play|pause|mute|unmute|start|stop|search|show|go|take|lock|shut|restart|switch|minimi[sz]e|maximi[sz]e|type|"
          r"tell|make|press|put|raise|lower|increase|decrease)")
_LONG = re.compile(r"^(?:when(?:ever)? i say|(?:ask|tell|have|let|get) claude\b|(?:create|make|add|save) (?:a |an )?(?:new )?routine|remember\b)", re.I)


_SMALL_TALK = re.compile(
    r"(?:good (?:morning|afternoon|evening|night)|hello|hi|hey|how are you(?: doing| today)?|how(?:'s| is) it going|what's up|who are you|"
    r"tell me (?:a|another) joke|make me laugh|say something funny|i'?m (?:so |really |a bit )?(?:bored|tired|hungry|sad|happy|back|home|stressed)|"
    r"are you (?:smarter|better|faster) than .+|are you (?:there|awake|real|human|alive|okay|ok)|do you (?:ever sleep|like me|love me|get bored)|"
    r"i (?:love|like) you|you(?:'re| are) (?:great|the best|funny|amazing|awesome|smart|brilliant)|well done|good job|nice work|thank you jarvis)", re.I)


def is_small_talk(request: str) -> bool:
    """Is the user clearly just chatting with Jarvis?"""
    return bool(_SMALL_TALK.fullmatch(request.replace("\u2019", "'").strip(" .!?")))


def is_long(request: str) -> bool:
    """Is the user describing something that takes several sentences, such as a routine?"""
    return bool(_LONG.search(request))


def _on_text(how):
    return lambda m: ("selected_text", {"how": how})


def _tone(m):
    tone = m[1].lower()
    return "selected_text", {"how": "shorter" if "short" in tone else "friendly" if "friend" in tone else "simpler" if "simpl" in tone else "formal"}


def _forecast(m):
    words = m.groupdict()
    return "weather", {**({"place": words["place"].strip()} if words.get("place") else {}),
                       **({"day": "tomorrow"} if re.search(r"\btomorrow\b", m[0], re.I) else {})}


_THIS = r"(?: (?:of|in) )?(?: ?(?:this|that|it|the) ?)?(?:(?:selected )?(?:text|paragraph|sentence|part|selection))?"
def _keys(keys):
    return lambda m: ("press_keys", {"keys": keys})


def _page(page):
    return lambda m: ("open_settings", {"page": page})


def _off_later(m):
    minutes = round(_seconds(m[2], m[3]) / 60)
    return "power", {"action": "restart" if m[1].lower().startswith(("re", "rest")) else "shutdown", **({"minutes": minutes} if minutes else {})}


_A_TIME = r"((?:half past |quarter (?:past|to) )?\d{1,2}(?:[: .]\d{2})?(?: ?o'?clock)?(?: ?[ap]\.? ?m\.?)?(?:,? (?:today|tonight|tomorrow|in the (?:morning|afternoon|evening)|(?:tomorrow |this )?(?:morning|afternoon|evening|night)))*|noon|midnight)"
_BOX = r"(?:(?:this|the|that|my|current) )*(?:window|app|screen|it|this|that)"

# Free-text commands: these may contain "and" or commas.
_TEXT_RULES = [
    (rf"(?:let me know|tell me|warn me|remind me) (?:when|once) it(?:'s| is) {_A_TIME}", lambda m: ("set_alarm", {"time": m[1], "message": f"It's {m[1]} now"})),
    (rf"(?:please )?(?:wake me(?: up)?|(?:i (?:need|have|want) to|i must) (?:be up|get up|wake up))(?: at| by)? {_A_TIME}|(?:set |put |make )?(?:an? |the |my )?alarm(?: at| for| to)* {_A_TIME}|(?:set |put )?(?:an? )?{_A_TIME} alarm", 
     lambda m: ("set_alarm", {"time": f"{m[1]} in the morning" if m[1] and not re.search(r"[ap]\.? ?m\b|noon|night|even|morning", m[1], re.I) else m[1] or m[2] or m[3]})),
    (rf"remind me(?: at)? {_A_TIME} (?:to|that|about) (.+)", lambda m: ("set_alarm", {"time": m[1], "message": "Reminder: " + m[2]})),
    (rf"remind me (?:to |that |about )?(.+) at {_A_TIME}", lambda m: ("set_alarm", {"time": m[2], "message": "Reminder: " + m[1]})),
    (r"(?:find|search(?: for)?|look for) (?:the )?(?:word|words|text) (.+?) (?:on|in) (?:this|the) (?:page|document|file|website|article|pdf)", lambda m: ("find_on_page", {"words": m[1]})),
    (r"(?:open|bring back|get back|restore) (?:that|the|my) (?:last )?tab (?:again|back)(?:,? .+)?", _keys("ctrl+shift+t")),
    (r"(zip|compress|unzip|extract|unpack)(?: up)? (?!(?:up )?(?:it|this|that|your|his|her)\b)(?:the |my )?(.+)", lambda m: ("zip_files", {"action": "zip" if m[1].lower() in ("zip", "compress") else "unzip", "name": m[2]})),
    (r"(?:make|create|start)(?: me)? (?:a |an )?(?:new )?(?:text |txt )file (?:called |named |with the name )(.+?)(?: (?:in|on) (?:the |my )?(desktop|documents|downloads))?", lambda m: ("create_file", {"name": m[1], **({"location": m[2].lower()} if m[2] else {})})),
    (r"(?:connect|switch)(?: me| my pc| this pc)? to (?:the )?(?:wi-?fi|network|wireless)(?: network)?(?: called| named)? (.+)|(?:connect|switch)(?: me| my pc| this pc)? to (?:the |my )?(.+?) (?:wi-?fi|network)", lambda m: ("connect_wifi", {"name": m[1] or m[2]})),
    (r"(?:change|set|make)(?: my| the)? (?:desktop )?(?:wallpaper|background)(?: picture)? (?:to|as) (?:the |my )?(.+)|(?:use|set|make) (?:the |my )?(.+?) (?:as )?(?:my |the )?(?:desktop )?(?:wallpaper|background)", lambda m: ("set_wallpaper", {"name": m[1] or m[2]})),
    (r"when(?:ever)? i say [\"'\u201c]?(.+?)[\"'\u201d]?(?:,| then) *(?:then |please |you should )?(.+)", lambda m: ("save_routine", {"name": m[1], "steps": m[2]})),
    (rf"when(?:ever)? i say (.+?) (?={_VERBS}\b)(.+)", lambda m: ("save_routine", {"name": m[1], "steps": m[2]})),
    (r"(?:create|make|add|save) (?:a |an )?(?:new )?routine (?:called|named) (.+?)(?:,| that| which| to|:) (.+)", lambda m: ("save_routine", {"name": m[1], "steps": m[2]})),
    (r"(?:have|let|get|ask|tell) claude (?:to )?work on (?:my |the )?(.+?)(?: project| folder)?(?:(?:,|:)? (?:and|to) (.+)|(?:,|:) (.+))?",
     lambda m: ("claude_project", {"project": m[1], **({"task": m[2] or m[3]} if m[2] or m[3] else {})})),
    (r"open (?:my |the )?(.+?)(?: project| folder)? in claude(?: code)?", lambda m: ("claude_project", {"project": m[1]})),
    (r"save (?:this|the) claude project as (.+)", lambda m: ("save_claude_project", {"name": m[1]})),
    (r"(?:open|show)(?: me)? (?:my |the )?claude project (?:called )?(.+)", lambda m: ("open_claude_project", {"name": m[1]})),
    (r"(?:ask|tell) claude(?:,| to)? (.+)", lambda m: ("ask_claude", {"question": m[1]})),
    (r"(?:what|which) routines (?:do i have|are there)|(?:list|show)(?: me)? my routines", lambda m: ("list_routines", {})),
    (r"(?:delete|remove) (?:the |my )?(?:routine (?:called )?(.+)|(.+) routine)", lambda m: ("delete_routine", {"name": m[1] or m[2]})),
    (r"remember (?:that |this:? )?(?!when\b|how\b|the time\b)(.+)", lambda m: ("remember", {"fact": m[1]})),
    (r"forget (?:that |about |what i (?:said|told you) about )?(.+)", lambda m: ("forget", {"about": m[1]})),
    (r"what do you (?:remember|know)(?: about me)?|what did i (?:ask|tell) you to remember", lambda m: ("recall", {})),
    (rf"(?:fix|correct|check)(?: the| my)?(?: grammar| spelling| mistakes| grammar and spelling)(?:{_THIS})?|(?:fix|correct) (?:this|that|it)(?: text| sentence| paragraph)?", _on_text("fix")),
    (r"make (?:this|that|it|the text)(?: text| sentence| paragraph)? (?:a bit |much )?(?:more )?(shorter|short|formal|polite|professional|friendly|friendlier|simpler|simple)", _tone),
    (r"translate (?:this|that|it|the text)(?: text| sentence| paragraph)? (?:to|into) (\w+)", lambda m: ("selected_text", {"how": "translate", "language": m[1].title()})),
    (r"(?:summari[sz]e|sum up) (?:this|that|it|the text|the page|this page)(?: text| article| paragraph)?", _on_text("summarize")),
    (r"explain (?:this|that|it|the text)(?: text| sentence| paragraph)?", _on_text("explain")),
    (r"read (?:this|that|it|the text|the selected text)(?: text| paragraph)?(?: aloud| out loud| out| to me)?", _on_text("read")),
    (r"(?:what(?:'s| is| will)|how(?:'s| is)|tell me|check)?(?: the)? ?(?:weather|forecast)(?: be)?(?: like)?(?: (?:today|tomorrow))?(?: (?:in|for|at) (?P<place>.+?))?(?: (?:today|tomorrow))?", _forecast),
    (r"(?:will|is) it (?:going to )?(?:rain|snow|be (?:hot|cold|sunny)|raining|cold|hot)(?: outside)?(?: in (?P<place>.+?))?(?: (?:today|tomorrow))?", _forecast),
    (r"(move|copy) (?!on\b|over\b|that\b|this\b|it\b)(?:the |my )?(?:file |folder )?(.+?) (?:to|into|in) (?:the |my )?(.+?)(?: folder)?", lambda m: ("organize_file", {"action": m[1].lower(), "name": m[2], "to": m[3]})),
    (r"rename (?:the |my )?(?:file |folder )?(?!this\b|that\b|it\b)(.+?) (?:to|as) (.+)", lambda m: ("organize_file", {"action": "rename", "name": m[1], "to": m[2]})),
    (r"install (?:the )?(.+?)(?: app| program)?", lambda m: ("install_app", {"name": m[1]})),
    (r"uninstall (?:the )?(.+?)(?: app| program)?", lambda m: ("uninstall_app", {"name": m[1]})),
    (r"(?:force (?:close|quit)|kill|end) (?!it\b|this\b|the (?:call|meeting|show)\b)(?:the )?(.+?)(?: app)?", lambda m: ("force_close", {"name": m[1]})),
    (r"(?:my city is|i live in|set my city to) (.+)", lambda m: ("set_city", {"city": m[1]})),
    (r"(?:type|write(?! (?:an?|the|my|this|that|to|back|me|down)\b)) (.+)", lambda m: ("type_text", {"content": m[1]})),
    (r"(?:take a note|make a note|note down|note)(?: that)?:? (.+)", lambda m: ("take_note", {"note": m[1]})),
    (r"(?:open|go to|launch|start) (?:up )?youtube,? (?:and then|and|then|to) (?:search(?: for)?|play|find|look for|look up) (?!(?:the |a |any )?(?:first|second|third|last|next|top|video|videos|it)\b)(.+)",
     lambda m: ("web_search", {"query": re.sub(r"^(?:me )?some (?=\w)", "", m[1], flags=re.I), "site": "youtube"})),
    (r"(?:search|look) (?:on )?youtube for (.+)", lambda m: ("web_search", {"query": m[1], "site": "youtube"})),
    (r"(?:search(?: for)?|play|find) (.+) on youtube", lambda m: ("web_search", {"query": m[1], "site": "youtube"})),
    (r"(?:search(?: the web| google| online)?(?: for)?|google) (.+)", lambda m: ("web_search", {"query": m[1]})),
    (rf"(?:(?:set|start|put|check) )?(?:a |an |the )?timer (?:for|of) {_DURATION}", lambda m: ("set_timer", {"seconds": _seconds(m[1], m[2])})),
    (rf"set (?:a |an )?(\d+)[ -](second|minute|hour)s? timer", lambda m: ("set_timer", {"seconds": _seconds(m[1], m[2])})),
    (rf"remind me in {_DURATION} to (.+)",
     lambda m: ("set_timer", {"seconds": _seconds(m[1], m[2]), "message": "Reminder: " + m[3]})),
    (rf"remind me to (.+) in {_DURATION}",
     lambda m: ("set_timer", {"seconds": _seconds(m[2], m[3]), "message": "Reminder: " + m[1]})),
]

_FINGERS = r"(?:the |my )?(?:hand|finger|gesture|camera)s? ?(?:controls?|mode|tracking|gestures?|mouse)"
_WITH_HANDS = r"(?:my |the )?(?:hands?|fingers?|hand gestures|gestures)"
_TURN = r"(?:turn|switch|put) (?:on|off) (?:the |my )?"
_RULES = [
    # Windows side by side, full screen and desktops.
    (rf"(?:snap|put|move|dock)(?: {_BOX})?(?: over)? (?:to|on|in) (?:the )?(left|right)(?: half| side)?(?: of (?:the|my) screen)?|snap (left|right)", lambda m: ("arrange_window", {"side": (m[1] or m[2]).lower()})),
    (rf"(?:snap|put|move|dock) (?!{_BOX}\b)(.+?) (?:to|on) (?:the )?(left|right)(?: half| side)?(?: of (?:the|my) screen)?", lambda m: ("arrange_window", {"side": m[2].lower(), "name": m[1]})),
    (r"(?:show|put|arrange|place) (?:all )?(?:my |the |these |both )?(?:open )?(?:two )?windows side by side|split(?: the| my)? screen", lambda m: ("arrange_window", {"side": "both"})),
    (rf"(?:make |put |show )?(?:{_BOX} )?(?:in |go |to )*full ?screen|(?:exit|leave|stop|close) full ?screen", _keys("f11")),
    (r"(?:minimi[sz]e|hide) (?:everything|all(?: (?:the |my )?windows)?|all of them)", lambda m: ("window_action", {"action": "show_desktop"})),
    (r"close (?:everything|all(?: of)?(?: the| my)?(?: open)? (?:windows|apps|programs))(?: (?:except|but|apart from|other than)(?: for)? (?:the |my )?(.+))?", lambda m: ("close_windows", {"keep": m[1]} if m[1] else {})),
    (r"(?:make|open|create|add) (?:a |an )?new (?:virtual )?desktop", _keys("ctrl+win+d")),
    (r"(?:go to |switch to )?(?:the )?next (?:virtual )?desktop", _keys("ctrl+win+right")), (r"(?:go to |switch to )?(?:the )?previous (?:virtual )?desktop", _keys("ctrl+win+left")),
    (r"close (?:this |the )?(?:virtual )?desktop", _keys("ctrl+win+f4")), (r"show (?:me )?(?:all )?(?:my |the )?(?:open )?windows", _keys("win+tab")),
    # In the browser, and most other apps.
    (r"zoom in(?: a (?:bit|little))?(?: more)?", _keys("ctrl+plus")), (r"zoom out(?: a (?:bit|little))?(?: more)?", _keys("ctrl+minus")), (r"(?:reset|undo) (?:the )?zoom|normal zoom|zoom (?:to )?100(?: ?%| percent)?", _keys("ctrl+0")),
    (r"(?:refresh|reload)(?: (?:the|this|that))?(?: page| site| website| tab| it)?", _keys("f5")), (r"(?:go|take me|bring me)(?: (?:a|one) page)? back(?: (?:a|one) page| to the (?:last|previous) page)?|previous page", _keys("alt+left")), (r"go forward(?: (?:a|one) page)?", _keys("alt+right")),
    (r"(?:go to |switch to |open )?(?:the )?next tab", _keys("ctrl+tab")), (r"(?:go to |switch to |open )?(?:the )?(?:previous|last) tab|go back (?:a|one) tab", _keys("ctrl+shift+tab")),
    (r"(?:re-?open|restore|bring back|open)(?: the)?(?: last)?(?: closed)? tab(?: (?:that )?i(?:'ve| have)? just closed| again)?", _keys("ctrl+shift+t")), (r"(?:bookmark|save) this (?:page|site|website|tab)|add (?:this|it) to (?:my )?(?:bookmarks|favou?rites)", _keys("ctrl+d")),
    (rf"(?:open )?(?:an? |the )?(?:new )?(?:private|incognito|in ?private)(?: (?:window|tab|mode|browser))?(?: (?:in|on|with) {_BROWSER})?|open {_BROWSER} in (?:private|incognito)(?: mode)?", lambda m: ("private_window", {"browser": (m[1] or m[2]).lower()} if m[1] or m[2] else {})),
    (r"make (?:the |this )?(?:page|website|site|article|everything|it all)(?: a (?:bit|little)| much)? (?:(bigger|larger)|smaller)", lambda m: ("press_keys", {"keys": "ctrl+plus" if m[1] else "ctrl+minus"})),
    (r"print(?: (?:this|that|it|the))?(?: page| document| file)?", _keys("ctrl+p")),
    # Windows' own panels.
    (r"(?:start|begin|stop|end|finish|start a|stop the) (?:the |a )?(?:screen )?record(?:ing)?(?: (?:the|my) screen)?|record (?:the|my) screen", _keys("alt+win+r")),
    (r"(?:open|show)(?: me)? (?:the |my )?clipboard(?: history)?", _keys("win+v")), (r"(?:open|show)(?: me)? (?:the )?emojis?(?: panel| keyboard| picker)?", _keys("win+.")),
    (r"(?:open|show)(?: me)? (?:the |my )?(?:notification (?:center|panel)|notifications)", _keys("win+n")), (r"(?:open|show)(?: me)? (?:the )?quick settings", _keys("win+a")),
    (r"(?:project|cast|connect)(?: this| my screen| it)? to (?:the |a |my )?(?:second|other|external|big) (?:screen|monitor|display)", _keys("win+p")),
    (r"(?:what(?:'s| is|s) on (?:the |my )clipboard|(?:read|tell me|say)(?: me)? (?:what i(?:'ve| have)? (?:just )?copied|(?:the |my )clipboard)|what (?:did i|have i) (?:just )?cop(?:y|ied))", lambda m: ("read_clipboard", {})),
    # Sound, network and looks.
    (r"(?:play|put|switch|send|change)(?: the| my)? ?(?:sound|audio|music|output)?(?: output)? (?:through|on|to|over|from) (?:the |my )?((?:\w+ )?(?:head(?:phones?|sets?)|ear(?:phones?|buds?|pods?)|air ?pods?|speakers?))", lambda m: ("sound_output", {"name": m[1]})),
    (r"(un)?mute (?:the |my )?mic(?:rophone)?|(?:turn|switch) (?:(on|off) (?:the |my )?mic(?:rophone)?|(?:the |my )?mic(?:rophone)? (on|off))", lambda m: ("microphone", {"on": bool(m[1]) or (m[2] or m[3] or "off").lower() == "on"})),
    (r"(?:turn|switch) (?:(on|off) (?:air|aero|flight ?)plane mode|(?:air|aero)plane mode (on|off))|(?:turn|switch) (on|off) flight mode", lambda m: ("airplane_mode", {"on": (m[1] or m[2] or m[3]).lower() == "on"})),
    (rf"{_TURN}night (?:light|mode|shift)", _page("night_light")), (rf"{_TURN}(?:mobile )?hot ?spot", _page("hotspot")), (rf"{_TURN}(?:battery|energy|power) sav(?:er|ing)(?: mode)?", _page("battery")),
    (rf"{_TURN}(?:do not disturb|focus(?: mode| assist)?)", _page("notifications")), (r"(?:check|look) for (?:windows )?updates?|update windows", _page("updates")), (r"(?:make )?(?:the )?text (?:on (?:the|my) screen )?(?:bigger|larger|smaller)", _page("text_size")),
    (r"(?:clean up|clear|delete|remove)(?: the| my| all)? temp(?:orary)? files|(?:free up|clean up) (?:some )?(?:space|storage|disk space)", _page("storage")), (r"(?:connect|pair) (?:my |the )?(?:ear ?buds|headphones|headset|airpods|bluetooth \w+|speaker)", _page("bluetooth")),
    (r"rotate (?:the|my) screen|(?:change|set) (?:the|my) (?:screen )?resolution", _page("display")),
    (r"(?:make |set )?(?:the |my )?(?:mouse|pointer|cursor)(?: speed| move| go)* (faster|slower)|(?:speed up|(slow) down) (?:the |my )?(?:mouse|pointer|cursor)", lambda m: ("pointer_speed", {"faster": not m[2] and (m[1] or "faster").lower() == "faster"})),
    (r"(?:restore|recover|bring back|get back|undelete)(?: me)? (?:the |my )?(?:last |recently )?(?:deleted )?(?:file|folder)(?: (?:that )?i (?:just )?deleted)?", lambda m: ("restore_deleted", {})),
    (r"(?:show me |tell me )?(?:which|what) (?:program|app|application|process)(?: is| are)? (?:us(?:es|ing)|tak(?:es|ing)(?: up)?|eat(?:s|ing)(?: up)?)(?: up)? (?:the most|most(?: of)?|all|so much|too much)(?: of)?(?: my| the)? ?(?:memory|ram|cpu|processor|power)(?: right)?(?: now)?|"
     r"(?:which|what) (?:program|app|process) (?:is )?(?:slows?|slowing|making)(?: down)? (?:my|the|this) (?:pc|computer|laptop)(?: down| slow)?|what(?:'s| is) (?:slowing down|slowing) (?:my|the|this) (?:pc|computer|laptop)(?: down)?", lambda m: ("system_info", {"what": "busiest"})),
    (r"(?:what|which) (?:processor|cpu)(?: (?:do i have|is (?:in )?(?:this|my)(?: (?:pc|computer|laptop))?|does (?:this|my) (?:pc|computer|laptop) have))|what(?:'s| is) my (?:processor|cpu)", lambda m: ("system_info", {"what": "processor"})),
    (r"(?:what|which) (?:graphics(?: card)?|gpu)(?: (?:do i have|is (?:in )?(?:this|my)(?: (?:pc|computer|laptop))?|does (?:this|my) (?:pc|computer|laptop) have))|what(?:'s| is) my (?:graphics(?: card)?|gpu)", lambda m: ("system_info", {"what": "graphics"})),
    (r"how much (?:ram|memory)(?: (?:do i have|is (?:there )?in (?:this|my) (?:pc|computer|laptop)|does (?:this|my) (?:pc|computer|laptop) have))", lambda m: ("system_info", {"what": "memory"})),
    (r"(?:what|which) version of windows(?: (?:do i have|is this|am i (?:using|on|running)))?|(?:what|which) windows(?: version)? (?:do i have|is this|am i (?:using|on|running))|what(?:'s| is) my windows version", lambda m: ("system_info", {"what": "version"})),
    (r"(?:which|what) (?:programs|apps|applications) start (?:up )?(?:with (?:windows|my pc|the pc|my computer|my laptop)|automatically|at startup)", lambda m: ("system_info", {"what": "startup"})),
    (r"how (?:big|large) is (?:my |the )?(?!screen|disk|drive|hard|ssd|monitor)(.+?)(?: folder)|how (?:big|large) is (?:my |the )?(downloads|documents|desktop|pictures|music|videos)|how much space does (?:my |the )?(.+?)(?: folder) take(?: up)?", lambda m: ("folder_info", {"name": m[1] or m[2] or m[3], "what": "size"})),
    (r"how many files (?:are (?:there )?in|does|do i have in) (?:my |the )?(?!(?:there|here|it|this|that|total)\b)(.+?)(?: folder)?(?: have| contain)?", lambda m: ("folder_info", {"name": m[1], "what": "count"})),
    (r"(?:what(?:'s| is) )?(?:the )?(?:(biggest|largest)|newest|latest|most recent) file in (?:my |the )?(?!(?:there|here|it|this|that)\b)(.+?)(?: folder)?", lambda m: ("folder_info", {"name": m[2], "what": "largest" if m[1] else "newest"})),
    (r"(?:what(?:'s| is) |tell me |show me )?(?:my |the )?(?:pc's |computer's )?ip(?: address)?", lambda m: ("system_info", {"what": "ip"})),
    (r"how long (?:has|is) (?:my|the|this) (?:pc|computer|laptop) (?:been )?(?:on|running|up)|(?:pc |system |computer )?up ?time", lambda m: ("system_info", {"what": "uptime"})),
    (r"(?:how fast is|test|check)(?: my| the)? (?:internet|wi-?fi|connection)(?: speed)?", lambda m: ("open_website", {"url": "fast.com"})),
    (r"(shut ?down|turn off|power off|restart|reboot)(?: (?:the|my|this))?(?: (?:pc|computer|laptop))? (?:in|after) (?:(\d+)|an?) (minute|hour)s?", _off_later),
    (r"hibernate(?: (?:the|my))?(?: (?:pc|computer|laptop))?", lambda m: ("power", {"action": "hibernate"})),
    (rf"(?:turn|switch) (on|off) {_FINGERS}", lambda m: ("finger_control", {"on": m[1].lower() == "on"})),
    (rf"(?:turn|switch) {_FINGERS} (on|off)", lambda m: ("finger_control", {"on": m[1].lower() == "on"})),
    (rf"(?:(?:start|enable|activate|open|use|begin|i want) )?{_FINGERS}(?: on)?", lambda m: ("finger_control", {"on": True})),
    (rf"(?:stop|disable|deactivate|close|end|quit|exit) (?:using )?(?:{_FINGERS}|{_WITH_HANDS})|{_FINGERS} off", lambda m: ("finger_control", {"on": False})),
    (r"(?:turn|switch) (?:off (?:the |my )?(?:camera|webcam)|(?:the |my )?(?:camera|webcam) off)", lambda m: ("finger_control", {"on": False})),
    (rf"(?:i want to |i'd like to |let me |i'll )?(?:use|(?:control|move) (?:the |my )?(?:screen|pc|computer|laptop|mouse|pointer|cursor) (?:with|using)) {_WITH_HANDS}(?: to control (?:the |my )?(?:screen|pc|computer|laptop|mouse))?",
     lambda m: ("finger_control", {"on": True})),
    *_rules("volume", "(?:volume|sound)"),
    *_rules("brightness", "(?:screen )?brightness"),
    (r"(?:make it |a bit )?(?P<way>louder|quieter)", _step("volume")),
    (r"(?:make (?:it|the screen) )?(?P<way>brighter|dimmer)", _step("brightness")),
    (r"mute(?: the)?(?: volume| sound| pc| computer| it)?", lambda m: ("set_mute", {"muted": True})),
    (r"unmute(?: the)?(?: volume| sound| pc| computer| it)?", lambda m: ("set_mute", {"muted": False})),
    (r"(?:pause|play|resume|continue)(?: the)?(?: music| song| video| it)?", lambda m: ("media", {"action": "play_pause"})),
    (r"(?:next|skip)(?: this| the)?(?: song| track| video)?|skip this one|(?:play )?(?:the )?next (?:song|track)", lambda m: ("media", {"action": "next"})),
    (r"(?:previous|last)(?: song| track| video)|play (?:the |that )?(?:last|previous) (?:one|song|track) again|(?:play|go back to) (?:the )?previous (?:one|song|track)|go back (?:a|one) (?:song|track)",
     lambda m: ("media", {"action": "previous"})),
    (r"(?:(?:take|capture|save) )?(?:a |the )?screen ?shot", lambda m: ("take_screenshot", {})),
    (r"(?:show|go to) (?:me )?(?:the |my )?desktop", lambda m: ("window_action", {"action": "show_desktop"})),
    (r"(minimize|minimise|maximize|maximise|restore)(?: (?:this|the|current))*(?: window)?",
     lambda m: ("window_action", {"action": m[1].lower().replace("ise", "ize")})),
    (r"(minimize|minimise|maximize|maximise|restore) (?!this\b|the\b|current\b|window\b)(.+)",
     lambda m: ("window_action", {"action": m[1].lower().replace("ise", "ize"), "name": m[2]})),
    (r"switch to (?!the desktop)(.+)", lambda m: ("window_action", {"action": "switch_to", "name": m[1]})),
    (r"go to (?!the desktop|sleep)(.+)", _go),
    (r"(?:take me to|bring up|pull up|show me|show) (.+)", _take_me),
    (rf"(?:play|open|click|click on|select|choose|start|watch)(?: the)? {_POSITION}(?: (one|video|song|link|result|item))"
     r"(?: (?:on|in) (?:the|this|my) (?:screen|page|list)| (?:what|that|which)(?: is|'s) .+)?",
     lambda m: _item(m[1], m[2])),
    (r"close(?: (?:this|the|current))*(?: (?:window|app))?", lambda m: ("close_app", {})),
    (r"(?:open )?(?:a )?new tab", lambda m: ("press_keys", {"keys": "ctrl+t"})),
    (r"close (?:(?:this|the|current|that) )*tab", lambda m: ("press_keys", {"keys": "ctrl+w"})),
    (rf"(?:close|quit|exit) (?:the |my |all (?:the |my |of )?)?(?!this\b|that\b|the\b|current\b|all\b|every|windows?\b|tabs?\b|{_THINGS}\b|pc\b|computer\b|laptop\b)"
     r"(.+?)(?: (?:app|application|program|windows?))?(?: (?:now|completely|down))?", lambda m: ("close_app", {"name": m[1]})),
    (r"scroll (up|down)", lambda m: ("scroll", {"direction": m[1].lower()})),
    (r"(?:turn|switch) (on|off) (?:the |my )?(bluetooth|wi-?fi)", lambda m: _wireless(m[2], m[1])),
    (r"(?:turn|switch) (?:the |my )?(bluetooth|wi-?fi) (on|off)", lambda m: _wireless(m[1], m[2])),
    (r"(?:turn|switch) (on|off) (?:the )?dark mode", lambda m: ("dark_mode", {"on": m[1].lower() == "on"})),
    (r"(?:turn|switch) (?:the )?dark mode (on|off)", lambda m: ("dark_mode", {"on": m[1].lower() == "on"})),
    (r"empty (?:the |my )?(?:recycle bin|recycling bin|trash|bin)", lambda m: ("empty_recycle_bin", {})),
    (r"(click|double[ -]click|right[ -]click)(?: here| the mouse| it)?",
     lambda m: ("mouse_click", {"action": m[1].lower().replace(" ", "_").replace("-", "_")})),
    (r"(?:click|tap)(?: on)?(?: the)? (?!here\b|it\b|the\b|on\b)(.+?)(?: button| link| tab)?",
     lambda m: ("click_on", {"name": m[1]})),
    (r"press (?:the )?(.+) button", lambda m: ("click_on", {"name": m[1]})),
    (r"send (?:it|that)", lambda m: ("press_keys", {"keys": "enter"})),
    (r"press (.+)", lambda m: ("press_keys", {"keys": m[1]})),
    (r"(copy|paste|cut|undo|redo|save|select all)(?: (?:this|that|it))?",
     lambda m: ("press_keys", {"keys": {"copy": "ctrl+c", "paste": "ctrl+v", "cut": "ctrl+x", "undo": "ctrl+z",
                                        "redo": "ctrl+y", "save": "ctrl+s", "select all": "ctrl+a"}[m[1].lower()]})),
    (r"lock(?: (?:the|my))?(?: (?:pc|computer|laptop|screen))?", lambda m: ("power", {"action": "lock"})),
    (r"(?:go to sleep|sleep|put (?:the|my) (?:pc|computer|laptop) to sleep)", lambda m: ("power", {"action": "sleep"})),
    (r"(?:shut ?down|turn off|power off)(?: (?:the|my))?(?: (?:pc|computer|laptop))?",
     lambda m: ("power", {"action": "shutdown"})),
    (r"(?:restart|reboot)(?: (?:the|my))?(?: (?:pc|computer|laptop))?", lambda m: ("power", {"action": "restart"})),
    (r"(?:cancel|stop|abort) (?:the )?(?:shut ?down|restart)", lambda m: ("power", {"action": "cancel_shutdown"})),
    (r"(?:what(?:'s| is) the time|what time is it|tell me the time)(?: now)?", lambda m: ("system_info", {"what": "time"})),
    (r"(?:what(?:'s| is) (?:the|today's) date|what day is it)(?: today)?", lambda m: ("system_info", {"what": "date"})),
    (r"(?:what(?:'s| is) (?:the|my) |how much |check (?:the |my )?)?battery(?: level| percentage| do i have| is left)*",
     lambda m: ("system_info", {"what": "battery"})),
    (r"(?:open|launch|start|run) (.+)", _open),
    (r"(youtube|gmail|instagram|netflix|whatsapp|spotify)", _open),  # Just the name.
]
_TEXT_RULES = [(re.compile(p, re.I | re.S), build) for p, build in _TEXT_RULES]
_RULES = [(re.compile(p, re.I), build) for p, build in _RULES]
_JOIN = re.compile(r"\s*(?:[,.;]\s*(?:and\s+)?(?:then\s+)?|\band then\b|\bthen\b|\band\b)\s*", re.I)
_OPENS = {"open_app", "open_website", "open_folder", "open_settings", "web_search"}
_ANYWHERE = _OPENS | {"set_volume", "set_mute", "set_brightness", "switch_wireless", "dark_mode", "finger_control"}
_BEFORE_OPENING = {"close_app", "window_action", "media", "take_screenshot"}  # Afterwards, the new window may not be there yet.
_SEVERAL_STEPS = re.compile(r"\b(and|then|after|before|if|when)\b|[,;]|\. ", re.I)


def has_steps(request: str) -> bool:
    """Does the user ask for one thing after another?"""
    return bool(re.search(rf"\b(?:and|then)\s+(?:then\s+)?{_VERBS}\b", request, re.I))


def parse_steps(text: str) -> list[tuple[str, dict]] | None:
    """Like parse, but also understands "open Edge and open YouTube", as long as every part is clear on its own."""
    known = parse(text)
    if known:
        return [known]
    for join in _JOIN.finditer(text):
        first, rest = parse(text[:join.start()]), clean(text[join.end():])
        if not first or not rest or first[0] not in _ANYWHERE | _BEFORE_OPENING:
            continue
        verb = re.match(r"(?:open|close|launch|start|quit|exit|minimi[sz]e)\b", text, re.I)
        others = parse_steps(rest) if re.match(rf"{_VERBS}\b", rest, re.I) or not verb else parse_steps(f"{verb[0]} {rest}")
        if not others or any(name not in _ANYWHERE | (set() if first[0] in _OPENS else _BEFORE_OPENING) for name, _ in others):
            continue
        name, args = others[0]
        browser = re.fullmatch(_BROWSER, first[1].get("name", ""), re.I) if first[0] == "open_app" else None
        if browser and name in ("open_website", "web_search"):  # One tab in that browser, not two windows.
            return [(name, {**args, "browser": browser[1].lower()}), *others[1:]]
        if first == ("open_website", {"url": "youtube.com"}) and name == "web_search":
            return [(name, {**args, "site": "youtube"}), *others[1:]]
        return [first, *others]
    return None


_HALF_A_NAME = {"microsoft", "visual studio", "visual", "vs", "adobe", "windows", "google play"}  # Several apps start like this.


def parse(text: str) -> tuple[str, dict] | None:
    known = _parse(text)
    return None if known and str(known[1].get("name", "")).lower() in _HALF_A_NAME else known


def _parse(text: str) -> tuple[str, dict] | None:
    text = text.strip()
    numbers = words_to_digits(text)
    for pattern, build in _TEXT_RULES:
        # Dictated text keeps its own wording; only timers need digits.
        match = pattern.fullmatch(numbers if re.search("timer|remind|alarm", pattern.pattern) else text)
        if match:
            return build(match)
    if _SEVERAL_STEPS.search(text):
        return None
    for pattern, build in _RULES:
        match = pattern.fullmatch(numbers)
        if match:
            return build(match)
    return None
