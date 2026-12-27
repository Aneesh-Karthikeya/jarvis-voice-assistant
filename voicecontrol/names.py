"""Clicking by name, without any AI: "open the PCA assignment" is clear if exactly one thing on the screen is called something with PCA.

The names of all links and buttons in the window in front are read while the user is still speaking. That takes a tenth of a second, and then the click
comes at once, instead of two seconds later. Whatever isn't clear beyond doubt is left to the big brain, which looks.
"""
from __future__ import annotations

import difflib
import functools
import re
import time
from dataclasses import dataclass

from . import telugu

_ASKS = re.compile(r"(?:please )?(?:open|click(?: on)?|play|select|choose|press|tap(?: on)?|go to|show(?: me)?|start|watch)(?: on)? (?:up )?(.+)", re.I)
# Words that only say what kind of thing it is, or where. They have to fit nothing.
_PLAIN = set("""the a an this that these those it its my your here there is are in on of to for from by with and at up now please just one ones thing named called titled which has have other
do not does did no yes if so as or and but we he she they him them his our button link tab icon video videos song songs music movie film clip file folder document doc pdf page site website section menu option item list entry row card box post posts story reel short shorts playlist album channel
email mail message chat assignment assignments homework announcement material question quiz class classes classroom course subject unit topic lecture notes screen side top bottom left right middle below above""".split())
# About a place in a list, a time, or a choice between several: that needs eyes.
_NEEDS_EYES = re.compile(r"\b(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|last|next|previous|newest|latest|oldest|recent|cheapest|best|biggest|smallest|longest|shortest|both|all|every|each|any|some|not|except|without|then|after|before|"
                         r"same|another|new|window|\d+(?:st|nd|rd|th))\b", re.I)
_SERIOUS = re.compile(r"\b(?:delete|remove|buy|pay|purchase|order|checkout|send|submit|post|publish|transfer|unsubscribe|subscribe|sign out|log ?out|sign off|leave|block|report|cancel|uninstall|turn in|hand in|confirm|accept|agree|allow)\b", re.I)


# Small helpers beside a thing, named after it: "More options for PCA".
_BESIDE = re.compile(r"^(?:more (?:options|actions)|(?:show |open )?(?:options|actions?|context menu|menu) (?:for|of|menu)|action menu|close|share|save|add|remove|like|dislike|edit|pin|unpin|mute|hide|dismiss|go to channel|watch later|copy link)\b", re.I)


@dataclass(frozen=True)
class Thing:
    name: str
    place: tuple[int, int]  # Its middle on the desktop.
    box: bool = False  # Can something be written into it?
    area: tuple | None = None  # Left, top, right, bottom.
    text: bool = False  # Only words that stand there.


def on_screen(boxes: bool = False, texts: bool = False) -> list[Thing]:
    """Everything in the window in front that can be clicked and has a name. Runs beside the listening, in a thread of its own.
    boxes: with the boxes for text, and which of the things are some. texts: also plain words, and boxes without a name."""
    import comtypes

    from . import controls, winapi
    comtypes.CoInitialize()
    try:
        window = winapi.current_window()
        if window is None:
            return []
        found = []
        for name, element in controls.named_controls(window.hwnd, texts):
            box, kind = element.CachedBoundingRectangle, element.CachedControlType
            if box.right - box.left > 3 and box.bottom - box.top > 3 and (boxes or texts or kind != controls.EDIT):
                found.append(Thing(name, ((box.left + box.right) // 2, (box.top + box.bottom) // 2), (boxes or texts) and kind in (controls.EDIT, controls.COMBO),
                                   (box.left, box.top, box.right, box.bottom) if texts else None, kind == controls.TEXT))
        if not (boxes or texts):
            get_ready(found)
        return found
    except controls.GONE:
        return []
    finally:
        comtypes.CoUninitialize()


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z]+|[0-9]+|[\u0c00-\u0c7f]+", text.lower().replace("'", "").replace("\u2019", ""))


def wanted(request: str) -> list[str]:
    """The words that the name must have: ["pca"] for "open the PCA assignment". Empty if it isn't about a name, or needs eyes."""
    asks = _ASKS.fullmatch(request.strip(" .!?,"))
    if not asks or _NEEDS_EYES.search(asks[1]) or len(asks[1].split()) > 9:
        return []
    return [word for word in _words(asks[1]) if word not in _PLAIN]


_TELUGU_ORDER = re.compile(r"(?!(?:i|we|you|he|she|they|it|is|open|play|click|please)\b)(.+?),? ?\b(open|play|click|select)(?:ed)?,? ?(?:ch[ae](?:h|y|i|e|ck|ek)*i?|chi|g|ge|j|ja[iy]|jee|ji|qi|taye|to (?:ye|e))", re.I)


def in_telugu_order(text: str) -> str:
    """"Time table open jai" is Telugu, టైమ్ టేబుల్ ఓపెన్ చెయ్, even if every word looks English: "open Time table". "" if it isn't that."""
    found = _TELUGU_ORDER.fullmatch(text.strip(" .!?,"))
    if not found or len(found[1].split()) > 7 or re.search(r"\b(?:is|are|was|were|be|been|to|can|will|the)$", found[1], re.I):
        return ""
    what = found[1].replace(",", "")
    return f"{found[2].lower()} {re.sub(r' (?:app|aap|ap|yaap|application)$', '', what, flags=re.I) if found[2].lower() == 'open' else what}"  # "LinkedIn aap open cheyyi".


_VERB_LAST = re.compile(r"(?!(?:please |can you |could you )?(?:open|play|click|select|close|start|stop|turn|switch|put|show|go|press)\b).+\b(?:open|play|click|select|close|on|off)\w?(?:\W+\w+)?\W*", re.I)


def verb_last(text: str) -> bool:
    """Does what was asked come at the end, as in Telugu, whatever was written down there? "Maya mail open tree"."""
    return len(text.split()) <= 9 and bool(_VERB_LAST.fullmatch(text.strip()))


def _in(word: str, name: list[str]) -> bool:
    """Is it one of these words, also if it was heard a little wrong?"""
    if word in name:
        return True
    return len(word) >= 5 and any(len(other) >= 5 and abs(len(other) - len(word)) <= 2 and difflib.SequenceMatcher(None, word, other, autojunk=False).ratio() >= 0.84 for other in name)


def just_a_name(request: str, things: list[Thing]) -> Thing | None:
    """The thing that is called exactly like what was said: "Clear all". Only one may be, and nothing serious."""
    words = _words(request)
    if sum(map(len, words)) < 5 or _SERIOUS.search(request):
        return None
    fitting = {thing.place: thing for thing in things if _words(thing.name) == words}
    return next(iter(fitting.values())) if len(fitting) == 1 else None


def _twice(words: list[str], name: list[str]) -> bool:
    """Is a word that was said twice there twice? "Not to not to", which was "Naatu Naatu", isn't "Do not disturb"."""
    return all(words.count(word) <= name.count(word) for word in set(words) if words.count(word) > 1 and word in name)


def find(request: str, things: list[Thing]) -> Thing | None:
    """The one thing that is meant. None if there is none, more than one, or any doubt."""
    words = wanted(request)
    if not words or not things:
        return None
    if sum(map(len, words)) < 3:  # "Unit 5 notes": the 5 alone would be too little, so the other words have to fit as well.
        words += [word for word in _words(_ASKS.fullmatch(request.strip(" .!?,"))[1]) if word in _PLAIN and len(word) > 3]
        if sum(map(len, words)) < 5:
            return None
    fitting: dict[str, Thing] = {}
    for thing in things:
        name = _words(thing.name)
        if name and not _BESIDE.match(thing.name) and all(_in(word, name) for word in words) and _twice(words, name):
            fitting.setdefault(" ".join(name), thing)  # A picture and its title often have the same name. The first will do.
    if len(fitting) > 1:  # "More options for PCA" beside "PCA": the one that is hardly more than what was said, if it stands out.
        short = sorted(fitting, key=lambda name: len(name.split()))
        said = set(_words(request))
        exact = [name for name in short if not set(name.split()) - said - _PLAIN]
        if len(exact) != 1:
            return None
        fitting = {exact[0]: fitting[exact[0]]}
    if len(fitting) != 1:
        return None
    thing = next(iter(fitting.values()))
    return None if _SERIOUS.search(thing.name) and len(_words(thing.name)) <= 6 else thing  # Those are looked at first, and asked about.


# --- In Telugu, by sound --------------------------------------------------------
# "పీసీఏ అసైన్మెంట్ ఓపెన్ చెయ్యి" has to find "posted a new assignment: PCA". The words are written in Telugu letters, so sounds are compared.

_DO = r"(?:చె|చే|చై|చి|చీ|చయ)\S*"
_DOES = (("open", rf"(?:ఓపెన్|ఓపన్|ఓపెను) ?(?:{_DO})?|తెరువు|తెరవండి|తెరవు"), ("play", rf"(?:ప్లే|ప్లేయ్) ?(?:{_DO})?|(?:పలే|పులే|పే) {_DO}"), ("play", r"(?:(?<=సాంగ్ )|(?<=పాట ))(?:పెట్టు|పెట్టండి)"),
         ("click on", rf"(?:క్లిక్|సెలెక్ట్|ప్రె?ే?స్|ట్యాప్) ?(?:{_DO})?|(?:పీక్|పిక్|ప్లీక్|ప్లిక్|క్లీక్|క్లిప్|లిక్) {_DO}|నొక్కు|నొక్కండి"))
# The same in the order of English, as the ear for Telugu writes it: ప్లే దబిడి దిబిడి.
_FIRST = re.compile(r"(?:\S{1,2} )?(?:(?P<open>ఓ ?పె[నంమ]\S{0,2}|ఓ ?పి[నంమ]\S{0,2})|(?P<play>(?:[ఇఅ]?ప్)?ప్లే[దనవ]?[\u0c41\u0c4d]?|[ఇఅ]?(?:ప్)?ప?పులే|పలే|పిలే|ప్రే)|(?P<click>(?:క్లిక్|క్లీక్|ప్లిక్) ?(?:ఆన్|ఆం)?)) (?:(?:ద|ది|దా|ఎ) )?(.+)")
_FIRST_LATIN = re.compile(r"(?:please )?(open|play|click(?: on)?|select|show(?: me)?) (?:the |an? |my )?(.+)", re.I)
_DOES_IT = re.compile(r"(.{3,40}?) (?:చెయ్యి|చెయి|చేయి|చెయ్|చెయ్యండి|చేయండి|cheyyi|chey|cheyi|chei|chesey|cheyandi|chayi|chayyi|chayee|chain|chains|chahi|chee|jay|j|g)", re.I)  # The last ones are what the ear for English makes of it.
_SONG_AT_END = re.compile(r"(?<=\S)(?: ?సా(?:ం|న|మ|గ)\S{0,3}| (?:s[ao]+n?(?:g[au]?|d|m)?|zahn))$", re.I)
_SONG = re.compile(r"(?<=\s)సా(?:ం|న|మ|గ)\S{0,3}(?= (?:ప్లే|ప్లేయ్|పలే|పులే|పే|పెట్టు|పెట్టండి)(?: |చ|$))")  # సాంగ్, as it gets written down: సాగు, సాన్, సాం.
_LAST = re.compile(r"(.+?) (?:" + "|".join(f"(?P<{verb.split()[0]}{number}>{ways})" for number, (verb, ways) in enumerate(_DOES)) + ")")
_SONG_LATIN = re.compile(r"(?<=\s)(?:s[ao]+n(?:g[au]?|d)?|pa+ta)(?= play\b)", re.I)  # The same in Latin letters: sangu.
_SMALL = set("మీద పైన ని ను ఆ ఈ అది ఇది అనే అని ఉన్న అక్కడ ఇక్కడ కొంచెం నాకు దాని దాన్ని దానిని ఒకసారి ప్లీజ్ ఇప్పుడు అక్కడున్న ఇక్కడున్న meeda mida paina ni nu aa ee adi idi ane koncham naku oka sari okasari ippudu please the a an my this that on of in to from for me with and at up now".split())
_ENDINGS = ("ని", "ను", "నీ", "నే", "మీద")
_LETTERS = dict(zip("abcdefghijklmnopqrstuvwxyz", "ఏ బీ సీ డీ ఈ ఎఫ్ జీ హెచ్ ఐ జే కే ఎల్ ఎం ఎన్ ఓ పీ క్యూ ఆర్ ఎస్ టీ యూ వీ డబ్ల్యూ ఎక్స్ వై జెడ్".split()))
_COUNT = {"1": "వన్", "2": "టూ", "3": "త్రీ", "4": "ఫోర్", "5": "ఫైవ్", "6": "సిక్స్", "7": "సెవెన్", "8": "ఎయిట్", "9": "నైన్", "10": "టెన్", "11": "లెవెన్", "12": "ట్వెల్వ్"}
_EYES = "లేటెస్ట్ న్యూయెస్ట్ ఓల్డెస్ట్ రీసెంట్ బెస్ట్ చీపెస్ట్ బిగ్గెస్ట్".split()  # Choices that need a look at the screen, like "the third one".
_SONGS = set("పాట పాటని పాటను పాటలు సినిమా మూవీ".split())
_MEDIA = ("song", "songs", "video", "videos", "music", "movie", "film", "clip", "trailer", "teaser")  # Said about anything on YouTube, so they don't settle which one.
_KINDS = tuple("""button link icon video videos song songs music movie film clip trailer teaser file folder document page website section menu option item list card post posts story reel short playlist album channel email mail message chat
assignment assignments homework announcement material question quiz class classroom course subject unit topic lecture notes""".split())
_SAME = str.maketrans({"b": "p", "d": "t", "g": "k", "q": "k", "w": "v", "z": "s", "j": "s", "f": "p"})


def _ways(word: str) -> list[str]:
    """The word, and without what Telugu adds to it: ఫైల్‌ని, ఫైలు."""
    word = word.replace("\u0c41\u0c4d", "\u0c4d")
    short = [word[:-len(end)] for end in _ENDINGS if word.endswith(end) and len(word) > len(end) + 2]
    return [word, *short, *(way[:-1] + "\u0c4d" for way in (word, *short) if way.endswith("\u0c41") and len(way) > 3)]


@functools.lru_cache(4096)
def _said(word: str) -> str:
    """How a word sounds, roughly, whichever letters it is written in: రికార్డ్ is "rikart", and so is "record", nearly."""
    if telugu.is_telugu(word):
        sound = telugu.in_latin(word).replace("ch", "s")
    else:
        sound = word
        for letters, sounds in (("eo", "iyo"), ("tion", "shan"), ("sion", "shan"), ("ture", "char"), ("igh", "ai"), ("ck", "k"), ("ph", "f"), ("sch", "sk"), ("ch", "s"), ("sh", "s"), ("th", "t"), ("dh", "d"), ("bh", "b"), ("kh", "k"), ("gh", "g"), ("wh", "v"), ("wr", "r"), ("kn", "n"), ("gn", "n"),
                                ("x", "ks"), ("qu", "kv"), ("ce", "se"), ("ci", "si"), ("cy", "si"), ("c", "k"), ("ge", "je"), ("ee", "i"), ("oo", "u"), ("ou", "au"), ("ea", "i")):
            sound = sound.replace(letters, sounds)
        sound = re.sub(r"(?<=[^aeiou])e$", "", sound)
        sound = re.sub(r"(?<=[^aeiouy])y(?=[^aeiouy])", "ai", sound)  # Python.
        sound = re.sub(r"(?<=[aeiou])[wy](?![aeiou])", "", sound)
    sound = re.sub(r"(?<=[aei])y(?=i)", "", sound)  # మెయిల్.
    sound = re.sub(r"[^a-z0-9]", "", sound.replace("sh", "s").translate(_SAME))
    return re.sub(r"(.)\1+", r"\1", sound)


def _bones(sound: str) -> str:
    """Only what is surest: the consonants. Y and H come and go."""
    return re.sub(r"(.)\1+", r"\1", re.sub(r"[aeiouyh]", "", sound))


@functools.lru_cache(4096)
def _letters(word: str) -> str:
    """PCA as it is spoken: పీసీఏ."""
    return _said("".join(_LETTERS.get(letter, letter) for letter in word))


_SPELLED = None


@functools.lru_cache(4096)
def _is_spelled(word: str) -> bool:
    """Is it letters, spoken one by one, such as GPT?"""
    global _SPELLED
    _SPELLED = _SPELLED or re.compile(rf"(?:{'|'.join(sorted({_said(letter) for letter in _LETTERS.values()}, key=len, reverse=True))}){{3,}}")
    return bool(_SPELLED.fullmatch(_said(word)))


@functools.lru_cache(20000)
def _alike(said: str, name: str, alone: bool = False) -> bool:
    """Does the spoken word sound like this word of a name? alone: nothing else will confirm it, so it has to fit better."""
    if name.isdigit():
        return name in _COUNT and _said(said) == _said(_COUNT[name]) or said == name
    ours, theirs = _said(said), _said(name)
    if ours == theirs and len(ours) > 1:
        return True
    if name.isascii() and name.isalpha() and 2 <= len(name) <= 5 and ours == _letters(name):
        return True
    if min(len(ours), len(theirs)) < 3 or telugu.is_telugu(said) and _is_spelled(said):
        return False
    if (ours.lstrip("yh")[:1] in "aeiou") != (theirs.lstrip("yh")[:1] in "aeiou"):  # Amazon isn't "machine".
        return False
    a, b = _bones(ours), _bones(theirs)
    if a != b and (min(len(a), len(b)) < 5 or abs(len(a) - len(b)) > 2 or len(set(a) & set(b)) < 3):
        return False
    vowels = str.maketrans("eo", "aa")  # In English spelling they say little.
    alike = difflib.SequenceMatcher(None, ours.translate(vowels), theirs.translate(vowels), autojunk=False).ratio()
    if a == b:
        if alone and (ours[-1] in "aeiouy") != (theirs[-1] in "aeiouy"):  # Radhima isn't "redeem".
            return alike >= 0.95
        return alike >= ((0.5, 0.6) if len(a) > 3 else (0.62, 0.8) if len(a) == 3 else (0.74, 0.84))[alone]
    return alike >= 0.8 and difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() >= 0.85


# --- Nearly the same sound ---
_WEIGHT = {**dict.fromkeys("aeiou", 0.3), **dict.fromkeys("yh", 0.2)}  # How much a sound tells. The others count 1.
_CLOSE = {frozenset(pair): cost for pair, cost in (("nm", 0.1), ("lr", 0.5), ("pv", 0.4), ("sk", 0.7), ("st", 0.7), ("tr", 0.7), ("vy", 0.6), ("vu", 0.4), ("iy", 0.1), ("hk", 0.4))}
# How close a name has to be. In 1,400 tries with real mishearings, the right names were at 0.78 or more, and wrong ones below. With so little
# sound that it could easily be another word, only what is nearly the same counts, or a bit less if the kind of thing is right as well.
NEAR, SHORT, NEAR_SHORT, NEAR_RIGHT_KIND, EACH_WORD, APART = 0.78, 4.8, 0.92, 0.8, 0.7, 0.15


_SOUNDS = "abcdefghijklmnopqrstuvwxyz0123456789"
_COST = {one: {other: 0.0 if one == other else 0.15 if one in "aeiou" and other in "aeiou" else _CLOSE.get(frozenset((one, other)), max(_WEIGHT.get(one, 1.0), _WEIGHT.get(other, 1.0))) for other in _SOUNDS} for one in _SOUNDS}


@functools.lru_cache(50000)
def _close(ours: str, theirs: str) -> float:
    """How close two sounds are, from 0 to 1, by what would have to be changed. An M is nearly an N, and vowels say little. 0 if they are far apart."""
    if not ours or not theirs or (ours.lstrip("yh")[:1] in "aeiou") != (theirs.lstrip("yh")[:1] in "aeiou"):
        return 0.0
    whole, weights = max(_much(ours), _much(theirs)), [_WEIGHT.get(other, 1.0) for other in theirs]
    before = [0.0]
    for weight in weights:
        before.append(before[-1] + weight)
    for one in ours:
        costs, alone, left = _COST[one], _WEIGHT.get(one, 1.0), before[0] + _WEIGHT.get(one, 1.0)
        now, least = [left], left
        for at, other in enumerate(theirs):
            change, above, left = before[at] + costs[other], before[at + 1] + alone, left + weights[at]
            left = change if change <= above and change <= left else above if above <= left else left
            now.append(left)
            least = left if left < least else least
        if least > 0.45 * whole:
            return 0.0
        before = now
    return max(0.0, 1 - before[-1] / whole)


@functools.lru_cache(4000)
def _sounds(name: str) -> tuple:
    """The words of a name by sound. Letters such as PCA are spoken one by one."""
    out = []
    for word in re.findall(r"[A-Za-z]+|[0-9]+|[\u0c00-\u0c7f]+", name.replace("'", "").replace("\u2019", "")):
        spelled = word.isascii() and word.isalpha() and 2 <= len(word) <= 5 and (word.isupper() or not re.search("[aeiouy]", word.lower()))
        out.append(_said(_COUNT[word]) if word in _COUNT else _letters(word.lower()) if spelled else _said(word.lower()))
    return tuple(out)


def _much(sound: str) -> float:
    return sum(_WEIGHT.get(one, 1.0) for one in sound)


def _once(sound: str) -> str:
    return re.sub(r"(.)\1+", r"\1", sound)


@functools.lru_cache(20000)
def _traits(sound: str) -> tuple[float, int]:
    """How much a sound tells, and which consonants are in it, to see quickly that two are far apart."""
    return _much(sound), sum(1 << ord(one) - 97 for one in set(_bones(sound).translate(_AKIN)) if one.isalpha())


_AKIN = str.maketrans({"m": "n", "r": "l", "v": "p", "k": "h"})


@functools.lru_cache(4000)
def _parts(name: str, many: int) -> tuple:
    """The words of a name by sound, also up to so many of them written as one."""
    words = _sounds(name)
    return tuple({_once("".join(words[at:at + together])) for together in range(1, many + 1) for at in range(len(words) - together + 1)})


def _best(word: str, parts: tuple) -> float:
    """How close the nearest part of a name is."""
    if word in parts:
        return 1.0
    (much, bones), nearest = _traits(word), 0.0
    for part in parts:
        its, its_bones = _traits(part)
        if min(much, its) >= 0.6 * max(much, its) and 0.65 * max((bones & ~its_bones).bit_count(), (its_bones & ~bones).bit_count()) <= 0.4 * max(much, its):
            nearest = max(nearest, _close(word, part))
    return nearest


def _nearness(said: tuple, name: str) -> float:
    """How near the spoken words are to this name. Every single one has to be there, because the same "trailer" doesn't make it the same film.
    And together they have to fit as well."""
    few = _parts(name, 3)
    single = functools.lru_cache(None)(lambda word: _best(word, few))

    def there(at: int) -> bool:
        """Is every word from here on in the name? Two that aren't there may be one: పై థాన్."""
        return at == len(said) or single(said[at]) >= EACH_WORD and there(at + 1) or at + 1 < len(said) and max(single(said[at]), single(said[at + 1])) < 0.9 and single(_once(said[at] + said[at + 1])) >= EACH_WORD and there(at + 2)
    if not there(0):
        return 0.0
    near = _best(_once("".join(said)), _parts(name, len(said) + 2))
    if len(said) > 1:
        left, each = list(_sounds(name)), []
        for word in sorted(said, key=_much, reverse=True):  # Each word of the name counts only once: "Naatu Naatu" isn't "Mid", twice.
            fit, at = max(((_best(word, (other,)), at) for at, other in enumerate(left)), default=(0.0, -1))
            each.append((fit, _much(word)))
            del left[at:at + 1]
        if min(one for one, _ in each) >= 0.6:
            near = max(near, sum(one * much for one, much in each) / sum(much for _, much in each))
    return near


def _nearest(named: list[str], kinds: list[str], things: list[Thing], elsewhere) -> Thing | None:
    """The thing that sounds nearly like what was said, if nothing else on the screen, and no app or website, comes close."""
    numbers = {word for word in named if word.isdigit()} | {number for word in named for number, spoken in _COUNT.items() if _said(word).rstrip("aeiou") == _said(spoken).rstrip("aeiou") and len(_said(word)) > 1}
    said = tuple("".join(_sounds(_ways(word)[-1])) for word in named)
    much = _much("".join(said))
    if much < 2.4:
        return None
    near: dict[str, tuple[float, Thing]] = {}
    for thing in things:
        name = _words(thing.name)
        if not name or _BESIDE.match(thing.name) or numbers - set(name):
            continue
        near.setdefault(" ".join(name), (_nearness(said, thing.name), thing))
    ranked = sorted(near.values(), key=lambda one: -one[0])
    if not ranked:
        return None
    best, thing = ranked[0]
    told = [_kind(word) for word in kinds]
    confirmed = any(kind and any(_alike(kind, word) for word in _words(thing.name)) for kind in told)
    apps = () if confirmed else elsewhere  # "PCI assignment" isn't the app PC Manager.
    others = [score for score, _ in ranked[1:2]] + [_nearness(said, name) for name in apps if abs(len(_said(name.lower().replace(" ", ""))) - len("".join(said))) <= 3]
    need = NEAR if much >= SHORT else NEAR_RIGHT_KIND if confirmed else NEAR_SHORT
    return thing if best >= need and best - max(others, default=0.0) >= APART else None


@functools.lru_cache(4096)
def _kind(word: str) -> str:
    """Which kind of thing it names, such as "video", or "". It has to fit well: కుర్చీ isn't "course", and హిస్టరీ isn't "story"."""
    for way in _ways(word.lower()):
        ours = _said(way).lstrip("y")
        for kind in _KINDS:
            theirs = _said(kind)
            if ours and ours[0] == theirs[0] and _bones(ours) == _bones(theirs) and (ours[-1] in "aeiouy") == (theirs[-1] in "aeiouy") and _alike(way, kind):
                return kind
    return ""


def _tokens(words: str) -> list[str]:
    """The words, with letters that were written one by one put together: "పీ సీ ఏ" is one."""
    alone, together, out = {_said(letter) for letter in _LETTERS.values()}, "", []
    for word in words.split():
        if telugu.is_telugu(word) and _said(word) in alone:
            together += word
            continue
        out += [together] * bool(together) + [word]
        together = ""
    return out + [together] * bool(together)


def _tidy(words: str) -> str:
    """Telugu as it is spelled, from how it gets written down."""
    words = re.sub(r"(?<!\S)\u0c4d", "", re.sub(r"[\u200b-\u200d.,!?]", "", words).strip())
    words = re.sub(r"[\u0c3e-\u0c4c]+\u0c4d|\u0c4d[\u0c3e-\u0c4c]+", "\u0c4d", words)  # Two signs on one letter: సాగు్.
    words = re.sub(r"[\u0c3e-\u0c4c]+([\u0c3e-\u0c4c])", r"\1", words)
    return _SONG.sub("సాంగ్", re.sub(r"(?<=[^\s])(?<!\u0c4d)(ప్లే|పులే|పలే|ఓపెన్)(?=\s|చ|$)", r" \1", telugu.apart(words)))


def asks_in_telugu(words: str) -> bool:
    """Does it end with "open", "play" or "click" in Telugu? Then it surely wasn't English."""
    return bool(_LAST.fullmatch(_tidy(words)))


def does_it(text: str) -> bool:
    """"Clear all cheyyi", or "Clear all chain", as the ear for English writes it."""
    return bool(_DOES_IT.fullmatch(text.strip(" .!?,"))) and len(text.split()) <= 5


def names_sound(words: str) -> str:
    """How a name sounds as a whole."""
    return _once("".join("".join(_sounds(_ways(word)[-1])) for word in words.split() if word.lower() not in _SMALL))


def find_spoken(words: str, things: list[Thing], elsewhere=()) -> tuple[str, Thing] | None:
    """The one thing on the screen that a Telugu sentence means, whichever letters it is written in, and the request in English. None if there is any doubt: every word has to
    be found in the name, except for what kind of thing it is, and only one name may fit. elsewhere: the names of apps and websites, which go first."""
    words = _tidy(words)
    words = _SONG_LATIN.sub("song", words)
    asks = _LAST.fullmatch(words) or in_telugu_order(words) and _TELUGU_ORDER.fullmatch(words)
    if not asks and things and (does := _DOES_IT.fullmatch(words)):  # "Clear all చెయ్యి": only if one thing is called exactly that.
        from . import commands
        whole = names_sound(does[1])

        def like(name: str) -> float:
            sounds = {_once("".join(_sounds(name))), commands.said_here(name)}
            return 1.0 if whole in sounds else max(_close(whole, sound) for sound in sounds) if _much(whole) >= 3 else 0.0
        scores = {thing.place: (like(thing.name), thing) for thing in things if len(whole) > 2 and len(thing.name) < 40}
        best, second, *_ = [*sorted((score for score, _ in scores.values()), reverse=True), 0.0, 0.0]
        fitting = {place: thing for place, (score, thing) in scores.items() if score == best and not _SERIOUS.search(thing.name)} if best >= 0.86 or best >= 0.77 and best - second >= 0.25 else {}
        return (f"click on {thing.name}", thing) if len(fitting) == 1 and not telugu.which_one(does[1]) and (thing := next(iter(fitting.values()))) else None
    if not asks and things and (first := _FIRST.fullmatch(words) or _FIRST_LATIN.fullmatch(words)):  # Turned round, so that the rest is the same for both.
        latin = first.re is _FIRST_LATIN
        verb = first[1].lower().split()[0] if latin else next(verb for verb in ("open", "play", "click") if first[verb])
        what = first[2] if latin else first[4]
        what = _SONG_AT_END.sub(" song" if latin else " సాంగ్", what) if verb == "play" else what
        asks = re.fullmatch(r"(.+) (open|play|click|select|show)", f"{what} {verb}")
    if not asks or not things:
        return None
    verb = {"click": "click on", "select": "click on", "show": "open"}.get(asks[2], asks[2]) if asks.re is not _LAST and asks.re is not _TELUGU_ORDER else asks[2].lower() if asks.re is _TELUGU_ORDER else next(verb for number, (verb, _) in enumerate(_DOES) if asks[f"{verb.split()[0]}{number}"])
    said = [word for word in _tokens(asks[1]) if word.lower() not in _SMALL]
    if not said or len(said) > 7 or telugu.which_one(asks[1]) or _NEEDS_EYES.search(asks[1]) or any(_said(word) == _said(choice) for word in said for choice in _EYES):
        return None

    def fits(word: str, name, alone=False) -> bool:
        return any(_alike(way, other, alone) for way in _ways(word.lower()) for other in name)

    def all_fit(said: list[str], name: list[str]) -> bool:
        """Every word is in the name, also if two are written as one there, or the other way round: "బుట్టబొమ్మ" and "Butta Bomma"."""
        if not said:
            return True
        return fits(said[0], parts(tuple(name)), len(needed) == 1) and all_fit(said[1:], name) or len(said) > 1 and fits(said[0] + said[1], [word for word in name if len(word) > 5 and not fits(said[0], [word])], True) and all_fit(said[2:], name)

    @functools.lru_cache(None)
    def parts(name: tuple) -> list[str]:
        return [*name, *(a + b for a, b in zip(name, name[1:]) if a.isalpha() and b.isalpha() and len(a + b) > 7)]
    kinds = [word for word in said if word in _SONGS or _kind(word)]  # "Assignment", "video": they may be missing in the name.
    named = [word for word in said if word not in kinds]
    whole = tuple("".join(_sounds(_ways(word)[-1])) for word in named)
    called = {thing.name: thing for thing in things if len("".join(whole)) > 2 and _sounds(thing.name) == whole}  # That is all of its name: "Amma".
    if len(called) == 1 and not _SERIOUS.search(thing := next(iter(called))) and not any(_sounds(name) == whole for name in elsewhere):
        return f"{verb} {thing}", called[thing]
    needed = named if (sum(len(_bones(_said(word.lower()))) for word in named) >= 2 or sum(len(_said(word.lower())) for word in named) >= 4) and not all(fits(word, list(_COUNT)) for word in named) else said if named else []
    if not needed:
        return None
    fitting: dict[str, Thing] = {}
    for thing in things:
        name = _words(thing.name)
        if name and not _BESIDE.match(thing.name) and (all_fit(needed, name) or all_fit(said, name)) and all(sum(fits(word, [other]) for other in name) >= needed.count(word) for word in set(needed) if needed.count(word) > 1):
            fitting.setdefault(" ".join(name), thing)
    whole = {name: thing for name, thing in fitting.items() if all_fit(said, name.split())}
    fitting = whole if len(whole) == 1 and not (kinds and all(word in _SONGS or _kind(word) in _MEDIA for word in kinds)) else fitting
    several = len(fitting) > 1
    if several:  # Then what kind of thing it is decides, or the name that has nothing else in it.
        told = [word for word in kinds if word not in _SONGS and _kind(word) not in _MEDIA]
        closer = {name: thing for name, thing in fitting.items() if told and all_fit(told, name.split())}
        exact = {name: thing for name, thing in fitting.items() if len(name.split()) <= len(needed)}
        fitting = closer if len(closer) == 1 else exact
    if len(fitting) != 1 and several:
        return None
    thing = next(iter(fitting.values())) if fitting else _nearest(needed, kinds, things, elsewhere)
    if not thing or _SERIOUS.search(thing.name) and len(_words(thing.name)) <= 6:
        return None
    if any(all_fit([word for word in said if _kind(word) not in ("page", "website")], _words(name)) for name in elsewhere):
        return None
    return f"{verb} {thing.name}", thing


def get_ready(things: list[Thing]) -> None:
    """Work out how these names sound while the user is still speaking, so that comparing them takes no time later."""
    for thing in things:
        for part in _parts(thing.name, 3):
            _traits(part)
        for word in _words(thing.name):
            _bones(_said(word))


# --- For the big brain: things by name, also on a page that isn't open yet -------

class NotThere(Exception):
    """Nothing is called like that, or more than one thing."""


def called(name: str, things: list[Thing]) -> Thing | None:
    """The thing with this name: exactly, or else the only one whose name begins with it, has it in it, or is nearly the same."""
    meant = _words(name)
    if not meant:
        return None
    named = [(thing, _words(thing.name)) for thing in things]
    whole = " ".join(meant)
    ways = (lambda words: words == meant, lambda words: words[:len(meant)] == meant, lambda words: f" {whole} " in f" {' '.join(words)} ",
            lambda words: len(whole) > 4 and difflib.SequenceMatcher(None, whole, " ".join(words), autojunk=False).ratio() >= 0.86)
    if _SERIOUS.search(name):  # "Send" isn't "Send feedback". Only a shortcut may stand beside it: "Send (Ctrl-Enter)".
        ways = (ways[0], lambda words: words[:len(meant)] == meant and set(words[len(meant):]) <= {"ctrl", "enter", "alt", "shift", "return", "s", "cmd"})
    for way in ways:
        fitting = [thing for thing, words in named if words and way(words)]
        if not fitting:
            continue
        places = {thing.place for thing in fitting}
        if len(places) == 1 or way is ways[0] and len(places) <= 3 and not _SERIOUS.search(name):  # The same button at the top and at the bottom.
            return fitting[0]
        raise NotThere(f"{len(places)} things here are called something with '{name}': " + "; ".join(dict.fromkeys(thing.name[:60] for thing in fitting[:6])))
    return None


def _further(name: str, there: list[tuple[str, int]], typing: bool = False) -> int | None:
    """Which of the things that aren't visible now has this name? Something that can be clicked goes before plain words."""
    from . import controls
    if not _words(name):
        return None
    for only in ((controls.EDIT, controls.COMBO),) if typing else (controls.KINDS, (controls.TEXT,)):
        some = [Thing(called_, (number, 0)) for number, (called_, kind) in enumerate(there) if kind in only and called_]
        try:
            if thing := called(name, some):
                return thing.place[0]
        except NotThere:
            whole = _words(name)
            return next((one.place[0] for one in some if _words(one.name)[:len(whole)] == whole), None)  # The first of them. It is looked at again when it is visible.
    return None


def bring(name: str, typing: bool = False) -> bool:
    """Scroll the window in front to where this is. False if there is nothing like that further up or down."""
    import comtypes

    from . import controls, winapi
    comtypes.CoInitialize()
    try:
        window = winapi.current_window()
        return bool(window) and controls.bring_into_view(window.hwnd, lambda there: _further(name, there, typing))
    except controls.GONE:
        return False
    finally:
        comtypes.CoUninitialize()


def beside(name: str, everything: list[Thing], typing: bool = False) -> Thing | None:
    """For pages that don't say what their boxes are called: the box right of the word "To", or below it. Or simply the word, to click it."""
    meant = _words(name)
    words = [thing for thing in everything if thing.text and _words(thing.name) == meant] or [thing for thing in everything if thing.text and f" {' '.join(meant)} " in f" {' '.join(_words(thing.name))} " and len(_words(thing.name)) <= len(meant) + 2]
    if not meant or not words:
        return None
    if not typing:
        return words[0] if len({thing.place for thing in words}) == 1 else None
    near = []
    for word in words:
        left, top, right, bottom = word.area
        high = max(bottom - top, 1)
        for box in everything:
            if not box.box:
                continue
            x, y, x2, y2 = box.area
            if min(bottom, y2) - max(top, y) > 0.4 * high and x >= right - high:  # In the same line.
                near.append((x - right, box))
            elif min(right, x2) - max(left, x) > 0 and y >= bottom - 0.5 * high:  # Below it.
                near.append((y - bottom + 0.5 * high, box))
        near = [(far, box) for far, box in near if far < 12 * high]
    return min(near, key=lambda one: one[0])[1] if near else None


def wait_for(name: str, look, typing: bool = False, old=(), calm=lambda: None, stopped=lambda: False, opening: bool = False, perhaps: bool = False, bring=None) -> tuple[Thing, list[Thing]]:
    """The thing with this name, as soon as it is there and stands still. look(texts=False) reads what is there now. old is what was there before
    the last click: something that was in the same place then may belong to the page that is just going away, so it only counts once all is calm.
    A page that stands still without it won't get it any more, so he doesn't wait long then. opening: it was only just opened, and may take a while.
    perhaps: it may well be missing. bring(name, typing) scrolls to where it is, if it isn't visible."""
    began = same_since = time.monotonic()
    before, last, seen, calmed, looked, problem = {(thing.name, thing.place) for thing in old}, None, None, not old, None, None
    things: list[Thing] = []
    while not stopped():
        things = look()
        now, all_now = time.monotonic(), {(thing.name, thing.place) for thing in things}
        if all_now != seen:
            seen, same_since = all_now, now
        try:
            found, problem = called(name, [thing for thing in things if thing.box] if typing else things), None
        except NotThere as error:
            found, problem = None, error
        if found and not calmed and (found.name, found.place) in before:
            calm()
            calmed, last = True, None
            continue
        if found and (not old and not opening or last == found):
            return found, things
        last = found
        still, gone = now - same_since, now - began
        if not found and not problem and looked != seen and (not old and not opening or still >= 0.2 and (seen != before or gone > 1)):  # Not by its own name, but perhaps by a word beside it.
            looked = seen
            if thing := beside(name, look(texts=True), typing):
                return thing, things
            if bring and bring(name, typing):  # It is further down. Then it is looked for once more, where it is now.
                bring, looked, old, opening, same_since, began = None, None, (), False, time.monotonic(), time.monotonic()
                calmed = True
                time.sleep(0.25)
                continue
        moved_on = seen != before if old else len(seen) > 12 if opening else gone > (0.4 if perhaps else 1.5)  # Has the new page come?
        if not found and (still > (2.5 if opening else 0.4 if perhaps else 0.9) and moved_on or gone > (9 if opening else 2 if perhaps else 5)):
            break
        time.sleep(0.08)
    there = "; ".join(dict.fromkeys(thing.name[:50] for thing in things if not typing or thing.box))[:700]
    raise problem or NotThere(f"nothing here is called '{name}'" + (f". What is here: {there}" if there else ""))


def still_there(thing: Thing, label: str) -> Thing | None:
    """The same thing where it is now. A page may have moved since its names were read. label: what is called what at the old place."""
    if not label or label in thing.name or thing.name in label:
        return thing
    return next((one for one in on_screen() if one.name == thing.name), None)
