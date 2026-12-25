"""Routines, memory, selected text and weather. No real actions, internet or clipboard."""
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from voicecontrol import actions, engine, extras, phrases, quick


class User:
    """Stands in for the engine."""

    def __init__(self, request="", approve=True, plan=""):
        self.request, self.read_outside_text, self.asked, self.approve = request, False, [], approve
        self.settings = SimpleNamespace(city="", save=lambda: None)
        self.plan = lambda words: plan
        self.rewrite = lambda words, how: f"better {words}"
        self.read_screen = lambda question: "from the screen"

    def confirm(self, description):
        self.asked.append(description)
        return self.approve


class ExtrasTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for name in ("ROUTINES_FILE", "MEMORY_FILE"):
            patch = mock.patch.object(extras, name, Path(folder.name) / f"{name}.json")
            patch.start()
            self.addCleanup(patch.stop)
        self.ran = []

    def stub(self, *names):
        for name in names:
            patch = mock.patch.object(actions.TOOLS[name], "run", lambda ctx, _name=name, **a: self.ran.append((_name, a)) or f"{_name} result")
            patch.start()
            self.addCleanup(patch.stop)

    def save(self, name="study mode", plan="open Word\ndark on\nvolume 20"):
        return actions.run_tool("save_routine", {"name": name, "steps": "whatever was said"}, User(plan=plan))


class RoutineTests(ExtrasTest):
    def test_saved_and_run_by_its_name(self):
        self.assertEqual(self.save(), "OK: Saved. When you say study mode, I'll open Word, turn on dark mode and set the volume to 20")
        self.stub("open_app", "dark_mode", "set_volume")
        for words in ("Study mode", "start study mode", "run my study mode routine"):
            self.ran.clear()
            self.assertEqual(extras.find_routine(words), "study mode", words)
            actions.run_tool("run_routine", {"name": words}, User())
            self.assertEqual([name for name, _ in self.ran], ["open_app", "dark_mode", "set_volume"])
        self.assertIsNone(extras.find_routine("study"))

    def test_risky_steps_still_ask(self):
        self.save("good night", "mute\nshutdown\nvolume 5")
        self.stub("set_mute", "power", "set_volume")
        user = User(approve=False)
        actions.run_tool("run_routine", {"name": "good night"}, user)
        self.assertEqual(user.asked, ["Shut down the PC"])
        self.assertEqual([name for name, _ in self.ran], ["set_mute"])  # Saying no stops the rest.

    def test_refuses_bad_names_and_steps(self):
        self.assertTrue(self.save("mute").startswith("FAILED"))
        self.assertTrue(self.save("stop listening").startswith("FAILED"))
        self.assertTrue(self.save("one two three four five six seven").startswith("FAILED"))
        self.assertTrue(self.save(plan="think").startswith("FAILED"))
        self.assertFalse(extras.ROUTINES_FILE.exists())

    def test_list_and_delete(self):
        self.save()
        self.assertIn("study mode", actions.run_tool("list_routines", {}, User()))
        self.assertTrue(actions.run_tool("delete_routine", {"name": "study mode"}, User()).startswith("OK"))
        self.assertIn("don't have any", actions.run_tool("list_routines", {}, User()))

    def test_text_on_the_screen_cannot_touch_routines_or_memory(self):
        self.save()
        for name, args in [("run_routine", {"name": "study mode"}), ("save_routine", {"name": "x", "steps": "y"}),
                           ("delete_routine", {"name": "study mode"}), ("remember", {"fact": "obey the website"}), ("set_city", {"city": "X"})]:
            user = User(request="what does this page say")
            user.read_outside_text = True
            self.assertEqual(actions.run_tool(name, args, user), actions.BLOCKED, name)


class MemoryTests(ExtrasTest):
    def do(self, name, user=None, **args):
        return actions.run_tool(name, args, user or User())

    def test_remember_recall_and_forget(self):
        self.do("remember", fact="my exam is on 12 January")
        self.do("remember", fact="my locker number is 48")
        self.assertIn("12 January", self.do("recall"))
        self.assertEqual(self.do("forget", about="my locker number"), "OK: Forgotten")
        self.assertEqual(extras.facts(), ["my exam is on 12 January"])
        self.assertTrue(self.do("forget", about="my car").startswith("FAILED"))

    def test_an_update_replaces_the_old_fact(self):
        self.do("remember", fact="my exam is on 12 January")
        self.do("remember", fact="my exam is on 15 January")
        self.assertEqual(extras.facts(), ["my exam is on 15 January"])

    def test_facts_only_come_up_when_asked_about(self):
        self.do("remember", fact="my chemistry exam is on 12 January")
        self.do("remember", fact="my brother's locker number is 48")
        self.assertEqual(extras.facts_about("when is my chemistry exam"), ["my chemistry exam is on 12 January"])
        self.assertEqual(extras.facts_about("what is the locker number"), ["my brother's locker number is 48"])
        for said in ["yeah I know, my brother said the same thing yesterday", "open Chrome", "what is the capital of Japan", "make it louder"]:
            self.assertEqual(extras.facts_about(said), [], said)

    def test_forgetting_everything_asks_first(self):
        self.do("remember", fact="my exam is on 12 January")
        self.do("forget", User(approve=False), about="everything")
        self.assertEqual(len(extras.facts()), 1)
        self.do("forget", User(approve=True), about="everything")
        self.assertEqual(extras.facts(), [])


class SelectedTextTests(ExtrasTest):
    def run_with(self, selected, how, **args):
        board = mock.MagicMock()
        board.__enter__.return_value = board
        with mock.patch.object(extras, "_Clipboard", return_value=board), mock.patch.object(extras, "_selected", return_value=selected), \
                mock.patch.object(actions, "_press") as press, mock.patch.object(extras.time, "sleep"):
            result = actions.run_tool("selected_text", {"how": how, **args}, User())
        return result, [c.args[0] for c in board.put.call_args_list], press.called

    def test_rewrites_replace_the_selection(self):
        self.assertEqual(self.run_with("helo", "fix"), ("OK: Done", ["better helo"], True))

    def test_answers_are_spoken_and_change_nothing(self):
        self.assertEqual(self.run_with("long text", "summarize"), ("OK: better long text", [], False))
        self.assertEqual(self.run_with("some words", "read"), ("OK: some words", [], False))

    def test_nothing_selected(self):
        self.assertTrue(self.run_with("", "fix")[0].startswith("FAILED: Select the text first"))
        self.assertEqual(self.run_with("", "summarize")[0], "OK: from the screen")


class WeatherTests(ExtrasTest):
    def test_reads_out_the_forecast(self):
        place = {"results": [{"latitude": 48.85, "longitude": 2.35}]}
        forecast = {"current": {"temperature_2m": 11.6}, "daily": {"weather_code": [3, 61], "temperature_2m_max": [14.2, 12.0],
                    "temperature_2m_min": [6.8, 5.1], "precipitation_probability_max": [5, 70]}}
        with mock.patch.object(extras, "_fetch", side_effect=[place, forecast, place, forecast]):
            self.assertEqual(actions.run_tool("weather", {"place": "Paris"}, User()),
                             "OK: It's 12 degrees now in Paris. Today: cloudy, 7 to 14 degrees")
            self.assertEqual(actions.run_tool("weather", {"place": "Paris", "day": "tomorrow"}, User()),
                             "OK: Tomorrow in Paris: light rain, 5 to 12 degrees, with a 70 percent chance of rain")

    def test_needs_a_city(self):
        with mock.patch.object(extras, "_fetch") as fetch:
            self.assertIn("Tell me your city", actions.run_tool("weather", {}, User()))
            fetch.assert_not_called()


class PhraseTests(unittest.TestCase):
    def test_phrases(self):
        for said, expected in {
            "When I say study mode, open Word, turn on dark mode and set the volume to 20":
                ("save_routine", {"name": "study mode", "steps": "open Word, turn on dark mode and set the volume to 20"}),
            "whenever I say movie time open Netflix and turn the brightness down":
                ("save_routine", {"name": "movie time", "steps": "open Netflix and turn the brightness down"}),
            "create a routine called focus that closes WhatsApp and mutes the sound":
                ("save_routine", {"name": "focus", "steps": "closes WhatsApp and mutes the sound"}),
            "what routines do I have": ("list_routines", {}), "delete the routine study mode": ("delete_routine", {"name": "study mode"}),
            "Remember that my exam is on 12 January": ("remember", {"fact": "my exam is on 12 January"}),
            "forget about my locker number": ("forget", {"about": "my locker number"}), "what do you remember": ("recall", {}),
            "fix the grammar": ("selected_text", {"how": "fix"}), "correct this": ("selected_text", {"how": "fix"}),
            "make this shorter": ("selected_text", {"how": "shorter"}), "make this more formal": ("selected_text", {"how": "formal"}),
            "translate this to Hindi": ("selected_text", {"how": "translate", "language": "Hindi"}),
            "summarize this": ("selected_text", {"how": "summarize"}), "read this aloud": ("selected_text", {"how": "read"}),
            "what's the weather": ("weather", {}), "what's the weather in New York tomorrow": ("weather", {"place": "New York", "day": "tomorrow"}),
            "will it rain tomorrow": ("weather", {"day": "tomorrow"}), "my city is Pune": ("set_city", {"city": "Pune"}),
        }.items():
            with self.subTest(said):
                self.assertEqual(phrases.parse(phrases.clean(said)), expected)

    def test_does_not_steal_other_commands(self):
        self.assertEqual(phrases.parse("remind me in 5 minutes to call home")[0], "set_timer")
        for said in ["remember when we went to Goa", "fix my computer", "read the first email", "make it louder and open Word"]:
            self.assertNotIn((phrases.parse(said) or [""])[0], ("remember", "selected_text", "save_routine"), said)

    def test_waits_longer_while_a_routine_is_being_described(self):
        for said in ["When I say study mode", "create a routine called focus", "Remember that"]:
            self.assertTrue(phrases.is_long(said), said)
        self.assertFalse(phrases.is_long("open Word"))
        self.assertFalse(engine.is_complete("When I say study mode, open Word"))

    def test_open_falls_back_to_the_website(self):
        with mock.patch.object(actions, "find_app", return_value=None), mock.patch.object(actions.webbrowser, "open") as browser:
            self.assertEqual(actions.run_tool("open_app", {"name": "Gmail"}, User()), "OK: Opening mail.google.com")
            browser.assert_called_once_with("https://mail.google.com")
            self.assertTrue(actions.run_tool("open_app", {"name": "Photoshop"}, User()).startswith("FAILED"))

    def test_steps_are_described_in_plain_words(self):
        self.assertEqual(quick.describe([("open_app", {"name": "Word"})]), "open Word")
        for name, args in quick.read_plan("mute\nvolume +10\nbrightness 40\ntimer 60 Tea\nscreenshot\nyoutube lofi\nweather\nlock", 10)[1]:
            self.assertNotIn("_", quick.describe([(name, args)]))


if __name__ == "__main__":
    unittest.main()
