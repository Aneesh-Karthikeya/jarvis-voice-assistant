"""No test may open anything on the user's screen. On 26 December 2026 two of them opened YouTube and Gmail in the user's own browser, because the
way of opening had changed and they still held back only the old one. So here every way is held back, whatever a test forgets."""
import os
import webbrowser


def _never(what, *_, **__):
    raise AssertionError(f"a test tried to open {what!r} for real")


os.startfile = _never
webbrowser.open = _never

# What the tests say must never be learned as the user's own way of speaking.
import tempfile as _tempfile
from pathlib import Path as _Path

from voicecontrol import ownway as _ownway, sounds as _sounds

_ownway.PRACTICED = _Path(_tempfile.gettempdir()) / "jarvis-test-way" / "never written.txt"
_sounds.FILE = _Path(_tempfile.gettempdir()) / "jarvis-test-way" / "never written.dat"
_ownway.FILE = _Path(_tempfile.gettempdir()) / "jarvis-test-way" / "never written.json"
