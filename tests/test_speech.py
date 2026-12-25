"""When recording starts and stops. Uses a fake microphone and clock, so it runs instantly."""
import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from voicecontrol import speech


def record(pattern, pending=lambda: 0, **options):
    """pattern: one character per 80 ms block, '.' for silence. Returns the recorded pattern."""
    clock, position = [0.0], [0]

    class Mic:
        def pending(self):
            return pending()

        def read(self, timeout=0.2):
            clock[0] += 0.08
            character = pattern[position[0]] if position[0] < len(pattern) else "."
            position[0] += 1
            return np.array([ord(character)], np.int16)

    def trailing_silence(audio):
        spoken = np.flatnonzero(audio != ord("."))
        return (len(audio) - 1 - spoken[-1]) * 0.08 if len(spoken) else None

    with mock.patch.object(speech.time, "monotonic", lambda: clock[0]), \
            mock.patch.object(speech, "_trailing_silence", trailing_silence):
        audio = speech.record_command(Mic(), lambda: False, **options)
    return None if audio is None else "".join(chr(c) for c in audio)


class RecordingTests(unittest.TestCase):
    def test_waits_for_the_command_after_the_wake_word(self):
        heard = record("jjj" + "." * 25 + "cccccccccc", skip=5)
        self.assertIn("cccccccccc", heard)
        self.assertNotIn("j", heard)

    def test_keeps_a_command_that_follows_without_a_pause(self):
        self.assertIn("jjjcccccccccc", record("jjjcccccccccc", skip=5))

    def test_wake_word_alone_is_not_a_command(self):
        self.assertIsNone(record("jjj", skip=5))

    def test_shortcut_hears_an_immediate_command(self):
        self.assertIn("cccc", record("cccc"))

    def test_short_pause_inside_a_command_is_kept(self):
        self.assertIn("ccccc......ddddd", record("..ccccc......ddddd"))

    def test_a_complete_command_does_not_wait_for_the_long_silence(self):
        heard = record("cccccc" + "." * 20, early=lambda audio: True)
        self.assertLessEqual(heard.count("."), 6)
        self.assertGreaterEqual(record("cccccc" + "." * 20).count("."), 10)

    def test_speaking_again_cancels_an_early_decision(self):
        """Sound that came in while the words were being understood must be looked at before acting."""
        backlog = [3]

        def early(audio):
            backlog[0] = 3  # Three more blocks arrived meanwhile.
            return True
        with mock.patch.object(speech, "BLOCK", 1280):
            heard = record("cccc...cccc" + "." * 20, early=early, pending=lambda: backlog.__setitem__(0, max(0, backlog[0] - 1)) or backlog[0])
        self.assertEqual(heard.count("c"), 8)

    def test_early_can_ask_for_more_patience(self):
        self.assertIn("cccc" + "." * 9 + "dddd", record("cccc" + "." * 9 + "dddd", end_silence=0.5, early=lambda audio: 1.0))
        self.assertNotIn("d", record("cccc" + "." * 9 + "dddd", end_silence=0.5, early=lambda audio: 0.5))

    def test_an_incomplete_command_keeps_going(self):
        pauses = []
        heard = record("cccc......dddd" + "." * 20, early=lambda audio: pauses.append(1) or 0.7)
        self.assertIn("cccc......dddd", heard)
        self.assertEqual(len(pauses), 2)

    def test_in_a_crowd_only_a_louder_voice_is_a_command(self):
        """'2' is the talk of many people, which never stops. 'z' is the user, who is louder."""
        room = mock.Mock(LOUDER=speech.Room.LOUDER, AS_BEFORE=speech.Room.AS_BEFORE, crowd=lambda: 50.0)
        heard = record("2" * 30 + "zzzzzz" + "2" * 40, room=room, early=lambda audio: True)
        self.assertIn("zzzzzz", heard)
        self.assertLessEqual(len(heard), 8 + 6 + 6)
        self.assertIsNone(record("2" * 90, room=room))
        self.assertIn("zzzz22zzzz", record("2" * 30 + "zzzz22zzzz" + "2" * 40, room=room))  # A short gap inside a command.

    def test_knows_a_crowd_from_a_quiet_room_and_from_one_voice(self):
        def crowd(levels, talk):
            room = speech.Room()
            for level in levels:
                room.hear(np.full(speech.BLOCK, level, np.int16))
            with mock.patch("faster_whisper.vad.get_speech_timestamps", lambda audio, options: [{"start": 0, "end": len(audio)}] if talk else []):
                return room.crowd()
        self.assertAlmostEqual(crowd([800, 1000] * 20, talk=True), 1000, delta=1)
        self.assertIsNone(crowd([800, 1000] * 20, talk=False))  # A fan.
        self.assertIsNone(crowd([20] * 40, talk=True))
        self.assertIsNone(crowd([800] * 5, talk=True))  # Too soon to tell.

    def test_silence_gives_nothing(self):
        self.assertIsNone(record(""))


class WakeTests(unittest.TestCase):
    """A near miss gets a second opinion, and nothing said meanwhile is lost."""

    def listen(self, scores, agrees, sure_only=False, loud=None, words=""):
        wake = speech.WakeWord.__new__(speech.WakeWord)
        wake.threshold, wake._best, wake._levels = 0.5, 0.0, speech.collections.deque(maxlen=40)
        wake._sound, asked = speech.collections.deque(maxlen=25), []
        wake.second_opinion = lambda sound, at_start=False: asked.append(len(sound)) or (words if agrees else None)
        feed = iter(scores)
        wake._model = mock.Mock(predict=lambda block: {"jarvis": next(feed)})
        wake.reset()
        for number in range(len(scores)):
            if wake.heard(np.array([loud[number] if loud else number], np.int16), sure_only):
                self.skip = wake.skip
                return number, [int(block[0]) for block in wake.after], len(asked)
        return None, [], len(asked)

    def test_a_clear_call_needs_no_second_opinion(self):
        self.assertEqual(self.listen([0, 0, 0.9], False), (2, [], 0))

    def test_a_near_miss_counts_if_the_words_agree(self):
        self.assertEqual(self.listen([0, 0.1, 0.3, 0.1, 0.0, 0.0], True), (5, [3, 4, 5], 1))
        self.assertEqual(self.listen([0, 0.1, 0.3, 0.1, 0.0, 0.0], False), (None, [], 1))

    def test_talk_nearby_does_not_keep_the_graphics_card_busy(self):
        self.assertLessEqual(self.listen([0.2] * 100, False, loud=[20] * 10 + [900] * 90)[2], 9)
        self.assertEqual(self.listen([0.02] * 100, True, loud=[20] * 100), (None, [], 0))
        self.assertEqual(self.listen([0.2] * 100, True, sure_only=True), (None, [], 0))


    def test_a_short_call_is_checked_even_if_it_scores_nothing(self):
        call = [20] * 10 + [900] * 8 + [20] * 6
        number, after, asked = self.listen([0] * 24, True, loud=call)
        self.assertEqual((number, asked, self.skip), (20, 1, len(after)))  # Only the name, so it isn't a command.
        self.assertGreaterEqual(after.count(900), 8)
        number, after, asked = self.listen([0] * 24, True, loud=call, words="mute")
        self.assertEqual(self.skip, 0)  # "Hey Jarvis, mute" is looked at again as a whole.

    def test_long_talk_is_checked_once_near_its_start(self):
        self.assertEqual(self.listen([0] * 100, False, loud=[20] * 10 + [900] * 90)[2], 1)
        self.assertEqual(self.listen([0] * 100, False, loud=[20] * 100)[2], 0)
        self.assertEqual(self.listen([0] * 24, True, loud=[20] * 10 + [900] * 2 + [20] * 12)[2], 0)  # A knock.


class OpinionTests(unittest.TestCase):
    def test_the_name_counts_only_when_clear_and_at_the_start(self):
        for text, sure, at_start, expected in (("Hey Jarvis", -0.1, True, ""), ("Hey Jarvis, mute", -0.2, True, "mute"), ("Hey Jarvis", -1.1, True, None),
                                               ("Today we look at Jarvis", -0.2, True, None), ("Today we look at Jarvis", -0.2, False, "Today we look at Jarvis"), ("Thank you", -0.1, True, None)):
            recognizer = speech.Recognizer.__new__(speech.Recognizer)
            recognizer.language = "en"
            recognizer._model = mock.Mock(transcribe=lambda *_, text=text, sure=sure, **__: ([mock.Mock(text=text, avg_logprob=sure)], None))
            self.assertEqual(recognizer.called(np.zeros(1600, np.int16), at_start), expected, text)


class ClearerTests(unittest.TestCase):
    def test_brings_back_high_tones(self):
        random = np.random.default_rng(3)
        tones = np.fft.rfftfreq(16000, 1 / 16000)  # Noise that gets softer towards the high tones, as speech does.
        voice = np.fft.irfft(np.fft.rfft(random.normal(0, 9000, 16000)) * 10 ** (-7.5 * np.maximum(0, np.log2(np.maximum(tones, 60) / 500)) / 20))
        talk = np.concatenate([np.zeros(8000), voice, np.zeros(8000)]) + random.normal(0, 3, 32000)
        muffled = np.convolve(talk, np.ones(6) / 6, "same").astype(np.int16)

        def highs(sound):
            power = np.abs(np.fft.rfft(sound[8000:24000].astype(float))) ** 2
            return power[3000:5000].sum() / power[300:900].sum()
        better = speech.clearer(muffled)
        self.assertEqual((len(better), better.dtype), (len(muffled), np.dtype(np.int16)))
        self.assertGreater(highs(better), 1.3 * highs(muffled))
        self.assertEqual(len(speech.clearer(np.zeros(777, np.int16))), 777)


class MicrophoneTests(unittest.TestCase):
    def test_follows_the_default_of_windows_unless_one_was_picked(self):
        with mock.patch.object(speech, "default_microphone", return_value=("headset", "Headset")) as asked, mock.patch.object(speech.time, "monotonic", lambda: self.now):
            self.now = 100.0
            mic = speech.Microphone(None)
            mic._stream, mic.using = object(), "laptop"
            self.assertTrue(mic.replaced())
            self.assertFalse(mic.replaced())  # Not asked again at once.
            self.now, mic.using = 103.0, "headset"
            self.assertFalse(mic.replaced())
            self.now, asked.return_value = 106.0, ("", "")  # None at all: keep what there is.
            self.assertFalse(mic.replaced())
            picked = speech.Microphone("Laptop")
            picked._stream, self.now = object(), 109.0
            self.assertFalse(picked.replaced())

    def test_a_default_that_is_off_is_helped_out_until_it_has_sound(self):
        mic, silence, sound = speech.Microphone(None), np.ones((4, 1), np.int16), np.full((4, 1), 9, np.int16)
        with mock.patch.object(speech.time, "monotonic", lambda: self.now):
            self.now = mic._started = 100.0
            mic._stream = object()
            mic._receive(silence, 4, None, None)
            self.assertFalse(mic.deaf())
            self.now = 107.0
            self.assertTrue(mic.deaf())
            mic.flush()
            mic._spare, mic._tried = object(), True
            self.assertFalse(mic.deaf())  # Tried already.
            mic._receive(silence, 4, None, None)
            mic._receive_spare(sound, 4, None, None)
            self.assertEqual([int(mic.read(0)[0]), mic.read(0)], [9, None])  # Only the spare one counts.
            mic._receive(sound + 1, 4, None, None)
            mic._receive_spare(sound, 4, None, None)
            self.assertEqual([int(mic.read(0)[0]), mic.read(0)], [10, None])  # The headset is on: it goes first at once.
            self.now, mic._tried = 200.0, False
            self.assertFalse(mic.deaf())  # It worked, so perhaps it is only quiet.
            self.now = 230.0
            self.assertTrue(mic.deaf())

    def test_sound_that_was_put_back_comes_first(self):
        mic = speech.Microphone(None)
        for value in (3, 4, 5):
            mic._receive(np.full((2, 1), value, np.int16), 2, None, None)
        mic.keep([np.array([1]), np.array([2])])
        self.assertEqual(mic.pending(), 5)
        mic.trim(4)
        self.assertEqual([int(mic.read(0)[0]) for _ in range(4)], [2, 3, 4, 5])
        self.assertIsNone(mic.read(0))


class VoiceEffectTests(unittest.TestCase):
    def test_keeps_the_voice_and_adds_a_short_fade(self):
        rate = 22050
        words = (np.sin(np.arange(rate) / 12) * 20000).astype(np.int16)
        result = speech.polish(words, rate)
        self.assertEqual(result.dtype, np.int16)
        self.assertEqual(len(result), rate + int(rate * 0.12))
        self.assertLess(np.abs(result.astype(int)).max(), 30000)  # Never distorted by being too loud.
        self.assertGreater(np.corrcoef(words, result[:rate])[0, 1], 0.6)
        self.assertLess(np.abs(result[-200:].astype(int)).max(), 1500)

    def test_silence_stays_silent(self):
        self.assertFalse(speech.polish(np.zeros(5000, np.int16), 22050).any())


if __name__ == "__main__":
    unittest.main()
