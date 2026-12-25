"""The background worker: waits for a command, understands it, acts and replies.

One thread owns the microphone, the AI and the actions. The window talks to it
through a queue, and it reports back through emit(event, **data).

The wake word or the shortcut starts a conversation. Until it ends, every command
is heard without the wake word. It ends when the user says "stop listening", clicks
Stop, or gives no command for settings.keep_listening_seconds.
"""
from __future__ import annotations

import queue
import re
import threading
import time
import winsound
from collections import deque
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from . import claude, everyday, extras, hands, indic, phrases, speech, startup, system, telugu, webcam
from .actions import ActionError, _helper, find_app, find_window, run_tool, short_reply, similarity, warm_up
from .settings import Settings
from .voiceprint import ROUGHLY

FIRST_WAIT = 6  # Seconds to wait for a command when conversations are turned off.
ENGLISH = 0.6  # Sounds less like English than this? Then it may be Telugu.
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
COMPLETE_WORDS = {"mute", "unmute", "pause", "play", "resume", "next", "skip", "louder", "quieter", "copy", "paste", "undo"}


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


def repeats(text: str) -> bool:
    """Is it the same few words again and again? The speech model writes that when it can't make out the sound."""
    words = re.findall(r"\w+", text.lower())
    return len(words) > 2 and len(set(words)) <= len(words) / 3 or len(words) > 7 and len(set(words)) <= len(words) / 2


def is_complete(request: str) -> bool:
    """Is this surely the whole command, so there is no need to wait and see if more is coming?"""
    if extras.find_routine(request):
        return True
    if len(request.split()) == 1:
        return request.lower() in COMPLETE_WORDS
    known = phrases.parse_steps(request)
    return bool(known and all(name in COMPLETE or args == {"action": "lock"} for name, args in known)) or phrases.is_goodbye(request)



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


def _exists(action: str, args: dict) -> bool:
    if action not in ("open_app", "close_app", "window_action") or "name" not in args:
        return True
    if find_app(args["name"], minimum=0.9):
        return True
    try:
        return action != "open_app" and bool(find_window(args["name"]))
    except ActionError:
        return False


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
        self._checks: list[float] = []  # When to see whether the graphics card still works.
        self._stumbles: list[float] = []  # When something went wrong lately.
        self._ai_again = float("-inf")  # When the AI was last started again.

    # --- Called from the window or the hotkey ---

    def submit(self, text: str) -> None:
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

    def set_paused(self, paused: bool) -> None:
        self._jobs.put(("pause", paused))

    def use_microphone(self, name: str | None) -> None:
        self._jobs.put(("mic", name))

    def announce(self, message: str) -> None:
        self._jobs.put(("say", message))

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
        if job == "text":
            self._handle(value, spoken=False)
        elif job == "listen":
            self._start_conversation(skip=0)
        elif job == "end":
            self._end_conversation()
        elif job == "learn":
            self._learn_voice()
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

    def _start_conversation(self, skip: int, called: bool = False) -> None:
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
        return phrases.is_goodbye(request) or bool(phrases.parse_steps(request)) and is_certain(request)

    @staticmethod
    def _for_ai(request: str, said: str) -> str:
        """The AI gets the Telugu words together with their translation, because it knows some Telugu itself, and translations go wrong."""
        return f"{request} (translated from Telugu: {said})" if telugu.is_telugu(said) else request

    def _hear_telugu(self, audio, heard: dict, foreign: bool = True) -> str:
        """The command in English if it was one in Telugu, or "".

        Short commands are known by heart. At the same time, another model writes down whatever was said, and that is translated."""
        free = (heard.get("free") or self._helpers.submit(self.free_telugu.hear, audio)) if foreign and self.free_telugu else None
        if free:
            rules = self._helpers.submit(self.recognizer.telugu, audio, self._understands, foreign, "first")
            words, _, sure = free.result()
            known = telugu.by_heart(words) if sure >= indic.SURE else None
            if known and self._understands(known):  # Every word is in the dictionary. That is surer than the other ear, and quicker.
                heard["telugu"] = heard["sounds"] = words
                return self._clean(known)
            meaning, said = rules.result()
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
            elif len(words.split()) < 4:  # Perhaps a short command that was hard to hear.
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
        if not (self.telugu and self.voice and self.voice.speaks_telugu):
            return reply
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

        def early(audio):
            """Understand the words during a pause. Returns True to act at once, or how long to keep waiting."""
            heard["owner"] = self._helpers.submit(self._score_voice, audio)  # At the same time as the words.
            # Someone who just spoke Telugu probably does so again, so start on that at the same time.
            heard["free"] = self._helpers.submit(self.free_telugu.hear, audio) if self.telugu and self.free_telugu else None
            heard["samples"], heard["text"], heard["telugu"] = len(audio), words(audio, quick=True), ""
            request = self._clean(heard["text"])
            known = is_complete(request) and is_certain(request)
            heard["other"], heard["sounds"], checked = False, "", False  # Is it another language, and nothing he knows?
            odd = re.search(r"\b\d$", request) or repeats(heard["text"])  # "Volume penchu" sounds like "Volume 5".
            enough = 0.0 if odd else UNSURE if known else speech.SURE
            if self.settings.telugu and self.recognizer.confidence < enough and ((foreign := self.recognizer.english(audio) < ENGLISH) or odd):
                checked, better = True, self._hear_telugu(audio, heard, foreign)
                if better:
                    heard["text"] = better
                    if self.brain and not phrases.parse_steps(better):
                        self.brain.think_ahead(self._for_ai(better, heard["telugu"]), self._look)
                    return True if is_complete(better) else 0.5
                heard["other"] = foreign and not known
            if known:
                return True
            if heard["other"]:
                heard["text"] = ""  # In English it would only be nonsense.
                return 0.5
            if not self.recognizer.sure:
                # Start on what was probably said while listening again. If it was something else, start over.
                if self.brain and len(request.split()) > 1 and not phrases.parse_steps(request) and not phrases.is_long(request):
                    self.brain.think_ahead(request, self._look)
                heard["text"] = words(audio)
                request = self._clean(heard["text"])
                if not self.recognizer.sure and (len(request.split()) < 7 or repeats(request)) and len(audio) < 5 * speech.RATE and not self._understands(request):
                    better = self.settings.telugu and not checked and self._hear_telugu(audio, heard, foreign=False) or self.recognizer.command(audio, self._understands)
                    if better:
                        heard["text"], request = better, self._clean(better)
            if is_complete(request):
                return True
            if phrases.is_long(request):
                return 1.8  # Describing a routine takes thought, so allow longer pauses.
            known = phrases.parse_steps(request)
            if known:
                return 1.0 if known[-1][0] in FREE_TEXT else 0.5
            if self.brain and len(request.split()) > 1:
                self.brain.think_ahead(request, self._look)
            return 0.5

        called, self._just_called = self._just_called, False
        patience = CALL_PAUSE if called else self._listen_until - time.monotonic()
        audio = speech.record_command(
            self.mic, self._stop_now.is_set, start_timeout=patience,
            end_silence=0.6, skip=skip, give_way=lambda: not self._jobs.empty() or self._mic_changed(), early=early, before=14 if greeted else 8, room=self._room, rouse=lambda: self._helpers.submit(self.recognizer.rouse),
            hear=lambda block: self.wake and not called and self.wake.heard(block, sure_only=True) and called_again.append(True))
        if audio is None and (called or called_again) and self._jobs.empty() and not self._stop_now.is_set():
            self._greet()  # Only "Hey Jarvis", with no command straight after it.
            return
        # The early words are still right if only silence followed them.
        only_silence = audio is not None and "text" in heard and len(audio) - heard["samples"] <= speech.RATE * 1.2
        if audio is None or not self._is_owner(audio, heard.get("owner"), only_silence and heard.get("telugu") and self._perhaps_harmless(heard["text"])):
            return
        # Being asked less needs a clear match, without the allowance for very short commands.
        self.trusted = bool(self.settings.only_my_voice and self.matcher and self.matcher.learned
                            and heard.get("owner") and heard["owner"].result()[1] >= self.matcher.threshold)
        self.emit("status", state="thinking")
        text = heard["text"] if only_silence else words(audio)
        request = self._clean(text)
        if called_again and request and not (phrases.parse_steps(request) or phrases.is_goodbye(request)):
            # The wake word was heard, but written down as something else, such as "Hey Travis, open YouTube".
            said = request.split()
            rest = [" ".join(said[n:]) for n in (1, 2) if phrases.parse_steps(" ".join(said[n:])) or phrases.is_goodbye(" ".join(said[n:]))]
            text = request = rest[0] if rest else request if len(said) > 3 else ""
        if request:
            said = only_silence and heard.get("telugu")
            self.telugu = bool(said)
            self._handle(text, spoken=True, expected=called or greeted, said=said or "")
        elif not text and (called or greeted) and not (called_again or heard.get("echo")):
            self.telugu = bool(heard.get("other"))
            self._ask_again()  # He was just called, so whatever it was, it was meant for him.
        elif len(text.split()) <= 1 and time.monotonic() - self._acted < 3:
            self._idle(keep_sound=True)  # The end of "Mute, Jarvis", when "Mute" was already done.
        elif called_again or phrases.names_me(text):  # "Hey Jarvis" again, during a conversation.
            self._greet()
        else:
            if heard.get("other"):
                self.emit("info", text=f"Ignored, because it wasn't English or a command in Telugu that I know. It sounded like: {heard['sounds'] or '?'}")
            elif not text:
                self.emit("info", text="Heard something, but not clearly enough to make out words.")
            self._idle(keep_sound=True)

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
        self.rough = bool(not matches and roughly and self.matcher.telugu is None and score >= ROUGHLY)
        if self.rough:
            return True
        if already and not matches:
            matches, score = self._score_voice(audio)  # The whole recording may match better than the first part.
        if not matches:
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
        try:
            reply = self._reply_to(request, said)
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

    def _reply_to(self, request: str, said: str = "") -> str | None:
        """Carry out a request. Returns None if the AI thinks it was not meant for it."""
        self.request, self.read_outside_text = request, False
        routine = None if self.rough else extras.find_routine(request)
        steps = [("run_routine", {"name": routine})] if routine else phrases.parse_steps(request) or []
        if len(steps) > 1 and self.brain and not all(_exists(*step) for step in steps):
            steps = []  # A part was probably misheard, so let the AI work out what was meant.
        replies = []
        for name, args in steps:
            result = run_tool(name, args, self)
            if result.startswith("FAILED") and self.brain and not replies:
                break  # The AI may find another way.
            self.emit("action", name=name, result=result)
            replies.append(short_reply(name, result))
            if not result.startswith("OK") or self._stop_now.is_set():
                break
        if replies:
            return ". ".join(filter(None, replies))
        if not self.brain:
            return "I don't know that command yet"
        return self.brain.ask(self._for_ai(request, said), self._act, self._stop_now.is_set, self._look, self._saw, self.settled_look)

    def _saw(self, picture) -> None:
        """The AI is about to act on what it saw, which limits what it may do."""
        self.seen, self.read_outside_text = picture, True

    def _look(self):
        """A picture of the screen, if the user allows it."""
        if not (self.brain and self.settings.see_screen):
            return None
        from . import screen
        try:
            return screen.take_picture()
        except OSError:
            return None  # For example while the PC is locked.

    def settled_look(self):
        """A picture of the screen once it has stopped changing, for the next step of a longer job."""
        from PIL import ImageChops
        last, deadline = None, time.monotonic() + 2.5
        while not self._stop_now.is_set():
            picture = self._look()
            if picture is None:
                return None
            small = picture.full.reduce(16).convert("L")
            if last is not None and (max(ImageChops.difference(small, last).getextrema()) < 24 or time.monotonic() > deadline):
                self._saw(picture)
                return picture
            last = small
            time.sleep(0.12)
        return None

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
        if self.rough and not self._harmless(name, args):
            result = "CANCELLED: only the owner's own voice may do that"
        elif self.telugu and name == "power" and args.get("action") not in ("lock", "cancel_shutdown") and not self.confirm(f"{args.get('action', 'power').replace('_', ' ').capitalize()} the PC"):
            result = "CANCELLED: the user said no"  # The AI worked this out from a translation, so it could be a mistake.
        else:
            result = run_tool(name, args, self)
        self.emit("action", name=name, result=result)
        return result

    def _say(self, text: str, can_interrupt: bool = True) -> None:
        if self.voice and self.settings.voice_replies and not self._quit.is_set():
            self.emit("status", state="speaking")
            self._called = False
            self._talked_over.clear()
            self.voice.say(text, self._interrupted if can_interrupt else self._stop_now.is_set)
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
            self.emit("status", state="thinking")
