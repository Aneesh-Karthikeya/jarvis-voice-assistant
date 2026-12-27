"""Work on many files at once, always with made-up files in a temporary folder."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

from voicecontrol import actions, brain, files, phrases, screen, winapi  # noqa: F401  (brain brings in every action)


class FilesTests(unittest.TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory(prefix="jarvis-test-", ignore_cleanup_errors=True)
        self.addCleanup(place.cleanup)
        self.home = Path(place.name).resolve()
        for name in winapi.KNOWN_FOLDERS:
            (self.home / name).mkdir()
        patched = mock.patch.object(winapi, "known_folder", lambda name: self.home / name)
        patched.start()
        self.addCleanup(patched.stop)
        self.college = self.home / "downloads" / "college"
        self.college.mkdir()
        for name in ("bill 1.pdf", "bill 2.pdf", "beach.jpg", "essay, last.docx", "notes.txt"):
            (self.college / name).write_text(name, encoding="utf-8")
        files._moved.clear(), files._made.clear()
        self.asked, self.answer = [], True
        self.ctx = SimpleNamespace(request="sort my college folder", trusted=True, read_outside_text=True, asks_instead=True, confirm=lambda what: self.asked.append(what) or self.answer)

    def run_tool(self, tool, **args):
        return actions.run_tool(tool, args, self.ctx)

    def names(self, folder=None):
        return sorted(str(path.relative_to(self.college)).replace("\\", "/") for path in (folder or self.college).rglob("*") if path.is_file())

    def test_sorting_and_putting_back(self):
        before = self.names()
        said = self.run_tool("arrange_files", folder="college", groups=["Bills | *.pdf", "Pictures | beach.jpg", "Writing | essay, last.docx | *.txt"])
        self.assertEqual(said, "OK: Moved 5 files into 3 folders")
        self.assertEqual(self.names(), ["Bills/bill 1.pdf", "Bills/bill 2.pdf", "Pictures/beach.jpg", "Writing/essay, last.docx", "Writing/notes.txt"])
        self.assertEqual(len(self.asked), 1)  # One question for all of them, which says what goes where.
        self.assertIn("Move 5 files in college into 3 folders", self.asked[0])
        self.assertIn("Bills: bill 1.pdf, bill 2.pdf", self.asked[0])
        self.ctx.request = "put them back"
        self.assertEqual(self.run_tool("put_files_back"), "OK: Put 5 files back")
        self.assertEqual(self.names(), before)
        self.assertFalse((self.college / "Bills").exists())
        self.assertTrue(self.run_tool("put_files_back").startswith("FAILED"))

    def test_no_means_no(self):
        before, self.answer = self.names(), False
        self.assertEqual(self.run_tool("arrange_files", folder="college", groups=["Bills | *.pdf"]), actions.CANCELLED)
        self.assertEqual(self.names(), before)
        self.assertFalse((self.college / "Bills").exists())

    def test_nothing_is_replaced(self):
        (self.college / "Bills").mkdir()
        (self.college / "Bills" / "bill 1.pdf").write_text("another one")
        self.run_tool("arrange_files", folder="college", groups=["Bills | *.pdf"])
        self.assertEqual((self.college / "Bills" / "bill 1.pdf").read_text(), "another one")
        self.assertEqual((self.college / "Bills" / "bill 1 (2).pdf").read_text(), "bill 1.pdf")
        self.ctx.request = "put them back"
        self.run_tool("put_files_back")
        self.assertTrue((self.college / "Bills" / "bill 1.pdf").exists())  # A folder that isn't empty stays.

    def test_what_is_not_allowed(self):
        before = self.names()
        for folder, groups in (("college", ["..\\..\\Out | *.pdf"]), ("college", ["C:\\Windows\\Temp | *.pdf"]), ("C:\\Windows", ["New | *.exe"]), ("college", ["Bills | nothing.pdf"]), ("college", ["a:b | *.pdf"]),
                               ("college", ["Bills | *.mp4"]), ("college", [" | *.pdf"]), (str(files.APP_DIR), ["x | *.py"])):
            self.assertTrue(self.run_tool("arrange_files", folder=folder, groups=groups).startswith("FAILED"), groups)
        self.assertEqual((self.names(), self.asked), (before, []))

    def test_finding(self):
        with mock.patch.object(files, "written_in", return_value=[self.college / "essay, last.docx", self.college / "bill 1.pdf"]):
            self.assertIn("essay, last.docx", self.run_tool("find_files", inside="bees"))
            self.assertNotIn("essay", self.run_tool("find_files", inside="bees", kind="pdf"))
        self.assertIn("beach.jpg", self.run_tool("find_files", kind="picture", days=1))
        self.assertIn("notes.txt", self.run_tool("find_files", name="notes"))
        (self.college / "Unit 2 maths notes.pdf").write_text("x")
        self.assertIn("Unit 2 maths notes.pdf", self.run_tool("find_files", name="math notes"))
        self.assertTrue(self.run_tool("find_files", name="chemistry notes").startswith("FAILED"))
        self.assertTrue(self.run_tool("find_files").startswith("FAILED"))

    def test_attaching(self):
        kept = []
        board = SimpleNamespace(OpenClipboard=lambda: None, EmptyClipboard=lambda: None, CloseClipboard=lambda: None, SetClipboardData=lambda kind, data: kept.append((kind, data)))
        self.ctx.request = "attach my essay to this mail"
        with mock.patch.dict("sys.modules", win32clipboard=board):
            self.assertIn("essay, last.docx can be pasted", self.run_tool("copy_files", files=["essay, last"]))
            self.assertTrue(self.run_tool("copy_files", files=["C:\\Windows\\win.ini"]).startswith("FAILED"))
        self.assertEqual([kind for kind, _ in kept], [15])
        self.assertIn(str(self.college / "essay, last.docx").encode("utf-16-le"), kept[0][1])

    def test_words(self):
        for words in ("put the files back", "undo the sorting", "put them back where they were"):
            self.assertEqual(phrases.parse_steps(words), [("put_files_back", {})], words)


class StillnessTests(unittest.TestCase):
    def ask(self, *pictures):
        left = list(pictures)
        still = screen.Stillness(lambda: left.pop(0))
        return [still.now() for _ in pictures]

    def test_it(self):
        page, high, wide = np.zeros((112, 180), np.float32), slice(20, 70), slice(30, 120)

        def with_part(value, rows=high, columns=wide):
            picture = page.copy()
            picture[rows, columns] = value
            return picture
        self.assertEqual(self.ask(page, page), [False, True])
        self.assertEqual(self.ask(page, page + 200, page + 200), [False, False, True])
        video = [with_part(value) for value in (0, 90, 180, 40, 130, 220, 60)]
        self.assertEqual(self.ask(*video), [False] * 4 + [True] * 3)  # It plays on, so waiting is no use.
        spinner = [with_part(value, slice(50, 56), slice(80, 86)) for value in (0, 90, 180, 40, 130, 220, 60)]
        self.assertFalse(any(self.ask(*spinner)))  # Something is loading.
        self.assertFalse(any(self.ask(*(page + value for value in (0, 90, 180, 40, 130, 220, 60)))))
        self.assertFalse(any(self.ask(None, None, page)))


if __name__ == "__main__":
    unittest.main()
