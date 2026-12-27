"""Routines, memory, help with selected text, and the weather."""
from __future__ import annotations

import json
import re
import struct
import time
import urllib.parse
import urllib.request
from pathlib import Path

from . import quick
from .actions import ActionError, choice, run_tool, short_reply, similarity, text, tool
from .settings import APP_DIR

ROUTINES_FILE = APP_DIR / "routines.json"
MEMORY_FILE = APP_DIR / "memory.json"
MOST_STEPS, MOST_FACTS = 10, 40


def _read(path: Path, empty):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, type(empty)) else empty
    except (OSError, json.JSONDecodeError):
        return empty


def _write(path: Path, data) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


# --- Routines ----------------------------------------------------------------

def _plain(words: str) -> str:
    words = re.sub(r"[^\w\s]", "", words.lower()).strip()
    return re.sub(r"^(?:(?:run|start|begin|activate|turn on|do|my|the)\s+)+|\s+routine$", "", words).strip()


def find_routine(words: str) -> str | None:
    """The name of the routine that these words start, if there is one."""
    routines, wanted = _read(ROUTINES_FILE, {}), _plain(words)
    return next((name for name in routines if wanted and _plain(name) == wanted), None)


@tool("Run one of the user's own routines by name.", {"name": text("Name of the routine")})
def run_routine(ctx, name):
    found = find_routine(name)
    if found is None:
        raise ActionError(f"You don't have a routine called {name}")
    said, was_reading, ctx.in_routine = [], ctx.read_outside_text, True
    for action, args in _read(ROUTINES_FILE, {})[found]["steps"]:
        ctx.read_outside_text = False  # The user wrote these steps, so what an earlier step read can't affect them.
        result = run_tool(action, args, ctx)
        reply = short_reply(action, result)
        if reply:
            said.append(reply)
        if result.startswith("CANCELLED"):
            break
    ctx.read_outside_text, ctx.in_routine = was_reading, False
    return ". ".join(said) or f"{found.capitalize()} is ready"


@tool("Save a routine: several actions that run when the user says its name.",
      {"name": text("What the user will say"), "steps": text("What it should do, in the user's own words")})
def save_routine(ctx, name, steps):
    from . import phrases
    name = name.strip(" \"'.,").lower()
    if not name or len(name.split()) > 6:
        raise ActionError("A routine needs a short name of up to six words")
    if phrases.parse(name) or phrases.is_goodbye(name):
        raise ActionError(f"{name} is already a command, so please pick another name")
    kind, actions = quick.read_plan(ctx.plan(steps), MOST_STEPS)
    if kind != "steps":
        raise ActionError("I couldn't turn that into steps I can do. Try simpler steps, one after another")
    routines = _read(ROUTINES_FILE, {})
    routines[name] = {"said": steps, "steps": actions}
    _write(ROUTINES_FILE, routines)
    return f"Saved. When you say {name}, I'll {quick.describe(actions)}"


@tool("List the user's routines.")
def list_routines(ctx):
    names = list(_read(ROUTINES_FILE, {}))
    return "Your routines are " + ", ".join(names) if names else "You don't have any routines yet"


@tool("Delete one of the user's routines.", {"name": text("Name of the routine")})
def delete_routine(ctx, name):
    routines, found = _read(ROUTINES_FILE, {}), find_routine(name)
    if found is None:
        raise ActionError(f"You don't have a routine called {name}")
    del routines[found]
    _write(ROUTINES_FILE, routines)
    return f"Deleted the routine {found}"


# --- Memory ------------------------------------------------------------------

def facts() -> list[str]:
    return _read(MEMORY_FILE, [])


_COMMON = {"what", "when", "where", "which", "that", "this", "have", "does", "with", "from", "about", "tell", "said", "same", "thing",
           "know", "there", "then", "they", "will", "would", "again", "please", "need", "want", "make", "open", "close", "turn"}


def _stems(words: str) -> set[str]:
    return {word[:5] for word in re.findall(r"\w+", words.lower()) if len(word) > 3 and word not in _COMMON}


def facts_about(question: str) -> list[str]:
    """Only the remembered facts that a question is about, so private things never come up by themselves."""
    if not re.match(r"(?:what|when|where|which|who|how|is|are|do|did|does|can|tell me|remind me)\b", question, re.I):
        return []
    asked = _stems(question)
    return [fact for fact in facts() if asked & _stems(fact)][:5]


@tool("Remember something the user asks you to remember.", {"fact": text("What to remember, in the user's words")})
def remember(ctx, fact):
    known = [old for old in facts() if similarity(old, fact) < 0.85]  # A newer version replaces an old one.
    _write(MEMORY_FILE, [*known, fact.strip()[:200]][-MOST_FACTS:])
    return "I'll remember that"


@tool("Forget something you were asked to remember.", {"about": text("What to forget, or 'everything'")})
def forget(ctx, about):
    known = facts()
    if about.lower().strip(" .") in ("everything", "it all", "all of it"):
        if not known:
            return "There was nothing to forget"
        if not ctx.confirm("Forget everything you asked me to remember"):
            return "Okay, I'll keep it all"
        _write(MEMORY_FILE, [])
        return "I've forgotten everything"
    words = {word for word in re.findall(r"\w+", about.lower()) if len(word) > 2} - {"that", "the", "about", "what", "said", "told", "you"}
    matches = [fact for fact in known if words and words <= set(re.findall(r"\w+", fact.lower()))]
    if not matches:
        raise ActionError(f"I don't have anything saved about {about}")
    _write(MEMORY_FILE, [fact for fact in known if fact not in matches])
    return "Forgotten"


@tool("Say what you were asked to remember.")
def recall(ctx):
    known = facts()
    return "You asked me to remember: " + "; ".join(known[-8:]) if known else "You haven't asked me to remember anything yet"


# --- Help with selected text -------------------------------------------------

REWRITES = {
    "fix": "Correct the spelling, grammar and punctuation. Keep the wording and meaning otherwise.",
    "shorter": "Say it in at most half as many words, plainly. Keep only the point.",
    "formal": "Make it polite and professional.",
    "friendly": "Make it warm and friendly.",
    "simpler": "Say it in simpler words.",
    "translate": "Translate it into {language}.",
}
ANSWERS = {
    "summarize": "Summarize it in one to three short spoken sentences.",
    "explain": "Explain what it means in one to three short, simple spoken sentences.",
}


def _packed_files(paths) -> bytes:
    """Copied files, in the form that Windows wants them back."""
    return struct.pack("<IiiII", 20, 0, 0, 0, 1) + ("\0".join(paths) + "\0\0").encode("utf-16-le")


class _Clipboard:
    """Borrows the clipboard and puts back what the user had on it."""

    def __enter__(self):
        import win32clipboard as board
        import win32con
        self._board, self._con, self._kept = board, win32con, []
        self._open()
        try:
            kind = 0
            while kind := board.EnumClipboardFormats(kind):
                # text, pictures, copied files, formatted text
                if kind in (win32con.CF_UNICODETEXT, win32con.CF_DIB, win32con.CF_HDROP) or kind >= 0xC000:
                    try:
                        data = board.GetClipboardData(kind)
                    except Exception:
                        continue
                    if kind == win32con.CF_HDROP:
                        data = _packed_files(data)
                    if isinstance(data, (str, bytes)):
                        self._kept.append((kind, data))
        finally:
            board.CloseClipboard()
        return self

    def _open(self) -> None:
        for _ in range(20):
            try:
                self._board.OpenClipboard()
                return
            except Exception:
                time.sleep(0.02)  # Another app is using it.
        raise ActionError("Another app is using the clipboard. Please try again")

    def clear(self) -> None:
        self._open()
        try:
            self._board.EmptyClipboard()
        finally:
            self._board.CloseClipboard()

    def put(self, words: str) -> None:
        self._open()
        try:
            self._board.EmptyClipboard()
            self._board.SetClipboardData(self._con.CF_UNICODETEXT, words)
        finally:
            self._board.CloseClipboard()

    def words(self) -> str:
        self._open()
        try:
            if self._board.IsClipboardFormatAvailable(self._con.CF_UNICODETEXT):
                return self._board.GetClipboardData(self._con.CF_UNICODETEXT)
            return ""
        finally:
            self._board.CloseClipboard()

    def __exit__(self, *_):
        self._open()
        try:
            self._board.EmptyClipboard()
            for kind, data in self._kept:
                try:
                    self._board.SetClipboardData(kind, data)
                except Exception:
                    pass
        finally:
            self._board.CloseClipboard()


def _selected(board: _Clipboard) -> str:
    from . import actions
    actions._focus_target()
    board.clear()
    actions._press(["ctrl", "c"])
    for _ in range(12):
        time.sleep(0.05)
        if words := board.words():
            return words.strip()
    return ""


@tool("Work on the text the user has selected: correct, rewrite, translate, summarize, explain or read it aloud.",
      {"how": choice("What to do with it", *REWRITES, *ANSWERS, "read"),
       "language": text("Language to translate into")}, optional=["language"])
def selected_text(ctx, how, language="English"):
    from . import actions
    with _Clipboard() as board:
        words = _selected(board)
        if not words and how in ANSWERS:  # Nothing is selected, so they mean what is on the screen.
            answer = ctx.read_screen(f"What is the main text on the screen? {ANSWERS[how]}")
            if answer:
                return answer
        if not words:
            raise ActionError("Select the text first, then ask me again")
        if len(words) > 6000:
            raise ActionError("That's too much text at once. Select a smaller part")
        if how == "read":
            return words[:1500]
        if how in ANSWERS:
            return ctx.rewrite(words, ANSWERS[how])
        better = ctx.rewrite(words, REWRITES[how].format(language=language))
        if not better:
            raise ActionError("I couldn't rewrite that")
        board.put(better)
        actions._press(["ctrl", "v"])
        time.sleep(0.4)  # Let the app take it before the clipboard goes back.
    return "Done"


# --- Standing wishes -----------------------------------------------------------

WISHES_FILE = APP_DIR / "wishes.json"
MOST_WISHES = 20


def wishes(window_title: str = "", process: str = "") -> list[str]:
    """What the user always wants, and what they want in the app that is in front. Notes for other apps never come up."""
    known, here = _read(WISHES_FILE, {}), f"{window_title} {process}".lower()
    return [*known.get("always", []), *(wish for app, those in known.get("apps", {}).items() if app and re.search(rf"\b{re.escape(app)}\b", here) for wish in those)]


@tool("Keep a standing wish of the user, such as 'always answer in one sentence', or a note for one app, such as 'sign emails with Sam' in Gmail.",
      {"wish": text("What they always want, in their own words"), "app": text("Only for a note about one app: its name")}, optional=["app"])
def standing_wish(ctx, wish, app=""):
    known = _read(WISHES_FILE, {})
    app = re.sub(r"^(?:the|my)\s+|\s+app$", "", (app or "").strip().lower())
    wish = wish.strip(" .\"'")[:200]
    if not wish:
        raise ActionError("What should I always do?")
    those = known.setdefault("apps", {}).setdefault(app, []) if app else known.setdefault("always", [])
    those[:] = [*(old for old in those if similarity(old, wish) < 0.85), wish][-MOST_WISHES:]
    _write(WISHES_FILE, known)
    return f"From now on, in {app.title()}: {wish}" if app else f"From now on: {wish}"


@tool("Say which standing wishes and notes for apps are kept, or drop them.", {"action": choice("What to do", "list", "drop"), "about": text("Which one to drop, or 'all'")}, optional=["about"])
def change_wishes(ctx, action, about="all"):
    known = _read(WISHES_FILE, {})
    every = [*known.get("always", []), *(f"in {app.title()}: {wish}" for app, those in known.get("apps", {}).items() for wish in those)]
    if not every:
        return "You haven't given me any standing wishes"
    if action == "list":
        return "You always want: " + "; ".join(every)
    if about.lower().strip(" .") in ("all", "everything", "all of them", "them all"):
        _write(WISHES_FILE, {})
        return "I've dropped all of them"
    words = {word[:5] for word in re.findall(r"\w+", about.lower()) if len(word) > 2} - {"the", "about", "wish", "that"}

    def stays(wish, app=""):
        return not (words and words <= {word[:5] for word in re.findall(r"\w+", f"{app} {wish}".lower())})
    left = {"always": [wish for wish in known.get("always", []) if stays(wish)], "apps": {app: kept for app, those in known.get("apps", {}).items() if (kept := [wish for wish in those if stays(wish, app)])}}
    if left == {"always": known.get("always", []), "apps": known.get("apps", {})}:
        raise ActionError(f"I don't have a wish about {about}")
    _write(WISHES_FILE, left)
    return "Dropped it"


@tool("Let the AI see only one app, with everything else black, or the whole screen again.", {"app": text("The app's name, or 'everything'")})
def look_only_at(ctx, app):
    from . import screen
    from .actions import find_window
    if app.lower().strip() in ("everything", "all", "the whole screen", "whole screen", "all apps"):
        chosen = ""
    else:
        chosen = find_window(app).process
    ctx.settings.only_app = screen.only_app = chosen
    ctx.settings.save()
    return f"I only see {app} now. Say look at everything when I may see the rest" if chosen else "I can see the whole screen again"


# --- Weather -----------------------------------------------------------------

SKY = {0: "clear", 1: "mostly clear", 2: "partly cloudy", 3: "cloudy", 45: "foggy", 48: "foggy", 51: "light drizzle", 53: "drizzle",
       55: "heavy drizzle", 61: "light rain", 63: "rain", 65: "heavy rain", 66: "freezing rain", 67: "freezing rain", 71: "light snow",
       73: "snow", 75: "heavy snow", 77: "snow", 80: "light showers", 81: "showers", 82: "heavy showers", 85: "snow showers",
       86: "snow showers", 95: "thunderstorms", 96: "thunderstorms with hail", 99: "thunderstorms with hail"}


def _fetch(address: str, **query) -> dict:
    try:
        with urllib.request.urlopen(f"{address}?{urllib.parse.urlencode(query)}", timeout=6) as reply:
            return json.loads(reply.read(200_000))
    except (OSError, json.JSONDecodeError):
        raise ActionError("I couldn't reach the weather service. Check the internet connection") from None


@tool("Get the weather forecast. Uses the internet.",
      {"place": text("City. Leave out for the user's own city."), "day": choice("Which day", "today", "tomorrow")}, optional=["place", "day"])
def weather(ctx, place="", day="today"):
    place = place or ctx.settings.city
    if not place:
        raise ActionError("Tell me your city first, for example: my city is Paris")
    found = _fetch("https://geocoding-api.open-meteo.com/v1/search", name=place, count=1).get("results")
    if not found:
        raise ActionError(f"I couldn't find a place called {place}")
    data = _fetch("https://api.open-meteo.com/v1/forecast", latitude=round(found[0]["latitude"], 2), longitude=round(found[0]["longitude"], 2),
                  current="temperature_2m,weather_code", daily="weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                  timezone="auto", forecast_days=2)
    daily, i = data["daily"], 1 if day == "tomorrow" else 0
    low, high, rain = (round(daily[key][i] or 0) for key in ("temperature_2m_min", "temperature_2m_max", "precipitation_probability_max"))
    sky = SKY.get(daily["weather_code"][i], "mixed")
    now = "" if i else f"It's {round(data['current']['temperature_2m'])} degrees now in {place}. "
    where = f" in {place}" if i else ""
    return (f"{now}{'Tomorrow' if i else 'Today'}{where}: {sky}, {low} to {high} degrees"
            + (f", with a {rain} percent chance of rain" if rain >= 20 else ""))


@tool("Save the user's own city, for the weather.", {"city": text("City")})
def set_city(ctx, city):
    ctx.settings.city = city.strip(" .")
    ctx.settings.save()
    return f"Got it, your city is {ctx.settings.city}"
