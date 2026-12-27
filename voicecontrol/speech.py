"""Microphone, wake word, speech recognition and spoken replies. All local."""
from __future__ import annotations

import collections
import functools
import os
import queue
import threading
import time
from pathlib import Path

import numpy as np

from . import phrases, telugu
from .settings import SPEAKER_MODEL, SPEECH_DIR, TELUGU_VOICE, WAKE_DIR, Settings

RATE = 16000
BLOCK = 1280  # 80 ms, the size the wake word model expects

os.environ.setdefault("HF_HUB_OFFLINE", "1")  # never contact the internet for speech


def microphones() -> list[str]:
    """Names of the microphones Windows offers."""
    import sounddevice as sd
    default_api = sd.default.hostapi if isinstance(sd.default.hostapi, int) and sd.default.hostapi >= 0 else 0
    names = [d["name"] for d in sd.query_devices()
             if d["max_input_channels"] > 0 and d["hostapi"] == default_api]
    return [name for name in dict.fromkeys(names) if "Sound Mapper" not in name]


def default_microphone() -> tuple[str, str]:
    """The microphone that is chosen in Windows now: its identity and its name. Empty if there is none."""
    try:
        from pycaw.pycaw import AudioUtilities
        device = AudioUtilities.GetDeviceEnumerator().GetDefaultAudioEndpoint(1, 0)  # For recording, normal use.
        return device.GetId(), AudioUtilities.CreateDevice(device).FriendlyName or ""
    except Exception:
        return "", ""


def _switches(name: str) -> list:
    """What Windows mutes a microphone with. Every microphone of that name."""
    from comtypes import CLSCTX_ALL
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
    found = AudioUtilities.GetDeviceEnumerator().EnumAudioEndpoints(1, 1)  # For recording, and connected.
    devices = [found.Item(number) for number in range(found.GetCount())]
    return [device.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None).QueryInterface(IAudioEndpointVolume) for device in devices
            if name and (AudioUtilities.CreateDevice(device).FriendlyName or "").startswith(name)]


def is_muted(name: str) -> bool:
    try:
        return any(switch.GetMute() for switch in _switches(name))
    except Exception:
        return False  # It was unplugged just now.


def set_muted(name: str, muted: bool) -> bool:
    """Returns whether there is such a microphone."""
    switches = _switches(name)
    for switch in switches:
        switch.SetMute(int(muted), None)
    return bool(switches)


class _Spare:
    """A microphone that stands in for the chosen one, with the last seconds of its sound."""

    def __init__(self, name: str):
        self.name, self.stream, self.sounded, self._opened = name, None, 0.0, time.monotonic()
        self.blocks: collections.deque = collections.deque(maxlen=100)  # 8 seconds

    def silent(self) -> bool:
        return time.monotonic() - max(self.sounded, self._opened) > 3


def _closeness(name: str) -> int:
    """Which microphone is probably nearest to the mouth: one with a cable, then the PC's own. A wireless headset comes last, because music sounds
    bad through it as long as its microphone is on."""
    name = name.lower()
    return 2 if "hands-free" in name or "bluetooth" in name else 1 if "array" in name or "internal" in name or "realtek" in name else 0


def _levels(blocks) -> np.ndarray:
    return np.array([np.sqrt(np.mean(block.astype(np.float32) ** 2)) for block in list(blocks)] or [0.0])


def _range(blocks) -> float:
    """How much louder the loudest sound was than the softest."""
    levels = _levels(blocks)
    return float(np.percentile(levels, 95) / max(np.percentile(levels, 20), 8.0))


def _clearness(blocks) -> float:
    """How far a voice stands out from everything else. 0 if nobody spoke."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    blocks = list(blocks)
    talk = np.zeros(len(blocks) * BLOCK, bool)
    for part in get_speech_timestamps(np.concatenate(blocks).astype(np.float32) / 32768, VadOptions(threshold=0.5, min_speech_duration_ms=90, min_silence_duration_ms=100, speech_pad_ms=0)):
        talk[part["start"]:part["end"]] = True
    talk, levels = talk.reshape(len(blocks), BLOCK).mean(1) > 0.5, _levels(blocks)
    if talk.sum() * BLOCK < 0.4 * RATE:
        return 0.0
    return float(levels[talk].mean() / max(np.percentile(levels, 20), 8.0))


class Microphone:
    def __init__(self, name: str | None):
        self.name = name
        self.level = 0.0
        self._blocks: queue.Queue = queue.Queue(maxsize=250)  # 20 seconds
        self._kept: collections.deque = collections.deque()  # Sound that was put back, to be read first.
        self._stream, self._last = None, time.monotonic()
        self.speech_mode = False
        self._spares: dict[str, _Spare] = {}  # Other microphones, for while the first gives no sound at all: a headset, and the PC's own.
        self._tried, self._sounded, self._compared = False, None, 0.0
        self.borrowed, self._noise, self._looked, self._muted = "", 0.0, 0.0, ""  # The name of the second one, and whether the one in use is muted.
        self.using, self.called, self._asked = "", name or "", 0.0  # Which one the default was, and what it is called.

    @property
    def on(self) -> bool:
        return self._stream is not None

    def start(self) -> None:
        import sounddevice as sd
        if self._stream:
            return
        self._last = self._started = time.monotonic()
        self._tried, self._sounded, self.borrowed = False, None, ""
        if not self.name:
            self.using, self.called = default_microphone()
        self._stream = self._open_for_speech(sd, self.name, self._receive)
        self.speech_mode = self._stream is not None
        if self._stream:
            return
        device = None
        if self.name:
            default_api = sd.query_hostapis(0)
            device = next((i for i in default_api["devices"]
                           if sd.query_devices(i)["name"] == self.name
                           and sd.query_devices(i)["max_input_channels"] > 0), None)
        stream = sd.InputStream(samplerate=RATE, channels=1, dtype="int16", blocksize=BLOCK,
                                device=device, callback=self._receive)
        stream.start()
        self._stream = stream

    @staticmethod
    def _open_for_speech(sd, name, callback):
        """Windows' own speech mode, where it removes the PC's own sound and noise, and evens out the volume."""
        try:
            api = next(api for api in sd.query_hostapis() if api["name"] == "Windows WASAPI")
            device = api["default_input_device"] if not name else next(
                i for i in api["devices"] if sd.query_devices(i)["max_input_channels"] > 0 and sd.query_devices(i)["name"].startswith(name))
            mode = sd.WasapiSettings(auto_convert=True)
            mode._streaminfo.streamCategory = 9  # Speech.
            stream = sd.InputStream(samplerate=RATE, channels=1, dtype="int16", blocksize=BLOCK, device=device,
                                    callback=callback, extra_settings=mode)
            stream.start()
            return stream
        except (StopIteration, AttributeError, ValueError, sd.PortAudioError):
            return None  # The normal way works with every microphone.

    def stop(self) -> None:
        streams, self._stream, self._spares = [self._stream, *(spare.stream for spare in self._spares.values())], None, {}
        for stream in filter(None, streams):
            try:
                stream.stop()
                stream.close()
            except Exception:
                pass  # It was unplugged.
        self.level = 0.0
        self.flush()

    def _receive(self, data, _frames, _time, _status) -> None:
        block, self._last = data[:, 0].copy(), time.monotonic()
        if block.max() > 4 or block.min() < -4:  # A real microphone always gives some noise, mostly hundreds. One that is off gives 0 or 1.
            self._sounded = self._last
        elif self._spares:
            return
        self._take(block)

    def _receive_spare(self, spare, data) -> None:
        block = data[:, 0].copy()
        spare.blocks.append(block)
        if block.max() > 4 or block.min() < -4:
            spare.sounded = time.monotonic()
        if spare.name == self.borrowed and (self._sounded is None or time.monotonic() - self._sounded > 1):  # The chosen microphone goes first as soon as it has sound.
            self._take(block)

    def _take(self, block) -> None:
        if block.max() > 4 or block.min() < -4:
            self._noise = time.monotonic()
        self.level = float(np.sqrt(np.mean(block.astype(np.float32) ** 2)) / 32768)
        try:
            self._blocks.put_nowait(block)
        except queue.Full:
            pass  # Nobody is listening; drop the audio.

    def in_use(self) -> str:
        return self.borrowed or self.called

    def muted(self, now: bool = False) -> str:
        """The name of the microphone he listens through, if it is muted in Windows, or "". Sound shows that it isn't, so Windows is asked
        only while there is none, and only every three seconds unless it matters now."""
        if time.monotonic() - self._noise < 2:
            self._muted = ""
        elif now or time.monotonic() - self._looked > 3:
            self._looked = time.monotonic()
            self._muted = self.in_use() if self.on and is_muted(self.in_use()) else ""
        return self._muted

    def silent_for(self) -> float:
        """Seconds since the microphone last gave any sound at all, even silence."""
        return time.monotonic() - self._last

    def deaf(self) -> bool:
        """Does the default of Windows give no sound at all, for example because the headset is off?"""
        if self.name or not self.on or self._tried:
            return False
        # Some headsets also give nothing while it is quiet, so one that worked before gets more time.
        return time.monotonic() - (self._sounded or self._started) > (120 if self._sounded else 6)

    def borrow(self) -> str:
        """Listen through other microphones as well, until the chosen one has sound. Returns the name of the one in use, or "" if there is none."""
        import sounddevice as sd
        self._tried = True
        try:
            api = next(api for api in sd.query_hostapis() if api["name"] == "Windows WASAPI")
            names = [sd.query_devices(i)["name"] for i in api["devices"] if sd.query_devices(i)["max_input_channels"] > 0]
        except (StopIteration, sd.PortAudioError):
            return ""
        others = [name for name in names if name != self.called and not any(word in name.lower() for word in ("virtual", "stereo mix", "loopback", "line in"))]
        for name in sorted(others, key=_closeness):
            if self._spares and (len(self._spares) == 2 or _closeness(name) == 2):
                break
            spare = _Spare(name)
            spare.stream = self._open_for_speech(sd, name, lambda data, _frames, _time, _status, spare=spare: self._receive_spare(spare, data))
            if spare.stream:
                self._spares[name] = spare
                self.borrowed = self.borrowed or name
        return self.borrowed

    def _other(self) -> _Spare | None:
        """The second microphone that stands in, while they are needed."""
        if len(self._spares) < 2 or self._sounded and time.monotonic() - self._sounded < 1:
            return None
        return next(spare for name, spare in self._spares.items() if name != self.borrowed)

    def better(self) -> str:
        """Change to the other microphone that stands in, if the user is clearly easier to understand there, such as when the headset lies on
        the table. Returns its name, or "". Asked all the time, it looks every three seconds."""
        other = self._other()
        if not other or time.monotonic() - self._compared < 3:
            return ""
        self._compared = time.monotonic()
        used = self._spares[self.borrowed]
        if used.silent() and not other.silent():
            self.borrowed = other.name
        elif _range(other.blocks) > 1.5 * _range(used.blocks) and _clearness(other.blocks) > 1.6 * _clearness(used.blocks):  # The first is quick, and nearly always enough to see that nothing has to be done.
            self.borrowed = other.name
        else:
            return ""
        return other.name

    def elsewhere(self, length: int) -> np.ndarray | None:
        """The last sound, as the other microphone heard it."""
        other = self._other()
        return np.concatenate(list(other.blocks))[-length:] if other and other.blocks and not other.silent() else None

    def replaced(self) -> bool:
        """Has another default been chosen in Windows, or a headset been plugged in? Only if Jarvis follows the default."""
        if self.name or not self.on or time.monotonic() - self._asked < 2:
            return False
        self._asked = time.monotonic()
        now = default_microphone()[0]
        return bool(now) and now != self.using

    def revive(self) -> None:
        """Start again after it stopped, because the PC slept, a headset was unplugged or another one was chosen."""
        import sounddevice as sd
        self.stop()
        self._last = time.monotonic()
        try:
            sd._terminate()  # Only this makes it look for microphones again.
            sd._initialize()
            self.start()
        except Exception:
            pass  # Not back yet. The engine tries again in a few seconds.

    def keep(self, blocks) -> None:
        """Put sound back, so that it is read again before anything newer."""
        self._kept.extendleft(reversed(list(blocks)))

    def trim(self, most: int) -> None:
        """Forget all but the newest sound."""
        while self.pending() > most:
            self.read(0)

    def read(self, timeout: float = 0.2):
        if self._kept:
            return self._kept.popleft()
        try:
            return self._blocks.get(timeout=timeout)
        except queue.Empty:
            return None

    def pending(self) -> int:
        return self._blocks.qsize() + len(self._kept)

    def waiting(self) -> list:
        """The sound that came in and wasn't looked at yet. It stays there."""
        with self._blocks.mutex:
            return [*self._kept, *self._blocks.queue]

    def flush(self) -> None:
        self._kept.clear()
        while True:
            try:
                self._blocks.get_nowait()
            except queue.Empty:
                return


class WakeWord:
    """Notices "Hey Jarvis". Accents, noise and distance often make it a near miss, so those get a second opinion."""
    NEARLY = 0.05  # Nearly all real calls that were missed scored higher.

    def __init__(self, settings: Settings, second_opinion=None):
        from openwakeword.model import Model
        self.threshold, self.second_opinion = settings.wake_threshold, second_opinion
        self.after: list = []  # Sound to look at again: what came after the call, or all of it if a command was in it.
        self.skip = 4  # How many blocks from there still belong to the call itself.
        self._levels: collections.deque = collections.deque(maxlen=40)
        self._since, self._quiet, self._asked = None, 0, False  # Blocks since someone started to speak.
        self._sound: collections.deque = collections.deque(maxlen=25)
        self._best, self._wait, self._rest = 0.0, 0, 0
        self._model = Model(
            wakeword_models=[str(WAKE_DIR / f"{settings.wake_word}_v0.1.onnx")], inference_framework="onnx",
            melspec_model_path=str(WAKE_DIR / "melspectrogram.onnx"),
            embedding_model_path=str(WAKE_DIR / "embedding_model.onnx"))

    def heard(self, block, sure_only: bool = False) -> bool:
        score = max(self._model.predict(block).values())
        self._sound.append(block)
        self._rest = max(0, self._rest - 1)
        if score >= self.threshold:
            self.reset()
            return True
        if sure_only or not self.second_opinion:
            return False
        if self._spoken_to(block) and not self._wait and not self._rest:
            return self._ask_about_start()
        if not self._wait:
            if score >= self.NEARLY and not self._rest:
                self._best, self._wait, self.after = score, 3, []  # Let the word end first.
            return False
        if score > self._best:  # Still getting clearer.
            self._best, self._wait, self.after = score, 3, []
            return False
        self.after.append(block)
        self._wait -= 1
        if self._wait:
            return False
        self._rest = 10  # So that people talking nearby don't keep the graphics card busy.
        if self.second_opinion(np.concatenate(self._sound)) is None:
            return False
        after = self.after
        self.reset()
        self.after = after
        return True

    def _spoken_to(self, block) -> bool:
        """Did someone just say something short, or start to speak a second ago? With some accents a call scores nothing at all."""
        loudness = float(np.sqrt(np.mean(block.astype(np.float32) ** 2)))
        self._levels.append(loudness)
        speaking = len(self._levels) > 6 and loudness > max(30.0, 2.5 * float(np.percentile(self._levels, 20)))
        self._quiet = 0 if speaking else self._quiet + 1
        if speaking and self._since is None:
            self._since, self._asked = 0, False
        elif self._since is not None:
            self._since += 1
            if self._quiet > 4:
                self._since = None
        ended = self._quiet == 3 and self._since is not None and self._since >= 6
        return self._since is not None and not self._asked and (ended or self._since == 14)

    def _ask_about_start(self) -> bool:
        self._asked, start = True, list(self._sound)[-(self._since + 3):]
        words = self.second_opinion(np.concatenate(start), at_start=True)
        if words is None:
            return False
        self.reset()
        self.after, self.skip = start, 0 if words else len(start)
        return True

    def reset(self) -> None:
        self._model.reset()
        self._sound.clear()
        self.after, self.skip, self._wait, self._rest = [], 4, 0, 0
        self._since, self._quiet, self._asked = None, 0, False


def _add_cuda_libraries() -> None:
    """Let Windows find the NVIDIA libraries that were installed as Python packages."""
    try:
        import nvidia
    except ImportError:
        return
    for root in nvidia.__path__:
        for folder in Path(root).glob("*/bin"):
            os.add_dll_directory(str(folder))
            os.environ["PATH"] = f"{folder}{os.pathsep}{os.environ['PATH']}"


def _pad_only_a_little(array, length=3000, *, axis=-1):
    """The speech model is built for 30 seconds of sound, and most of its time goes into empty padding. With half of
    that it is more than twice as quick, but mishears a little more often. Any less and it starts to repeat itself."""
    used = array.shape[axis]
    target = min(length, max(_frames, used + 100))
    if used >= target:
        return array.take(indices=range(target), axis=axis)
    widths = [(0, 0)] * array.ndim
    widths[axis] = (0, target - used)
    return np.pad(array, widths)


def only_the_speech(audio) -> np.ndarray:
    """Without the quiet before and after it."""
    size = RATE // 50
    loud = np.sqrt(np.mean(audio[:len(audio) // size * size].reshape(-1, size).astype(np.float32) ** 2, axis=1))
    if not len(loud):
        return audio[:0]
    above = np.flatnonzero(loud > max(2.5 * np.percentile(loud, 10), 0.08 * np.percentile(loud, 98), 40))
    return audio[max(0, above[0] - 3) * size:(above[-1] + 4) * size] if len(above) else audio[:0]


QUICK, CAREFUL = 1500, 3000  # Hundredths of a second.
SURE = -0.15  # Quickly heard words that scored above this were right in 66 of 66 tests, also in noise.
_frames = CAREFUL


def _alone(method):
    """The speech model is used by one at a time, because how it listens is shared."""
    @functools.wraps(method)
    def wait_and_run(self, *args, **options):
        with self._one_at_a_time:
            return method(self, *args, **options)
    return wait_and_run


class Recognizer:
    _one_at_a_time = threading.RLock()
    HINTS = "Claude, Chrome, Edge, YouTube, WhatsApp, Spotify, VS Code, PowerPoint, Excel, volume, brightness, screenshot"

    # For a second listen when the first made no sense. Nothing risky is in here, because it leans towards these.
    COMMANDS = ("open YouTube, open Chrome, close Microsoft Edge, close this window, mute, unmute, volume 50, volume up, volume down, next song, pause the music, "
                "take a screenshot, turn on Bluetooth, turn off dark mode, scroll down, lock my computer, switch to Word, set a timer for five minutes, "
                "play the first video, start hand control, stop listening")

    def __init__(self, settings: Settings):
        import faster_whisper.transcribe
        from faster_whisper import WhisperModel
        faster_whisper.transcribe.pad_or_trim = _pad_only_a_little
        self.language, self.sure, self.confidence = settings.language, False, 0.0
        self._choices = self._opening = None  # The Telugu commands for _fits_best, once needed.
        if not (SPEECH_DIR / "model.bin").exists():
            raise RuntimeError("The speech model isn't installed yet. Run install.py first.")
        _add_cuda_libraries()
        try:
            self._model = WhisperModel(str(SPEECH_DIR), device="cuda", compute_type="int8_float16")
            self._transcribe(np.zeros(RATE, np.float32), vad=False)  # GPU problems only show on first use
            self.text(np.zeros(RATE, np.int16), quick=True)
            self.device = "graphics card"
        except Exception:
            self._model = WhisperModel(str(SPEECH_DIR), device="cpu", compute_type="int8")
            self.device = "processor"

    def _transcribe(self, audio, vad=True) -> str:
        """The words. Also sets self.sure: whether they are so clear that no second listen is needed."""
        segments, _ = self._model.transcribe(
            audio, language=self.language, beam_size=5, vad_filter=vad, hotwords=self.HINTS,
            condition_on_previous_text=False, without_timestamps=True, max_new_tokens=20 + 8 * len(audio) // RATE,  # Unclear sound can make it repeat a word for ever.
            temperature=0.0 if _frames == QUICK else (0.0, 0.4))  # More tries hardly ever help, and each takes as long as the first.
        # Scraps of sound come back as invented sentences with very low confidence (below about -0.95).
        kept = [s for s in segments if s.no_speech_prob < 0.7 and s.avg_logprob > -0.95]
        self.confidence = min((s.avg_logprob for s in kept), default=-9.0)
        self.sure = self.confidence >= SURE
        return " ".join(s.text.strip() for s in kept).strip()

    @_alone
    def text(self, audio, quick: bool = False) -> str:
        """The words in a recording. quick takes 0.1 instead of 0.26 seconds, but must be double-checked."""
        global _frames
        _frames = QUICK if quick else CAREFUL
        try:
            return self._transcribe(audio.astype(np.float32) / 32768, vad=not quick)
        finally:
            _frames = CAREFUL


    def rouse(self) -> None:
        """Give the graphics card something to do. It falls asleep between commands, and waking up takes it 0.3 seconds, so that has to
        happen while the user is still speaking."""
        import ctranslate2
        bands = self._model.feature_extractor.mel_filters.shape[0]
        self._model.model.encode(ctranslate2.StorageView.from_array(np.zeros((1, bands, QUICK), np.float32)))

    @_alone
    def english(self, audio) -> float:
        """How much it sounds like English, from 0 to 1. In tests English was above 0.8, also with an accent, far away and
        in a crowd. Telugu talk was below 0.4, and Telugu commands with English words in them were anywhere."""
        global _frames
        _frames = QUICK
        try:
            return float(dict(self._model.detect_language(audio.astype(np.float32) / 32768)[2]).get("en", 0.0))
        finally:
            _frames = CAREFUL

    def pattern(self, audio):
        """How a short sound sounds, for sounds.py: to know a command again. None if it is too long, or nearly nothing. It takes 25 ms."""
        from .sounds import smaller
        sound = only_the_speech(audio)
        if self.device != "graphics card" or not 0.25 * RATE <= len(sound) <= 5 * RATE:
            return None
        return smaller(self._frames_of(sound))

    @_alone
    def _frames_of(self, sound) -> np.ndarray:
        import ctranslate2
        bands = self._model.feature_extractor(sound.astype(np.float32) / 32768)[:, :600]
        bands = np.pad(bands, ((0, 0), (0, 600 - bands.shape[1])))  # Always six seconds, because the same sound has to look the same.
        heard = self._model.model.encode(ctranslate2.StorageView.from_array(np.ascontiguousarray(bands[None].astype(np.float32))), to_cpu=True)
        return np.array(heard)[0][:len(sound) // 320]

    @_alone
    def _expect(self, audio, words: str, frames: int, beam: int, tokens: int = 32, least: float = -0.8) -> str:
        """Listen for certain words. The hint makes it write them for almost anything, but then without conviction."""
        global _frames
        _frames = frames
        try:
            segments, _ = self._model.transcribe(
                audio.astype(np.float32) / 32768, language=self.language, beam_size=beam, temperature=0.0, vad_filter=False, hotwords=words,
                condition_on_previous_text=False, without_timestamps=True, max_new_tokens=tokens)
            segments = list(segments)
        finally:
            _frames = CAREFUL
        return " ".join(s.text.strip() for s in segments) if segments and min(s.avg_logprob for s in segments) > least else ""

    def called(self, audio, at_start: bool = False) -> str | None:
        """Does this sound contain the name? Then any other words in it, or "". Otherwise None, and nothing of it is kept.

        Sounds that only seemed to have the name scored below -1.05 in tests, and real calls almost always above -0.6.
        at_start: only if it begins with the name. "Today we look at jackets" can be heard as "look at Jarvis".
        """
        text = self._expect(audio, "Hey Jarvis", QUICK, 3)
        return phrases.clean(text) if phrases.names_me(" ".join(text.split()[:2]) if at_start else text) else None

    def command(self, audio, makes_sense) -> str:
        """Listen again to something unclear, now for commands, as it is and with its high tones restored. "" if that didn't help either."""
        for sound in (audio, clearer(audio)):
            text = self._expect(sound, self.COMMANDS, CAREFUL, 5)
            if text and makes_sense(text):
                return text
        return ""

    @_alone
    def telugu(self, audio, makes_sense, foreign: bool = True, tries: str = "all") -> tuple[str, str]:
        """Listen for a command in Telugu. Returns what it means in English, or "", and the words as they were said.

        foreign: whether it surely isn't English. Then an unsure hearing will do, because hardly anything fits the rules by chance.
        tries: "first" for only one quick listen, "more" for the others, or "all"."""
        first = ""
        for sound, frames in ((audio, QUICK), (clearer(audio), CAREFUL))[tries == "more":1 if tries == "first" else 2]:
            said = phrases.clean(self._expect(sound, telugu.EXPECT, frames, 5, 48, -1.15 if foreign else -0.8))
            meaning = phrases.clean(telugu.to_english(said) or "") if said else ""
            if meaning and makes_sense(meaning):
                return meaning, said
            first = first or said
            if not foreign:
                break
        if foreign and tries != "first" and len(audio) < 4 * RATE:
            way, meaning = self._fits_best(audio)
            if meaning and makes_sense(meaning):
                return meaning, way
        return "", first

    def _fits_best(self, audio) -> tuple[str, str]:
        """Which known command in Telugu fits the sound best? As it is said, and in English. Empty if none fits clearly better than the others.

        This doesn't depend on how the words would be written, which is where unusual pronunciation goes wrong."""
        import ctranslate2
        global _frames
        if self._choices is None:
            from faster_whisper.tokenizer import Tokenizer
            tokenizer = Tokenizer(self._model.hf_tokenizer, True, task="transcribe", language=self.language)
            self._choices = [tokenizer.encode(" " + way) for way, _ in telugu.CHOICES]
            self._opening = [tokenizer.sot_prev, *tokenizer.encode(" " + telugu.EXPECT), *tokenizer.sot_sequence]
        _frames = QUICK
        try:
            features = _pad_only_a_little(self._model.feature_extractor(audio.astype(np.float32) / 32768))
        finally:
            _frames = CAREFUL
        view = lambda array: ctranslate2.StorageView.from_array(np.ascontiguousarray(array, dtype=np.float32))
        sound = np.asarray(self._model.model.encode(view(features[None]), to_cpu=True))
        fits = []
        for start in range(0, len(self._choices), 24):  # Few at a time, because graphics memory is tight.
            some = self._choices[start:start + 24]
            found = self._model.model.align(view(np.repeat(sound, len(some), 0)), self._opening, some, len(audio) // 160, median_filter_width=7)
            fits += [float(np.mean(np.log(np.maximum(one.text_token_probs, 1e-9)))) for one in found]
        best = int(np.argmax(fits))
        way, meaning = telugu.CHOICES[best]
        other = max(fit for fit, (_, english) in zip(fits, telugu.CHOICES) if english != meaning)
        clearly = (-1.6, 1.2) if meaning.startswith(("close", "lock")) else (-2.2, 0.5)  # A wrong guess must not close anything.
        return (way, meaning) if meaning and fits[best] > clearly[0] and fits[best] - other > clearly[1] else ("", "")


def clearer(audio: np.ndarray) -> np.ndarray:
    """Bring back the high tones that speech loses on its way across a room, and take out steady noise."""
    size, step = 512, 256
    window = np.hanning(size)
    padded = np.concatenate([audio.astype(np.float64), np.zeros(size + step - len(audio) % step)])
    parts = np.fft.rfft(np.lib.stride_tricks.sliding_window_view(padded, size)[::step] * window)
    power = np.abs(parts) ** 2
    order = np.argsort(power.sum(1))
    noise = power[order[:max(2, len(order) // 5)]].mean(0)
    voice = np.maximum(power[order[len(order) // 2:]].mean(0) - noise, noise * 0.1)
    tones = np.fft.rfftfreq(size, 1 / RATE)
    level = 10 * np.log10(np.convolve(np.pad(voice, 6, "edge"), np.ones(13) / 13, "valid") + 1e-9)
    level -= level[(tones > 300) & (tones < 900)].mean()
    normal = -np.maximum(0, np.log2(np.maximum(tones, 60) / 500)) * 7.5  # How speech nearby gets softer towards the high tones.
    boost = 10 ** (np.clip(normal - level, -6, 14) / 20) * np.where(tones > 7200, 0.5, 1)
    cleaned = np.fft.irfft(parts * np.maximum(1 - noise / np.maximum(power, 1e-9), 0.08) ** 0.5 * boost, size)
    result = np.zeros(len(padded))
    for number, part in enumerate(cleaned):
        result[number * step:number * step + size] += part * window
    result = result[:len(audio)]
    return (result / max(1.0, np.abs(result).max()) * 20000).astype(np.int16)


def _trailing_silence(audio) -> float | None:
    """Seconds of silence at the end of a piece of audio, or None if it has no speech at all."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    options = VadOptions(threshold=0.5, min_speech_duration_ms=90, min_silence_duration_ms=100, speech_pad_ms=0)
    speech = get_speech_timestamps(audio.astype(np.float32) / 32768, options)
    return (len(audio) - speech[-1]["end"]) / RATE if speech else None


def only_silence(audio) -> bool:
    """Is there no speech in it?"""
    return len(audio) < BLOCK or _trailing_silence(audio) is None


def goes_on(audio, waiting: list) -> bool:
    """Is someone who just paused speaking again, by the sound that came in meanwhile?"""
    if len(waiting) < 2:
        return False
    loud = [float(np.sqrt(np.mean(block.astype(np.float32) ** 2))) for block in (*(audio[at:at + BLOCK] for at in range(0, len(audio) - BLOCK + 1, BLOCK)), *waiting)]
    before, since = loud[:-len(waiting)], loud[-len(waiting):]
    return bool(before) and sum(level > 0.4 * float(np.percentile(before, 80)) for level in since) >= 2


def speech_only(audio):
    """The recording without its silent parts."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    options = VadOptions(threshold=0.5, min_speech_duration_ms=90, min_silence_duration_ms=200, speech_pad_ms=60)
    parts = [audio[p["start"]:p["end"]] for p in get_speech_timestamps(audio.astype(np.float32) / 32768, options)]
    return np.concatenate(parts) if parts else audio[:0]


class Room:
    """Knows how loud the people around are, such as in a full classroom. There it is never silent, so a command starts when
    a clearly louder voice does, and ends when only the room is left."""
    LOUDER, AS_BEFORE = 1.7, 1.35  # Times the loudness of the room.

    def __init__(self):
        self._blocks: collections.deque = collections.deque(maxlen=64)  # 5 seconds
        self._new, self._crowd = 0, None

    def hear(self, block) -> None:
        self._blocks.append(block)
        self._new += 1

    def crowd(self) -> float | None:
        """The loudness of the talk that never stops, or None if there is none."""
        if len(self._blocks) < 20 or self._new < 6:
            return self._crowd
        self._new = 0
        levels = np.array([np.sqrt(np.mean(block.astype(np.float32) ** 2)) for block in self._blocks])
        low = float(np.percentile(levels, 25))
        self._crowd = None
        if low > 60:
            from faster_whisper.vad import VadOptions, get_speech_timestamps
            talk = np.zeros(len(levels) * BLOCK, bool)
            for part in get_speech_timestamps(np.concatenate(self._blocks).astype(np.float32) / 32768, VadOptions(threshold=0.5, min_speech_duration_ms=90, min_silence_duration_ms=100, speech_pad_ms=0)):
                talk[part["start"]:part["end"]] = True
            quiet = levels <= 1.4 * low
            if talk.reshape(len(levels), BLOCK).mean(1)[quiet].mean() > 0.6:  # Even the softest moments are talk.
                self._crowd = float(np.percentile(levels[levels <= 1.8 * low], 75))
        return self._crowd


def record_command(mic: Microphone, stopped, start_timeout=6.0, max_seconds=20.0, end_silence=0.9, skip=0,
                   give_way=lambda: False, early=None, early_silence=0.12, before=8, hear=None, room: Room | None = None, rouse=None, during=None):
    """Record until the speaker pauses. Returns None if nobody speaks.

    early(audio) is called at the start of every pause. It returns True if the command is already complete, or
    how many seconds of silence to wait for before treating it as finished. Speaking again cancels its answer.
    None means that it gave up, because the speaker went on meanwhile. Then it is called again at the next pause.

    give_way() ends the wait for speech early, but never cuts off someone who is speaking.

    The first `skip` blocks don't count as the command starting. After the wake
    word they hold the end of "Jarvis", which would otherwise look like a command.
    They are still kept when speech runs straight on, as in "Hey Jarvis open Chrome".
    `before` is how many blocks from before the first word are kept. hear(block) gets every block.

    Music or people in the background can sound like speech that never ends. So the command starts when a clearly
    louder voice does, and ends when the sound is back to how it was. room knows if many people are talking.
    rouse() is called when speech starts, and every second while it lasts. during(blocks, talking) is called with every block after that.
    """
    roused = float("-inf")
    crowd, last_level = None, 0.0
    waiting_blocks = getattr(mic, "pending", lambda: 0)
    blocks, started = [], time.monotonic()
    heard, began, last_speech = 0.0, None, None  # Counted in seconds of sound, not clock time.
    checked, complete, patience, unread = False, False, end_silence, 0
    loudest, softest, quiet_since = 0.0, float("inf"), None  # A drop in loudness shows the end of speech soonest.
    levels, background, talking_since, faded = [], None, None, 0
    while not stopped():
        if last_speech is None:
            if time.monotonic() - started > start_timeout or give_way():
                return None
        else:
            silence = heard - last_speech
            quiet = heard - quiet_since if quiet_since is not None else 0.0
            if early and not checked and unread <= 0 and (silence >= early_silence or quiet >= 0.08):
                answer = early(np.concatenate(blocks))
                checked, complete, patience = answer is not None, answer is True, end_silence if answer is True or answer is None else answer
                unread = 0 if checked else waiting_blocks()  # First all that was said meanwhile.
            if not waiting_blocks():  # Only decide once all sound up to now has been looked at.
                if (complete and max(silence, quiet) >= 0.16) or silence > patience or heard - began > max_seconds:
                    break
        block = mic.read()
        if block is None:
            if last_speech is not None and time.monotonic() - started > max_seconds + 5:
                break  # The microphone went away.
            continue
        if hear:
            hear(block)
        blocks.append(block)
        unread -= 1
        loudness = float(np.sqrt(np.mean(block.astype(np.float32) ** 2)))
        softest = min(softest, max(loudness, 1.0))
        is_quiet = last_speech is not None and loudness < loudest * 0.07 and loudness < max(softest * 3, loudest * 0.03)
        if is_quiet and quiet_since is None:
            quiet_since = heard
        elif not is_quiet:
            quiet_since = None
        heard += BLOCK / RATE
        recent = blocks[max(skip, len(blocks) - 5):]
        silence = _trailing_silence(np.concatenate(recent)) if recent else None
        if room:
            room.hear(block)
            crowd = room.crowd() if last_speech is None else crowd
            if crowd and last_speech is None and (loudness + last_level) / 2 < room.LOUDER * crowd:
                silence = None  # Only the people around.
            last_level = loudness
        if recent:
            levels.append(loudness)
        if silence is None or silence >= 0.3:
            talking_since = None
        elif talking_since is None:
            talking_since = heard
        elif heard - talking_since > 1.0 and len(levels) > 14:
            around = float(np.percentile(levels[-14:-2], 90))
            if min(levels[-2:]) > 3 * around:  # Someone much closer than whatever was talking until now.
                del blocks[:-6]
                background, loudest, began, last_speech, talking_since = around, loudness, heard, heard, heard
                checked, complete, patience = False, False, end_silence
        # Back to the music or talk from before? Quiet sounds inside words look like that too, but not for long.
        if crowd and last_speech is not None:
            faded = faded + 1 if loudness < room.AS_BEFORE * crowd and loudness < 0.7 * loudest else 0
            if faded == 4:
                last_speech = max(began, min(last_speech, heard - 4 * BLOCK / RATE))
        else:
            faded = faded + 1 if background is not None and loudness < 1.6 * background and loudness < 0.45 * loudest else 0
        if silence is not None and faded < 4:
            if last_speech is None:
                del blocks[:max(0, len(blocks) - before)]  # Drop the wait before the command.
                skip, began = 0, heard
                background = float(np.percentile(levels[:-4], 90)) if len(levels) > 12 else None
            last_speech = max(last_speech or 0, heard - silence)
            if rouse and heard - roused > 1.0:
                roused = heard
                rouse()
            loudest = max(loudest, loudness)
            if silence < 0.1 and not is_quiet:  # Still speaking, or speaking again.
                checked, complete, patience = False, False, end_silence
        elif last_speech is None and len(blocks) > 40:
            del blocks[:20]  # A long wait must not pile up silence.
            skip = 0
        if during and last_speech is not None:
            during(blocks, heard - last_speech < 0.1 and not is_quiet)
    return np.concatenate(blocks) if last_speech is not None and not stopped() else None


def polish(audio: np.ndarray, rate: int) -> np.ndarray:
    """Gives speech the sound of a computer talking through the speakers of a room.

    A copy that drifts slightly in time adds a shimmer, and a few quiet, quick echoes add the room.
    """
    tail = int(rate * 0.12)  # Room for the last echo to fade.
    dry = np.concatenate([audio.astype(np.float32) / 32768, np.zeros(tail, np.float32)])
    at = np.arange(len(dry), dtype=np.float32)
    drift = rate * (0.011 + 0.0012 * np.sin(2 * np.pi * 0.4 * at / rate))
    wet = dry + 0.22 * np.interp(at - drift, at, dry, left=0.0)
    for seconds, strength in ((0.019, 0.14), (0.031, 0.10), (0.047, 0.07), (0.071, 0.045)):
        delay = int(rate * seconds)
        wet[delay:] += strength * dry[:-delay]
    loudest = float(np.abs(wet).max())
    wet *= 0.85 / loudest if loudest > 0.85 else 1.0
    return (wet * 32767).astype(np.int16)


class JarvisVoice:
    """A natural British voice that runs on this PC."""

    def __init__(self, rate: int, effect: bool = False):
        self._effect = effect
        from piper_tts import PiperVoice, SynthesisConfig
        self._voice, self._telugu = PiperVoice.load(SPEAKER_MODEL), None
        self._load, self.speaks_telugu = PiperVoice.load, TELUGU_VOICE.exists()
        self._style = SynthesisConfig(length_scale=1 - 0.04 * max(-10, min(10, rate)), noise_scale=0.5,
                                      noise_w_scale=0.333, volume=0.9)
        self._played: dict[str, np.ndarray] = {}  # The same, with the effect already on.
        self._ready: dict[str, list] = {}  # Short replies that were spoken before start instantly.
        self.sound("Ready")  # The first sentence is slow, so get it out of the way.

    def sound(self, text: str):
        """Yields the audio a sentence at a time, so speaking can start before the rest is ready."""
        if text in self._ready:
            return self._ready[text]
        voice = self._voice
        if self.speaks_telugu and telugu.is_telugu(text):
            voice = self._telugu = self._telugu or self._load(TELUGU_VOICE)
        if len(text) > 60:
            return voice.synthesize(text, self._style)
        chunks = list(voice.synthesize(text, self._style))
        if len(self._ready) < 200:
            self._ready[text] = chunks
        return chunks

    def _finished(self, text: str, number: int, chunk) -> np.ndarray:
        if not self._effect:
            return chunk.audio_int16_array
        key = f"{number}:{text}"
        if key not in self._played:
            audio = polish(chunk.audio_int16_array, chunk.sample_rate)
            if len(text) > 60 or len(self._played) >= 200:
                return audio
            self._played[key] = audio
        return self._played[key]

    def say(self, text: str, stopped) -> None:
        import sounddevice as sd
        stream = None
        try:
            for number, chunk in enumerate(self.sound(text)):
                if stream is None:
                    stream = sd.OutputStream(samplerate=chunk.sample_rate, channels=1, dtype="int16", latency="low")
                    stream.start()
                audio, step = self._finished(text, number, chunk), chunk.sample_rate // 20
                for i in range(0, len(audio), step):
                    if stopped():
                        stream.abort()
                        return
                    stream.write(audio[i:i + step].reshape(-1, 1))
        finally:
            if stream:
                stream.close(ignore_errors=True) if stopped() else (stream.stop(), stream.close())


class WindowsVoice:
    """Windows' built-in text to speech, used if Jarvis's own voice isn't installed."""
    speaks_telugu = False

    def __init__(self, rate: int):
        from comtypes.client import CreateObject
        self._voice = CreateObject("SAPI.SpVoice")
        self._voice.Rate = max(-10, min(10, rate))

    def say(self, text: str, stopped) -> None:
        self._voice.Speak(text, 1 | 2 | 16)  # async, replace current speech, plain text
        while not self._voice.WaitUntilDone(50):
            if stopped():
                self._voice.Speak("", 1 | 2)
                return
