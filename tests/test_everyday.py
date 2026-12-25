import os
import sys
import tempfile
import unittest
import zipfile
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from voicecontrol import actions, brain, everyday, quick, system, winapi  # brain brings in every action.

CTX = SimpleNamespace(announce=lambda text: None, confirm=lambda text: True, request="", trusted=False, read_outside_text=False)


class TimeTests(unittest.TestCase):
    def test_the_next_time_it_is_that_late(self):
        now = datetime(2026, 12, 24, 16, 30)
        for said, day, clock in (("7 tomorrow morning", 25, "07:00"), ("6 30 pm", 24, "18:30"), ("7 in the morning", 25, "07:00"), ("7", 24, "19:00"), ("4", 25, "04:00"), ("6:45 am", 25, "06:45"), ("half past 6", 24, "18:30"),
                                 ("quarter to 1 tomorrow afternoon", 25, "12:45"), ("18:30", 24, "18:30"), ("noon", 25, "12:00"), ("midnight", 25, "00:00"), ("9 tonight", 24, "21:00"), ("7 p.m.", 24, "19:00"), ("4:30", 25, "04:30")):
            self.assertEqual(everyday.next_time(said, now), datetime(2026, 12, day, *map(int, clock.split(":"))), said)
        for said in ("25:00", "soon", "13 pm", "7:75"):
            self.assertIsNone(everyday.next_time(said, now), said)

    def test_an_alarm_says_when_it_will_ring(self):
        with mock.patch.object(everyday.threading, "Timer") as timer:
            result = actions.run_tool("set_alarm", {"time": "7 tomorrow morning"}, CTX)
        self.assertTrue(result.startswith("OK: Alarm set for 7:00 AM"), result)
        self.assertGreater(timer.call_args[0][0], 0)
        self.assertTrue(actions.run_tool("set_alarm", {"time": "later"}, CTX).startswith("FAILED"))


class FileTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        for name in ("known_folder",):
            patch = mock.patch.object(winapi, name, lambda _: self.home)
            patch.start()
            self.addCleanup(patch.stop)

    def test_zip_and_back(self):
        lab = self.home / "lab reports"
        lab.mkdir()
        (lab / "one.txt").write_text("hello")
        self.assertEqual(actions.run_tool("zip_files", {"action": "zip", "name": "folder lab reports"}, CTX), "OK: Made lab reports.zip")
        self.assertIn("already something", actions.run_tool("zip_files", {"action": "zip", "name": "folder lab reports"}, CTX))
        self.assertIn("already something", actions.run_tool("zip_files", {"action": "unzip", "name": "lab reports"}, CTX))  # Never replaces.
        lab.rename(self.home / "before")
        self.assertEqual(actions.run_tool("zip_files", {"action": "unzip", "name": "the file lab reports"}, CTX), "OK: Unpacked it into lab reports")
        self.assertEqual((self.home / "lab reports" / "lab reports" / "one.txt").read_text(), "hello")

    def test_a_zip_file_cannot_write_outside_its_folder(self):
        with zipfile.ZipFile(self.home / "bad.zip", "w") as archive:
            archive.writestr("../escaped.txt", "x")
        everyday.unzip(self.home / "bad.zip")
        self.assertFalse((self.home / "escaped.txt").exists())

    def test_a_new_file_never_replaces_one(self):
        with mock.patch.object(everyday.os, "startfile") as opened:
            self.assertEqual(actions.run_tool("create_file", {"name": "ideas"}, CTX), "OK: Created ideas.txt in Documents")
            self.assertTrue(opened.called)
            self.assertIn("already something", actions.run_tool("create_file", {"name": "ideas"}, CTX))
            self.assertTrue(actions.run_tool("create_file", {"name": "a/b"}, CTX).startswith("FAILED"))


class DeviceTests(unittest.TestCase):
    def test_which_device_is_meant(self):
        names = ["Speakers (Realtek(R) Audio)", "Headphones (Galaxy Buds2)", "LG TV (NVIDIA High Definition Audio)"]
        for said, found in (("headphones", 1), ("my earbuds", 1), ("the speakers", 0), ("laptop speakers", 0), ("LG TV", 2), ("Galaxy Buds2", 1)):
            self.assertEqual(everyday.pick_device(said, names), names[found], said)
        self.assertIsNone(everyday.pick_device("headphones", names[:1]))


class QuestionTests(unittest.TestCase):
    """Questions about the PC. "How big is my downloads folder" was answered with the free space of the disk."""

    def test_folders(self):
        with tempfile.TemporaryDirectory() as place:
            folder = Path(place) / "lab"
            (folder / "old").mkdir(parents=True)
            self.assertEqual(self.about(folder, "size"), "OK: lab has no files")
            for name, size, age in (("small.txt", 10, 50), ("old/large.bin", 2_500_000, 90), ("new.txt", 20, 0)):
                (folder / name).write_bytes(b"x" * size)
                os.utime(folder / name, (1e9 - age, 1e9 - age))
            self.assertEqual(self.about(folder, "size"), "OK: lab is 2.5 megabytes, in 3 files")
            self.assertEqual(self.about(folder, "count"), "OK: lab has 3 files")
            self.assertEqual(self.about(folder, "largest"), "OK: The largest file in lab is large.bin, 2.5 megabytes")
        self.assertTrue(self.about(Path("no such folder anywhere"), "size").startswith("FAILED: I can't find"))

    def about(self, folder, what):
        with mock.patch("voicecontrol.system.find_folder", lambda name: folder if folder.is_dir() else None):
            return actions.run_tool("folder_info", {"name": str(folder), "what": what}, SimpleNamespace(**vars(CTX)))

    def test_every_fact_has_an_answer(self):
        for what in actions.PC_FACTS:
            with mock.patch.object(everyday.time, "sleep"):
                answer = actions.run_tool("system_info", {"what": what}, SimpleNamespace(**vars(CTX)))
            self.assertTrue(answer.startswith("OK: "), answer)
            self.assertNotIn("\\", answer)

    def test_the_busiest_program_counts_all_of_its_parts(self):
        def after(work):
            return {8: ("chrome.exe", 3 * 10**8, work), 9: ("chrome.exe", 3 * 10**8, work), 10: ("game.exe", 5 * 10**8, 10 * work), 11: ("Memory Compression", 10**10, 0), 0: ("", 0, 10**12)}
        with mock.patch.object(everyday, "_programs", side_effect=[after(0), after(10**7)]), mock.patch.object(everyday.time, "sleep"), \
                mock.patch.object(everyday.time, "perf_counter", side_effect=[0.0, 1.0]), mock.patch.object(everyday.os, "cpu_count", lambda: 20):
            self.assertEqual(everyday.busiest(), "Chrome uses the most memory, 600 megabytes, and game works the hardest, 50 percent of the processor")


class PlanTests(unittest.TestCase):
    def test_the_ai_can_ask_for_all_of_it(self):
        for wrote, step in {
            "alarm 6:45 am, Time to get up": ("set_alarm", {"time": "6:45 am", "message": "Time to get up"}), "alarm 7 pm": ("set_alarm", {"time": "7 pm"}), "shutdown 60": ("power", {"action": "shutdown", "minutes": 60}),
            "shutdown": ("power", {"action": "shutdown"}), "left Chrome": ("arrange_window", {"side": "left", "name": "Chrome"}), "right": ("arrange_window", {"side": "right"}), "sidebyside": ("arrange_window", {"side": "both"}),
            "closeall except Word": ("close_windows", {"keep": "Word"}), "closeall": ("close_windows", {}), "undelete": ("restore_deleted", {}), "zip lab reports": ("zip_files", {"action": "zip", "name": "lab reports"}),
            "mic off": ("microphone", {"on": False}), "airplane on": ("airplane_mode", {"on": True}), "soundto headphones": ("sound_output", {"name": "headphones"}), "mouse slower": ("pointer_speed", {"faster": False}),
            "settings night light": ("open_settings", {"page": "night_light"}), "info ip": ("system_info", {"what": "ip"}),
            "info busiest": ("system_info", {"what": "busiest"}), "foldersize downloads": ("folder_info", {"name": "downloads", "what": "size"}), "newestfile my college folder": ("folder_info", {"name": "my college folder", "what": "newest"})}.items():
            self.assertEqual(quick.read_plan(wrote), ("steps", [step]), wrote)
            actions.TOOLS[step[0]].clean(step[1])
        self.assertEqual(quick.read_plan("shutdown soon")[0], "think")
        self.assertEqual(quick.read_plan("alarm later")[0], "think")

    def test_text_from_outside_cannot_start_them(self):
        for name in ("close_windows", "zip_files", "create_file", "set_wallpaper", "restore_deleted", "airplane_mode", "microphone", "connect_wifi", "sound_output", "private_window"):
            self.assertFalse(actions.allowed_after_reading(name, "what does this email say"), name)

    def test_after_reading_only_harmless_keys(self):
        for keys, fine in (("alt+left", True), ("Ctrl + Shift + T", True), ("ctrl+plus", True), ("alt+f4", False), ("enter", False), ("ctrl+w", False), ("win+r", False)):
            self.assertIs(actions.allowed_after_reading("press_keys", "what does this email say", {"keys": keys}), fine, keys)
        self.assertNotIn("BLOCKED", actions.short_reply("press_keys", actions.BLOCKED))
        self.assertNotIn("the user", actions.short_reply("press_keys", actions.BLOCKED))  # That text is for the AI.

    def test_a_shutdown_later_still_asks_a_stranger(self):
        asked = []
        ctx = SimpleNamespace(**{**vars(CTX), "confirm": lambda text: asked.append(text)})
        self.assertTrue(actions.run_tool("power", {"action": "shutdown", "minutes": 90}, ctx).startswith("CANCELLED"))
        self.assertEqual(asked, ["Shut down the PC in 1 hour and 30 minutes"])


if __name__ == "__main__":
    unittest.main()
