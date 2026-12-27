"""The live screen: a fresh picture while the user speaks, and never an old one."""
import sys
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from voicecontrol import claudebrain, engine, live
from voicecontrol.settings import Settings


class LiveTests(unittest.TestCase):
    def watch(self, one, clock, at):
        clock[0] = at
        one.watch()
        until = time.perf_counter() + 2
        while one._busy and time.perf_counter() < until:
            time.sleep(0.005)

    def test_a_new_picture_twice_a_second_and_only_a_fresh_one_counts(self):
        clock, taken, ready = [0.0], [], []
        with mock.patch.object(live.time, "monotonic", lambda: clock[0]):
            one = live.Live(lambda: taken.append(clock[0]) or f"picture {len(taken)}", ready.append)
            self.assertIsNone(one.picture())
            for at in (10.0, 10.1, 10.4, 10.6, 11.2):
                self.watch(one, clock, at)
            self.assertEqual((taken, ready), ([10.0, 10.6, 11.2], ["picture 1", "picture 2", "picture 3"]))
            clock[0] = 11.2 + live.FRESH - 0.1
            self.assertEqual(one.picture(), "picture 3")
            clock[0] = 11.2 + live.FRESH + 0.1
            self.assertIsNone(one.picture())  # The screen may have changed.

    def test_a_failure_is_no_picture(self):
        clock = [5.0]
        with mock.patch.object(live.time, "monotonic", lambda: clock[0]):
            for take in (lambda: None, lambda: 1 / 0):
                one = live.Live(take)
                self.watch(one, clock, clock[0] + 1)
                self.assertIsNone(one.picture())
                self.assertFalse(one._busy)

    def test_he_uses_it_only_if_the_big_brain_may_see(self):
        for big, sees, watched in ((True, True, True), (False, True, False), (True, False, False)):
            jarvis = engine.Engine(Settings(voice_replies=False, see_screen=sees), lambda event, **data: None)
            jarvis.mic, jarvis._in_conversation, jarvis._listen_until = mock.Mock(waiting=lambda: []), True, 1e12
            jarvis.brain, jarvis._live = mock.Mock(use_big=lambda: big), mock.Mock()
            jarvis.recognizer = mock.Mock(text=lambda audio, quick=False: "", confidence=-9.0, sure=False, device="processor")

            def record(mic, stopped, early=None, during=None, **options):
                during([np.zeros(1280, np.int16)], True)
            with mock.patch.object(engine.speech, "record_command", record), mock.patch.object(engine.names, "on_screen", return_value=[]):
                jarvis._listen()
            self.assertEqual(jarvis._live.watch.called, watched)

    def test_takes_a_new_one_if_there_is_none(self):
        jarvis = engine.Engine(Settings(voice_replies=False), lambda event, **data: None)
        jarvis._look = lambda: "new"
        for newest, seen in (("live", "live"), (None, "new")):
            jarvis._live = mock.Mock(picture=lambda: newest)
            self.assertEqual(jarvis._glance(), seen)

    def test_it_is_made_ready_for_claude_only_once(self):
        picture = SimpleNamespace(data=b"", full=Image.new("RGB", (2560, 1600), "white"))
        first = claudebrain._shown(picture)
        picture.full = None  # Not needed any more.
        self.assertIs(claudebrain._shown(picture), first)
        self.assertEqual(first[1], (1280, 800))


if __name__ == "__main__":
    unittest.main()
