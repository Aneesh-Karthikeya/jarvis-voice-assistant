"""Learns how this one user says things.

If he can't make out a sentence, people say it again. When he understands it then, he knows what the first one was, and remembers how it had sounded to both ears.
The next time it sounds like that, he understands it at once. In the same way he remembers what the big brain has worked out: if the same words led to the same
clicks twice, he does them himself from then on, in a fraction of the time. Only the few words that the ears wrote down are kept, on this PC, and never any sound.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from . import commands, names, phrases
from .settings import APP_DIR

FILE = APP_DIR / "my way of speaking.json"
PRACTICED = APP_DIR / "practice result.txt"
SOON = 12.0  # Seconds in which it has to be said again.
ALIKE, PERHAPS = 0.62, 0.45  # How much both times have to sound alike to be learned at once, or when it happened twice. With "open" it is more, because that alone sounds alike.
SAME = 0.86  # How exactly it has to sound like that again.
LITTLE = 3.0  # So little sound can be anything.
MOST = 150
# Only what does no harm if it was a mistake. Switches aren't among them, because on and off sound alike.
LEARNS = {"open_app", "open_website", "open_folder", "open_settings", "set_volume", "set_mute", "set_brightness", "media", "scroll", "take_screenshot", "window_action", "press_keys", "web_search", "click_named", "system_info"}
_KEYS = {"alt+left", "alt+right", "f5", "f11", "ctrl+t", "ctrl+tab", "ctrl+shift+tab", "ctrl+plus", "ctrl+minus", "space", "ctrl+c"}
_RISKY = re.compile(r"\b(?:delet|remov|send|sent|submit|turn in|pay|buy|order|purchas|log ?out|sign ?out|unsubscrib|uninstall|post|publish|close|quit|shut|empty|format|reset|block|leave)", re.I)
# What these mean is different each time, so the same clicks would be wrong the next time.
_RELATIVE = re.compile(r"\b(?:this|that|these|those|it|its|them|here|there|latest|newest|new|recent|last|first|second|third|fourth|fifth|next|previous|unread|today|tomorrow|yesterday|tonight|now|top|bottom|cheap\w*|best|another|other|random|some|any|which|what|who|"
                       r"whose|how|why|where|when|again|more|same|one|\d+\w*)\b|\?", re.I)
_RELATIVE_TELUGU = {"ఇది", "అది", "ఇవి", "అవి", "ఇక్కడ", "అక్కడ", "ఈ", "ఆ", "కొత్త", "మొదటి", "రెండో", "మూడో", "చివరి", "ఇంకో", "వేరే", "మళ్ళీ", "మళ్లీ", "ఏది", "ఏంటి", "ఏమిటి", "ఎంత", "ఎవరు", "ఎక్కడ", "ఎప్పుడు", "ఎలా", "ఎందుకు", "ఇప్పుడు", "ఈరోజు", "రేపు", "నిన్న", "లేటెస్ట్",
                    "ఫస్ట్", "సెకండ్", "థర్డ్", "ఫోర్త్", "లాస్ట్", "నెక్స్ట్", "న్యూ", "దీన్ని", "దాన్ని", "దిస్", "దట్"}
_OPENS = ("open_app", "open_website", "open_folder", "open_settings")
_WRONG = re.compile(r"(?:no|not? that(?: one)?|wrong|that(?:'s| is) wrong|stop|undo(?: that)?|cancel)", re.I)


class OwnWay:
    def __init__(self, file: Path | None = None, clock=lambda: time.monotonic()):
        self._file, self._clock, self._missed, self._used, self._newest = file or FILE, clock, None, None, None
        try:
            self._kept = [one for one in json.loads(self._file.read_text(encoding="utf-8")) if one["heard"] and (one.get("command") or one.get("steps")) and isinstance(one["times"], int)]
        except (OSError, ValueError, TypeError, KeyError):
            self._kept = []

    def missed(self, *heard: str) -> None:
        """He could make nothing of this. heard: what the ear for English wrote, and the one for Telugu."""
        self._missed = (self._clock(), heard) if any(names._much(sound) >= LITTLE for sound in _sounds(heard)) and all(len(words.split()) <= 8 for words in heard) else None

    def understood(self, command: str, heard: tuple[str, ...], steps: list[tuple[str, dict]]) -> str:
        """This was carried out. If it is what the user had just said before, that is learned. Returns what it had sounded like, or ""."""
        (when, before), self._missed = self._missed or (-1e9, ()), None
        if self._clock() - when > SOON or not steps or not _harmless(command, steps):
            return ""
        now = [*_sounds(heard), commands._sound(command.lower())]
        alike = max((names._close(one, other) for one in _sounds(before) for other in now if names._much(one) >= LITTLE), default=0.0)
        if alike < PERHAPS or self._find(before):
            return ""
        same = next((one for one in self._kept if one.get("command") == command and _fit(one["heard"], before) >= 0.7), None)
        if same:
            same["times"] += 1
        else:
            self._kept = [*self._kept, {"command": command, "heard": list(before), "times": 2 if alike >= (0.75 if command.lower().startswith("open ") else ALIKE) else 1}][-MOST:]
        self._save()
        ready = (same or self._kept[-1])["times"] >= 2
        return next(filter(None, before), "") if ready else ""

    def teach(self, command: str, heard: tuple[str, ...]) -> bool:
        """The user read this command aloud, and this is what the ears made of it. Nobody has to guess what was meant, so once is enough."""
        if not any(names._much(sound) >= LITTLE for sound in _sounds(heard)):
            return False
        self._kept = [one for one in self._kept if not (one.get("command") == command and _fit(one["heard"], heard) >= 0.95)]
        self._kept = [*self._kept, {"command": command, "heard": list(heard), "times": 3}][-MOST:]
        self._save()
        return True

    def known(self, *heard: str) -> str:
        """The command that sounded like this before, or ""."""
        found = self._find(heard)
        self._used = (self._clock(), found) if found else None
        return found["command"] if found else ""

    def _find(self, heard) -> dict | None:
        ranked = sorted(((_fit(one["heard"], heard), number) for number, one in enumerate(self._kept) if one.get("command") and one["times"] >= 2), reverse=True)
        if not ranked or ranked[0][0] < SAME:
            return None
        best = self._kept[ranked[0][1]]
        if any(fit > ranked[0][0] - 0.08 and self._kept[number]["command"] != best["command"] for fit, number in ranked[1:]):
            return None  # Two of them sound like that.
        return best

    # --- What the big brain has worked out ---

    def worked_out(self, heard: tuple[str, ...], steps: list[tuple[str, dict]], app: str, there=()) -> str:
        """The big brain did these steps for what was heard, and they all worked. app: the program that was in front. there: the names on the screen then.
        Returns what it will be from now on, once it is sure, or ""."""
        self._newest = None
        plain = recipe(steps)
        if not plain or not any(heard):
            return ""
        if len(plain) == 1 and (command := _in_a_word(plain[0], there)):  # Said in one word, and heard as something else: "కలాణి యాప్ ఓపెన్ చెయ్యి" was "open claude".
            alike = max((names._close(one, other) for one in _names_in(heard) for other in _names_in((command,)) if names._much(one) >= 2), default=0.0)
            if alike >= PERHAPS and all(len(words.split()) <= 8 for words in heard):
                return self._note({"command": command, "heard": list(heard)}, 2 if alike >= 0.75 else 1, command)
        if any(_RELATIVE.search(words) or set(words.split()) & _RELATIVE_TELUGU for words in heard) or max(len(words.split()) for words in heard) not in range(2, 16):
            return ""
        for one in [one for one in self._kept if one.get("steps") and one["app"] == app and _word_for_word(one["heard"], heard) and one["steps"] != plain]:
            self._kept.remove(one)  # The same words, but something else was right this time. So it depends.
            self._save()
            return ""
        return self._note({"steps": plain, "heard": list(heard), "app": app}, 1, ", ".join(what if kind == "tap" else f"open {next(iter(what.values()), '')}" for kind, what in plain))

    def _note(self, new: dict, times: int, words: str) -> str:
        """Keep it, or count it once more. Returns its words when it is sure for the first time."""
        what = "command" if "command" in new else "steps"
        same = next((one for one in self._kept if one.get(what) == new[what] and one.get("app") == new.get("app") and (_word_for_word(one["heard"], new["heard"]) if what == "steps" else _fit(one["heard"], new["heard"]) >= 0.7)), None)
        before = same["times"] if same else 0
        if same:
            same["times"] += 1
        else:
            same = {**new, "times": times}
            self._kept = [*self._kept, same][-MOST:]
        self._newest = same, before
        self._save()
        return words if before < 2 <= same["times"] else ""

    def take_back(self) -> None:
        """What was just worked out wasn't right after all."""
        (one, before), self._newest = self._newest or (None, 0), None
        if one is None:
            return
        one["times"] = before
        self._kept = [other for other in self._kept if other is not one or before]
        self._save()

    def job(self, app: str, *heard: str) -> dict | None:
        """The steps that these words have led to every time, or None."""
        found = next((one for one in self._kept if one.get("steps") and one["times"] >= 2 and (one["app"] == app or one["steps"][0][0] in _OPENS) and _word_for_word(one["heard"], heard)), None)
        self._used = (self._clock(), found) if found else self._used
        return found

    def failed(self, one: dict) -> None:
        """Something in it isn't there any more, so the big brain has to work it out anew."""
        self._kept = [other for other in self._kept if other is not one]
        self._save()

    def was_wrong(self, request: str) -> bool:
        """Does the user say no to what was just done because of something learned? Then it is forgotten."""
        when, one = self._used or (-1e9, None)
        self._used = None
        if one is None or self._clock() - when > SOON or not _WRONG.fullmatch(request.strip(" .!,")):
            return False
        self._kept = [other for other in self._kept if other is not one]
        self._save()
        return True

    def _save(self) -> None:
        try:
            self._file.write_text(json.dumps(self._kept, ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError:
            pass  # He still knows it until he is closed.


def _sounds(heard) -> list[str]:
    return [commands._heard(words) for words in heard if words]


def _fit(kept, heard) -> float:
    """How much it sounds like that again, to the same ears. One ear alone isn't enough if the other one heard something else."""
    pairs = [(commands._heard(one), commands._heard(other)) for one, other in zip(kept, heard) if one and other]
    pairs = [(one, other) for one, other in pairs if names._much(one) >= 1.5]
    if not any(names._much(one) >= LITTLE for one, _ in pairs):
        return 0.0
    fits = [names._close(one, other) for one, other in pairs]
    return 0.0 if min(fits) < 0.6 else sum(fits) / len(fits)


def recipe(steps: list[tuple[str, dict]]) -> list[list] | None:
    """The steps in a form that can be done again: what was opened, and what was clicked by its name. None if there was anything else, or anything serious."""
    plain = []
    for name, args in steps:
        if name in _OPENS:
            plain.append([name, dict(args)])
            continue
        if name == "work_step" and args.get("kind") == "click":
            args = json.loads(args.get("details") or "{}")
        elif name != "click_named":
            return None
        if not args.get("name"):
            return None
        plain.append(["tap", args["name"]])
    return plain if 1 <= len(plain) <= 5 and not any(_RISKY.search(str(what)) for _, what in plain) else None


def _in_a_word(step: list, there) -> str:
    """The step as a short command, if it is one."""
    kind, what = step
    if kind == "tap":
        return what if what in there and len(what.split()) <= 4 else ""
    name = str(what.get("name") or "")
    if kind == "open_website":
        address = re.sub(r"^https?://(?:www\.)?|/$", "", str(what.get("url") or ""))
        name = next((name for name, url in phrases.SITES.items() if re.sub(r"^https?://(?:www\.)?|/$", "", url) == address), "")
    command = f"open {name}".lower()
    return command if name and phrases.parse_steps(command) else ""


_OPEN_WORDS = re.compile(r"\b(?:open|launch|start|the|app|aap|website|please|chey\w*|cheyyi)\b|(?:ఓపెన్|ఓపెను|యాప్|ఆప్|చెయ్యి|చెయి|చేయి|చెయ్|చేయండి|చెయ్యండి|వెబ్‌సైట్)(?=\s|$)", re.I)


def _names_in(heard) -> list[str]:
    """How the names in it sound, without the "open"."""
    return [commands._heard(rest) for words in heard if (rest := " ".join(_OPEN_WORDS.sub(" ", words).split()))]


def _word_for_word(kept, heard) -> bool:
    """The same words again. One other word in a long sentence can change everything, so each has to sound the same."""
    same = False
    for one, other in zip(kept, heard):
        ours, theirs = ([part for part in re.sub(r"[^\w\s\u0c00-\u0c7f]", " ", words.lower()).split()] for words in (one, other))
        if not ours or not theirs:
            continue
        if len(ours) == len(theirs) and all(a == b or min(names._much(commands._heard(a)), names._much(commands._heard(b))) >= 2 and names._close(commands._heard(a), commands._heard(b)) >= 0.88 for a, b in zip(ours, theirs)):
            same = True
        elif names._close(commands._heard(one), commands._heard(other)) < 0.6:
            return False
    return same


def _harmless(command: str, steps) -> bool:
    return len(command.split()) <= 7 and not _RISKY.search(command) and not re.search(r"\b(?:on|off)\b", command, re.I) and all(
        name in LEARNS and (name != "press_keys" or args.get("keys") in _KEYS) and (name != "click_named" or not _RISKY.search(str(args.get("name", "")))) for name, args in steps)
