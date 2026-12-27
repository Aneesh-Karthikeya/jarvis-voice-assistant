"""Learning how the user says things, always in a temporary file."""
import json
import tempfile
import unittest
from pathlib import Path

from voicecontrol import brain, ownway  # noqa: F401  (brain brings in every action)

CLEAR = [("click_named", {"name": "Clear all"})]


class Way(unittest.TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory(prefix="jarvis-test-", ignore_cleanup_errors=True)
        self.addCleanup(place.cleanup)
        self.file, self.now = Path(place.name) / "way.json", 100.0
        self.way = ownway.OwnWay(self.file, lambda: self.now)

    def says(self, before, command, now, steps, after=3.0):
        self.way.missed(*before)
        self.now += after
        return self.way.understood(command, now, steps)


class OwnWayTests(Way):
    def test_said_again_and_understood(self):
        before = ("Clear all sheen", "క్లియర్ ఆల్ షీన్")
        self.assertEqual(self.way.known(*before), "")
        self.assertTrue(self.says(before, "clear all", ("Clear all", "క్లియర్ ఆల్"), CLEAR))
        self.assertEqual(self.way.known(*before), "clear all")
        self.assertEqual(self.way.known("Clear all shin", "క్లియర్ ఆల్ షిన్"), "clear all")  # Nearly the same.
        self.assertEqual(ownway.OwnWay(self.file).known(*before), "clear all")  # Also after a restart.
        for other in (("Clean the hall", "క్లీన్ ద హాల్"), ("What did she say", "వాట్ డిడ్ షీ సే"), ("", ""), ("Close Chrome", "క్లోజ్ క్రోమ్")):
            self.assertEqual(self.way.known(*other), "", other)

    def test_what_sounds_different_is_not_learned(self):
        self.assertEqual(self.says(("She went to the market", "షీ వెంట్ టు ద మార్కెట్"), "volume up", ("Volume up", "వాల్యూమ్ అప్"), [("set_volume", {"change": 10})]), "")
        self.assertFalse(self.file.exists())

    def test_open_alone_is_not_enough(self):
        before, now, steps = ("Warpinko", "ఓపింకో"), ("Open Chrome", "ఓపెన్ క్రోమ్"), [("open_app", {"name": "chrome"})]
        self.assertEqual(self.says(before, "open chrome", now, steps), "")
        self.assertEqual(self.way.known(*before), "")
        self.assertTrue(self.says(before, "open chrome", now, steps))  # The second time it is no chance any more.
        self.assertEqual(self.way.known(*before), "open chrome")

    def test_too_late_or_nothing_done(self):
        heard = ("Open the kalani", "ఓపెన్ క్లాడి"), "open claude", ("Open Claude", "ఓపెన్ క్లాడ్")
        self.assertEqual(self.says(*heard, [("open_app", {"name": "claude"})], after=20), "")
        self.assertEqual(self.says(*heard, []), "")
        self.assertFalse(self.file.exists())

    def test_nothing_risky_is_learned(self):
        for command, steps in (("close chrome", [("close_app", {"name": "chrome"})]), ("shut down the computer", [("power", {"action": "shut_down"})]), ("delete", [("click_named", {"name": "Delete"})]), ("turn off wifi", [("switch_wireless", {"device": "wifi", "on": False})]),
                               ("press enter", [("press_keys", {"keys": "enter"})]), ("send", [("click_named", {"name": "Send mail"})])):
            self.assertEqual(self.says((command + " ya", ""), command, (command, ""), steps), "", command)
        self.assertFalse(self.file.exists())

    def test_no_takes_it_back(self):
        before = ("Clear all sheen", "క్లియర్ ఆల్ షీన్")
        self.says(before, "clear all", ("Clear all", "క్లియర్ ఆల్"), CLEAR)
        self.way.known(*before)
        self.assertFalse(self.way.was_wrong("scroll down"))
        self.way.known(*before)
        self.assertTrue(self.way.was_wrong("No."))
        self.assertEqual(self.way.known(*before), "")

    def test_a_broken_file_is_no_problem(self):
        self.file.write_text("{oops", encoding="utf-8")
        self.assertEqual(ownway.OwnWay(self.file).known("Clear all sheen", ""), "")


def click(name):
    return "work_step", {"kind": "click", "details": json.dumps({"name": name, "x": 5, "y": 5})}


class WorkedOutTests(Way):
    """What the big brain did for some words, so that he can do it himself the next time."""
    WORDS = ("go to my machine learning class and open the classwork", "")
    STEPS = [("open_website", {"url": "https://classroom.google.com"}), click("ML CSE-A"), click("Classwork")]

    def test_the_same_twice_is_done_without_it(self):
        self.assertEqual(self.way.worked_out(self.WORDS, self.STEPS, "chrome"), "")
        self.assertIsNone(self.way.job("chrome", *self.WORDS))
        self.assertIn("Classwork", self.way.worked_out(self.WORDS, self.STEPS, "chrome"))
        self.assertEqual(self.way.job("winword", *self.WORDS)["steps"], [["open_website", {"url": "https://classroom.google.com"}], ["tap", "ML CSE-A"], ["tap", "Classwork"]])  # It opens the page by itself, so it works from anywhere.
        self.assertEqual(ownway.OwnWay(self.file).job("chrome", *self.WORDS)["times"], 2)
        for other in ("go to my deep learning class and open the classwork", "go to my machine learning class and open the notes", "go to my machine learning class", ""):
            self.assertIsNone(self.way.job("chrome", other, ""), other)

    def test_only_where_it_was(self):
        for _ in range(2):
            self.way.worked_out(("show me the people in there please", ""), [click("People")], "chrome")  # "there" can be anything.
            self.way.worked_out(("show all my missing work", ""), [click("To-do"), click("Missing")], "chrome")
        self.assertIsNone(self.way.job("chrome", "show me the people in there please", ""))
        self.assertIsNone(self.way.job("winword", "show all my missing work", ""))
        self.assertTrue(self.way.job("chrome", "show all my missing work", ""))

    def test_what_changes_from_day_to_day_is_not_kept(self):
        for words in ("open the latest announcement", "open the third announcement", "which one is due tomorrow", "open unit 4 notes", "థర్డ్ అనౌన్స్మెంట్ మీద క్లిక్ చెయి"):
            for _ in range(3):
                self.assertEqual(self.way.worked_out((words, "") if words.isascii() else ("", words), [click("Something"), click("Else")], "chrome"), "", words)
        self.assertFalse(self.file.exists())

    def test_two_answers_for_the_same_words(self):
        for name in ("SVM", "PCA", "PCA"):
            self.way.worked_out(("open my open assignment", ""), [click("Classwork"), click(name)], "chrome")
        self.assertIsNone(self.way.job("chrome", "open my open assignment", ""))

    def test_nothing_serious(self):
        for steps in ([click("Compose"), click("Send")], [click("Delete")], [("run_powershell", {"command": "x"})], [click("Edit"), ("work_step", {"kind": "write", "details": '{"text": "hi"}'})], [("close_app", {"name": "chrome"})], []):
            for _ in range(3):
                self.assertEqual(self.way.worked_out(self.WORDS, steps, "chrome"), "")
        self.assertFalse(self.file.exists())

    def test_one_word_that_was_heard_as_another(self):
        heard = ("", "క్లాడి యాప్ ఓపెన్ చెయ్యి")
        for _ in range(2):
            self.way.worked_out(heard, [("open_app", {"name": "Claude"})], "chrome")
        self.assertEqual(self.way.known(*heard), "open claude")
        there = {"Clear all", "Expand"}
        self.assertEqual(self.way.worked_out(("Clear oil", "క్లియర్ ఆయిల్"), [click("Clear all")], "explorer", there), "Clear all")  # Surely the same sound, so once is enough.
        self.assertEqual(self.way.known("Clear oil", "క్లియర్ ఆయిల్"), "Clear all")

    def test_taken_back(self):
        for _ in range(2):
            self.way.worked_out(self.WORDS, self.STEPS, "chrome")
        self.way.take_back()  # The check found that it wasn't right.
        self.assertIsNone(self.way.job("chrome", *self.WORDS))
        self.way.worked_out(self.WORDS, self.STEPS, "chrome")
        job = self.way.job("chrome", *self.WORDS)
        self.assertTrue(job)
        self.assertTrue(self.way.was_wrong("no"))
        self.assertIsNone(self.way.job("chrome", *self.WORDS))


if __name__ == "__main__":
    unittest.main()
