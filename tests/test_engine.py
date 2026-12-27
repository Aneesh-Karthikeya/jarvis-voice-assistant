"""Conversations: when it listens, when it stops, and whose voice it obeys. No sound, models or real actions."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from voicecontrol import actions, engine, phrases
from voicecontrol.settings import Settings


def setUpModule():
    """Never write to the user's real settings file."""
    patch = mock.patch.object(Settings, "save")
    patch.start()
    unittest.addModuleCleanup(patch.stop)


def ear_for_telugu(words, english, sure, say=lambda english: None):
    """Stands in for indic.Telugu: it hears these words, whatever is said."""
    def hear(audio, written=None):
        if written:
            written((words, sure))
        return words, english, sure
    return mock.Mock(hear=hear, ear=mock.Mock(write=lambda audio: (words, sure)), meaning=lambda words, sure=1.0: english, say=say)


class Conversation:
    """An engine whose microphone 'hears' a list of lines. ("other", text) is another person's voice."""

    def __init__(self, lines, wake=True, learned=False, **settings):
        self.lines, self.clock, self.ran, self.events = list(lines), 100.0, [], []
        self.settings = Settings(voice_replies=False, **settings)
        self.engine = engine.Engine(self.settings, lambda event, **data: self.events.append((event, data)))
        jobs = self.engine._jobs
        jobs.get = lambda timeout: type(jobs).get(jobs, block=False)  # Don't wait in real time.
        self.engine.mic = mock.Mock(on=True, silent_for=lambda: 0, replaced=lambda: False, deaf=lambda: False, muted=lambda now=False: "", pending=lambda: 0, read=lambda timeout=0.2: b"")
        self.engine.wake = mock.Mock(heard=mock.Mock(side_effect=[wake] + [False] * 99))
        self.engine.recognizer = mock.Mock(text=lambda audio, quick=False: audio[1], confidence=0.0, pattern=lambda audio: None)
        self.engine.matcher = mock.Mock(learned=learned, needed=lambda audio: 0.4,
                                        is_owner=lambda audio: (audio[0] == "me", 0.7 if audio[0] == "me" else 0.1))
        self.engine.brain = mock.Mock(ask=self.ask)
        self.engine.wake.skip = 4

    def ask(self, request, run, stopped, look, saw, settled, heard=None):
        return None if "she told him" in request else f"answered {request}"

    def record(self, mic, stopped, start_timeout=6, give_way=lambda: False, **_):
        if give_way() or stopped():
            return None
        if not self.lines or self.lines[0] is None:  # None in the list means nobody speaks.
            self.lines[:1] = []
            self.clock += start_timeout + 0.1
            return None
        self.clock += 2
        line = self.lines.pop(0)
        return line if isinstance(line, tuple) else ("me", line)

    def run(self, steps=30):
        stub = {name: mock.patch.object(tool, "run", lambda ctx, _name=name, **a: self.ran.append((_name, a)) or "done")
                for name, tool in actions.TOOLS.items()}
        with mock.patch.object(engine.time, "monotonic", lambda: self.clock), \
                mock.patch.object(engine.winsound, "MessageBeep"), \
                mock.patch.object(engine.speech, "record_command", self.record):
            for patch in stub.values():
                patch.start()
            try:
                for _ in range(steps):
                    self.engine._step()
            finally:
                for patch in stub.values():
                    patch.stop()
        return [name for name, _ in self.ran]

    def replies(self):
        return [data["text"] for event, data in self.events if event == "reply"]


class ConversationTests(unittest.TestCase):
    def test_one_wake_word_covers_many_commands(self):
        talk = Conversation(["volume 40", "take a screenshot", "tell me a joke", "mute"])
        self.assertEqual(talk.run(), ["set_volume", "take_screenshot", "set_mute"])
        self.assertIn("answered tell me a joke", talk.replies())

    def test_answers_yes_boss_when_only_called(self):
        talk = Conversation([None, "volume 40", "Hey Jarvis.", "mute"])
        self.assertEqual(talk.run(), ["set_volume", "set_mute"])
        self.assertEqual(talk.replies(), ["Yes, Boss?", "Yes, Boss?"])  # The commands speak for themselves.

    def test_a_command_straight_after_the_call_skips_the_answer(self):
        talk = Conversation(["volume 40"])
        self.assertEqual(talk.run(), ["set_volume"])
        self.assertEqual(talk.replies(), [])

    def test_says_boss_only_now_and_then(self):
        talk = Conversation([f"question {i}" for i in range(12)])
        talk.run(steps=40)
        self.assertEqual(len(talk.replies()), 12)
        self.assertEqual(sum("Boss" in reply for reply in talk.replies()), 2)

    def test_nothing_is_heard_without_the_wake_word(self):
        self.assertEqual(Conversation(["volume 40"], wake=False).run(), [])

    def test_stop_listening_ends_it(self):
        talk = Conversation(["volume 40", "stop listening", "take a screenshot"])
        self.assertEqual(talk.run(), ["set_volume"])
        self.assertEqual(talk.lines, ["take a screenshot"])

    def test_long_silence_ends_it(self):
        talk = Conversation(["volume 40", None, "take a screenshot"])
        self.assertEqual(talk.run(), ["set_volume"])

    def test_overheard_talk_does_not_keep_it_going(self):
        talk = Conversation(["volume 40", *["then she told him the train had gone"] * 80], keep_listening_seconds=20)
        self.assertEqual(talk.run(steps=60), ["set_volume"])
        self.assertGreater(len(talk.lines), 60)
        self.assertEqual(talk.replies(), [])

    def test_can_go_back_to_one_command_at_a_time(self):
        talk = Conversation(["volume 40", "take a screenshot"], keep_listening_seconds=0)
        self.assertEqual(talk.run(), ["set_volume"])

    def test_stop_button_ends_it(self):
        talk = Conversation(["volume 40"])
        talk.run(steps=2)
        talk.engine.interrupt()
        talk.lines.append("take a screenshot")
        self.assertEqual(talk.run(steps=5), ["set_volume"])

    def test_typed_commands_work_during_a_conversation(self):
        talk = Conversation([])
        talk.run(steps=1)
        talk.engine.submit("mute")
        self.assertEqual(talk.run(steps=3), ["set_mute"])


    def test_does_every_part_of_a_command(self):
        with mock.patch.object(actions, "_apps", [{"Name": "Microsoft Edge", "AppID": "e"}, {"Name": "Spotify", "AppID": "s"}]):
            talk = Conversation(["Open Microsoft Edge and open YouTube", "open Spotify and mute"])
            self.assertEqual(talk.run(), ["open_website", "open_app", "set_mute"])
        self.assertEqual(talk.ran[0][1], {"url": "youtube.com", "browser": "edge"})
        self.assertEqual(talk.replies(), [])

    def test_words_said_right_after_a_command_are_not_thrown_away(self):
        talk = Conversation(["volume 40"])
        talk.run()
        self.assertTrue(talk.engine.mic.trim.called)

    def test_only_his_name_gets_an_answer(self):
        talk = Conversation([None, "Thank you.", "Hey Jervis"])
        talk.run()
        self.assertEqual(talk.replies(), ["Yes, Boss?", "Yes, Boss?"])

    def test_hey_jarvis_interrupts_him(self):
        talk = Conversation(["tell me a story", "mute"])
        talk.settings.voice_replies = True
        spoken = []
        talk.engine.voice = mock.Mock(say=lambda text, stopped: spoken.append((text, stopped())))
        blocks = [b"x"] * 3
        talk.engine.mic.read = lambda timeout=0.2: (blocks.pop() if blocks else None) if timeout == 0 else b""
        talk.engine.wake.heard = mock.Mock(side_effect=[True, False, True] + [False] * 99)
        with mock.patch.object(engine.time, "sleep"):
            self.assertEqual(talk.run(), ["set_mute"])
        self.assertEqual(spoken[0], ("answered tell me a story", True))

    def test_his_own_greeting_is_not_a_command(self):
        talk = Conversation([None, "Yes, Boss? Open YouTube", None])
        talk.settings.voice_replies, talk.engine.voice = True, mock.Mock()
        talk.engine.mic.read = lambda timeout=0.2: None if timeout == 0 else b""
        with mock.patch.object(engine.time, "sleep"):
            self.assertEqual(talk.run(), ["open_website"])
            echo = Conversation([None, "Yes, Boss?", None])
            echo.settings.voice_replies, echo.engine.voice = True, mock.Mock()
            echo.engine.mic.read = lambda timeout=0.2: None if timeout == 0 else b""
            self.assertEqual(echo.run(), [])
        self.assertEqual(echo.replies(), ["Yes, Boss?"])

    def test_a_command_said_completely_over_the_greeting_is_done(self):
        for heard, silence, expected in (("Yes, Boss? Open YouTube", 0.4, ["open_website"]), ("Volume 5", 0.0, []), ("Yes, Boss?", 0.4, []), ("Boss", 0.4, [])):
            talk = Conversation([None, None])
            talk.settings.voice_replies = True
            talk.engine.voice = mock.Mock(say=lambda text, stopped: stopped())
            talk.engine.recognizer.text = lambda audio, quick=False, heard=heard: heard
            sound = [np.zeros(1280, np.int16)] * 5
            talk.engine.mic.read = lambda timeout=0.2, sound=sound: (sound.pop() if sound else None) if timeout == 0 else np.zeros(1280, np.int16)
            with mock.patch.object(engine.time, "sleep"), mock.patch.object(engine.speech, "_trailing_silence", return_value=silence):
                self.assertEqual(talk.run(), expected, heard)

    def test_his_name_at_the_end_does_not_wake_him_again(self):
        talk = Conversation(["mute", "Jarvis.", "stop listening", "take a screenshot"])
        talk.settings.voice_replies = True
        talk.engine.voice = mock.Mock(say=lambda text, stopped: stopped())
        talk.engine.mic.read = lambda timeout=0.2: b"x"
        with mock.patch.object(engine.time, "sleep"):
            self.assertEqual(talk.run(), ["set_mute"])
        self.assertEqual(talk.replies(), ["I'll be right here, Boss"])

    def test_asks_again_when_just_called_but_not_understood(self):
        talk = Conversation([None, "then she told him the train had gone", "then she told him the train had gone", "mute"])
        self.assertEqual(talk.run(), ["set_mute"])
        self.assertEqual(talk.replies(), ["Yes, Boss?", "Sorry, I didn't catch that. Say it again?"])  # Only the first time.
        unclear = Conversation(["", "", "mute"])
        self.assertEqual(unclear.run(), ["set_mute"])
        self.assertEqual(unclear.replies(), ["Sorry, I didn't catch that. Say it again?"])

    def speaks(self, *said, **more):
        """A conversation in which the words go through the real way of understanding. said: (English hearing, confidence, how English it sounds, Telugu meaning, Telugu words)."""
        talk = Conversation([("me", line) for line in said], **more)
        record = talk.record

        def heard(mic, stopped, early=None, **options):
            audio = record(mic, stopped, **options)
            if audio is not None:
                now[:] = [audio[1]]
                talk.engine.recognizer.confidence, talk.engine.recognizer.sure = audio[1][1], audio[1][1] > -0.15
                early(audio)
            return audio
        now = [None]
        talk.record = heard
        talk.engine.recognizer = mock.Mock(text=lambda audio, quick=False: audio[1][0], english=lambda audio: audio[1][2], telugu=lambda audio, sense, foreign=True, tries="all": audio[1][3:5], command=lambda audio, sense: "", pattern=lambda audio: None)
        talk.engine.voice = mock.Mock(speaks_telugu=True)
        return talk

    def test_commands_in_telugu_are_done_and_answered_in_telugu(self):
        talk = self.speaks(("Volume, Pinto", -1.1, 0.01, "volume up", "volume penchu"), ("Volume 5", -0.05, 0.02, "volume down", "volume tagginchu"), ("Some your mind", -1.4, 0.0, "stop listening", "vinadam aapu"))
        self.assertEqual(talk.run(), ["set_volume", "set_volume"])
        self.assertEqual([args for _, args in talk.ran], [{"change": 10}, {"change": -10}])
        self.assertTrue(engine.telugu.is_telugu(talk.replies()[-1]), talk.replies())

    def test_other_languages_are_not_turned_into_english_nonsense(self):
        talk = self.speaks(None, ("Ray Pucaleji ki, Selavu", -0.9, 0.03, "", "rebu kaleji ki selavu"), ("Mute", -0.05, 0.99, "", ""))
        talk.lines[0] = None
        self.assertEqual(talk.run(), ["set_mute"])
        self.assertEqual(talk.replies(), ["Yes, Boss?", engine.telugu.answer("Sorry, I didn't catch that")])  # He was just called, so it was for him.

    def test_harmless_telugu_may_match_roughly_until_it_is_learned(self):
        """A voice learned in English scored 0.32 to 0.42 in Telugu, and needed 0.44, so he ignored his own user."""
        mute, off = ("x", -1.1, 0.01, "mute", "mute cheyyi"), ("x", -1.1, 0.01, "shut down the computer", "computer off cheyyi")
        for score, line, telugu, done in ((0.32, mute, None, ["set_mute"]), (0.2, mute, None, []), (0.32, off, None, []), (0.32, mute, "his voice", []), (0.32, ("mute", -0.05, 0.99, "", ""), None, [])):
            talk = self.speaks(line, learned=True)
            talk.engine.matcher.telugu, talk.engine.matcher.threshold, talk.engine.matcher.is_owner = telugu, 0.44, lambda audio: (False, score)
            self.assertEqual(talk.run(), done, (score, line, telugu))
            self.assertFalse(talk.engine.trusted)

    def test_free_telugu_is_translated_and_worked_out(self):
        heard = {"weather": ("ఇక్కడ చాలా చీకటిగా ఉంది వెలుగు పెంచు", "It's very dark here, increase the light", 0.95), "rule": ("కంప్యూటర్ని ఆఫ్ చెయ్యి", "Turn off the computer", 0.7), "unsure": ("కవోమ కులో అది చెయ్యి", "Do that in kavoma", 0.7)}
        for name, answered, done in (("weather", True, []), ("rule", False, ["power"]), ("unsure", False, [])):
            talk = self.speaks(("nonsense", -1.1, 0.01, "", "some thing"))
            talk.engine.free_telugu = ear_for_telugu(*heard[name], say=lambda english: "తెలుగు " + english)
            with mock.patch.object(talk.engine, "confirm", return_value=True):
                self.assertEqual(talk.run(), done, name)
            self.assertEqual(any("answered It's very dark" in reply and reply.startswith("తెలుగు") for reply in talk.replies()), answered, (name, talk.replies()))

    def clicks_by_name(self, words, screens, sure=0.95, **more):
        """What he clicks after a sentence in Telugu, with these names on the screen: when he starts to speak, and when he pauses."""
        talk = self.speaks(("nonsense", -1.1, 0.01, "", "some thing"), **more)
        record, shown = talk.record, [[engine.names.Thing(name, (n, n)) for n, name in enumerate(names)] for names in screens]

        def heard(mic, stopped, early=None, during=None, **options):
            def pause(audio):
                during([], True)
                return early(audio)
            return record(mic, stopped, early=pause, **options)

        talk.record, talk.engine.free_telugu = heard, ear_for_telugu(words, "Something else entirely now", sure)
        with mock.patch.object(engine.names, "on_screen", side_effect=lambda: shown[0] if len(shown) == 1 else shown.pop(0)), mock.patch.object(actions, "_apps", [{"Name": "Word", "AppID": "w"}]):
            talk.run()
        return talk

    def test_clicks_by_a_name_said_in_telugu(self):
        page = ["Classwork", "New assignment: PCA", "New assignment: SVM", "Lab record submission", "Word", "Turn in"]
        for words, name in (("పీసీఏ అసైన్మెంట్ ఓపెన్ చెయ్యి", "New assignment: PCA"), ("ల్యాబ్ రికార్డ్ ఓపెన్ చెయ్యి", "Lab record submission")):
            talk = self.clicks_by_name(words, [page])
            self.assertEqual([(tool, args["name"]) for tool, args in talk.ran], [("click_named", name)], words)
            self.assertIn(("heard", {"text": f"{words} (open {name})"}), [(event, {"text": data["text"].replace("Open", "open")}) for event, data in talk.events if event == "heard"])

    def test_telugu_that_was_written_down_in_english_words(self):
        page = ["Time Table", "New assignment: PCA", "New assignment: SVM", "Word", "Subscribe"]
        for text, done in (("Time table open jai", ("click_named", "Time Table")), ("SVN assignment, OpenG", ("click_named", "New assignment: SVM")), ("YouTube, open chayee", ("open_website", None)), ("Assignment open chai", None), ("Subscribe click chey", None)):
            talk = self.speaks((text, -0.4, 0.9, "", "some thing"))
            record = talk.record

            def heard(mic, stopped, early=None, during=None, **options):
                return record(mic, stopped, early=lambda audio: (during([], True), early(audio))[1], **options)
            talk.record, talk.engine.free_telugu = heard, None
            with mock.patch.object(engine.names, "on_screen", return_value=[engine.names.Thing(name, (n, n)) for n, name in enumerate(page)]), mock.patch.object(actions, "_apps", [{"Name": "Word", "AppID": "w"}]):
                talk.run()
            first = next(((tool, args.get("name") if tool == "click_named" else None) for tool, args in talk.ran if tool != "open_app"), None)  # There is no such app.
            self.assertEqual(first, done, text)

    def test_telugu_names_in_english_sentences(self):
        page = ["Srivalli Lyrical Video", "Dabidi Dibidi - Full Video", "New assignment: SVM", "New assignment: PCA", "Home"]
        for text, sure, words, clicked in (("Place Vivaldi", -0.6, "ప్లే శ్రీవల్లి", "Srivalli Lyrical Video"), ("Open the SVN assignment", -0.1, "", "New assignment: SVM"), ("Play the bidi dbidi", -0.4, "ప్లే దబిడి దిబిడి", "Dabidi Dibidi - Full Video"),
                                           ("play push pass on", -0.6, "ప్లే పుష్పా సాన్", None), ("Open the PDF assignment", -0.1, "ఓపెన్ ద పీసీఏ అసైన్మెంట్", None)):
            talk = self.speaks((text, sure, 0.97, "", ""))
            record = talk.record

            def heard(mic, stopped, early=None, during=None, **options):
                return record(mic, stopped, early=lambda audio: (during([], True), early(audio))[1], **options)
            talk.record, talk.engine.free_telugu = heard, ear_for_telugu(words, "Something else entirely now", 0.95)
            with mock.patch.object(engine.names, "on_screen", return_value=[engine.names.Thing(name, (n, n)) for n, name in enumerate(page)]):
                talk.run()
            self.assertEqual(next((args["name"] for tool, args in talk.ran if tool == "click_named"), None), clicked, text)
            self.assertTrue(clicked is None or not talk.engine.telugu, text)  # It was an English sentence, so he stays in English.
            if "push" in text:  # That one isn't on the screen, so it is played from YouTube.
                self.assertEqual([args for tool, args in talk.ran], [{"query": "పుష్పా", "site": "youtube", "play": True}])

    def test_asks_the_ear_for_telugu_if_the_verb_comes_last(self):
        for text, clicked in (("Maya mail open tree", True), ("", True), ("Love, Record, Open, Cherry", True), ("tell me about the lab", False)):
            talk = self.speaks((text, -0.1 if text else -9.0, 0.97, "", ""))
            record = talk.record

            def heard(mic, stopped, early=None, during=None, **options):
                return record(mic, stopped, early=lambda audio: (during([], True), early(audio))[1], **options)
            talk.record, talk.engine.free_telugu = heard, ear_for_telugu("ల్యాబ్ రికార్డు ఓపెన్ చెయి", "Something else entirely now", 0.95)
            with mock.patch.object(engine.names, "on_screen", return_value=[engine.names.Thing("Lab record", (1, 1)), engine.names.Thing("Stream", (2, 2))]):
                talk.run()
            self.assertEqual("click_named" in [tool for tool, _ in talk.ran], clicked, text)

    def test_names_in_a_password_manager_stay_here(self):
        jarvis = engine.Engine(Settings(voice_replies=False), lambda event, **data: None)
        name = engine.names.Thing("a name", (1, 1))
        with mock.patch.object(engine.names, "on_screen", return_value=[name]):
            for process, only, there in (("chrome", "", [name]), ("Bitwarden", "", None), ("chrome", "word", None), ("word", "word", [name])):
                with mock.patch.object(engine.winapi, "current_window", return_value=mock.Mock(process=process)), mock.patch("voicecontrol.screen.only_app", only):
                    self.assertEqual(jarvis.things(), there, process)
            jarvis.behind = 5
            self.assertIsNone(jarvis.things())

    def test_claude_thinks_while_the_other_ear_still_listens(self):
        for text, sure, begun in (("reply to this one", -0.2, True), ("reply to this one", -0.6, False), ("data relayable", -0.2, False), ("volume 40", -0.2, False)):
            talk = self.speaks((text, sure, 0.97, "", ""))
            order = []
            talk.engine.free_telugu, talk.engine.brain = ear_for_telugu("ఏదో మాట", "some word", 0.3), mock.Mock(use_big=lambda: True, ask=lambda *args, **more: "")
            talk.engine.brain.think_ahead = lambda request, *more: order.append("claude")
            with mock.patch.object(engine.commands, "certain", lambda *hearings: order.append("comparing the ears") or ""):
                talk.run()
            self.assertEqual(order[:1] == ["claude"], begun, (text, order))

    def test_a_translation_that_nearly_has_the_name(self):
        page = [engine.names.Thing(name, (number, 1)) for number, name in enumerate(("New assignment: PCA", "New assignment: SVM", "Home"))]
        for meaning, clicked in (("Open PCI assignment", "New assignment: PCA"), ("Open the lab record", None)):
            talk = self.speaks(("nonsense words here", -1.1, 0.01, "", "some thing"))
            record = talk.record
            talk.record = lambda mic, stopped, early=None, during=None, **options: record(mic, stopped, early=lambda audio: (during([], True), early(audio))[1], **options)
            talk.engine.free_telugu = ear_for_telugu("ఏదో ఒక మాట ఇక్కడ ఉంది", meaning, 0.9)
            with mock.patch.object(engine.names, "on_screen", return_value=page):
                talk.run()
            self.assertEqual(next((args["name"] for tool, args in talk.ran if tool == "click_named"), None), clicked)

    def test_what_claude_worked_out_twice_is_done_at_once(self):
        page = [engine.names.Thing(name, (number, 1)) for number, name in enumerate(("Classwork", "People", "Marks"))]
        for there, asked, clicked in ((page, 2, 3), (page[1:], 3, 2)):  # Without it on the screen, Claude has to look again.
            talk = self.speaks(*[("bring up everything my teacher uploaded for us", -0.1, 0.97, "", "")] * 3, learned=True)
            talk.engine.matcher.threshold, talk.engine.matcher.is_owner = 0.44, lambda audio: (True, 0.7)
            questions = []

            def ask(request, run, *_, **__):
                questions.append(request)
                run("click_named", {"name": "Classwork", "x": 0, "y": 1})
                return "(done)"
            talk.engine.brain.ask = ask
            seen = lambda *_, **__: page if len(questions) < 2 else there
            with mock.patch.object(engine.names, "on_screen", seen), mock.patch.object(talk.engine, "_app_in_front", lambda: "chrome"), mock.patch.object(talk.engine, "things", seen):
                talk.run()
            self.assertEqual((len(questions), len([1 for tool, _ in talk.ran if tool == "click_named"])), (asked, 3), talk.events)

    def test_things_are_remembered_by_their_real_names(self):
        talk = Conversation([])
        there = [engine.names.Thing("Bank, Your statement is ready, 3 Dec", (500, 100)), engine.names.Thing("Maya, Meeting tomorrow", (500, 200)), engine.names.Thing("Maya, Lunch", (500, 300))]
        talk.engine.seen = mock.Mock(position=lambda x, y: (x, y))

        def click(name, y):
            return "work_step", {"kind": "click", "details": engine.json.dumps({"name": name, "x": 480, "y": y})}
        for steps, kept in (([click("Your statement", 110)], ["Bank, Your statement is ready, 3 Dec"]), ([click("Maya", 205)], ["Maya, Meeting tomorrow"]), ([click("Statement button", 100)], []), ([click("Your statement", 700)], []),
                            ([click("Your statement", 110), click("Reply", 90)], ["Bank, Your statement is ready, 3 Dec", "Reply"]), ([click("Your statement", 110), click("the arrow", 90)], [])):
            talk.engine._steps, talk.engine._listed = steps, {"Reply", "Forward"}
            self.assertEqual([args["name"] for _, args in talk.engine._by_their_names(there)], kept, steps)

    def test_what_was_missed_is_learned_when_it_is_said_again(self):
        page = [engine.names.Thing(name, (number, 1)) for number, name in enumerate(("Clear all", "Expand", "Home"))]
        for score, learned in ((0.7, True), (0.42, False)):  # Only from the user's own voice.
            talk = self.speaks(("Clear hall sheena", -0.9, 0.2, "", ""), ("Clear all", -0.05, 0.97, "", ""), ("Clear hall sheena", -0.9, 0.2, "", ""), learned=True)
            talk.engine.matcher.threshold, talk.engine.matcher.is_owner = 0.44, lambda audio, score=score: (True, score)
            talk.engine.free_telugu = ear_for_telugu("క్లియర్ హాల్ షీనా", "", 0.3)
            record = talk.record
            talk.record = lambda mic, stopped, early=None, during=None, **options: record(mic, stopped, early=lambda audio: (during([], True), early(audio))[1], **options)
            with mock.patch.object(engine.names, "on_screen", return_value=page):
                talk.run()
            self.assertEqual([args.get("name") for _, args in talk.ran], ["Clear all"] * (1 + learned), score)

    def test_a_command_is_known_by_its_sound(self):
        """The words were nonsense, but it sounded like it did before."""
        from tests.test_sounds import said
        lines = [("Warping crow", -0.9, 0.4, "", ""), ("Open Chrome", -0.05, 0.97, "", ""), ("Walking grow", -0.8, 0.4, "", "")]
        for score, times in ((0.7, 2), (0.42, 1)):  # What isn't surely the user's voice is never learned from.
            talk = self.speaks(*lines, learned=True)
            jarvis = talk.engine
            jarvis.matcher.threshold, jarvis.matcher.is_owner = 0.44, lambda audio, score=score: (True, score)
            jarvis.free_telugu = ear_for_telugu("", "", 0.0)
            jarvis._sounds._save_soon = lambda: None
            jarvis._helpers = mock.Mock(submit=lambda work, *args, **more: (lambda done: mock.Mock(result=lambda *_: done, done=lambda: True))(work(*args, **more)))
            jarvis.recognizer.pattern = lambda audio: said(7, 24, seed=len(audio[1][0]))
            talk.run()
            self.assertEqual([tool for tool, _ in talk.ran], ["open_app"] * times, (score, talk.events))
            self.assertEqual(len(jarvis._sounds), times - 1)

    def test_a_sure_command_is_not_changed_by_its_sound(self):
        from tests.test_sounds import said
        talk = self.speaks(("Next song", -0.05, 0.97, "", ""), learned=True)
        talk.engine.matcher.threshold = 0.44
        for number in range(12):
            talk.engine._sounds._kept[f"open app {number}"] = [said(number)]
        talk.engine.recognizer.pattern = lambda audio: said(3)
        talk.run()
        self.assertEqual([tool for tool, _ in talk.ran], ["media"])

    def test_on_is_not_off(self):
        for other_ear, careful, done in (("టర్న్ ఆఫ్ వైఫై", "Turn off WiFi", False), ("టర్న్ ఆఫ్ వైఫై", "", False), ("టర్న్ ఆఫ్ వైఫై", "Turn on WiFi", True), ("టర్న్ ఆన్ వైఫై", "Turn off WiFi", True)):
            talk = self.speaks(("Turn on WiFi", -0.2, 0.97, "", ""))
            talk.engine.recognizer.text = lambda audio, quick=False: "Turn on WiFi" if quick else careful
            talk.engine.free_telugu = ear_for_telugu(other_ear, "", 0.95)
            talk.run()
            self.assertEqual(talk.ran, [("switch_wireless", {"device": "wifi", "on": done})], (other_ear, careful))

    def test_press_is_about_keys_or_a_button(self):
        page = [engine.names.Thing(name, (number, 1)) for number, name in enumerate(("Clear all", "Enter", "Home"))]
        for text, done in (("press clear all", ("click_named", "Clear all")), ("press enter", ("press_keys", "enter")), ("press control c", ("press_keys", "ctrl+c")), ("clear all", ("click_named", "Clear all"))):
            talk = self.speaks((text, -0.05, 0.97, "", ""))
            record = talk.record
            talk.record = lambda mic, stopped, early=None, during=None, **options: record(mic, stopped, early=lambda audio: (during([], True), early(audio))[1], **options)
            with mock.patch.object(engine.names, "on_screen", return_value=page):
                talk.run()
            tool, args = talk.ran[0]
            self.assertEqual((tool, args.get("name") or args.get("keys")), done, text)

    def test_half_a_sentence_is_dropped_when_the_user_speaks_on(self):
        """క్లాస్ వర్క్ మీద … క్లిక్ చెయ్యి: at the short pause he puzzled over the first half for 1.8 seconds, and heard nothing."""
        talk = self.speaks(("click on class work", -0.6, 0.97, "", ""))
        jarvis, record, answers = talk.engine, talk.record, []
        jarvis.mic.waiting = lambda: ["sound"]
        jarvis.recognizer.command = mock.Mock(return_value="")

        def heard(mic, stopped, early=None, **options):
            return record(mic, stopped, early=lambda audio: answers.append(early(audio)), **options)
        talk.record = heard
        with mock.patch.object(engine.speech, "goes_on", side_effect=[True, True, True] + [False] * 99), mock.patch.object(engine.speech, "only_silence", return_value=True):
            talk.run(steps=2)
        self.assertEqual(answers, [None])
        jarvis.recognizer.command.assert_not_called()

    def test_common_commands_with_an_accent(self):
        """As the two ears really wrote them down. Neither has the command, but both together sound like only one."""
        for text, sure, words, tool, args in (("Data Relayable", -0.86, "బ్యాటరీ లెవెల్", "system_info", {"what": "battery"}), ("", -9.0, "ఓపెం వాట్సాప్", "open_app", {"name": "whatsapp"}), ("Open Watson", -0.33, "ఓపెన్ వాట్సాప్", "open_app", {"name": "whatsapp"}),
                                              ("Volume up", -0.56, "వాల్యూ", "set_volume", {"change": 10}), ("", -9.0, "క్లోజ్ దత్యాప్", "press_keys", {"keys": "ctrl+w"}), ("Volume 45", -0.5, "వాల్యూమ్ ఫార్టీ ఫైవ్", "set_volume", {"level": 45})):
            talk = self.speaks((text, sure, 0.5, *(("", "") if "45" in text else ("volume 50", "volume yabhai cheyyi"))))
            talk.engine.free_telugu = ear_for_telugu(words, "Something else entirely now", 0.9)
            with mock.patch.object(engine, "find_app", lambda name, minimum=0.6: name if name.lower() == "whatsapp" else None):
                talk.run()
            self.assertEqual([(name, {key: value for key, value in each.items()}) for name, each in talk.ran][:1], [(tool, args)], text)

    def test_never_acts_on_the_same_words_again_and_again(self):
        """"వాల్యూమ్ తగ్గించు" was written down as "Volume 1, Volume 1, ...", and he set it to 1 while it was still being said."""
        stutter = ", ".join(["Volume 1"] * 11)
        jarvis = engine.Engine(Settings(voice_replies=False), lambda event, **data: None)
        jarvis.recognizer = mock.Mock(text=lambda audio, quick=False: stutter, confidence=-0.1)
        jarvis.recognizer.english = lambda audio: 0.97
        self.assertEqual(jarvis._first_words(np.zeros(16000, np.int16), False), ("", False))
        for text, english, done in (("Volume 1, Volume 1, Vol", 0.97, False), ("Open Chrome, open Word and mute", 0.97, True), ("Open Chrome, open Word and mute", 0.1, False)):
            jarvis.recognizer = mock.Mock(text=lambda audio, quick=False: text, confidence=-0.1, english=lambda audio: english)
            self.assertEqual(jarvis._first_words(np.zeros(16000, np.int16), False), (text, True) if done else ("", False))
        self.assertEqual(self.speaks((stutter, -0.1, 0.97, "", "")).run(), [])
        self.assertEqual(self.speaks((stutter, -0.1, 0.02, "volume down", "volume tagginchu")).run(), ["set_volume"])

    def test_an_answer_counts_however_long_the_silence_after_it_was(self):
        """The sound of the time he needed to understand comes in at once afterwards. The right answer was thrown away then."""
        for quiet, done in ((True, ["set_volume"]), (False, [])):
            jarvis = engine.Engine(Settings(voice_replies=False), lambda event, **data: None)
            jarvis.mic, jarvis._in_conversation, jarvis._listen_until, ran = mock.Mock(waiting=lambda: []), True, 1e12, []
            jarvis.recognizer = mock.Mock(text=lambda audio, quick=False: "volume 40" if quick else "", confidence=0.0, sure=True)

            def record(mic, stopped, early=None, **options):
                early(np.zeros(16000, np.int16))
                return np.zeros(16000 * 4, np.int16)
            with mock.patch.object(engine.speech, "record_command", record), mock.patch.object(engine.speech, "only_silence", return_value=quiet), mock.patch.object(engine, "run_tool", lambda name, args, ctx: ran.append(name) or "OK: done"):
                jarvis._listen()
            self.assertEqual(ran, done)

    def test_in_doubt_a_telugu_name_goes_the_usual_way(self):
        page = ["Classwork", "New assignment: PCA", "New assignment: SVM", "Word", "Turn in"]
        for words, sure in (("అసైన్మెంట్ ఓపెన్ చెయ్యి", 0.95), ("వర్డ్ ఓపెన్ చెయ్యి", 0.95), ("టర్న్ ఇన్ క్లిక్ చెయ్యి", 0.95), ("పీసీఏ అసైన్మెంట్ ఓపెన్ చెయ్యి", 0.4), ("పీసీఏ అసైన్మెంట్ బాగుంది", 0.95)):
            self.assertNotIn("click_named", [tool for tool, _ in self.clicks_by_name(words, [page], sure).ran], words)

    def test_a_voice_may_match_through_the_other_microphone(self):
        for through_it, score, done in (("me", 0.6, True), ("other", 0.1, False)):
            jarvis = engine.Engine(Settings(voice_replies=False), lambda event, **data: None)
            jarvis.mic = mock.Mock(elsewhere=lambda length: np.full(length, 7, np.int16))
            jarvis.matcher = mock.Mock(learned=True, needed=lambda audio: 0.44, is_owner=lambda audio: (True, score) if audio[0] == 7 and through_it == "me" else (False, 0.1))
            self.assertEqual(jarvis._is_owner(np.zeros(900, np.int16)), done)

    def test_asks_before_the_ai_turns_the_pc_off_because_of_a_translation(self):
        for answer, done in ((True, ["power"]), (False, [])):
            talk = self.speaks(("nonsense", -1.1, 0.01, "", "some thing"))
            talk.engine.free_telugu = ear_for_telugu("స్క్రీన్ నిల్లాప్ చేసేయ ఇప్పుడు", "Stop the screen now please", 0.95)
            talk.engine.brain.ask = lambda request, run, *more: run("power", {"action": "sleep"})
            with mock.patch.object(talk.engine, "confirm", return_value=answer) as asked:
                self.assertEqual(talk.run(), done)
            asked.assert_called()

    def test_the_ai_does_only_harmless_things_for_a_rough_match(self):
        for tool, args, done in (("set_volume", {"level": 5}, ["set_volume"]), ("power", {"action": "shutdown"}, []), ("delete_file", {"name": "x"}, []), ("run_powershell", {"command": "x"}, [])):
            talk = self.speaks(("nonsense", -1.1, 0.01, "", "some thing"), learned=True)
            talk.engine.matcher.telugu, talk.engine.matcher.threshold, talk.engine.matcher.is_owner = None, 0.44, lambda audio: (False, 0.35)
            talk.engine.free_telugu = ear_for_telugu("ఇది చాలా పెద్ద మాట", "do something for me please now", 0.95)
            talk.engine.brain.ask = lambda request, run, *more: run(tool, args)
            with mock.patch.object(talk.engine, "confirm", return_value=True):
                self.assertEqual(talk.run(), done, tool)

    def test_the_shortcut_starts_and_stops(self):
        talk = Conversation([None] * 9, wake=False, keep_listening_seconds=1000)
        talk.engine.toggle()
        talk.run(steps=2)
        self.assertTrue(talk.engine._in_conversation)
        talk.engine.toggle()
        talk.run(steps=3)
        self.assertFalse(talk.engine._in_conversation)
        self.assertEqual([data["state"] for event, data in talk.events if event == "status"][-1], "ready")
        talk.engine.toggle()
        talk.run(steps=2)
        self.assertTrue(talk.engine._in_conversation)

    def test_english_is_never_looked_at_as_telugu(self):
        talk = self.speaks(("Mute", -0.3, 0.97, "volume up", "volume penchu"), ("tell me a joke", -0.1, 0.99, "volume up", "volume penchu"))
        self.assertEqual(talk.run(), ["set_mute"])
        self.assertEqual(talk.replies(), ["answered tell me a joke"])

    def test_finger_control_by_voice_and_from_the_window(self):
        talk = Conversation(["start hand control"])
        self.assertEqual(talk.run(), ["finger_control"])
        talk.engine.use_hands(False)
        talk.run(steps=2)
        self.assertEqual([args for _, args in talk.ran], [{"on": True}, {"on": False}])

    def test_another_default_microphone_is_used_at_once(self):
        talk = Conversation([], wake=False)
        talk.engine.mic.replaced = lambda: True
        talk.run(steps=1)
        talk.engine.mic.revive.assert_called_once()

    def test_listens_through_another_microphone_when_the_default_gives_nothing(self):
        talk = Conversation([], wake=False)
        talk.engine.mic.deaf, talk.engine.mic.called = lambda: not talk.engine.mic.borrow.called, "Headset"
        talk.engine.mic.borrow.return_value = "Laptop"
        talk.run(steps=3)
        talk.engine.mic.borrow.assert_called_once()
        talk.engine.mic.revive.assert_not_called()
        self.assertIn("No sound comes from Headset, so I'm listening through Laptop until it does.", [data.get("text") for _, data in talk.events])

    def test_says_so_when_no_microphone_works(self):
        talk = Conversation([], wake=False)
        talk.engine.mic.deaf = lambda: not talk.engine.mic.borrow.called
        talk.engine.mic.borrow.return_value = ""
        talk.run(steps=3)
        self.assertEqual(talk.replies(), ["I can't hear anything through your microphone. Is it switched on?"])

    def test_a_dead_microphone_is_started_again(self):
        talk = Conversation([], wake=False)
        talk.engine.mic.silent_for = lambda: 9
        talk.run(steps=1)
        talk.engine.mic.revive.assert_called_once()


class StayingAliveTests(unittest.TestCase):
    """One morning the graphics card had forgotten everything after sleep. One error ended the listening, and his window still said he was ready."""

    def run_steps(self, steps, rouse=lambda: None, clock=None, died=False, can=True):
        """Runs the engine with these steps, each a function. Returns it, what it reported, and how often it started again."""
        events, steps, again = [], list(steps), []
        jarvis = engine.Engine(Settings(voice_replies=False), lambda event, **data: events.append((event, data)))
        jarvis.recognizer = mock.Mock(device="graphics card", rouse=rouse)
        jarvis.brain = mock.Mock(died=lambda: died)
        jarvis.brain.load = lambda: again.append("ai")

        def step():
            if not steps:
                jarvis._quit.set()
            else:
                steps.pop(0)()
        with mock.patch.object(jarvis, "_load"), mock.patch.object(jarvis, "_step", step), mock.patch.object(jarvis._quit, "wait"), mock.patch.object(engine, "_helper"), \
                mock.patch.object(engine.startup, "can_start_again", lambda: can), mock.patch.object(engine.startup, "start_again", lambda: again.append("all")):
            if clock:
                with mock.patch.object(engine.time, "monotonic", clock):
                    jarvis.run()
            else:
                jarvis.run()
        return jarvis, events, again

    @staticmethod
    def fail():
        raise RuntimeError("CUDA failed with error unknown error")

    def test_one_error_does_not_make_him_deaf(self):
        went_on = []
        _, events, again = self.run_steps([self.fail, lambda: went_on.append(1)])
        self.assertEqual((went_on, again), ([1], []))
        self.assertIn("CUDA", events[0][1]["text"])

    def test_starts_again_when_the_graphics_card_has_forgotten_everything(self):
        self.assertEqual(self.run_steps([self.fail], rouse=self.fail)[2], ["all"])
        self.assertEqual(self.run_steps([self.fail], rouse=self.fail, can=False)[2], [])  # Not again and again.
        self.assertEqual(self.run_steps([self.fail] * 5)[2], ["all"])  # It keeps going wrong.

    def test_checks_the_graphics_card_after_sleep(self):
        now = [1000.0]

        def sleep():
            now[0] += 8 * 3600

        def later():
            now[0] += 3
        self.assertEqual(self.run_steps([later, sleep, later, later], rouse=self.fail, clock=lambda: now[0])[2], ["all"])
        self.assertEqual(self.run_steps([later, sleep, later, later], clock=lambda: now[0])[2], [])
        self.assertEqual(self.run_steps([later, later, later], rouse=self.fail, clock=lambda: now[0])[2], [])  # No sleep, so nothing to check.

    def test_starts_the_ai_again_when_only_that_stopped(self):
        self.assertEqual(self.run_steps([lambda: None] * 3 + [lambda: engine.time.sleep(0.1)], died=True)[2], ["ai"])


class OwnerTests(unittest.TestCase):
    def test_only_the_learned_voice_is_obeyed(self):
        talk = Conversation([("other", "volume 100"), "volume 40", ("other", "take a screenshot")], learned=True)
        self.assertEqual(talk.run(), ["set_volume"])
        self.assertEqual(talk.ran[0][1], {"level": 40})

    def test_everyone_is_obeyed_until_a_voice_is_learned_or_when_turned_off(self):
        self.assertEqual(Conversation([("other", "mute")]).run(), ["set_mute"])
        self.assertEqual(Conversation([("other", "mute")], learned=True, only_my_voice=False).run(), ["set_mute"])

    def test_another_voice_cannot_say_yes(self):
        talk = Conversation(["shut down the pc", ("other", "yes")], learned=True)
        self.assertEqual(talk.run(), [])
        self.assertEqual(talk.replies()[0], "Okay, I left it alone")
        self.assertEqual(Conversation(["shut down the pc", "yes"], learned=True).run(), ["power"])

    def test_no_or_silence_leaves_the_pc_on(self):
        self.assertEqual(Conversation(["shut down the pc", "no"]).run(), [])
        self.assertEqual(Conversation(["shut down the pc", None, None]).run(), [])

    def test_learning_reads_every_sentence_and_can_fail_safely(self):
        for known, telugu, english_count, telugu_count in ((False, None, 7, 5), (True, None, 0, 5), (True, "his voice", 7, 5)):  # If only the Telugu is missing, that is enough.
            talk = Conversation([*engine.SENTENCES[:english_count], *engine.TELUGU_SENTENCES], learned=known)
            talk.engine.matcher.telugu, talk.engine.matcher.learn.return_value = telugu, [0.6, 0.7]
            talk.engine.recognizer.telugu = lambda audio, sense, foreign=True: ("", audio[1])
            talk.engine.learn_voice()
            talk.run(steps=1)
            english, also = talk.engine.matcher.learn.call_args[0]
            self.assertEqual((len(english or []), len(also)), (english_count, telugu_count))
            self.assertIn("learned", [event for event, _ in talk.events])

        misheard = Conversation(["words that sound rather different"] * 30)
        misheard.engine.recognizer.telugu = lambda audio, sense, foreign=True: ("", audio[1])
        misheard.engine.matcher.learn.return_value = [0.6, 0.7]
        misheard.engine.learn_voice()
        misheard.run(steps=1)
        misheard.engine.matcher.learn.assert_called_once()

        silent = Conversation([])
        silent.engine.learn_voice()
        silent.run(steps=1)
        silent.engine.matcher.learn.assert_not_called()
        self.assertIn("learn_done", [event for event, _ in silent.events])


class PracticeTests(unittest.TestCase):
    def practice(self, hears, **more):
        """hears(line, number of the try): what both ears make of a line that is read aloud, or None if nobody speaks."""
        talk, tries, shown = Conversation([], learned=True, **more), {}, []
        jarvis = talk.engine
        jarvis.matcher.threshold, jarvis.matcher.is_owner, jarvis.voice = 0.4, lambda audio: (True, 0.8), None
        now = [("", "")]

        def record(mic, stopped, early=None, during=None, **_):
            line = [data["text"] for event, data in talk.events if event == "learn"][-1]
            tries[line] = tries.get(line, 0) + 1
            shown.append(line)
            said = hears(line, tries[line])
            if said is None:
                return None
            now[0] = said
            sound = engine.np.ones(16000, engine.np.int16)
            during([sound], True)
            early(sound)
            return sound
        jarvis.recognizer = mock.Mock(text=lambda audio, quick=False: now[0][0], english=lambda audio: 0.9, telugu=lambda *_, **__: ("", ""), command=lambda *_: "", pattern=lambda audio: None)
        type(jarvis.recognizer).confidence = mock.PropertyMock(side_effect=lambda: -0.1 if engine.phrases.parse_steps(now[0][0]) else -0.6)
        type(jarvis.recognizer).sure = mock.PropertyMock(side_effect=lambda: bool(engine.phrases.parse_steps(now[0][0])))
        jarvis.free_telugu = mock.Mock(hear=lambda audio, written=None: written and written((now[0][1], 0.9)) or (now[0][1], "", 0.9), ear=mock.Mock(write=lambda audio: (now[0][1], 0.9)), meaning=lambda *_, **__: "", say=lambda english: None)
        with tempfile.TemporaryDirectory(prefix="jarvis-test-") as place, mock.patch.object(engine.ownway, "PRACTICED", engine.ownway.Path(place) / "result.txt"):
            jarvis._own = engine.ownway.OwnWay(engine.ownway.Path(place) / "way.json")
            jarvis.practice()
            talk.record = record
            talk.run(steps=1)
            kept = engine.ownway.PRACTICED.read_text(encoding="utf-8") if engine.ownway.PRACTICED.exists() else ""
        return talk, shown, kept

    def test_what_is_misheard_is_learned_and_nothing_is_done(self):
        plain = dict(engine.PRACTICE)
        talk, shown, kept = self.practice(lambda line, number: ("Warping crow", "వార్పింగ్ క్రో") if line == "Open Chrome" else (plain[line], ""))
        self.assertEqual(talk.ran, [])  # Reading "Mute" aloud doesn't mute anything.
        self.assertEqual(len(shown), len(engine.PRACTICE) + 1)  # Only that one was read again, and then it was known.
        self.assertEqual(talk.engine._own.known("Warping crow", "వార్పింగ్ క్రో"), "open chrome")
        self.assertIn("learned: Open Chrome", kept)
        self.assertIn("Warping crow | వార్పింగ్ క్రో", kept)
        self.assertEqual(kept.count("at once"), len(engine.PRACTICE) - 1)
        self.assertIn(f"I understood {len(engine.PRACTICE) - 1} of {len(engine.PRACTICE)} at once, and learned how 1 more sound from you.", [data["text"] for event, data in talk.events if event == "info"])
        self.assertFalse(talk.engine._practicing)
        self.assertIsNotNone(talk.engine.brain)

    def test_nobody_speaks(self):
        talk, shown, kept = self.practice(lambda line, number: None)
        self.assertEqual((talk.ran, len(shown), kept), ([], 2, ""))
        self.assertIn("learn_done", [event for event, _ in talk.events])

    def test_every_line_is_a_command_that_does_no_harm(self):
        for line, command in engine.PRACTICE:
            steps = engine.phrases.parse_steps(command)
            self.assertTrue(steps and engine.ownway._harmless(command, steps), line)


class QuickTests(unittest.TestCase):
    def test_acts_at_once_only_on_whole_commands(self):
        for text in ["volume 40", "open Chrome", "mute", "take a screenshot", "turn off bluetooth", "stop listening",
                     "close Notepad", "minimize this window", "open Edge and open YouTube"]:
            self.assertTrue(engine.is_complete(text), text)
        for text in ["close", "minimize", "click", "open", "turn off", "turn off the", "set the volume to", "shut down",
                     "type hello", "search for cats", "remind me in 5 minutes to", "open the one with", "play the first", "", "open Edge and", "open Edge and open", "open Microsoft", "close Microsoft",
                     "open YouTube and search for cats"]:
            self.assertFalse(engine.is_complete(text), text)


class CertainTests(unittest.TestCase):
    def test_a_quickly_heard_name_must_exist(self):
        apps = [{"Name": n, "AppID": n} for n in ("Google Chrome", "Notepad", "Spotify")]
        with mock.patch.object(actions, "_apps", apps), mock.patch.object(actions.winapi, "list_windows", return_value=[]):
            for text in ["open Chrome", "close Notepad", "volume 40", "mute", "close this window", "turn off bluetooth"]:
                self.assertTrue(engine.is_certain(text), text)
            for text in ["open Crow", "open spotty for you", "close notepan", "switch to Wort"]:
                self.assertFalse(engine.is_certain(text), text)


class GoodbyeTests(unittest.TestCase):
    def test_notices_words_that_go_round_in_circles(self):
        for text in ("Volume, volume, volume", "YouTube, " * 9, "Volume, Thug, X, V, X, V, X, V, X, X, X"):
            self.assertTrue(engine.repeats(text), text)
        for text in ("Mute", "Volume 5", "no no", "play the song let it be on YouTube", "open Edge and open YouTube and open Word"):
            self.assertFalse(engine.repeats(text), text)

    def test_goodbyes(self):
        for text in ["Stop listening.", "Jarvis, stop listening", "That's all, thank you", "Goodbye", "Okay, I'm done", "stop",
                     "Stop listening, Jarvis", "Please stop listening", "stop listing", "Stop, listening.", "stop listening, stop listening", "stop listening now please",
                     "Hey Jervis, stop listening", "you can stop listening", "don't listen"]:
            self.assertTrue(phrases.is_goodbye(phrases.clean(text)), text)
        for text in ["stop the music", "stop the shutdown", "go to sleep", "close this window", "what is that", "listen to this", "stop the timer",
                     "don't stop", "go to YouTube"]:
            self.assertFalse(phrases.is_goodbye(phrases.clean(text)), text)


if __name__ == "__main__":
    unittest.main()
