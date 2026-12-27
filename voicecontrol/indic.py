"""Understands free speech in Telugu, also mixed with English, and says things in it.

Three models by AI4Bharat (IIT Madras) that run on this PC: one writes down Telugu speech, one translates that to English, and one
translates Jarvis's answers to Telugu. telugu.py still knows the short commands by heart, which is surer for those.
"""
from __future__ import annotations

import os
import re

import numpy as np

from . import telugu
from .settings import TELUGU_DIR

RATE = 16000
SPEECH = TELUGU_DIR / "speech"
LEAD = SPEECH / "lead.npy"  # A few spoken words, see Ear.
SURE = 0.8  # From here on, what the ear wrote is trusted to the letter.
UNSURE = 0.6  # Below this, it listens a second time.
LEAD_WORDS = "నమస్కారం జార్విస్ ఎలా ఉన్నావు"


def installed() -> bool:
    return all((TELUGU_DIR / part).exists() for part in ("speech/model.onnx", "speech/model.onnx_data", "to english/model.bin", "from english/model.bin")) and LEAD.exists()


def make_lead(say) -> None:
    """Prepare the lead-in with a voice: say(text) gives its samples and their rate."""
    samples, rate = say(LEAD_WORDS)
    samples = np.interp(np.arange(0, len(samples) - 1, rate / RATE), np.arange(len(samples)), samples.astype(np.float64))
    loud = np.flatnonzero(np.abs(samples) > 300)
    np.save(LEAD, _level(samples[loud[0]:loud[-1] + 1]))


def _level(samples: np.ndarray) -> np.ndarray:
    return (samples / max(1.0, float(np.abs(samples).max())) * 9000).astype(np.int16)


def _mel_filters(bins=80, size=512) -> np.ndarray:
    def to_mel(hertz):
        return np.where(hertz < 1000, hertz * 3 / 200, 15 + np.log(np.maximum(hertz, 1e-9) / 1000) * 27 / np.log(6.4))

    def to_hertz(mel):
        return np.where(mel < 15, mel * 200 / 3, 1000 * np.exp((mel - 15) * np.log(6.4) / 27))
    edges = to_hertz(np.linspace(to_mel(np.array(0.0)), to_mel(np.array(RATE / 2)), bins + 2))
    tones = np.linspace(0, RATE / 2, size // 2 + 1)
    left, middle, right = edges[:-2, None], edges[1:-1, None], edges[2:, None]
    return (np.maximum(0, np.minimum((tones - left) / (middle - left), (right - tones) / (right - middle))) * 2 / (right - left)).astype(np.float32)


_FILTERS = _mel_filters()
_WINDOW = np.pad(np.hanning(400), 56).astype(np.float32)


def features(audio: np.ndarray) -> np.ndarray:
    """What the speech model listens to: the strength of 80 tones, every 10 ms, computed the way it was trained."""
    samples = audio.astype(np.float32) / 32768
    samples = np.pad(np.concatenate([samples[:1], samples[1:] - 0.97 * samples[:-1]]), 256)
    frames = np.lib.stride_tricks.sliding_window_view(samples, 512)[::160] * _WINDOW
    tones = np.log((np.abs(np.fft.rfft(frames, axis=1)) ** 2) @ _FILTERS.T + 2 ** -24).T.astype(np.float32)
    return ((tones - tones.mean(1, keepdims=True)) / (tones.std(1, ddof=1, keepdims=True) + 1e-5))[None]


class Ear:
    """Writes down Telugu speech, in Telugu letters.

    The model swallows the first word it hears, in 24 of 24 tests. So it first gets to hear a few words of its own, and what it
    writes down for those is cut off by time. With that, the first word was right in 22 of 24.
    """

    def __init__(self):
        import onnxruntime
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads, options.log_severity_level = min(8, os.cpu_count() or 4), 3
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self._model = onnxruntime.InferenceSession(str(SPEECH / "model.onnx"), options, providers=["CPUExecutionProvider"])
        self._pieces = [line.rsplit(" ", 1)[0] for line in (SPEECH / "vocab.txt").read_text(encoding="utf-8").splitlines()]
        self._lead = np.concatenate([np.load(LEAD), np.zeros(3200, np.int16)])
        self.write(np.zeros(RATE, np.int16))  # The first time is slow.

    def write(self, audio: np.ndarray) -> tuple[str, float]:
        """The words, and how sure it is of them, from 0 to 1."""
        words, sure = self._write(audio)
        if sure < UNSURE and len(audio) > 1.5 * RATE and np.abs(audio).max() > 300:  # With another pause before it, a long sentence often comes out right.
            words, sure = max((words, sure), self._write(audio, len(self._lead) - 1600), key=lambda heard: heard[1])
        return words, sure

    def _write(self, audio: np.ndarray, lead: int | None = None) -> tuple[str, float]:
        lead = lead or len(self._lead)
        sound = features(np.concatenate([self._lead[:lead], _level(audio.astype(np.float64)), np.zeros(4000, np.int16)]))
        chances = self._model.run(None, {"audio_signal": sound, "length": np.array([sound.shape[2]], np.int64)})[0][0]
        best, nothing = chances.argmax(1), len(self._pieces) - 1
        start = int(lead / 640) - 2  # One step is 40 ms.
        used = [step for step in range(max(1, start), len(best)) if best[step] != nothing and best[step] != best[step - 1]]
        text = "".join(self._pieces[best[step]] for step in used).replace("▁", " ").replace("<unk>", "")
        sure = float(np.exp(np.mean([chances[step, best[step]] for step in used]))) if used else 0.0
        return telugu.apart(re.sub(r"\s+", " ", text).strip()), sure


class Translator:
    """Between Telugu and English."""

    def __init__(self, to: str):
        import ctranslate2
        import sentencepiece
        folder = TELUGU_DIR / ("to english" if to == "english" else "from english")
        self._to_english = to == "english"
        # On the processor, because for such short texts it takes half as long as the graphics card.
        self._model = ctranslate2.Translator(str(folder), device="cpu", compute_type="int8", intra_threads=6)
        self._spell = sentencepiece.SentencePieceProcessor(model_file=str(folder / "model.SRC"))
        self.translate("నమస్కారం" if self._to_english else "Hello")  # The first time is slow.

    def translate(self, text: str) -> str:
        # The models write every Indian language in one script, Devanagari. The letters are in the same order in both.
        if self._to_english:
            text = "".join(chr(ord(letter) - 0x300) if "\u0c00" <= letter <= "\u0c7f" else letter for letter in text)
        way = ["tel_Telu", "eng_Latn"] if self._to_english else ["eng_Latn", "tel_Telu"]
        found = self._model.translate_batch([way + self._spell.encode(text, out_type=str)], beam_size=3, max_decoding_length=120)
        text = "".join(found[0].hypotheses[0]).replace("▁", " ").strip()
        if self._to_english:
            text = re.sub(r"\s+([.,!?%'])", r"\1", text)
            return re.sub(r"\bskein\b", "screen", re.sub(r"\b([ap]) ?\. ?m ?\.?", r"\1m", text)).strip()
        return "".join(chr(ord(letter) + 0x300) if "\u0900" <= letter <= "\u097f" and letter not in "।॥" else letter for letter in text)


class Telugu:
    """All three together."""

    def __init__(self):
        self.ear, self._to_english, self._from_english = Ear(), Translator("english"), Translator("telugu")

    def hear(self, audio, written=None) -> tuple[str, str, float]:
        """What was said, what it means in English, and how sure that is. written(words, sure) is called before it is translated."""
        words, sure = self.ear.write(audio)
        if written:
            written((words, sure))
        return words, self.meaning(words, sure) if words else "", sure

    def meaning(self, words: str, sure: float = 1.0) -> str:
        """Telugu words in English."""
        if sure >= SURE and (known := telugu.by_heart(words)):  # In the dictionary, so nothing has to be translated.
            return known
        return telugu.in_that_browser(words, self._translated) or self._translated(words)

    def _translated(self, words: str) -> str:
        return up_or_down(words) or keep_song(words, keep_claude(words, keep_time(words, keep_verb(words, keep_language(words, keep_city(words, self._to_english.translate(words)))))))

    def touch(self, quiet) -> None:
        """Bring all three back into memory."""
        self.ear.write(quiet)
        self._to_english.translate("నమస్కారం")
        self._from_english.translate("Hello")

    def say(self, english: str) -> str | None:
        """An answer in Telugu. None if it has a file name or address in it, which would get lost."""
        return None if re.search(r"\w[.\\/@]\w|https?:", english) else self._from_english.translate(english)


# Cities as they are written in Telugu, without their endings. The translator now and then turns one into another: "the weather in
# Hyderabad" became "the weather in New York".
_CITIES = {
    "హైదరాబా": "Hyderabad", "సికింద్రాబా": "Secunderabad", "విజయవాడ": "Vijayawada", "విశాఖపట్న": "Visakhapatnam", "వైజాగ్": "Vizag", "గుంటూరు": "Guntur", "తిరుపతి": "Tirupati", "వరంగల్": "Warangal", "నెల్లూరు": "Nellore",
    "కర్నూలు": "Kurnool", "రాజమండ్రి": "Rajahmundry", "కాకినాడ": "Kakinada", "కడప": "Kadapa", "అనంతపుర": "Anantapur", "ఒంగోలు": "Ongole", "ఏలూరు": "Eluru", "నిజామాబా": "Nizamabad", "కరీంనగర్": "Karimnagar", "ఖమ్మం": "Khammam",
    "అమరావతి": "Amaravati", "శ్రీకాకుళ": "Srikakulam", "చిత్తూరు": "Chittoor", "భీమవర": "Bhimavaram", "బెంగళూరు": "Bengaluru", "బెంగుళూరు": "Bengaluru", "చెన్నై": "Chennai", "ముంబై": "Mumbai", "ముంబయి": "Mumbai", "ఢిల్లీ": "Delhi",
    "కోల్కతా": "Kolkata", "కోల్‌కతా": "Kolkata", "పూణే": "Pune", "పుణె": "Pune", "జలంధర్": "Jalandhar", "చండీగఢ్": "Chandigarh", "లక్నో": "Lucknow", "జైపూర్": "Jaipur", "గోవా": "Goa", "మైసూరు": "Mysuru", "కొచ్చి": "Kochi",
    "లండన్": "London", "న్యూయార్క్": "New York", "దుబాయ్": "Dubai", "సింగపూర్": "Singapore", "అమెరికా": "America"}
_PLACES = re.compile(r"\b(?:" + "|".join(sorted({*_CITIES.values(), "Bangalore", "New Delhi", "Paris", "Tokyo", "India"}, key=len, reverse=True)) + r")\b", re.I)


def keep_city(words: str, english: str) -> str:
    """If a city is named in the Telugu words, it is that one in the English, too."""
    named = [city for telugu, city in _CITIES.items() if telugu in words]
    if len(named) != 1 or re.search(rf"\b{named[0]}\b", english, re.I):
        return english
    return _PLACES.sub(named[0], english, count=1) if _PLACES.search(english) else english


_LANGUAGES = {"తెలుగు": "Telugu", "హిందీ": "Hindi", "తమిళ": "Tamil", "ఇంగ్లీష": "English", "ఆంగ్ల": "English", "కన్నడ": "Kannada", "మలయాళ": "Malayalam"}


def keep_claude(words: str, english: str) -> str:
    """"క్లాడ్ లో పెట్టి", put it into Claude, came back as "in the cloud"."""
    return re.sub(r"\b(?:the )?(?:cloud|clod|clad|claud|clade)s?\b", "Claude", english, flags=re.I) if re.search(r"క్లా[డద]్|క్లోడ్", words) else english


def keep_language(words: str, english: str) -> str:
    """"Telugu songs" came back as "Tamil songs"."""
    named = {name for telugu, name in _LANGUAGES.items() if telugu in words}
    if len(named) != 1 or re.search(rf"\b{next(iter(named))}\b", english, re.I):
        return english
    return re.sub(rf"\b(?:{'|'.join(set(_LANGUAGES.values()))})\b", next(iter(named)), english, count=1, flags=re.I)


_HOURS = {"ఒకటి": 1, "రెండు": 2, "మూడు": 3, "నాలుగు": 4, "ఐదు": 5, "అయిదు": 5, "ఆరు": 6, "ఏడు": 7, "ఎనిమిది": 8, "తొమ్మిది": 9, "పదకొండు": 11, "పన్నెండు": 12, "పది": 10}
_HOUR_NAMES = "one two three four five six seven eight nine ten eleven twelve".split()


_SOUND = re.compile(r"శబ్ద|సౌండ్|వాల్యూ|వాల్యుమ|మోత")
_LIGHT = re.compile(r"వెలుగు|వెలుతురు|బ్రైట్|కాంతి|(?:లైట్|లైటింగ్).*(?:స్క్రీన్|తెర)|(?:స్క్రీన్|తెర).*(?:లైట్|లైటింగ్)")


def up_or_down(words: str) -> str | None:
    """"ఈ శబ్దం చాలా ఎక్కువగా ఉంది తగ్గించు", too loud, turn it down, came back as "make this sound too loud". So the direction is taken from the Telugu itself."""
    down, up = bool(re.search(r"తగ్గి|తగ్గు", words)), bool(re.search(r"పెంచ|పెంచు", words))
    what = "volume" if _SOUND.search(words) else "brightness" if _LIGHT.search(words) else None
    several = re.search(r"\d|చేసి|పెట్టి|తర్వాత|మరియు|శాతం|పర్సెంట్|సగం|ఫుల్|కి (?:తగ్గి|పెంచ)|టీవీ|ఫ్యాన్|(?:పది|ఇరవై|ముప్పై|నలభై|యాభై|అరవై|డెబ్బై|ఎనభై|తొంభై|వంద)", words)
    return f"{what} {'down' if down else 'up'}" if what and down != up and not several and len(words.split()) <= 9 else None


_PART_OF_DAY = re.compile(r"ఉదయ|ఉదయా|పొద్దున|పొద్దు|తెల్లవారు|మధ్యాహ్న|సాయంత్ర|రాత్రి|నైట్|మార్నింగ్|ఈవినింగ్|ఆఫ్టర్నూన్|ఏఎం|పీఎం|ఎ ఎం|పి ఎం")


def keep_time(words: str, english: str) -> str:
    """"ఆరున్నరకి", at half past six, came back as "six", and "ఎనిమిదింపావుకి", at 8:15, as "eight thirty". An alarm at the wrong time is worse than none."""
    if not re.search(r"\bhours?\b|నిమిష", f"{english} {words}", re.I):
        for name, hour in _HOURS.items():
            stem = re.sub("[ుి]$", "", name)
            half, before, after = re.search(rf"(?<![\u0c00-\u0c7f]){stem}[ుి]?న్నర", words), re.search(rf"పావు ?తక్కువ {name}", words), re.search(rf"(?<![\u0c00-\u0c7f]){stem}[ుి]?(?:ం| ) ?పావు", words)
            if not (half or before or after):
                continue
            exact = f"{hour}:30" if half else f"{hour - 1 or 12}:45" if before else f"{hour}:15"
            said = re.compile(rf"\b(?:(?:half past|(?:a )?quarter (?:to|past)) )?(?:{hour}|{_HOUR_NAMES[hour - 1]})\b(?:[: ](?:\d\d|thirty|fifteen|forty[- ]five)\b)?(?: ?o'?clock)?", re.I)
            english = said.sub(exact, english, count=1) if said.search(english) else f"{english.rstrip('.')} at {exact}"
            break
    # The translator adds "pm" out of nothing. Without it, the next time the clock shows that hour is taken.
    return english if _PART_OF_DAY.search(words) else re.sub(r"(\d|\b(?:%s|thirty|fifteen)) ?[ap]\.?m\b\.?" % "|".join(_HOUR_NAMES), r"\1", english, flags=re.I)


_VERBS = {"write": r"(?:రాయి|రాయండి|రాయవా|రాసిపెట్టు|రాసివ్వు)", "draw": r"(?:గీయి|గీయండి|గియ్యి)"}


def keep_verb(words: str, english: str) -> str:
    """"Principal ki leave letter rayi" came back as "Leave letter to principal", without the most important word."""
    for verb, telugu_ in _VERBS.items():
        if re.search(rf"{telugu_}[.!?]?$", words.strip()) and not re.search(r"\b(?:write|draw|circle|mark|make|create|compose|sketch|underline|highlight|put|research|summar)", english, re.I):
            return f"{verb.capitalize()} a {english[:1].lower() + english[1:]}" if not re.match(r"(?:an?|the|my|his|her)\b", english, re.I) else f"{verb.capitalize()} {english[:1].lower() + english[1:]}"
    return english


_A_SONG = re.compile(r"(.+?) (?:సాంగ్|సాంగు|పాట|పాటని|పాటను)(?:(?: (?:ప్లే|పెట్టు|పెట్టండి|పలే|పులే))|ప్లే).*")
_PLAY = re.compile(r"(?:(?:ప్లే|పులే|పిలే|పలే)[ద]? (?:ద )?(?P<after>.+)|(?P<before>.+?)(?:ని|ను)? (?:ప్లే|పులే|పలే) (?:చె|చే|చై|చి)\S*)")
_KIND_OF_SONG = re.compile(r" ?(?:సాంగ్|సాంగు|సాం|సాన్|పాట|పాటని|పాటను|వీడియో|వీడియోని)$")
_NO_NAME = re.compile(r"(?<![\u0c00-\u0c7f])(?:ఈ|ఆ|ఇది|అది|ఇదే|అదే|ఏదైనా|ఏదో|ఏదైన|మంచి|ఒక|ఒకటి|కొన్ని|తెలుగు|హిందీ|ఇంగ్లీష్|తమిళ|సాంగ్|సాంగ్స్|పాట|పాటలు|మ్యూజిక్|వీడియో|వీడియోలు|గేమ్|కొత్త|పాత|లేటెస్ట్|మళ్ళీ|మళ్లీ|ద|థ)(?![\u0c00-\u0c7f])|లో(?:ని|నే)?(?![\u0c00-\u0c7f])")


def song(words: str) -> str:
    """The name of the song in "శ్రీవల్లి సాంగ్ ప్లే చెయ్యి" or "ప్లే శ్రీవల్లి", as it was said. "" if it isn't the name of one. YouTube finds names in Telugu letters."""
    found = _PLAY.fullmatch(re.sub(r"^యూ ?ట్యూబ్[ుా]? ?ల?్?లో(?:ని|నే)? ", "", words.strip(" .!?")))
    name = _KIND_OF_SONG.sub("", (found["after"] or found["before"]).strip()).strip() if found else ""
    if several := re.fullmatch(r"(.+) (?:సాంగ్స్|పాటలు|పాటల్ని|వీడియోలు|వీడియోస్)", name):  # "Songs by Arijit Singh".
        one = song(f"ప్లే {several[1]}")
        return f"{one} songs" if one else ""
    return "" if not name or _NO_NAME.search(name) or _ANOTHER.search(name) or telugu.which_one(name) or len(name) < 4 or len(name.split()) > 6 or re.search(r"[a-z]", name, re.I) else name
_ANOTHER = re.compile(r"నెక్స్ట్|తర్వాత|తరువాత|తదుపరి|ముందు|ప్రీవియస్|వెనక|వెనుక|స్కిప్|మార్చు|వేరే|లాస్ట్|గత")


def keep_song(words: str, english: str) -> str:
    """"కిస్సిక్ సాంగ్ ప్లే చెయ్యి", play the song Kissik, came back as "next song"."""
    if name := song(words):
        return f"play {name}"
    found = _A_SONG.fullmatch(words.strip(" .!?")) if re.search(r"\b(?:next|previous|last)\b", english, re.I) and not _ANOTHER.search(words) else None
    return f"play the song {telugu.in_latin(found[1])}" if found else english


def is_clear(words: str, sure: float) -> bool:
    """Enough to let the AI work out what was meant? A few unsure words can become anything."""
    many = len(words.split())
    if (many >= 3 and sure >= 0.6 or many == 2 and sure >= 0.85) and re.search(r" (?:చెయ్యి|చెయి|చేయి|చెయ్|చెయ్యండి|చేయండి|చేసెయ్|చేసేయ్|పెట్టు|పెట్టండి|నొక్కు|తెరువు|మూసెయ్|ఆపు|తీసెయ్|చూపించు|చెప్పు|రాయి|పంపు|వెతుకు)$", words):
        return True  # It asks for something: "క్లియర్ ఆల్ చెయ్యి". He once ignored that twice.
    return many >= 5 and sure >= 0.65 or many >= 3 and sure >= 0.75 or many == 2 and sure >= 0.9


_YES = re.compile(r"(?:అవును|సరే|ఓకే|చెయ్యి|చేయి|చెయి|చెయ్|చేయండి|కానివ్వు)(?: (?:చెయ్యి|చేయి|చెయి|చెయ్|చేయండి|జార్విస్|బాస్))?")
_NO = re.compile(r"(?:.* )?(?:వద్దు|వద్|కాదు|ఆపు|ఆపేయి|వదిలేయి|వద్దద్దు)(?: .*)?")


def yes_or_no(text: str) -> bool | None:
    """True or False only when the answer is clear."""
    return False if _NO.fullmatch(text) else True if _YES.fullmatch(text) else None
