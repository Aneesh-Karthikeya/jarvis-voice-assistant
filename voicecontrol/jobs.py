"""Longer jobs: what was done so far, so that a job can be corrected while it runs, paused, and picked up again later."""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

MOST_JOBS = 6  # Paused ones that are kept. Older ones are forgotten.


@dataclass
class Job:
    task: str
    done: list[str] = field(default_factory=list)
    since: float = field(default_factory=time.monotonic)

    @property
    def name(self) -> str:
        """A few words, for talking about it."""
        words = re.sub(r"^(?:please |can you |could you |jarvis )+", "", self.task.partition(" (")[0], flags=re.I).split()
        return " ".join(words[:8]) + ("..." if len(words) > 8 else "")

    def correct(self, words: str) -> None:
        """The user has said something about it while it runs."""
        self.task += f' (The user has just said: "{words}". This is newer, so it counts more.)'


class Paused(Exception):
    """The user wants to go on with this later."""


_PAUSE = re.compile(r"(?:okay |ok |jarvis |please )*(?:pause|hold on|hold that|wait|one moment|just a (?:moment|second|minute)|leave (?:that|it) for (?:now|later)|not now|later|do (?:that|it) later)(?: (?:that|it|this|please|for now|a moment|a second|a minute|jarvis))*", re.I)
_CORRECTS = re.compile(r"^(?:no\b|not\b|actually\b|instead\b|wait,? \w+|sorry\b|i mean\b|i meant\b|make (?:it|that|them)\b|change (?:it|that|the)\b|use\b|also\b|and (?:also|then) (?:add|send|open|click|write|put|use|make|do|save|close|say|tell|choose|pick|search|type|go)\b|don'?t\b|only\b|without\b|with\b|add\b|write\b|say\b|send it to\b|the other\b|kaadu\b|kadu\b)"
                       r"|\b(?:instead|not that one|the other one)\W*$", re.I)
_GO_ON = re.compile(r"(?:okay |ok |now |jarvis |please )*(?:go on|continue|carry on|resume|go back|keep going|finish|get back)(?: (?:with|to))?(?: (?:it|that|what you were doing|(?:the |my |your )?(?:last |other )?(?:task|job|work)|(?:the |my )?(.+?)(?: (?:task|job))?))?", re.I)
_WHICH = re.compile(r"(?:what are you (?:working on|doing)|what (?:tasks|jobs) (?:do you have|are (?:there|open|left|paused))|(?:which|what) (?:tasks|jobs) are (?:open|left|paused|waiting)|list (?:the |your |my )?(?:tasks|jobs)|show (?:me )?(?:your|the) (?:open |paused )?(?:tasks|jobs))(?: (?:now|right now|at the moment))?", re.I)
_DROP = re.compile(r"(?:cancel|drop|forget|delete|remove) (?:(all|every)(?: (?:the|your|my))? (?:paused )?(?:tasks|jobs)|(?:the |my |that )?(.+? )?(?:task|job))", re.I)


def while_working(words: str) -> str | None:
    """What short words mean that are said while a job runs: "pause", "correct", or None for other talk."""
    words = words.replace("\u2019", "'").strip(" .!?,")
    if _PAUSE.fullmatch(words):
        return "pause"
    return "correct" if _CORRECTS.search(words) and len(words.split()) > 1 else None


def about_jobs(request: str) -> tuple[str, str] | None:
    """("go on" | "list" | "drop" | "drop all", which one)."""
    request = request.replace("\u2019", "'").strip(" .!?,")
    if _WHICH.fullmatch(request):
        return "list", ""
    if found := _DROP.fullmatch(request):
        return ("drop all", "") if found[1] else ("drop", (found[2] or "").strip())
    if found := _GO_ON.fullmatch(request):
        return "go on", (found[1] or "").strip()
    return None


class Jobs:
    """The jobs that wait to be picked up again, the latest first."""

    def __init__(self):
        self.waiting: list[Job] = []

    def keep(self, job: Job) -> None:
        self.waiting = [job, *(other for other in self.waiting if other is not job)][:MOST_JOBS]

    def find(self, name: str) -> Job | None:
        """The one that is meant, by a few of its words. Without a name, the latest."""
        if not name:
            return self.waiting[0] if self.waiting else None
        wanted = {word[:5] for word in re.findall(r"\w+", name.lower()) if len(word) > 2}
        scored = [(len(wanted & {word[:5] for word in re.findall(r"\w+", job.task.lower())}) / max(1, len(wanted)), -place, job) for place, job in enumerate(self.waiting)]
        best = max(scored, default=(0, 0, None), key=lambda one: one[:2])
        return best[2] if best[0] >= 0.5 else None

    def drop(self, job: Job) -> None:
        self.waiting = [other for other in self.waiting if other is not job]

    def spoken(self) -> str:
        if not self.waiting:
            return "Nothing is waiting"
        names = [job.name for job in self.waiting]
        return ("One task is waiting: " if len(names) == 1 else f"{len(names)} tasks are waiting: ") + "; ".join(names) + '. Say "go on" for the latest'
