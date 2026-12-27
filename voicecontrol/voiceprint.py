"""Tells the owner's voice apart from other voices.

A small model turns speech into 256 numbers that describe the voice, not the words.
Voices are compared by how closely those numbers point the same way (1 = identical).
No audio is stored. The learned numbers are encrypted for this Windows account.

The same person sounds different in another language: a voice learned in English scored only 0.32 to 0.42 in Telugu. So the
Telugu voice is learned as well, and a command may match either.
"""
from __future__ import annotations

import json
import time

import numpy as np

from .settings import VOICE_MODEL, VOICE_PROFILE
from .speech import RATE, speech_only

LOWEST, HIGHEST = 0.33, 0.45  # Limits for the automatic threshold. Strangers rarely pass 0.30.
MARGIN = 0.12  # How far below the owner's own weakest sample a command may score.
ROUGHLY = 0.30  # Enough for harmless commands in Telugu, as long as the voice was only learned in English.
SAME_PERSON = 0.18  # The least the Telugu voice has to score with the English one.
# Right after a sure match, a command may score a little less, if it sounds like that one: 0.43 of 0.44 was once ignored. In tests with computer
# voices, two commands of the same voice were this alike in 9 of 10 cases, and those of different voices never, also in a room full of people.
JUST_NOW, ALIKE, NEARLY = 120, 0.45, 0.12
SHORT, SHORT_ALLOWANCE = 1.0, 0.08  # Under a second of speech, even the owner scores lower.


def _mel_filters(bins=80, size=512, low=20.0) -> np.ndarray:
    def mel(hz):
        return 1127.0 * np.log1p(np.asarray(hz) / 700.0)
    points = mel(np.arange(size // 2) * RATE / size)[None, :]
    edges = np.linspace(mel(low), mel(RATE / 2), bins + 2)
    left, middle, right = edges[:-2, None], edges[1:-1, None], edges[2:, None]
    return np.maximum(0, np.minimum((points - left) / (middle - left), (right - points) / (right - middle)))


_FILTERS = _mel_filters()
_WINDOW = np.hamming(400)


def features(audio: np.ndarray) -> np.ndarray:
    """Log mel energies computed the way the model was trained (Kaldi fbank, 25 ms every 10 ms)."""
    samples = audio.astype(np.float64)
    if len(samples) < 400:
        samples = np.pad(samples, (0, 400 - len(samples)))
    frames = np.lib.stride_tricks.sliding_window_view(samples, 400)[::160].copy()
    frames -= frames.mean(axis=1, keepdims=True)
    frames[:, 1:] -= 0.97 * frames[:, :-1].copy()
    frames[:, 0] *= 0.03
    power = np.abs(np.fft.rfft(frames * _WINDOW, 512)[:, :256]) ** 2
    energies = np.log(np.maximum(power @ _FILTERS.T, np.finfo(np.float32).eps))
    return (energies - energies.mean(axis=0)).astype(np.float32)


class VoiceMatcher:
    def __init__(self, threshold: float | None = None):
        import onnxruntime
        if not VOICE_MODEL.exists():
            raise RuntimeError("The voice-matching model isn't installed. Run install.py first.")
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = 2
        self._model = onnxruntime.InferenceSession(str(VOICE_MODEL), options, providers=["CPUExecutionProvider"])
        self._input = self._model.get_inputs()[0].name
        self._fixed_threshold = threshold
        self.voice: np.ndarray | None = None
        self.threshold = LOWEST
        self._heard: list[tuple[float, np.ndarray]] = []  # The last commands that were surely the owner's: when, and how they sounded.
        self.telugu: tuple[np.ndarray, float] | None = None  # The voice in Telugu, and its own threshold.
        self._load()

    @property
    def learned(self) -> bool:
        return self.voice is not None

    def describe(self, audio: np.ndarray) -> np.ndarray | None:
        """The numbers for the voice in a recording, or None if there is too little speech."""
        speech = speech_only(audio)
        if len(speech) < 0.3 * RATE:
            return None
        numbers = self._model.run(None, {self._input: features(speech[:10 * RATE])[None]})[0][0]
        return numbers / np.linalg.norm(numbers)

    def touch(self) -> None:
        """Bring it back into memory."""
        self._model.run(None, {self._input: np.zeros((1, 100, 80), np.float32)})

    def score(self, audio: np.ndarray) -> float:
        """How well it matches the voice, in the language that fits best. It has to reach threshold in both."""
        return self._score_of(self.describe(audio))

    def _score_of(self, numbers) -> float:
        if numbers is None or self.voice is None:
            return 0.0
        found = float(numbers @ self.voice)
        if self.telugu:
            found = max(found, float(numbers @ self.telugu[0]) - self.telugu[1] + self.threshold)
        return found

    def is_owner(self, audio: np.ndarray) -> tuple[bool, float]:
        numbers, needed = self.describe(audio), self.needed(audio)
        score, now = self._score_of(numbers), time.monotonic()
        if score >= needed:
            self._heard = [*self._heard, (now, numbers)][-2:]
            return True, score
        lately = [heard for when, heard in self._heard if now - when < JUST_NOW]
        return bool(numbers is not None and lately and score >= needed - NEARLY and max(float(numbers @ heard) for heard in lately) >= ALIKE), score

    def needed(self, audio: np.ndarray) -> float:
        """The score a recording must reach. Never below 0.30."""
        if len(speech_only(audio)) >= SHORT * RATE:
            return self.threshold
        return max(min(0.30, self.threshold), self.threshold - SHORT_ALLOWANCE)

    def _voice_in(self, recordings) -> tuple[np.ndarray, float, list[float]]:
        """The voice in several recordings, the threshold for it, and how well each recording matches the others."""
        numbers = [n for n in map(self.describe, recordings) if n is not None]
        if len(numbers) < 4:
            raise ValueError("There wasn't enough speech to learn from.")
        total = np.sum(numbers, axis=0)
        scores = [float(n @ (total - n) / np.linalg.norm(total - n)) for n in numbers]
        pairs = (np.array(numbers) @ np.array(numbers).T)[np.triu_indices(len(numbers), 1)]
        if np.median(pairs) < 0.35:
            raise ValueError("Those recordings didn't sound like the same person.")
        return total / np.linalg.norm(total), self._fixed_threshold or float(np.clip(min(scores) - MARGIN, LOWEST, HIGHEST)), scores

    def learn(self, recordings: list[np.ndarray] | None, telugu: list[np.ndarray] | None = None) -> list[float]:
        """Learn a voice from several recordings, or only add how it sounds in Telugu. Returns how well each one matches the others."""
        voice, threshold, scores = self._voice_in(recordings) if recordings else (self.voice, self.threshold, [])
        added = self.telugu if not recordings else None
        if telugu:
            also, its, more = self._voice_in(telugu)
            if float(also @ voice) < SAME_PERSON:
                raise ValueError("Your Telugu didn't sound like the same person as your English.")
            added, scores = (also, its), scores + more
        self.voice, self.threshold, self.telugu = voice, threshold, added
        self._save()
        return scores

    def _save(self) -> None:
        import win32crypt
        data = {"voice": self.voice.tolist(), "threshold": self.threshold}
        if self.telugu:
            data["telugu"] = {"voice": self.telugu[0].tolist(), "threshold": self.telugu[1]}
        VOICE_PROFILE.write_bytes(win32crypt.CryptProtectData(json.dumps(data).encode(), "VoiceControl", None, None, None, 0))

    def _load(self) -> None:
        import win32crypt
        if not VOICE_PROFILE.exists():
            return
        try:
            data = json.loads(win32crypt.CryptUnprotectData(VOICE_PROFILE.read_bytes(), None, None, None, 0)[1])
        except Exception as error:
            raise RuntimeError("Your saved voice couldn't be read. Click Learn my voice again.") from error
        self.voice = np.array(data["voice"], np.float32)
        self.threshold = self._fixed_threshold or data["threshold"]
        if "telugu" in data:
            self.telugu = np.array(data["telugu"]["voice"], np.float32), self._fixed_threshold or data["telugu"]["threshold"]
