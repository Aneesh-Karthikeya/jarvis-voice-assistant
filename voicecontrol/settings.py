"""User settings, stored in settings.json next to main.py."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, fields
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent
SETTINGS_FILE = APP_DIR / "settings.json"

# Everything the app uses or creates stays inside its own folder.
MODELS_DIR = APP_DIR / "models"
SPEECH_DIR = MODELS_DIR / "speech"
WAKE_DIR = MODELS_DIR / "wake"
VOICE_MODEL = MODELS_DIR / "voice" / "voxceleb_resnet34_LM.onnx"
VOICE_PROFILE = APP_DIR / "voice profile.dat"
SPEAKER_MODEL = MODELS_DIR / "speaker" / "en_GB-alan-medium.onnx"  # Jarvis's own voice
TELUGU_VOICE = SPEAKER_MODEL.with_name("te_IN-venkatesh-medium.onnx")  # For answers to commands in Telugu
TELUGU_DIR = MODELS_DIR / "telugu"  # Free speech in Telugu, and translating.
HANDS_DIR = MODELS_DIR / "hands"  # For finger control.
AI_DIR = MODELS_DIR / "ai"
OLLAMA_DIR = APP_DIR / "ollama"
SCREENSHOTS_DIR = APP_DIR / "Screenshots"
NOTES_FILE = APP_DIR / "Voice Notes.txt"

SPEECH_REPO = "mobiuslabsgmbh/faster-whisper-large-v3-turbo"


@dataclass
class Settings:
    wake_word: str = "hey_jarvis"
    wake_threshold: float = 0.5
    hotkey: str = "ctrl+alt+j"
    microphone: str | None = None  # None = Windows default microphone
    language: str = "en"
    telugu: bool = True  # also understand commands in Telugu, and answer those in Telugu
    ai_model: str = "qwen3.5:4b"
    ollama_url: str = "http://127.0.0.1:11500"  # not Ollama's usual port, so the two never mix
    voice_replies: bool = True
    voice_rate: int = 3  # -10 (slow) to 10 (fast)
    voice_effect: bool = True  # the polished sound of an AI in a room
    confirm_timeout_seconds: int = 20
    keep_listening_seconds: int = 120  # after the last command; 0 = one command per wake word
    call_me: str = "Boss"
    city: str = ""  # for the weather
    start_with_windows: bool = True
    show_face: bool = True  # the face at the top right while Jarvis is active
    browser: str = ""  # where websites open: chrome, edge, firefox or brave. Empty = the one that is open, or else Windows' own choice
    see_screen: bool = True  # the AI may look at the screen when a request is about it
    big_brain: bool = True  # may hard requests go to a large AI in the cloud? Only once there is a key for Claude or Gemini
    use_claude: bool = False  # Claude, with the user's own API key. Turned on in the window
    claude_model: str = ""  # sonnet, opus or haiku. Empty = the one that did best in the tests
    claude_may_ask: bool = False  # may the user's own Claude ask Jarvis to do things?
    only_app: str = ""  # the AI sees only this app, and everything else is black. Empty = the whole screen
    only_my_voice: bool = True  # used once a voice has been learned
    voice_match_threshold: float | None = None  # None = worked out while learning the voice

    @classmethod
    def load(cls) -> "Settings":
        settings = cls()
        try:
            data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except FileNotFoundError:
            settings.save()
            return settings
        except (OSError, json.JSONDecodeError):
            return settings  # Unreadable file: use defaults, leave the file alone.
        for field in fields(cls):
            if field.name in data:
                setattr(settings, field.name, data[field.name])
        if any(field.name not in data for field in fields(cls)):
            settings.save()  # Show settings added by a newer version in the file.
        return settings

    def save(self) -> None:
        SETTINGS_FILE.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

    @property
    def wake_phrase(self) -> str:
        return self.wake_word.replace("_", " ").title()
