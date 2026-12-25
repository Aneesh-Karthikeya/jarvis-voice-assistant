"""Everyday things on the PC that have no single key: windows side by side, alarms, sound devices, zip files, wallpaper and so on.

All of it is fixed code, so none of it needs a command written by the AI.
"""
from __future__ import annotations

import ctypes
import os
import re
import shutil
import subprocess
import threading
import time
import zipfile
from ctypes import wintypes as w
from datetime import datetime, timedelta
from pathlib import Path

from . import actions, winapi
from .actions import NO_WINDOW, ActionError, NeedsUser, choice, find_window, similarity, text, tool

ON = {"on": {"type": "boolean", "description": "true for on, false for off"}}

# --- Windows -----------------------------------------------------------------


def _place(window, left: int, top: int, right: int, bottom: int) -> None:
    """Put a window exactly there. Windows draws an invisible edge around it, which has to be added."""
    user32 = winapi.user32
    user32.ShowWindow(window.hwnd, winapi.SW_RESTORE)
    whole, seen = w.RECT(), w.RECT()
    user32.GetWindowRect(w.HWND(window.hwnd), ctypes.byref(whole))
    edges = (0, 0, 0, 0)
    if not winapi.dwmapi.DwmGetWindowAttribute(window.hwnd, 9, ctypes.byref(seen), ctypes.sizeof(seen)):
        edges = seen.left - whole.left, seen.top - whole.top, whole.right - seen.right, whole.bottom - seen.bottom
        edges = edges if all(0 <= edge < 40 for edge in edges) else (0, 0, 0, 0)
    user32.SetWindowPos(w.HWND(window.hwnd), None, left - edges[0], top - edges[1], right - left + edges[0] + edges[2], bottom - top + edges[1] + edges[3], 0x0014)


def _room(window) -> tuple[int, int, int, int]:
    """The screen that a window is on, without the taskbar."""
    class Info(ctypes.Structure):
        _fields_ = [("size", w.DWORD), ("all", w.RECT), ("work", w.RECT), ("flags", w.DWORD)]
    info = Info(size=ctypes.sizeof(Info))
    winapi.user32.MonitorFromWindow.restype = ctypes.c_void_p
    screen = winapi.user32.MonitorFromWindow(w.HWND(window.hwnd), 2)
    winapi.user32.GetMonitorInfoW(ctypes.c_void_p(screen), ctypes.byref(info))
    return info.work.left, info.work.top, info.work.right, info.work.bottom


@tool("Put a window on the left or right half of the screen, or the two latest windows side by side.",
      {"side": choice("Where", "left", "right", "both"), "name": text("App or window name. Leave out for the current window.")}, optional=["name"])
def arrange_window(ctx, side, name=None):
    if side == "both":
        two = [window for window in winapi.list_windows() if not winapi.user32.IsIconic(window.hwnd)][:2]
        if len(two) < 2:
            raise ActionError("There is only one window open")
    else:
        two = [find_window(name) if name else winapi.current_window()]
        if two[0] is None:
            raise ActionError("There is no open window")
    left, top, right, bottom = _room(two[0])
    middle = (left + right) // 2
    halves = {"left": (left, top, middle, bottom), "right": (middle, top, right, bottom)}
    for window, half in zip(two, ("left", "right") if side == "both" else (side,)):
        _place(window, *halves[half])
        winapi.focus(window)
    return "Put them side by side" if side == "both" else f"Put it on the {side}"


@tool("Close all open windows, or all except one app. Apps can still ask to save work.", {"keep": text("The app to leave open")}, optional=["keep"])
def close_windows(ctx, keep=None):
    kept = find_window(keep) if keep else None
    targets = [window for window in winapi.list_windows() if not kept or window.process != kept.process]
    if not targets:
        return "There was nothing to close"
    for window in targets:
        winapi.ask_to_close(window)
    left = actions._still_open(targets, 2.0)
    for window in left:
        if window.process in actions.BROWSERS:
            actions._agree_to_close_tabs(window)
    left = actions._still_open(left, 1.5) if left else []
    if left:
        winapi.focus(left[0])
        raise NeedsUser(f"{len(left)} {'window is' if len(left) == 1 else 'windows are'} still open. Probably something isn't saved, so have a look")
    return f"Closed {len(targets)} windows" if len(targets) > 1 else "Closed it"


_PRIVATE = {"chrome": ("chrome.exe", "--incognito"), "msedge": ("msedge.exe", "--inprivate"), "firefox": ("firefox.exe", "-private-window"), "brave": ("brave.exe", "--incognito")}


@tool("Open a private or incognito browser window.", {"browser": text("Which browser, if they named one")}, optional=["browser"])
def private_window(ctx, browser=None):
    wanted = {"edge": "msedge", "microsoft edge": "msedge"}.get((browser or "").lower(), (browser or "").lower())
    running = [window.process for window in winapi.list_windows() if window.process in _PRIVATE]
    for one in [wanted] if wanted in _PRIVATE else [*running, *_PRIVATE]:
        try:
            os.startfile(_PRIVATE[one][0], "open", _PRIVATE[one][1])
            return "Opened a private window"
        except OSError:
            continue  # That one isn't installed.
    raise ActionError("I couldn't open a private window")


@tool("Find a word on the page or in the document in front.", {"words": text("What to look for")})
def find_on_page(ctx, words):
    from pynput.keyboard import Controller
    actions._focus_target()
    actions._press(["ctrl", "f"])
    time.sleep(0.35)
    Controller().type(re.sub(r"\s+", " ", words))
    actions._press(["enter"])
    return f"Looking for {words}"


# --- Sound and network -------------------------------------------------------

def _sound_devices() -> list:
    from pycaw.pycaw import AudioUtilities
    return [device for device in AudioUtilities.GetAllDevices(0, 1) if device.FriendlyName]  # What plays sound, and is connected.


_KINDS = {"headphones": r"head|ear|bud|airpod|buds|hands-free", "speakers": r"speaker|realtek|laptop|built"}


def pick_device(name: str, names: list[str]) -> str | None:
    """The device that is meant: by its own name, or by what kind it is."""
    said = re.sub(r"\b(?:the|my|bluetooth|pc|computer)\b", " ", name.lower()).strip()
    best = max(names, key=lambda one: similarity(said, one), default=None)
    if best and similarity(said, best) >= 0.8:
        return best
    kind = "headphones" if re.search(r"head|ear|bud|airpod", said) else "speakers" if re.search(r"speaker|laptop", said) else None
    return next((one for one in names if kind and re.search(_KINDS[kind], one, re.I)), None)


@tool("Choose where sound plays: headphones, speakers, or another device by name.", {"name": text("The device")})
def sound_output(ctx, name):
    from pycaw.constants import ERole
    from pycaw.pycaw import AudioUtilities
    devices = {device.FriendlyName: device.id for device in _sound_devices()}
    found = pick_device(name, list(devices))
    if found is None:
        raise ActionError(f"I can't find {name}. Connected are: {', '.join(devices) or 'none'}")
    AudioUtilities.SetDefaultDevice(devices[found], [ERole.eConsole, ERole.eMultimedia, ERole.eCommunications])
    return f"Sound now plays through {found}"


@tool("Mute the microphone or turn it on again. While it is muted, Jarvis can't hear either.", ON)
def microphone(ctx, on):
    from comtypes import CLSCTX_ALL
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
    device = AudioUtilities.GetMicrophone()
    if device is None:
        raise ActionError("There is no microphone")
    device.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None).QueryInterface(IAudioEndpointVolume).SetMute(0 if on else 1, None)
    return "Your microphone is on" if on else "Your microphone is off. I can't hear you now either, so type unmute my microphone in my window when you want it back"


@tool("Turn airplane mode on or off: Wi-Fi and Bluetooth together.", ON)
def airplane_mode(ctx, on):
    wanted, stuck = "Off" if on else "On", []
    for device, label in (("wifi", "Wi-Fi"), ("bluetooth", "Bluetooth")):
        try:
            if actions.radio_state(device, wanted) != wanted:
                stuck.append(label)
        except ActionError:
            stuck.append(label)
    if stuck:
        raise ActionError(f"{' and '.join(stuck)} didn't change")
    return f"Wi-Fi and Bluetooth are {wanted.lower()}"


@tool("Connect to a Wi-Fi network this PC has used before.", {"name": text("The network's name")})
def connect_wifi(ctx, name):
    listed = subprocess.run(["netsh", "wlan", "show", "profiles"], capture_output=True, text=True, errors="replace", creationflags=NO_WINDOW).stdout
    known = [line.split(":", 1)[1].strip() for line in listed.splitlines() if ":" in line and line.split(":", 1)[1].strip() and line.startswith("    ")]
    best = max(known, key=lambda one: similarity(name, one), default=None)
    if best is None or similarity(name, best) < 0.7:
        os.startfile("ms-settings:network-wifi")
        raise NeedsUser(f"This PC doesn't know a network called {name} yet, so I opened the list. Choose it there and type its password")
    done = subprocess.run(["netsh", "wlan", "connect", f"name={best}"], capture_output=True, text=True, errors="replace", creationflags=NO_WINDOW)
    if done.returncode:
        raise ActionError(f"Windows couldn't connect to {best}. It may be out of reach")
    return f"Connecting to {best}"


# --- Time --------------------------------------------------------------------

def next_time(said: str, now: datetime) -> datetime | None:
    """"7 tomorrow morning", "6:30 pm" or "half past 6" as a moment that is still to come."""
    words = re.sub(r"\b([ap])\.? ?m\b\.?", r"\1m", said.lower().replace("noon", "12 pm").replace("midnight", "12 am"))
    words = re.sub(r"\bhalf past (\d{1,2})\b", r"\1:30", re.sub(r"\bquarter past (\d{1,2})\b", r"\1:15", words))
    words = re.sub(r"\bquarter to (\d{1,2})\b", lambda m: f"{(int(m[1]) - 2) % 12 + 1}:45", words)
    found = re.search(r"\b(\d{1,2})(?:[:. ](\d{2}))?(?: ?o'?clock)?\s*(am|pm)?\b", words)
    if not found:
        return None
    hour, minute, half = int(found[1]), int(found[2] or 0), found[3]
    if hour > 23 or minute > 59 or half and not 1 <= hour <= 12:
        return None
    half = half or ("am" if "morning" in words else "pm" if re.search(r"\b(?:evening|tonight|afternoon|night)\b", words) else None)
    if hour > 12 or hour == 0:
        hours = [hour]
    elif half:
        hours = [hour % 12 + 12 * (half == "pm")]
    else:
        hours = [hour % 12, hour % 12 + 12]
    today = now.replace(second=0, microsecond=0)
    if "tomorrow" in words:  # Without more, 5 to 11 is in the morning.
        return today.replace(hour=hours[0] if len(hours) == 1 or 5 <= hour < 12 else hours[1], minute=minute) + timedelta(days=1)
    moments = [today.replace(hour=one, minute=minute) for one in hours]
    return min(moment if moment > now else moment + timedelta(days=1) for moment in moments)


def _ring(ctx, message: str) -> None:
    import winsound
    sound = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "Media" / "Alarm01.wav"
    if sound.exists():
        winsound.PlaySound(str(sound), winsound.SND_FILENAME)
    ctx.announce(message)


@tool("Set an alarm or reminder for a time of day.", {"time": text("The time, such as 7:00 am, 18:30 or 7 tomorrow morning"), "message": text("What to say then")}, optional=["message"])
def set_alarm(ctx, time, message=""):
    now = datetime.now()
    moment = next_time(time, now)
    if moment is None:
        raise ActionError("I didn't get the time. Say it like 7 30 am")
    clock = f"{moment:%I:%M %p}".lstrip("0")
    timer = threading.Timer((moment - now).total_seconds(), _ring, [ctx, message or f"It's {clock}. This is your alarm"])
    timer.daemon = True
    timer.start()
    return f"Alarm set for {clock}{' tomorrow' if moment.date() > now.date() else ''}. The PC has to stay on for it"


# --- Files -------------------------------------------------------------------

def _source(name: str) -> Path:
    from . import system
    folder = system.find_folder(name) if re.search(r"\bfolder\b", name, re.I) else None
    path = folder or system._file_or_folder(re.sub(r"^(?:the|my)\s+|\b(?:file|folder)\b", " ", name, flags=re.I).strip())
    system._check_ours(path)
    return path


def _free_name(path: Path) -> Path:
    if path.exists():
        raise ActionError(f"There is already something called {path.name} there")
    return path


def zip_up(source: Path) -> Path:
    target = _free_name(source.with_name((source.name if source.is_dir() else source.stem) + ".zip"))
    if source.is_dir():
        shutil.make_archive(str(target)[:-4], "zip", source.parent, source.name)
    else:
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.write(source, source.name)
    return target


def unzip(source: Path) -> Path:
    if not zipfile.is_zipfile(source):
        raise ActionError(f"{source.name} isn't a zip file")
    target = _free_name(source.with_suffix(""))
    with zipfile.ZipFile(source) as archive:
        size = sum(entry.file_size for entry in archive.infolist())
        if size > shutil.disk_usage(source.parent).free * 0.8:
            raise ActionError(f"There isn't enough space for it, it needs {size // 10**9} gigabytes")
        archive.extractall(target)  # Leaves out paths that would land outside the folder.
    return target


@tool("Make a zip file of a file or folder, or unpack one. Never replaces anything.", {"action": choice("What to do", "zip", "unzip"), "name": text("The file or folder")})
def zip_files(ctx, action, name):
    if action == "unzip" and not name.lower().endswith(".zip"):
        name = re.sub(r"\b(?:zip|file|folder)\b", " ", name, flags=re.I).strip() + ".zip"
    source, result = _source(name), {}

    def job():
        try:
            result["done"] = zip_up(source) if action == "zip" else unzip(source)
        except ActionError as error:
            result["error"] = str(error)
        except (OSError, zipfile.BadZipFile, RuntimeError) as error:
            result["error"] = f"It didn't work: {error}"
        if result.get("late"):
            ctx.announce(result.get("error") or f"{result['done'].name} is ready")
    worker = threading.Thread(target=job, daemon=True)
    worker.start()
    worker.join(4)
    if worker.is_alive():
        result["late"] = True
        return "That is a big one. I'll tell you when it's ready"
    if "error" in result:
        raise ActionError(result["error"])
    return f"Made {result['done'].name}" if action == "zip" else f"Unpacked it into {result['done'].name}"


@tool("Create a new, empty text file and open it.", {"name": text("Name for the file"), "location": choice("Where to create it", *winapi.KNOWN_FOLDERS)}, optional=["location"])
def create_file(ctx, name, location="documents"):
    if re.search(r'[\\/:*?"<>|]', name) or name.strip(". ") == "":
        raise ActionError(f"{name} can't be used as a file name")
    name = name.strip() if Path(name).suffix.lower() in (".txt", ".md", ".csv") else name.strip() + ".txt"
    path = _free_name(winapi.known_folder(location) / name)
    path.write_text("", encoding="utf-8")
    os.startfile(path)
    return f"Created {name} in {location.title()}"


@tool("Say what is on the clipboard: the text the user copied last.")
def read_clipboard(ctx):
    import win32clipboard as board
    for _ in range(20):
        try:
            board.OpenClipboard()
            break
        except Exception:
            time.sleep(0.02)  # Another app is using it.
    else:
        raise ActionError("Another app is using the clipboard. Please try again")
    try:
        words = board.GetClipboardData(13) if board.IsClipboardFormatAvailable(13) else ""
    finally:
        board.CloseClipboard()
    words = re.sub(r"\s+", " ", words).strip()
    return f"You copied: {words[:600]}" if words else "You haven't copied any text"


@tool("Bring back the file or folder that was deleted last, from the Recycle Bin.")
def restore_deleted(ctx):
    from comtypes.client import CreateObject
    items = list(CreateObject("Shell.Application", dynamic=True).NameSpace(10).Items())
    dated = [(item.ExtendedProperty("System.Recycle.DateDeleted"), item) for item in items]
    dated = [(when, item) for when, item in dated if when]
    if not dated:
        raise ActionError("The Recycle Bin is empty")
    item = max(dated, key=lambda one: one[0])[1]
    name, place = item.Name, item.ExtendedProperty("System.Recycle.DeletedFrom")
    if place and Path(place, name).exists():
        raise ActionError(f"There is already something called {name} in its old place")
    item.InvokeVerb("undelete")
    return f"{name} is back in {Path(place).name}" if place else f"{name} is back"


# --- Looks -------------------------------------------------------------------

@tool("Use one of the user's pictures as the desktop wallpaper.", {"name": text("The picture's name")})
def set_wallpaper(ctx, name):
    name = re.sub(r"^(?:the |my )?(?:picture|photo|image|file)\s+(?:called |named )?", "", name.strip(), flags=re.I)
    pictures = [path for path in actions.search_files(name, limit=12) if Path(path).suffix.lower() in (".jpg", ".jpeg", ".png", ".bmp", ".webp")]
    if not pictures:
        raise ActionError(f"I couldn't find a picture called {name}")
    if not winapi.user32.SystemParametersInfoW(20, 0, ctypes.c_wchar_p(str(pictures[0])), 3):
        raise ActionError("Windows didn't take that picture")
    return f"{Path(pictures[0]).stem} is your wallpaper now"


@tool("Make the mouse pointer faster or slower.", {"faster": {"type": "boolean", "description": "true for faster, false for slower"}})
def pointer_speed(ctx, faster):
    speed = ctypes.c_int()
    winapi.user32.SystemParametersInfoW(0x70, 0, ctypes.byref(speed), 0)
    new = min(20, max(1, speed.value + (3 if faster else -3)))
    if new == speed.value:
        raise ActionError(f"It is already as {'fast' if faster else 'slow'} as it goes")
    winapi.user32.SystemParametersInfoW(0x71, 0, ctypes.c_void_p(new), 3)
    return f"The pointer is {'faster' if faster else 'slower'}"


# --- Questions about the PC ----------------------------------------------------

def _size(count: float) -> str:
    for unit, size in (("gigabytes", 10**9), ("megabytes", 10**6), ("kilobytes", 10**3)):
        if count >= size:
            return f"{count / size:.1f} {unit}".replace(".0 ", " ")
    return "almost nothing"


def _registry(place, *names) -> list:
    import winreg
    root, _, path = place.partition("\\")
    with winreg.OpenKey(getattr(winreg, root), path) as key:
        return [winreg.QueryValueEx(key, name)[0] for name in names]


class _Process(ctypes.Structure):
    """What Windows tells about one program, in the list of all of them."""
    _fields_ = [("next", w.ULONG), ("threads", w.ULONG), ("_", ctypes.c_longlong * 3), ("created", ctypes.c_longlong), ("user", ctypes.c_longlong), ("kernel", ctypes.c_longlong),
                ("length", w.USHORT), ("most", w.USHORT), ("name", ctypes.c_void_p), ("priority", w.LONG), ("pid", ctypes.c_void_p), ("parent", ctypes.c_void_p), ("handles", w.ULONG),
                ("session", w.ULONG), ("key", ctypes.c_void_p), ("peak_virtual", ctypes.c_size_t), ("virtual", ctypes.c_size_t), ("faults", w.ULONG), ("peak", ctypes.c_size_t), ("memory", ctypes.c_size_t)]


def _programs() -> dict:
    """All running programs at once: name, memory and time worked. Asking them one by one takes seconds."""
    size = w.ULONG(1 << 20)
    while True:
        data = ctypes.create_string_buffer(size.value)
        answer = ctypes.windll.ntdll.NtQuerySystemInformation(5, data, size, ctypes.byref(size))
        if answer & 0xFFFFFFFF != 0xC0000004:  # Too small.
            break
        size.value += 1 << 18
    if answer:
        raise ActionError("Windows doesn't say what is running")
    found, at = {}, 0
    while True:
        one = _Process.from_buffer(data, at)
        found[one.pid or 0] = (ctypes.wstring_at(one.name, one.length // 2) if one.name else "", one.memory, one.user + one.kernel)
        if not one.next:
            return found
        at += one.next


def busiest(seconds: float = 0.6) -> str:
    """The programs that use the most. All parts of one program, such as the many of a browser, count together."""
    before, began = _programs(), time.perf_counter()
    time.sleep(seconds)
    after, passed = _programs(), time.perf_counter() - began
    memory, work = {}, {}
    for pid, (name, uses, worked) in after.items():
        name = re.sub(r"\.exe$", "", name, flags=re.I)
        if pid in (0, 4, os.getpid()) or name.lower() in ("memory compression", "memcompression", "registry", "secure system", ""):
            continue
        name = "my own AI" if name == "llama-server" else name
        memory[name] = memory.get(name, 0) + uses
        if pid in before:
            work[name] = work.get(name, 0) + (worked - before[pid][2]) / 1e7 / passed / (os.cpu_count() or 1) * 100
    hungry, busy = max(memory, key=memory.get), max(work, key=work.get)
    first = f"{hungry[0].upper() + hungry[1:]} uses the most memory, {_size(memory[hungry])}"
    return first + (f", and {busy} works the hardest, {round(work[busy])} percent of the processor" if work[busy] >= 3 else ", and no program is working hard")


def pc_fact(what: str) -> str:
    import psutil
    if what == "busiest":
        return busiest()
    if what == "memory":
        memory, built_in = psutil.virtual_memory(), ctypes.c_ulonglong()
        ctypes.windll.kernel32.GetPhysicallyInstalledSystemMemory(ctypes.byref(built_in))  # In kilobytes. Windows itself can't use all of it.
        return f"This PC has {round((built_in.value * 1024 or memory.total) / 2**30)} gigabytes of memory, and {memory.available / 2**30:.1f} are free"
    if what == "processor":
        name, = _registry(r"HKEY_LOCAL_MACHINE\HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString")
        return f"The processor is {re.sub(r'\s*(?:\(R\)|\(TM\)|CPU|@.*)', '', name).strip()}"
    if what == "version":
        kind, shown, build = _registry(r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Windows NT\CurrentVersion", "EditionID", "DisplayVersion", "CurrentBuildNumber")
        kind = "Home" if kind.startswith("Core") else "Pro" if kind.startswith("Professional") else kind
        return f"This is Windows {11 if int(build) >= 22000 else 10} {kind}, version {shown}"
    if what == "graphics":
        names = []

        class Device(ctypes.Structure):
            _fields_ = [("cb", w.DWORD), ("name", w.WCHAR * 32), ("text", w.WCHAR * 128), ("flags", w.DWORD), ("id", w.WCHAR * 128), ("key", w.WCHAR * 128)]
        device, number = Device(), 0
        device.cb = ctypes.sizeof(device)
        while ctypes.windll.user32.EnumDisplayDevicesW(None, number, ctypes.byref(device), 0):
            if device.text and device.text not in names and not re.search(r"virtual|remote|basic", device.text, re.I):
                names.append(device.text)
            number += 1
        if not names:
            raise ActionError("Windows doesn't say which graphics card this is")
        return "The graphics " + ("card is " if len(names) == 1 else "cards are ") + " and ".join(re.sub(r"\s*\((?:R|TM)\)", "", name) for name in names)
    names = set()  # What starts with Windows.
    import winreg
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for path in (r"Software\Microsoft\Windows\CurrentVersion\Run", r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Run"):
            try:
                with winreg.OpenKey(root, path) as key:
                    found = [winreg.EnumValue(key, number)[0] for number in range(winreg.QueryInfoKey(key)[1])]
            except OSError:
                continue
            off = set()  # Turned off in the Task Manager.
            for part in ("Run", "Run32"):
                try:
                    with winreg.OpenKey(root, rf"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\{part}") as key:
                        for number in range(winreg.QueryInfoKey(key)[1]):
                            name, value, _ = winreg.EnumValue(key, number)
                            if value and value[0] % 2:
                                off.add(name)
                except OSError:
                    pass
            names |= {re.sub(r"_[0-9A-Fa-f]{12,}$|AutoLaunch.*$", "", name).strip() or name for name in found if name not in off}
    return f"{len(names)} programs start with Windows: {', '.join(sorted(names, key=str.lower)[:12])}" if names else "No other programs start with Windows"


@tool("Tell how large a folder is, how many files it has, or its largest or newest file.",
      {"name": text("The folder, for example downloads"), "what": choice("What to tell", "size", "count", "largest", "newest")})
def folder_info(ctx, name, what):
    from .system import find_folder
    folder = find_folder(name)
    if folder is None:
        raise ActionError(f"I can't find a folder called {name}")
    files, size, best, complete, until = 0, 0, None, True, time.monotonic() + 8
    waiting = [folder]
    while waiting:
        if time.monotonic() > until:
            complete = False
            break
        try:
            entries = list(os.scandir(waiting.pop()))
        except OSError:
            continue
        for entry in entries:
            try:
                if entry.is_dir(follow_symlinks=False):
                    if not entry.is_junction():
                        waiting.append(entry.path)
                    continue
                if entry.name.lower() == "desktop.ini":
                    continue
                facts = entry.stat(follow_symlinks=False)
            except OSError:
                continue
            files, size = files + 1, size + facts.st_size
            rank = facts.st_size if what == "largest" else max(facts.st_mtime, facts.st_ctime)
            if best is None or rank > best[0]:
                best = rank, entry.name, facts.st_size
    called, least = folder.name, "" if complete else "at least "
    if not files:
        return f"{called} has no files"
    if what == "size":
        return f"{called} is {least}{_size(size)}, in {files:,} file{'s' * (files != 1)}"
    if what == "count":
        return f"{called} has {least}{files:,} file{'s' * (files != 1)}"
    return f"The {what} file in {called} is {best[1]}, {_size(best[2])}"
