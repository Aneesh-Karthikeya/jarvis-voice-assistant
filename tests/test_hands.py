"""Finger control: do fingers do the right thing? Uses made-up hands, no camera and no real mouse."""
import json
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from voicecontrol import actions, hands, phrases, quick

WIDE, HIGH = 1280, 720


def hand(x=0.5, y=0.38, out=(True, False, False, False), touch=None, size=150):
    """A hand whose index finger points at x, y of the picture. touch: which fingertip the thumb is on (0 is index)."""
    points = np.zeros((21, 3))
    points[0] = 0, size * 2.0, 0
    for finger in range(4):
        side = (finger - 0.5) * size * 0.28
        knuckle = np.array([side, size, 0])
        points[5 + finger * 4] = knuckle
        reach = (0.45, 0.75, 1.0) if out[finger] else (0.35, 0.1, -0.25)
        for joint, part in enumerate(reach):
            points[6 + finger * 4 + joint] = knuckle - [0, size * part, 0]
    points[1:5] = [[-size * 0.4, size * 1.7, 0], [-size * 0.65, size * 1.4, 0], [-size * 0.8, size * 1.1, 0], [-size * 0.9, size * 0.8, 0]]
    still = points[8].copy()
    if touch is not None:  # That finger bends down to the thumb, and the others stay as they are.
        joint = 6 + 4 * touch
        points[joint + 1] = points[joint] + [-size * 0.2, size * 0.02, 0]
        points[joint + 2] = points[joint] + [-size * 0.42, size * 0.12, 0]
        points[4] = points[joint + 2] + [-size * 0.1, size * 0.05, 0]
    return points - still + [x * WIDE, y * HIGH, 0]  # x and y are where the straight index finger would point.


class Play:
    """Shows hands to Fingers, 25 a second, and collects the mouse actions."""

    def __init__(self):
        self.fingers, self.now, self.did = hands.Fingers(), 100.0, []

    def show(self, points, times=1):
        for _ in range(times):
            self.now += 0.04
            self.did += self.fingers.none(self.now) if points is None else self.fingers.see(points, WIDE, HIGH, self.now)
        return self

    def names(self):
        return [action[0] for action in self.did if action[0] != "move"]


class FingerTests(unittest.TestCase):
    def test_pointing_moves_the_pointer_the_way_the_hand_moves(self):
        play = Play().show(hand(0.5, 0.3), 30)
        np.testing.assert_allclose(play.fingers.place, [0.5, 0.5], atol=0.002)  # It starts where the pointer is, without a jump.
        for step in range(1, 11):
            play.show(hand(0.5 - 0.012 * step, 0.3))  # The hand goes left in the picture, which is the user's right.
        play.show(hand(0.38, 0.3), 10)
        x, y = play.fingers.place
        self.assertGreater(x, 0.7)
        self.assertAlmostEqual(y, 0.5, delta=0.01)
        self.assertEqual(play.names(), [])

    def test_every_corner_can_be_reached_and_the_way_back_works_at_once(self):
        play = Play().show(hand(0.5, 0.3), 10)
        for goal, corner in (((0.1, 0.05), (1, 0)), ((0.9, 0.7), (0, 1)), ((0.1, 0.7), (1, 1)), ((0.9, 0.05), (0, 0))):
            now = play.where if hasattr(play, "where") else (0.5, 0.3)
            for part in np.linspace(0, 1, 15):
                play.show(hand(*(np.array(now) + (np.array(goal) - now) * part)))
            play.show(hand(*goal), 8)
            for _ in range(4):  # Not quite there yet, so push once more, as with a mouse at the end of the table.
                play.show(hand(*goal, out=(False,) * 4), 3)
                back = np.array(goal) + (np.array([0.5, 0.35]) - goal) * 0.25
                play.show(hand(*back, out=(False,) * 4), 3)
                for part in np.linspace(0, 1, 8):
                    play.show(hand(*(back + (np.array(goal) - back) * part)))
                play.show(hand(*goal), 4)
            play.where = goal
            np.testing.assert_allclose(play.fingers.place, corner, atol=0.01)
        for step in range(1, 6):
            play.show(hand(0.9 - 0.012 * step, 0.05))
        self.assertGreater(play.fingers.place[0], 0.05)

    def test_most_of_the_way_to_a_corner_needs_one_movement(self):
        for goal, corner in (((0.12, 0.12), (1, 0)), ((0.88, 0.72), (0, 1)), ((0.12, 0.72), (1, 1)), ((0.88, 0.12), (0, 0))):
            play = Play().show(hand(0.5, 0.35), 12)
            for part in np.linspace(0, 1, 14):
                play.show(hand(*(np.array([0.5, 0.35]) + (np.array(goal) - [0.5, 0.35]) * part)))
            np.testing.assert_allclose(play.show(hand(*goal), 4).fingers.place, corner, atol=0.06)

    def test_slow_movements_are_precise_and_fast_ones_reach_far(self):
        slow, fast = Play().show(hand(0.5, 0.3), 10), Play().show(hand(0.5, 0.3), 10)
        for step in range(1, 41):
            slow.show(hand(0.5 - 0.001 * step, 0.3))
        for step in range(1, 4):
            fast.show(hand(0.5 - 0.04 / 3 * step, 0.3))
        slow.show(hand(0.46, 0.3), 10)
        fast.show(hand(0.46, 0.3), 10)
        self.assertGreater(fast.fingers.place[0] - 0.5, 1.6 * (slow.fingers.place[0] - 0.5))
        self.assertGreater(slow.fingers.place[0], 0.52)

    def test_a_still_finger_keeps_the_pointer_still(self):
        random = np.random.default_rng(1)
        play = Play().show(hand(), 40)
        places = []
        for _ in range(100):
            play.show(hand() + np.append(random.normal(0, 0.9, 2), 0))  # The shake of a real hand.
            places.append(play.fingers.place.copy())
        self.assertLess(np.ptp(places, axis=0).max(), 0.004)

    def test_a_touch_clicks_at_once_where_the_pointer_was_before(self):
        play = Play().show(hand(), 20)
        at = play.fingers.place.copy()
        play.did.clear()
        for part in (0.2, 0.5, 0.8):  # The thumb and finger come together, and the hand moves along a little.
            play.show(hand(0.5 + 0.004 * part, 0.38 + 0.01 * part) * (1 - part) + hand(0.5 + 0.004 * part, 0.38 + 0.01 * part, touch=0) * part)
        play.show(hand(0.504, 0.39, touch=0), 1)
        self.assertEqual(play.names(), ["down"])  # In the first picture that shows the touch.
        np.testing.assert_allclose(play.fingers.place, at, atol=0.004)
        play.show(hand(0.504, 0.39, touch=0), 3).show(hand(0.5, 0.385), 3)
        self.assertEqual(play.names(), ["down", "up"])
        place = play.fingers.place.copy()
        play.show(hand(0.5, 0.39, touch=0), 4).show(hand(), 2)  # Again at once: a double-click, on the same spot.
        self.assertEqual(play.names(), ["down", "up", "down", "up"])
        np.testing.assert_allclose(play.fingers.place, place, atol=0.0015)

    def test_a_thumb_near_a_straight_finger_is_not_a_tap(self):
        near = hand()
        near[4] = near[8] + [40, 0, 0]  # The thumb comes near the finger, but the finger doesn't bend.
        play = Play().show(hand(), 20).show(near, 15)
        self.assertEqual(play.names(), [])
        before = play.fingers.place[0]
        for step in range(1, 11):  # If it stays there, the pointer still moves.
            play.show(near - [0.012 * step * WIDE, 0, 0])
        self.assertGreater(play.fingers.place[0], before + 0.1)
        self.assertEqual(play.names(), [])

    def test_the_button_is_let_go_as_soon_as_the_finger_leaves_the_thumb(self):
        """It stayed pressed until they were far apart. So a tap became a drag if the hand moved on, or if the fingers stayed near each other."""
        half = hand() * 0.4 + hand(touch=0) * 0.6
        play = Play().show(half, 20).show(hand(touch=0), 8).show(half, 2)
        self.assertEqual(play.names(), ["down", "up"])
        play = Play().show(hand(), 20).show(hand(touch=0), 12)
        for step in range(1, 6):
            play.show((hand() * 0.5 + hand(touch=0) * 0.5) - [0.03 * step * WIDE, 0, 0])
        self.assertEqual(play.names(), ["down", "up"])

    def test_a_tap_counts_if_the_hand_is_lost_in_the_middle_of_it(self):
        half = hand() * 0.25 + hand(touch=0) * 0.75
        self.assertEqual(Play().show(hand(), 20).show(None, 6).show(half, 1).show(hand(), 5).names(), ["down", "up"])
        self.assertEqual(Play().show(hand(), 20).show(None, 6).show(hand(touch=0), 3).show(hand(), 5).names(), ["down", "up"])
        for gone, back in ((6, hand()), (6, half + [300, 0, 0]), (15, half)):  # Only lost, back somewhere else, or away for long.
            self.assertEqual(Play().show(hand(), 20).show(None, gone).show(back, 1).show(back + hand() - half if back is not hand() else back, 5).names(), [])

    def test_a_very_quick_tap_counts_once(self):
        play = Play().show(hand(), 20).show(hand(touch=0), 2).show(hand(), 6)
        self.assertEqual(play.names(), ["down", "up"])

    def test_a_finger_that_only_comes_near_is_not_a_tap(self):
        """That made double clicks nobody asked for: the gap went to 0.25 or 0.38 for a picture or two, and back."""
        for part, pictures in ((0.55, 1), (0.6, 2), (0.65, 1), (0.6, 6)):
            near = hand() * (1 - part) + hand(touch=0) * part
            gap = hands._far(near, 4, 8) / max(hands._far(near, 0, 9), 1.2 * hands._far(near, 5, 17))
            self.assertGreater(gap, hands.Fingers.TOUCH[0])
            self.assertEqual(Play().show(hand(), 20).show(near, pictures).show(hand(), 6).names(), [], (part, gap))

    def test_a_tap_right_after_the_hand_came_back_counts(self):
        play = Play().show(hand(), 20).show(None, 15).show(hand(), 5).show(hand(touch=0), 4).show(hand(), 4)
        self.assertEqual(play.names(), ["down", "up"])

    def test_making_a_fist_is_not_a_click(self):
        play = Play().show(hand(out=(True,) * 4), 20)
        for part in (0.4, 0.7, 1.0, 1.0):
            fist = hand(out=(False,) * 4)
            fist[4] = fist[8] + [10, 10, 0]
            play.show(hand(out=(True,) * 4) * (1 - part) + fist * part)
        self.assertEqual(play.show(fist, 10).names(), [])

    def test_holding_the_touch_drags(self):
        play = Play().show(hand(), 20)
        play.show(hand(touch=0), 4)
        start = play.fingers.place.copy()
        for step in range(1, 16):
            play.show(hand(0.5 - 0.01 * step, 0.38, touch=0))
        play.show(hand(0.35, 0.38, touch=0), 10)
        self.assertEqual((play.names(), play.fingers.mode), (["down", "up", "down"], "drag"))  # First a click, so that clicks aren't late.
        self.assertGreater(play.fingers.place[0], start[0] + 0.15)
        at = play.fingers.place.copy()
        play.show(hand(0.35, 0.38), 3)
        self.assertEqual(play.names(), ["down", "up"] * 2)
        np.testing.assert_allclose(play.fingers.place, at, atol=0.01)  # No jump when letting go.

    def test_the_button_is_let_go_when_the_hand_disappears(self):
        play = Play().show(hand(), 20).show(hand(touch=0), 4)
        for step in range(1, 16):
            play.show(hand(0.5 - 0.01 * step, 0.38, touch=0))
        play.show(None, 2)
        self.assertEqual(play.names(), ["down", "up", "down"])  # Dragging. Perhaps the hand is gone only for a moment.
        play.show(None, 4)
        self.assertEqual(play.names(), ["down", "up"] * 2)
        play.show(None, 40)
        self.assertEqual((play.names(), play.fingers.let_go()), (["down", "up"] * 2, []))

    def test_a_click_is_complete_long_before_the_fingers_open(self):
        """Apps react when the button is let go. That came 0.3 seconds after the touch, or 0.6, and felt like lag."""
        play = Play().show(hand(), 20).show(hand(touch=0), 4)
        self.assertEqual(play.names(), ["down", "up"])
        self.assertEqual(play.show(hand(touch=0), 40).show(hand(), 5).names(), ["down", "up"])  # Holding still does nothing more.

    def test_a_drag_is_never_taken_for_a_double_click(self):
        play = Play().show(hand(), 20)
        pressed = []
        for step in range(40):
            before = len(play.names())
            play.show(hand(0.5 - 0.02 * max(0, step - 3), 0.38, touch=0))
            pressed += [play.now] * play.names()[before:].count("down")
        self.assertEqual(len(pressed), 2)
        self.assertGreater(pressed[1] - pressed[0], 0.5)  # The time in which Windows makes two clicks into a double-click.

    def test_the_pointer_never_moves_by_itself(self):
        for seed in range(25):
            random, play, at = np.random.default_rng(seed), Play().show(hand(), 12), np.array([0.5, 0.38])
            for turn in range(3):
                goal, steps = random.uniform((0.1, 0.15), (0.9, 0.78)), int(random.integers(4, 25))
                if (seed + turn) % 2:
                    play.show(None, int(random.integers(5, 25)))  # Lost, and back somewhere else.
                else:
                    for step in range(steps):
                        play.show(hand(*(at + (goal - at) * (step + 1) / steps)))
                at = goal
                play.show(hand(*at), 5)
                place = play.fingers.place.copy()
                for _ in range(30):
                    play.show(hand(*at) + np.append(random.normal(0, 0.8, 2), 0))
                np.testing.assert_allclose(play.fingers.place, place, atol=0.01)

    def test_a_short_loss_is_not_a_new_beginning(self):
        play = Play().show(hand(), 20)
        play.show(None, 12)
        self.assertEqual(play.fingers.mode, "none")
        play.did.clear()
        for step in range(5):
            play.show(hand(0.5 - 0.02 * step, 0.38))
        self.assertGreater(len([action for action in play.did if action[0] == "move"]), 2)  # It moves again almost at once.

    def test_the_pointer_stays_when_the_hand_comes_back_elsewhere(self):
        play = Play().show(hand(), 20)
        for step in range(8):
            play.show(hand(0.5 - 0.015 * step, 0.38))
        at = play.fingers.place.copy()
        play.show(None, 10).show(hand(0.6, 0.3), 10)
        np.testing.assert_allclose(play.fingers.place, at, atol=0.01)

    def test_the_middle_finger_on_the_thumb_right_clicks_once(self):
        two = (True, True, False, False)
        play = Play().show(hand(), 20).show(hand(out=two), 14).show(hand(out=two, touch=1), 6).show(hand(out=two), 3).show(hand(), 10)
        self.assertEqual(play.names(), ["right"])
        self.assertEqual(play.show(hand(touch=0), 3).show(hand(), 3).names(), ["right", "down", "up"])  # And then normal clicks again.

    def test_a_tap_with_an_open_middle_finger_is_a_normal_click(self):
        """On the recording it often opens while tapping. Before, that became a right click or nothing at all."""
        two = (True, True, False, False)
        for before in (1, 5, 20):
            play = Play().show(hand(), 20).show(hand(out=two), before).show(hand(out=two, touch=0), 3).show(hand(out=two), 3)
            self.assertEqual(play.names(), ["down", "up"], before)

    def test_taps_work_with_the_other_fingers_closed_and_the_thumb_near_the_middle_one(self):
        play = Play().show(hand(), 20)
        for _ in range(3):
            play.show(hand(touch=0), 2).show(hand(), 8)
        self.assertEqual(play.names(), ["down", "up"] * 3)

    def test_misread_fingers_do_not_throw_the_pointer(self):
        random, play = np.random.default_rng(3), Play().show(hand(), 20)
        places = []
        for number in range(120):
            points = hand() + np.append(random.normal(0, 0.9, 2), 0)
            if number % 9 == 4:
                points[5:9] += [random.choice([-30, 30]), 25, 0]  # The whole index finger, with its knuckle.
            if number % 23 == 11:
                points += [70, -50, 0]  # The whole hand.
            play.show(points)
            places.append(play.fingers.place.copy())
        self.assertLess(np.ptp(places, axis=0).max(), 0.012)
        self.assertEqual(play.names(), [])

    def test_a_tap_counts_when_the_thumb_is_near_the_closed_fingers(self):
        tap = hand(touch=0)
        tap[12] = tap[4] + [8, 12, 0]
        self.assertEqual(Play().show(hand(), 20).show(tap, 2).show(hand(), 4).names(), ["down", "up"])

    def test_closing_the_last_two_fingers_is_not_a_click(self):
        play, fist = Play().show(hand(), 20), hand(out=(False,) * 4)
        fist[4] = fist[8] + [10, 10, 0]
        for part in (0.4, 0.75, 1.0):
            play.show(hand() * (1 - part) + fist * part)
        self.assertEqual(play.show(fist, 10).show(hand(), 10).names(), [])

    def test_a_tap_leaves_the_pointer_where_it_was(self):
        play = Play().show(hand(), 25)
        at = play.fingers.place.copy()
        for part in (0.3, 0.7, 1.0, 1.0, 0.6, 0.2, 0.0):
            play.show(hand() * (1 - part) + hand(touch=0) * part)
        play.show(hand(), 25)
        self.assertEqual(play.names(), ["down", "up"])
        np.testing.assert_allclose(play.fingers.place, at, atol=0.012)

    def test_a_thumb_resting_on_the_curled_middle_finger_is_only_pointing(self):
        points = hand()
        points[4] = points[12] + [5, 5, 0]
        play = Play().show(points, 40)
        self.assertEqual((play.names(), play.fingers.mode), ([], "point"))

    def test_two_fingers_scroll_like_on_a_phone(self):
        play = Play().show(hand(), 20)
        at = play.fingers.place.copy()
        for step in range(30):
            play.show(hand(0.5, 0.4 - 0.008 * step, out=(True, True, False, False)))
        amounts = [action[1] for action in play.did if action[0] == "scroll"]
        self.assertTrue(amounts and all(amount < 0 for amount in amounts))  # Fingers up: the page goes up, so further down.
        np.testing.assert_allclose(play.fingers.place, at, atol=0.03)
        self.assertEqual(set(play.names()), {"scroll"})

    def test_a_closed_hand_does_nothing(self):
        play = Play().show(hand(), 20)
        play.did.clear()
        play.show(hand(out=(False,) * 4), 10).show(hand(0.3, 0.3, out=(False,) * 4, touch=0), 20)
        self.assertEqual(play.names(), [])
        np.testing.assert_allclose(play.fingers.place, [0.5, 0.5], atol=0.001)

    def test_a_hand_that_just_appeared_cannot_click(self):
        self.assertEqual(Play().show(hand(touch=0), 30).names(), [])


class CurveTests(unittest.TestCase):
    """The way between two pictures of the camera."""

    def ride(self, path, seconds=1.5):
        curve, shown, picture = hands.Curve(), [], 0.0
        for tick in range(int(seconds * 120)):
            now = tick / 120
            if now >= picture:
                then, h = now - hands.Curve.AHEAD, 1e-3  # The smoothed hand is this far behind.
                curve.aim(now, [path(then), 0.5], [(path(then + h) - path(then - h)) / 2 / h, 0])
                picture += 1 / 31
            shown.append(curve.where(now)[0][0])
        return np.array(shown)

    def test_an_even_movement_stays_even(self):
        steps = np.diff(self.ride(lambda t: 0.1 + 0.4 * t))[30:]
        self.assertLess(steps.std() / steps.mean(), 0.25)

    def test_a_stop_hardly_overshoots(self):
        way = self.ride(lambda t: 0.2 + 0.5 * (lambda s: 10 * s**3 - 15 * s**4 + 6 * s**5)(min(max((t - 0.4) / 0.3, 0), 1)))
        self.assertLess(way.max(), 0.725)
        self.assertAlmostEqual(way[-1], 0.7, delta=0.001)

    def test_it_rolls_out_when_no_picture_comes(self):
        curve = hands.Curve()
        curve.aim(0.0, [0.5, 0.5], [1.0, 0])
        curve.aim(0.03, [0.53, 0.5], [1.0, 0])
        self.assertLess(curve.where(1.0)[0][0], 0.6)
        self.assertLess(abs(curve.where(1.0)[1][0]), 0.001)


class FinderTests(unittest.TestCase):
    """How the two models are used. The models themselves are pretended: there is a hand at certain places, seen only from close by."""

    PICTURE = np.zeros((HIGH, WIDE, 3), np.uint8)

    def finder(self, *things, palms=()):
        """things: (points, how sure the second model is of them, how sure the third is). The third one's points are the same, or elsewhere if it isn't sure."""
        hands._before.clear()
        self.addCleanup(hands._before.clear)
        finder, self.things = hands.HandFinder.__new__(hands.HandFinder), list(things)
        finder._others = ThreadPoolExecutor(3)
        self.addCleanup(finder._others.shutdown)
        finder.forget()

        def look(image, area):
            for points, sure, _ in self.things:
                x, y, size, turn = hands.HandFinder._around(points)
                if np.hypot(area[0] - x, area[1] - y) < 0.17 * size and 0.7 < area[2] / size < 1.4 and abs(area[3] - turn) < 0.6:
                    return points.copy(), sure
            return hand(0.5, 0.5), 0.01

        def look_exactly(image, area):
            for points, _, sure in self.things:
                x, y, size, _ = hands.HandFinder._around(points)
                if np.hypot(area[0] - x, area[1] - y) < 0.35 * size:
                    return points[:, :2] + (2 if sure > 0.3 else 150), sure
            return np.zeros((21, 2)), 0.05
        finder._look, finder._look_exactly, finder._palms = look, look_exactly, lambda *_: list(palms)
        return finder

    def seen(self, finder, times=1):
        return [finder.find(self.PICTURE) for _ in range(times)]

    def place(self, points):
        return None if points is None else points[[5, 9, 13, 17], :2].mean(0)

    def test_finds_a_hand_that_the_first_model_does_not_know(self):
        found = self.seen(self.finder((hand(0.62, 0.35), 0.95, 0.7)), 150)
        self.assertIsNotNone(found[-1])

    def test_something_that_the_third_model_does_not_know_is_never_a_hand(self):
        """A dark chair scored up to 0.93 with the second model, and 0.2 with the third."""
        thing = hand(0.6, 0.55, size=90)
        finder = self.finder((thing, 0.93, 0.2))
        finder._last_area = hands.HandFinder._around(thing)
        self.assertFalse(any(points is not None for points in self.seen(finder, 60)))

    def test_leaves_something_else_for_the_real_hand(self):
        thing, real = hand(0.25, 0.55, size=100), hand(0.6, 0.35)
        finder = self.finder((thing, 0.9, 0.7))
        finder._last_area = hands.HandFinder._around(thing)
        self.assertIsNotNone(self.seen(finder, 3)[-1])
        self.things[:] = [(thing, 0.9, 0.15), (real, 0.99, 0.7)]
        found = self.seen(finder, 120)
        self.assertFalse(any(points is not None and self.place(points)[0] < 500 for points in found[hands.HandFinder.LASTS + 2:]))
        np.testing.assert_allclose(self.place(found[-1]), self.place(real), atol=4)

    def test_is_let_go_when_the_models_stop_agreeing(self):
        there = hand(0.5, 0.4)
        finder = self.finder((there, 0.95, 0.7))
        finder._last_area = hands.HandFinder._around(there)
        self.seen(finder, 5)
        self.things[:] = [(there, 0.9, 0.1)]
        found = [points is not None for points in self.seen(finder, 40)]
        self.assertTrue(all(found[:hands.HandFinder.LASTS - 2]))  # Fast hands are too blurred for a moment.
        self.assertFalse(any(found[hands.HandFinder.LASTS + 2:]))
        self.assertEqual(finder.dropped, 1)

    def test_a_fast_hand_is_taken_back_with_less_proof(self):
        finder = self.finder((hand(0.5, 0.4), 0.95, 0.7))
        finder._last_area = hands.HandFinder._around(hand(0.5, 0.4))
        self.seen(finder, 5)
        self.things.clear()
        self.assertIsNone(self.seen(finder, 4)[-1])
        self.things[:] = [(hand(0.52, 0.4), 0.9, 0.35)]
        self.assertIsNotNone(self.seen(finder, 8)[-1])

    def test_exact_points_are_faded_in(self):
        there = hand(0.5, 0.4)
        finder = self.finder((there, 0.95, 0.7))
        finder._last_area = hands.HandFinder._around(there)
        off = [float(np.abs(points[:, :2] - there[:, :2]).mean()) for points in self.seen(finder, 15)]
        self.assertAlmostEqual(off[-1], 2, delta=0.01)
        self.assertLess(max(np.abs(np.diff(off))), 0.8)

    def test_usual_places_are_looked_at_first(self):
        for x, y in ((0.42, 0.3), (0.5, 0.35), (0.6, 0.3)):
            found = self.seen(self.finder((hand(x, y, size=140), 0.95, 0.7)), 12)
            self.assertIsNotNone(found[-1], (x, y))

    def test_places_are_remembered_until_the_next_time(self):
        there = hand(0.8, 0.62)
        finder = self.finder((there, 0.95, 0.7))
        finder._last_area = hands.HandFinder._around(there)
        self.seen(finder, 2)
        finder.forget()  # Finger control was switched off and on.
        self.assertIsNotNone(self.seen(finder, 1)[0])

    def test_a_hand_that_moved_while_it_was_unseen_is_found_quickly(self):
        finder = self.finder()
        finder._last_area = hands.HandFinder._around(hand(0.5, 0.4))
        self.things[:] = [(hand(0.57, 0.33), 0.95, 0.7)]
        self.assertIsNotNone(self.seen(finder, 14)[-1])

    def test_a_huge_or_upside_down_thing_is_not_a_hand(self):
        for thing in (hand(0.6, 0.6, size=470), hand(0.7, 0.4) * [1, -1, 1] + [0, HIGH, 0]):
            finder = self.finder((thing, 0.95, 0.7))
            finder._last_area = hands.HandFinder._around(thing)
            self.assertFalse(any(points is not None for points in self.seen(finder, 20)))

    def test_a_blurred_hand_is_kept_for_a_while_but_not_forever(self):
        there = hand(0.5, 0.4)
        finder = self.finder((there, 0.95, 0.7))
        finder._last_area = hands.HandFinder._around(there)
        self.assertIsNotNone(self.seen(finder, 5)[-1])
        self.things[:] = [(there, 0.35, 0.2)]  # As in the recording of a real, quick hand in a dim room.
        kept = [points is not None for points in self.seen(finder, 25)]
        self.assertTrue(all(kept[:hands.HandFinder.PATIENCE]))
        self.assertFalse(any(kept[hands.HandFinder.PATIENCE + 1:]))

    def test_the_average_of_two_looks_is_used_only_if_they_agree(self):
        one, other = hand(0.5, 0.4), hand(0.51, 0.4)
        finder = self.finder((one, 0.9))
        finder._area = finder._last_area = hands.HandFinder._around(one)
        looks = iter([(other, 0.9), (one, 0.9)] * 5)
        finder._look = lambda image, area: next(looks)
        np.testing.assert_allclose(finder._follow_closely(None), (one + other) / 2, atol=0.01)
        far_off = iter([(hand(0.56, 0.4), 0.7), (one, 0.95)])
        finder._look = lambda image, area: next(far_off)
        result = finder._follow_closely(None)
        self.assertTrue(np.allclose(result, one) or np.allclose(result, hand(0.56, 0.4)))

    def test_a_dark_picture_uses_the_whole_range(self):
        from PIL import Image
        dark = Image.fromarray(np.random.default_rng(1).integers(10, 60, (224, 224, 3)).astype(np.uint8))
        spread = hands._contrast(dark)
        self.assertEqual((spread.shape, spread.dtype), ((224, 224, 3), np.float32))
        self.assertGreater(spread.max() - spread.min(), 0.95)


@unittest.skipUnless((Path(__file__).parent / "real_hand.json").exists(), "Needs a recording of your own hand")
class RealHandTests(unittest.TestCase):
    """What went wrong with a real hand: it shakes 2 to 4 pixels while moving, and its pictures arrive unevenly."""

    @classmethod
    def setUpClass(cls):
        """Plays the recording, which has only the positions of finger points, through the pointer the way it runs live."""
        data = json.loads((Path(__file__).parent / "real_hand.json").read_text(encoding="utf-8"))
        cls.taps, fingers, curve, index, way, cls.did = data["taps"], hands.Fingers(), hands.Curve(), 0, [], []
        frames = data["hand"]
        for now in np.arange(frames[0][0], frames[-1][0], 1 / 120):
            while index < len(frames) and frames[index][0] + 0.025 <= now:
                when, points = frames[index]
                index += 1
                if points is not None:
                    points = np.hstack([np.array(points).reshape(21, 2), np.zeros((21, 1))])
                for action in fingers.none(100 + when) if points is None else fingers.see(points, WIDE, HIGH, 100 + when):
                    if action[0] == "move":
                        curve.aim(now, action[1:3], action[3:5] if len(action) > 3 else None)
                    else:
                        cls.did.append((when, action[0]))
            way.append((now, *(curve.where(now)[0] * [2880, 1800] if curve._to else (1440, 900))))
        cls.way = np.array(way)

    def part(self, start, end):
        return self.way[(self.way[:, 0] >= start) & (self.way[:, 0] < end)][:, 1:]

    def test_a_hand_held_still_keeps_the_pointer_still(self):
        self.assertLess(np.ptp(self.part(10.3, 12.9), axis=0).max(), 12)  # Pixels, on a screen of 2880.

    def test_every_tap_is_one_click_and_nothing_else_is(self):
        clicks = [when for when, name in self.did if name == "down"]
        self.assertEqual(len(clicks), len(self.taps))
        for asked, clicked in zip(self.taps, clicks):
            self.assertLess(abs(clicked - asked), 0.12)
        self.assertEqual({name for _, name in self.did}, {"down", "up"})

    def test_a_tap_hardly_moves_the_pointer(self):
        moved = sorted(np.ptp(self.part(when - 0.1, when + 0.35), axis=0).max() for when in self.taps)
        self.assertLess(moved[3], 25)  # In the first and fourth, the hand was still on its way.

    def test_follows_smoothly(self):
        steps = np.diff(self.part(13.3, 25), axis=0)
        self.assertLess(np.percentile(np.abs(np.diff(steps, axis=0)).max(1), 99), 50)
        self.assertLess((np.sign(steps[1:, 0]) * np.sign(steps[:-1, 0]) < 0).sum() / 11.7, 6)  # Changes of direction a second.

    def test_the_pointer_goes_no_further_than_the_hand(self):
        random, fingers, curve, hands_way, pointer = np.random.default_rng(2), hands.Fingers(), hands.Curve(), [], []
        arrive, last = 100.0, None
        for number in range(260):
            arrive += random.choice([0.033, 0.033, 0.033, 0.012, 0.055, 0.09], p=[0.5, 0.15, 0.1, 0.05, 0.15, 0.05])
            x, y = 0.5 + 0.09 * np.sin(arrive * 2.2), 0.36 + 0.05 * np.sin(arrive * 1.7)
            points = hand(x, y, out=(True,) * 4) + np.append(random.normal(0, 2.5, 2), 0) + np.concatenate([random.normal(0, 2, (21, 2)), np.zeros((21, 1))], 1)
            for action in fingers.see(points, WIDE, HIGH, arrive):
                self.assertEqual(action[0], "move")
                curve.aim(arrive, action[1:3], action[3:5] if len(action) > 3 else None)
            if fingers.place is not None and number > 10:
                hands_way.append(fingers.place.copy())
                pointer += [curve.where(arrive + tick)[0] for tick in (0.0, 0.008, 0.016, 0.024)]
        length = lambda way: np.abs(np.diff(way, axis=0)).sum()
        self.assertLess(length(pointer), 1.35 * length(hands_way))
        self.assertLess(np.abs(np.diff(pointer, axis=0)).max(), 0.06)


@unittest.skipUnless((Path(__file__).parent / "real_taps.json").exists(), "Needs a recording of your own hand")
class RealTapTests(unittest.TestCase):
    """real_taps.json is a minute of single, quick and double taps. In the first version, 5 of them were missed, and there were 2 double clicks nobody made."""

    def play(self, change=lambda points: points):
        """How many taps of each kind counted, and when there was a click that nobody asked for."""
        data = json.loads((Path(__file__).parent / "real_taps.json").read_text(encoding="utf-8"))
        fingers, clicks = hands.Fingers(), []
        for when, points in data["hand"]:
            if points is not None:
                points = change(np.hstack([np.array(points).reshape(21, 2), np.zeros((21, 1))]))
            for action in fingers.none(100 + when) if points is None else fingers.see(points, WIDE, HIGH, 100 + when):
                self.assertNotEqual(action[0], "right")
                if action[0] == "down" and fingers.mode != "drag":
                    clicks.append(when)
        right = {}
        for when, times, kind in data["asked"]:
            right.setdefault(kind, []).append(sum(when - 0.1 < click < when + (1.1 if kind == "quick" else 1.6) for click in clicks) == times)
        return {kind: sum(those) for kind, those in right.items()}, [click for click in clicks if click < 15 or click > 51]

    def test_taps_count_and_nothing_else_does(self):
        right, wrong = self.play()
        self.assertEqual((right["quick"], right["double"]), (8, 4))
        self.assertGreaterEqual(right["tap"], 8)  # In the other two, the hand was half out of the picture, or gone.
        self.assertLessEqual(len(wrong), 1)  # In that one, thumb and finger really touched.

    def test_taps_count_however_the_hand_is_held(self):
        """Only 9 of 22 did when the thumb stayed close to the finger, and the button stayed pressed."""
        def tilted(points):  # The finger points towards the screen, so it looks shorter.
            return (points - points[0]) * [1, 0.6, 1] + points[0]

        def close(points):  # The thumb is never far from the finger.
            points[4] = points[8] + (points[4] - points[8]) * 0.55
            return points

        def apart(points):  # They touch, but not where the points are.
            way = points[4] - points[8]
            points[4] += way / max(np.linalg.norm(way), 1) * 0.14 * np.linalg.norm(points[9] - points[0])
            return points
        for change in (tilted, close, apart):
            right, wrong = self.play(change)
            self.assertGreaterEqual(sum(right.values()), 18, (change.__name__, right))
            self.assertLessEqual(len(wrong), 2, change.__name__)


@unittest.skipUnless((Path(__file__).parent / "real_curled.json").exists(), "Needs a recording of your own hand")
class RealCurledTapTests(unittest.TestCase):
    """real_curled.json: the user's daily way to tap. None of the nine taps with a still hand counted, because the curled finger looked like a fist."""

    def test_every_tap_counts(self):
        data = json.loads((Path(__file__).parent / "real_curled.json").read_text(encoding="utf-8"))
        fingers, clicks, resting = hands.Fingers(), [], []
        for when, points in data["hand"]:
            if points is not None:
                points = np.hstack([np.array(points).reshape(21, 2), np.zeros((21, 1))])
            for action in fingers.none(100 + when) if points is None else fingers.see(points, WIDE, HIGH, 100 + when):
                self.assertNotIn(action[0], ("right", "scroll"))
                if action[0] == "down" and fingers.mode != "drag":
                    clicks.append(when)
            resting.append(fingers.mode == "rest")
        self.assertEqual(sum(click < 36 for click in clicks), data["clicks"])
        late = [click for click in clicks if click > 37]
        self.assertEqual(len(late), len(data["taps"]))
        for tap, click in zip(data["taps"], late):
            self.assertLess(abs(click - tap), 0.2)
        self.assertLess(np.mean(resting), 0.05)  # The pointer stood still for half of the second part, because he saw a closed hand.


class FakeCamera:
    pictures, closed = [], 0

    def __init__(self):
        self.left = list(self.pictures)

    def picture(self, timeout=1.0):
        return self.left.pop(0) if self.left else None

    def close(self):
        FakeCamera.closed += 1


class ControlTests(unittest.TestCase):
    def run_control(self, pictures, points):
        FakeCamera.pictures, FakeCamera.closed = pictures, 0
        did, said = [], []
        finder = mock.Mock(find=mock.Mock(side_effect=points))
        with mock.patch.object(hands, "HandFinder", return_value=finder):
            control = hands.HandControl(said.append, SimpleNamespace(do=lambda *action: did.append(action)), FakeCamera)
            control.start()
            control._thread.join(5)
        return control, did, said

    def test_everything_is_let_go_and_closed_when_the_camera_stops(self):
        picture, clock = np.full((HIGH, WIDE, 3), 90, np.uint8), iter(np.arange(100, 900, 0.01))
        with mock.patch.object(hands.time, "perf_counter", lambda: next(clock)):
            control, did, said = self.run_control([picture] * 41, [hand()] * 30 + [hand(touch=0)] * 10)
        names = [action[0] for action in did if action[0] != "move"]
        self.assertEqual(names, ["down", "up"])
        self.assertEqual((control.on, control.points, FakeCamera.closed), (False, None, 1))
        self.assertIn("camera stopped", said[0])

    def test_a_covered_camera_is_reported(self):
        _, did, said = self.run_control([np.zeros((HIGH, WIDE, 3), np.uint8)] * 80, [None] * 80)
        self.assertEqual(did, [])
        self.assertIn("cover may be closed", said[0])

    def test_no_picture_is_an_error_and_closes_the_camera(self):
        with self.assertRaises(hands.CameraError):
            self.run_control([], [])
        self.assertEqual(FakeCamera.closed, 1)

    def test_the_pointer_glides_and_is_exact_before_a_click(self):
        did = []
        glide = hands.Glide(SimpleNamespace(do=lambda *action: did.append(action)))
        glide.do("move", 0.1, 0.1)
        time.sleep(0.05)
        glide.do("move", 0.9, 0.9)
        time.sleep(0.03)
        glide.do("down")
        glide.close()
        moves = [action for action in did if action[0] == "move"]
        self.assertGreater(len(moves), 2)
        self.assertEqual((did[-1], [round(float(v), 6) for v in did[-2][1:]]), (("down",), [0.9, 0.9]))


class DiaryTests(unittest.TestCase):
    def test_counts_what_happened(self):
        play, diary, now = Play(), hands.Diary(), 50.0
        for points in [hand()] * 60 + [None] * 20 + [hand()] * 30 + [hand(touch=0)] * 3 + [hand()] * 30:
            before, now = len(play.did), now + 0.04
            play.show(points)
            diary.note(now, 0.008, points, play.fingers, play.did[before:], 40)
        said = diary.summary(2)
        for part in ("25 pictures a second", "8 ms each", "light 40", "Hand seen 86%", "lost 1 times, longest 0.8 s", "refused 2 times", "1 clicks", "moved by itself 0 times"):
            self.assertIn(part, said)
        self.assertEqual(hands.Diary().summary(0), "")


class WhyTests(unittest.TestCase):
    def test_says_what_to_do_when_no_hand_is_seen(self):
        for place, seconds, light, expected in (((0.5, 0.5), 0.3, 80, "Looking"), ((0.5, 0.5), 3, 80, "Open your whole hand"), ((0.05, 0.5), 1, 80, "left the picture"), ((0.5, 0.95), 1, 80, "left the picture"),
                                                ((0.5, 0.5), 1, 15, "dark"), (None, 0.2, 80, "Looking")):
            self.assertIn(expected, hands._why(place, seconds, light))


class AskingTests(unittest.TestCase):
    def test_turning_it_on_and_off(self):
        control = mock.Mock(on=False, explained=False)
        user = SimpleNamespace(request="use my hands", read_outside_text=False, confirm=lambda what: True, hands=control)
        self.assertIn("Point to move", actions.run_tool("finger_control", {"on": True}, user))
        self.assertEqual(actions.run_tool("finger_control", {"on": True}, user), "OK: Finger control is on")
        control.start.side_effect = hands.CameraError("I can't find a camera")
        self.assertEqual(actions.run_tool("finger_control", {"on": True}, user), "FAILED: I can't find a camera")
        control.on = True
        actions.run_tool("finger_control", {"on": False}, user)
        control.stop.assert_called_once()

    def test_words_on_the_screen_cannot_turn_the_camera_on(self):
        user = SimpleNamespace(request="what does this page say", read_outside_text=True, confirm=lambda what: True, hands=mock.Mock(on=False))
        self.assertEqual(actions.run_tool("finger_control", {"on": True}, user), actions.BLOCKED)
        user.hands.start.assert_not_called()

    def test_the_ai_can_ask_for_it(self):
        self.assertEqual(quick.read_plan("fingers on"), ("steps", [("finger_control", {"on": True})]))
        self.assertIsNone(phrases.parse("she put her hand up"))


if __name__ == "__main__":
    unittest.main()
