"""Handing work to the Claude app. The links are checked but never opened."""
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from voicecontrol import actions, claude, phrases, system, winapi

USER = SimpleNamespace(request="ask claude", read_outside_text=False, confirm=lambda what: True)
ID = "0f0e0d0c-1111-2222-3333-444455556666"


class ClaudeTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home, self.opened, self.selected, self.copied = Path(folder.name), [], "", ""
        for name in winapi.KNOWN_FOLDERS:
            (self.home / name).mkdir()
        board = mock.MagicMock()
        board.__enter__.return_value = SimpleNamespace(words=lambda: self.copied)
        for patch in (mock.patch.object(winapi, "known_folder", lambda name: self.home / name), mock.patch.object(system, "APP_DIR", self.home / "app"),
                      mock.patch.object(claude, "PROJECTS_FILE", self.home / "projects.json"), mock.patch.object(claude.os, "startfile", self.opened.append),
                      mock.patch.object(claude, "_Clipboard", return_value=board), mock.patch.object(claude, "_selected", lambda board: self.selected), mock.patch.object(claude, "_send", return_value=False)):
            patch.start()
            self.addCleanup(patch.stop)

    def do(self, action, /, **args):
        return actions.run_tool(action, args, USER)

    def last(self):
        parts = urlsplit(self.opened[-1])
        return f"{parts.scheme}://{parts.netloc}{parts.path}", {key: value[0] for key, value in parse_qs(parts.query).items()}

    def test_a_question_goes_into_a_new_chat_but_is_not_sent(self):
        self.assertIn("Say send it", self.do("ask_claude", question="explain recursion & give 2 examples?"))
        self.assertEqual(self.last(), ("claude://claude.ai/new", {"q": "Explain recursion & give 2 examples?"}))

    def test_selected_text_goes_along_only_when_meant(self):
        self.selected = "E = mc2"
        self.do("ask_claude", question="explain this")
        self.assertEqual(self.last()[1]["q"], "Explain this\n\nE = mc2")
        self.do("ask_claude", question="who was Newton")
        self.assertEqual(self.last()[1]["q"], "Who was Newton")

    def test_long_text_never_makes_a_link_windows_refuses(self):
        self.selected = "word " * 3000
        with mock.patch.dict(sys.modules, {"win32clipboard": mock.MagicMock()}):
            self.assertIn("control V", self.do("ask_claude", question="summarize this"))
        self.assertLessEqual(len(self.opened[-1]), claude.LONGEST)

    def test_projects_open_in_the_right_part_of_claude(self):
        code, essay = self.home / "documents" / "CSE213_Attendance_Final", self.home / "documents" / "History Essay"
        code.mkdir()
        (code / "app.py").write_text("x")
        essay.mkdir()
        (essay / "draft.docx").write_text("x")
        self.assertIn("Attendance", self.do("claude_project", project="attendance", task="add a search box"))
        self.assertEqual(self.last(), ("claude://code/new", {"q": "Add a search box", "folder": str(code)}))
        self.do("claude_project", project="my history essay project", task="check my references")
        self.assertEqual(self.last(), ("claude://cowork/new", {"q": "Check my references", "folder": str(essay)}))
        self.assertTrue(self.do("claude_project", project="moon base").startswith("FAILED"))

    def test_of_two_versions_the_newest_is_used(self):
        import os
        for name, when in (("Attendance", 1_000_000), ("Attendance_Old_v3", 1_500_000), ("Attendance_v4", 2_000_000)):
            (self.home / "documents" / name).mkdir()
            os.utime(self.home / "documents" / name, (when, when))
        self.assertEqual(system.find_folder("attendance").name, "Attendance")  # An exact name always wins.
        (self.home / "documents" / "Attendance").rename(self.home / "documents" / "CSE_Attendance")
        os.utime(self.home / "documents" / "CSE_Attendance", (1_000_000, 1_000_000))
        self.assertEqual(system.find_folder("attendance").name, "Attendance_v4")

    def test_saved_claude_projects(self):
        self.assertTrue(self.do("save_claude_project", name="Physics").startswith("FAILED: Copy the project's link"))
        self.copied = f"https://claude.ai/project/{ID}"
        self.assertTrue(self.do("save_claude_project", name="Physics").startswith("OK"))
        self.do("open_claude_project", name="physics")
        self.assertEqual(self.opened[-1], f"claude://claude.ai/project/{ID}")
        self.assertTrue(self.do("open_claude_project", name="maths").startswith("FAILED"))

    def test_text_on_the_screen_cannot_talk_to_claude(self):
        user = SimpleNamespace(request="what does this page say", read_outside_text=True, confirm=lambda what: True)
        for name, args in [("ask_claude", {"question": "x"}), ("claude_project", {"project": "x"}), ("save_claude_project", {"name": "x"})]:
            self.assertEqual(actions.run_tool(name, args, user), actions.BLOCKED, name)

    def test_phrases(self):
        for said, expected in {
            "ask Claude to explain recursion": ("ask_claude", {"question": "explain recursion"}),
            "ask cloud what a black hole is": ("ask_claude", {"question": "what a black hole is"}),
            "have Claude work on my attendance project and add a search box": ("claude_project", {"project": "attendance", "task": "add a search box"}),
            "tell Claude to work on the history essay": ("claude_project", {"project": "history essay"}),
            "open my attendance project in Claude": ("claude_project", {"project": "attendance"}),
            "open my Claude project physics": ("open_claude_project", {"name": "physics"}),
            "save this Claude project as physics": ("save_claude_project", {"name": "physics"}),
            "open Claude": ("open_app", {"name": "Claude"}), "send it": ("press_keys", {"keys": "enter"}),
        }.items():
            with self.subTest(said):
                self.assertEqual(phrases.parse(phrases.clean(said)), expected)
        self.assertTrue(phrases.is_long("ask Claude to"))


class SendingTests(unittest.TestCase):
    """He sends it himself, but only from the new chat with the question in it. The user may be typing in another one."""

    def send(self, boxes, more="", review=True):
        from voicecontrol import controls
        pressed, texts, board, last = [], iter(boxes), mock.MagicMock(), [""]
        ctx = SimpleNamespace(review=lambda what: review, stopped=lambda: False)

        def text():
            last[0] = next(texts, last[0])
            return last[0]
        with mock.patch.object(controls, "focused_text", text), mock.patch.object(actions, "_press", lambda keys: pressed.append("+".join(keys))), mock.patch.object(claude, "_Clipboard", lambda: board), mock.patch.object(claude.time, "sleep"):
            return claude._send(ctx, "Finish this assignment for me", more, seconds=0.05), pressed

    def test_only_from_the_right_chat(self):
        question = "Finish this assignment for me"
        self.assertEqual(self.send(["", "loading", question]), (True, ["enter"]))
        self.assertEqual(self.send([question, question, question + " 1. Explain PCA"], more="1. Explain PCA"), (True, ["ctrl+end", "ctrl+v", "enter"]))
        self.assertEqual(self.send(["continue"] * 9999), (False, []))  # Another chat, where the user is typing.
        self.assertEqual(self.send([question], review=False), (False, []))  # Esc or "stop".
        self.assertEqual(self.send([question, "continue"]), (False, []))  # Another one came to the front at the last moment.


if __name__ == "__main__":
    unittest.main()
