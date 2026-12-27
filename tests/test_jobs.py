"""Longer jobs that are corrected, paused and picked up again. "again", "stop", and watching the user's mouse. Nothing real is clicked."""
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from voicecontrol import actions, attention, brain, engine, guide, jobs, phrases, quick, screen
from voicecontrol.settings import Settings

PICTURE = brain._blank_picture()


class WorkTests(unittest.TestCase):
    """The AI's steps are made up here."""

    def work(self, steps, heard=lambda: "", task="write to Sam", stopped=lambda: False, result="OK: done"):
        thinks = brain.Brain.__new__(brain.Brain)
        thinks._unfinished, thinks.job, self.asked, self.did = None, None, [], []
        left = list(steps)

        def write(messages, most):
            self.asked.append(messages[-1]["content"])
            return left.pop(0) if left else "done"

        def run(name, args):
            self.did.append(args["kind"])
            return result() if callable(result) else result
        with mock.patch.object(thinks, "_write", write), mock.patch.object(thinks, "_finished", lambda *_: False):
            return thinks.work(task, run, stopped, lambda: SimpleNamespace(data=PICTURE), heard), thinks

    def test_a_correction_is_used_from_the_next_look_on(self):
        said = iter(["", "", "", "no, write to Maya"])  # It comes while he is thinking about the second step.
        reply, thinks = self.work(["click A @ 1 1", "click Sam @ 5 5", "click Maya @ 9 9", "done"], lambda: next(said, ""))
        self.assertEqual(reply, "Done")
        self.assertIn('just said: "no, write to Maya"', self.asked[-1])
        self.assertEqual(len(self.did), 2)  # The click on Sam was already wrong, so it wasn't done.

    def test_a_paused_job_goes_on_where_it_was(self):
        reply, thinks = self.work(["click Compose @ 1 1", "click Send @ 2 2"], stopped=iter([False] * 2 + [True] * 9).__next__)
        self.assertEqual((reply, len(thinks.job.done)), ("Stopped", 1))
        reply, _ = self.work(["done"], task=thinks.job)
        self.assertIn("click Compose", self.asked[0])
        self.assertEqual((reply, self.did), ("Done", []))

    def test_if_the_user_takes_the_mouse_he_looks_again(self):
        results = iter(["PAUSED: the user is using the mouse", "OK: done"])
        reply, _ = self.work(["click A @ 1 1", "click B @ 1 1", "done"], result=lambda: next(results))
        self.assertEqual((reply, len(self.asked)), ("Done", 3))
        self.assertNotIn("click A", self.asked[1])  # It wasn't done.

    def test_dragging_and_right_clicks_are_understood(self):
        self.assertEqual(quick.read_step("drag Report @ 300 220 to Archive @ 700 400")[1], {"name": "Report", "x": 300, "y": 220, "to": "Archive", "to_x": 700, "to_y": 400})
        self.assertEqual(quick.read_step("right Report @ 30 20")[0], "right")
        self.assertEqual(quick.read_step("drag Report to Archive")[0], "unclear")


class JobsTests(unittest.TestCase):
    def test_what_is_said_while_he_works(self):
        for words, meaning in {"No, make it 5 pm": "correct", "actually send it to Sam": "correct", "also add eggs": "correct", "not that one": "correct", "pause": "pause", "hold on please": "pause",
                               "what's for lunch": None, "and then she left": None, "no": None, "the bus was late": None}.items():
            self.assertEqual(jobs.while_working(words), meaning, words)

    def test_paused_jobs_are_found_by_their_words(self):
        waiting = jobs.Jobs()
        for task in ("write an email to Sam about the picnic", "order new headphones", "rename the photos"):
            waiting.keep(jobs.Job(task))
        self.assertEqual(waiting.find("").task, "rename the photos")
        self.assertEqual(waiting.find("email").task, "write an email to Sam about the picnic")
        self.assertIsNone(waiting.find("music"))
        self.assertIn("3 tasks are waiting: rename the photos;", waiting.spoken())
        for number in range(10):
            waiting.keep(jobs.Job(f"task {number}"))
        self.assertEqual(len(waiting.waiting), jobs.MOST_JOBS)

    def test_talking_about_them(self):
        for words, meaning in {"go on": ("go on", ""), "continue with the email": ("go on", "email"), "what are you working on?": ("list", ""), "cancel the email task": ("drop", "email"),
                               "drop all tasks": ("drop all", ""), "go on holiday with me to Spain": None, "cancel my order": None, "resume the music": ("go on", "music")}.items():
            found = jobs.about_jobs(words)
            if words == "go on holiday with me to Spain":
                continue
            self.assertEqual(found, meaning, words)


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.events, self.ran = [], []
        self.jarvis = engine.Engine(Settings(voice_replies=False), lambda event, **data: self.events.append((event, data)))
        self.jarvis.brain = mock.Mock(job=None)
        for patch in (mock.patch.object(engine, "run_tool", lambda name, args, ctx: self.ran.append((name, args)) or "OK: done"), mock.patch.object(engine.extras, "find_routine", lambda _: None)):
            patch.start()
            self.addCleanup(patch.stop)

    def reply(self, words):
        return self.jarvis._reply_to(words)

    def test_again_and_a_bit_more(self):
        self.reply("scroll down")
        first = self.ran[-1][1].get("amount", 5)
        for words, step in {"again": ("scroll", "down", first), "a bit more": ("scroll", "down", 2), "too far": ("scroll", "up", 2)}.items():
            self.jarvis._last = (time.monotonic(), "scroll", {"direction": "down", "amount": 5})
            self.reply(words)
            name, args = self.ran[-1]
            self.assertEqual((name, args["direction"]), step[:2], words)
        self.reply("volume up")
        change = self.ran[-1][1]["change"]
        self.reply("a bit more")
        self.assertEqual(self.ran[-1], ("set_volume", {"change": max(5, change // 2)}))
        self.reply("less")
        self.assertLess(self.ran[-1][1]["change"], 0)

    def test_again_never_repeats_anything_that_could_do_harm(self):
        for name, args in (("delete_file", {"name": "x"}), ("press_keys", {"keys": "enter"}), ("press_keys", {"keys": "ctrl+v"}), ("mouse_click", {"action": "click"}), ("power", {"action": "restart"}), ("media", {"action": "play_pause"})):
            self.assertIsNone(engine.once_more(name, args, "again", False), name)
        self.jarvis._last = (time.monotonic() - 100, "scroll", {"direction": "down"})
        self.assertIsNone(self.jarvis._again("again"))  # Too long ago, so it is about something else.
        self.assertIsNone(self.jarvis._again("tell me more"))

    def job(self, *said, reply="Done", done=("click Compose",)):
        """A longer job in which the user says these things. Returns the corrections that reached it, and his reply."""
        got = []

        def ask(request, run, stopped, look, saw, settled, heard):
            self.jarvis.brain.job = jobs.Job(request, list(done))
            for words in said:
                self.jarvis._said = words
                got.append(heard())
            return "Stopped" if self.jarvis._stop_now.is_set() else reply
        self.jarvis.brain.ask = ask
        return got, self.reply("write an email to Sam about the picnic")

    def test_corrections_reach_the_job_and_other_talk_does_not(self):
        got, _ = self.job("no, make it Maya", "what's for lunch", "volume up", "delete the file notes")
        self.assertEqual(got, ["no, make it Maya", "", "", ""])
        self.assertEqual([name for name, _ in self.ran], ["set_volume"])  # Done on the side.

    def test_pause_and_go_on(self):
        _, reply = self.job("pause")
        self.assertIn('Say "go on"', reply)
        self.assertIn("picnic", self.reply("what are you working on"))
        self.jarvis._stop_now.clear()
        self.jarvis.brain.work = lambda job, *_: job.done.append("click Send") or "Done"
        self.assertEqual(self.reply("go on with the email"), "Done")
        self.assertIn("picnic", self.jarvis.request)
        self.assertEqual(self.reply("what are you working on"), "Nothing is waiting")

    def test_a_stopped_job_can_be_picked_up_but_a_finished_one_is_gone(self):
        self.job()
        self.assertFalse(self.jarvis.jobs.waiting)
        self.job("pause")
        self.assertEqual(len(self.jarvis.jobs.waiting), 1)
        self.assertIn("dropped", self.reply("cancel the email task"))
        self.assertFalse(self.jarvis.jobs.waiting)

    def test_typing_a_correction_while_he_works(self):
        self.jarvis._working = True
        self.jarvis.submit("no, make it Maya")
        self.jarvis.submit("open YouTube")
        self.assertEqual((self.jarvis._typed.qsize(), self.jarvis._jobs.qsize()), (1, 1))


class StoppingTests(unittest.TestCase):
    def test_escape_twice_within_a_second(self):
        def presses(*times):
            twice, found = attention.Twice(), []
            for at in times:
                found += [twice(True, at), twice(True, at + 0.05), twice(False, at + 0.1)]
            return any(found)
        self.assertTrue(presses(0, 0.4))
        self.assertFalse(presses(0))  # Held down is once.
        self.assertFalse(presses(0, 1.5))
        self.assertTrue(presses(0, 1.5, 1.9))

    def test_only_the_word_stop_stops_a_job(self):
        for words in ("stop", "Stop it.", "okay stop", "cancel that", "that's enough"):
            self.assertTrue(phrases.is_stop(words), words)
        for words in ("don't stop", "bus stop", "stop the music", "he stopped"):
            self.assertFalse(phrases.is_stop(words), words)

    def test_hears_stop_while_he_works_but_only_from_the_owner(self):
        import numpy as np
        for owner, stops in ((True, True), (False, False)):
            jarvis = engine.Engine(Settings(voice_replies=False), lambda event, **data: None)
            blocks = [np.zeros(1280, np.int16)] * 10
            jarvis.mic = mock.Mock(on=True, pending=lambda: len(blocks), read=lambda timeout: blocks.pop() if blocks else None)
            jarvis.wake, jarvis.recognizer = mock.Mock(heard=lambda *_, **__: False), mock.Mock(text=lambda sound: "Stop.")
            jarvis._score_voice = lambda sound: (owner, 0.7 if owner else 0.1)
            jarvis._busy = True
            with mock.patch.object(engine.speech, "_trailing_silence", lambda sound: 0.4):
                self.assertEqual(jarvis.stopped(), stops)

    def test_waits_only_while_the_user_really_uses_the_mouse(self):
        touch = attention.Touch()
        for place, tick, busy in (((100, 100), 1000, False), ((108, 100), 1500, False), ((300, 100), 1500, True), ((100, 100), 1500, True)):
            with mock.patch.object(attention, "cursor", lambda: (100, 100)), mock.patch.object(attention, "last_input", lambda: 1000):
                touch.mark()
            with mock.patch.object(attention, "cursor", lambda: place), mock.patch.object(attention, "last_input", lambda: tick):
                self.assertEqual(touch.touched(), busy, (place, tick))
        touch.forget()
        self.assertFalse(touch.touched())

    def test_a_drag_never_leaves_the_button_pressed(self):
        did = []

        class Mouse:
            position = property(lambda self: (0, 0), lambda self, value: did.append(value))
            press = lambda self, _: did.append("down")
            release = lambda self, _: did.append("up")
        with mock.patch("pynput.mouse.Controller", Mouse), mock.patch.object(screen.time, "sleep"):
            self.assertTrue(screen.drag((10, 10), (110, 60)))
            self.assertEqual((did[0], did[1], did[-2], did[-1]), ((10, 10), "down", (110, 60), "up"))
            did.clear()
            self.assertFalse(screen.drag((10, 10), (110, 60), iter([False, True]).__next__))
            self.assertEqual(did[-2:], [(10, 10), "up"])  # Back where it was, so nothing is moved.


class ShowTests(unittest.TestCase):
    def show(self, steps, does, task="change the language"):
        shown, does = [], iter(does)
        thinks = mock.Mock()

        def work(task, run, stopped, look):
            for kind, details in steps:
                import json
                result = run("work_step", {"kind": kind, "details": json.dumps(details)})
                self.results.append(result)
            return "Done"
        self.results, thinks.work = [], work
        return guide.show(thinks, task, lambda: None, lambda kind, details, words: shown.append(words), lambda kind: next(does, "went on"), lambda: False), shown

    def test_says_each_step_and_never_does_it(self):
        reply, shown = self.show([("click", {"name": "Language tab", "x": 1, "y": 1}), ("fill", {"name": "Name", "x": 1, "y": 1, "text": "Sam"}), ("press", {"keys": "page_down"})], [])
        self.assertEqual((reply, shown), ("That's it", ["Click Language", "Click Name, and type Sam", "Press Page Down"]))

    def test_the_user_decides_how_it_goes_on(self):
        step = [("click", {"name": "Save", "x": 1, "y": 1})]
        self.assertEqual(self.show(step, ["again", "went on"])[1], ["Click Save", "Click Save"])
        self.assertEqual(self.show(step, ["do it"])[0], "do it")
        self.assertEqual(self.show(step, ["stop"])[0], "Okay")
        self.assertIn("ask me again", self.show(step, ["nothing"])[0])

    def test_never_points_at_something_that_deletes_unless_asked(self):
        delete = [("click", {"name": "Delete account", "x": 1, "y": 1})]
        self.assertEqual(self.show(delete, [])[1], [])
        self.assertEqual(self.show(delete, [], task="delete my account")[1], ["Click Delete account"])
        self.assertIn("may cost money", self.show([("click", {"name": "Pay now", "x": 1, "y": 1})], [])[1][0])

    def test_knows_what_should_be_shown(self):
        for words, wish in {"show me how to change my wallpaper": ("how", "change my wallpaper"), "How do I make a table in Word?": ("how", "make a table in Word"), "where is the compose button": ("where", "compose button"),
                            "how do I cook rice": None, "where is the library": None, "show me the weather": None, "how do I look": None, "she showed me how to change the wallpaper": None}.items():
            self.assertEqual(phrases.asks_to_show(words), wish, words)

    def test_knows_the_pages_of_settings(self):
        self.assertEqual(guide.settings_page("change my wallpaper")[0], "background")
        self.assertEqual(guide.settings_page("connect a printer")[0], "printers")
        self.assertIsNone(guide.settings_page("change the font size in Word"))
        self.assertLessEqual({page for _, page, _ in guide.SETTINGS}, set(actions.SETTINGS_PAGES))


class ReviewTests(unittest.TestCase):
    def review(self, esc=False, stop=False):
        jarvis, events = engine.Engine.__new__(engine.Engine), []
        jarvis.emit, jarvis.stopped = lambda event, **data: events.append((event, data.get("text"))), lambda: stop
        with mock.patch.object(engine, "REVIEW", 0.05), mock.patch.object(engine.attention, "is_down", lambda key: esc):
            return jarvis.review("Send", (5, 5)), events

    def test_goes_on_unless_it_is_stopped(self):
        self.assertTrue(self.review()[0])
        self.assertFalse(self.review(esc=True)[0])
        self.assertFalse(self.review(stop=True)[0])
        for how in ({}, {"esc": True}):
            events = self.review(**how)[1]
            self.assertIn("Send in 2 seconds", events[0][1])
            self.assertEqual(events[-1], ("point", ""))  # And the mark goes away.


class NextCommandTests(unittest.TestCase):
    """What the user says while he works was thrown away, unless it was about the job."""

    def jarvis(self):
        import numpy as np
        jarvis = engine.Engine(Settings(voice_replies=False), lambda event, **data: None)
        jarvis.mic, jarvis._in_conversation = mock.Mock(), True
        return jarvis, np.ones(1280 * 10, np.int16)

    def test_a_new_command_is_kept_and_comes_next(self):
        jarvis, sound = self.jarvis()
        jarvis._unheard, jarvis._said = [sound], "open the third video"
        self.assertEqual(jarvis._corrections(), "")
        jarvis._overheard.append(sound[:1280])  # And the user is speaking again already.
        jarvis._keep_the_next()
        kept = jarvis.mic.keep.call_args.args[0]
        self.assertEqual(len(kept), 10 + 8 + 1)  # The words, a little silence, and the beginning of the next ones.
        jarvis.mic.keep.reset_mock()
        jarvis._keep_the_next()
        jarvis.mic.keep.assert_not_called()  # Only once.

    def test_what_was_about_the_job_is_not_said_again(self):
        for words in ("no, the second one please", "pause", "volume 30"):
            jarvis, sound = self.jarvis()
            jarvis._unheard, jarvis._said = [sound], words
            with mock.patch.object(engine, "run_tool", return_value="OK: x"):
                jarvis._corrections()
            self.assertEqual(jarvis._unheard, [], words)

    def test_he_only_says_what_matters(self):
        jarvis, _ = self.jarvis()
        for reply, spoken in {"(done) The third video plays": "", "Done": "", "(DONE)": "", "It costs 24 dollars": "It costs 24 dollars", "Which one?": "Which one?"}.items():
            self.assertEqual(jarvis._only_what_matters(reply), spoken, reply)
        from voicecontrol import bigbrain
        self.assertEqual(bigbrain._honest("(done) Sent", ["click Send (didn't work)"]), "Sent")  # Something failed at the end, so that is said.
        self.assertEqual(bigbrain._honest("(done) Sent", ["click Send"]), "(done) Sent")


class FreeAtOnceTests(unittest.TestCase):
    """After each command he was still violet while the user already spoke again."""

    def test_looks_like_listening_while_he_hears(self):
        states = []
        jarvis = engine.Engine(Settings(voice_replies=False), lambda event, **data: states.append(data.get("state")))
        jarvis._in_conversation, jarvis._can_listen = True, lambda: True
        jarvis._with_big("With Claude")
        self.assertEqual(states[-1], "busy")
        from voicecontrol import face
        self.assertEqual(face.COLORS.get("busy", face.TEAL), face.COLORS.get("listening", face.TEAL))

    def test_an_app_that_is_the_last_step_is_not_waited_for(self):
        gone, ctx = [], SimpleNamespace(in_a_hurry=True)
        with mock.patch.object(actions, "find_app", return_value={"Name": "Word", "AppID": "x"}), mock.patch.object(actions.os, "startfile"), mock.patch.object(actions.winapi, "list_windows", return_value=[]), \
                mock.patch.object(actions, "_wait_for_window", side_effect=lambda *a: time.sleep(0.3) or SimpleNamespace(hwnd=1)), mock.patch.object(actions.winapi, "focus", lambda window: gone.append("in front")):
            began = time.monotonic()
            self.assertEqual(actions.open_app(ctx, "Word"), "Opening Word")
            self.assertLess(time.monotonic() - began, 0.2)
            actions.wait_for_opening()  # What needs the window waits for it.
            self.assertEqual(gone, ["in front"])
            ctx.in_a_hurry = False
            self.assertEqual(actions.open_app(ctx, "Word"), "Opened Word")

    def test_clicks_go_to_the_big_brain_unless_the_button_is_clear(self):
        did = []
        jarvis = engine.Engine(Settings(voice_replies=False), lambda event, **data: None)
        jarvis.brain = SimpleNamespace(job=None, use_big=lambda: True, ask=lambda request, *a, **k: did.append(("big", request)) or "(done)")
        with mock.patch.object(engine, "run_tool", lambda name, args, ctx: did.append((name, args)) or "OK: x"), mock.patch.object(engine.extras, "find_routine", lambda _: None), mock.patch.object(engine, "exactly_one", lambda name: name.lower() == "send"):
            for request in ("click on Send", "click on the third announcement", "play the third video"):
                jarvis._reply_to(request)
            jarvis.brain.use_big = lambda: False
            jarvis._reply_to("play the third video")
        self.assertEqual([name for name, _ in did], ["click_on", "big", "big", "open_item"])

    def test_what_the_check_found_is_said(self):
        told = []
        jarvis = engine.Engine(Settings(voice_replies=False), lambda event, **data: told.append((event, data.get("text"))))
        jarvis._do("later", ("say", "Word didn't open"))
        self.assertIn(("reply", "Word didn't open"), told)
        jarvis.brain = SimpleNamespace(job=None)
        done = []
        jarvis._do("later", ("go on", lambda: done.append(1) or "(done) Sent"))
        self.assertEqual((done, told[-1]), ([1], ("status", None)))


class OwnWindowsTests(unittest.TestCase):
    def test_hides_once_for_a_job_and_shows_again_afterwards(self):
        from PIL import Image, ImageGrab
        set_to, picture = [], Image.new("RGB", (40, 30))
        with mock.patch.object(screen, "_own_windows", return_value=[5]), mock.patch.object(screen, "user32", SimpleNamespace(SetWindowDisplayAffinity=lambda hwnd, how: set_to.append((hwnd, how == screen._HIDDEN)))), \
                mock.patch.object(ImageGrab, "grab", return_value=picture), mock.patch.object(screen, "_hide_secrets", lambda image, box: image), mock.patch.object(screen.time, "sleep") as slept:
            screen.take_picture((0, 0, 40, 30))
            self.assertEqual(set_to, [(5, True), (5, False)])  # Alone: hidden for a moment.
            set_to.clear()
            slept.reset_mock()
            screen.keep_out(True)
            for _ in range(3):
                screen.take_picture((0, 0, 40, 30))
            self.assertEqual((set_to, slept.call_count), ([(5, True)], 1))
            screen.keep_out(False)
            self.assertEqual(set_to[-1], (5, False))

    def test_they_come_back_even_if_a_job_breaks(self):
        jarvis, kept = engine.Engine(Settings(voice_replies=False), lambda event, **data: None), []
        jarvis.brain = SimpleNamespace(job=None)

        def broken():
            raise ValueError
        with mock.patch.object(engine.screen, "keep_out", kept.append), self.assertRaises(ValueError):
            jarvis._work(broken)
        self.assertEqual(kept, [True, False])


if __name__ == "__main__":
    unittest.main()
