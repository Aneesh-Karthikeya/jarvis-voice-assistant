"""The background worker: waits for a command, understands it, acts and replies.

One thread owns the microphone, the AI and the actions. The window talks to it
through a queue, and it reports back through emit(event, **data).

The wake word or the shortcut starts a conversation. Until it ends, every command
is heard without the wake word. It ends when the user says "stop listening", clicks
Stop, or gives no command for settings.keep_listening_seconds.
"""
from __future__ import annotations

import json
import os
import queue
import re
import threading
import time
import winsound
from collections import deque
from concurrent.futures import Future, ThreadPoolExecutor

import numpy as np

from . import assist, attention, bigbrain, bridge, claude, claudebrain, commands, everyday, extras, guide, hands, indic, ink, live, names, ownway, sounds, phrases, quick, screen, speech, startup, system, telugu, watching, webcam, winapi
from .actions import SETTINGS_PAGES, ActionError, _helper, exact_place, exactly_one, find_app, find_window, normalize_keys, run_tool, short_reply, similarity, wait_for_opening, warm_up
from .jobs import Jobs, about_jobs, while_working
from .settings import Settings
from .voiceprint import ROUGHLY

FIRST_WAIT = 6  # Seconds to wait for a command when conversations are turned off.
ENGLISH = 0.6  # Sounds less like English than this? Then it may be Telugu.
CLEAR_ENOUGH = -0.3  # A sensible sentence heard with more than this is worth thinking about at once.
NAMED = 0.22  # Seconds he waits after a clear name, for more to come. If it comes later, it is the next command, and nothing of it is lost.
UNSURE = -0.45  # A command heard with less confidence than this is checked, even if it makes sense.
CALL_PAUSE = 0.5  # After "Hey Jarvis", how long to wait for a command before answering "Yes, Boss?"
# Actions whose phrases are complete as soon as they make sense. Free text, such as what to type or search
# for, is not in here, because the user may only be pausing in the middle of it.
COMPLETE = {"set_volume", "set_mute", "set_brightness", "media", "take_screenshot", "window_action", "close_app",
            "open_app", "open_website", "open_folder", "open_settings", "open_item", "scroll", "press_keys",
            "switch_wireless", "dark_mode", "system_info", "folder_info", "finger_control", "arrange_window", "sound_output", "microphone", "airplane_mode", "read_clipboard", "pointer_speed", "private_window"}
FREE_TEXT = {"type_text", "take_note", "web_search", "set_timer", "weather", "forget", "set_city", "selected_text",
             "organize_file", "install_app", "uninstall_app", "force_close", "set_alarm", "zip_files", "create_file", "set_wallpaper", "connect_wifi", "find_on_page", "close_windows"}  # People often pause in the middle of these.
# Other single words, such as "close", may be the start of something longer.
COMPLETE_WORDS = {"again", "more", "less", "mute", "unmute", "pause", "play", "resume", "next", "skip", "louder", "quieter", "copy", "paste", "undo"}


# Done on the side while a longer job runs, because they don't touch the screen.
ASIDE = {"set_volume", "set_mute", "set_brightness", "media", "set_timer", "set_alarm", "weather", "system_info", "take_note", "microphone", "sound_output"}
REVIEW = 2.0  # Seconds that he shows what he is about to send in a longer job, before he sends it.
REPEATS = 60  # For so many seconds, "again" and "a bit more" are about the last thing he did.
# Keys that may be pressed again, and the ones that undo them.
_KEYS_BACK = {"ctrl+plus": "ctrl+minus", "ctrl+minus": "ctrl+plus", "ctrl+tab": "ctrl+shift+tab", "ctrl+shift+tab": "ctrl+tab", "alt+left": "alt+right", "alt+right": "alt+left",
              "page_down": "page_up", "page_up": "page_down", "down": "up", "up": "down", "left": "right", "right": "left"}


def once_more(name: str, args: dict, way: str, little: bool) -> tuple[str, dict] | None:
    """The last action again, more of it, or a bit back. None if it isn't one that can be repeated without harm."""
    back = way == "less"
    if name in ("set_volume", "set_brightness"):
        step = args.get("change") or 10
        step = max(5, abs(step) // 2) * (1 if step > 0 else -1) if little else step
        return name, {"change": -step if back else step}
    if name == "scroll":
        amount = args.get("amount") or 5
        direction = {"up": "down", "down": "up"}[args["direction"]] if back else args["direction"]
        return name, {"direction": direction, "amount": max(2, round(amount / 2)) if little or back else amount}
    if name == "pointer_speed":
        return name, {"faster": args["faster"] != back}
    if name == "press_keys" and (keys := normalize_keys(args["keys"])) in _KEYS_BACK:
        return name, {"keys": _KEYS_BACK[keys] if back else keys}
    if name == "media" and args["action"] in ("next", "previous") and way == "again":
        return name, dict(args)
    return None


TELUGU_SENTENCES = [  # The same in Telugu, because a voice sounds different in another language.
    "YouTube open chesi Telugu songs play cheyyi",
    "Volume koncham tagginchu, tarvata next song play cheyyi",
    "Repu weather ela untundi, battery enta undi",
    "Ee window close chesi, Chrome open cheyyi",
    "Aidu nimishalaku timer pettu, screenshot teesuko",
]
# What a voice may do in Telugu that only roughly matches, until it has been learned in Telugu.
FOR_ROUGH_MATCHES = {"set_volume", "set_mute", "set_brightness", "media", "take_screenshot", "open_app", "open_website", "open_folder", "web_search", "close_app",
                     "window_action", "scroll", "dark_mode", "system_info", "folder_info", "set_timer", "weather", "finger_control", "press_keys", "arrange_window", "set_alarm"}


def _may_be_a_name(steps: list | None) -> bool:
    """Can a request with these steps also mean something on the screen? "Play Srivalli" is there, or else on YouTube."""
    return not steps or steps[0][0] in ("open_app", "click_on") or bool(steps[0][1].get("play")) or steps[0][0] == "press_keys" and not _are_keys(steps[0][1].get("keys", ""))


def _are_keys(keys: str) -> bool:
    """"Press Clear all" is about a button."""
    from pynput.keyboard import Key
    parts = normalize_keys(keys).split("+")
    return all(len(part) == 1 or part in ("ctrl", "alt", "shift", "win", "plus", "minus") or hasattr(Key, part) for part in parts)


class TalkingAgain(Exception):
    """The user only paused for a moment, so what was said so far isn't worth more thought."""


def repeats(text: str) -> bool:
    """Is it the same few words again and again? The speech model writes that when it can't make out the sound."""
    words = re.findall(r"\w+", text.lower())
    return len(words) > 2 and len(set(words)) <= len(words) / 3 or len(words) > 7 and len(set(words)) <= len(words) / 2


def stutters(text: str) -> bool:
    """Is the same said twice in a row, as in "Volume 1, Volume 1, Vol"?"""
    parts = [part.strip().lower() for part in re.split(r"[,.;]", text) if part.strip()]
    return any(one.startswith(other) or other.startswith(one) for one, other in zip(parts, parts[1:]))


def is_complete(request: str) -> bool:
    """Is this surely the whole command, so there is no need to wait and see if more is coming?"""
    if extras.find_routine(request):
        return True
    if len(request.split()) == 1:
        return request.lower() in COMPLETE_WORDS
    known = phrases.parse_steps(request)
    return bool(known and all(name in COMPLETE or args == {"action": "lock"} for name, args in known)) or phrases.is_goodbye(request)



PRACTICE = [  # What is read aloud in a practice, and the command that it is. Nothing that closes, sends or switches something off, because these are remembered by their sound.
    ("Open Chrome", "open chrome"), ("Go back", "go back"), ("Scroll down", "scroll down"), ("Volume up", "volume up"), ("Chrome open cheyyi", "open chrome"), ("Open YouTube", "open youtube"), ("Next song", "next song"),
    ("Mute", "mute"), ("Claude app open cheyyi", "open claude"), ("Open WhatsApp", "open whatsapp"), ("Scroll up", "scroll up"), ("Volume penchu", "volume up"), ("Open LinkedIn", "open linkedin"), ("Pause the music", "pause the music"),
    ("Volume down", "volume down"), ("LinkedIn app open cheyyi", "open linkedin"), ("Take a screenshot", "take a screenshot"), ("Open Claude", "open claude"), ("Refresh this page", "refresh this page"), ("Next song play cheyyi", "next song"),
    ("Open Notepad", "open notepad"), ("Screenshot teesuko", "take a screenshot"), ("Previous song", "previous song")]
_WANTS_PRACTICE = re.compile(r"(?:(?:let'?s|let us|can we|i want to|i'd like to|start(?: the| a)?) )?(?:practi[cs]e|training|train)(?: (?:with (?:me|you)|my (?:voice|commands|accent)|together|now))*|learn (?:how i (?:speak|talk|say things|sound)|my (?:accent|commands|pronunciation|way of (?:speaking|talking)))", re.I)
SENTENCES = [  # Read aloud to learn a voice. The short ones show how well short commands match.
    "Hey Jarvis, open Chrome and search for the weather tomorrow",
    "Turn the volume up a little and play some music on YouTube",
    "Take a screenshot and then open my downloads folder",
    "Remind me after lunch to drink some water",
    "Close this window and lock my computer",
    "Yes, go ahead",
    "Stop listening",
]


def is_certain(request: str) -> bool:
    """Can a quickly heard command be trusted? A name must belong to an app or window that really exists."""
    return all(_exists(*step) for step in phrases.parse_steps(request) or [])


_ON_A_PC = re.compile(r"\b(?:web ?sites?|site|page|folder|file|document|tab|window|app|program|settings?|screen|desktop|video|channel|link|e?-?mails?|inbox|online|chat)\b", re.I)


def _exists(action: str, args: dict) -> bool:
    if action == "press_keys":
        return _are_keys(args.get("keys", ""))
    if action not in ("open_app", "close_app", "window_action") or "name" not in args:
        return True
    if find_app(args["name"], minimum=0.9):
        return True
    try:
        return action != "open_app" and bool(find_window(args["name"]))
    except ActionError:
        return False


def _known_names() -> list[str]:
    """Apps and websites. They go before anything on the screen that is called the same."""
    from .actions import _apps  # Whatever is known by now. Asking Windows would take seconds.
    return [*phrases.SITES, *phrases._WEB_APPS, *(app["Name"] for app in _apps)]


def _means(request: str, command: str) -> bool:
    """Are both the same command, whatever their words are?"""
    ours, wanted = phrases.parse_steps(request) or [], phrases.parse_steps(command) or []
    if str(ours).lower() == str(wanted).lower():
        return True
    opens = {"open_app", "open_website", "open_folder"}
    return len(ours) == len(wanted) == 1 and ours[0][0] in opens and wanted[0][0] in opens and command.removeprefix("open ").removeprefix("my ").split()[0] in str(ours[0][1]).lower()


class Engine(threading.Thread):
    def __init__(self, settings: Settings, emit):
        super().__init__(daemon=True, name="engine")
        self.settings, self.emit = settings, emit
        self._jobs: queue.Queue = queue.Queue()
        self._quit, self._stop_now = threading.Event(), threading.Event()
        self._answered = threading.Event()
        self._answer: bool | None = None
        self._in_conversation, self._listen_until, self._skip, self._just_called = False, 0.0, 0, False
        self._replies = 0
        self.free_telugu = None  # Understands any sentence in Telugu, once it is loaded.
        self.rough = False  # Did the voice match only roughly? Then only harmless things are done.
        self.asks_instead = False  # Is the big brain at work? Then what it isn't sure to be allowed is asked, instead of refused.
        self._named, self._web = None, None  # The browser named in the request, and the last thing that was opened in one: (when, action, details).
        self._unclear, self._awake = False, 0.0  # Was the last sound no real speech? And when was everything last in use?
        self._mute_told = ""  # The muted microphone that the user was told about.
        self.telugu = False  # Was the last command in Telugu? Then he answers in it.
        self._greeted = self._called = False  # Did he just say "Yes, Boss?"? Did the user say "Hey Jarvis" over him?
        self._acted = float("-inf")  # When the last command was done.
        self._talked_over: deque = deque(maxlen=250)  # What the microphone heard while he was talking.
        self._helpers = ThreadPoolExecutor(4, "helper")
        self._room = speech.Room()
        self.request = ""  # What the user last asked, in their own words.
        self.seen = None  # The picture of the screen the AI last looked at.
        self.trusted = self.in_routine = False  # Did the owner's own voice ask? Is a routine running?
        self.read_outside_text = False  # Has the AI read text the user didn't write, during this request?
        self.mic = self.wake = self.recognizer = self.voice = self.matcher = self.brain = None
        self.paused = False
        self.hands = hands.HandControl(self.announce)
        self._working = False  # Is a longer job running?
        self._busy = self._clicked = False  # Is he doing something? Has the user clicked since he pointed at something?
        self._touch = attention.Touch()
        self._last: tuple | None = None  # The last action that can be repeated: when, its name, and how.
        self._names = None  # What can be clicked in the window in front, as it is being read while the user speaks.
        self._live = live.Live(self._look, claudebrain._shown)
        self._apps_known = 0  # How many apps the commands by sound know.
        self._still_quiet = lambda: None  # Raises TalkingAgain if the user went on speaking.
        self._thing = None  # The one thing among it that a request surely means: (the request, the thing).
        self._second = ""  # What the ear for Telugu heard, when the request is what the one for English did.
        self.in_a_hurry = False  # Is this the last step? Then nothing has to be waited for.
        self._unheard: list = []  # What was said meanwhile and wasn't about the job: the next commands.
        self._overheard: deque = deque(maxlen=75)  # Six seconds of sound from while he works.
        screen.only_app = settings.only_app
        self.watcher = watching.Watcher(self._look, lambda what, picture: self.brain.is_true(what, picture), lambda: self._busy or self.brain is None, self.announce)
        self.history = watching.History()
        self._own = ownway.OwnWay()  # How the user says things.
        self._sounds = sounds.Sounds()  # And how it sounds.
        self._missed_sound: tuple = (float("-inf"), None)  # When something wasn't understood, and its pattern.
        self._steps: list[tuple[str, dict]] = []  # What was just done, and worked.
        self._job_done = False  # Was it one that he did by himself?
        self._listed: set[str] = set()  # The real names of everything that was read from the screen for this request.
        self._not_clean = False  # Did anything not work, or was anything asked?
        self._job_known: dict | None = None  # What the big brain has worked out for these words before.
        self._app_then = ""  # The program that was in front when it was said.
        self._practicing = False
        self._read_sound = None
        self._read: tuple[str, tuple[str, str]] | None = None  # What was just read aloud in a practice: how he understood it, and what both ears wrote.
        self._did: list[str] = []  # What was done for this request, for the history.
        self.outside_allowed = False  # Has the user said yes to what the other program asked for?
        self.outside = False  # Did this request come from another program, and not from the user?
        self.bridge = bridge.Bridge(self)
        self._browser = None  # The one that was opened for the first part of this sentence.
        self.behind = None  # The window of a job that is done in the background.
        self.show_first = False  # Does he say what he is going to do, and ask, before he does anything?
        self._drew = float("-inf")  # When something was drawn last.
        self.drawing = ink.Drawing()  # What is drawn over the screen.
        self.jobs = Jobs()
        self._typed: queue.Queue = queue.Queue()  # What was typed while a longer job runs.
        self._pause = False  # Should the job wait for later?
        self._said, self._weighed = "", True  # Words that were heard while he works, and whether the newest sound was listened to.
        self._checks: list[float] = []  # When to see whether the graphics card still works.
        self._stumbles: list[float] = []  # When something went wrong lately.
        self._ai_again = float("-inf")  # When the AI was last started again.

    # --- Called from the window or the hotkey ---

    def submit(self, text: str) -> None:
        if self._working and while_working(text):  # Typed while a longer job runs, and about it.
            self._typed.put(text)
        else:
            self._jobs.put(("text", text))

    def listen(self) -> None:
        self._stop_now.set()  # Pressing the shortcut also interrupts a spoken reply.
        self._jobs.put(("listen", None))

    def toggle(self) -> None:
        """The shortcut: start listening, or stop everything if he already is, also while he talks, works or asks something."""
        if self._in_conversation:
            self.interrupt()
        else:
            self.listen()

    def learn_voice(self) -> None:
        self._stop_now.set()
        self._jobs.put(("learn", None))

    def practice(self) -> None:
        self._stop_now.set()
        self._jobs.put(("practice", None))

    def set_paused(self, paused: bool) -> None:
        self._jobs.put(("pause", paused))

    def use_microphone(self, name: str | None) -> None:
        self._jobs.put(("mic", name))

    def announce(self, message: str) -> None:
        self._jobs.put(("say", message))

    def use_key(self, key: str) -> None:
        """The user has put in a key for Gemini. An empty one forgets it."""
        self._jobs.put(("key", key))

    def _with_big(self, words: str) -> None:
        """A large AI is at work. He hears everything meanwhile, so he looks like it, and what is said comes next."""
        self.emit("info", text=words)
        if self._in_conversation and self._can_listen():
            self.emit("status", state="busy")

    def _later(self, kind: str, what) -> None:
        """What the check of the last job has found, after the user was free again."""
        self._own.take_back()  # It wasn't quite right, so it isn't remembered like that.
        if kind == "go on":
            self.emit("info", text="That wasn't all yet. Going on.")
            what = self._work(what) or ""
        if reply := self._only_what_matters(what):
            self.emit("reply", text=reply)
            self._say(self._in_telugu(reply))
        if self._in_conversation:
            self._listen_until = max(self._listen_until, time.monotonic() + self.settings.keep_listening_seconds)
        self._idle(keep_sound=not reply)
        self._keep_the_next()

    def _big_brains(self):
        """Claude first, then Gemini, each if there is a key for it. None without either."""
        found = []
        if self.settings.use_claude and claudebrain.installed() and claudebrain.has_key():
            found.append(claudebrain.ClaudeBrain(self.settings.claude_model))
            found[0].warm_up()
            if not self.settings.claude_model:
                found.append(claudebrain.ClaudeBrain(claudebrain.NEXT))
        for one in found:
            one.tell_later = lambda kind, what: self._jobs.put(("later", (kind, what)))
        if key := bigbrain.saved_key():
            found.append(bigbrain.BigBrain(key))
        return claudebrain.Several(*found) if found else None

    def use_claude(self, on: bool) -> None:
        """Use Claude as the big brain, with the user's own API key, or stop that."""
        threading.Thread(target=self._switch_claude, args=(on,), daemon=True, name="claude").start()

    def _switch_claude(self, on: bool) -> None:
        if on:
            if not claudebrain.installed():
                self.emit("big", on=False, text="The program for Claude isn't installed. Run install.py once more.")
                return
            if not claudebrain.has_key():
                self.emit("big", on=False, text=f"There is no key for Claude yet. Save it in Windows as {claudebrain.KEY_NAME}, then restart Jarvis.")
                return
            try:
                claudebrain.ClaudeBrain(self.settings.claude_model).check()
            except bigbrain.Trouble as trouble:
                if trouble.kind == "key":
                    self.emit("big", on=False, text=f"{trouble}.")
                    return
        self.settings.use_claude, self.settings.big_brain = on, on or self.settings.big_brain
        self.settings.save()
        if self.brain:
            self.brain.big = self._big_brains()
        self.emit("big", on=self.settings.big_brain and bool(self.brain and self.brain.big), text="Claude is my big brain now. Hard requests go to it, with a picture of your screen, and are billed to your API key." if on else "I don't use Claude any more.")

    def _try_key(self, key: str) -> None:
        if not key:
            bigbrain.KEY_FILE.unlink(missing_ok=True)
            if self.brain:
                self.brain.big = self._big_brains()
            self.emit("big", on=False, text="The key is forgotten. Everything stays on this PC now.")
            return
        try:
            key = bigbrain.tidy(key)
            if not bigbrain.looks_like_a_key(key):
                raise bigbrain.Trouble("key", f"That doesn't look like a key from Google AI Studio. It has {len(key)} letters")
            big, trouble = bigbrain.BigBrain(key), None
            big.check_new(self._quit.is_set)
        except bigbrain.Trouble as problem:
            trouble = problem
            if trouble.kind == "key":
                self.emit("big", on=False, text=f"{trouble}.")
                return
        bigbrain.save_key(key)  # Also if Google couldn't be reached just now: that says nothing against the key.
        self.settings.big_brain = True
        self.settings.save()
        if self.brain:
            self.brain.big = self._big_brains()
        if trouble:
            self.emit("big", on=True, text=f"I've kept your key, but couldn't try it yet. {trouble}. I'll use it as soon as that works.")
            return
        self.emit("big", on=True, text="My big brain works. Hard requests now go to Gemini, with a picture of your screen. Simple ones stay on this PC.")

    def use_hands(self, on: bool) -> None:
        self._jobs.put(("hands", on))

    def answer(self, approved: bool) -> None:
        self._answer = approved
        self._answered.set()

    def interrupt(self) -> None:
        """Stop talking, drop any question and end the conversation."""
        self.answer(False)
        self._stop_now.set()
        self._jobs.put(("end", None))

    # --- For the user's own Claude ---

    def ask_from_outside(self, request: str, seconds: float) -> dict:
        """Called by the door for Claude, in its own thread. Waits for what Jarvis says."""
        answer: queue.Queue = queue.Queue()
        self._jobs.put(("outside", (request, answer)))
        try:
            return {"text": answer.get(timeout=seconds)}
        except queue.Empty:
            return {"text": "Jarvis is still working on it, or waiting for the user's answer."}

    def _from_outside(self, request: str, answer) -> None:
        """Nothing here counts as the user's own words, so whatever isn't harmless is asked."""
        self.emit("heard", text=f"Claude asks: {request}")
        self.emit("status", state="thinking")
        self._stop_now.clear()
        self._touch.forget()
        self.trusted = self.rough = self.telugu = False
        self.outside, self.outside_allowed, self._did = True, False, []
        try:
            reply = self._reply_to(self._clean(request))
            self.history.note(f"Claude: {request}", list(dict.fromkeys(self._did)), 0.0)
        except Exception as error:
            reply = f"Something went wrong: {error}"
        finally:
            self.outside = False
        reply = "Jarvis didn't understand that as something to do." if reply is None else reply or "Done"
        self.emit("reply", text=reply)
        answer.put(reply)
        self._idle()

    def look_from_outside(self) -> bytes | None:
        """A picture for Claude, if the user says yes. It leaves this PC then."""
        answer: queue.Queue = queue.Queue()
        self._jobs.put(("look", answer))
        try:
            return answer.get(timeout=self.settings.confirm_timeout_seconds + 40)
        except queue.Empty:
            return None

    @property
    def active(self) -> bool:
        return self._in_conversation or self._busy

    def escape(self) -> None:
        """Esc was pressed twice."""
        self.emit("info", text="Stopped, because you pressed Esc twice.")
        self.interrupt()

    def stopped(self) -> bool:
        """Should he stop what he is doing? Yes after a click on Stop, the shortcut or Esc twice, and when the user says "stop" or "Hey Jarvis"."""
        if not self._stop_now.is_set() and self._busy:
            words = self._overhear()
            if phrases.is_stop(words) or self._called:
                self._acted_on()
                self._stop_now.set()
            else:
                self._said = words or self._said
        return self._stop_now.is_set()

    def _overhear(self) -> str:
        """Short words said while he works. Never waits. Only the owner's count."""
        if not self._can_listen() or not self.wake:
            return ""
        for _ in range(self.mic.pending()):
            block = self.mic.read(0)
            if block is None:
                break
            self._overheard.append(block)
            self._weighed = False
            self._called = bool(self.wake.heard(block, sure_only=True)) or self._called
        if self._weighed or len(self._overheard) < 6:
            return ""
        sound = np.concatenate(self._overheard)
        silence = speech._trailing_silence(sound)
        if silence is None or silence < 0.25:
            self._weighed = silence is None
            return ""
        self._weighed = True
        self._overheard.clear()
        if not self._score_voice(sound)[0]:
            return ""
        self._unheard.append(sound)  # If nothing comes of it here, it is the next command, and is listened to properly afterwards.
        return self._clean(self.recognizer.text(sound))

    def _acted_on(self) -> None:
        """What was just overheard has been dealt with, so it isn't the next command."""
        if self._unheard:
            self._unheard.pop()

    def _keep_the_next(self) -> None:
        """What the user has said while he was working comes next, also if they are still speaking. Nothing they say is lost."""
        sounds, self._unheard = self._unheard, []
        quiet = np.zeros(speech.BLOCK, np.int16)
        blocks = [block for sound in sounds for block in [*(sound[at:at + speech.BLOCK] for at in range(0, len(sound) - speech.BLOCK + 1, speech.BLOCK)), *[quiet] * 8]]
        blocks += list(self._overheard)
        self._overheard.clear()
        if blocks and self.mic and self._in_conversation:
            self.mic.keep(blocks)

    def shutdown(self) -> None:
        self._quit.set()
        self.interrupt()

    # --- Starting up ---

    def run(self) -> None:
        import comtypes
        comtypes.CoInitialize()
        try:
            self._load()
            while not self._quit.is_set():
                try:
                    began = time.monotonic()
                    self._look_after(began)
                    self._step()
                    if (now := time.monotonic()) - began > 20:  # The PC may have been asleep.
                        self._checks = [now + 2, now + 30, now + 120]
                except Exception as error:
                    self._stumbled(error)
        finally:
            self.hands.stop()
            if self.mic:
                self.mic.stop()
            if self.brain:
                self.brain.stop()
            _helper.stop()
            self.bridge.stop()

    # --- Staying alive ---

    def _graphics_work(self) -> bool:
        """After sleep, the graphics card has sometimes forgotten everything. Then nothing on it works until the program starts anew."""
        if not self.recognizer or self.recognizer.device != "graphics card":
            return True
        try:
            self._helpers.submit(self.recognizer.rouse).result(15)
            return True
        except Exception:
            return False

    def _look_after(self, now: float) -> None:
        if self._checks and now >= self._checks[0] and not self._in_conversation:
            self._checks.pop(0)
            if not self._graphics_work():
                self._start_again()
        if self.brain and self.brain.died() and now - self._ai_again > 60:
            self._ai_again = now
            self.emit("info", text="The AI had stopped, so I'm starting it again.")
            threading.Thread(target=self._part, args=("AI model", self.brain.load), daemon=True, name="ai-again").start()

    def _stumbled(self, error: Exception) -> None:
        """An error outside of a command. It must never leave him deaf without anyone noticing."""
        self.emit("error", text=f"{type(error).__name__}: {error}")
        now = time.monotonic()
        self._stumbles = [when for when in self._stumbles if now - when < 60] + [now]
        if len(self._stumbles) > 4 or not self._graphics_work():
            self._start_again()
            self._stumbles.clear()
        self._in_conversation, self._listen_until = False, 0.0
        self._quit.wait(0.5)
        try:
            self._idle()
        except Exception:
            pass  # The next step says what is wrong.

    def _start_again(self) -> None:
        if not startup.can_start_again():
            self.emit("error", text="Something keeps going wrong. Please quit Jarvis and start him again.")
            return
        self.emit("info", text="The graphics card forgot everything, as it can after sleep. I'm starting again.")
        for part in (self.hands, self.mic, self.brain, _helper):
            try:
                part and part.stop()
            except Exception:
                pass
        startup.start_again()

    def _load(self) -> None:
        self.emit("status", state="loading")
        threading.Thread(target=self._warm_up, daemon=True, name="warm-up").start()
        self.voice = self._part("Spoken replies", self._load_voice)
        self.recognizer = self._part("Speech recognition", self._load_recognizer)
        if self.recognizer:
            self.wake = self._part("Wake word", self._load_wake)
            self.matcher = self._part("Voice matching", self._load_matcher)
            self.mic = self._part("Microphone", self._load_mic)
        if self.recognizer and self.settings.telugu and indic.installed():
            threading.Thread(target=self._load_telugu, daemon=True, name="telugu").start()
        self.brain = self._part("AI model", self._load_brain)
        if self.settings.claude_may_ask:
            self._part("The door for Claude", self.bridge.start)
        self._idle()

    def _load_telugu(self) -> None:
        try:
            self.free_telugu = indic.Telugu()
        except Exception as error:
            self.emit("error", text=f"Free Telugu isn't working, only the usual commands: {error}")

    @staticmethod
    def _warm_up() -> None:
        import comtypes
        comtypes.CoInitialize()
        warm_up()
        webcam.put_back()  # The camera's settings, in case finger control was cut off the last time.

    def _part(self, name, load):
        """Load one part. The app keeps working with whatever parts are available."""
        if self._quit.is_set():
            return None
        self.emit("loading", part=name)
        try:
            return load()
        except Exception as error:
            self.emit("error", text=f"{name} isn't working: {error}")
            return None

    def _load_voice(self):
        if speech.SPEAKER_MODEL.exists():
            voice = speech.JarvisVoice(self.settings.voice_rate, self.settings.voice_effect)
            if self.settings.telugu and voice.speaks_telugu:
                self._helpers.submit(voice.sound, telugu.answer("Sorry, I didn't catch that"))  # Loads the Telugu voice in the background.
            return voice
        return speech.WindowsVoice(self.settings.voice_rate)

    def _load_recognizer(self):
        recognizer = speech.Recognizer(self.settings)
        self.emit("info", text=f"Speech recognition is using your {recognizer.device}.")
        return recognizer

    def _load_wake(self):
        jarvis = self.settings.wake_word.endswith("jarvis")  # Only for this name is it known how it can sound.
        return speech.WakeWord(self.settings, self.recognizer.called if jarvis else None)

    def _load_matcher(self):
        from .voiceprint import VoiceMatcher
        matcher = VoiceMatcher(self.settings.voice_match_threshold)
        if not matcher.learned:
            self.emit("info", text="Anyone's voice works for now. Click Learn my voice so it acts only on yours.")
        elif self.settings.telugu and matcher.telugu is None:
            self.emit("info", text="I know your voice only in English. Click Learn my voice and read five sentences in Telugu, so I know it in Telugu too.")
        return matcher

    def _load_mic(self):
        mic = speech.Microphone(self.settings.microphone)
        mic.start()
        return mic

    def _load_brain(self):
        from .brain import Brain
        brain = Brain(self.settings)
        brain.wishes = self._wishes
        brain.ctx, brain.tell = self, self._with_big
        brain.big = self._big_brains()
        try:
            brain.load()
        except Exception:
            brain.stop()
            raise
        return brain

    # --- Main loop ---

    def _can_listen(self) -> bool:
        return bool(self.mic and self.mic.on and self.recognizer)

    def _mic_changed(self) -> bool:
        """Did it stop, does it give no sound at all, or was another one chosen in Windows?"""
        return bool(self.mic and not self.paused and (self.mic.silent_for() > 4 or self.mic.replaced() or self.mic.deaf()))

    def _best_microphone(self) -> None:
        """While other microphones stand in for the chosen one, listen through the one that hears the user best."""
        name = self.mic.better() if self.mic and self.mic.borrowed and not self.paused else ""
        if name and isinstance(name, str):
            self.emit("info", text=f"You are clearer through {name}, so I'm listening through that one now.")

    def _notice_mute(self) -> None:
        """Say once, in the window, that the microphone is muted in Windows. Often its key on the keyboard was pressed."""
        name = self.mic.muted() if self.mic and not self.paused else ""
        if name and name != self._mute_told:
            self.emit("error", text=f'{name} is muted in Windows, so I can\'t hear you. Press the microphone key on your keyboard, or type here: unmute my microphone')
        elif self._mute_told and not name:
            self.emit("info", text="Your microphone is on again.")
        self._mute_told = name

    def _unmuted(self) -> bool:
        """The user wants to talk. If the microphone is muted, offer to turn it on, because he wouldn't hear a word."""
        name = self.mic.muted(now=True) if self.mic and not self.paused else ""
        if not name:
            return True
        if not self.confirm("Turn on your microphone, which is muted in Windows"):
            return False
        return speech.set_muted(name, False)

    def _step(self) -> None:
        if self._mic_changed():
            if self.mic.deaf():
                other = self.mic.borrow()
                if other:
                    self.emit("info", text=f"No sound comes from {self.mic.called}, so I'm listening through {other} until it does.")
                else:
                    self.emit("error", text=f"No sound comes from {self.mic.called}, and there is no other microphone. It may be off, not connected or muted.")
                    self.announce("I can't hear anything through your microphone. Is it switched on?")
            else:
                self.mic.revive()
        self._best_microphone()
        self._notice_mute()
        talking = self._can_listen() and time.monotonic() < self._listen_until
        waiting = self._can_listen() and self.wake
        try:
            job, value = self._jobs.get(timeout=0.001 if talking or waiting else 0.2)
        except queue.Empty:
            if talking:
                self._listen()
            elif self._in_conversation:
                self._end_conversation()
            elif waiting:
                block = self.mic.read()
                if block is not None:
                    self._room.hear(block)
                if block is not None and self.wake.heard(block):
                    skip = self.wake.skip  # Skip over the end of "Jarvis".
                    self.mic.keep(self.wake.after)
                    self._start_conversation(skip, called=True)
            return
        self._busy = job in ("text", "say", "outside")
        try:
            self._do(job, value)
        finally:
            self._busy = False

    def _do(self, job: str, value) -> None:
        if job == "text":
            self._handle(value, spoken=False)
        elif job == "outside":
            self._from_outside(*value)
        elif job == "look":
            picture = self._look() if self.settings.see_screen and self.confirm("Claude wants to see your screen. The picture goes to Anthropic") else None
            value.put(picture.data if picture else None)
            self._idle()
        elif job == "listen":
            if self._unmuted():
                self._start_conversation(skip=0)
            else:
                self._idle()
        elif job == "end":
            self._end_conversation()
        elif job == "later":
            self._later(*value)
        elif job == "key":
            threading.Thread(target=self._try_key, args=(value,), daemon=True, name="key").start()  # It can take a minute, and he goes on listening.
        elif job == "learn":
            self._learn_voice()
        elif job == "practice":
            self._practice()
        elif job == "hands":
            self._stop_now.clear()
            result = run_tool("finger_control", {"on": value}, self)
            self.emit("action", name="finger_control", result=result)
            self.emit("hands", on=self.hands.on)
            self._say(short_reply("finger_control", result))
            self._idle()
        elif job == "say":
            self.emit("reply", text=value)
            self._stop_now.clear()
            self._say(value)
            if not self._answer_call():
                self._idle()
        elif job == "pause":
            self.paused = value
            self._in_conversation, self._listen_until = False, 0.0
            if self.mic:
                self.mic.stop()
                if not value:
                    self.mic = self._part("Microphone", self._load_mic)
            self._idle()
        elif job == "mic":
            self.settings.microphone = value
            self.settings.save()
            if not self.paused and self.recognizer:
                if self.mic:
                    self.mic.stop()
                self.mic = self._part("Microphone", self._load_mic)
            self._idle()

    def _idle(self, keep_sound: bool = False) -> None:
        """Forget sound from while the app was busy, unless it was silent and the user may have gone on, and show what it is waiting for."""
        if self.mic and self.mic.on and keep_sound and self._in_conversation:
            self.mic.trim(100)
        elif self.mic and self.mic.on:
            self.mic.flush()
            if self.wake:
                self.wake.reset()
        if not self._in_conversation:
            state = "paused" if self.paused else "ready" if self.mic else "typing_only"
            self.emit("status", state=state)

    # --- Conversations ---

    def _awaken(self) -> None:
        """Windows packs the memory of whatever lies idle: after 25 minutes only a tenth of him was left in it. So everything is touched once
        while the user is still speaking, and the first command is as quick as the next."""
        now, self._awake = time.monotonic(), self._awake
        if now - self._awake < 90:
            return
        self._awake = now

        def touch():
            quiet = np.zeros(speech.RATE, np.int16)
            for part in (lambda: self.recognizer.rouse(), lambda: self.matcher and self.matcher.touch(), lambda: self.free_telugu and self.free_telugu.touch(quiet), lambda: self.brain and self.brain.touch(),
                         lambda: self.voice and hasattr(self.voice, "touch") and self.voice.touch()):
                try:
                    part()
                except Exception:
                    pass  # It will report its problem when it is used.
        threading.Thread(target=touch, daemon=True, name="awaken").start()

    def _start_conversation(self, skip: int, called: bool = False) -> None:
        self._awaken()
        if not self._can_listen():
            self.emit("error", text="I can't listen right now. You can type a command instead.")
            return
        self._stop_now.clear()
        called = called or bool(skip)
        if not called:
            self.mic.flush()
        self._skip, self._in_conversation = skip, True
        self._listen_until = time.monotonic() + max(FIRST_WAIT, self.settings.keep_listening_seconds)
        self._just_called = called
        if not called:
            winsound.MessageBeep(winsound.MB_OK)

    def _greet(self) -> None:
        """Answer to just "Hey Jarvis", then hear the command."""
        reply = f"Yes, {self.settings.call_me}?" if self.settings.call_me else "Yes?"
        self.emit("reply", text=reply)
        self.mic.flush()
        if self.voice and self.settings.voice_replies:
            self._say(reply)
            if self._command_over_greeting():
                return
            # Many people start their command while he says this. It counts from when he is done, but keeps what came just before.
            self.mic.keep(self._talked_over)
        else:
            winsound.MessageBeep(winsound.MB_OK)
        self._greeted = True
        self._listen_until = time.monotonic() + max(FIRST_WAIT, self.settings.keep_listening_seconds)

    def _understands(self, text: str) -> bool:
        """Is this clearly a command he knows?"""
        request = self._clean(text)
        return phrases.is_goodbye(request) or bool(phrases.parse_steps(request)) and is_certain(request) or bool(self._again(request)) or bool(phrases.other_browser(request))

    def _hear_free(self, audio, heard: dict) -> Future:
        """The ear for Telugu, beside the listening. Its words are known before they are translated, and that is enough for a name on the screen."""
        written, already = Future(), heard.get("ear")
        heard["written"] = written

        def work():
            try:
                if already:  # Its words are there, and only the translation is missing.
                    words, sure = already.result()
                    written.set_result((words, sure))
                    return words, self.free_telugu.meaning(words, sure) if words else "", sure
                return self.free_telugu.hear(audio, written.set_result)
            finally:
                if not written.done():
                    written.set_result(("", 0.0))
        return self._helpers.submit(work)

    def _on_screen(self) -> list:
        """The names of what can be clicked now: the newest list that is there in time."""
        newest, *older = [found for found in reversed(self._names or [])] or [None]
        for found, patience in ((newest, 0.25), *((found, 0.15) for found in older)):
            try:
                if found and (things := found.result(patience)):
                    return things
            except Exception:  # It takes too long, or the window went away.
                continue
        return []

    def _spoken_thing(self, heard: dict, text: str = "") -> str:
        """The request in English, if a sentence in Telugu surely names one thing on the screen. That thing is then in heard["thing"].
        text: what the ear for English wrote. Without it, the ear for Telugu is asked."""
        words, sure = (text, 1.0) if text else heard["written"].result() if heard.get("written") else ("", 0.0)
        if sure < indic.UNSURE or not self._names or (known := telugu.by_heart(words)) and self._understands(known):
            return ""
        found = names.find_spoken(words, self._on_screen(), _known_names())
        if not found:
            return ""
        heard["telugu"] = words if names.asks_in_telugu(words) or names.in_telugu_order(words) else ""  # "ప్లే దబిడి దిబిడి" was English, with a Telugu name.
        heard["sounds"] = words
        request = self._clean(found[0])
        heard["thing"] = (request, found[1])
        return request

    def _learn_apps(self) -> None:
        """The apps on this PC, by their sound. They are listed once after he starts, and again after something was installed."""
        from .actions import _apps
        if len(_apps) != self._apps_known:
            self._apps_known = len(_apps)
            commands.know_apps([app["Name"] for app in _apps])

    def _by_sound(self, heard: dict, *texts: str) -> str:
        """A common command in English that both ears together surely heard, though neither wrote it down right. "" if it isn't clear."""
        words, sure = heard["written"].result() if heard.get("written") else ("", 0.0)
        if telugu.by_heart(words) or indic.song(words):
            return ""
        self._learn_apps()
        words = words if sure >= 0.5 else ""
        command = commands.certain(*texts, words) or commands.several(*texts, words)
        return command if command and (is_certain(command) or phrases.is_goodbye(command)) else ""

    def _by_their_names(self, there: list) -> list[tuple[str, dict]]:
        """What was just done, with the real names of what was clicked. The big brain calls things by its own words when it points at them. Nothing if one can't be told."""
        known, steps = self._listed | {thing.name for thing in there}, []
        for name, args in self._steps:
            if name == "work_step" and args.get("kind") == "click":
                details = json.loads(args["details"])
                label = details.get("name") or ""
                if label not in known:
                    if steps or self.seen is None or "x" not in details:  # The page is another one by now.
                        return []
                    _, high = self.seen.position(details["x"], details["y"])
                    words = set(names._words(label))
                    fitting = [thing for thing in there if words and words <= set(names._words(thing.name)) and abs(thing.place[1] - high) <= 40]
                    if len(fitting) != 1:
                        return []
                    label = fitting[0].name
                name, args = "click_named", {"name": label}
            steps.append((name, args))
        return steps

    @staticmethod
    def _app_in_front() -> str:
        window = winapi.current_window()
        return window.process.lower() if window else ""

    def _worked_out_before(self, heard: dict, request: str, *raw: str) -> bool:
        """Has the big brain worked out just this before, twice the same way? Then he can do it by himself."""
        heard["job"] = self._own.job(self._app_in_front(), *raw)
        if heard["job"]:
            heard["text"], heard["other"], heard["telugu"] = heard["text"] or raw[1], False, ""
        return bool(heard["job"])

    def _do_again(self, job: dict) -> bool:
        """The steps that were worked out before, each by its exact name. False if one of them isn't there now: then the big brain does it."""
        after = None  # What was done before this step.
        for number, (kind, what) in enumerate(job["steps"]):
            if self._stop_now.is_set():
                return True
            if kind == "tap":
                thing = self._exactly(what, after)
                if thing is None:
                    self._own.failed(job)
                    return False
                name, args = "click_named", {"name": thing.name, "x": thing.place[0], "y": thing.place[1]}
            else:
                name, args = kind, dict(what)
            result = run_tool(name, args, self)
            self.emit("action", name=name, result=result)
            self._keep_for_again(name, args, result)
            if not result.startswith("OK"):
                self._own.failed(job)
                return False
            after = kind
        return True

    def _exactly(self, name: str, after: str | None):
        """The one thing that is called exactly this. After a click or something new was opened, it may take a while to come, and must stand still."""
        def there(things):
            found = [thing for thing in things or [] if thing.name == name]
            return found[0] if len(found) == 1 else None
        if after is None:
            return there(self._on_screen()) or there(self.things())
        began, last, most = time.monotonic(), None, 4 if after == "tap" else 9
        time.sleep(0.15)
        while time.monotonic() - began < most and not self._stop_now.is_set():
            found = there(self.things())
            if found and found == last:
                return found
            last = found
            time.sleep(0.1)
        return None

    def _pattern_of(self, audio):
        try:
            return self.recognizer.pattern(audio)
        except Exception:
            return None  # He gets along without it.

    def _by_its_sound(self, heard: dict, request: str, known: bool) -> str:
        """The command that sounded like this before, in the user's own voice, or "". If the words already make a command, the sound has to be much surer than they are."""
        if not heard.get("pattern") or not len(self._sounds):
            return ""
        nearest = commands.nearest(*heard["raw"])[0]
        mine = self._sounds.match(heard["pattern"].result(), self._same_as(nearest) if nearest else "", strictly=known)
        return "" if known and mine and _means(request, mine) else mine

    def _same_as(self, command: str) -> str:
        """The words under which this command is kept: "increase the volume" is "volume up"."""
        command = command.lower().strip(" .!,?")
        return next((one for one in list(self._sounds._kept) if one == command or _means(command, one)), command)

    def _keep_sound(self, command: str, pattern) -> None:
        """It surely was this command. Numbers aren't kept, because fifteen sounds like fifty."""
        steps = phrases.parse_steps(command) or [("click_named", {"name": command})]
        if pattern is not None and not re.search(r"\d", str(steps)) and steps[0][0] != "web_search" and ownway._harmless(command, steps):
            self._sounds.learn(self._same_as(command), pattern)

    def _which_way(self, audio, heard: dict, request: str, words) -> str:
        """"Turn on WiFi" and "turn off WiFi" differ by one sound, and are opposites. So both ears have to hear the same. If they don't, a third, careful
        look decides. Returns the command if it is another one than was understood."""
        heard["free"] = heard["free"] or self._hear_free(audio, heard)
        said, sure = heard["written"].result() if heard.get("written") else ("", 0.0)
        if sure < 0.6 or not commands.other_way(request, said):
            return ""
        self._still_quiet()
        careful = self._clean(words(audio))
        if is_certain(careful) and is_complete(careful) and not commands.other_way(request, careful):
            return ""  # Two against one.
        on = bool(re.search(r"\bon\b", request, re.I))
        return re.sub(r"\bon\b" if on else r"\boff\b", "off" if on else "on", request, count=1, flags=re.I)

    def _named_thing(self, request: str):
        """The one thing on the screen that is meant by its name, or None if that isn't clear. Apps and websites come first: "open Word"."""
        request = self._clean(request)
        steps = phrases.parse_steps(request)
        if self._names and _may_be_a_name(steps) and not names.wanted(request) and len(request.split()) <= 6:
            exactly = re.sub(r"^(?:press|click(?: on)?|tap(?: on)?|select|choose) (?:the )?|(?<=\S) button$", "", request, flags=re.I)
            if thing := names.just_a_name(exactly, self._on_screen()):
                return thing  # "Clear all", or "press Clear all": one thing is called exactly that.
        if not self._names or not names.wanted(request) or not _may_be_a_name(steps) or steps and steps[0][0] == "open_app" and find_app(steps[0][1]["name"], minimum=0.8):
            return None
        return names.find(request, self._on_screen())

    def _by_sight(self, request: str) -> bool:
        """Is it about something on the screen that the big brain sees better than any rule?"""
        return bool(self.brain and getattr(self.brain, "use_big", lambda: False)()) and [name for name, _ in phrases.parse_steps(request) or []] in (["open_item"], ["click_on"])

    @staticmethod
    def _for_ai(request: str, said: str) -> str:
        """The AI gets the Telugu words together with their translation, because it knows some Telugu itself, and translations go wrong."""
        return f"{request} (translated from Telugu: {said})" if telugu.is_telugu(said) else request

    def _hear_telugu(self, audio, heard: dict, foreign: bool = True) -> str:
        """The command in English if it was one in Telugu, or "".

        Short commands are known by heart. At the same time, another model writes down whatever was said, and that is translated."""
        free = (heard.get("free") or self._hear_free(audio, heard)) if foreign and self.free_telugu else None
        if free:
            if found := self._spoken_thing(heard):
                return found
            words, sure = heard["written"].result() if heard.get("written") else ("", 0.0)
            if sure >= indic.SURE and (song := indic.song(words)):  # Not on the screen, so it is played from YouTube. That needs no translation.
                heard["telugu"] = heard["sounds"] = words
                return f"play {song}"
            self._learn_apps()
            if sure >= indic.UNSURE and (app := commands.in_telugu(words)) and self._understands(app):  # "లింక్డ్ ఇన్ యాప్ ఓపెన్ చెయ్యి".
                heard["telugu"] = heard["sounds"] = words
                return app
            rules = self._helpers.submit(self.recognizer.telugu, audio, self._understands, foreign, "first")
            self._still_quiet()
            words, _, sure = free.result()
            known = telugu.by_heart(words) if sure >= indic.SURE else None
            if known and self._understands(known):  # Every word is in the dictionary. That is surer than the other ear, and quicker.
                heard["telugu"] = heard["sounds"] = words
                return self._clean(known)
            meaning, said = rules.result()
            self._still_quiet()
            if not meaning and (near := telugu.nearly(words)) and self._understands(near):
                heard["telugu"] = heard["sounds"] = words
                return self._clean(near)
        else:
            meaning, said = self.recognizer.telugu(audio, self._understands, foreign, "all")
        names = meaning and free and (phrases.parse_steps(meaning) or [("", {})])[0][0] == "web_search"  # What to search for is written better by the other one.
        if free and (names or not meaning):
            words, english, sure = free.result()
            english = self._clean(english)
            if names:
                better = sure >= 0.75 and (phrases.parse_steps(english) or [("", {})])[0][0] == "web_search"
                meaning, said = (english, words) if better else (meaning, said)
        if not meaning and free:
            if english and self._understands(english):
                meaning, said = english, words
            elif len(words.split()) < 4 and not heard.get("nothing") and (len(words.split()) < 2 or sure < indic.SURE):  # Perhaps a short command that was hard to hear. That takes over a second, so not if the words are clear.
                self._still_quiet()
                meaning, also = self.recognizer.telugu(audio, self._understands, True, "more")
                said = also if meaning else said
            if not meaning and indic.is_clear(words, sure):
                meaning, said = english, words
        elif not meaning:
            meaning = not telugu.to_english(said) and telugu.gloss(said) or ""  # The AI works out what has no rule.
        heard["telugu"], heard["sounds"] = said if meaning else "", said
        return meaning

    def _in_telugu(self, reply: str) -> str:
        """His answer in the language of the command, if it is one he can say in Telugu."""
        if not (self.telugu and self.voice and self.voice.speaks_telugu) or len(re.findall(r"[\u0c00-\u0c7f]", reply)) > len(re.findall(r"[a-z]", reply, re.I)):
            return reply  # The big brain answers in Telugu itself.
        return telugu.answer(reply) or self.free_telugu and self.free_telugu.say(reply) or reply

    def _ask_again(self) -> None:
        reply = self._in_telugu("Sorry, I didn't catch that. Say it again?")
        self.emit("reply", text=reply)
        self._say(reply)
        if not self._answer_call():
            self._idle()

    def _without_greeting(self, text: str) -> str:
        """The microphone may have picked up his own "Yes, Boss?"."""
        name = re.escape(self.settings.call_me or "yes")
        return re.sub(rf"^\W*(?:(?:yes|yeah)\W+)?(?:{name}|yes)\b\W*", "", text, flags=re.I)

    def _command_over_greeting(self) -> bool:
        """Carry out a command that was said from start to end while he said "Yes, Boss?"."""
        while (block := self.mic.read(0)) is not None:
            self._talked_over.append(block)
        self._skip = len(self._talked_over)
        if not self._talked_over:
            return False
        for _ in range(4):  # The last word may have ended only just now, so listen a moment longer.
            sound = np.concatenate(self._talked_over)
            silence = speech._trailing_silence(sound)
            if silence is None:
                return False  # Nothing was said.
            if silence >= 0.16:
                break
            block = self.mic.read(0.15)
            if block is not None:
                self._talked_over.append(block)
        else:
            return False  # Still talking, so the normal way hears the rest.
        text = self._without_greeting(self.recognizer.text(sound))
        request, heard = self._clean(text), {"telugu": ""}
        if self.settings.telugu and text and self.recognizer.confidence < speech.SURE and self.recognizer.english(sound) < ENGLISH:
            text = request = self._hear_telugu(sound, heard)
        if not (phrases.parse_steps(request) or phrases.is_goodbye(request) or len(request.split()) > 2) or not self._is_owner(sound):
            return False
        self.telugu = bool(heard["telugu"])
        self._handle(text, spoken=True, said=heard["telugu"])
        return True

    def _answer_call(self) -> bool:
        """Did the user say "Hey Jarvis" while he was talking? Then listen at once."""
        called, self._called = self._called, False
        if called:
            self._start_conversation(skip=4)
        return called

    def _end_conversation(self) -> None:
        if self._in_conversation and self.settings.keep_listening_seconds:
            winsound.MessageBeep(winsound.MB_ICONASTERISK)
        self._in_conversation, self._listen_until = False, 0.0
        self._idle()

    def _listen(self) -> None:
        """Hear and carry out one command of a conversation."""
        self._stop_now.clear()
        self.emit("status", state="listening")
        skip, self._skip = self._skip, 0
        greeted, self._greeted = self._greeted, False
        heard, called_again = {}, []

        def words(audio, quick=False):
            text = self.recognizer.text(audio, quick=quick)
            if not greeted:
                return text
            heard["echo"] = bool(text) and not self._without_greeting(text)  # He only heard himself.
            return self._without_greeting(text)

        ahead, last_try, self._names = {"did": [], "work": None}, [0], None

        def while_talking(blocks, talking):
            """Do the first part of a longer sentence while the rest is still being spoken."""
            if self._practicing:
                return  # Nothing is done, and nobody has to see the screen.
            if talking and self.settings.see_screen and self.brain and self.brain.use_big():
                self._live.watch()
            if talking and self._names is None and self.settings.see_screen:
                self._names = [self._helpers.submit(names.on_screen)]  # What can be clicked in the window in front, in case it is about that.
            work = ahead["work"]
            if work and work.done():
                ahead["work"] = None
                text, sure = work.result()
                for part, step in phrases.finished_parts(self._clean(text))[len(ahead["did"]):] if sure else []:
                    if step[0] not in quick.AT_ONCE or phrases.waits_for_more(step) or not is_certain(part) or phrases.is_telling(self._clean(text)) or self.show_first:
                        break
                    ahead["did"].append(step)
                    self.request, self.read_outside_text = part, False
                    result = run_tool(*step, self)
                    self.emit("action", name=step[0], result=result)
                    self._keep_for_again(*step, result)
            elif not work and talking and len(blocks) >= 16 and len(blocks) - last_try[0] >= 6 and self.recognizer.device == "graphics card":
                last_try[0] = len(blocks)
                ahead["work"] = self._helpers.submit(self._first_words, np.concatenate(blocks), greeted)

        def left(request):
            """What is still to be done of a sentence."""
            rest = phrases.without_parts(request, ahead["did"]) if ahead["did"] else request
            return request if rest is None else rest

        def also() -> str:
            """What the ear for Telugu heard in the same sound, for the big brain."""
            found = heard.get("free") or heard.get("ear")
            if heard.get("begun") or not found or not (self.brain and self.brain.use_big()) or not heard.get("free") and self.recognizer.confidence >= speech.SURE:
                return ""  # Clear English, after English: nothing to gain by waiting for the other ear.
            said = found.result()
            heard["second"] = said[0] if said[0] and said[-1] >= 0.45 else ""
            return heard["second"]

        given_up = [0]

        def early(audio):
            """Understand the words during a pause. Returns True to act at once, how long to keep waiting, or None if the user spoke on meanwhile."""
            waiting = getattr(self.mic, "waiting", None)

            def still_quiet():
                """Called before everything that takes a while. Half a sentence isn't worth it, and he would hear the rest too late."""
                if waiting and given_up[0] < 3 and isinstance(sound := waiting(), list) and speech.goes_on(audio, sound):
                    raise TalkingAgain
            self._still_quiet = still_quiet
            try:
                return understand(audio)
            except TalkingAgain:
                given_up[0] += 1
                heard.pop("text", None)
                return None
            finally:
                self._still_quiet = lambda: None

        def understand(audio):
            heard["owner"] = self._helpers.submit(self._score_voice, audio)  # At the same time as the words.
            if self._names and len(self._names) < 4 and len(audio) > speech.RATE and self._names[-1].done():
                self._names.append(self._helpers.submit(names.on_screen))  # Once more, because the page may have changed or moved since.
            # Someone who just spoke Telugu probably does so again, so start on that at the same time.
            heard["ear"] = heard["thing"] = heard["begun"] = heard["job"] = None
            heard["free"] = self._hear_free(audio, heard) if self.telugu and self.free_telugu else None
            both = not heard["free"] and self.settings.telugu and self.free_telugu and self.brain and self.brain.use_big()
            heard["ear"] = self._helpers.submit(self.free_telugu.ear.write, audio) if both else None  # The big brain gets what both ears heard.
            heard["samples"], heard["text"], heard["telugu"] = len(audio), words(audio, quick=True), ""
            heard["audio"], heard["clear"] = audio, self.recognizer.confidence >= speech.SURE
            heard["pattern"] = None if heard["clear"] else self._helpers.submit(self._pattern_of, audio)
            self._still_quiet()
            request = left(self._clean(heard["text"]))
            known = is_complete(request) and is_certain(request)
            if not known and self.recognizer.confidence > CLEAR_ENOUGH and self._worked_out_before(heard, request, heard["text"], ""):
                return NAMED
            turned = names.in_telugu_order(request) if self.settings.telugu and not known and not ahead["did"] else ""  # Telugu, though every word looks English.
            if turned and is_complete(turned) and is_certain(turned):  # "YouTube open jey".
                heard["text"], request, known = turned, turned, True
            if not known and (thing := self._named_thing(turned or request)):
                heard["text"] = turned or heard["text"]
                heard["thing"], heard["other"], heard["sounds"], heard["second"] = (self._clean(turned) if turned else request, thing), False, "", ""
                return NAMED  # Clear, but there may be more to come: "open PCA and download it".
            heard["second"], asked = "", False
            by_name = not known and _may_be_a_name(phrases.parse_steps(request)) and bool(names.wanted(request))
            if (turned and not known or by_name or not known and self.settings.telugu and names.does_it(request)) and self._spoken_thing(heard, request):  # "Open the SVN assignment" on a page with SVM.
                heard["text"], heard["other"] = heard["thing"][0], False
                return NAMED
            if not known and not by_name and self.brain and self.brain.use_big() and self.recognizer.confidence > CLEAR_ENOUGH and len(request.split()) > 2 and phrases.wants_doing(request) and not phrases.parse_steps(request) and not phrases.is_long(request):
                heard["begun"] = True  # Sensible words, heard well enough. Claude can think while the other ear still listens.
                self.brain.think_ahead(request, self._glance, lambda: heard["owner"].result()[0])
            unsure_name = by_name and self.recognizer.confidence < speech.SURE or len(request.split()) < 8 and self.recognizer.confidence < UNSURE and not phrases.parse_steps(request)  # "Place Vivaldi" was "play Srivalli". The ear for Telugu writes such names well.
            unclear = self.recognizer.confidence < (UNSURE if known else speech.SURE) and len(audio) < 5 * speech.RATE  # Perhaps a common command with an accent.
            if known and self.recognizer.confidence < speech.SURE and self.free_telugu and self.settings.telugu and commands.switches(request) and (rather := self._which_way(audio, heard, request, words)):
                heard["text"], request = rather, self._clean(rather)
            if (not known or unclear) and not turned and self.settings.telugu and self.free_telugu and (not heard["text"] or unsure_name or unclear or names.verb_last(request)):  # Nothing, or "Maya mail open tree": the other ear knows better.
                heard["free"] = heard["free"] or self._hear_free(audio, heard)
                said, sure = heard["written"].result()
                self._still_quiet()
                asked = sure >= indic.SURE and (names.asks_in_telugu(said) or bool(indic.song(said) or commands.in_telugu(said)))
            if not known and heard["free"] and self._spoken_thing(heard):
                heard["text"], heard["other"] = heard["thing"][0], False
                return NAMED
            heard["raw"] = (heard["text"], heard["written"].result()[0] if heard["free"] and heard.get("written") else "")
            if (mine := self._by_its_sound(heard, request, known)) and (known or phrases.parse_steps(mine)):
                heard["text"], heard["other"], heard["telugu"] = mine, False, ""
                return True
            if not known and (mine := mine or self._own.known(*heard["raw"])):  # It sounded like this before, and then turned out to be that.
                if is_certain(mine) and is_complete(mine):
                    heard["text"], heard["other"], heard["telugu"] = mine, False, ""
                    return True
                if thing := self._named_thing(mine):
                    heard["text"], heard["other"], heard["telugu"], heard["thing"] = mine, False, "", (self._clean(mine), thing)
                    return NAMED
            if not known and self._worked_out_before(heard, request, *heard["raw"]):
                return NAMED
            if unclear and heard["free"] and (command := self._by_sound(heard, heard["text"])) and not (known and re.search(r"\d", request) and phrases.parse_steps(command) != phrases.parse_steps(request)):
                heard["text"], heard["other"], heard["telugu"] = command, False, ""
                return True if is_complete(command) else 0.5

            if known and unclear and heard["free"] and heard["written"].result()[1] >= 0.5 and not telugu.by_heart(heard["written"].result()[0]) and commands.agree(request, heard["written"].result()[0]):
                return True  # "Volume 45", and వాల్యూమ్ ఫార్టీ ఫైవ్.

            def carefully():
                """Listen once more, with care, for a command in English with an accent. Returns how long to keep waiting, or None if it wasn't one."""
                self._still_quiet()
                quickly, careful = heard["text"], words(audio)
                listened.append(careful)
                command = left(self._clean(careful))
                heard["nothing"] = not (quickly or careful or said_in_telugu)  # Three times nothing: it was only a sound.
                if thing := self._named_thing(command):
                    heard["text"], heard["other"], heard["telugu"], heard["thing"] = command, False, "", (command, thing)
                    return NAMED
                if command != self._clean(quickly) and self._spoken_thing(heard, command):
                    heard["text"], heard["other"] = heard["thing"][0], False
                    return NAMED
                if not (command and is_certain(command) and phrases.parse_steps(command) and self.recognizer.confidence > UNSURE and not repeats(careful)):
                    command = self._by_sound(heard, quickly, careful)
                if command:
                    heard["text"], heard["other"], heard["telugu"] = command, False, ""
                    return True if is_complete(command) else 0.5
            listened, said_in_telugu = [], (heard["written"].result()[0] if heard["free"] else "")
            if unclear and not known and heard["free"] and not (telugu.by_heart(said_in_telugu) or telugu.nearly(said_in_telugu) or names.asks_in_telugu(said_in_telugu) or indic.song(said_in_telugu)) and (len(said_in_telugu.split()) <= 3 or self.recognizer.english(audio) >= 0.3):
                if (wait := carefully()) is not None:
                    return wait
            heard["other"], heard["sounds"], checked = False, "", False  # Is it another language, and nothing he knows?
            odd = re.search(r"\b\d$", request) or repeats(heard["text"])  # "Volume penchu" sounds like "Volume 5".
            enough = 0.0 if odd else UNSURE if known else speech.SURE
            letters = bool(re.search(r"[\u0900-\u0d7f]", heard["text"]))  # Telugu that was written down in Hindi letters, however sure it was.
            self._still_quiet()
            if self.settings.telugu and (letters or asked or turned and not known or self.recognizer.confidence < enough) and ((foreign := letters or asked or bool(turned) or self.recognizer.english(audio) < ENGLISH) or odd):
                checked, better = True, self._hear_telugu(audio, heard, foreign) or (turned if not known else "")
                if better:
                    heard["text"] = better
                    if heard["thing"]:
                        return NAMED
                    if thing := self._named_thing(better):
                        heard["thing"] = (self._clean(better), thing)
                        return NAMED
                    if _may_be_a_name(phrases.parse_steps(better)) and not is_certain(better) and names.wanted(better) and self._spoken_thing(heard, better):  # "Open PCI assignment", on a page with PCA.
                        heard["text"] = heard["thing"][0]
                        return NAMED
                    if self.brain and (not phrases.parse_steps(better) or self._by_sight(better)):
                        self.brain.think_ahead(self._for_ai(better, heard["telugu"]), self._glance, lambda: heard["owner"].result()[0])
                    return True if is_complete(better) else 0.5
                heard["other"] = foreign and not known
            if repeats(heard["text"]) and len(request.split()) > 5:  # It couldn't make out the sound. Once more, with care, and never act on it.
                self._still_quiet()
                heard["text"] = words(audio)
                request = left(self._clean(heard["text"]))
                if repeats(heard["text"]):
                    heard["text"] = ""
                    return 0.5
                known = is_complete(request) and is_certain(request)
            if known:
                return True
            if heard["other"] and unclear and heard["free"] and not listened and (wait := carefully()) is not None:
                return wait
            if heard["other"]:
                heard["text"] = ""  # In English it would only be nonsense.
                return 0.5
            if not self.recognizer.sure:
                self._still_quiet()
                # Start on what was probably said while listening again. If it was something else, start over.
                if self.brain and len(request.split()) > 1 and not phrases.parse_steps(request) and not phrases.is_long(request):
                    self.brain.think_ahead(request, self._glance, lambda: heard["owner"].result()[0], also())
                quickly, heard["text"] = heard["text"], listened[0] if listened else words(audio)
                request = left(self._clean(heard["text"]))
                if unclear and not (is_complete(request) and is_certain(request)) and (command := self._by_sound(heard, quickly, heard["text"])):
                    heard["text"], heard["telugu"] = command, ""
                    return True if is_complete(command) else 0.5
                if not self.recognizer.sure and (len(request.split()) < 7 or repeats(request)) and len(audio) < 5 * speech.RATE and not self._understands(request):
                    better = self.settings.telugu and not checked and self._hear_telugu(audio, heard, foreign=False) or self.recognizer.command(audio, self._understands)
                    if better:
                        heard["text"], request = better, self._clean(better)
            if is_complete(request) or self._again(request):
                return True
            if phrases.asks_to_show(request):
                return 0.7
            if phrases.is_long(request):
                return 1.8  # Describing a routine takes thought, so allow longer pauses.
            known = phrases.parse_steps(request)
            if known and self._by_sight(request):
                self.brain.think_ahead(request, self._glance, lambda: heard["owner"].result()[0], also())
            if known:
                return 1.0 if known[-1][0] in FREE_TEXT and not known[-1][1].get("play") else 0.5
            if self.brain and len(request.split()) > 1:
                self.brain.think_ahead(request, self._glance, lambda: heard["owner"].result()[0], also())
            return 0.5

        called, self._just_called = self._just_called, False
        patience = CALL_PAUSE if called else self._listen_until - time.monotonic()
        audio = speech.record_command(
            self.mic, self._stop_now.is_set, start_timeout=patience,
            end_silence=0.6, skip=skip, during=while_talking, give_way=lambda: not self._jobs.empty() or self._mic_changed(), early=early, before=14 if greeted else 8, room=self._room, rouse=lambda: self._helpers.submit(self.recognizer.rouse),
            hear=lambda block: self.wake and not called and self.wake.heard(block, sure_only=True) and called_again.append(True))
        if audio is None and (called or called_again) and self._jobs.empty() and not self._stop_now.is_set():
            self._greet()  # Only "Hey Jarvis", with no command straight after it.
            return
        # The early words are still right if only silence followed them.
        # Understanding them may have taken a while, so it isn't about how much came after.
        only_silence = audio is not None and "text" in heard and (len(audio) - heard["samples"] <= speech.RATE * 1.2 or speech.only_silence(audio[heard["samples"]:]))
        if audio is None:
            return
        if not self._is_owner(audio, heard.get("owner"), only_silence and heard.get("telugu") and self._perhaps_harmless(heard["text"])):
            if self._unclear and (called or greeted):
                self._ask_again()  # He was just called, so it was probably for him, and only too short or too soft.
            return
        # Being asked less needs a clear match, without the allowance for very short commands.
        self.trusted = bool(self.settings.only_my_voice and self.matcher and self.matcher.learned
                            and heard.get("owner") and heard["owner"].result()[1] >= self.matcher.threshold)
        self.emit("status", state="thinking")
        text = heard["text"] if only_silence else words(audio)
        request = self._clean(text)
        if self._practicing:
            self._read = request, only_silence and heard.get("raw") or (text, "")
            self._read_sound = heard.get("audio") if only_silence else audio
            return
        if ahead["did"]:
            self.emit("info", text=f"Already done while you were speaking: {quick.describe(ahead['did'])}.")
            text = request = left(request)
            self._browser = next(filter(None, map(phrases.browser_of, reversed(ahead["did"]))), None)
        if called_again and request and not (phrases.parse_steps(request) or phrases.is_goodbye(request)):
            # The wake word was heard, but written down as something else, such as "Hey Travis, open YouTube".
            said = request.split()
            rest = [" ".join(said[n:]) for n in (1, 2) if phrases.parse_steps(" ".join(said[n:])) or phrases.is_goodbye(" ".join(said[n:]))]
            text = request = rest[0] if rest else request if len(said) > 3 else ""
        if request:
            said = only_silence and heard.get("telugu")
            self._second = heard.get("second", "") if only_silence else ""
            self._thing = heard.get("thing") if only_silence else None
            self._job_known = heard.get("job") if only_silence else None
            self.telugu = bool(said)
            if ownway._WRONG.fullmatch(request.strip(" .!,")):
                self._sounds.was_wrong()
            if self._own.was_wrong(request):
                self.emit("info", text="Then that was something else. I won't take it for that again.")
            self._steps, by_name, self._not_clean, self._app_then, self._listed = [], bool(self._thing), False, self._app_in_front(), set()
            self._handle(text, spoken=True, expected=called or greeted, said=said or "")
            self._learn_from(request, heard.get("raw") or (text, ""), by_name)
            self._helpers.submit(self._learn_the_sound, request, heard if only_silence else {}, by_name, list(self._steps), self.trusted and not self._not_clean)
        elif not text and (called or greeted) and not (called_again or heard.get("echo")):
            self.telugu = bool(heard.get("other"))
            if self.trusted and heard.get("raw"):
                self._own.missed(*heard["raw"])
                self._missed_sound = time.monotonic(), heard.get("pattern")
            self._ask_again()  # He was just called, so whatever it was, it was meant for him.
        elif len(text.split()) <= 1 and time.monotonic() - self._acted < 3:
            self._idle(keep_sound=True)  # The end of "Mute, Jarvis", when "Mute" was already done.
        elif called_again or phrases.names_me(text):  # "Hey Jarvis" again, during a conversation.
            self._greet()
        else:
            if self.trusted and heard.get("raw"):
                self._own.missed(*heard["raw"])
                self._missed_sound = time.monotonic(), heard.get("pattern")
            if heard.get("other"):
                self.emit("info", text=f"Ignored, because it wasn't English or a command in Telugu that I know. It sounded like: {heard['sounds'] or '?'}")
            elif not text:
                self.emit("info", text="Heard something, but not clearly enough to make out words.")
            self._idle(keep_sound=True)

    def _learn_the_sound(self, request: str, heard: dict, by_name: bool, steps: list, sure_who: bool) -> None:
        """After a command. If it was heard clearly, its sound is kept. If the user had to say it twice, so is the first one, once both sound the same."""
        try:
            if not sure_who or heard.get("audio") is None:
                return
            (when, missed), now = self._missed_sound, heard["pattern"].result() if heard.get("pattern") else self._pattern_of(heard["audio"])
            if not steps:
                self._missed_sound = time.monotonic(), heard.get("pattern")
                return
            self._missed_sound = (float("-inf"), None)
            if not (by_name or phrases.parse_steps(request)) or len(steps) != 1:
                return
            if heard.get("clear"):
                self._keep_sound(request.lower(), now)
            if missed and time.monotonic() - when < ownway.SOON and self._sounds.same(now, missed.result()):
                self._keep_sound(request.lower(), missed.result())
        except Exception as error:  # Never in the way of the next command.
            self.emit("info", text=f"I couldn't keep how that sounded: {type(error).__name__}")

    def _learn_from(self, request: str, raw: tuple[str, str], by_name: bool = False) -> None:
        """Something was said and dealt with. If nothing came of it, saying it again will show what it was."""
        if not self.trusted:
            return  # Only from the user's own voice.
        if not self._steps:
            self._own.missed(*raw)
        elif by_name or phrases.parse_steps(request):
            if sounded := self._own.understood(request, raw, self._steps):
                self.emit("info", text=f"Learned: when it sounds like \"{sounded}\", you mean \"{request}\".")
        elif not self._not_clean and not self._job_done:
            there = self._on_screen()
            if learned := self._own.worked_out(raw, self._by_their_names(there), self._app_then, {thing.name for thing in there}):
                self.emit("info", text=f"Learned: \"{next(filter(None, raw))}\" means {learned}. From now on I do that at once.")

    def _first_words(self, audio, greeted: bool) -> tuple[str, bool]:
        """What was said so far, and whether it was surely the owner. Runs beside the listening."""
        text = self.recognizer.text(audio, quick=True)
        if greeted:
            text = self._without_greeting(text)
        clear = self.recognizer.confidence > UNSURE
        if not clear or repeats(text) or stutters(text) or not phrases.finished_parts(self._clean(text)):  # "వాల్యూమ్ తగ్గించు" became "Volume 1, Volume 1, Volume 1", and he did it.
            return "", False
        if self.settings.telugu and self.recognizer.english(audio) < ENGLISH:  # Telugu, which only looks like an English command until now.
            return "", False
        matches, score = self._score_voice(audio)
        return text, matches and (not self.settings.only_my_voice or not (self.matcher and self.matcher.learned) or score >= self.matcher.threshold)

    def _score_voice(self, audio) -> tuple[bool, float]:
        if not (self.settings.only_my_voice and self.matcher and self.matcher.learned):
            return True, 1.0
        return self.matcher.is_owner(audio)

    @staticmethod
    def _harmless(name: str, args: dict) -> bool:
        """Is this something that a voice may do that matches only roughly?"""
        return name in FOR_ROUGH_MATCHES and not (name == "press_keys" and args.get("keys") not in ("ctrl+t", "ctrl+w"))

    def _perhaps_harmless(self, request: str) -> bool:
        """False if it is surely more than that. What the AI makes of it is checked again before it is done."""
        return all(self._harmless(*step) for step in phrases.parse_steps(self._clean(request)) or [])

    def _is_owner(self, audio, already=None, roughly=False) -> bool:
        """Is it the user's voice? roughly: it may match less well, because it is a harmless command in Telugu."""
        matches, score = already.result() if already else self._score_voice(audio)
        self._unclear = False
        self.rough = bool(not matches and roughly and self.matcher.telugu is None and score >= ROUGHLY)
        if self.rough:
            return True
        if already and not matches:
            matches, score = self._score_voice(audio)  # The whole recording may match better than the first part.
        if not matches and self.mic and isinstance(also := self.mic.elsewhere(len(audio)), np.ndarray):  # The same moment through the other microphone has to match just as well.
            there, its = self._score_voice(also)
            matches, score = there, max(score, its)
        if not matches and score == 0.0:  # Not another voice: there was hardly any speech in it, such as a cough, a click or half a word.
            self._unclear = True
            self.emit("info", text="Heard a sound, but too little speech in it to understand.")
        elif not matches:
            self.emit("info", text=f"Ignored a voice that didn't match yours (scored {score:.2f}, "
                                   f"needs {self.matcher.needed(audio):.2f}).")
        return matches

    def _learn_voice(self) -> None:
        """Have the user read a few sentences, and remember how their voice sounds."""
        if not (self._can_listen() and self.matcher):
            self.emit("error", text="I can't learn your voice while the microphone or voice matching isn't working.")
            return
        self._stop_now.clear()
        self._in_conversation, self._listen_until = False, 0.0
        recordings = []
        in_telugu = TELUGU_SENTENCES if self.settings.telugu else []
        # If only the Telugu is missing, that is enough.
        in_english = [] if self.matcher.learned and in_telugu and self.matcher.telugu is None else SENTENCES
        sentences = [*in_english, *in_telugu]
        try:
            for number, sentence in enumerate(sentences, 1):
                self.emit("learn", text=sentence, number=number, total=len(sentences))
                recording = self._hear_sentence(sentence, number > len(in_english))
                if recording is None:
                    self.emit("info", text="Cancelled. Nothing was changed." if self._stop_now.is_set() else
                              "I couldn't hear you, so nothing was changed. Check the microphone below.")
                    return
                recordings.append(recording)
            scores = self.matcher.learn(recordings[:len(in_english)] or None, recordings[len(in_english):] or None)
            self.settings.only_my_voice = True
            self.settings.save()
            self.emit("learned", scores=scores)
            self._say("From now on I'll only act on your voice")
        except ValueError as error:
            self.emit("error", text=f"{error} Please try again somewhere quieter. Nothing was changed.")
        finally:
            self.emit("learn_done")
            self._idle()

    def _practice(self) -> None:
        """The user reads common commands aloud. What he doesn't understand at once, he remembers by how it sounded. Nothing is carried out."""
        if not self._can_listen():
            self.emit("error", text="I can't practice while the microphone isn't working.")
            return
        self._stop_now.clear()
        brain, self.brain, results = self.brain, None, []  # Nobody has to think about these.
        self._practicing = True
        try:
            for number, (line, command) in enumerate(PRACTICE, 1):
                self.emit("learn", text=line, number=number, total=len(PRACTICE))
                tries = self._read_aloud(command)
                if tries is None:
                    break
                results.append((line, tries))
        finally:
            self._practicing, self.brain = False, brain
            self._in_conversation, self._listen_until = False, 0.0
            self.emit("learn_done")
        if results:
            at_once = sum(tries[0][0] for _, tries in results)
            learned = sum(not tries[0][0] and any(one[2] for one in tries) for _, tries in results)
            words = f"I understood {at_once} of {len(results)} at once" + (f", and learned how {learned} more sound from you" if learned else "")
            self.emit("info", text=words + ".")
            self._keep_practice(results)
            self._say(words)
        else:
            self.emit("info", text="Stopped. Nothing was changed.")
        self._idle()

    def _read_aloud(self, command: str) -> list[tuple[bool, tuple, bool]] | None:
        """One command, read once, or twice if it wasn't understood: (was it understood, what both ears wrote, was it learned). None if the user stopped or is silent."""
        tries, silent = [], 0
        while len(tries) < 2:
            self._read, self._in_conversation, self._listen_until = None, True, time.monotonic() + 15
            self._greeted = self._just_called = False
            self.mic.flush()
            self._listen()
            if self._stop_now.is_set():
                return None
            if self._read is None:  # Silence, or another voice.
                silent += 1
                if silent >= 2:
                    self.emit("info", text="I didn't hear you, so I stopped the practice.")
                    return None
                continue
            request, raw = self._read
            self._keep_sound(command, self._pattern_of(self._read_sound))
            if _means(request, command):
                return [*tries, (True, raw, False)]
            tries.append((False, raw, self._own.teach(command, raw)))
            if len(tries) < 2:
                self.emit("info", text=f"That sounded like \"{next(filter(None, raw), '?')}\". Once more, please.")
        return tries

    def _keep_practice(self, results: list) -> None:
        """What was read, and what the ears made of it, so that it can be looked at later. Only words, on this PC."""
        lines = [f"Practice on {time.strftime('%d %B %Y, %H:%M')}", ""]
        for line, tries in results:
            lines += [f"{'at once' if tries[0][0] else 'learned' if any(one[2] for one in tries) else 'missed'}: {line}" + "".join(f"\n      heard: {raw[0] or '-'} | {raw[1] or '-'}" for right, raw, _ in tries if not right)]
        try:
            ownway.PRACTICED.write_text("\n".join(lines) + "\n", encoding="utf-8")
        except OSError:
            pass

    def _hear_sentence(self, sentence: str, in_telugu: bool = False):
        """Record one sentence. Returns None if nothing was heard in three tries, or the user cancelled."""
        for attempt in range(3):
            self.emit("status", state="learning")
            self.mic.flush()
            recording = speech.record_command(self.mic, self._stop_now.is_set, start_timeout=20, end_silence=1.1, room=self._room)
            if self._stop_now.is_set():
                return None
            heard = "" if recording is None else self.recognizer.telugu(recording, lambda _: False)[1] if in_telugu else self.recognizer.text(recording)
            # The voice matters here, not the exact words, so accept a second try even if it was misheard.
            if similarity(sentence, heard) >= 0.45 or (attempt and len(heard.split()) >= min(3, len(sentence.split()))):
                return recording
            self.emit("info", text=f'I heard "{heard}". Please read the sentence again.' if heard
                      else "I didn't hear anything. Please read the sentence aloud.")
        return None

    def _clean(self, text: str) -> str:
        return phrases.clean(text, self.settings.wake_word.split("_")[-1])

    def _handle(self, text: str, spoken: bool, expected: bool = False, said: str = "") -> None:
        self._stop_now.clear()
        self._overheard.clear()
        self._touch.forget()
        self._said, self._weighed, self._busy, self._called = "", True, True, False
        self._second = self._second if spoken else ""
        try:
            self._carry_out(text, spoken, expected, said)
        finally:
            self._busy, self._second = False, ""

    def _carry_out(self, text: str, spoken: bool, expected: bool, said: str) -> None:
        self.trusted, self.rough = self.trusted and spoken, self.rough and spoken
        self.telugu = self.telugu and spoken
        self.emit("heard", text=f"{said} ({text})" if said and said != text else text)
        self.emit("status", state="thinking")
        request = self._clean(text)
        if spoken and phrases.is_goodbye(request):
            reply = self._in_telugu(phrases.address("I'll be right here", self.settings.call_me))
            self.emit("reply", text=reply)
            self._say(reply, can_interrupt=False)
            self._called = False  # Also when it was "Stop listening, Jarvis", which has his name in it.
            self._end_conversation()
            return
        self._did, began = [], time.monotonic()
        if self.brain and hasattr(getattr(self.brain, "big", None), "leave") and not all(name in ASIDE for name, _ in phrases.parse_steps(request) or [("", {})]):
            self.brain.big.leave()  # Something new, so the last job isn't checked any more.
        try:
            reply = self._reply_to(request, said)
            if reply is not None:
                self.history.note(request, list(dict.fromkeys(self._did)), time.monotonic() - began)
        except Exception as error:
            reply = "Something went wrong with that"
            self.emit("error", text=f"{type(error).__name__}: {error}")
        if reply is None and expected:  # He was just called, so it wasn't overheard talk.
            self._listen_until = time.monotonic() + max(FIRST_WAIT, self.settings.keep_listening_seconds)
            self._ask_again()
            return
        if reply is None and spoken:
            # Overheard talk. It doesn't extend the conversation, so a video can't keep it going forever.
            self.emit("info", text="Ignored, because it didn't sound like it was for me.")
            self._idle(keep_sound=True)
            return
        if reply is None:
            reply = "Sorry, I didn't catch that"
        reply = self._only_what_matters(reply)
        if reply:
            self._replies += 1
            if self._replies % 6 == 0:  # Saying "Boss" every time would be tiring.
                reply = phrases.address(reply, self.settings.call_me)
            reply = self._in_telugu(reply)
            self.emit("reply", text=reply)
            self._say(reply)
            if self._answer_call():
                return
        if spoken:
            follow_up = FIRST_WAIT if reply.endswith("?") else 0
            self._listen_until = time.monotonic() + (self.settings.keep_listening_seconds or follow_up)
        self._acted = time.monotonic()
        self._idle(keep_sound=not reply)
        self._keep_the_next()

    def _only_what_matters(self, reply: str) -> str:
        """What he says out loud. That something is done can be seen, so it is only written in the window."""
        if re.match(r"\(done\)", reply, re.I):
            if shown := reply[6:].strip(" .:-"):
                self.emit("info", text=shown)
            return ""
        return "" if re.fullmatch(r"(?:all )?done[.!]?", reply.strip(), re.I) else reply

    def _reply_to(self, request: str, said: str = "") -> str | None:
        """Carry out a request. Returns None if the AI thinks it was not meant for it."""
        self.request, self.read_outside_text, self.behind = request, False, None
        if _WANTS_PRACTICE.fullmatch(request):
            self._jobs.put(("practice", None))
            self.emit("show")
            return "Read what you see in my window"
        if self.brain and (found := phrases.in_background(request)):
            return self._behind(*found)
        if self.brain and phrases.forgets_talk(request):
            self.brain.forget_talk()
            self._last = None
            return "Forgotten. What's next?"
        self._named = phrases.which_browser(request)[0]
        thing, self._thing = self._thing, None
        if thing and thing[0] == request and not self.show_first and not self.rough:
            args = {"name": thing[1].name, "x": thing[1].place[0], "y": thing[1].place[1]}
            result = run_tool("click_named", args, self)
            self.emit("action", name="click_named", result=result)
            self._keep_for_again("click_named", args, result)
            if not result.startswith("FAILED"):  # Otherwise it is looked for in the usual ways.
                return short_reply("click_named", result)
        job, self._job_known = self._job_known, None
        self._job_done = bool(job and not self.show_first and not self.rough and self._do_again(job))
        if self._job_done:
            return ""
        routine = None if self.rough else extras.find_routine(request)
        steps = [("run_routine", {"name": routine})] if routine else self._about_mark(request) or self._other_browser(request) or phrases.parse_steps(request) or self._again(request) or []
        if steps and self._by_sight(request) and not (steps[0][0] == "click_on" and exactly_one(steps[0][1]["name"])):
            steps = []  # "The third video": the big brain sees which one is meant, also beside another video.
        if not steps and (wish := phrases.asks_to_show(request)):
            return self._show(*wish)
        if found := phrases.about_showing_first(request):
            what, rest = found
            if what in ("on", "off"):
                self.show_first = what == "on"
                return "From now on I tell you what I'm going to do, and ask first" if self.show_first else "I'll do things straight away again"
            return "I would " + self._intention(rest)
        if self.show_first and not (steps and all(name in ASIDE | {"scroll"} for name, _ in steps)):
            if not self.confirm("I would " + self._intention(request, steps)):
                return "Okay, I left it alone"
        if (len(steps) > 1 or said and steps and steps[0][1].get("action") == "switch_to") and not all(_exists(*step) for step in steps):
            if len(steps) == 1 and not _ON_A_PC.search(request):
                return None  # "Mum went to the market" was translated as "go to mom's market", and people say "let's go to the canteen".
            steps = [] if self.brain else steps  # A part was probably misheard, so let the AI work out what was meant.
        replies = []
        browser, self._browser = self._browser, None
        for number, (name, args) in enumerate(steps, 1):
            self.in_a_hurry = number == len(steps)  # After the last one nothing has to be waited for.
            if browser and name in ("open_website", "web_search") and not args.get("browser"):
                args = {**args, "browser": browser}  # Opened while the user was still speaking.
            result = run_tool(name, args, self)
            self.in_a_hurry = False
            if result.startswith("FAILED") and self.brain and not replies:
                break  # The AI may find another way.
            self.emit("action", name=name, result=result)
            self._keep_for_again(name, args, result)
            replies.append(short_reply(name, result))
            if not result.startswith("OK") or self._stop_now.is_set():
                break
        if replies:
            return ". ".join(filter(None, replies))
        if not self.brain:
            return "I don't know that command yet"
        if asked := about_jobs(request):
            reply = self._about_jobs(*asked)
            if reply is not None:
                return reply
        other = {"other": self._second} if self._second and not said else {}
        return self._work(lambda: self.brain.ask(self._for_ai(request, said), self._act, self.stopped, self._look, self._saw, self.settled_look, self._corrections, **other))

    @staticmethod
    def _wishes() -> list[str]:
        window = winapi.current_window() if extras.WISHES_FILE.exists() else None
        return extras.wishes(window.title if window else "", window.process if window else "") if extras.WISHES_FILE.exists() else []

    def _intention(self, request: str, steps: list | None = None) -> str:
        """What he would do for a request, in words. Nothing is done."""
        steps = steps or phrases.parse_steps(request)
        if not steps and self.brain:
            thought = self.brain._first_thought(request, self._look)
            if thought["do"] == "click":
                place = thought["picture"].position(thought["x"], thought["y"])
                self.emit("point", place=place, text=f"I would click {thought['target']}")
                threading.Timer(6, lambda: self.emit("point", place=None, text="")).start()
                return f"click {thought['target']}"
            if thought["do"] == "say":
                return "just answer: " + (thought.get("reply") or thought["value"])
            steps = thought["value"] if thought["do"] == "steps" else None
        return quick.describe(steps) if steps else f"look at the screen and do it step by step: {request}"

    # --- Longer jobs: corrections, pausing and going on ---

    def _work(self, ask) -> str | None:
        """Run something that may become a longer job, which the user can correct or pause while it runs."""
        self._working, self._pause, self.brain.job = True, False, None
        while not self._typed.empty():
            self._typed.get_nowait()
        screen.keep_out(True)
        try:
            reply = ask()
        finally:
            self._working = False
            screen.keep_out(False)
        job = self.brain.job
        if job is None:
            return reply
        if self._pause:
            self.jobs.keep(job)
            return f'Paused. Say "go on" when I should finish {job.name}'
        if reply == "Stopped" and job.done:
            self.jobs.keep(job)
        else:
            self.jobs.drop(job)
        return reply

    def _behind(self, task: str, app: str) -> str:
        """Do a job in the window that is in front now, or in this app, while the user goes on with something else."""
        window = find_window(app) if app else winapi.current_window()
        if window is None or not self.settings.see_screen:
            return "Open the window first that I should work in"
        self.behind = window.hwnd
        self.emit("info", text=f"Working in the background in {window.title[:60]}. The mouse is yours.")
        try:
            return self._work(lambda: self.brain.work(task, self._act, self.stopped, self._look_behind, self._corrections))
        finally:
            self.behind = None

    def _look_behind(self):
        """A picture of the window he works in, once it has stopped changing."""
        from PIL import ImageChops

        from . import background
        last, until = None, time.monotonic() + 2.5
        while not self.stopped():
            picture = background.picture(self.behind)
            if picture is None:
                return None
            small = picture.full.reduce(12).convert("L")
            if last is not None and (max(ImageChops.difference(small, last).getextrema()) < 24 or time.monotonic() > until):
                self._saw(picture)
                return picture
            last = small
            time.sleep(0.08)
        return None

    def _corrections(self) -> str:
        """What the user has just said or typed about the job that is running. Small commands are done on the side."""
        words, self._said = self._said, ""
        if not words and not self._typed.empty():
            words = self._typed.get_nowait()
        if not words:
            return ""
        meaning = while_working(words)
        if meaning == "pause":
            self._acted_on()
            self._pause = True
            self._stop_now.set()
            return ""
        aside = phrases.parse_steps(words)
        if aside and all(name in ASIDE for name, _ in aside):
            self._acted_on()
            for name, args in aside:
                self.emit("action", name=name, result=run_tool(name, args, self))
            return ""
        if meaning == "correct":
            self._acted_on()
            self.emit("info", text=f"Changing it: {words}")
            return words
        self.emit("info", text="Heard that. It comes next.")
        return ""

    def _about_jobs(self, what: str, name: str) -> str | None:
        if what == "list":
            return self.jobs.spoken()
        if what == "drop all":
            self.jobs.waiting.clear()
            return "All of them are gone"
        job = self.jobs.find(name)
        if job is None:
            return None if name or not self.jobs.waiting and what == "drop" else "Nothing is waiting" if what == "go on" else None
        self.jobs.drop(job)
        if what == "drop":
            return f"I dropped it: {job.name}"
        self.request, job.since = job.task, time.monotonic()  # What was asked then says what he may do now.
        self.emit("info", text=f"Going on with: {job.name}")
        return self._work(lambda: self.brain.work(job, self._act, self.stopped, self.settled_look, self._corrections))

    # --- Again, and a bit more ---

    def _keep_for_again(self, name: str, args: dict, result: str) -> None:
        self._not_clean = self._not_clean or not result.startswith("OK")
        if result.startswith("OK"):
            self._did.append(quick.describe([(name, args)]) if name != "work_step" else "worked on the screen")
            self._steps.append((name, args))
        if result.startswith("OK") and name in ("open_website", "web_search"):
            self._web = time.monotonic(), name, dict(args)
        if result.startswith("OK") and once_more(name, args, "again", False):
            self._last = time.monotonic(), name, dict(args)

    def _other_browser(self, request: str) -> list | None:
        """"I said Chrome, not Edge": what was opened last, now in that browser."""
        browser = phrases.other_browser(request)
        if not browser:
            return None
        if self._web and time.monotonic() - self._web[0] < 180:
            return [(self._web[1], {**self._web[2], "browser": browser})]
        return [("open_app", {"name": browser.capitalize()})]

    def _again(self, request: str) -> list | None:
        """"Again" or "a bit more", as the action it means."""
        asked = phrases.asks_again(request)
        if not asked or not self._last or time.monotonic() - self._last[0] > REPEATS:
            return None
        step = once_more(*self._last[1:], *asked)
        return [step] if step else None

    # --- Showing instead of doing ---

    def _show(self, kind: str, task: str) -> str:
        """Point at the right places on the screen, one after the other. The user does the steps."""
        if not self.brain:
            return "I need the AI for that, and it isn't running"
        if not self.settings.see_screen:
            return "I can't see your screen. Turn on See screen in my window, and I'll show you"
        try:
            if kind == "where":
                if place := self.locate(task):
                    self._point(place, task[:1].upper() + task[1:])
                    self._wait_for_user("click", most=12)
                    return ""
                if not guide.settings_page(task):
                    return f"I can't see {task} on the screen"
            if page := guide.settings_page(task):
                self._say_shown(f"That's in Settings, under {page[1]}. I'm opening it for you.")
                os.startfile("ms-settings:" + SETTINGS_PAGES[page[0]])
                time.sleep(1.2)
            reply = guide.show(self.brain, task, self.settled_look, self._show_step, self._wait_for_user, self.stopped)
            if reply == "do it":
                self.emit("point", place=None, text="")
                return self._work(lambda: self.brain.work(task, self._act, self.stopped, self.settled_look, self._corrections))
            if reply == "That's it" and phrases.parse_steps(task):
                reply += f'. Next time you can also just tell me: {task}'
            return reply
        finally:
            self.emit("point", place=None, text="")

    def _say_shown(self, words: str) -> None:
        self.emit("reply", text=words)
        self._say(self._in_telugu(words))

    def _show_step(self, kind: str, details: dict, words: str) -> None:
        place = None
        if details.get("x") is not None:
            place = exact_place(self, details["name"], details["x"], details["y"])
        self._point(place, words)

    def _point(self, place, words: str) -> None:
        """Show it and say it. A click while he is still talking counts, and ends the talking."""
        self._clicked = False
        self._touch.mark()
        self.emit("point", place=place, text=words)
        self.emit("reply", text=words)
        self._say(self._in_telugu(words), until=self._clicks)
        if self.mic:
            self.mic.flush()
        self._overheard.clear()

    def review(self, name: str, place=None) -> bool:
        """Show for two seconds what he is about to send. Esc, "stop" or a call stops it."""
        self.emit("point", place=place, text=f"{name} in 2 seconds. Esc or \"stop\" cancels")
        self.emit("info", text=f"{name} in 2 seconds. Press Esc or say \"stop\" to cancel.")
        ends = time.monotonic() + REVIEW
        try:
            while time.monotonic() < ends:
                if attention.is_down(attention.ESC) or self.stopped():
                    self.emit("info", text="Not sent.")
                    return False
                time.sleep(0.02)
            return True
        finally:
            self.emit("point", place=None, text="")

    def _clicks(self) -> bool:
        self._clicked = self._clicked or attention.is_down(attention.LEFT) or attention.is_down(attention.RIGHT)
        return self._clicked

    def _wait_for_user(self, kind: str, most: float = 90) -> str:
        """Until the user has done the step that is shown, or says something about it."""
        self._said = ""
        until, did = time.monotonic() + most, False
        while time.monotonic() < until:
            if self.stopped():
                return "stop"
            said, self._said = self._said.lower().strip(" .!?,"), ""
            if re.fullmatch(r"(?:okay |ok )?(?:next(?: step)?|done|okay|ok|i did(?: it| that)?|what(?:'s| is)? (?:next|now)|and now|go on|continue)", said):
                return "went on"
            if re.fullmatch(r"(?:please |just )?(?:do it|you do it|do that|do it for me|do it yourself)(?: for me| please)?", said):
                return "do it"
            if re.fullmatch(r"where|where is (?:it|that)|say (?:it|that) again|again|repeat(?: that| it)?|what", said):
                return "again"
            did = did or self._clicks() or kind in ("press", "scroll", "fill", "type", "open", "search") and self._touch.touched()
            if did and self._touch.quiet_for() > (0.5 if kind in ("click", "double") else 1.5):
                self.emit("point", place=None, text="")
                return "went on"
            time.sleep(0.03)
        return "nothing"

    def things(self, texts: bool = False) -> list | None:
        """What is on the screen now, by name, for the big brain. None for a job behind the other windows, and for what is black in the pictures."""
        from . import screen
        window = None if self.behind or not self.settings.see_screen else winapi.current_window()
        if window is None or window.process.lower() in screen.PASSWORD_APPS or screen.only_app and window.process.lower() != screen.only_app.lower():
            return None
        found = names.on_screen(boxes=True, texts=texts)
        self._listed |= {thing.name for thing in found or []}
        return found

    def bring(self, name: str, typing: bool = False) -> bool:
        """Scroll to something by its name."""
        return not self.behind and names.bring(name, typing)

    def _saw(self, picture) -> None:
        """The AI is about to act on what it saw, which limits what it may do."""
        self.seen, self.read_outside_text = picture, True

    def _look(self):
        """A picture of the screen, if the user allows it."""
        if not (self.brain and self.settings.see_screen):
            return None
        from . import screen
        wait_for_opening(2)
        try:
            return screen.take_picture()
        except OSError:
            return None  # For example while the PC is locked.

    def _glance(self):
        """The picture that was taken while the user was speaking, or a new one."""
        return self._live.picture() or self._look()

    def settled_look(self):
        """A picture of the screen once it has stopped changing, for the next step of a longer job."""
        from . import screen
        self._wait_while_used()
        still, deadline = screen.Stillness(), time.monotonic() + 2.5
        still.now()
        while not self.stopped():
            picture = self._look()
            if picture is None:
                return None
            if still.now() or time.monotonic() > deadline:  # Nothing moved while it was taken.
                self._saw(picture)
                self._touch.mark()
                return picture
            while not self.stopped() and time.monotonic() < deadline:
                time.sleep(0.05)
                if still.now():
                    break
        return None

    def _wait_while_used(self) -> None:
        """Don't fight over the mouse: if the user takes it during a longer job, go on when they are done."""
        if not self._touch.touched():
            return
        self.emit("info", text="Paused while you use the mouse or keyboard. I'll go on when you stop.")
        while not self.stopped() and self._touch.quiet_for() < 1.5:
            time.sleep(0.05)

    def plan(self, description: str) -> str:
        if not self.brain:
            raise ActionError("I need the AI for that, and it isn't running")
        return self.brain.steps(description)

    def rewrite(self, words: str, how: str) -> str:
        if not self.brain:
            raise ActionError("I need the AI for that, and it isn't running")
        return self.brain.rewrite(words, how)

    def read_screen(self, question: str) -> str | None:
        picture = self._look()
        return self.brain.read(question, picture.data) if picture else None

    # --- Drawing on the screen ---

    def outline(self, what: str, here: bool = False) -> tuple:
        """The box around something on the screen, and the screen it is on, in pixels of the desktop. here: around the mouse."""
        from . import controls, screen
        if here:
            x, y = attention.cursor()
            return (x - 60, y - 30, x + 60, y + 30), screen._monitor_box()
        picture = self._look()
        seen = self.brain.outline_of(what, picture.data) if picture else None
        if seen is None:
            return None, None
        box = (*picture.position(*seen[:2]), *picture.position(*seen[2:]))
        exact = controls.box_near(((box[0] + box[2]) // 2, (box[1] + box[3]) // 2))
        if exact and 0.35 < (exact[2] - exact[0]) * (exact[3] - exact[1]) / max(1, (box[2] - box[0]) * (box[3] - box[1])) < 2.5:
            box = exact  # What the app itself says is more exact.
        return box, picture.box

    def show_drawing(self) -> None:
        self._drew = time.monotonic()
        self.emit("drawing")

    def _about_mark(self, request: str) -> list | None:
        """Right after drawing, "make it bigger" is about the drawing."""
        change = phrases.about_mark(request) if self.drawing.marks and time.monotonic() - self._drew < 90 else None
        return [change] if change else None

    def compose(self, kind: str, wish: str, material: str = "") -> str:
        if not self.brain:
            raise ActionError("I need the AI for that, and it isn't running")
        return self.brain.compose(kind, wish, material)

    def sketch(self, about: str) -> str:
        if not self.brain:
            raise ActionError("I need the AI for that, and it isn't running")
        return self.brain.sketch(about)

    @staticmethod
    def screen_area() -> tuple:
        """The screen in use, and how much larger things are shown on it."""
        import ctypes

        from . import screen
        return screen._monitor_box(), ctypes.windll.user32.GetDpiForSystem() / 96

    def look_closer(self, what: str, position: tuple[int, int]) -> tuple[int, int]:
        """A second, zoomed look around a point, for small things such as icons."""
        closer = self.seen.zoom(position)
        point = self.brain.locate(what, closer.data)
        return closer.position(*point) if point else position

    def locate(self, what: str) -> tuple[int, int] | None:
        """Desktop position of something the user can see, found by looking at the screen."""
        picture = self._look()
        point = self.brain.locate(what, picture.data) if picture else None
        return picture.position(*point) if point else None

    def _act(self, name: str, args: dict) -> str:
        if name == "work_step" and not self.behind and self._touch.touched():
            return "PAUSED: the user is using the mouse"
        if self.rough and not self._harmless(name, args):
            result = "CANCELLED: only the owner's own voice may do that"
        elif name in ("open_website", "web_search") and self._named and not args.get("browser"):
            args = {**args, "browser": self._named}
            result = run_tool(name, args, self)
        elif self.telugu and name == "power" and args.get("action") not in ("lock", "cancel_shutdown") and not self.confirm(f"{args.get('action', 'power').replace('_', ' ').capitalize()} the PC"):
            result = "CANCELLED: the user said no"  # The AI worked this out from a translation, so it could be a mistake.
        else:
            result = run_tool(name, args, self)
        if name == "work_step":
            time.sleep(0.05)
            self._touch.mark()  # What comes after this is the user's.
        self._keep_for_again(name, args, result)
        self.emit("action", name=name, result=result)
        return result

    def _say(self, text: str, can_interrupt: bool = True, until=lambda: False) -> None:
        if self.voice and self.settings.voice_replies and not self._quit.is_set():
            self.emit("status", state="speaking")
            self._called = False
            self._talked_over.clear()
            self.voice.say(text, lambda: until() or self._interrupted() if can_interrupt else self._stop_now.is_set())
            time.sleep(0.15)  # Let the last sound leave the speakers, so it isn't heard as a command.

    def _interrupted(self) -> bool:
        """Should he stop talking? Yes when the user clicks Stop, or says "Hey Jarvis"."""
        while self.wake and self._can_listen() and not self._called and (block := self.mic.read(0)) is not None:
            self._talked_over.append(block)
            self._called = bool(self.wake.heard(block, sure_only=True))
        return self._called or self._stop_now.is_set()

    def confirm(self, description: str) -> bool:
        """Ask before a risky action. Anything other than a clear yes means no."""
        self._answer = None
        self._answered.clear()
        self.emit("confirm", text=description)
        try:
            question = self._in_telugu(description.splitlines()[0].rstrip(":"))
            asks = "చెయ్యమంటారా బాస్?" if telugu.is_telugu(question) else f"Shall I go ahead, {self.settings.call_me}?"
            self._say(f"{question}. {asks}")
            self.emit("status", state="confirming")
            self._called, can_hear = False, self._can_listen()
            if can_hear:
                self.mic.flush()  # His own "Shall I go ahead?" must never count as the answer.
            deadline = time.monotonic() + self.settings.confirm_timeout_seconds
            while time.monotonic() < deadline and not self._answered.is_set():
                if not can_hear:
                    self._answered.wait(0.2)
                    continue
                audio = speech.record_command(self.mic, self._answered.is_set, start_timeout=2, max_seconds=4,
                                              end_silence=0.6, room=self._room)
                if audio is None or not self._is_owner(audio):
                    continue
                spoken = phrases.yes_or_no(self.recognizer.text(audio))
                if spoken is None and self.telugu and self.free_telugu:
                    words, sure = self.free_telugu.ear.write(audio)
                    spoken = indic.yes_or_no(words) if sure > 0.85 else None
                if spoken is not None and not self._answered.is_set():
                    self.answer(spoken)
            return self._answer is True
        finally:
            self.emit("confirm_done")
            self.emit("status", state="busy" if self.asks_instead else "thinking")
