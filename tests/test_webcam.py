"""Camera settings: a hand in front of the light gets brighter, and everything is put back. Uses no camera."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from voicecontrol import webcam

NORMAL = {"brightness": (0, 2), "contrast": (32, 2), "gamma": (100, 2), "backlight": (0, 2), "gain": (0, 2), "exposure": (-6, 1), "slow in the dark": (1, 0)}


class FakeControls(webcam.Controls):
    def __init__(self, name="camera"):
        self.name, self.now, self.ranges = name, dict(NORMAL), {"gamma": (72, 500), "backlight": (0, 1), "gain": (0, 8), "exposure": (-10, -2)}

    there = True

    def get(self, setting):
        return self.now[setting]

    def set(self, setting, value, way=webcam.MANUAL):
        self.now[setting] = value, NORMAL[setting][1] and way
        return True


class LightTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(setattr, webcam.Light, "usual", webcam.Light.usual)

    def settle(self, scene, hand=None, start=2, seconds=6):
        """scene(step) and hand(step): how bright the picture and the hand are at a step."""
        webcam.Light.usual = start
        light, steps = webcam.Light(FakeControls()), []
        for now in np.arange(1, 1 + seconds, 1 / 30):
            picture = np.full((720, 1280, 3), 160, np.uint8)
            picture[:, :640] = scene(light.step)
            points = None
            if hand:
                points = np.full((21, 3), 900.0)
                points[:, 1] = 300
                picture[250:350, 850:950] = hand(light.step)
            light.look(picture, points, now)
            steps.append(light.step)
        return steps

    def test_a_black_hand_is_made_brighter_until_it_can_be_seen(self):
        steps = self.settle(lambda step: 2, lambda step: (0, 0, 2, 6, 20, 45)[step])
        self.assertEqual(steps[-1], 4)
        self.assertEqual(steps[40:], [4] * (len(steps) - 40))  # After little more than a second, and then it stays.

    def test_a_well_lit_hand_needs_no_change(self):
        self.assertEqual(set(self.settle(lambda step: 60, lambda step: 60 + 15 * step)), {2})
        self.assertEqual(self.settle(lambda step: 90, lambda step: 100 + 30 * step)[-1], 0)

    def test_someone_in_front_of_the_light_without_a_hand_yet(self):
        self.assertEqual(self.settle(lambda step: (0, 0, 4, 8, 32, 60)[step])[-1], 4)

    def test_never_goes_back_and_forth(self):
        for dark in range(0, 60, 3):
            steps = self.settle(lambda step: 5, lambda step: min(255, dark * 1.7 ** step))
            self.assertLessEqual(np.count_nonzero(np.diff(steps[60:])), 1, dark)


class PuttingBackTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patch = mock.patch.object(webcam, "BEFORE", Path(folder.name) / "before.json")
        patch.start()
        self.addCleanup(patch.stop)

    def test_everything_is_as_before(self):
        controls = FakeControls()
        controls.remember()
        for setting, value in (("gamma", 300), ("backlight", 1), ("gain", 8), ("slow in the dark", 0)):
            controls.set(setting, value)
        controls.restore()
        self.assertEqual(controls.now, NORMAL)
        self.assertFalse(webcam.BEFORE.exists())

    def test_also_after_a_sudden_end(self):
        controls = FakeControls()
        controls.remember()
        controls.set("gamma", 300)
        with mock.patch.object(webcam, "Controls", lambda name: controls):  # Jarvis starts again.
            self.assertTrue(webcam.put_back())
        self.assertEqual(controls.now, NORMAL)
        self.assertFalse(webcam.put_back())  # Nothing left to do.

    def test_the_real_settings_are_not_forgotten_when_it_starts_again_without_putting_back(self):
        controls = FakeControls()
        controls.remember()
        controls.set("gamma", 300)
        with mock.patch.object(webcam, "Controls", lambda name: controls):
            controls.remember()
        self.assertEqual(json.loads(webcam.BEFORE.read_text())["settings"]["gamma"], [100, 2])

    def test_a_camera_that_is_not_connected_waits(self):
        FakeControls().remember()
        with mock.patch.object(webcam, "Controls", lambda name: SimpleNamespace(there=False)):
            self.assertFalse(webcam.put_back())
        self.assertTrue(webcam.BEFORE.exists())


if __name__ == "__main__":
    unittest.main()
