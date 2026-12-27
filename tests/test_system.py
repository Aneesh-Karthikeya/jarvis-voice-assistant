"""Files, apps, administrator commands, who gets asked, and longer jobs. Nothing real is installed, closed or deleted."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from voicecontrol import actions, brain, extras, phrases, quick, screen, system, winapi


class User:
    def __init__(self, request="", approve=True, trusted=False):
        self.request, self.approve, self.trusted, self.asked = request, approve, trusted, []
        self.read_outside_text = self.in_routine = False
        self.announce = lambda message: None

    def confirm(self, description):
        self.asked.append(description)
        return self.approve


def do(action_name, user=None, /, **args):
    return actions.run_tool(action_name, args, user or User())


class FileTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        for name in winapi.KNOWN_FOLDERS:
            (self.home / name).mkdir()
        (self.home / "downloads" / "Lab report.docx").write_text("report")
        (self.home / "documents" / "College Work").mkdir()
        for patch in (mock.patch.object(winapi, "known_folder", lambda name: self.home / name), mock.patch.object(system, "APP_DIR", self.home / "app"),
                      mock.patch.object(actions, "APP_DIR", self.home / "app")):
            patch.start()
            self.addCleanup(patch.stop)

    def test_move_copy_and_rename(self):
        self.assertEqual(do("organize_file", action="copy", name="lab report", to="documents"), "OK: Copied Lab report.docx to documents")
        self.assertEqual(do("organize_file", action="move", name=str(self.home / "downloads" / "Lab report.docx"), to="college work folder"),
                         "OK: Moved Lab report.docx to College Work")
        moved = self.home / "documents" / "College Work" / "Lab report.docx"
        self.assertEqual(moved.read_text(), "report")
        self.assertEqual(do("organize_file", action="rename", name=str(moved), to="Final version"), "OK: Renamed it to Final version.docx")
        self.assertTrue(moved.with_name("Final version.docx").exists())

    def test_never_replaces_or_leaves_the_users_folders(self):
        (self.home / "documents" / "Lab report.docx").write_text("older")
        source = str(self.home / "downloads" / "Lab report.docx")
        self.assertIn("already something", do("organize_file", action="move", name=source, to="documents"))
        self.assertEqual((self.home / "documents" / "Lab report.docx").read_text(), "older")
        for args in ({"action": "move", "name": r"C:\Windows\win.ini", "to": "documents"}, {"action": "rename", "name": source, "to": "a/b"},
                     {"action": "move", "name": source, "to": "a folder that is not there"},
                     {"action": "move", "name": str(self.home / "documents" / "College Work"), "to": "college work"}):
            self.assertTrue(do("organize_file", **args).startswith("FAILED"), args)

    def test_finds_folders_by_name(self):
        self.assertEqual(system.find_folder("my downloads folder"), self.home / "downloads")
        self.assertEqual(system.find_folder("college work"), self.home / "documents" / "College Work")
        self.assertIsNone(system.find_folder("holiday"))


class AskingTests(unittest.TestCase):
    """Who gets asked, and when."""

    def run_with(self, name, args, user):
        ran = []
        with mock.patch.object(actions.TOOLS[name], "run", lambda ctx, **a: ran.append(a) or "done"), \
                mock.patch.object(Path, "exists", return_value=True):
            actions.run_tool(name, args, user)
        return bool(ran), bool(user.asked)

    def test_the_owners_own_voice_is_not_asked(self):
        for request, name, args in [("shut down the pc", "power", {"action": "shutdown"}), ("restart", "power", {"action": "restart"}),
                                    ("delete old notes", "delete_file", {"name": r"C:\x\old notes.txt"})]:
            self.assertEqual(self.run_with(name, args, User(request, trusted=True)), (True, False), request)
            self.assertEqual(self.run_with(name, args, User(request, approve=False)), (False, True), request)

    def test_the_owner_is_still_asked_when_it_was_not_their_words(self):
        doubtful = [("open my notes", "power", {"action": "shutdown"}), ("delete notes", "delete_file", {"name": r"C:\x\tax records.txt"})]
        for request, name, args in doubtful:
            self.assertEqual(self.run_with(name, args, User(request, approve=False, trusted=True)), (False, True), request)
        reading = User("shut down what this page says", approve=False, trusted=True)
        reading.read_outside_text = True
        self.assertEqual(self.run_with("power", {"action": "shutdown"}, reading), (False, True))

    def test_some_things_always_ask(self):
        for name, args in [("empty_recycle_bin", {}), ("run_powershell", {"command": "Get-Process | Stop-Process"}), ("run_as_admin", {"command": "Get-Date"}),
                           ("force_close", {"name": "Word"})]:
            user = User("empty the bin, run and force close it", approve=False, trusted=True)
            self.assertEqual(self.run_with(name, args, user), (False, True), name)

    def test_a_command_that_only_looks_something_up_runs_at_once_for_the_owner(self):
        look, change = {"command": "Get-Process | Sort-Object CPU"}, {"command": "Get-Process | Stop-Process"}
        self.assertEqual(self.run_with("run_powershell", look, User("which program is busy", approve=False, trusted=True)), (True, False))
        self.assertEqual(self.run_with("run_powershell", change, User("which program is busy", approve=False, trusted=True)), (False, True))
        self.assertEqual(self.run_with("run_powershell", look, User("which program is busy", approve=False)), (False, True))  # Typed, or a voice he doesn't know.
        reading = User("which program is busy", trusted=True)
        reading.read_outside_text = True
        self.assertEqual(self.run_with("run_powershell", look, reading), (False, False))  # After reading outside text, not at all.
        user = User("which program is busy", trusted=True)
        self.run_with("run_powershell", look, user)
        self.assertTrue(user.read_outside_text)  # What it prints may be written by others, such as names of windows.
        self.assertEqual(self.run_with("run_powershell", look, user), (False, False))

    def test_the_hidden_powershell_can_be_stopped_and_used_again_at_once(self):
        for _ in range(3):
            self.assertEqual(actions._helper.run("1 + 1"), "2")
            actions._helper.stop()

    def test_routines_of_the_owner_run_without_asking(self):
        user = User("good night", approve=False, trusted=True)
        user.in_routine = True
        self.assertEqual(self.run_with("power", {"action": "shutdown"}, user), (True, False))

    def test_money_always_asks_even_when_named(self):
        user = User("buy this", approve=False, trusted=True)
        with self.assertRaises(actions.Declined):
            actions._check_serious(user, "Buy now")
        self.assertEqual(user.asked, ["Click Buy now, which may cost money"])


class AppTests(unittest.TestCase):
    TABLE = ("   - \r   \\ \rName              Id                Version Source\n-------------------------------------------------\n"
             "VLC media player  VideoLAN.VLC      3.0.21  winget\nVLC Skins         Some.Skins        1.0     winget\n")

    def test_reads_the_app_list(self):
        self.assertEqual(system.read_winget(self.TABLE), [("VLC media player", "VideoLAN.VLC"), ("VLC Skins", "Some.Skins")])
        self.assertEqual(system.read_winget("No package found matching input criteria."), [])

    def test_installing_names_the_exact_app_and_always_asks(self):
        for approve in (False, True):
            user = User("install VLC media player", approve=approve, trusted=True)
            with mock.patch.object(system, "_winget", return_value=SimpleNamespace(stdout=self.TABLE)), mock.patch.object(system, "_in_background") as start:
                result = do("install_app", user, name="VLC media player")
            self.assertIn("VideoLAN.VLC", user.asked[0])
            self.assertEqual(start.called, approve)
            self.assertEqual(result.startswith("OK"), approve)

    def test_will_not_stop_windows_itself(self):
        with mock.patch.object(system, "find_window", return_value=winapi.Window(1, "File Explorer", 1, "explorer")):
            self.assertTrue(do("force_close", name="explorer").startswith("FAILED: Windows needs"))

    def test_phrases(self):
        for said, expected in {
            "install VLC media player": ("install_app", {"name": "VLC media player"}), "uninstall Zoom": ("uninstall_app", {"name": "Zoom"}),
            "force close Word": ("force_close", {"name": "Word"}),
            "move the lab report to my documents folder": ("organize_file", {"action": "move", "name": "lab report", "to": "documents"}),
            "rename lab report to final version": ("organize_file", {"action": "rename", "name": "lab report", "to": "final version"}),
        }.items():
            self.assertEqual(phrases.parse(phrases.clean(said)), expected, said)
        for said in ["copy that", "end the call", "move on to the next song"]:
            self.assertNotIn((phrases.parse(said) or [""])[0], ("organize_file", "force_close"), said)


class LongerJobTests(unittest.TestCase):
    def work(self, lines, request="write an email to Sam and send it", run=None, picture=SimpleNamespace(data=b"")):
        thinker, steps = brain.Brain.__new__(brain.Brain), []
        thinker._unfinished = None
        wrote = iter(lines)
        thinker._write = lambda messages, most: next(wrote, "wait")
        with mock.patch.object(brain.time, "sleep"):
            reply = thinker.work(request, run or (lambda name, args: steps.append(args["kind"]) or "OK: done"), lambda: False, lambda: picture)
        return reply, steps, thinker

    def test_does_the_steps_in_order(self):
        reply, steps, _ = self.work(["click Compose @ 70 110", "type Hello Sam", "press enter", "done Sent it."])
        self.assertEqual((reply, steps), ("Sent it.", ["click", "type", "press"]))

    def test_stops_when_stuck_unclear_or_declined(self):
        self.assertIn("stuck", self.work(["click X @ 5 5"] * 30)[0])
        self.assertIn("not sure how", self.work(["dance"] * 30)[0])
        self.assertIn("too long", self.work([f"click X{i} @ 5 5" for i in range(40)])[0])
        self.assertEqual(self.work(["click Send @ 5 5"], run=lambda *a: actions.CANCELLED)[0], "Okay, I left it alone")
        self.assertIn("can't see", self.work(["click X @ 5 5"], picture=None)[0])

    def test_fills_several_boxes_from_one_look(self):
        reply, steps, _ = self.work(["fill To @ 5 5 = Sam\nfill Text @ 5 9 = Hello\nclick Send @ 9 9", "click Send @ 9 9", "done Sent"])
        self.assertEqual((reply, steps), ("Sent", ["fill", "fill", "click"]))  # Send waits for a new look.

    def test_does_not_repeat_what_already_worked(self):
        looks = iter(range(99))
        with mock.patch.object(brain, "_outline", side_effect=lambda data: next(looks)), mock.patch.object(brain, "_differs", return_value=True):
            for answer, clicks in (("Yes", 1), ("no", 2)):
                reply, steps, _ = self.work(["click Add to cart @ 5 5", "click Add to cart @ 5 5", answer, "done"], request="add it to my cart")
                self.assertEqual((reply, len(steps)), ("Done", clicks), answer)

    def test_asks_before_sending_the_same_thing_again(self):
        looks, seen = iter(range(99)), []
        with mock.patch.object(brain, "_outline", side_effect=lambda data: next(looks)), mock.patch.object(brain, "_differs", return_value=True):
            self.work(["click Send @ 5 5", "no", "click Back @ 1 1", "click Send @ 5 5", "no", "done"], run=lambda name, args: seen.append(json.loads(args["details"])) or "OK: done")
        self.assertEqual([step.get("again", False) for step in seen], [False, False, True])
        for request, asks in (("reply to Maya", True), ("write to both of them", False)):
            user = User(request, approve=False)
            user.seen = SimpleNamespace(position=lambda x, y: (x, y))
            with mock.patch.object(actions, "exact_place", return_value=(5, 5)), mock.patch.object(screen, "click"):
                try:
                    actions.work_step(user, "click", json.dumps({"name": "Send", "x": 5, "y": 5, "again": True}))
                except actions.Declined:
                    pass
            self.assertEqual("Click Send a second time" in user.asked, asks, request)

    def step(self, kind, details, request, approve=True, go=True, windows=(1, 1)):
        """What happens for one step: (result, what was asked, what was shown first, how often something was clicked or pressed)."""
        user, shown, hwnds = User(request, approve), [], iter(windows)
        user.seen, user.review = SimpleNamespace(position=lambda x, y: (x, y)), lambda name, place=None: shown.append(name) or go
        user.wrote = "I will be there at five"
        with mock.patch.object(actions, "exact_place", return_value=(5, 5)), mock.patch.object(screen, "click") as click, mock.patch.object(actions, "press_keys", return_value="Pressed") as press, \
                mock.patch.object(winapi, "current_window", lambda: SimpleNamespace(hwnd=next(hwnds, 1))):
            result = actions.run_tool("work_step", {"kind": kind, "details": json.dumps(details)}, user)
        return result.partition(":")[0], user.asked, shown, click.call_count + press.call_count

    def test_shows_what_he_sends_for_a_moment(self):
        send = {"name": "Send", "x": 5, "y": 5}
        self.assertEqual(self.step("click", send, "reply to Maya that 11 is fine"), ("OK", [], ["Send"], 1))
        self.assertEqual(self.step("click", send, "reply to Maya that 11 is fine", go=False), ("CANCELLED", [], ["Send"], 0))
        self.assertEqual(self.step("click", send, "reply to Maya that 11 is fine", windows=(1, 2)), ("FAILED", [], ["Send"], 0))  # Something else came to the front.
        self.assertEqual(self.step("click", send, "change my name to Sam"), ("OK", ["Click Send"], [], 1))  # He asked, so that is enough.
        self.assertEqual(self.step("click", {**send, "name": "Next"}, "reply to Maya that 11 is fine")[2:], ([], 1))
        self.assertEqual(self.step("press", {"keys": "enter"}, "tell Sam that I will be there at five")[2:], (["Send"], 1))
        self.assertEqual(self.step("press", {"keys": "enter"}, "search for trains")[2:], ([], 1))

    def test_a_place_after_the_text_is_not_typed(self):
        self.assertEqual(quick.read_step("fill Message box = I got it @ 512 470"), ("fill", {"name": "Message box", "x": 512, "y": 470, "text": "I got it"}))
        self.assertEqual(quick.read_step("fill Message box @ 500 400 = I got it @ 512 470"), ("fill", {"name": "Message box", "x": 500, "y": 400, "text": "I got it"}))
        self.assertEqual(quick.read_step("fill To @ 5 5 = maya@example.com")[1]["text"], "maya@example.com")

    def test_can_ask_and_carry_on(self):
        reply, _, thinker = self.work(["ask Which Sam do you mean"])
        self.assertEqual(reply, "Which Sam do you mean?")
        self.assertEqual(thinker._unfinished[1], "Which Sam do you mean")

    def test_only_small_known_steps_exist(self):
        self.assertEqual(quick.read_step("click Send @ 741 863"), ("click", {"name": "Send", "x": 741, "y": 863}))
        self.assertEqual(quick.read_step("2. press Enter"), ("press", {"keys": "enter"}))
        self.assertEqual(quick.read_step('type "see you at 5"'), ("type", {"text": "see you at 5"}))
        self.assertEqual(quick.read_step("fill To box @ 430 180 = sam@example.com"), ("fill", {"name": "To box", "x": 430, "y": 180, "text": "sam@example.com"}))
        for line in ["deletefile taxes", "shutdown", "press win+r", "press alt+f4", "run cmd", "click Send @ here", "click", "powershell x", "fill To @ 5 5 =", ""]:
            self.assertEqual(quick.read_step(line)[0], "unclear", line)

    def test_looks_again_when_the_place_is_missing(self):
        self.assertEqual(quick.read_step("fill To = x"), ("fill", {"name": "To", "x": None, "y": None, "text": "x"}))
        with mock.patch.object(brain.Brain, "locate", return_value=(12, 34)) as locate:
            seen = []
            self.work(["click French", "done"], run=lambda name, args: seen.append(args["details"]) or "OK: done")
            locate.assert_called_once()
        self.assertIn('"x": 12, "y": 34', seen[0])

    def test_a_page_cannot_make_it_delete_things(self):
        details = '{"name": "Delete account", "x": 5, "y": 5}'
        user = User("open the newsletter and answer Maya", approve=True)
        user.seen = SimpleNamespace(position=lambda x, y: (x, y))
        with mock.patch("voicecontrol.screen.click") as click, mock.patch("voicecontrol.controls.button_near", return_value=None):
            self.assertIn("didn't ask to delete", do("work_step", user, kind="click", details=details))
            click.assert_not_called()
            user.request = "delete my account here"
            self.assertTrue(do("work_step", user, kind="click", details=details).startswith("OK"))

    def test_a_page_cannot_open_strange_things(self):
        user = User("do what I asked")
        user.read_outside_text = True
        with mock.patch.object(actions, "find_app", return_value=None), mock.patch.object(actions, "_open_browser", return_value=""), mock.patch.object(actions.webbrowser, "open") as browser:
            for place in ["evil.example", "http://evil.example/x", "cmd"]:
                self.assertTrue(do("work_step", user, kind="open", details='{"text": "%s"}' % place).startswith("FAILED"), place)
            browser.assert_not_called()

    def test_replying_means_sending_but_writing_does_not(self):
        for request, asks in [("reply that I am coming", False), ("tell Sam I am late", False), ("write an email to Sam", True)]:
            user = User(request)
            actions._check_serious(user, "Send button")
            self.assertEqual(bool(user.asked), asks, request)

    def test_enter_asks_unless_the_request_is_about_sending_or_finding(self):
        for request, asks in [("tick the second box", True), ("send Sam a message", False), ("search for shoes", False)]:
            user = User(request, approve=True)
            user.read_outside_text = True
            with mock.patch.object(actions, "_focus_target"), mock.patch.object(actions, "_press"):
                do("work_step", user, kind="press", details='{"keys": "enter"}')
            self.assertEqual(bool(user.asked), asks, request)


class WatcherTests(unittest.TestCase):
    def ends(self, how, after=100.0):
        """Watch a real little program that ends like this. Returns whether Jarvis would be started again."""
        import subprocess
        from voicecontrol import startup
        program = subprocess.Popen([sys.executable, "-c", f"import os, sys, time, ctypes; time.sleep(0.4); {how}"], stderr=subprocess.DEVNULL)
        children, started, clock = __import__("psutil").Process(program.pid).children(), [], iter([0.0, after])
        with mock.patch.object(startup.time, "monotonic", lambda: next(clock)):
            startup.watch((children or [program])[0].pid, lambda: started.append(1))
        program.wait()
        return bool(started)

    def test_starts_again_only_after_a_breakdown(self):
        broken = "ctypes.windll.kernel32.TerminateProcess(ctypes.c_void_p(-1), ctypes.c_uint(0xC0000409))"
        self.assertTrue(self.ends(broken))
        self.assertFalse(self.ends(broken, after=20.0))  # Right after starting, it would only happen again.
        self.assertFalse(self.ends("os._exit(0)"))
        self.assertFalse(self.ends("os._exit(1)"))
        self.assertTrue(self.ends("os._exit(77)", after=20.0))  # He asked for it, because the graphics card had forgotten everything.
        self.assertFalse(self.ends("ctypes.windll.kernel32.TerminateProcess(ctypes.c_void_p(-1), ctypes.c_uint(0xFFFFFFFF))"))


if __name__ == "__main__":
    unittest.main()
