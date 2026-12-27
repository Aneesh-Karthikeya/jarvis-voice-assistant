"""Waiting for something on the screen, the history, the self-check, showing first, and doing the first part while the user still speaks."""
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from voicecontrol import assist, brain, engine, extras, phrases, quick, watching, winapi
from voicecontrol.settings import Settings

PICTURE = SimpleNamespace(data=brain._blank_picture())


class WatchTests(unittest.TestCase):
    def watcher(self, answers, busy=False):
        self.said, self.looks = [], 0

        def is_true(what, picture):
            self.looks += 1
            return next(answers)
        return watching.Watcher(lambda: PICTURE, is_true, lambda: busy, self.said.append)

    def test_tells_once_it_was_seen_twice(self):
        watcher = self.watcher(iter([False, True, False, True, True, True]))
        watcher.watches = [watching.Watch("the page has loaded")]
        for _ in range(8):
            with mock.patch.object(brain, "_differs", lambda *_: True):
                watcher.check()
        self.assertEqual((self.said, watcher.watches), (["You wanted to know when the page has loaded. It's so far now"], []))

    def test_does_not_look_while_busy_or_when_nothing_changed(self):
        watcher = self.watcher(iter([False] * 9), busy=True)
        watcher.watches = [watching.Watch("x")]
        watcher.check()
        self.assertEqual(self.looks, 0)
        watcher._busy = lambda: False
        watcher.watches[0].since -= 100
        for _ in range(4):
            watcher.check()
        self.assertEqual(self.looks, 1)  # The picture stayed the same.

    def test_a_download_is_watched_in_its_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            part = Path(folder) / "film.mp4.crdownload"
            part.write_text("x")
            watcher = self.watcher(iter([]))
            watcher.watches = [watching.Watch("the download is done", watching.running_downloads(Path(folder)))]
            watcher.check()
            self.assertEqual(self.said, [])
            part.unlink()
            watcher.check()
        self.assertEqual((self.said, self.looks), (["The download is finished"], 0))

    def test_history(self):
        history = watching.History()
        self.assertIn("Nothing yet", history.last())
        for number in range(4):
            history.note(f"command {number}", ["open Chrome"], 0.2 * (number + 1))
        self.assertIn('"command 3": open Chrome', history.last())
        self.assertIn("within", history.speed())

    def test_the_self_check_says_what_helps(self):
        ctx = SimpleNamespace(recognizer=SimpleNamespace(device="graphics card"), mic=SimpleNamespace(on=True, level=0.0, using="Headset"), matcher=SimpleNamespace(learned=True, telugu=None), settings=Settings(), brain=None, free_telugu=object())
        good, bad = watching.find_problems(ctx)
        self.assertIn("hearing on your graphics card", good)
        self.assertTrue(any("Headset" in one for one in bad) and any("Telugu sentences" in one for one in bad) and any("AI isn't running" in one for one in bad))


class AssistTests(unittest.TestCase):
    def test_moments(self):
        now = datetime(2026, 12, 25, 14)
        for words, moment, clock in (("tomorrow at 5", (2026, 12, 26, 17), True), ("on 12 January at half past three", (2027, 1, 12, 15, 30), True), ("Monday at 10 am", (2026, 12, 28, 10), True), ("next Friday", (2027, 1, 1, 9), False), ("on the 3rd of March 2027 at noon", (2027, 3, 3, 12), True)):
            self.assertEqual(assist.when_is(words, now), (datetime(*moment), clock), words)

    def test_reads_only_the_text_of_a_page(self):
        title, words = assist.readable("<title>A page</title><nav><li>Menu with many words that nobody wants to read here</li></nav><script>x='<p>no</p>'</script><h1>Black holes explained</h1><p>They form when <b>very</b> large stars collapse at the end of their life.</p><p>short</p>")
        self.assertEqual((title, words), ("A page", "Black holes explained\nThey form when very large stars collapse at the end of their life."))

    def test_never_reads_the_home_network(self):
        for address in ("http://127.0.0.1:11500/", "http://192.168.0.1/", "http://localhost/", "file:///C:/x", "ftp://example.com/x"):
            self.assertFalse(assist.is_public(address), address)

    def test_results_of_a_search(self):
        links = [("A", "https://www.nasa.gov/a#x"), ("B", "https://www.google.com/maps"), ("C", "https://www.nasa.gov/b"), ("D", "https://en.wikipedia.org/wiki/X"), ("E", "https://www.youtube.com/watch?v=1")]
        self.assertEqual(assist.results_of(links), ["https://www.nasa.gov/a", "https://en.wikipedia.org/wiki/X"])

    def test_documents_never_replace_one_and_programs_are_not_run(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(winapi, "known_folder", lambda _: Path(folder)), mock.patch.object(assist.os, "startfile") as opened, mock.patch.object(assist.subprocess, "Popen") as shown:
            first, second = assist.save_document("A: test", "# Title\n\nHello **you**\n- one", ".docx"), assist.save_document("A: test", "x", ".docx")
            self.assertEqual((first.name, second.name, opened.call_count), ("A test.docx", "A test 2.docx", 2))
            import zipfile
            self.assertIn("Hello ", zipfile.ZipFile(first).read("word/document.xml").decode())
            assist.save_document("rename", "print(1)", ".py")
            self.assertEqual((opened.call_count, shown.call_args[0][0][0]), (2, "notepad.exe"))

    def test_what_can_be_said(self):
        for words, name in {"research electric cars and write a summary": "research", "write an essay about climate change": "write_document", "write a python script that renames photos": "write_document", "draft an email to sam@example.com saying I will be late": "draft_email",
                            "add dentist to my calendar on Monday at 10": "add_event", "tell me when the download is done": "watch_for", "check yourself": "check_yourself", "what did you just do": "what_i_did", "let Claude use you": "claude_access"}.items():
            self.assertEqual(phrases.parse_steps(words)[0][0], name, words)
        for words in ("are you okay", "book a table for two at 8", "let me know if you need anything", "write that down"):
            self.assertIsNone(phrases.parse_steps(words), words)
        self.assertEqual(phrases.parse_steps("tell me when it's 5 pm")[0][0], "set_alarm")


class AheadTests(unittest.TestCase):
    def test_only_parts_that_are_followed_by_more(self):
        self.assertEqual(phrases.finished_parts("open chrome and set"), [])
        self.assertEqual([step[0] for _, step in phrases.finished_parts("open chrome, mute and set the volume to")], ["open_app", "set_mute"])
        self.assertEqual(phrases.without_parts("open chrome and set the volume to 30", [("open_app", {"name": "chrome"})]), "set the volume to 30")
        self.assertIsNone(phrases.without_parts("open crumb and set the volume to 30", [("open_app", {"name": "chrome"})]))
        self.assertTrue(phrases.waits_for_more(("open_website", {"url": "youtube.com"})))

    def test_nothing_risky_is_done_ahead(self):
        self.assertFalse(quick.AT_ONCE & {"delete_file", "power", "close_app", "type_text", "press_keys", "run_powershell", "web_search", "empty_recycle_bin", "click_on"})
        self.assertIsNone(quick.first_step("volume +10"))  # The line may still go on.
        self.assertEqual(quick.first_step("volume +10\nopen Not"), ("set_volume", {"change": 10}))
        self.assertIsNone(quick.first_step("shutdown\nopen Notepad"))
        self.assertIsNone(quick.first_step("ignore\n"))

    def test_the_browser_that_was_opened_first_is_used_for_the_rest(self):
        ran = []
        jarvis = engine.Engine(Settings(voice_replies=False), lambda event, **data: None)
        jarvis._browser = "edge"
        with mock.patch.object(engine, "run_tool", lambda name, args, ctx: ran.append((name, args)) or "OK: done"), mock.patch.object(extras, "find_routine", lambda _: None):
            jarvis._reply_to("go to gmail.com")
        self.assertEqual(ran[0][1].get("browser"), "edge")

    def test_showing_first(self):
        self.assertEqual(phrases.about_showing_first("what would you do if I say open Chrome"), ("once", "open Chrome"))
        ran, asked = [], []
        jarvis = engine.Engine(Settings(voice_replies=False), lambda event, **data: None)
        jarvis.confirm = lambda what: asked.append(what) or False
        with mock.patch.object(engine, "run_tool", lambda name, args, ctx: ran.append(name) or "OK: done"), mock.patch.object(extras, "find_routine", lambda _: None):
            self.assertEqual(jarvis._reply_to("what would you do if I say open Chrome"), "I would open Chrome")
            jarvis._reply_to("always show me first")
            jarvis._reply_to("open Chrome")
            self.assertEqual((ran, asked), ([], ["I would open Chrome"]))
            jarvis._reply_to("stop asking me first")
            jarvis._reply_to("open Chrome")
        self.assertEqual(ran, ["open_app"])


if __name__ == "__main__":
    unittest.main()
