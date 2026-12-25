import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from voicecontrol import voiceprint


def matcher(profile: Path, threshold=None):
    """A matcher whose 'recordings' are already voice numbers, so no model is needed."""
    with mock.patch.object(voiceprint, "VOICE_PROFILE", profile), \
            mock.patch.object(voiceprint, "VOICE_MODEL", mock.Mock(exists=lambda: True)), \
            mock.patch("onnxruntime.InferenceSession"):
        result = voiceprint.VoiceMatcher(threshold)
    result.describe = lambda recording: recording
    result.needed = lambda recording: result.threshold
    return result


def voices(center, count, spread, seed=0):
    random = np.random.default_rng(seed)
    found = center + spread * random.normal(size=(count, 256))
    return [v / np.linalg.norm(v) for v in found]


ME, OTHER = np.eye(256)[0] * 16, np.eye(256)[1] * 16


class VoiceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.profile = Path(folder.name) / "voice.dat"
        patch = mock.patch.object(voiceprint, "VOICE_PROFILE", self.profile)
        patch.start()
        self.addCleanup(patch.stop)

    def test_learns_one_voice_and_remembers_it_encrypted(self):
        first = matcher(self.profile)
        first.learn(voices(ME, 7, 0.5))
        again = matcher(self.profile)
        self.assertTrue(again.learned)
        self.assertTrue(all(again.is_owner(v)[0] for v in voices(ME, 20, 0.5, seed=1)))
        self.assertFalse(any(again.is_owner(v)[0] for v in voices(OTHER, 20, 0.5, seed=2)))
        self.assertNotIn(b"voice\"", self.profile.read_bytes())

    def test_refuses_mixed_voices_and_too_little_speech(self):
        mixed = voices(ME, 3, 0.3) + voices(OTHER, 3, 0.3) + voices(np.eye(256)[2] * 16, 3, 0.3)
        for recordings in (mixed, voices(ME, 3, 0.3), [None] * 7):
            result = matcher(self.profile)
            with self.assertRaises(ValueError):
                result.learn(recordings)
            self.assertFalse(result.learned)
            self.assertFalse(self.profile.exists())

    def test_the_voice_in_telugu_is_learned_as_well(self):
        """The same person in another language: near, but too far for the threshold."""
        telugu = ME * 0.35 + np.eye(256)[5] * 15
        first = matcher(self.profile)
        first.learn(voices(ME, 7, 0.5))
        self.assertFalse(any(first.is_owner(v)[0] for v in voices(telugu, 20, 0.5, seed=3)))
        first.learn(None, voices(telugu, 5, 0.5, seed=4))  # Only the Telugu is added.
        again = matcher(self.profile)
        for center in (ME, telugu):
            self.assertTrue(all(again.is_owner(v)[0] for v in voices(center, 20, 0.5, seed=5)))
        self.assertFalse(any(again.is_owner(v)[0] for v in voices(OTHER, 20, 0.5, seed=6)))

    def test_somebody_else_cannot_add_their_telugu(self):
        result = matcher(self.profile)
        result.learn(voices(ME, 7, 0.5))
        with self.assertRaises(ValueError):
            result.learn(None, voices(OTHER, 5, 0.5))
        self.assertIsNone(result.telugu)
        self.assertFalse(result.is_owner(voices(OTHER, 1, 0.5)[0])[0])

    def test_silence_never_matches(self):
        result = matcher(self.profile)
        result.learn(voices(ME, 7, 0.5))
        self.assertFalse(result.is_owner(None)[0])

    def test_features_have_the_shape_the_model_expects(self):
        tone = (np.sin(np.arange(16000) / 5) * 8000).astype(np.int16)
        found = voiceprint.features(tone)
        self.assertEqual(found.shape, (98, 80))
        self.assertTrue(np.isfinite(found).all())
        np.testing.assert_allclose(found.mean(axis=0), 0, atol=1e-3)


if __name__ == "__main__":
    unittest.main()
