"""Control the mouse with a hand in front of the camera.

Point with the index finger to move, and tap it with the thumb to click (hold to drag). With the middle finger up too,
moving scrolls and a tap right-clicks, as with two fingers on a touchpad. A closed hand does nothing, like lifting a mouse.

The camera is only on while this is on. Each picture is looked at on this PC and then forgotten.
"""
from __future__ import annotations

import ctypes
import math
import os
import re
import threading
import time

import numpy as np

from . import webcam
from .actions import ActionError, tool
from .settings import HANDS_DIR

PALM_MODEL = HANDS_DIR / "palm_detection_mediapipe_2023feb.onnx"
HAND_MODEL = HANDS_DIR / "handpose_estimation_mediapipe_2023feb.onnx"
EXACT_MODEL = HANDS_DIR / "rtmpose-m-distill-256x256.onnx"
WRIST, THUMB, INDEX, MIDDLE = 0, 4, 8, 12  # Points of a hand. The last three are fingertips.
LINES = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (5, 9), (9, 10), (10, 11), (11, 12), (9, 13), (13, 14), (14, 15), (15, 16),
         (13, 17), (0, 17), (17, 18), (18, 19), (19, 20)]
NOBODY = 90  # Seconds without a hand before the camera is turned off.


class CameraError(ActionError):
    """The message is shown and spoken to the user."""


# --- Finding a hand in a picture ---------------------------------------------

class HandFinder:
    """Three small models. The first finds palms anywhere, the second follows a hand and places 21 points on it. The third
    checks that it really is a hand, and places the points more exactly.

    The second is quick and knows a hand in any shape, but takes a dark chair for one now and then. The third never did: on a real
    hand it scored about 0.7, on other things under 0.25, or its points were somewhere else. So nothing counts as a hand until both
    agree, and if they stop agreeing for most of a second, it is let go. It also shakes only half as much.
    """
    STILL_HAND = 0.45  # How sure the second model must be of a hand that is being followed.
    BLURRED = 0.2  # Enough for a short while if the hand is where it should be. A quick hand is blurred, and other things score near 0.
    PATIENCE = 10  # For how many pictures.
    SMALLEST, LARGEST = 0.12, 0.9  # The size of a hand's area, in heights of the picture.
    CLEAR = 0.75  # So sure that it is worth remembering.
    LIKELY = 0.5  # So sure must the second model be before the third one is asked.
    PROVES, APART = 0.4, 0.3  # How sure the third must be, and how far apart the points of the two may be, in palms.
    LASTS = 20  # For so many pictures (0.7 seconds) a hand is still trusted without new proof, because a fast one is too blurred.
    BACK, HARDLY = 30, 0.18  # So many pictures after losing a hand, less proof will do for one of the same size, because it is probably moving fast.
    EXACT = 0.5  # From here on the points of the third model are used.
    TILTED = 1.95  # The most a hand can be turned from pointing up, about 110 degrees.
    # Where the hand lies, seen from the box around its palm: aside and down, how much larger, and turned. First as measured, then as usual.
    AIMS = ((-0.11, -0.25, 3.5, -0.17), (0.0, -0.5, 2.6, 0.0))

    def __init__(self):
        import onnxruntime
        from concurrent.futures import ThreadPoolExecutor

        def model(path, threads):
            options = onnxruntime.SessionOptions()
            options.intra_op_num_threads, options.log_severity_level = threads, 3
            options.add_session_config_entry("session.intra_op.allow_spinning", "0")  # Don't burn power between pictures.
            return onnxruntime.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])
        self._palm, self._hand, self._exact = model(PALM_MODEL, 2), model(HAND_MODEL, 2), model(EXACT_MODEL, 10 if (os.cpu_count() or 4) >= 16 else 6)
        spots = [((x + 0.5) / grid, (y + 0.5) / grid) for grid, each in ((24, 2), (12, 6)) for y in range(grid) for x in range(grid) for _ in range(each)]
        self._spots = np.array(spots, np.float32)
        self._others = ThreadPoolExecutor(6, "hand")
        self.forget()

    def forget(self) -> None:
        self._last_area, self._looks = None, 0  # Where the hand was last: middle x and y, size and turn, in pixels of the picture.
        self._memory = list(_before)  # Areas with a clear hand. It often comes back to the same places.
        self.dropped = 0  # How often something turned out not to be a hand.
        self._gone, self._size = 999, 1.0  # How many pictures ago a proven hand was seen, and its size.
        self._high = 720
        self._sure = 0.0  # Of the last points that were placed.
        self._lose()

    def _lose(self) -> None:
        self._area = None
        self._step = (0.0, 0.0)  # How far it moved between the last two pictures.
        self._unsure = 0  # For how many pictures it has been blurred.
        self._proof = 0  # How many pictures ago both models agreed.
        self._shift = None  # How far the exact points are from the quick ones, usually.
        self._share = 0.0  # How much of that is used. It changes slowly, so that the points don't jump.

    def find(self, picture: np.ndarray) -> np.ndarray | None:
        """The 21 points of a hand, as x, y and depth in pixels. None if there is no hand."""
        from PIL import Image
        high, wide = picture.shape[:2]
        image = Image.frombuffer("RGB", (wide, high), np.ascontiguousarray(picture), "raw", "RGB", 0, 1)  # Without copying it.
        self._high = high
        points = None
        self._gone += 1
        if self._area:
            x, y, size, _ = self._area
            exact = self._others.submit(self._look_exactly, image, (x + self._step[0] * 0.8, y + self._step[1] * 0.8 + 0.05 * size, size * 0.98))
            points, sure = self._follow_closely(image), self._sure
            if points is not None:
                points = self._agree(points, *exact.result())
                if self._proof > 4 and (other := self._search(image, points)) is not None:  # Perhaps the real hand is somewhere else.
                    self._lose()
                    points = other
                else:
                    self._sure = sure
            if points is None or self._proof > self.LASTS:
                self.dropped += points is not None
                self._lose()
                points = None
        if points is None:
            points = self._search(image)
        if points is None:
            return None
        x, y, size, turn = self._around(points)
        if self._sure >= self.STILL_HAND or self._last_area is None:
            self._last_area = x, y, size, turn
            if self._sure >= self.CLEAR and not self._proof:
                self._remember((x, y, size, turn))
        else:  # Blurred: believe where it is, but not that it suddenly has another size.
            size, turn = self._last_area[2:]
        if self._area:
            self._step = x - self._area[0], y - self._area[1]
        self._area, self._looks = (x, y, size, turn), 0
        if not self._proof:
            self._gone, self._size = 0, size
        return points

    def _agree(self, points, exact, sure: float) -> np.ndarray:
        """Compare the two models, and make the points more exact with the third one's."""
        palm = max(1.0, float(np.linalg.norm(points[0, :2] - points[9, :2])))
        apart = float(np.median(np.linalg.norm(exact - points[:, :2], axis=1))) / palm
        self._agreed = sure, apart
        self._proof = 0 if sure >= self.PROVES and apart < self.APART else self._proof + 1
        good = sure >= self.EXACT and apart < self.APART
        self._share += (0.34 if good else 0.2) * (float(good) - self._share)
        if good:
            shift = exact - points[:, :2]
            self._shift = shift if self._shift is None or self._share > 0.8 else self._shift + 0.5 * (shift - self._shift)
        if self._shift is not None:
            points = points.copy()
            points[:, :2] += self._shift * (1.0 if self._share > 0.95 else self._share)
        return points

    def _remember(self, area) -> None:
        """Keep a list of places, the latest first. A place that is on it already only moves to the front."""
        for number, old in enumerate(self._memory):
            if math.hypot(area[0] - old[0], area[1] - old[1]) < 0.2 * area[2] and abs(area[3] - old[3]) < 0.3:
                area = self._memory.pop(number)
                break
        self._memory = _before[:] = [area, *self._memory][:36]

    def _follow_closely(self, image):
        """Look where the hand should be by now, twice at the same time, and if that isn't clear, a little wider around where it was."""
        x, y, size, turn = self._area
        there = x + self._step[0] * 0.8, y + self._step[1] * 0.8
        other = self._others.submit(self._look, image, (*there, size * 1.12, turn + 0.12))
        looks = [self._look(image, (*there, size, turn)), other.result()]
        if max(sure for _, sure in looks) < self.STILL_HAND:  # Moved further than expected?
            points = self._best(image, [(x, y, size * 1.3, turn), *self._places_near((x, y, size, turn), self._unsure + 1, 5)])
            if points is not None and self._likely(points):
                self._unsure = 0
                return points
        looks = [(points, sure) for points, sure in looks if sure >= self.BLURRED and self._likely(points)]
        if not looks:
            return None
        best, self._sure = max(looks, key=lambda look: look[1])
        if self._sure >= self.STILL_HAND:
            self._unsure = 0
        else:
            self._unsure += 1
            if self._unsure > self.PATIENCE:
                return None
        same = [(points, sure) for points, sure in looks if sure > 0.6 * self._sure and np.linalg.norm((points - best)[:, :2], axis=1).mean() < 0.06 * size]
        return sum(points * sure for points, sure in same) / sum(sure for _, sure in same)

    def _likely(self, points) -> bool:
        """Can this be the hand of the last picture? Not if it is suddenly somewhere else, or much larger or smaller."""
        x, y, size, _ = self._around(points)
        return math.hypot(x - self._area[0], y - self._area[1]) < 0.8 * self._area[2] and 0.6 < size / self._area[2] < 1.6 and self._possible(points)

    def _possible(self, points) -> bool:
        """Can this be a hand that is held up?"""
        _, _, size, turn = self._around(points)
        return abs(turn) < self.TILTED and self.SMALLEST < size / self._high < self.LARGEST

    def _places_known(self, round_: int, many: int) -> list[tuple]:
        """Places where the hand was clear before, the latest first, and then places where hands usually are."""
        places = [*self._memory, *(tuple(part * self._high for part in area[:3]) + area[3:] for area in _USUAL)]
        latest = places[:6]  # One of these every time, and the others in turns.
        return [latest[(round_ - 1) % len(latest)], *(places[((round_ - 1) * (many - 1) + number) % len(places)] for number in range(many - 1))]

    @staticmethod
    def _places_near(area, round_: int, many: int) -> list[tuple]:
        """Areas around this one, in growing rings. Other ones every round."""
        x, y, size, turn = area
        ways = [_NEAR[((round_ - 1) * many + number) % len(_NEAR)] for number in range(many)]
        return [(x + aside * size, y + down * size, size * larger, turn + turned) for aside, down, larger, turned in ways]

    def _search(self, image, not_here=None):
        """Look for a hand at several places, different ones in every picture, until all have had their turn. Only returns a proven one."""
        self._looks += 1
        looks, last, (wide, high) = self._looks, self._last_area, image.size
        palms = self._others.submit(self._palms_somewhere, image, looks)
        areas = [last, *self._places_near(last, looks, 2), *self._places_known(looks, 2)] if last and not_here is None else self._places_known(looks, 5)
        # And anywhere, with a size that fits a hand half a metre away, or nearer or farther.
        size = (0.42, 0.33, 0.55)[looks // 24 % 3] * high
        across, down = math.ceil(wide / size / 0.3), math.ceil(high / size / 0.3)
        first = looks * 7919  # Spread out, so that no part of the picture has to wait for long.
        areas.append((((first % across) + 0.5) * wide / across, ((first // across % down) + 0.5) * high / down, size, (0.4, 1.0, -0.3, 0.0)[looks % 4]))
        areas += palms.result()[:2 + looks % 2]
        points = self._best(image, areas, not_here)
        if points is None:
            return None
        sure, (low, high_) = self._sure, (points[:, :2].min(0), points[:, :2].max(0))
        self._proof, self._shift, self._share = 1, None, 0.0
        points = self._agree(points, *self._look_exactly(image, (*(low + high_) / 2, float(max(high_ - low)) * 1.4)))
        proven, self._sure = self._proof == 0, sure
        if not proven and not_here is None and self._gone < self.BACK and sure >= self.CLEAR and self._agreed[0] > self.HARDLY and self._agreed[1] < 0.5:
            proven = 0.7 < self._around(points)[2] / self._size < 1.4
            self._proof = self.LASTS // 2
        return points if proven else None

    def _best(self, image, areas, not_here=None):
        """Look at all of these at the same time. The best one gets a second, better aimed look if it isn't sure yet."""
        seen = list(self._others.map(lambda area: self._look(image, area), areas))
        seen = [(points, sure) for points, sure in seen if self._possible(points) and (not_here is None or np.linalg.norm((points - not_here)[9, :2]) > 0.25 * self._area[2])]
        points, self._sure = max(seen, key=lambda look: look[1], default=(None, 0.0))
        for _ in range(2):
            if not 0.15 < self._sure < 0.9:
                break
            better, sure = self._look(image, self._around(points))
            if sure <= self._sure or not self._possible(better):
                break
            points, self._sure = better, sure
        return points if self._sure >= self.LIKELY else None

    def _palms_somewhere(self, image, looks: int) -> list[tuple]:
        """Areas to look at, according to the first model, in one large part of the picture."""
        wide, high = image.size
        side = (1.4, 1.0, 1.75)[looks % 3] * high
        x, y = (0.5, 0.3, 0.7)[looks // 3 % 3] * wide, 0.5 * high
        if self._last_area and looks % 4:
            x, y = self._last_area[:2]
        areas = []
        for middle, size, turn in self._palms(image, x - side / 2, y - side / 2, side):
            for aside, down, larger, turned in self.AIMS:
                areas.append((middle[0] + size * (aside * math.cos(turn) - down * math.sin(turn)), middle[1] + size * (aside * math.sin(turn) + down * math.cos(turn)), size * larger, turn + turned))
        return areas

    def _palms(self, image, left: float, top: float, side: float) -> list[tuple]:
        """Up to three places in a square part of the picture that may be a palm: middle, size and turn. The most likely comes first."""
        from PIL import Image
        part = image.crop((round(left), round(top), round(left + side), round(top + side))).resize((192, 192), Image.BILINEAR, reducing_gap=2.0)
        boxes, scores = self._palm.run(None, {"input_1": _contrast(part)[None]})
        found = []
        for best in np.argsort(-scores[0, :, 0])[:60]:
            if scores[0, best, 0] < -2.5 or len(found) == 3:  # Very doubtful, but the second model decides.
                break

            def place(values):
                return (values / 192 + self._spots[best]) * side + (left, top)
            box = boxes[0, best]
            middle, size = place(box[:2]), float(max(box[2:4])) / 192 * side
            if all(math.hypot(*(middle - other[0])) > 0.5 * size for other in found):
                found.append((middle, size, _upright(place(box[4:6]), place(box[8:10]))))
        return found

    def _look(self, image, area) -> tuple[np.ndarray, float]:
        """Place the points on the hand in this area. Also says how sure it is that there is one."""
        from PIL import Image
        x, y, size, turn = area
        across, down = size / 224 * math.cos(turn), size / 224 * math.sin(turn)
        steps = (across, -down, x - 112 * (across - down), down, across, y - 112 * (down + across))
        points, sure, *_ = self._hand.run(None, {"input_1": _contrast(image.transform((224, 224), Image.AFFINE, steps, Image.BILINEAR))[None]})
        u, v, depth = points.reshape(21, 3).T
        a, b, c, d, e, f = steps
        return np.stack([a * u + b * v + c, d * u + e * v + f, depth * size / 224], 1), float(sure[0, 0])

    def _look_exactly(self, image, area) -> tuple[np.ndarray, float]:
        """The same with the third model, in a square area: middle x and y, and size. It wants the picture as it is, dark or not."""
        from PIL import Image
        x, y, size = area
        part = image.transform((256, 256), Image.AFFINE, (size / 256, 0, x - size / 2, 0, size / 256, y - size / 2), Image.BILINEAR)
        seen = np.asarray(part)
        colours = np.stack([_COLOURS[channel][seen[:, :, channel]] for channel in range(3)])[None]
        across, down = self._exact.run(None, {self._exact.get_inputs()[0].name: colours})

        def peak(chart):  # Two values for each pixel. The middle of the peak is more exact than its highest value.
            near = np.clip(chart.argmax(1)[:, None] + np.arange(-4, 5), 0, chart.shape[1] - 1)
            weight = np.maximum(np.take_along_axis(chart, near, 1), 0) ** 2 + 1e-9
            return (near * weight).sum(1) / weight.sum(1) / 2
        sure = float(np.minimum(across[0].max(1), down[0].max(1)).mean())
        return np.stack([peak(across[0]), peak(down[0])], 1) * size / 256 + (x - size / 2, y - size / 2), sure

    @staticmethod
    def _around(points):
        """The area to look at in the next picture."""
        turn = _upright(points[0], (points[6] + points[14]) / 4 + points[10] / 2)
        firm = points[[0, 1, 2, 3, 5, 6, 9, 10, 13, 14, 17, 18], :2]
        axes = np.array([[math.cos(turn), math.sin(turn)], [-math.sin(turn), math.cos(turn)]])
        turned = firm @ axes.T
        low, high = turned.min(0), turned.max(0)
        middle = (low + high) / 2 - np.array([0, 0.1 * (high - low)[1]])
        x, y = middle @ axes
        return float(x), float(y), float(max(high - low)) * 2.0, turn


# How the third model wants its colours: red, green and blue, for each brightness from 0 to 255.
_COLOURS = ((np.arange(256)[None] - np.array([[123.675], [116.28], [103.53]])) / np.array([[58.395], [57.12], [57.375]])).astype(np.float32)


def _contrast(image) -> np.ndarray:
    """From 0 to 1 for the models, using the whole range, so that a hand in the dark looks like one in good light."""
    from PIL import ImageOps
    return np.asarray(ImageOps.autocontrast(image, cutoff=1), np.float32) / 255


# Where a real hand was in front of a laptop: across, down and size in heights of the picture, and turn. The most usual first.
_USUAL = [(0.72, 0.43, 0.51, 0.36), (0.84, 0.49, 0.4, 0.5), (0.7, 0.31, 0.5, 0.32), (0.92, 0.42, 0.4, 0.4), (0.27, 0.5, 0.57, 0.0), (1.1, 0.45, 0.62, 0.27), (0.6, 0.4, 0.4, 0.4),
          (0.52, 0.47, 0.64, 0.23), (0.91, 0.42, 0.54, 0.12), (1.3, 0.48, 0.52, 0.54), (1.08, 0.42, 0.4, 0.8), (0.66, 0.48, 0.59, 0.21), (0.81, 0.62, 0.5, 0.0), (0.45, 0.4, 0.4, 0.2),
          (0.57, 0.32, 0.62, 0.34), (0.88, 0.3, 0.38, 0.5), (0.37, 0.3, 0.53, 0.0), (0.86, 0.27, 0.56, 0.17), (1.05, 0.52, 0.4, 1.2), (0.37, 0.42, 0.55, 0.17), (1.17, 0.51, 0.58, 0.42),
          (0.25, 0.61, 0.55, -0.19), (0.51, 0.59, 0.5, 0.0), (0.74, 0.3, 0.32, 0.49), (0.82, 0.39, 0.3, 0.79), (1.32, 0.35, 0.42, 0.2), (0.3, 0.37, 0.4, 0.0), (0.96, 0.41, 0.56, 0.38),
          (0.85, 0.49, 0.59, -0.07), (0.4, 0.59, 0.49, 0.12), (1.45, 0.45, 0.5, -0.2), (0.66, 0.43, 0.42, 0.0)]
_before: list[tuple] = []  # Places where the hand was clear, also from the last time finger control was on.


def _rings():
    """Ways a hand may have moved since it was last seen: aside and down in parts of its area, its size, and how far it turned."""
    ways = [(0, 0, 1.25, 0), (0, 0, 1, 0.45), (0, 0, 1, -0.45), (0, 0, 0.8, 0)]
    for far, size, turned in ((0.25, 1.0, 0), (0.45, 1.1, 0.4), (0.45, 1.1, -0.4), (0.7, 1.1, 0), (0.7, 1.0, 0.8)):
        ways += [(far * math.cos(angle), far * math.sin(angle), size, turned) for angle in np.arange(8) * math.pi / 4 + far]
    return ways


_NEAR = _rings()


def _upright(wrist, knuckle) -> float:
    """How far the hand is turned from pointing straight up."""
    turn = math.pi / 2 - math.atan2(-(knuckle[1] - wrist[1]), knuckle[0] - wrist[0])
    return (turn + math.pi) % (2 * math.pi) - math.pi


# --- From fingers to mouse actions -------------------------------------------

class Smooth:
    """Where a finger is, without its shake: slow movements are smoothed a lot, fast ones hardly, so that they aren't late."""

    def __init__(self, calm=2.5, lively=2.7, pace=5.1):
        self.calm, self.lively, self.pace_cut = calm, lively, pace
        self.start(None, 0.0)

    def start(self, value, now: float) -> None:
        self.value, self.speed, self._when = value, np.zeros(2), now

    def __call__(self, value: np.ndarray, now: float) -> np.ndarray:
        """value is in palms. Returns the smoothed one, and keeps its speed in palms a second."""
        if self.value is None:
            self.start(value, now)
            return value
        gap = min(max(now - self._when, 0.012), 0.12)  # Two pictures can arrive almost at once, but were not taken so.

        def share(cutoff):
            return 1 / (1 + 1 / (2 * math.pi * cutoff * gap))
        self.speed = self.speed + share(self.pace_cut) * ((value - self.value) / gap * share(self.calm + 3) - self.speed)
        self.value = self.value + share(self.calm + self.lively * float(np.linalg.norm(self.speed))) * (value - self.value)
        self._when = now
        return self.value


class Fingers:
    """Turns the points of a hand into mouse actions. Knows nothing about cameras or the real mouse, so it can be tested.

    The tip of the index finger steers, because it is seen three times more exactly than the rest of the hand and moves the most.
    The pointer moves as with a touchpad: a slow finger moves it a little, for small things, and a quick one takes it across the
    screen. A finger that is held still doesn't move it at all. All of it was measured on a real hand.
    """
    GONE = 1.2  # Seconds without a hand until it counts as a new one.
    # Distance from thumb to fingertip, compared with the palm. In 29 recorded taps it went down to 0.01 to 0.11, but it depends on how
    # the hand is held: seen from another side, touching fingers can seem 0.3 apart, and open ones only that far. So the second number
    # of each pair is a part of how far apart they were just before, and the smaller one counts.
    TOUCH, NEAR = (0.2, 0.4), (0.36, 0.6)  # Really together, which counts at once, and near, which counts if it stays so for STAYS pictures.
    STAYS, BENDS = 3, 10  # And only if the finger bends, by so many degrees. In real taps it was 10 to 100.
    # In some hands the finger only bends a little for a tap, in others it curls right down to its knuckle: then the tip is 0.82 to 1.2 times as
    # far from the wrist as the knuckle is. In a fist it goes on into the palm. A curled finger on a hand that goes somewhere quickly
    # is a hand being closed to move it. SHOWN: under this, compared with the middle joint, the finger doesn't point any more.
    FIST, CURLED, HURRY, SHOWN = 0.78, 1.2, 3.0, 0.87
    RESTS = 9  # After so many pictures near the finger, the thumb isn't on its way to a tap.
    # A click is complete this soon after the touch, if the hand hardly moves, so that apps react at once. They wait for the button to be let
    # go, and real fingers stay together for a quarter of a second, or up to 0.6. If the hand then goes on, it is a drag, so the button
    # is pressed again. That has to wait until Windows no longer takes it for a double-click.
    CLICKS, CALM, AGAIN = 0.05, 0.16, 0.55
    OPEN, OPENS, DROPS = 0.5, 0.5, 0.7  # Open again: at the first at the latest, or this part of the way back after a tap and after dragging.
    STILL, MOVES = 0.07, 0.2  # Palms a second. Slower than the first, and the pointer stays. From the second on, it moves normally.
    SLOW, FAST = 0.35, 2.4  # Speeds of a careful and a quick finger.
    CAREFUL, FAR = 0.156, 0.5  # How much of the screen's width the pointer moves for one palm, when slow and when fast.
    TOGETHER = 0.2  # A finger that jumps this much farther than the hand, in palms, was misread. Then the hand counts.
    HIGH = 1.6  # How much wider than high the screen is.

    def __init__(self):
        self.mode = "none"  # For showing: none, rest, point, click, drag, scroll or right.
        self.place = None  # Where the pointer is, from 0 to 1 across and down.
        self._smooth, self._palm = Smooth(), None
        self._seen = self._lost = None
        self._back = -9.0
        self._released = self._pressed = self._scrolled = -9.0
        self._held = self._right_held = False  # Are the fingers together?
        self._button = False  # Is the mouse button pressed?
        self._opened, self._two_up, self._on_middle = 0, [], 0
        self._last = self._from = self._scroll_from = self._path = self._before = None
        self._kept = np.zeros(2)  # Movement of pictures in which the pointer was kept still.
        self._gliding = self._waiting = False
        self._knuckles = self._middle = self._around = None  # The four knuckles, their middle, and how they lie around it.
        self._past: list[tuple] = []  # The last moments: when, how far the thumb was from the finger, the pointer, and whether and how straight the finger was.
        self._near = None  # Where the pointer was before the thumb came near the finger, and how near it was in each picture since.
        self._bent = False  # Has the finger bent since then? In a tap it does.
        self._wide, self._lowest = 1.0, 0.0  # How far apart they were before the touch, and the nearest since.
        self._ways: list[tuple] = []  # Where the hand was in the last moments.
        self._where = None  # The middle of the knuckles in the last picture that had a hand.
        self._unseen = False  # Was the hand lost for a moment and is back at the same place? Perhaps in the middle of a tap.
        self._jumped = False  # Did the whole hand jump in the last picture?
        self._closed = 0  # For how many pictures the hand has been closed.
        self.almost = 0  # How often the thumb came near the finger without it becoming a click.

    def none(self, now: float) -> list[tuple]:
        """There is no hand in the picture."""
        self._lost = self._lost or now
        if now - self._lost < 0.15:
            return []  # Probably only for a moment.
        stop = [*self._halt(), *self.let_go()] if self.place is not None else []
        self.mode, self._scroll_from, self._right_held, self._two_up, self._knuckles, self._before = "none", None, False, [], None, None
        self.almost += self._near is not None
        self._near = None
        if now - self._lost > self.GONE:  # Then it counts as a new hand.
            self._seen = self._palm = None
        return stop

    def let_go(self) -> list[tuple]:
        """Never leave the mouse button pressed."""
        pressed, self._held, self._button = self._button, False, False
        return [("up",)] if pressed else []

    def see(self, points: np.ndarray, width: int, height: int, now: float) -> list[tuple]:
        palm, where = max(_far(points, 0, 9), 1.2 * _far(points, 5, 17), 1.0), points[[5, 9, 13, 17], :2].mean(0)
        if self._lost is None or now - self._lost > 0.15:
            self._back = now if self._lost or self._seen is None else self._back  # When it came into the picture.
            if self._lost:
                self._unseen = self.mode == "none" and now - self._lost < 0.45 and self._where is not None and np.linalg.norm(where - self._where) < 0.25 * palm
                if not self._unseen:
                    self._past.clear()
        self._lost, self._seen, self._where = None, self._seen or now, where
        self.place = np.array([0.5, 0.5]) if self.place is None else self.place
        self._palm = palm if self._palm is None else self._palm + 0.1 * (palm - self._palm)
        touch, touch_right = _far(points, THUMB, INDEX) / palm, _far(points, THUMB, MIDDLE) / palm
        out = [_far(points, tip, 0) > 1.12 * _far(points, tip - 2, 0) for tip in (8, 12, 16, 20)]
        bend = [_bend(points, knuckle) for knuckle in (5, 9, 13)]  # 180 is a straight finger. Index, middle and ring.
        firm = self._firm(points[[5, 9, 13, 17], :2])
        shown = _far(points, INDEX, 0) > self.SHOWN * _far(points, 6, 0)
        self._ways = [way for way in self._ways if now - way[0] < 0.12] + [(now, firm)]
        tip, along = self._steps(points)
        if now - self._seen < 0.1:  # A hand that only just appeared may be on its way somewhere else.
            self.mode = "rest"
            return []
        self._past = [moment for moment in self._past if now - moment[0] < 0.6]
        gaps = [moment[1] for moment in self._past]
        usual = float(np.percentile(gaps, 75)) if gaps else touch  # How far the thumb is from the finger while only pointing.

        # Thumb on the index finger: hold the button until it opens again.
        if self._held:
            self._lowest = min(self._lowest, touch)
            way = self._wide - self._lowest
            opens = min(self.OPEN, self._lowest + (self.DROPS if self.mode == "drag" else self.OPENS) * way)
            self._opened = self._opened + 1 if touch > opens else 0
            if self._opened >= 2 or touch > opens + 0.15:  # One picture may be a mistake.
                self._held, self._released, self.mode, self._waiting = False, now, "point", True
                self._past = [(now, touch, self.place.copy(), True, bend[0])]  # It is open now, so a second tap can follow at once.
                return [*self._halt(), *self.let_go()]
            if self.mode != "drag":
                if self._button and now - self._pressed >= self.CLICKS and np.linalg.norm(firm - self._from) < self.CALM * self._palm:
                    self._button = False
                    return [("up",)]
                if now - self._pressed < (0.22 if self._button else self.AGAIN) or touch > self._lowest + 0.35 * way or np.linalg.norm(firm - self._from) < (0.22 if self._button else 0.3) * self._palm:  # A tap, one that is just ending, or holding still.
                    return []
                self.mode, self._last, self._kept = "drag", None, np.zeros(2)
                if not self._button:
                    self._button = True
                    self._move(along, now)
                    way = (firm - self._from) / self._palm  # Make up for the way since the touch.
                    gain = self._gain(float(np.linalg.norm(way)) / (now - self._pressed))
                    self.place = np.clip(self.place + way * (-gain, gain * self.HIGH), 0, 1)
                    return [("down",), ("move", *self.place)]
            return self._move(along, now)
        # The thumb touches the finger. A hand that closes looks the same at first, but then the finger goes on, down to the palm.
        curl, (since, there) = _far(points, INDEX, 0) / _far(points, 5, 0), self._ways[0]
        fist = curl < self.FIST or curl < self.CURLED and now - since > 0.05 and np.linalg.norm(firm - there) / self._palm / (now - since) > self.HURRY
        recent = self._past[-15:]
        widest = sorted((moment[1] for moment in recent), reverse=True)[1 if len(recent) > 3 else 0] if recent else 0.0  # The highest may be misread.
        together, near = (min(most, part * widest) for most, part in (self.TOUCH, self.NEAR))
        near = max(near, self.TOUCH[0])
        really = widest > 0.45 or widest > 0.24 and np.median([moment[1] for moment in recent]) > 0.7 * widest  # Not a closed hand that is seen badly.
        opened = really and widest - touch > 0.1 and touch < 0.65 * widest and any(moment[3] for moment in recent[-9:])
        if (touch < near and opened or self._near and touch < self._near[1]) and not fist and now - self._released > 0.05 and (now - self._back > 0.1 or self._unseen):
            if self._near is None:
                self._near = self._before_the_tap(usual), near, together, widest, [], float(np.median([moment[4] for moment in recent])) - self.BENDS
            before, _, together, widest, gaps_near, straight = self._near
            gaps_near.append(touch)
            self._bent = len(gaps_near) > 1 and self._bent or bend[0] < straight
            stays = len(gaps_near) >= self.STAYS and np.ptp(gaps_near[-self.STAYS:]) < 0.12
            if len(gaps_near) > 1 and min(gaps_near) < together or stays and (self._bent or max(gaps_near[-self.STAYS:]) < self.TOUCH[0]):
                self._held = self._button = True
                self.mode, self._from, self._opened, self._pressed = "click", firm, 0, now
                self._wide, self._lowest = widest, min(gaps_near)
                self.place, self._near, self._gliding, self._last = before, None, False, None
                return [("move", *self.place), ("down",)]
            if len(gaps_near) < self.RESTS:
                return self._halt(False)
            self._past = [(now, touch, self.place.copy(), True, bend[0])]  # The thumb only rests there, so go on pointing.
        if self._near and self._unseen and not fist and touch > 0.75 * self._near[3] and now - self._back < 0.15:  # The hand was lost during a tap that is over now.
            self.place, self._near, self._unseen, self._gliding, self._last = self._near[0], None, False, False, None
            self._released, self.mode, self._waiting = now, "point", True
            self._past = [(now, touch, self.place.copy(), True, bend[0])]
            return [("move", *self.place), ("down",), ("up",)]
        self.almost += self._near is not None
        self._near, self._unseen = None, self._unseen and now - self._back < 0.15

        # Middle finger on the thumb, with the index finger up: right-click.
        if self._right_held:
            self._right_held = touch_right < self.OPEN
            return self._halt()
        self._past.append((now, touch, self.place.copy(), shown and touch > self.TOUCH[0], bend[0]))  # It has to point before it taps.
        # Two fingers up, the others closed. The middle finger is misread now and then, so most pictures have to agree.
        two_up = min(bend[:2]) > 150 and not out[2] and not out[3] and bend[2] < 125 and out[1] and touch_right > 0.6
        self._two_up = [*self._two_up, two_up][-12:]
        both_up = sum(self._two_up[:-1]) >= 9
        self._on_middle = self._on_middle + 1 if touch_right < 0.25 and touch > 0.6 and out[0] and bend[0] > 150 else 0
        if self._on_middle == 3 and both_up:
            self._right_held, self.mode = True, "right"
            before = self._before_the_tap(usual)
            self.place, self._gliding, self._last = before, False, None
            return [("move", *before), ("right",)]

        self._closed = 0 if shown else self._closed + 1
        if self._closed:
            if self._closed < 3 and self.mode == "point":  # Perhaps misread.
                return self._pause(along)
            self.mode, self._waiting = "rest", False  # A closed hand.
            return self._halt()
        # Two fingers up for a while: scroll.
        if sum(self._two_up) >= (6 if self.mode == "scroll" else 10):
            self.mode, tips = "scroll", float((points[INDEX, 1] + points[MIDDLE, 1]) / 2)
            if self._scroll_from is None:
                self._scroll_from = tips
            steps = int((tips - self._scroll_from) / palm * 26) if two_up else 0  # Of a sixth of a wheel step each. Like on a phone: the page follows.
            if steps:
                self._scroll_from += steps * palm / 26
                return [*self._halt(), ("scroll", steps * 20)]
            return self._halt()
        self._scroll_from = None
        if sum(self._two_up[-4:]) >= 3:  # Probably about to scroll.
            return self._pause(along)

        # The finger opens again after a tap, or the thumb is on its way to it: keep the pointer still.
        if self._waiting:
            settled = len(gaps) > 1 and abs(touch - gaps[-1]) < 0.09 and abs(touch - gaps[-2]) < 0.13
            if now - self._released < 0.4 and not (settled and now - self._released > 0.1):
                return self._halt()
            self._waiting = False
        alone = float(np.linalg.norm(tip - along)) / self._palm  # Does the tip move, but not the hand?
        if np.linalg.norm(self._smooth.speed) < 1.5 and len(gaps) > 3 and (touch < 0.8 * usual and max(gaps[-3:]) - touch > 0.16 or gaps[-1] - touch > 0.04 and alone > 0.04):
            return self._pause(along)
        self.mode = "point"
        # One picture in which the whole hand is somewhere else is a mistake. Two are a sudden movement.
        self._jumped = not self._jumped and float(np.linalg.norm(along / self._palm - self._smooth.speed * 0.033)) > 0.4 + 0.012 * float(np.linalg.norm(self._smooth.speed))
        if self._jumped and self._last is not None:
            return self._pause(along)
        return self._move(tip if alone < self.TOGETHER else along, now)

    def _steps(self, points) -> tuple[np.ndarray, np.ndarray]:
        """How far the fingertip has moved since the last picture, and how far most of the hand has."""
        before, self._before = self._before, points[:, :2].copy()
        if before is None:
            return np.zeros(2), np.zeros(2)
        moved = self._before - before
        return moved[INDEX], np.median(moved, 0)

    def _pause(self, along) -> list[tuple]:
        """Keep the pointer still for a picture or two that may be the start of a tap. If it isn't one, the way is made up for."""
        self._kept = self._kept + along
        return self._halt(False)

    def _firm(self, knuckles: np.ndarray) -> np.ndarray:
        """The middle of the knuckles. It moves the way most of them do, so one that is misread can't pull it along."""
        if self._knuckles is None:
            self._middle = knuckles.mean(0)
        else:
            self._middle = self._middle + np.median(knuckles - self._knuckles, 0)
            self._middle = self._middle + 0.12 * (np.median(knuckles - self._middle - self._around, 0))
        self._around = knuckles - self._middle if self._knuckles is None else self._around + 0.12 * (knuckles - self._middle - self._around)
        self._knuckles = knuckles
        return self._middle

    def _move(self, step, now: float) -> list[tuple]:
        """Move the pointer along with a point of the hand that went this far."""
        if self._last is None:
            self._path, self._kept = np.zeros(2), np.zeros(2)
            self._smooth.start(self._path, now)
            self._last = self._path
            return []
        # Added up in palms, so that it doesn't matter how near the hand is, or that its size is never measured exactly the same.
        self._path, self._kept = self._path + (step + self._kept) / self._palm, np.zeros(2)
        steady = self._smooth(self._path, now)
        step, self._last = steady - self._last, steady
        speed = float(np.linalg.norm(self._smooth.speed))
        gain = self._gain(speed)
        before = self.place
        self.place = np.clip(before + step * (-gain, gain * self.HIGH), 0, 1)  # Mirrored, so that it goes the way the hand does.
        if not gain:
            return self._halt(False)
        self._gliding = True
        going = np.where((self.place > 0) & (self.place < 1), self._smooth.speed * (-gain, gain * self.HIGH), 0.0)
        return [("move", *self.place, *going)]

    def _gain(self, speed: float) -> float:
        """Widths of the screen for one palm."""
        def rise(low, high, value):
            part = min(1.0, max(0.0, (value - low) / (high - low)))
            return part * part * (3 - 2 * part)
        quick = rise(math.log(self.SLOW), math.log(self.FAST), math.log(max(speed, 1e-3)))
        return (self.CAREFUL + (self.FAR - self.CAREFUL) * quick) * rise(self.STILL, self.MOVES, speed)

    def _halt(self, afresh: bool = True) -> list[tuple]:
        """Keep the pointer where it is. afresh: start anew when the finger moves again."""
        if afresh:
            self._last = None
        gliding, self._gliding = self._gliding, False
        return [("move", *self.place)] if gliding else []

    def _before_the_tap(self, usual: float) -> np.ndarray:
        """The pointer as it was when the thumb set off, because a tap moves the finger."""
        at = self.place
        for _, gap, place, *_ in reversed(self._past[-7:]):
            at = place
            if gap > 0.75 * usual:  # Further back, it may not have been where the user wanted yet.
                break
        return at.copy() if np.linalg.norm(at - self.place) < 0.12 else self.place.copy()


def _bend(points, knuckle: int) -> float:
    """The angle at the middle of a finger, in degrees. 180 is straight."""
    one, other = points[knuckle, :2] - points[knuckle + 1, :2], points[knuckle + 3, :2] - points[knuckle + 1, :2]
    size = float(np.linalg.norm(one) * np.linalg.norm(other))
    return math.degrees(math.acos(min(1.0, max(-1.0, float(one @ other) / size)))) if size else 180.0


def _far(points, one: int, other: int) -> float:
    """How far two points are apart in the picture. The depth is only a rough estimate, so it isn't used."""
    return float(np.linalg.norm(points[one, :2] - points[other, :2]))


class Mouse:
    """The real mouse."""

    def do(self, action: str, *values) -> None:
        user32 = ctypes.windll.user32
        if action == "move":
            x, y = (round(value * 65535) for value in values)
            user32.mouse_event(0x8001, x, y, 0, 0)  # To an exact place on the main screen.
        elif action == "scroll":
            user32.mouse_event(0x0800, 0, 0, ctypes.c_ulong(values[0]).value, 0)
        else:
            for flag in {"down": (0x0002,), "up": (0x0004,), "right": (0x0008, 0x0010)}[action]:
                user32.mouse_event(flag, 0, 0, 0, 0)


class Curve:
    """The pointer's way between two pictures of the camera: a smooth curve without corners.

    It takes a little longer than the time between two pictures, so that the pointer never waits for the next one. These values were
    chosen from thousands on a recording of a real hand: half the jerks of the ones before, without shooting past the goal more or
    stopping later. A damped spring was smoother still, but shot past the goal by a tenth."""
    AHEAD, GOES_ON = 0.013, 0.48  # Seconds that the smoothed hand is behind, and how much of its speed is left when the pointer is there.
    TAKES = 0.0394  # Seconds to get to a new place.

    def __init__(self):
        self._from = self._to = None  # Place and speed at both ends.
        self._start = 0.0

    def aim(self, now: float, place, speed=None) -> None:
        """A new picture: the hand was at place, moving with speed."""
        place = np.asarray(place, float)
        here = self.where(now) if self._to else (place, np.zeros(2))
        speed = np.zeros(2) if speed is None else np.asarray(speed, float)
        self._from, self._to, self._start = here, (np.clip(place + speed * self.AHEAD, 0, 1), speed * self.GOES_ON), now

    def where(self, now: float) -> tuple[np.ndarray, np.ndarray]:
        """Place and speed of the pointer."""
        long = self.TAKES
        s = (now - self._start) / long
        (p0, m0), (p1, m1) = self._from, self._to
        if s > 1:  # The next picture is late, so roll out.
            fade = 1 - math.exp(-(s - 1) * long / 0.015)
            return np.clip(p1 + m1 * 0.015 * fade, 0, 1), m1 * (1 - fade)
        place = (2 * s**3 - 3 * s * s + 1) * p0 + (s**3 - 2 * s * s + s) * long * m0 + (3 * s * s - 2 * s**3) * p1 + (s**3 - s * s) * long * m1
        speed = (6 * s * s - 6 * s) * (p0 - p1) / long + (3 * s * s - 4 * s + 1) * m0 + (3 * s * s - 2 * s) * m1
        return np.clip(place, 0, 1), speed


class Clock:
    """The camera takes pictures evenly, but they arrive a few milliseconds early or late. This tells when they were taken, so that
    an even movement of the hand stays even."""

    def __init__(self):
        self._at, self._every = None, 1 / 30

    def __call__(self, arrived: float) -> float:
        late = 0.0 if self._at is None else arrived - self._at - self._every
        if self._at is None or abs(late) > 0.02:  # The first one, or some are missing.
            self._at = arrived
        else:
            self._at += self._every + 0.1 * late
            self._every += 0.01 * late
        return self._at


class Glide:
    """Moves the real pointer along the curve, once for every time the screen is drawn."""

    def __init__(self, mouse):
        self._mouse, self._lock, self._moving, self._curve = mouse, threading.Lock(), threading.Event(), Curve()
        self._until, self._open = 0.0, True
        threading.Thread(target=self._run, daemon=True, name="glide").start()

    def do(self, action: str, *values) -> None:
        with self._lock:
            now = time.perf_counter()
            if action == "move":
                self._curve.aim(now, values[:2], values[2:4] if len(values) > 2 else None)
                self._stop_at, self._until = values[:2], now + 0.2
                self._moving.set()
                return
            if self._moving.is_set():  # Be exactly there before clicking.
                self._moving.clear()
                self._mouse.do("move", *self._stop_at)
                self._curve = Curve()
            self._mouse.do(action, *values)

    def _run(self) -> None:
        while self._open:
            if not self._moving.wait(0.5):
                continue
            began = time.perf_counter()
            if ctypes.windll.dwmapi.DwmFlush() or time.perf_counter() - began < 0.002:  # Waits until the screen has been drawn.
                time.sleep(0.005)
            with self._lock:
                now = time.perf_counter()
                if self._moving.is_set():
                    self._mouse.do("move", *self._curve.where(now)[0])
                    if now > self._until:
                        self._moving.clear()

    def close(self) -> None:
        self._open = False


# --- The camera --------------------------------------------------------------

_camera_name = None  # Looking for it takes a second, so only once.



def cameras() -> list[str]:
    """Names of the cameras that give normal pictures."""
    import av
    import av.logging
    old = av.logging.get_level()
    av.logging.set_level(av.logging.INFO)
    try:
        with av.logging.Capture() as lines:
            try:
                av.open("dummy", format="dshow", options={"list_devices": "true"})
            except Exception:
                pass  # It lists them and then stops, which counts as an error.
    finally:
        av.logging.set_level(old)
    said = "".join(line[2] for line in lines)
    names = re.findall(r'"([^"@]+)"\s*\((?:video|none)\)', said)
    return sorted(dict.fromkeys(names), key=lambda name: bool(re.search(r"\bIR\b|infrared|virtual|obs", name, re.I)))


class Camera:
    """Gives the newest picture. Older ones that nobody looked at are dropped, so nothing lags behind."""

    def __init__(self):
        import av
        global _camera_name
        if _camera_name is None:
            names = cameras()
            if not names or re.search(r"\bIR\b|infrared", names[0], re.I):
                raise CameraError("I can't find a camera")
            _camera_name = names[0]
        self.name, self._container = _camera_name, None
        for options in ({"video_size": "1280x720", "framerate": "30", "pixel_format": "nv12"}, {"video_size": "1280x720", "framerate": "30"},
                        {"video_size": "640x480", "framerate": "30"}, {}):
            try:
                self._container = av.open(f"video={self.name}", format="dshow", options={**options, "rtbufsize": "50M"})
                break
            except Exception:
                continue
        if self._container is None:
            _camera_name = None  # Perhaps there is another one now.
            raise CameraError("I can't use the camera. Another app may be using it")
        self.controls = webcam.Controls(self.name)
        self.controls.remember()
        self.controls.set("slow in the dark", 0)  # Otherwise it takes fewer pictures a second, which makes a hand late and blurred.
        self._newest, self._new, self._open = None, threading.Condition(), True
        self._came = self.when = 0.0  # When the newest picture arrived, and the one that was given last.
        self._reader = threading.Thread(target=self._read, daemon=True, name="camera")
        self._reader.start()

    def _read(self) -> None:
        try:
            for packet in self._container.demux(video=0):
                if not self._open:
                    break
                with self._new:
                    self._newest, self._came = packet, time.perf_counter()
                    self._new.notify()
        except Exception:
            pass  # Unplugged, or taken by another app. Whoever waits for a picture notices.

    def picture(self, timeout: float = 1.0) -> np.ndarray | None:
        with self._new:
            if self._newest is None:
                self._new.wait(timeout)
            packet, self._newest, self.when = self._newest, None, self._came
        if packet is None:
            return None
        frames = packet.decode()
        return frames[-1].to_ndarray(format="rgb24") if frames else None

    def close(self) -> None:
        self._open = False
        self._reader.join(2)
        self.controls.restore()
        self._container.close()


class Diary:
    """Keeps count of how finger control goes, so that it can be improved without a camera test. Only numbers, and only in memory."""

    def __init__(self):
        self.began = self.last = None
        self.pictures = self.seen = self.losses = self.taps = self.rights = self.resting = 0
        self.gap = self.longest = self.busy = self.light = 0.0
        self.places: list = []
        self.alone = self.almost = self.drags = 0
        self._mode = "none"

    def note(self, now, took, points, fingers, actions, light) -> None:
        self.began = self.began or now
        step, self.last = 0.0 if self.last is None else now - self.last, now
        if step > 5 or took > 5:  # The PC was asleep.
            self.began, step, took = self.began + step, 0.0, 0.0
        self.pictures += 1
        self.busy, self.light = self.busy + took, self.light + light
        if points is None:
            self.losses += self.gap == 0.0 and self.seen > 0
            self.gap += max(step, 0.001)
            self.longest = max(self.longest, self.gap if self.seen else 0.0)
            self.places.clear()
            return
        self.gap, self.seen, self.almost = 0.0, self.seen + 1, fingers.almost
        self.drags, self._mode = self.drags + (fingers.mode == "drag" != self._mode), fingers.mode
        self.resting += fingers.mode == "rest"
        self.taps += sum(action[0] == "down" for action in actions)
        self.rights += sum(action[0] == "right" for action in actions)
        if fingers.place is not None:  # Does the pointer go anywhere while the hand is still?
            self.places = [*self.places, (points[[5, 9, 13, 17], :2].mean(0), fingers.place.copy())][-10:]
            hand, pointer = (np.ptp([place[number] for place in self.places], axis=0).max() for number in (0, 1))
            if len(self.places) == 10 and hand < 10 and pointer > 0.04:
                self.alone += 1
                self.places.clear()

    def summary(self, dropped: int) -> str:
        if not self.pictures or self.last - self.began < 3:
            return ""
        seconds = self.last - self.began
        return (f"Finger control for {seconds:.0f} s: {self.pictures / seconds:.0f} pictures a second, {1000 * self.busy / self.pictures:.0f} ms each, light {self.light / self.pictures:.0f}. "
                f"Hand seen {self.seen / self.pictures:.0%}, lost {self.losses} times, longest {self.longest:.1f} s, something else refused {dropped} times. "
                f"{self.taps} clicks, {self.drags} of them drags, {self.almost} almost, {self.rights} right clicks, closed hand {self.resting / max(1, self.seen):.0%}, pointer moved by itself {self.alone} times.")


class HandControl:
    """Runs in the background from start() until stop(), or until no hand was seen for a while."""

    def __init__(self, stopped=lambda reason: None, mouse=None, camera=Camera):
        self._stopped, self._mouse, self._make_camera = stopped, mouse or Mouse(), camera
        self._running, self._thread = threading.Event(), None
        self.points, self.mode, self.explained = None, "none", False  # The first two are for showing what it sees.
        self.light, self.why = 100.0, ""  # How bright the picture is, up to 255, and why no hand is seen.
        self.report = ""  # How it went the last time, in numbers.

    @property
    def on(self) -> bool:
        return self._running.is_set()

    def start(self) -> None:
        if self.on:
            return
        finder, camera = HandFinder(), self._make_camera()
        try:
            picture = next((p for p in (camera.picture(3) for _ in range(8)) if p is not None), None)
            if picture is None:
                raise CameraError("The camera isn't giving a picture. Another app may be using it")
        except CameraError:
            camera.close()
            raise
        self._running.set()
        self._thread = threading.Thread(target=self._run, args=(finder, camera), daemon=True, name="hands")
        self._thread.start()

    def stop(self) -> None:
        self._running.clear()
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(3)

    def _run(self, finder, camera) -> None:
        fingers, mouse, last_hand, dark, missing, reason, last_place = Fingers(), Glide(self._mouse), time.perf_counter(), 0, 0, "", None
        diary, clock, low = Diary(), Clock(), 0.0
        controls = getattr(camera, "controls", None)
        light = webcam.Light(controls) if controls else None
        try:
            while self.on:
                picture = camera.picture()
                now = time.perf_counter()
                if picture is None:
                    missing += 1
                    if missing > 4:
                        reason = "The camera stopped, so finger control is off"
                        break
                    continue
                missing, taken = 0, clock(getattr(camera, "when", now))
                points = finder.find(picture)
                if light:
                    light.look(picture, points, now)
                high, wide = picture.shape[:2]
                self.light += 0.1 * (float(picture[::16, ::16].mean()) - self.light)
                if points is None:
                    actions = fingers.none(taken)
                    self.why = _why(last_place, now - last_hand, self.light)
                    dark = dark + 1 if picture[::16, ::16].mean() < 6 else 0
                    if dark > 60:
                        reason = "The camera only sees black. Its cover may be closed, so I turned finger control off"
                        break
                    if now - last_hand > NOBODY:
                        reason = "I didn't see a hand for a while, so I turned the camera off"
                        break
                else:
                    last_hand, dark = now, 0
                    low = 0.8 * low + 0.2 * (points[0, 1] > 0.985 * high)  # The camera sees only a part of it, so it is about to get lost.
                    self.why = "Raise your hand a little" if low > 0.6 else ""
                    last_place = points[[5, 9, 13, 17], :2].mean(0) / (wide, high)
                    actions = fingers.see(points, wide, high, taken)
                for action in actions:
                    mouse.do(*action)
                self.mode = fingers.mode
                diary.note(now, time.perf_counter() - now, points, fingers, actions, self.light)
                self.points = None if points is None else np.stack([1 - points[:, 0] / wide, points[:, 1] / high], 1)
        except Exception as error:
            reason = f"Finger control stopped: {error}"
        finally:
            for action in fingers.let_go():
                mouse.do(*action)
            mouse.close()
            self.report = diary.summary(finder.dropped)
            self._running.clear()
            self.points, self.mode = None, "none"
            camera.close()
        if reason:
            self._stopped(reason)


def _why(last_place, seconds: float, light: float) -> str:
    """What the user can do about it when no hand is seen."""
    if light < 28:
        return "Too dark. Turn on a lamp"
    if last_place is not None and seconds < 6 and not (0.13 < last_place[0] < 0.87 and 0.13 < last_place[1] < 0.85):
        return "Your hand left the picture"
    return "Looking for your hand" if seconds < 1.5 else "Open your whole hand a moment"


@tool("Turn finger control on or off: moving the mouse with a hand in front of the camera.",
      {"on": {"type": "boolean", "description": "true for on, false for off"}})
def finger_control(ctx, on):
    if not on:
        was_on = ctx.hands.on
        ctx.hands.stop()
        return "Finger control and the camera are off" if was_on else "Finger control is already off"
    if ctx.hands.on:
        return "Finger control is already on"
    ctx.hands.start()
    if ctx.hands.explained:
        return "Finger control is on"
    ctx.hands.explained = True
    return "Finger control is on. Point to move, and tap your finger with your thumb to click"
