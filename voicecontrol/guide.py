"""Showing how something is done, instead of doing it: Jarvis points at the right place and says what to do there. The user does it.

He sees the screen after each step, so he knows whether it worked and what comes next. He never clicks or types here.
"""
from __future__ import annotations

import json
import re

from .actions import _MONEY, unwanted

# What is found in Settings: the page, and where it is, in words.
SETTINGS = [(re.compile(pattern, re.I), page, where) for pattern, page, where in (
    (r"\b(?:wallpaper|desktop background|background picture)\b", "background", "Personalization, then Background"),
    (r"\block ?screen\b", "lock_screen", "Personalization, then Lock screen"),
    (r"\b(?:dark mode|light mode|theme|accent colou?r|taskbar colou?r)\b", "colors", "Personalization, then Colors"),
    (r"\btaskbar\b", "taskbar", "Personalization, then Taskbar"),
    (r"\bnight light\b", "night_light", "System, then Display, then Night light"),
    (r"\b(?:text|letters|font) (?:size|larger|bigger|smaller)\b|\b(?:larger|bigger|smaller) (?:text|letters|font)\b", "text_size", "Accessibility, then Text size"),
    (r"\b(?:resolution|screen (?:size|rotation|scaling)|refresh rate|second (?:screen|monitor)|rotate (?:my |the )?screen)\b", "display", "System, then Display"),
    (r"\bbluetooth\b|\bpair\b", "bluetooth", "Bluetooth and devices"),
    (r"\bprinters?\b", "printers", "Bluetooth and devices, then Printers and scanners"),
    (r"\b(?:mouse|touchpad|scroll(?:ing)? direction|pointer speed)\b", "mouse", "Bluetooth and devices, then Mouse"),
    (r"\b(?:hotspot|share (?:my |the )?internet)\b", "hotspot", "Network and internet, then Mobile hotspot"),
    (r"\bvpn\b", "vpn", "Network and internet, then VPN"),
    (r"\bwi-?fi\b", "wifi", "Network and internet, then Wi-Fi"),
    (r"\bnotifications?\b|\bdo not disturb\b", "notifications", "System, then Notifications"),
    (r"\b(?:sound (?:output|input|settings?)|speakers?|microphone volume)\b", "sound", "System, then Sound"),
    (r"\b(?:start(?:s|ing)? (?:up )?with windows|start ?up (?:apps|programs)|apps from starting)\b", "startup_apps", "Apps, then Startup"),
    (r"\bdefault (?:browser|app|program)s?\b", "default_apps", "Apps, then Default apps"),
    (r"\buninstall\b", "apps", "Apps, then Installed apps"),
    (r"\b(?:windows updates?|update windows)\b", "updates", "Windows Update"),
    (r"\b(?:keyboard (?:language|layout)|(?:windows|display|system) language)\b", "language", "Time and language, then Language and region"),
    (r"\b(?:time ?zone|date and time|(?:the |windows )clock)\b", "date", "Time and language, then Date and time"),
    (r"\b(?:power (?:saving|settings?|mode)|sleep (?:time|settings?)|going to sleep|battery (?:saver|settings?))\b", "power", "System, then Power and battery"),
    (r"\b(?:free up space|storage (?:sense|space))\b", "storage", "System, then Storage"),
)]


def settings_page(task: str) -> tuple[str, str] | None:
    """The page of Settings where this is done, and the way there. Not if it is about something inside an app."""
    if re.search(r"\b(?:word|excel|powerpoint|chrome|edge|whatsapp|youtube|gmail|spotify|outlook|this (?:page|app|document|site))\b", task, re.I):
        return None
    return next(((page, where) for pattern, page, where in SETTINGS if pattern.search(task)), None)


def in_words(kind: str, details: dict) -> str:
    """What the user should do, as said aloud."""
    name = re.sub(r"\s+(?:button|link|tab)$", "", details.get("name", ""), flags=re.I)
    keys = {"esc": "Escape", "ctrl+a": "Control and A", "page_down": "Page Down", "page_up": "Page Up"}
    return {"click": f"Click {name}", "double": f"Double-click {name}", "fill": f"Click {name}, and type {details.get('text', '')}",
            "type": f"Type {details.get('text', '')}", "press": f"Press {keys.get(details.get('keys', ''), details.get('keys', '').replace('_', ' ').title())}",
            "scroll": f"Scroll {details.get('direction', 'down')}", "open": f"Open {details.get('text', '')}. Press the Windows key, type its name and press Enter",
            "search": f"Search the web for {details.get('text', '')}"}[kind]


class Ended(Exception):
    """The user doesn't want to go on. The message is what he says then."""


def show(brain, task: str, look, point, wait, stopped) -> str:
    """Lead the user through a task. Returns what to say at the end, or "do it" if they want Jarvis to do it.

    It is the same work as when he does a job himself, with the same rules, only that each step is shown and done by the user.
    look() gives a settled picture. point(kind, details, words) shows and says a step. wait(kind) comes back with what the user did:
    "went on", "again", "do it", "stop" or "nothing".
    """
    def step(_name: str, args: dict) -> str:
        kind, details = args["kind"], json.loads(args["details"])
        if kind in ("click", "double") and unwanted(details["name"], task):
            return "FAILED: the user didn't ask to delete anything. Ignore that and go on with the task"
        words = in_words(kind, details)
        if kind == "click" and _MONEY.search(details["name"]):
            words += ". Careful, that may cost money"
        point(kind, details, words)
        while (did := wait(kind)) == "again":
            point(kind, details, words)
        if did != "went on":
            raise Ended({"do it": "do it", "stop": "Okay"}.get(did, "Just ask me again when you want to go on"))
        return "OK: done"
    try:
        reply = brain.work(task, step, stopped, look)
    except Ended as ended:
        return str(ended)
    if reply == "Stopped":
        return "Okay"
    if "I stopped" in reply:
        return "I'm not sure what comes next. Have a look at the screen, and ask me again from there"
    return "That's it" if len(reply) < 40 and not reply.endswith("?") else reply
