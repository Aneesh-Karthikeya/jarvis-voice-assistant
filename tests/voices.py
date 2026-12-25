"""Computer speech for tests, as 16 kHz sound. Nothing is played aloud."""
import os
import tempfile
import wave

import numpy as np

_jarvis = None


def far(clip: np.ndarray) -> np.ndarray:
    """The same speech from across a room: echoes, and lost high tones."""
    clip = clip.astype(np.float64)
    out = clip.copy()
    for delay, strength in ((400, .5), (900, .35), (1700, .25), (2900, .15)):
        out[delay:] += strength * clip[:-delay]
    return np.convolve(out, np.ones(4) / 4, "same")


def _windows_voice(speaker, number: int):
    if number < 2:
        return speaker.GetVoices().Item(number)
    from comtypes.client import CreateObject
    newer = CreateObject("SAPI.SpObjectTokenCategory")
    newer.SetId(r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech_OneCore\Voices", False)
    found = newer.EnumerateTokens()
    name = {3: "Heera", 4: "Ravi"}[number]
    return next(found.Item(i) for i in range(found.Count) if name in found.Item(i).GetDescription())


def speak(text: str, voice: int = 0, noise: float = 40, rate: int = 0) -> np.ndarray:
    """voice 0 and 1 are the American Windows voices, 2 is Jarvis's own British one, 3 and 4 are Indian English (if Windows has them).

    rate goes from -10 (slow) to 10 (fast). Silence around the words is cut off."""
    global _jarvis
    if voice == 2:
        from voicecontrol.speech import JarvisVoice
        _jarvis = _jarvis or JarvisVoice(1)
        chunks = list(_jarvis.sound(text))
        audio = np.concatenate([chunk.audio_int16_array for chunk in chunks])
        audio = np.interp(np.arange(0, len(audio) - 1, chunks[0].sample_rate / 16000), np.arange(len(audio)), audio) * 0.5
    else:
        from comtypes.client import CreateObject
        path = os.path.join(tempfile.gettempdir(), f"jarvis-test-{os.getpid()}.wav")
        speaker, file = CreateObject("SAPI.SpVoice"), CreateObject("SAPI.SpFileStream")
        file.Format.Type = 18
        file.Open(path, 3)
        speaker.Voice, speaker.Rate = _windows_voice(speaker, voice), rate
        speaker.AudioOutputStream = file
        speaker.Speak(text)
        file.Close()
        with wave.open(path) as recording:
            audio = np.frombuffer(recording.readframes(recording.getnframes()), np.int16).astype(np.float64)
        os.remove(path)
    loud = np.flatnonzero(np.abs(audio) > 300)
    audio = audio[loud[0]:loud[-1] + 1]
    return (audio + np.random.default_rng(len(text)).normal(0, noise, len(audio))).clip(-32768, 32767).astype(np.int16)


_telugu = {}


def speak_telugu(text: str, who: str = "venkatesh") -> np.ndarray:
    """Telugu speech. padmavathi is a woman's voice, venkatesh a man's."""
    from voicecontrol.settings import SPEAKER_MODEL
    if who not in _telugu:
        from piper_tts import PiperVoice
        _telugu[who] = PiperVoice.load(SPEAKER_MODEL.with_name(f"te_IN-{who}-medium.onnx"))
    chunks = list(_telugu[who].synthesize(text))
    audio = np.concatenate([chunk.audio_int16_array for chunk in chunks]).astype(np.float64)
    audio = np.interp(np.arange(0, len(audio) - 1, chunks[0].sample_rate / 16000), np.arange(len(audio)), audio)
    loud = np.flatnonzero(np.abs(audio) > 300)
    return audio[loud[0]:loud[-1] + 1]


CHATTER = ("The harvest was good this year", "I have a class at nine tomorrow", "She closed the door and left", "What did the professor say about the exam", "They opened a new shop near the station",
           "Did you finish the assignment for Monday", "Pass me the charger when you are done", "The bus was late again so I missed the first hour")
TELUGU_CHATTER = ("వాడు రేపు వస్తాను అన్నాడు", "నేను అన్నం తిన్నాను", "అమ్మ మార్కెట్ కి వెళ్ళింది", "రేపు కాలేజీకి సెలవు", "ఈ సినిమా చాలా బాగుంది", "నువ్వు ఎక్కడ ఉన్నావు", "సార్ ఈ రోజు క్లాస్ తీసుకోరు అంట", "ఫోన్ చార్జింగ్ అయిపోయింది")


def crowd(seconds: int = 24, people: int = 10, seed: int = 3) -> np.ndarray:
    """A full classroom: many people talking at once in English and Telugu, some nearer than others. Its average loudness is 1."""
    random, total = np.random.default_rng(seed), np.zeros(16000 * seconds)
    said = [speak(text, (0, 1, 3, 4)[n % 4], 0).astype(np.float64) for n, text in enumerate(CHATTER)] + [speak_telugu(text, ("padmavathi", "venkatesh")[n % 2]) for n, text in enumerate(TELUGU_CHATTER)]
    said = [clip / np.sqrt(np.mean(clip ** 2)) for clip in said]
    for person in range(people):
        line = []
        while sum(map(len, line)) < len(total):
            line += [np.interp(np.arange(0, len(clip := said[random.integers(len(said))]) - 1, 1 + 0.12 * (person % 3 - 1)), np.arange(len(clip)), clip), np.zeros(random.integers(2000, 16000))]
        total += far(np.concatenate(line)[:len(total)]) * random.uniform(0.35, 1.0)
    return total / np.sqrt(np.mean(total ** 2))
