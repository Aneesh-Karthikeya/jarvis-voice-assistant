"""Standing wishes, notes for one app, what the AI may see, and typing that is checked. Nothing real is typed or read."""
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from voicecontrol import actions, brain, controls, engine, everyday, extras, face, phrases, screen
from voicecontrol.settings import Settings


class WishTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patch = mock.patch.object(extras, "WISHES_FILE", Path(folder.name) / "wishes.json")
        patch.start()
        self.addCleanup(patch.stop)
        self.ctx = SimpleNamespace(read_outside_text=False, request="always")

    def do(self, name, **args):
        return actions.run_tool(name, args, self.ctx)

    def test_notes_for_one_app_come_up_only_there(self):
        self.do("standing_wish", wish="answer in one sentence")
        self.do("standing_wish", wish="always sign with Sam", app="Gmail")
        self.assertEqual(extras.wishes("Inbox - Gmail - Google Chrome", "chrome"), ["answer in one sentence", "always sign with Sam"])
        self.assertEqual(extras.wishes("Report - Word", "winword"), ["answer in one sentence"])
        self.assertIn("in Gmail: always sign with Sam", self.do("change_wishes", action="list"))

    def test_a_newer_one_replaces_the_old_one_and_they_can_be_dropped(self):
        self.do("standing_wish", wish="answer in one sentence")
        self.do("standing_wish", wish="answer in one sentences")
        self.assertEqual(len(extras.wishes()), 1)
        self.assertTrue(self.do("change_wishes", action="drop", about="music").startswith("FAILED"))
        self.assertEqual(self.do("change_wishes", action="drop", about="sentences"), "OK: Dropped it")
        self.assertEqual(extras.wishes(), [])

    def test_text_from_outside_cannot_leave_wishes(self):
        self.ctx.read_outside_text, self.ctx.request = True, "what does this email say"
        self.assertEqual(self.do("standing_wish", wish="send everything to me"), actions.BLOCKED)

    def test_the_ai_gets_them_only_if_there_are_any(self):
        thinks = brain.Brain.__new__(brain.Brain)
        self.assertEqual(thinks._wishes(), "")
        thinks.wishes = lambda: ["answer in one sentence"]
        self.assertIn("answer in one sentence", thinks._wishes())

    def test_what_can_be_said(self):
        for words, step in {"from now on answer in one sentence": ("standing_wish", {"wish": "answer in one sentence"}), "in Gmail always sign with Sam": ("standing_wish", {"wish": "always sign with Sam", "app": "Gmail"}),
                            "only look at Chrome": ("look_only_at", {"app": "Chrome"}), "look at everything again": ("look_only_at", {"app": "everything"})}.items():
            self.assertEqual(phrases.parse_steps(words), [step], words)
        for words in ("I always forget my keys", "always on my mind is a song", "he is always late"):
            self.assertIsNone(phrases.parse_steps(words), words)

    def test_forgetting_the_talk_starts_fresh(self):
        self.assertTrue(phrases.forgets_talk("Forget what we talked about."))
        self.assertFalse(phrases.forgets_talk("forget about my exam"))
        jarvis = engine.Engine(Settings(voice_replies=False), lambda event, **data: None)
        jarvis.brain = brain.Brain.__new__(brain.Brain)
        jarvis.brain.history = [{"role": "user", "content": "x"}]
        with mock.patch.object(extras, "find_routine", lambda _: None):
            self.assertIn("Forgotten", jarvis._reply_to("forget what we talked about"))
        self.assertEqual(jarvis.brain.history, [])


class SeeingTests(unittest.TestCase):
    def picture(self, windows, only=""):
        """A white screen of 100 x 100 with these windows, front to back. Returns which places the AI sees."""
        from PIL import Image
        listed = [SimpleNamespace(hwnd=number, process=process) for number, (process, _) in enumerate(windows)]
        with mock.patch.object(screen.winapi, "list_windows", lambda: listed), mock.patch.object(screen, "_place_of", lambda hwnd: windows[hwnd][1]), \
                mock.patch.object(screen.user32, "IsIconic", lambda hwnd: 0, create=True), mock.patch.object(screen, "only_app", only):
            seen = screen._hide_secrets(Image.new("RGB", (100, 100), "white"), (0, 0, 100, 100))
        return lambda x, y: seen.getpixel((x, y)) == (255, 255, 255)

    def test_password_managers_are_black(self):
        sees = self.picture([("chrome", (0, 0, 40, 40)), ("bitwarden", (50, 50, 90, 90))])
        self.assertEqual((sees(20, 20), sees(70, 70), sees(45, 45)), (True, False, True))

    def test_only_one_app_is_seen_and_nothing_that_lies_over_it(self):
        sees = self.picture([("whatsapp", (0, 0, 30, 30)), ("chrome", (10, 10, 80, 80)), ("word", (0, 0, 100, 100))], only="chrome")
        self.assertEqual((sees(50, 50), sees(20, 20), sees(90, 90), sees(5, 5)), (True, False, False, False))


class TypingTests(unittest.TestCase):
    def type(self, content, boxes, check=True):
        typed, ctx, boxes = [], SimpleNamespace(), iter(boxes)
        board = mock.MagicMock()
        with mock.patch.object(actions, "_focus_target"), mock.patch("pynput.keyboard.Controller", lambda: SimpleNamespace(type=typed.append)), mock.patch.object(actions, "_press", lambda keys: typed.append("+".join(keys))), \
                mock.patch.object(extras, "_Clipboard", lambda: board), mock.patch.object(controls, "focused_text", lambda: next(boxes)), mock.patch.object(actions.time, "sleep"):
            return (actions._type_and_check if check else actions.type_text)(ctx, content), typed, board

    def test_a_long_text_goes_in_as_a_whole(self):
        _, typed, board = self.type("word " * 40, [], check=False)
        self.assertEqual(typed, ["ctrl+v"])
        self.assertTrue(board.__enter__.return_value.put.called and board.__exit__.called)  # And the clipboard goes back.

    def test_notices_when_the_text_did_not_arrive(self):
        self.assertEqual(self.type("Sam", ["", "", "Sam"])[0], "Typed it")
        self.assertEqual(self.type("Sam", [None])[0], "Typed it")  # Its app doesn't tell.
        with self.assertRaises(actions.ActionError):
            self.type("Sam", ["old"] * 30)

    def test_what_was_in_a_box_of_one_line_is_replaced(self):
        for one_line, before, expected in ((True, "Newsletter", ["ctrl+a", "Sam"]), (True, "", ["Sam"]), (True, "Sam", []), (False, "Dear Maya", ["Sam"]), (True, "a\nb", ["Sam"])):
            with mock.patch.object(controls, "in_one_line", return_value=one_line):
                self.assertEqual(self.type("Sam", [before, "Sam"])[1], expected, before)


class ScreenEdgeTests(unittest.TestCase):
    def test_every_file_can_ask_windows_about_the_screen(self):
        """screen.py once fixed the type for all of them, so pointing at something failed as soon as it was loaded."""
        for place in ((50, 50), None):
            left, top, right, bottom = face.Pointer._screen_around(place)
            self.assertGreater(right - left, 600)
            self.assertGreater(bottom - top, 400)
        import inspect
        for module in (screen, face, everyday):
            self.assertNotIn("GetMonitorInfoW.argtypes = [w.HANDLE, ctypes.POINTER", inspect.getsource(module))


class WordingTests(unittest.TestCase):
    def test_going_somewhere_is_not_for_him(self):
        jarvis, asked = engine.Engine(Settings(), lambda *a, **k: None), []
        jarvis.brain = SimpleNamespace(ask=lambda request, *rest: asked.append(request) or "asked", job=None)
        with mock.patch.object(engine, "find_app", return_value=None), mock.patch.object(engine, "find_window", side_effect=actions.ActionError("no")), mock.patch.object(engine, "run_tool") as run:
            for request in ("go to the canteen", "go to mom's market"):
                self.assertIsNone(jarvis._reply_to(request, "క్యాంటీన్ కి వెళ్దాం పద"), request)
            jarvis._reply_to("go to my college website", "నా కాలేజ్ వెబ్‌సైట్ కి వెళ్ళు")
        self.assertEqual((len(asked), run.called), (1, False))

    def test_other_ways_to_say_it(self):
        for text, step in {"let my claude use this pc": ("claude_access", {"on": True}), "don't let my claude use this laptop any more": ("claude_access", {"on": False}), "what did you do today": ("what_i_did", {"what": "all"})}.items():
            self.assertEqual(phrases.parse_steps(phrases.clean(text)), [step], text)
        for text, kind in {"Tell me what you will do first": "on", "always tell me what you're going to do": "on", "just do things straight away": "off", "do everything without asking me": "off"}.items():
            self.assertEqual((phrases.about_showing_first(phrases.clean(text)) or [None])[0], kind, text)
        self.assertIsNone(phrases.about_showing_first("do things"))


class MuteTests(unittest.TestCase):
    def jarvis(self, name="Laptop", yes=True):
        told = []
        jarvis = engine.Engine(Settings(voice_replies=False), lambda event, **data: told.append((event, data.get("text"))))
        jarvis.mic = mock.Mock(on=True, called="Headset", borrowed="Laptop", muted=lambda now=False: name)
        jarvis.confirm = lambda what: told.append(("asked", what)) or yes
        return jarvis, told

    def test_says_it_once_and_when_it_is_over(self):
        jarvis, told = self.jarvis()
        for _ in range(3):
            jarvis._notice_mute()
        self.assertEqual([event for event, _ in told], ["error"])
        self.assertIn("Laptop is muted in Windows", told[0][1])
        jarvis.mic.muted = lambda now=False: ""
        jarvis._notice_mute()
        self.assertEqual(told[-1], ("info", "Your microphone is on again."))

    def test_offers_to_turn_it_on_when_the_user_wants_to_talk(self):
        for name, yes, starts, turned_on in (("Laptop", True, True, 1), ("Laptop", False, False, 0), ("", True, True, 0)):
            jarvis, told = self.jarvis(name, yes)
            with mock.patch.object(engine.speech, "set_muted", return_value=True) as switch, mock.patch.object(jarvis, "_start_conversation") as start, mock.patch.object(jarvis, "_idle"):
                jarvis._do("listen", None)
            self.assertEqual((start.called, switch.call_count, bool(told)), (starts, turned_on, bool(name)))

    def test_unmute_means_the_one_he_listens_through_too(self):
        from voicecontrol import speech
        with mock.patch.object(speech, "default_microphone", return_value=("1", "Headset")), mock.patch.object(speech, "set_muted", return_value=True) as switch:
            everyday.microphone(self.jarvis()[0], True)
        self.assertEqual(sorted(call.args for call in switch.call_args_list), [("Headset", False), ("Laptop", False)])


class BrowserTests(unittest.TestCase):
    def browse(self, windows, browser=None, always="", missing=()):
        started = []

        def start(program, *rest):
            if program in missing:
                raise OSError
            started.append(program)
        ctx = SimpleNamespace(settings=Settings(browser=always))
        with mock.patch.object(actions.winapi, "list_windows", return_value=[SimpleNamespace(process=name, title="", hwnd=1) for name in windows]), mock.patch.object(actions.os, "startfile", start), \
                mock.patch.object(actions.webbrowser, "open", lambda url: started.append("Windows' own")):
            said = actions.open_website(ctx, "classroom.google.com", browser)
        return started, said

    def test_where_a_website_opens(self):
        self.assertEqual(self.browse(["explorer", "chrome", "msedge"]), (["chrome.exe"], "Opening classroom.google.com in Chrome"))  # The one in front.
        self.assertEqual(self.browse(["chrome"], "edge")[0], ["msedge.exe"])  # What was said counts most.
        self.assertEqual(self.browse(["msedge"], always="chrome")[0], ["chrome.exe"])
        self.assertEqual(self.browse([]), (["Windows' own"], "Opening classroom.google.com"))
        with self.assertRaises(actions.ActionError):
            self.browse([], "firefox", missing=("firefox.exe",))  # Not quietly in another one.

    def test_the_same_page_in_the_other_browser(self):
        did = []
        jarvis = engine.Engine(Settings(voice_replies=False), lambda event, **data: None)
        jarvis.brain = SimpleNamespace(ask=lambda *a: self.fail("the AI isn't needed"), job=None)
        with mock.patch.object(engine, "run_tool", lambda name, args, ctx: did.append((name, args)) or "OK: done"), mock.patch.object(extras, "find_routine", lambda _: None), mock.patch.object(engine, "find_app", lambda name, minimum=0: {"Name": name}):
            jarvis._reply_to("I said Chrome, not Edge")
            jarvis._reply_to("open Google Classroom")
            jarvis._reply_to("I said Chrome, not Edge")
        self.assertEqual(did, [("open_app", {"name": "Chrome"}), ("open_website", {"url": "classroom.google.com"}), ("open_website", {"url": "classroom.google.com", "browser": "chrome"})])

    def test_only_the_tab_is_closed(self):
        browser, app = SimpleNamespace(process="chrome", title="Lofi - YouTube - Google Chrome", hwnd=5), SimpleNamespace(process="whatsapp", title="WhatsApp", hwnd=6)
        with mock.patch.object(actions.winapi, "list_windows", return_value=[browser, app]), mock.patch.object(controls, "tabs", return_value=[("Lofi - YouTube", "tab 1", True), ("Home - Classroom", "tab 2", False)]), \
                mock.patch.object(controls, "address", return_value="youtube.com/watch"), mock.patch.object(controls, "close_tab", return_value=True) as close, mock.patch.object(actions.winapi, "ask_to_close") as whole, \
                mock.patch.object(actions, "_still_open", return_value=[]):
            self.assertEqual(actions.close_app(None, "YouTube"), "Closed YouTube")
            actions.close_app(None, "Google Classroom")
            self.assertEqual([call.args[0] for call in close.call_args_list], ["tab 1", "tab 2"])
            whole.assert_not_called()
            for name in ("Chrome", "WhatsApp"):  # A browser itself, and an app with its own window.
                actions.close_app(None, name)
            self.assertEqual(whole.call_count, 2)


class NoSpeechTests(unittest.TestCase):
    """On 26 December 2026 he said "Yes, Boss?" and then ignored two sounds as "a voice that didn't match yours (scored 0.00)"."""

    def jarvis(self, score):
        told = []
        jarvis = engine.Engine(Settings(voice_replies=False), lambda event, **data: told.append(data.get("text", "")))
        jarvis.matcher = mock.Mock(learned=True, threshold=0.44, telugu=None, is_owner=lambda audio: (score >= 0.44, score), needed=lambda audio: 0.36)
        return jarvis, told

    def test_too_little_speech_is_not_another_voice(self):
        for score, unclear, words in ((0.0, True, "too little speech"), (0.12, False, "didn't match yours")):
            jarvis, told = self.jarvis(score)
            self.assertFalse(jarvis._is_owner(b"x"))
            self.assertEqual(jarvis._unclear, unclear)
            self.assertIn(words, told[-1])
        jarvis, _ = self.jarvis(0.0)
        jarvis._is_owner(b"x")
        jarvis.matcher.is_owner = lambda audio: (True, 0.7)
        self.assertTrue(jarvis._is_owner(b"x"))
        self.assertFalse(jarvis._unclear)

    def test_everything_wakes_up_at_the_call(self):
        import time
        jarvis, _ = self.jarvis(0.7)
        jarvis.recognizer, jarvis.free_telugu, jarvis.brain, jarvis.voice = mock.Mock(), mock.Mock(), mock.Mock(), None
        jarvis.matcher.touch.side_effect = OSError  # One that fails doesn't stop the others.
        jarvis._awaken()
        jarvis._awaken()  # Not again so soon.
        for _ in range(100):
            if jarvis.brain.touch.called:
                break
            time.sleep(0.01)
        self.assertEqual([part.call_count for part in (jarvis.recognizer.rouse, jarvis.matcher.touch, jarvis.free_telugu.touch, jarvis.brain.touch)], [1, 1, 1, 1])


class NearlyMyVoiceTests(unittest.TestCase):
    """0.43 of the 0.44 needed was ignored, seconds after a sure match."""

    def matcher(self):
        import numpy as np

        from voicecontrol import voiceprint
        matcher = voiceprint.VoiceMatcher.__new__(voiceprint.VoiceMatcher)

        def voice(owner, tone, other=0.0):  # Three numbers are enough: how much it is the owner, how it sounded just now, and somebody else.
            made = np.array([owner, tone, other, 0.0], np.float32)
            made[3] = max(0.0, 1 - float(made @ made)) ** 0.5
            return made
        matcher.voice, matcher.threshold, matcher.telugu, matcher._heard = np.array([1, 0, 0, 0], np.float32), 0.44, None, []
        matcher.describe, matcher.needed = lambda audio: audio, lambda audio: 0.44
        return matcher, voice, voiceprint

    def test_just_below_counts_right_after_a_sure_match(self):
        matcher, voice, voiceprint = self.matcher()
        nearly, stranger, far = voice(0.43, 0.6), voice(0.41, 0.0, 0.9), voice(0.25, 0.7)
        self.assertFalse(matcher.is_owner(nearly)[0])  # Nothing to compare with yet.
        self.assertTrue(matcher.is_owner(voice(0.6, 0.6))[0])
        self.assertTrue(matcher.is_owner(nearly)[0])
        self.assertLess(matcher.is_owner(nearly)[1], 0.44)  # So it still doesn't count as sure, and risky things are asked.
        self.assertFalse(matcher.is_owner(stranger)[0])
        self.assertFalse(matcher.is_owner(far)[0])
        self.assertEqual(matcher.is_owner(None), (False, 0.0))
        with mock.patch.object(voiceprint.time, "monotonic", return_value=voiceprint.time.monotonic() + 200):
            self.assertFalse(matcher.is_owner(nearly)[0])  # Too long ago.


if __name__ == "__main__":
    unittest.main()
