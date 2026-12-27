"""Knows commands again by their sound, in the user's own voice.

When the ears write down nonsense, it is other nonsense each time, but the sound stays nearly the same. So for each common command a few patterns are kept of how it sounded
when it was surely that command. A new sound is laid over them, slower or quicker where needed, and has to fit from beginning to end: "volume fifteen" fits "volume fifty"
nearly everywhere, so it is the worst part that counts. A pattern is what the ear for English makes of the sound, made smaller. It can't be played, and stays on this PC, locked
for this Windows account.
"""
from __future__ import annotations

import io
import json
import re
import threading
import time
from pathlib import Path

import numpy as np

from .settings import APP_DIR

FILE = APP_DIR / "my voice patterns.dat"
FORM = Path(__file__).with_name("sounds.npz")  # What is left out to make them smaller. Worked out from computer voices.
EACH, MOST = 5, 90  # Patterns of one command, and commands.
# How far it may be from the pattern, how much further the next command has to be, and how badly the worst part may fit. One of them is enough. In 150 other sentences, with noise and
# echo and at another speed, nothing came through.
LIMITS = ((0.4, 1.15, 0.55), (0.4, 1.5, 0.75))
CAREFUL = ((0.3, 1.3, 0.45), (0.33, 1.6, 0.6))  # For those that sound alike, and while there are only a few commands to compare with.
STRICT = CAREFUL[:1]  # Against words that make a command by themselves.
AGREES = (*LIMITS, (0.45, 1.05, 0.65))  # If the letters look like the same command.
FEW = 8
_ALIKE = re.compile(r"\b(?:volume|brightness|scroll|next|previous|up|down)\b")


def smaller(frames: np.ndarray) -> np.ndarray | None:
    """What the ear for English made of a sound, 50 times a second and with 1280 numbers each, as a pattern."""
    global _form
    if _form is None:
        with np.load(FORM) as kept:
            _form = kept["mean"].astype(np.float32), kept["axes"].astype(np.float32)
    pairs = len(frames) // 2
    if pairs < 6:
        return None
    small = (frames[:pairs * 2].reshape(pairs, 2, -1).astype(np.float32).mean(axis=1) - _form[0]) @ _form[1]
    return (small / np.maximum(np.linalg.norm(small, axis=1, keepdims=True), 1e-6)).astype(np.float16)


_form = None


def distances(sound: np.ndarray, patterns: list[np.ndarray]) -> np.ndarray:
    """How far a sound is from each pattern, if both are stretched so that they fit best. 0 is the same."""
    lengths = np.array([len(one) for one in patterns])
    longest = lengths.max()
    wide = np.zeros((len(patterns), longest, sound.shape[1]), np.float32)
    for number, one in enumerate(patterns):
        wide[number, :len(one)] = one
    costs = 1 - np.einsum("ad,tbd->abt", sound.astype(np.float32), wide)
    sums = np.full((longest + 1, len(patterns)), np.inf, np.float32)
    sums[0] = 0
    for cost in costs:
        new = np.full_like(sums, np.inf)
        best, before = np.minimum(sums[:-1] + 2 * cost, sums[1:] + cost), new[0]
        for at in range(longest):
            before = np.minimum(best[at], before + cost[at])
            new[at + 1] = before
        sums = new
    return sums[lengths, np.arange(len(patterns))] / (len(sound) + lengths)


def worst_part(sound: np.ndarray, pattern: np.ndarray, parts: int = 4) -> float:
    """How badly the worst sixth of a second fits, where the two were laid over each other best."""
    cost = 1 - sound.astype(np.float32) @ pattern.astype(np.float32).T
    rows, columns = cost.shape
    sums = np.full((rows + 1, columns + 1), np.inf)
    sums[0, 0] = 0
    for a in range(rows):
        for b in range(columns):
            sums[a + 1, b + 1] = min(sums[a, b] + 2 * cost[a, b], sums[a, b + 1] + cost[a, b], sums[a + 1, b] + cost[a, b])
    a, b, way = rows, columns, []
    while a and b:
        way.append(cost[a - 1, b - 1])
        a, b = min(((a - 1, b - 1), (a - 1, b), (a, b - 1)), key=lambda step: sums[step])
    return float(np.convolve(way, np.ones(parts) / parts, "valid").max()) if len(way) >= parts else float(max(way))


class Sounds:
    def __init__(self, file: Path | None = None, clock=lambda: time.monotonic()):
        self._file, self._clock, self._lock, self._last, self._timer = file or FILE, clock, threading.Lock(), None, None
        self._kept: dict[str, list[np.ndarray]] = {}  # The commands, the one that was used last at the end.
        try:
            self._load()
        except Exception:  # There is none yet, or it belongs to another account.
            self._kept = {}

    def __len__(self) -> int:
        return len(self._kept)

    def learn(self, command: str, pattern: np.ndarray | None) -> None:
        """It surely was this command. If there are enough patterns of it, the one that is most like another one goes."""
        if pattern is None or not 6 <= len(pattern) <= 150:
            return
        with self._lock:
            ours = [*self._kept.pop(command, []), pattern]
            if len(ours) > EACH:
                near = [min(distances(one, [other for other in ours if other is not one])) for one in ours[:-1]]
                ours.pop(int(np.argmin(near)))
            self._kept[command] = ours
            while len(self._kept) > MOST:
                self._kept.pop(next(iter(self._kept)))
        self._save_soon()

    def match(self, pattern: np.ndarray | None, letters: str = "", strictly: bool = False) -> str:
        """The command that sounds like this, or "" if none surely does. letters: the command that the written words are nearest to."""
        with self._lock:
            kept = [(command, one) for command, patterns in self._kept.items() for one in patterns if pattern is not None and 0.55 < len(one) / len(pattern) < 1.8]
            others = len(self._kept)
        if not kept:
            return ""
        far = distances(pattern, [one for _, one in kept])
        at = int(np.argmin(far))
        command, best = kept[at][0], float(far[at])
        next_best = min((float(one) for one, (other, _) in zip(far, kept) if other != command), default=1.0)
        limits = STRICT if strictly else CAREFUL if others < FEW or _ALIKE.search(command) and command != letters else AGREES if command == letters else LIMITS
        if not any(best <= fit and next_best >= lead * best for fit, lead, _ in limits):
            return ""
        part = worst_part(pattern, kept[at][1])
        if not any(best <= fit and next_best >= lead * best and part <= worst for fit, lead, worst in limits):
            return ""
        self._last = self._clock(), command, kept[at][1]
        return command

    def same(self, one: np.ndarray | None, other: np.ndarray | None) -> bool:
        """Was the same thing said twice?"""
        return one is not None and other is not None and 0.55 < len(one) / len(other) < 1.8 and float(distances(one, [other])[0]) <= LIMITS[0][0] and worst_part(one, other) <= LIMITS[0][2]

    def was_wrong(self) -> None:
        """What was just taken for a command was another one. That pattern goes."""
        (when, command, pattern), self._last = self._last or (-1e9, "", None), None
        if self._clock() - when > 12:
            return
        with self._lock:
            left = [one for one in self._kept.get(command, []) if one is not pattern]
            if left:
                self._kept[command] = left
            else:
                self._kept.pop(command, None)
        self._save_soon()

    # --- On the disk ---

    def _load(self) -> None:
        import win32crypt
        _, data = win32crypt.CryptUnprotectData(self._file.read_bytes(), None, None, None, 0)
        with np.load(io.BytesIO(data), allow_pickle=False) as kept:
            names = json.loads(bytes(kept["names"]).decode("utf-8"))
            for number, command in enumerate(names):
                self._kept.setdefault(command, []).append(kept[f"p{number}"])

    def _save_soon(self) -> None:
        if self._timer is None or not self._timer.is_alive():
            self._timer = threading.Timer(4, self.save)
            self._timer.daemon = True
            self._timer.start()

    def save(self) -> None:
        import win32crypt
        with self._lock:
            kept = [(command, one) for command, patterns in self._kept.items() for one in patterns]
        data = io.BytesIO()
        np.savez_compressed(data, names=np.frombuffer(json.dumps([command for command, _ in kept]).encode("utf-8"), np.uint8), **{f"p{number}": one for number, (_, one) in enumerate(kept)})
        try:
            self._file.write_bytes(win32crypt.CryptProtectData(data.getvalue(), "Jarvis", None, None, None, 0))
        except OSError:
            pass  # He still knows them until he is closed.
