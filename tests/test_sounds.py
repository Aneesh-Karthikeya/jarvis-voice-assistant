"""Knowing a command again by its sound, with made-up patterns in a temporary file."""
import tempfile
import unittest
from pathlib import Path

import numpy as np

from voicecontrol import sounds


def said(what: int, length: int = 24, unlike: float = 0.12, seed: int = 0) -> np.ndarray:
    """A made-up pattern: always the same for a command, but a little different and slower or quicker each time."""
    steps = np.random.default_rng(1000 + what).normal(size=(12, 128))
    way = np.interp(np.linspace(0, 11, length), np.arange(12), np.arange(12))
    low = np.floor(way).astype(int)
    pattern = steps[low] + (steps[np.minimum(low + 1, 11)] - steps[low]) * (way - low)[:, None] + np.random.default_rng(seed).normal(size=(length, 128)) * unlike
    return (pattern / np.linalg.norm(pattern, axis=1, keepdims=True)).astype(np.float16)


class SoundsTests(unittest.TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory(prefix="jarvis-test-", ignore_cleanup_errors=True)
        self.addCleanup(place.cleanup)
        self.file, self.now = Path(place.name) / "sounds.dat", 100.0
        self.known = sounds.Sounds(self.file, lambda: self.now)
        self.known._save_soon = lambda: None

    def teach(self, *commands):
        for number, command in enumerate(commands):
            self.known.learn(command, said(number, seed=number))

    def test_the_same_again_slower_and_quicker(self):
        commands = [f"open app {letter}" for letter in "abcdefghij"]
        self.teach(*commands)
        for number, command in enumerate(commands):
            for length in (19, 24, 31):
                self.assertEqual(self.known.match(said(number, length, seed=50 + length)), command)
        self.assertEqual(self.known.match(said(77)), "")
        self.assertEqual(self.known.match(said(0, 60)), "")  # So much longer isn't the same.
        self.assertEqual(self.known.match(None), "")

    def test_one_part_that_differs_is_enough(self):
        """Fifteen and fifty."""
        self.teach(*(f"open app {letter}" for letter in "abcdefghij"))
        nearly = said(3, seed=9).astype(np.float32)
        nearly[14:19] = said(44, seed=9)[14:19]
        self.assertLess(float(sounds.distances(nearly, [said(3, seed=3)])[0]), sounds.LIMITS[0][0])  # As a whole it is near.
        self.assertEqual(self.known.match(nearly.astype(np.float16)), "")

    def test_only_a_few_and_the_most_different_of_each(self):
        for number in range(9):
            self.known.learn("go back", said(1, seed=number))
        self.assertEqual(len(self.known._kept["go back"]), sounds.EACH)
        for number in range(sounds.MOST + 5):
            self.known.learn(f"open {number}", said(number))
        self.assertEqual(len(self.known), sounds.MOST)

    def test_no_takes_it_back(self):
        self.teach(*(f"open app {letter}" for letter in "abcdefghij"))
        self.assertEqual(self.known.match(said(2, seed=70)), "open app c")
        self.known.was_wrong()
        self.assertEqual(self.known.match(said(2, seed=70)), "")
        self.now += 60
        self.assertEqual(self.known.match(said(4, seed=70)), "open app e")
        self.now += 60
        self.known.was_wrong()  # Long after it, it isn't about that.
        self.assertEqual(self.known.match(said(4, seed=70)), "open app e")

    def test_kept_and_locked(self):
        self.teach("open chrome", "go back", "mute")
        self.known.save()
        self.assertNotIn(b"chrome", self.file.read_bytes())
        again = sounds.Sounds(self.file)
        self.assertEqual(set(again._kept), {"open chrome", "go back", "mute"})
        self.assertTrue(np.array_equal(again._kept["mute"][0], self.known._kept["mute"][0]))
        self.file.write_bytes(b"broken")
        self.assertEqual(len(sounds.Sounds(self.file)), 0)

    def test_said_twice(self):
        self.assertTrue(self.known.same(said(5, 22, seed=1), said(5, 27, seed=2)))
        self.assertFalse(self.known.same(said(5), said(6)))
        self.assertFalse(self.known.same(None, said(6)))

    def test_smaller(self):
        frames = np.random.default_rng(3).normal(size=(57, 1280)).astype(np.float16)
        self.assertEqual(sounds.smaller(frames).shape, (28, 128))
        self.assertIsNone(sounds.smaller(frames[:5]))


if __name__ == "__main__":
    unittest.main()
