"""Common commands by their sound, for an accent that the ear for English gets wrong.

"Battery level" was written down as "Data relayable" by the ear for English, and as దాటరి లేవల్ by the one for Telugu. Neither is a command, but both
together sound like only one of them. So what the two ears wrote is compared with how every common command sounds, and only a clear winner counts.
"""
from __future__ import annotations

import functools
import re

from . import names

# How words are said here, in Telugu letters, because English spelling says little about that.
_SPOKEN = {word: spoken for pair in """open=ఓపెన్ close=క్లోజ్ the=ద this=దిస్ a=ఎ my=మై volume=వాల్యూమ్ up=అప్ down=డౌన్ full=ఫుల్ increase=ఇంక్రీజ్ decrease=డిక్రీజ్ brightness=బ్రైట్‌నెస్ mute=మ్యూట్ unmute=అన్‌మ్యూట్ sound=సౌండ్ turn=టర్న్ on=ఆన్ off=ఆఫ్
bluetooth=బ్లూటూత్ wifi=వైఫై dark=డార్క్ light=లైట్ mode=మోడ్ next=నెక్స్ట్ previous=ప్రీవియస్ song=సాంగ్ pause=పాజ్ play=ప్లే resume=రెజ్యూమ్ music=మ్యూజిక్ video=వీడియో window=విండో minimize=మినిమైజ్ maximize=మాక్సిమైజ్ take=టేక్ screenshot=స్క్రీన్‌షాట్
scroll=స్క్రోల్ go=గో back=బ్యాక్ forward=ఫార్వర్డ్ refresh=రీఫ్రెష్ page=పేజ్ tab=ట్యాబ్ new=న్యూ lock=లాక్ computer=కంప్యూటర్ pc=పీసీ screen=స్క్రీన్ what=వాట్ time=టైమ్ is=ఈజ్ it=ఇట్ date=డేట్ today=టుడే battery=బ్యాటరీ level=లెవెల్ percentage=పర్సెంటేజ్
settings=సెట్టింగ్స్ downloads=డౌన్‌లోడ్స్ documents=డాక్యుమెంట్స్ pictures=పిక్చర్స్ folder=ఫోల్డర్ desktop=డెస్క్‌టాప్ show=షో stop=స్టాప్ listening=లిజనింగ్ chrome=క్రోమ్ google=గూగుల్ edge=ఎడ్జ్ microsoft=మైక్రోసాఫ్ట్ youtube=యూట్యూబ్ whatsapp=వాట్సాప్
spotify=స్పాటిఫై word=వర్డ్ excel=ఎక్సెల్ powerpoint=పవర్‌పాయింట్ notepad=నోట్‌ప్యాడ్ calculator=క్యాలిక్యులేటర్ camera=కెమెరా file=ఫైల్ explorer=ఎక్స్‌ప్లోరర్ gmail=జీమెయిల్ instagram=ఇన్‌స్టాగ్రామ్ facebook=ఫేస్‌బుక్ classroom=క్లాస్‌రూమ్ chatgpt=చాట్‌జీపీటీ
claude=క్లాడ్ paint=పెయింట్ telegram=టెలిగ్రామ్ netflix=నెట్‌ఫ్లిక్స్ amazon=అమెజాన్ flipkart=ఫ్లిప్‌కార్ట్ maps=మ్యాప్స్ linkedin=లింక్డ్‌ఇన్ github=గిట్‌హబ్ task=టాస్క్ manager=మేనేజర్ store=స్టోర్ photos=ఫోటోస్ code=కోడ్ vs=వీఎస్
zoom=జూమ్ in=ఇన్ out=అవుట్ louder=లౌడర్ zero=జీరో ten=టెన్ twenty=ట్వెంటీ thirty=థర్టీ forty=ఫార్టీ fifty=ఫిఫ్టీ sixty=సిక్స్టీ seventy=సెవెంటీ eighty=ఎయిటీ ninety=నైంటీ hundred=హండ్రెడ్ copy=కాపీ paste=పేస్ట్ undo=అన్‌డూ
clear=క్లియర్ all=ఆల్ save=సేవ్ download=డౌన్‌లోడ్ share=షేర్ edit=ఎడిట్ done=డన్ cancel=క్యాన్సిల్ select=సెలెక్ట్ search=సెర్చ్ home=హోమ్ reply=రిప్లై like=లైక్ skip=స్కిప్ ad=యాడ్ ads=యాడ్స్ login=లాగిన్ update=అప్‌డేట్ install=ఇన్‌స్టాల్ apply=అప్లై
view=వ్యూ more=మోర్ filter=ఫిల్టర్ sort=సార్ట్ print=ప్రింట్ upload=అప్‌లోడ్ expand=ఎక్స్‌పాండ్ dismiss=డిస్మిస్ continue=కంటిన్యూ start=స్టార్ట్ retry=రీట్రై
one=వన్ two=టూ three=త్రీ four=ఫోర్ five=ఫైవ్ fifteen=ఫిఫ్టీన్ minutes=మినిట్స్ minute=మినిట్ set=సెట్ timer=టైమర్ for=ఫర్""".split() for word, spoken in [pair.split("=")]}
_APPS = ("chrome", "google chrome", "edge", "microsoft edge", "whatsapp", "spotify", "word", "excel", "powerpoint", "notepad", "calculator", "camera", "paint", "telegram", "task manager", "vs code", "claude")
_SITES = ("youtube", "gmail", "google", "instagram", "facebook", "google classroom", "chatgpt", "netflix", "amazon", "flipkart", "google maps", "linkedin", "github", "whatsapp web")
_FIXED = """volume up;volume down;increase the volume;decrease the volume;full volume;mute;unmute;mute the sound;increase the brightness;decrease the brightness;brightness up;brightness down;full brightness
turn on bluetooth;turn off bluetooth;turn on wifi;turn off wifi;turn on dark mode;turn off dark mode;next song;previous song;pause the music;pause the song;play the music;pause the video;pause;resume;next video
minimize this window;maximize this window;close this window;close the window;minimize the window;close the tab;close this tab;new tab;open a new tab;next tab;previous tab;take a screenshot;scroll down;scroll up;go back;go forward;refresh the page;refresh this page;refresh
lock my computer;lock the computer;lock the screen;what time is it;what is the time;what is the date today;battery level;battery percentage;open settings;open downloads;open my downloads folder;open the downloads folder;open documents;open my documents folder;open pictures
show desktop;show the desktop;stop listening;zoom in;zoom out;copy;paste;undo""".replace("\n", ";").split(";")
_TENS = "ten twenty thirty forty fifty sixty seventy eighty ninety hundred".split()
_FEW = "two three five ten fifteen twenty thirty".split()
_MUTE = {"mew", "mewt", "newt", "mutey", "mule", "mewed"}  # What becomes of this one short word.
SHORT = 3.0  # So little sound can be anything.
WORD = 0.6  # How well each longer word of a command has to fit.


def said_here(name: str) -> str:
    """How the name of a button sounds here."""
    return _sound(" ".join(re.findall(r"[a-z]+|\d+|[\u0c00-\u0c7f]+", name.lower())))


def _sound(phrase: str) -> str:
    return names._once("".join(names._said(_SPOKEN.get(word, word)) for word in phrase.split()))


_installed: tuple[str, ...] = ()


def know_apps(apps: list[str]) -> None:
    """The apps on this PC can be opened and closed by their sound as well. Names that nobody would say are left out."""
    global _installed
    from . import phrases
    plain = [re.sub(r"\s*\(.*?\)|[\u00ae\u2122\u00a9]|\b\d[\d.]*\b", "", name).strip().lower() for name in apps]
    fitting = {name for name in plain if re.fullmatch(r"[a-z][a-z+&'. -]{2,}", name) and len(name.split()) <= 3 and names._much(_sound(name)) >= SHORT
               and not re.search(r"\b(?:uninstall|help|documentation|readme|release|notes|faqs?|manual|website|prompt|tools?|settings?|license|update|setup|support|services?|diagnostics?|for|about|jarvis|windows|registry|recovery|read me|get started|family|click to do|sample|installer|manuals|docs)\b", name)}
    _installed = tuple(sorted(name for name in fitting - {*_APPS, *_SITES} if phrases.parse_steps(f"open {name}")))
    catalog.cache_clear()
    _meanings.cache_clear()


@functools.lru_cache(1)
def catalog() -> tuple[tuple[str, str], ...]:
    """(command, its sound) for all of them."""
    all_of_them = [*_FIXED, *(f"open {name}" for name in (*_APPS, *_SITES)), *(f"close {name}" for name in _APPS), *(f"open {name}" for name in _installed), *(f"volume {level}" for level in _TENS), *(f"brightness {level}" for level in _TENS),
                   *(f"set the volume to {level}" for level in _TENS), *(f"set a timer for {number} minutes" for number in _FEW)]
    return tuple((command, _sound(command)) for command in dict.fromkeys(all_of_them))


@functools.lru_cache(1)
def _meanings() -> dict[str, str]:
    from . import phrases
    return {command: str(phrases.parse_steps(command) or command) for command, _ in catalog()}


def _number(word: str) -> str:
    """45 as it is said."""
    if not word.isdigit() or not 0 < int(word) <= 100:
        return word
    tens, ones = divmod(int(word), 10)
    small = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
    return small[int(word)] if int(word) < 20 else " ".join([_TENS[tens - 1], *([small[ones]] if ones else [])])


_APP = r"(?: (?:యాప్|ఆప్|అప్లికేషన్|వెబ్‌?సైట్|app|aap|ap|application|website))?"
_IN_TELUGU = re.compile(rf"(.+?){_APP}(?:ని|ను)? (?:(?P<open>ఓపెన్|ఓపన్|ఓపెను|పెన్|open)|(?P<close>క్లోజ్|క్లోస్|close)) (?:చె|చే|చై|చి|chey|chei|che|chay|ch)\S*|(.+?){_APP}(?:ని|ను)? (?P<opens>తెరువు|తెరవండి)", re.I)


def in_telugu(words: str) -> str:
    """"లింక్డ్ ఇన్ యాప్ ఓపెన్ చెయ్యి" is "open linkedin": any app on this PC and any known website, by its sound."""
    words = re.sub(r"(?<=\S{4})(?:యాప్|ఆప్)(?=\s)", " యాప్", re.sub(r"[.,!?\u200b-\u200d]", "", words).strip())  # లింటెయిన్యాప్ is "LinkedIn app".
    found = _IN_TELUGU.fullmatch(words)
    heard = names.names_sound(names._tidy(found[1] or found[4])) if found else ""
    said = (found[1] or found[4]).split() if found else []
    if names._much(heard) < 1.9 or len(said) > 3 or any(names._kind(word) or re.fullmatch(r"\S*(?:లో|లోని)|కాదు|వద్దు|అన్ని|అన్నీ|మొత్తం|lo|kadu|anni|all", word) for word in said):  # "Amazon mail" is a mail, and "in Chrome" has rules of its own.
        return ""
    known = {name: _sound(name) for name in (*_APPS, *_SITES, *_installed)}
    ranked = sorted(((max(names._close(heard, sound), 0.95 * _somewhere(sound, heard) if names._much(sound) >= 3.5 and names._much(heard) <= 1.5 * names._much(sound) else 0.0), name) for name, sound in known.items()), reverse=True)  # Also with a stray sound before or after it.
    (near, name), (next_near, other) = ranked[0], ranked[1]
    enough = near >= (0.86 if found["close"] else 0.8 if names._much(heard) >= 3 else 0.9) and (near - next_near >= 0.08 or other in name or name in other)
    if not enough and not found["close"] and names._much(heard) >= 3:  # Not so near, but nothing else comes near it at all. With the word app, it can only be one.
        (near, name), (next_near, _) = sorted(((names._close(heard, sound), name) for name, sound in known.items()), reverse=True)[:2]  # As a whole, not somewhere in it.
        enough = near >= 0.7 and near - next_near >= (0.14 if re.search(r"\s(?:యాప్|ఆప్|అప్లికేషన్|app|aap|ap)(?=\s)", words, re.I) else 0.3)
    if not enough:
        return ""
    return f"{'close' if found['close'] else 'open'} {name}"


def agree(one: str, other: str) -> bool:
    """Did both ears hear the same sounds, whatever they made of them?"""
    ours, theirs = _heard(one), _heard(other)
    return names._much(ours) >= 2 and names._close(ours, theirs) >= 0.8


def _heard(words: str) -> str:
    """How it sounded to one ear. Said again and again, it counts once."""
    words = re.sub(r"[^\w\s\u0c00-\u0c7f]", " ", words)
    if not words.isascii() and not re.search(r"[\u0c00-\u0c7f]", words):  # Written in the letters of yet another language.
        return ""
    words = re.sub(r"\b(.{4,}?)(?:\s+\1\b)+", r"\1", " ".join(words.split()), flags=re.I)
    words = re.sub(r"^(?:go ?b(?:ia|yan?|ya[ck]*|iac?k?|ack?|aa?)|గో ?బ్య\S*)$", "go back", words, flags=re.I)
    words = re.sub(r"^(?:oo?p[ie]m|open|ఓపె\S*) (?:note|నోట్) ?(?:pad|here|yard|talk|tag|tack|pat|bad|pack|yeah?|యా\S*|ట్యా\S*|ప్యా\S*)$", "open notepad", words, flags=re.I)
    words = re.sub(r"^(?:oo?p[ie]m|open|ఓపె\S*) (?:edi|eddy|eddie|edj|edge|ఎడి|ఎడ|ఎడ్జి?)$", "open edge", words, flags=re.I)
    words = re.sub(r"^(?:oo?p[ie]m|w[oa]rp(?:ing?|en)?(?: and| in the| with)?|v?op[ie]m|vop(?:ing|en|im)?|woping)\b(?= )", "open", words, flags=re.I)  # That is how "open" comes out.
    return names._once("".join(names._said(_SPOKEN.get(word, word)) for part in words.split() for word in _number(part.lower()).split()))


def _name_fits(command: str, sounds: list[str]) -> bool:
    """In "open Amazon", most is the "open". What is opened has to fit by itself as well: "open Amma chat" isn't that."""
    verb, _, name = command.partition(" ")
    if verb not in ("open", "close") or name in ("settings", "the tab", "this tab", "the window", "this window"):
        return True
    wanted, verb = _sound(name), _sound(verb)
    return max(max((names._close(sound[at:], wanted) for at in range(max(0, len(verb) - 3), min(len(verb) + 3, len(sound)))), default=0.0) for sound in sounds) >= 0.78


@functools.lru_cache(4096)
def _somewhere(word: str, sound: str) -> float:
    """How well this word fits the best place in what was heard."""
    return max((names._close(word, sound[at:at + size]) for size in range(max(2, len(word) - 2), len(word) + 3) for at in range(max(1, len(sound) - size + 1))), default=0.0)


def _every_word_fits(command: str, sounds: list[str]) -> bool:
    """"Summarize this page" sounds a lot like "refresh this page", except for the word that matters."""
    words = [word for word in map(_sound, command.split()) if names._much(word) >= 1.9]
    return all(max(_somewhere(word, sound) for sound in sounds) >= WORD for word in words)


def nearest(*hearings: str) -> tuple[str, float, float]:
    """(the command that fits best, how well from 0 to 1, how much worse the next one with another meaning fits)."""
    sounds = [sound for sound in map(_heard, hearings) if names._much(sound) >= 1.0]
    if not sounds:
        return "", 0.0, 0.0
    scores = []
    for command, sound in catalog():
        each = sorted((names._close(heard, sound) for heard in sounds), reverse=True)
        scores.append((each[0] if len(each) == 1 else 0.65 * each[0] + 0.35 * each[1], command))
    scores.sort(reverse=True)
    best, command = scores[0]
    meaning = _meanings()[command]
    return command, best, best - next((score for score, other in scores if _meanings()[other] != meaning), 0.0)


_AND = re.compile(r"[.,]?\s+(?:and then|and|then|అండ్?|ఎండ్?|ఆండ్?)\s+|[.,]\s+(?=(?:oo?p[ie]m|open|close|play|ఓపె\S*|క్లోజ్) )", re.I)


def several(*hearings: str) -> str:
    """Two or three commands in one sentence, each of them sure: "Oopim, Edi, and Oopim, YouTube" is "open edge and open youtube"."""
    split = [_AND.split(words.strip()) for words in hearings if words]
    counts = [len(parts) for parts in split if 2 <= len(parts) <= 3]
    if not counts:
        return ""
    same = [parts for parts in split if len(parts) == max(counts)]
    found = [certain(*(parts[at] for parts in same)) for at in range(max(counts))]
    return " and ".join(found) if all(found) else ""


def _way(words: str) -> str:
    """on or off, whichever was said, in either writing."""
    said = {re.sub(r"[్ు]$", "", word) for word in re.sub(r"[^\w\s\u0c00-\u0c7f]", " ", words.lower()).split()}
    on, off = bool(said & {"on", "ఆన", "ఆాన"}), bool(said & {"off", "of", "ఆఫ", "ఆప", "ఆఫ్ఫ"})
    return "" if on == off else "on" if on else "off"


def switches(request: str) -> bool:
    """Is it one of those where a single sound turns it into the opposite?"""
    return bool(re.match(r"(?:turn|switch|put) .*\b(?:on|off)\b", request, re.I)) and len(request.split()) <= 7


def other_way(one: str, other: str) -> bool:
    """Did one ear hear on, and the other one off?"""
    return bool(_way(one) and _way(other)) and _way(one) != _way(other)


def _said_so(command: str, hearings) -> bool:
    """Did one of the ears write down this very command?"""
    from . import phrases
    return any(words and words.isascii() and str(phrases.parse_steps(re.sub(r"[^\w\s]", "", words).strip().lower())) == _meanings()[command] for words in hearings)


def certain(*hearings: str) -> str:
    """The command that these surely were, or ""."""
    if any(re.sub(r"\W", "", words).lower() in _MUTE or re.fullmatch(r"m(?:ute|ewt?) (?:g|j|gee|ji|jay|jey|che|chey|chay|chai|say)", words.strip(" .,!").lower()) for words in hearings) and all(len(words.split()) <= 2 for words in hearings):
        return "mute"
    command, near, apart = nearest(*hearings)
    sounds = [sound for sound in map(_heard, hearings) if sound]
    if not command or not _name_fits(command, sounds) or not _every_word_fits(command, sounds) or names._much(_sound(command)) < SHORT and near < 0.9:
        return ""
    closes = command.startswith(("close", "lock", "turn off"))  # A wrong guess mustn't close anything.
    if not closes and near >= 0.6 and (apart >= 0.1 or near >= 0.8) and len(sounds) > 1 and _said_so(command, hearings):  # One ear got it word for word, and the other one heard something like it.
        return command
    limits = ((0.8, 0.1), (0.72, 0.2)) if closes else ((0.8, 0.06), (0.74, 0.07)) if command.startswith("open") else ((0.74, 0.06), (0.66, 0.11))  # In 400 other sentences, nothing else came this close.
    return command if any(near >= close and apart >= lead for close, lead in limits) else ""
