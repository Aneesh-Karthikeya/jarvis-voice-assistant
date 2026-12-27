"""Keeping an eye on something while the user does other things: "tell me when the download is done". Also what he did, and whether he is well.

The screen is looked at every few seconds, only if it changed, and only while Jarvis isn't busy. Pictures are forgotten at once.
"""
from __future__ import annotations

import re
import shutil
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path

from . import winapi
from .actions import ActionError, choice, text, tool

EVERY, LONGEST, MOST = 3.0, 3 * 3600, 5  # Seconds between two looks, how long at most, and how many things at the same time.
UNFINISHED = {".crdownload", ".part", ".partial", ".download", ".opdownload"}


def running_downloads(folder: Path | None = None) -> set[Path]:
    """Downloads that a browser is still working on."""
    folder = folder or winapi.known_folder("downloads")
    try:
        return {path for path in folder.iterdir() if path.suffix.lower() in UNFINISHED}
    except OSError:
        return set()


class Watch:
    """One thing to wait for."""

    def __init__(self, what: str, downloads: set[Path] = frozenset()):
        self.what, self.downloads, self.since = what, set(downloads), time.monotonic()
        self.yes = 0  # How often in a row it seemed to be so. Once may be a mistake.

    def done_message(self) -> str:
        return f"You wanted to know when {self.what}. It's so far now" if not self.downloads else "The download is finished"


class Watcher:
    """Looks after all of them in one thread, which only runs while there is something to wait for."""

    def __init__(self, look, is_true, busy, announce):
        self._look, self._is_true, self._busy, self._announce = look, is_true, busy, announce
        self.watches: list[Watch] = []
        self._thread, self._last = None, None

    def add(self, watch: Watch) -> None:
        self.watches = [*self.watches, watch][-MOST:]
        if not (self._thread and self._thread.is_alive()):
            self._thread = threading.Thread(target=self._run, daemon=True, name="watcher")
            self._thread.start()

    def clear(self) -> int:
        count, self.watches = len(self.watches), []
        return count

    def _run(self) -> None:
        while self.watches:
            time.sleep(EVERY)
            try:
                self.check()
            except Exception:
                pass  # For example while the PC is locked. The next look may work.

    def check(self) -> None:
        """One round."""
        from .brain import _differs, _outline
        now, waiting = time.monotonic(), []
        for watch in list(self.watches):
            if now - watch.since > LONGEST:
                self._finish(watch, f"I stopped waiting for this, because it took too long: {watch.what}")
            elif watch.downloads:
                if not any(path.exists() for path in watch.downloads):
                    self._finish(watch, watch.done_message())
            else:
                waiting.append(watch)
        if not waiting or self._busy():
            return
        picture = self._look()
        if picture is None:
            return
        seen = _outline(picture.data)
        changed, self._last = _differs(self._last, seen), seen
        for watch in waiting:
            if not changed and not watch.yes and now - watch.since > 2 * EVERY:
                continue  # Nothing new to see.
            watch.yes = watch.yes + 1 if self._is_true(watch.what, picture.data) else 0
            if watch.yes >= 2:
                self._finish(watch, watch.done_message())

    def _finish(self, watch: Watch, message: str) -> None:
        if watch in self.watches:
            self.watches = [other for other in self.watches if other is not watch]
            self._announce(message)


@tool("Keep an eye on the screen and tell the user when something has happened, such as a download or an installation being done. Not for a time of day.",
      {"what": text("What to wait for, as a sentence, such as 'the download is finished'")})
def watch_for(ctx, what):
    what = what.strip(" .?!")
    files = running_downloads() if re.search(r"\bdownload", what, re.I) else set()
    if not files and not ctx.settings.see_screen:
        raise ActionError("For that I need to see your screen. Turn on See screen in my window")
    ctx.watcher.add(Watch(what, files))
    return "I'll tell you" if files else "I'll keep an eye on the screen and tell you. Leave it visible"


@tool("Stop waiting for something on the screen, or say what is being waited for.", {"action": choice("What to do", "stop", "list")})
def change_watches(ctx, action):
    waiting = [watch.what for watch in ctx.watcher.watches]
    if not waiting:
        return "I'm not waiting for anything"
    if action == "list":
        return "I'm waiting until " + "; and until ".join(waiting)
    ctx.watcher.clear()
    return "Okay, I'm not waiting any more"


# --- What he did -----------------------------------------------------------------

class History:
    """What was asked and what he did, only until he is closed."""

    def __init__(self, most: int = 60):
        self._all: deque = deque(maxlen=most)

    def note(self, asked: str, did: list[str], took: float) -> None:
        self._all.append((datetime.now(), asked, did, took))

    def last(self, many: int = 1) -> str:
        if not self._all:
            return "Nothing yet since I was started"
        lines = [f'{when:%I:%M %p}'.lstrip("0") + f', "{asked}"' + (f": {', '.join(did)}" if did else "") for when, asked, did, _ in list(self._all)[-many:]]
        return ("The last thing was at " if many == 1 else "Here is what I did. ") + ". ".join(lines)

    def speed(self) -> str:
        times = sorted(took for *_, took in self._all)
        if len(times) < 3:
            return "Ask me again after a few commands"
        return f"Half of your last {len(times)} commands were done within {times[len(times) // 2]:.1f} seconds, and nine of ten within {times[int(len(times) * 0.9)]:.1f}"


@tool("Say what Jarvis did last, what he did since he was started, or how quick he was.", {"what": choice("What to tell", "last", "all", "speed")})
def what_i_did(ctx, what):
    return ctx.history.speed() if what == "speed" else ctx.history.last(1 if what == "last" else 8)


# --- Is everything all right? ------------------------------------------------------

def find_problems(ctx) -> tuple[list[str], list[str]]:
    """(what works, what doesn't and what helps)."""
    import psutil
    good, bad = [], []
    if ctx.recognizer is None:
        bad.append("I can't understand speech. Run the installation again")
    elif ctx.recognizer.device == "graphics card":
        good.append("hearing on your graphics card")
    else:
        bad.append("I'm hearing with the processor, which is slow. Is another program filling the graphics card?")
    mic = ctx.mic
    if mic is None or not mic.on:
        bad.append("the microphone is off")
    elif mic.level <= 0.00001:
        bad.append(f"no sound comes from {mic.using or 'the microphone'}")
    else:
        good.append("the microphone")
    if ctx.matcher is None or not ctx.matcher.learned:
        bad.append("I don't know your voice yet. Click Learn my voice")
    elif ctx.settings.telugu and ctx.matcher.telugu is None:
        bad.append("I know your voice only in English. Click Learn my voice, and read the five Telugu sentences")
    else:
        good.append("your voice")
    if ctx.brain is None or ctx.brain.died() or not ctx.brain._running():
        bad.append("the AI isn't running. Close and start me again")
    else:
        good.append("the AI")
    if ctx.settings.telugu and ctx.free_telugu is None:
        bad.append("free Telugu isn't loaded")
    if not ctx.settings.see_screen:
        bad.append("I may not see the screen. Turn on See screen in my window")
    if ctx.settings.only_app:
        bad.append(f"I see only {ctx.settings.only_app}. Say look at everything to change that")
    free, memory = shutil.disk_usage(Path(__file__).anchor).free / 1e9, psutil.virtual_memory()
    if free < 5:
        bad.append(f"the disk is nearly full, with {free:.0f} gigabytes free")
    if memory.percent > 94:
        bad.append(f"the PC's memory is {memory.percent:.0f} percent full, so everything gets slow. Close a few programs")
    return good, bad


@tool("Check whether Jarvis himself works well: microphone, hearing, voice, AI, disk and memory, and say what would help.")
def check_yourself(ctx):
    good, bad = find_problems(ctx)
    if not bad:
        return "I'm fine. Everything works: " + ", ".join(good)
    return ("One thing: " if len(bad) == 1 else f"{len(bad)} things: ") + ". ".join(one[:1].upper() + one[1:] for one in bad) + ". The rest works"
