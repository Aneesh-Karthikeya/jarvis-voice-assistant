"""Hands questions and project work to the user's own Claude desktop app.

Uses the links that the Claude app offers for this. They fill in the message, and the user sends it, so
nothing goes to Claude until the user has seen it. Jarvis never touches the Claude login.
"""
from __future__ import annotations

import os
import re
import time
from pathlib import Path
from urllib.parse import quote

from .actions import ALWAYS, SAFE, ActionError, choice, text, tool
from .extras import _Clipboard, _read, _selected, _write
from .settings import APP_DIR

PROJECTS_FILE = APP_DIR / "claude projects.json"  # The user's names for their projects on claude.ai.
LONGEST = 1900  # Windows refuses to open much longer links.
CODE = {".py", ".js", ".ts", ".tsx", ".jsx", ".html", ".css", ".java", ".c", ".cpp", ".cs", ".go", ".rs", ".php", ".rb", ".sql", ".ipynb", ".kt",
        ".swift", ".sh", ".ps1", ".bat"}


def _link(place: str, words: str = "", folder: Path | None = None) -> tuple[str, bool]:
    """A link into the Claude app, and whether all the words fitted in it."""
    end = f"&folder={quote(str(folder), safe='')}" if folder else ""
    link, fits = f"claude://{place}?q={quote(words, safe='')}{end}", True
    while len(link) > LONGEST and words:
        words, fits = words[:int(len(words) * 0.9)], False
        link = f"claude://{place}?q={quote(words, safe='')}{end}"
    return link, fits


def _open(link: str) -> None:
    try:
        os.startfile(link)
    except OSError:
        raise ActionError("I couldn't open the Claude app. Is it installed?") from None


def is_code(folder: Path) -> bool:
    """Is this a programming project, rather than documents?"""
    if (folder / ".git").exists() or (folder / "package.json").exists():
        return True
    seen = 0
    for _root, folders, files in os.walk(folder):
        folders[:] = [name for name in folders if not name.startswith(".") and name not in ("node_modules", "__pycache__")]
        for name in files:
            if Path(name).suffix.lower() in CODE:
                return True
            seen += 1
            if seen > 400:
                return False
    return False


@tool("Put a question or task into a new chat in the user's Claude app, only when they name Claude, and send it.",
      {"question": text("What to ask Claude, in the user's words"), "with_page": {"type": "boolean", "description": "true to give Claude the text of the page or document in front as well, such as an assignment"}}, optional=["with_page"])
def ask_claude(ctx, question, with_page=False):
    extra = ""
    if with_page:
        from . import controls, winapi
        window = winapi.current_window()
        extra = controls.page_text(window.hwnd) if window else ""
        if not extra:
            raise ActionError("this app doesn't give me the text of that page. Select the text first")
    if not extra and re.search(r"\b(this|that|these|it|the selected|the selection)\b", question, re.I):
        with _Clipboard() as board:
            extra = _selected(board)  # What the user has selected, if anything.
    words = question[:1].upper() + question[1:]
    link, fits = _link("claude.ai/new", f"{words}\n\n{extra}" if extra else words)
    if fits:
        _open(link)
        return "It's sent to Claude" if _send(ctx, words) else "It's ready in Claude. Say send it when you're happy"
    link, _ = _link("claude.ai/new", words)  # Too long for a link: the question goes in, and then the text is pasted.
    _open(link)
    if _send(ctx, words, extra):
        return "It's sent to Claude, with the text"
    import win32clipboard as board
    board.OpenClipboard()
    try:
        board.EmptyClipboard()
        board.SetClipboardText(extra, board.CF_UNICODETEXT)
    finally:
        board.CloseClipboard()
    return "The question is in Claude. The text was long, so I copied it. Press control V to add it, then say send it"


def _send(ctx, words: str, more: str = "", seconds: float = 7) -> bool:
    """Add a long text, and send the question. Only if the cursor is surely in the new chat, with the question in it: the user may be typing in another
    one. False if it isn't, or if the user stops it."""
    from . import controls
    from .actions import _press

    def there() -> str:
        return " ".join((controls.focused_text() or "").split())
    start, until = " ".join(words.split())[:60], time.monotonic() + seconds
    while start not in there():
        if time.monotonic() > until or getattr(ctx, "stopped", lambda: False)():
            return False
        time.sleep(0.15)
    if more:
        before = len(there())
        with _Clipboard() as board:
            board.put("\n\n" + more)
            _press(["ctrl", "end"])
            _press(["ctrl", "v"])
            time.sleep(0.6)  # Let the app take it before the clipboard goes back.
        if start not in there() and len(there()) <= before:
            return False
    review = getattr(ctx, "review", None)
    if review and not review("Send this to Claude"):
        return False
    if start not in there():  # Another chat came to the front meanwhile.
        return False
    _press(["enter"])
    return True


@tool("Open the user's Claude app on one of their project folders, with a task filled in. The user sends it.",
      {"project": text("Name of the project or folder"), "task": text("What Claude should do there. May be empty."),
       "kind": choice("Claude Code for programming, Cowork for documents. Leave out to choose by what is in the folder.", "code", "cowork")},
      optional=["task", "kind"])
def claude_project(ctx, project, task="", kind=None):
    from .system import find_folder
    folder = find_folder(project)
    if folder is None:
        if not task and project.lower() in _read(PROJECTS_FILE, {}):
            return open_claude_project(ctx, project)
        raise ActionError(f"I couldn't find a project folder called {project}")
    kind = kind or ("code" if is_code(folder) else "cowork")
    link, _ = _link(f"{kind}/new", task[:1].upper() + task[1:], folder)
    _open(link)
    ready = "Check the task, then say send it" if task else "Tell Claude what you'd like"
    return f"I opened {folder.name.replace('_', ' ')} in Claude. Allow the folder if it asks. {ready}"


@tool("Remember the claude.ai project whose link the user copied, under a name.", {"name": text("The user's name for it")})
def save_claude_project(ctx, name):
    with _Clipboard() as board:
        copied = board.words()
    found = re.search(r"claude\.ai/project/([0-9a-f]{8}-[0-9a-f-]{27})", copied, re.I)
    if not found:
        raise ActionError("Copy the project's link from claude.ai first, then ask me again")
    name = name.strip(" .\"'").lower()
    _write(PROJECTS_FILE, {**_read(PROJECTS_FILE, {}), name: found[1].lower()})
    return f"Saved. Say open my Claude project {name}"


@tool("Open one of the user's saved claude.ai projects in the Claude app.", {"name": text("The user's name for it")})
def open_claude_project(ctx, name):
    projects, wanted = _read(PROJECTS_FILE, {}), name.strip(" .").lower()
    if wanted not in projects:
        raise ActionError(f"I don't know a Claude project called {name}. Copy its link from claude.ai, then say: save this Claude project as {name}")
    _open(f"claude://claude.ai/project/{projects[wanted]}")
    return f"Opening {wanted} in Claude"


@tool("Let the user's own Claude ask Jarvis to do things on this PC, or stop that.", {"on": {"type": "boolean", "description": "true to allow it, false to stop it"}}, risk=lambda a: ALWAYS if a["on"] else SAFE,
      describe=lambda a: "Let your Claude ask me to do things on this PC. I still ask you before anything risky")
def claude_access(ctx, on):
    ctx.settings.claude_may_ask = on
    ctx.settings.save()
    if not on:
        ctx.bridge.stop()
        return "Claude can't ask me for anything any more"
    ctx.bridge.start()
    return "Your Claude may ask me now. The README says how to connect it once"
