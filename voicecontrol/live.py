"""Watches the screen while the user speaks, so that a fresh picture is ready the moment they stop.

A picture of a large screen takes 0.2 seconds to take and to make ready for Claude. Claude takes still pictures and no video, so this is as live as it
gets: twice a second while someone talks to Jarvis, and never otherwise. The pictures stay in memory, and each one replaces the one before. One is sent
only when a request needs it, as always. (Sending them ahead was measured on 26 December 2026: 0.11 seconds quicker, for twice the cost.)
"""
from __future__ import annotations

import threading
import time

EVERY = 0.5  # Seconds between two pictures.
FRESH = 0.9  # Older ones don't count: the screen may have changed.


class Live:
    def __init__(self, take, ready=lambda picture: None):
        """take() makes a picture, and ready(picture) prepares it for being sent."""
        self._take, self._ready = take, ready
        self._newest, self._when, self._began = None, float("-inf"), float("-inf")
        self._lock, self._busy = threading.Lock(), False

    def watch(self) -> None:
        """Called again and again while the user speaks. Takes a picture beside it, if it is time for a new one."""
        now = time.monotonic()
        with self._lock:
            if self._busy or now - self._began < EVERY:
                return
            self._busy, self._began = True, now
        threading.Thread(target=self._one, daemon=True, name="live").start()

    def _one(self) -> None:
        began, picture = time.monotonic(), None
        try:
            picture = self._take()
            if picture is not None:
                self._ready(picture)
        except Exception:
            picture = None  # Then it is taken in the usual way when it is needed.
        with self._lock:
            self._busy = False
            if picture is not None:
                self._newest, self._when = picture, began  # As old as the moment it was begun.

    def picture(self):
        """The newest one, if it is fresh. None otherwise."""
        with self._lock:
            return self._newest if time.monotonic() - self._when <= FRESH else None

    def forget(self) -> None:
        with self._lock:
            self._newest, self._when = None, float("-inf")
