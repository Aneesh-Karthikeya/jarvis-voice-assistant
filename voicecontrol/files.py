"""Work on many files at once: find them by what is in them, sort them into folders, put them back, and attach them.

What is written in the files is only compared by Windows' own index, on this PC. Whoever asked gets names, places and dates, never the text.
"""
from __future__ import annotations

import fnmatch
import os
import re
import shutil
import time
from datetime import datetime
from pathlib import Path

from . import winapi
from .actions import CONFIRM, SKIP_FOLDERS, ActionError, choice, number, search_files, similarity, text, tool
from .settings import APP_DIR
from .system import _check_ours, _file_or_folder, find_folder

KINDS = {"pdf": (".pdf",), "word": (".docx", ".doc", ".odt", ".rtf"), "excel": (".xlsx", ".xls", ".csv", ".ods"), "powerpoint": (".pptx", ".ppt", ".odp"), "text": (".txt", ".md"),
         "picture": (".jpg", ".jpeg", ".png", ".gif", ".webp", ".heic", ".bmp"), "video": (".mp4", ".mkv", ".mov", ".avi", ".webm"), "music": (".mp3", ".wav", ".m4a", ".flac", ".ogg"),
         "zip": (".zip", ".rar", ".7z"), "program": (".exe", ".msi")}
MOST = 500  # Files in one go.
_moved: list[tuple[Path, Path]] = []  # What was moved last, from where and to where.
_made: list[Path] = []  # The folders that were made for it.


# --- Finding -----------------------------------------------------------------

def _roots() -> list[Path]:
    return [winapi.known_folder(name) for name in winapi.KNOWN_FOLDERS]


def written_in(words: str, most: int = 60) -> list[Path]:
    """Files with all these words in them, the best first, from the index that Windows keeps on this PC."""
    import pythoncom
    from win32com.client import Dispatch
    wanted = [word for word in re.findall(r"[^\W_]+", words) if len(word) > 1][:8]
    if not wanted:
        return []
    inside = " AND ".join(f'"{word}*"' for word in wanted)  # Only letters and digits are left in them, so nothing can break out of the quotes.
    places = " OR ".join("SCOPE='file:{}'".format(str(root).replace("\\", "/").replace("'", "''")) for root in _roots())
    pythoncom.CoInitialize()
    try:
        connection = Dispatch("ADODB.Connection")
        connection.Open("Provider=Search.CollatorDSO;Extended Properties='Application=Windows';")
        try:
            rows = Dispatch("ADODB.Recordset")
            rows.Open(f"SELECT TOP {most} System.ItemPathDisplay FROM SYSTEMINDEX WHERE ({places}) AND CONTAINS(*,'{inside}') ORDER BY System.Search.Rank DESC", connection)
            found = []
            while not rows.EOF:
                found.append(Path(str(rows.Fields.Item(0).Value)))
                rows.MoveNext()
            rows.Close()
        finally:
            connection.Close()
    except pythoncom.com_error:
        raise ActionError("Windows' search isn't working just now, so I can only look for names") from None
    finally:
        pythoncom.CoUninitialize()
    return [path for path in found if path.is_file() and APP_DIR not in path.parents]


def _all_files(seconds: float = 5.0):
    deadline, seen = time.monotonic() + seconds, set()
    for top in _roots():
        for root, folders, files in os.walk(top):
            if time.monotonic() > deadline:
                return
            folders[:] = [f for f in folders if not f.startswith(".") and f.lower() not in SKIP_FOLDERS and Path(root, f) != APP_DIR]
            for name in files:
                path = Path(root, name)
                if path not in seen and not name.startswith((".", "~$")) and name.lower() != "desktop.ini":
                    seen.add(path)
                    yield path


def _with_words(name: str) -> list[Path]:
    """Files that have every word of this in their name, in any order: "math notes" is "Notes of maths, unit 2.pdf". The newest first."""
    wanted = [word for word in re.findall(r"[^\W_]+", name.lower()) if word not in ("the", "my", "file", "of", "a", "for")]
    if not wanted:
        return []

    def fits(path):
        words = re.findall(r"[^\W\d_]+|\d+", path.name.lower())
        return all(any(one == word or len(word) > 2 and one.startswith(word) or len(one) > 3 and word.startswith(one) for one in words) for word in wanted)
    return sorted(filter(fits, _all_files()), key=_changed, reverse=True)


def _changed(path: Path) -> float:
    """When it came here or was changed last. A download keeps the older date of the two."""
    try:
        facts = path.stat()
    except OSError:
        return 0.0
    return max(facts.st_mtime, facts.st_ctime)


def look_for(name: str = "", inside: str = "", kind: str = "", days: int | None = None, most: int = 8) -> list[Path]:
    """The files that fit everything that is known about them. By name and by words the best come first, else the newest."""
    if not (inside or kind or days):
        return (search_files(name) or _with_words(name))[:most]
    if inside:
        found = written_in(inside)
        if name:
            found = [path for path in found if max(similarity(name, path.name), similarity(name, path.stem)) >= 0.7]
    elif name:
        found = search_files(name, limit=60)
    else:
        found = list(_all_files())
    if name and not found and not inside:
        found = _with_words(name)
    if kind:
        found = [path for path in found if path.suffix.lower() in KINDS[kind]]
    if days:
        found = [path for path in found if _changed(path) >= time.time() - days * 86400]
    return (found if name or inside else sorted(found, key=_changed, reverse=True))[:most]


@tool("Find files in Desktop, Documents, Downloads, Pictures, Music and Videos: by name, by words that are written in them, by kind, or the newest ones.",
      {"name": text("Part of the file name, if it is known"), "inside": text("Words that are written in the file, such as its topic"), "kind": choice("What kind of file", *KINDS), "days": number("Only those of the last so many days: 1 for today")},
      optional=["name", "inside", "kind", "days"])
def find_files(ctx, name="", inside="", kind="", days=None):
    if not (name or inside or kind or days):
        raise ActionError("I need a name, a topic or a kind to look for")
    matches = look_for(name, inside, kind, days)
    if not matches:
        raise ActionError(f"I couldn't find a file called {name}" if name and not inside else f"I found no file about {inside}" if inside else "I found no such file")
    return "Found: " + "; ".join(f"{path} ({datetime.fromtimestamp(_changed(path)):%d %b %Y, %H:%M})" if inside or kind or days else str(path) for path in matches)


# --- Sorting many files at once ----------------------------------------------

def _free(path: Path, taken: set[Path]) -> Path:
    """The same name, or with a number after it if there is one already."""
    fresh, count = path, 2
    while fresh.exists() or fresh in taken:
        fresh, count = path.with_name(f"{path.stem} ({count}){path.suffix}"), count + 1
    return fresh


def plan(folder: str, groups: list[str]) -> list[tuple[Path, Path]]:
    """(from, to) for every file, or an ActionError if anything about it isn't right. Nothing is moved yet."""
    source = find_folder(folder)
    if source is None:
        raise ActionError(f"I couldn't find a folder called {folder}")
    _allowed(source)
    files = sorted(path for path in source.iterdir() if path.is_file() and path.name.lower() != "desktop.ini" and not path.name.startswith("~$"))
    moves, gone, taken = [], set(), set()
    for group in groups:
        name, *wanted = [part.strip() for part in group.split("|")]
        parts = re.split(r"[\\/]", name) if not Path(name).is_absolute() else []
        if any(re.search(r'[:*?"<>]', part) or not part.strip(". ") for part in parts) or not name:
            raise ActionError(f"{name or 'Nothing'} can't be used as a folder name")
        target = source.joinpath(*parts) if parts else Path(name)
        _allowed(target)
        for pattern in filter(None, wanted):
            fitting = [path for path in files if path not in gone and (path.name.lower() == pattern.lower() or fnmatch.fnmatch(path.name.lower(), pattern.lower()))]
            if not fitting and "*" not in pattern and "?" not in pattern:
                raise ActionError(f"There is no {pattern} in {source.name}. Nothing was moved")
            for path in fitting:
                gone.add(path)
                if target != path.parent:
                    fresh = _free(target / path.name, taken)
                    taken.add(fresh)
                    moves.append((path, fresh))
    if not moves:
        raise ActionError("There is nothing to move")
    if len(moves) > MOST:
        raise ActionError(f"That is more than {MOST} files. Do it in parts")
    return moves


def _allowed(folder: Path) -> None:
    if ".." in folder.parts:
        raise ActionError("I only change files inside your own folders")
    if folder not in _roots():
        _check_ours(folder)
    if folder == APP_DIR or APP_DIR in folder.parents:
        raise ActionError("That belongs to me, so I'll leave it where it is")


def _in_words(args: dict) -> str:
    try:
        moves = plan(args["folder"], args["groups"])
    except ActionError as problem:
        return f"Move files in {args['folder']}: {problem}"
    into: dict[str, list[str]] = {}
    for path, target in moves:
        into.setdefault(target.parent.name, []).append(path.name)
    return f"Move {len(moves)} file{'s' * (len(moves) != 1)} in {find_folder(args['folder']).name} into {len(into)} folder{'s' * (len(into) != 1)}\n" + "\n".join(f"{name}: {', '.join(files[:6])}{f' and {len(files) - 6} more' if len(files) > 6 else ''}" for name, files in into.items())


@tool("Sort or move many files of one folder into other folders, all at once. Missing folders are made. Never replaces anything, and it can be put back.",
      {"folder": text("The folder the files are in, by name or full path"),
       "groups": {"type": "array", "items": {"type": "string"}, "description": "One for each target folder: its name, then its files or patterns, with | between them: 'Invoices | bill 3.pdf | *invoice*'. A name is a folder inside this one, a full path is any other. A file goes to the first that fits."}},
      risk=CONFIRM, describe=_in_words, prepare=lambda folder, groups: {"folder": folder, "groups": groups} if plan(folder, groups) else {})
def arrange_files(ctx, folder, groups):
    moves = plan(folder, groups)
    made = []
    for target in dict.fromkeys(to.parent for _, to in moves):
        for parent in [*reversed(target.parents), target]:
            if not parent.exists():
                parent.mkdir()
                made.append(parent)
    done, stuck = _move(moves)
    if done:
        _moved[:], _made[:] = done, made
    if not done:
        raise ActionError("Those files are in use, so I couldn't move them")
    left = f". {len(stuck)} stayed, because they are in use: {', '.join(path.name for path in stuck[:5])}" if stuck else ""
    return f"Moved {len(done)} files into {len({to.parent for _, to in done})} folders{left}"


def _move(moves) -> tuple[list[tuple[Path, Path]], list[Path]]:
    """What was moved, and what stayed where it was."""
    done, stuck = [], []
    for path, target in moves:
        try:
            if target.exists():
                raise OSError
            shutil.move(str(path), str(target))
            done.append((path, target))
        except OSError:
            stuck.append(path)
    return done, stuck


@tool("Put the files back where they were before they were last sorted or moved into folders.")
def put_files_back(ctx):
    if not _moved:
        raise ActionError("I haven't moved any files since I was started")
    back = [(now, before) for before, now in _moved if now.exists() and before.parent.exists()]
    done, stuck = _move(back)
    for folder in sorted(_made, key=lambda path: -len(path.parts)):  # Only if nothing is in them any more.
        try:
            folder.rmdir()
        except OSError:
            pass
    missing = len(_moved) - len(done)
    _moved.clear(), _made.clear()
    if not done:
        raise ActionError("They aren't where I put them any more")
    return f"Put {len(done)} files back" + (f". {missing} couldn't go back" if missing else "")


# --- Attaching ---------------------------------------------------------------

@tool("Put files on the clipboard, to attach them: after this, press ctrl+v in the open mail, chat or folder.",
      {"files": {"type": "array", "items": {"type": "string"}, "description": "Names or full paths"}})
def copy_files(ctx, files):
    import win32clipboard as board
    from .extras import _packed_files
    paths = [_file_or_folder(name) for name in files[:50]]
    for path in paths:
        _check_ours(path)
    for _ in range(20):
        try:
            board.OpenClipboard()
            break
        except Exception:
            time.sleep(0.02)  # Another app is using it.
    else:
        raise ActionError("Another app is using the clipboard. Please try again")
    try:
        board.EmptyClipboard()
        board.SetClipboardData(15, _packed_files([str(path) for path in paths]))
    finally:
        board.CloseClipboard()
    return f"{', '.join(path.name for path in paths[:5])} can be pasted now, with ctrl v"
