"""Bigger actions on the PC: organizing files, installing and removing apps, and administrator commands."""
from __future__ import annotations

import base64
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

import psutil

from . import winapi
from .actions import (ALWAYS, NO_WINDOW, SKIP_FOLDERS, ActionError, Declined, _resolve_file, choice, find_window, similarity, text, tool)
from .settings import APP_DIR

# --- Files and folders -------------------------------------------------------


def find_folder(name: str, seconds: float = 4.0) -> Path | None:
    """A folder by name: Documents and so on, or the closest match inside them."""
    plain = re.sub(r"^(?:the|my)\s+|\s+(?:folder|project)$", "", name.strip(), flags=re.I).strip()
    if plain.lower() in winapi.KNOWN_FOLDERS:
        return winapi.known_folder(plain.lower())
    path = Path(os.path.expandvars(name)).expanduser()
    if path.is_absolute():
        return path if path.is_dir() else None
    deadline, best, best_score = time.monotonic() + seconds, None, (0.8, 0.0)
    for known in winapi.KNOWN_FOLDERS:
        for root, folders, _ in os.walk(winapi.known_folder(known)):
            if time.monotonic() > deadline:
                return best
            folders[:] = [f for f in folders if not f.startswith(".") and f.lower() not in SKIP_FOLDERS and Path(root, f) != APP_DIR]
            for folder in folders:
                score = similarity(plain, folder)
                score = score if score == 1 else 0.9 if score >= 0.88 else round(score, 2)  # Good matches count the same.
                if score >= best_score[0]:
                    try:
                        rank = score, os.path.getmtime(os.path.join(root, folder))  # Of equal names, the newest.
                    except OSError:
                        continue
                    if rank > best_score:
                        best, best_score = Path(root, folder), rank
    return best


def _check_ours(path: Path) -> None:
    inside = [winapi.known_folder(name) for name in winapi.KNOWN_FOLDERS]
    if not any(folder in path.parents for folder in inside):
        raise ActionError("I only change files inside your own folders")
    if path == APP_DIR or APP_DIR in path.parents:
        raise ActionError("That belongs to me, so I'll leave it where it is")


def _file_or_folder(name: str) -> Path:
    try:
        return Path(_resolve_file(name)["name"])
    except ActionError:
        folder = find_folder(name)
        if folder is None:
            raise ActionError(f"I couldn't find {name}") from None
        return folder


@tool("Move, copy or rename one of the user's files or folders. Never replaces an existing file.",
      {"action": choice("What to do", "move", "copy", "rename"), "name": text("The file or folder"),
       "to": text("The folder to put it in, or the new name")})
def organize_file(ctx, action, name, to):
    source = _file_or_folder(name)
    _check_ours(source)
    if action == "rename":
        new = to.strip(" .\"'")
        if not new or re.search(r'[\\/:*?"<>|]', new):
            raise ActionError(f"{to} can't be used as a name")
        if source.is_file() and not Path(new).suffix:
            new += source.suffix
        target = source.with_name(new)
    else:
        folder = find_folder(to)
        if folder is None:
            raise ActionError(f"I couldn't find a folder called {to}")
        if folder != APP_DIR and APP_DIR not in folder.parents:
            target = folder / source.name
        else:
            raise ActionError("I keep that folder for myself")
    if target.exists():
        raise ActionError(f"There is already something called {target.name} there")
    if source == target.parent or source in target.parents:
        raise ActionError("A folder can't go inside itself")
    if action == "copy":
        shutil.copytree(source, target) if source.is_dir() else shutil.copy2(source, target)
        return f"Copied {source.name} to {target.parent.name}"
    shutil.move(str(source), str(target))
    return f"Renamed it to {target.name}" if action == "rename" else f"Moved {source.name} to {target.parent.name}"


# --- Installing and removing apps --------------------------------------------

def _winget(*arguments, seconds=60) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(["winget", *arguments, "--disable-interactivity"], capture_output=True, encoding="utf-8",
                              errors="replace", timeout=seconds, creationflags=NO_WINDOW)
    except FileNotFoundError:
        raise ActionError("Windows' own app installer, winget, isn't available on this PC") from None
    except subprocess.TimeoutExpired:
        raise ActionError("That took too long, so I stopped") from None


def read_winget(output: str) -> list[tuple[str, str]]:
    """(name, id) for each row of a winget table."""
    lines = [line.split("\r")[-1] for line in output.splitlines()]
    ruler = next((i for i, line in enumerate(lines) if set(line.strip()) == {"-"} and len(line.strip()) > 20), None)
    if not ruler:
        return []
    header = re.sub(r"^[^A-Za-z]*", "", lines[ruler - 1])
    columns = [match.start() for match in re.finditer(r"\S+", header)]
    if len(columns) < 3:
        return []
    rows = [(line[:columns[1]].strip(), line[columns[1]:columns[2]].strip()) for line in lines[ruler + 1:]]
    return [(name, code) for name, code in rows if name and re.fullmatch(r"[\w.+\-]+", code)]


def _in_background(ctx, arguments, worked: str, failed: str) -> None:
    def work():
        try:
            good = _winget(*arguments, seconds=1800).returncode == 0
        except ActionError:
            good = False
        from .actions import installed_apps
        installed_apps(refresh=True)
        ctx.announce(worked if good else failed)
    threading.Thread(target=work, daemon=True, name="winget").start()


@tool("Install an app from Windows' official app list. Always asks first.", {"name": text("The app's name")})
def install_app(ctx, name):
    found = read_winget(_winget("search", name, "--source", "winget", "--accept-source-agreements", "--count", "20").stdout)
    best = max(found, key=lambda row: similarity(name, row[0]), default=None)
    if best is None or similarity(name, best[0]) < 0.6:
        raise ActionError(f"I couldn't find an app called {name} to install")
    title, code = best
    if not ctx.confirm(f"Install {title}\n{code}, from the winget app list. This also accepts its licence terms."):
        raise Declined
    _in_background(ctx, ["install", "--id", code, "--exact", "--source", "winget", "--silent", "--accept-package-agreements",
                         "--accept-source-agreements"], f"{title} is installed", f"I couldn't install {title}")
    return f"Installing {title}. I'll tell you when it's ready"


@tool("Remove an installed app. Always asks first.", {"name": text("The app's name")})
def uninstall_app(ctx, name):
    found = read_winget(_winget("list", name, "--accept-source-agreements").stdout)
    best = max(found, key=lambda row: similarity(name, row[0]), default=None)
    if best is None or similarity(name, best[0]) < 0.75:
        raise ActionError(f"I couldn't find an installed app called {name}")
    title, code = best
    if not ctx.confirm(f"Remove the app {title}\n{code}"):
        raise Declined
    _in_background(ctx, ["uninstall", "--id", code, "--exact", "--silent"], f"{title} is removed", f"I couldn't remove {title}")
    return f"Removing {title}"


KEEP_RUNNING = {"explorer", "csrss", "wininit", "winlogon", "services", "lsass", "smss", "svchost", "dwm", "system", "ollama", "pythonw"}


@tool("Force a frozen app to close at once, losing unsaved work. Use close_app for normal closing.",
      {"name": text("The app's name")}, risk=ALWAYS, describe=lambda a: f"Force {a['name']} to close, losing anything unsaved")
def force_close(ctx, name):
    window = find_window(name)
    if window.process in KEEP_RUNNING:
        raise ActionError(f"Windows needs {window.process}, so I won't stop it")
    process = psutil.Process(window.pid)
    for part in [*process.children(recursive=True), process]:
        try:
            part.kill()
        except psutil.Error:
            pass
    return f"Closed {name}"


# --- Administrator commands --------------------------------------------------

@tool("Run a PowerShell command as administrator. Only for things that fail without it. Windows shows its own Yes or No box.",
      {"command": text("The exact PowerShell command")}, risk=ALWAYS,
      describe=lambda a: f"Run the administrator command on screen:\n{a['command']}")
def run_as_admin(ctx, command):
    folder = APP_DIR / ".temp"
    folder.mkdir(exist_ok=True)
    output = folder / f"admin-{time.time_ns()}.txt"
    script = f"try {{ & {{ {command} }} *>&1 | Out-File -LiteralPath '{output}' -Encoding utf8 }} catch {{ $_ | Out-File -LiteralPath '{output}' -Encoding utf8; exit 1 }}"
    packed = base64.b64encode(script.encode("utf-16-le")).decode()
    start = ("$p = Start-Process powershell -Verb RunAs -WindowStyle Hidden -PassThru -Wait -ArgumentList "
             f"'-NoProfile','-NonInteractive','-EncodedCommand','{packed}'; exit $p.ExitCode")
    try:
        result = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", start], capture_output=True, text=True,
                                errors="replace", timeout=300, creationflags=NO_WINDOW)
        said = output.read_text(encoding="utf-8-sig", errors="replace").strip()[:1500] if output.exists() else ""
    except subprocess.TimeoutExpired:
        raise ActionError("The command took more than five minutes, so I stopped waiting") from None
    finally:
        output.unlink(missing_ok=True)
    if result.returncode:
        raise ActionError(f"It didn't work: {said}" if said else "It didn't run. The Windows box may have been answered with No")
    return f"The command finished. Output: {said}" if said else "The command finished"
