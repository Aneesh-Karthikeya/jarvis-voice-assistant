"""Safety rules. These tests never touch the real PC: every action is replaced by a recorder."""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from voicecontrol import actions, engine, extras, hands, system, winapi  # noqa: F401  (engine brings in every action)


class FakeUser:
    """Stands in for the engine: gives a fixed answer and records what was asked."""

    def __init__(self, approve, request="", sees=None):
        self.approve, self.asked, self.request = approve, [], request
        self.read_outside_text = False
        self.locate = lambda what: sees
        self.read_screen = lambda question: "some text"

    def confirm(self, description):
        self.asked.append(description)
        return self.approve

    def announce(self, message):
        pass


class SafetyTests(unittest.TestCase):
    def run_with(self, name, args, approve):
        """Run an action with its real work stubbed out. Returns (result, user, was it run)."""
        user, ran = FakeUser(approve), []
        with mock.patch.object(actions.TOOLS[name], "run", lambda ctx, **a: ran.append(a) or "done"):
            return actions.run_tool(name, args, user), user, bool(ran)

    def test_risky_actions_need_a_yes(self):
        for name, args in [("power", {"action": "shutdown"}), ("power", {"action": "restart"}),
                           ("power", {"action": "sign_out"}), ("run_powershell", {"command": "Get-Date"}),
                           ("empty_recycle_bin", {})]:
            with self.subTest(name=name, args=args):
                result, user, ran = self.run_with(name, args, approve=False)
                self.assertTrue(result.startswith("CANCELLED"))
                self.assertEqual(len(user.asked), 1)
                self.assertFalse(ran)
                result, _, ran = self.run_with(name, args, approve=True)
                self.assertEqual(result, "OK: done")
                self.assertTrue(ran)

    def test_powershell_shows_the_exact_command(self):
        _, user, _ = self.run_with("run_powershell", {"command": "Get-Process"}, approve=False)
        self.assertIn("Get-Process", user.asked[0])

    def test_everyday_actions_do_not_ask(self):
        for name, args in [("set_volume", {"level": 30}), ("press_keys", {"keys": "Ctrl + C"}),
                           ("press_keys", {"keys": "enter"}), ("press_keys", {"keys": "alt+f4"}),
                           ("power", {"action": "lock"}), ("power", {"action": "sleep"}),
                           ("switch_wireless", {"device": "Bluetooth", "on": "false"}),
                           ("open_file", {"name": sys.executable}), ("open_app", {"name": "Chrome"})]:
            with self.subTest(name=name):
                result, user, ran = self.run_with(name, args, approve=False)
                self.assertEqual((result, user.asked, ran), ("OK: done", [], True))

    def test_deletes_ask_with_the_full_path(self):
        document = str(Path(__file__).with_name("sample.txt"))
        with mock.patch.object(Path, "exists", return_value=True):
            _, user, ran = self.run_with("delete_file", {"name": document}, approve=False)
        self.assertIn(document, user.asked[0])
        self.assertFalse(ran)

    def test_delete_refuses_system_files_and_the_app_itself(self):
        app_file = actions.APP_DIR / "main.py"
        for path in [r"C:\Windows\win.ini", str(app_file), str(app_file.with_name("tests") / Path(__file__).name)]:
            with self.subTest(path), mock.patch.dict(sys.modules, {"send2trash": mock.MagicMock()}):
                result = actions.run_tool("delete_file", {"name": path}, FakeUser(True))
                self.assertTrue(result.startswith("FAILED"), result)
                sys.modules["send2trash"].send2trash.assert_not_called()

    def test_search_ignores_the_apps_own_files(self):
        found = actions.search_files("test_actions", limit=50)
        self.assertFalse([path for path in found if actions.APP_DIR in path.parents])

    def test_only_web_addresses_open(self):
        with mock.patch.object(actions, "_open_browser", return_value=""), mock.patch.object(actions.webbrowser, "open") as browser:
            for url in ["file:///C:/Windows", "javascript:alert(1)", "ms-settings:", "not a site"]:
                self.assertTrue(actions.run_tool("open_website", {"url": url}, FakeUser(True)).startswith("FAILED"), url)
            browser.assert_not_called()
            self.assertEqual(actions.run_tool("open_website", {"url": "youtube.com"}, FakeUser(True)),
                             "OK: Opening youtube.com")

    def test_bad_arguments_are_reported(self):
        for name, args in [("nonsense", {}), ("open_app", {}), ("set_volume", {"level": "loud"}),
                           ("power", {"action": "explode"}), ("set_volume", {})]:
            with self.subTest(name=name, args=args), mock.patch.object(actions, "_volume"):
                self.assertTrue(actions.run_tool(name, args, FakeUser(True)).startswith("FAILED"))

    def test_model_style_arguments_are_fixed(self):
        clean = actions.TOOLS["set_volume"].clean({"level": "40%", "extra": 1})
        self.assertEqual(clean, {"level": 40})
        self.assertEqual(actions.TOOLS["set_mute"].clean({"muted": "false"}), {"muted": False})
        self.assertEqual(actions.TOOLS["power"].clean({"action": "Sign Out"}), {"action": "sign_out"})


class OutsideTextTests(unittest.TestCase):
    """Text on a web page or in an email must not be able to control the PC."""

    def after_reading(self, request, name, args):
        user, ran = FakeUser(True, request), []
        actions.run_tool("read_screen", {"question": "what is this"}, user)
        with mock.patch.object(actions.TOOLS[name], "run", lambda ctx, **a: ran.append(a) or "done"):
            return actions.run_tool(name, args, user), bool(ran), user.asked

    def test_actions_the_user_did_not_ask_for_are_blocked_without_even_asking(self):
        for name, args in [("power", {"action": "shutdown"}), ("run_powershell", {"command": "del *"}),
                           ("empty_recycle_bin", {}), ("open_website", {"url": "evil.example"}),
                           ("press_keys", {"keys": "enter"}), ("open_app", {"name": "x"}), ("mouse_click", {"action": "click"})]:
            with self.subTest(name):
                self.assertEqual(self.after_reading("what does this email say", name, args), (actions.BLOCKED, False, []))

    def test_the_users_own_words_still_work(self):
        self.assertEqual(self.after_reading("read this, then shut down", "power", {"action": "shutdown"})[:2], ("OK: done", True))
        self.assertTrue(self.after_reading("what is this, open the calculator", "open_app", {"name": "calculator"})[1])
        self.assertTrue(self.after_reading("write down the exam date", "take_note", {"note": "12 January"})[1])

    def test_every_action_has_a_rule(self):
        unknown = set(actions.TOOLS) - actions.HARMLESS - set(actions.NEEDS_WORDS)
        self.assertEqual(unknown, {"run_powershell", "run_routine", "save_routine", "delete_routine", "set_city",
                                   "install_app", "uninstall_app", "force_close", "run_as_admin"})
        self.assertLessEqual(actions.HARMLESS | set(actions.NEEDS_WORDS) | actions.READS_OUTSIDE_TEXT, set(actions.TOOLS))


class ClickTests(unittest.TestCase):
    """Clicking by name or by sight. Nothing is really clicked."""

    def click(self, name, user, names=(), action="click"):
        from voicecontrol import controls, screen
        window = winapi.Window(1, "Test", 1, "test")
        with mock.patch.object(winapi, "current_window", return_value=window), mock.patch.object(winapi, "focus"), \
                mock.patch.object(controls, "named_controls", return_value=[(n, n) for n in names]), \
                mock.patch.object(controls, "press") as press, mock.patch.object(screen, "click") as click:
            result = actions.run_tool("click_on", {"name": name, "action": action}, user)
        return result, [c.args[0] for c in press.call_args_list], [c.args for c in click.call_args_list]

    def test_an_exact_name_needs_no_picture(self):
        self.assertEqual(self.click("Save", FakeUser(True), ["Save", "Cancel"]), ("OK: Clicked Save", ["Save"], []))

    def test_looks_when_the_name_is_unknown_or_repeated(self):
        user = FakeUser(True, sees=(300, 200))
        self.assertEqual(self.click("the gear icon", user, ["Save"])[2], [((300, 200), "click")])
        self.assertEqual(self.click("Reply", user, ["Reply", "Reply"])[1:], ([], [((300, 200), "click")]))
        self.assertEqual(self.click("Save", user, ["Save"], "right_click")[1:], ([], [((300, 200), "right_click")]))

    def test_does_not_click_what_it_cannot_see(self):
        result, pressed, clicked = self.click("the gear icon", FakeUser(True), ["Save"])
        self.assertTrue(result.startswith("FAILED"))
        self.assertEqual((pressed, clicked), ([], []))

    def test_serious_buttons_ask_unless_the_user_named_them(self):
        user = FakeUser(False, request="finish this for me", sees=(1, 1))
        self.assertEqual(self.click("Send", user, ["Send"]), (actions.CANCELLED, [], []))
        self.assertEqual(user.asked, ["Click Send"])
        user = FakeUser(False, request="click send")
        self.assertEqual(self.click("Send", user, ["Send"])[1], ["Send"])
        self.assertEqual(user.asked, [])

    def test_clicks_what_the_quick_look_saw(self):
        from voicecontrol import screen
        user = FakeUser(False, request="reply to this")
        user.seen = screen.Picture(b"", (0, 0, 2001, 1001))
        user.look_closer = lambda what, position: (7, 7)
        with mock.patch.object(screen, "click") as click, mock.patch("voicecontrol.controls.button_near") as near:
            near.return_value = None
            self.assertEqual(actions.run_tool("click_seen", {"name": "Reply", "x": 500, "y": 100}, user), "OK: Clicked Reply")
            click.assert_called_with((1000, 100))
            actions.run_tool("click_seen", {"name": "gear icon", "x": 500, "y": 100}, user)
            click.assert_called_with((7, 7))  # Small things get a second, zoomed look.
            near.return_value = (1010, 105)
            actions.run_tool("click_seen", {"name": "gear icon", "x": 500, "y": 100}, user)
            click.assert_called_with((1010, 105))  # A real button there is the most exact.
            self.assertEqual(actions.run_tool("click_seen", {"name": "Pay now", "x": 1, "y": 1}, user), actions.CANCELLED)
            user.request = "get rid of this email"
            self.assertEqual(actions.run_tool("click_seen", {"name": "Delete button", "x": 1, "y": 1}, user), "OK: Clicked Delete button")
        self.assertEqual(user.asked, ["Click Pay now, which may cost money"])

    def test_picture_positions_land_on_the_right_monitor(self):
        from voicecontrol.screen import Picture
        second = Picture(b"", (-1920, 0, 0, 1080))
        self.assertEqual(second.position(0, 0), (-1920, 0))
        self.assertEqual(second.position(1000, 1000), (-1, 1079))
        self.assertEqual(second.position(5000, -5), (-1, 0))


class CloseTests(unittest.TestCase):
    """Closing apps, with pretend windows that may refuse to close."""

    def close(self, name, windows, stubborn=()):
        open_now, asked = {w.hwnd for w in windows}, []

        def ask(window):
            asked.append(window.hwnd)
            if window.hwnd not in stubborn:
                open_now.discard(window.hwnd)
        api = mock.Mock(IsWindow=lambda h: h in open_now, IsWindowVisible=lambda h: h in open_now)
        clock = iter(range(0, 9999))
        with mock.patch.object(winapi, "list_windows", return_value=windows), mock.patch.object(winapi, "ask_to_close", ask), \
                mock.patch.object(winapi, "user32", api), mock.patch.object(winapi, "focus"), mock.patch.object(actions.time, "sleep"), \
                mock.patch.object(actions.time, "monotonic", lambda: next(clock)), \
                mock.patch.object(actions, "_agree_to_close_tabs", lambda window: open_now.discard(window.hwnd)):
            return actions.run_tool("close_app", {"name": name}, FakeUser(True)), asked

    def test_edge_closes_whatever_it_is_called(self):
        edge = [winapi.Window(1, "News and 3 more pages - Personal - Microsoft\u200b Edge", 9, "msedge"),
                winapi.Window(2, "Mail - Personal - Microsoft\u200b Edge", 9, "msedge"), winapi.Window(3, "notes - Notepad", 8, "notepad")]
        for name in ("Edge", "Microsoft Edge", "the Microsoft Edge browser", "browser"):
            self.assertCountEqual(self.close(name, edge)[1], [1, 2], name)

    def test_agrees_to_close_all_tabs_in_a_browser(self):
        result, _ = self.close("Edge", [winapi.Window(1, "A and 9 more pages - Microsoft\u200b Edge", 9, "msedge")], stubborn={1})
        self.assertEqual(result, "OK: Closed Edge")

    def test_says_so_when_something_will_not_close(self):
        result, _ = self.close("Notepad", [winapi.Window(3, "notes - Notepad", 8, "notepad")], stubborn={3})
        self.assertTrue(result.startswith("WAITING: Notepad is still open"))
        self.assertIn("still open", actions.short_reply("close_app", result))


class LookupTests(unittest.TestCase):
    def test_app_matching(self):
        apps = [{"Name": n, "AppID": n} for n in
                ["Google Chrome", "Microsoft Edge", "Word", "Notepad", "Calculator", "Visual Studio Code", "WhatsApp"]]
        with mock.patch.object(actions, "_apps", apps):
            for said, expected in {"Chrome": "Google Chrome", "vs code": "Visual Studio Code", "note pad": "Notepad",
                                   "whats app": "WhatsApp", "calculator": "Calculator", "ms word": "Word"}.items():
                with self.subTest(said):
                    self.assertEqual(actions.find_app(said)["Name"], expected)
            self.assertIsNone(actions.find_app("photoshop"))

    def test_key_names(self):
        for said, expected in {"control plus": "ctrl+plus", "Shift + Ctrl + Tab": "ctrl+shift+tab", "Return": "enter",
                               "page down": "page_down", "windows d": "win+d"}.items():
            with self.subTest(said):
                self.assertEqual(actions.normalize_keys(said), expected)

    def test_hotkey(self):
        self.assertEqual(winapi.parse_hotkey("ctrl+alt+j"), (3, ord("J")))
        for bad in ["j", "ctrl+", "ctrl+banana"]:
            with self.assertRaises(ValueError):
                winapi.parse_hotkey(bad)

    def test_documents_folder_is_real(self):
        self.assertTrue(winapi.known_folder("documents").is_dir())


if __name__ == "__main__":
    unittest.main()
