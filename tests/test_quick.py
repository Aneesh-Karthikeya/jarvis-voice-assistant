"""The AI's short command language."""
import sys
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from voicecontrol import actions, claude, everyday, extras, hands, quick, system  # noqa: F401  (most of these add actions)


class PlanTests(unittest.TestCase):
    def test_what_was_asked_to_a_person_is_not_searched(self):
        search = [("web_search", {"query": "x"})]
        for request, told in (("What did the professor say about the exam?", True), ("what did you read about yajamak (translated from Telugu: ఏం చదివావు)", True), ("search what did the professor say", False),
                              ("who is the prime minister of Japan", False), ("how do I solve a quadratic equation", False)):
            self.assertEqual(quick.asks_a_person(request, search), told, request)
        self.assertFalse(quick.asks_a_person("did you mute it", [("set_mute", {"muted": True})]))

    def test_every_command_becomes_a_valid_action(self):
        for line in ["open Chrome", "close Notepad", "close", "switch Word", "minimize", "maximize Chrome", "desktop", "site x.com",
                     "google cats and dogs", "youtube lofi", "maps Delhi", "volume 40", "volume +10", "volume -10", "mute", "unmute",
                     "brightness 70%", "brightness -20", "dark on", "bluetooth off", "wifi on", "media pause", "media next", "type hello there",
                     "press ctrl+c", "scroll down", "screenshot", "folder downloads", "newfolder Projects in desktop", "newfolder Trip photos",
                     "findfile resume", "openfile notes", "deletefile old notes", "emptybin", "note buy milk", "timer 600 Check the oven",
                     "timer 60", "settings bluetooth", "settings", "info battery", "windows", "lock", "sleep", "shutdown", "restart", "signout"]:
            with self.subTest(line):
                kind, steps = quick.read_plan(line)
                self.assertEqual(kind, "steps")
                name, args = steps[0]
                actions.TOOLS[name].clean(args)  # Raises if the action wouldn't accept this.

    def test_details(self):
        self.assertEqual(quick.read_plan("open Spotify\nvolume +10"), ("steps", [("open_app", {"name": "Spotify"}), ("set_volume", {"change": 10})]))
        self.assertEqual(quick.read_plan("volume 40")[1], [("set_volume", {"level": 40})])
        self.assertEqual(quick.read_plan("timer 600 Check the oven")[1], [("set_timer", {"seconds": 600, "message": "Check the oven"})])
        self.assertEqual(quick.read_plan("newfolder My Projects in desktop")[1], [("create_folder", {"name": "My Projects", "location": "desktop"})])
        self.assertEqual(quick.read_plan("say Tokyo is the capital."), ("say", "Tokyo is the capital."))

    def test_anything_unclear_goes_to_the_full_ai(self):
        for text in ["", "dance", "volume loud", "bluetooth maybe", "say", "open", "open Chrome\nfly away", "media explode", "timer soon", "think"]:
            self.assertEqual(quick.read_plan(text), ("think", None), text)
        self.assertEqual(quick.read_plan("look"), ("look", None))
        self.assertEqual(quick.read_plan("Ignore."), ("ignore", None))

    def test_never_runs_more_than_six_steps(self):
        self.assertEqual(len(quick.read_plan("mute\n" * 50)[1]), 6)


class GlanceTests(unittest.TestCase):
    def test_reads_what_the_eyes_saw(self):
        self.assertEqual(quick.read_glance("click Reply button @ 741 863"), {"do": "click", "x": 741, "y": 863, "target": "Reply button"})
        self.assertEqual(quick.read_glance("say It is on 12 January."), {"do": "say", "reply": "It is on 12 January."})
        self.assertEqual(quick.read_glance("ignore"), {"do": "ignore"})
        for text in ["", "more", "click here", "click X @ 2000 5", "click @ 5 5", "click Reply @ here", "shutdown", "deletefile taxes", "run_powershell x"]:
            self.assertEqual(quick.read_glance(text), {"do": "more"}, text)


class PushTests(unittest.TestCase):
    """Giving up without trying, or promising something and then not doing it, gets one push. What was really done is not done twice."""

    def test_notices_giving_up_and_empty_promises(self):
        for said in ("I can't control your computer services directly.", "I\u2019m not able to do that", "I cannot access that", "I don't have access to that information", "I need to ask for your permission first"):
            self.assertTrue(quick.gives_up(said), said)
        for said in ("The spooler is stopped", "You can't divide by zero", "Leonardo da Vinci painted it"):
            self.assertFalse(quick.gives_up(said), said)
        self.assertTrue(quick.still_to_do("I've found the files. I'll make them read-only now."))
        for said in ("I've opened Chrome", "Done", "I'll let you know", "I'll leave it alone", "I'll be right here"):
            self.assertFalse(quick.still_to_do(said), said)

    def test_the_question_about_one_program(self):
        total = [("system_info", {"what": "memory"})]
        self.assertEqual(quick.right_fact("which program uses the most memory", total), [("system_info", {"what": "busiest"})])
        self.assertEqual(quick.right_fact("how much memory do I have", total), total)

    def ask(self, *answers, request="stop the print service"):
        """The full AI gives these answers, each a text or the name of an action. Returns what was done and what he says."""
        from types import SimpleNamespace

        from voicecontrol import brain
        thinks = brain.Brain.__new__(brain.Brain)
        thinks.history, thinks._plans, thinks._unfinished, left, did = [], [], None, list(answers), []

        def chat(messages, tools, **_):
            answer = left.pop(0)
            calls = [SimpleNamespace(function=SimpleNamespace(name=answer, arguments={"command": "x"}))] if answer in actions.TOOLS else []
            return SimpleNamespace(content="" if calls else answer, tool_calls=calls, model_dump=lambda **_: {"role": "assistant", "content": answer})
        with mock.patch.object(thinks, "_chat", chat), mock.patch.object(thinks, "_first_thought", lambda *_: {"do": "think", "wrote": "think"}), mock.patch.object(thinks, "_ahead", None, create=True):
            said = thinks.ask(request, lambda name, args: did.append(name) or "OK: done", lambda: False, lambda: None, lambda _: None)
        self.assertEqual(left, [])
        return did, said

    def test_one_push_and_no_more(self):
        self.assertEqual(self.ask("I can't do that", "run_powershell", "It is stopped"), (["run_powershell"], "It is stopped"))
        self.assertEqual(self.ask("I can't do that", "I can't do that"), ([], "I can't do that"))
        self.assertEqual(self.ask("run_powershell", "It is stopped"), (["run_powershell"], "It is stopped"))
        self.assertEqual(self.ask("find_files", "I'll change them now", "run_powershell", "Changed"), (["find_files", "run_powershell"], "Changed"))
        self.assertEqual(self.ask("I can't do that", "IGNORE"), ([], None))
        self.assertEqual(self.ask("I can't see that", request="did you finish the assignment"), ([], None))  # Not said to him.
        self.assertEqual(self.ask("I can't see that", request="who took the last cake"), ([], "I can't see that"))


class ReplyTests(unittest.TestCase):
    def test_only_says_what_the_user_cannot_see(self):
        self.assertEqual(actions.short_reply("set_volume", "OK: Volume is at 40 percent"), "")
        self.assertEqual(actions.short_reply("system_info", "OK: It's 5:00 PM"), "It's 5:00 PM")
        self.assertEqual(actions.short_reply("open_app", "FAILED: I couldn't find an app called X"), "I couldn't find an app called X")
        self.assertEqual(actions.short_reply("power", actions.CANCELLED), "Okay, I left it alone")
        self.assertLessEqual(actions.TELLS, set(actions.TOOLS))


class OverheardTests(unittest.TestCase):
    def test_keeps_only_what_it_was_asked_to_keep(self):
        note = [("take_note", {"note": "class at 9"})]
        self.assertTrue(quick.only_said("I have a class at 9 tomorrow", note))
        self.assertFalse(quick.only_said("Make a note that I have a class at 9 tomorrow", note))
        self.assertFalse(quick.only_said("Remember that my locker is 12", [("remember", {"fact": "locker 12"})]))
        self.assertFalse(quick.only_said("mute", [("set_mute", {"muted": True})]))
        alarm, search = [("set_alarm", {"time": "9 am"})], [("web_search", {"query": "canteen"})]
        for text in ("I have a class at nine tomorrow", "we meet at five then", "the exam starts at ten"):
            self.assertTrue(quick.only_said(text, alarm), text)
        for text in ("get me up at quarter to seven", "I need to be up by six", "ping me at four", "don't let me forget the call at five"):
            self.assertFalse(quick.only_said(text, alarm), text)
        for text in ("Let's go to the canteen (translated from Telugu: క్యాంటీన్ కి వెళ్దాం పద)", "The cone ran out of charge", "my brother likes cricket"):
            self.assertTrue(quick.only_said(text, search), text)
        for text in ("where can I eat biryani", "play something relaxing", "who won the match yesterday", "cheap flights to Delhi", "look up the bus times"):
            self.assertFalse(quick.only_said(text, search), text)

    def test_sound_and_light_only_change_for_words_about_them(self):
        louder, dark = [("set_volume", {"change": 10})], [("dark_mode", {"on": True})]
        for text in ("Fast me the charger when you are done", "Pass me the charger when you are done", "She closed the door and left"):
            self.assertTrue(quick.only_said(text, louder), text)
        for text in ("It's way too loud", "I can't hear anything", "a bit more", "crank it", "make it 40", "Volume 15"):
            self.assertFalse(quick.only_said(text, louder), text)
        self.assertFalse(quick.only_said("My eyes hurt", dark))

    def test_knows_a_claim(self):
        for said in ("I've made all PDF files in your Downloads folder read-only.", "The files have been moved", "Done", "Your PDFs are now read-only"):
            self.assertTrue(quick.claims_done(said), said)
        for said in ("I found 3 files", "I've found 3 files", "I left it alone", "Your processor is an Intel Core Ultra 7", "I couldn't do that"):
            self.assertFalse(quick.claims_done(said), said)

    def test_never_only_promises(self):
        for answer in ("I'll let you know when it's nine tonight.", "Okay, I'll remind you.", "Sure! I've set an alarm for 7.", "I have turned it off."):
            self.assertTrue(quick.only_promises(answer), answer)
        for answer in ("I'll be here.", "Leonardo da Vinci painted it.", "I have no idea.", "It's nine."):
            self.assertFalse(quick.only_promises(answer), answer)

    def test_a_blank_is_not_a_name(self):
        self.assertEqual(quick.read_plan("joinwifi NAME"), ("think", None))
        self.assertEqual(quick.read_plan("wallpaper PICTURE")[0], "think")
        self.assertEqual(quick.read_plan("open Name That Tune"), ("steps", [("open_app", {"name": "Name That Tune"})]))

    def test_never_repeats_what_others_say(self):
        self.assertTrue(quick.only_repeats("today we will learn about binary search trees", "Today we will learn about binary search trees."))
        self.assertTrue(quick.only_repeats("i ate rice (translated from Telugu: నేను అన్నం తిన్నాను)", "I ate rice."))
        for request, answer in (("good evening", "Good evening."), ("how do you say good morning in French", "Good morning in French is bonjour."), ("who wrote Harry Potter", "J. K. Rowling wrote Harry Potter."),
                                ("what is a binary tree", "A binary tree is a structure where every node has up to two children.")):
            self.assertFalse(quick.only_repeats(request, answer), request)


if __name__ == "__main__":
    unittest.main()
