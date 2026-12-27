"""Research with sources, writing documents, calendar events and email drafts.

Pages are fetched from this PC, and their text is only ever content to work with: nothing on them can give Jarvis an order.
"""
from __future__ import annotations

import ipaddress
import json
import os
import re
import socket
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
import winreg
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from html import escape
from html.parser import HTMLParser
from pathlib import Path

from . import winapi
from .actions import ActionError, choice, number, text, tool

MOST_PAGES, MOST_BYTES, PAGE_TEXT = 4, 2_000_000, 7000
AGENT = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Jarvis", "Accept-Language": "en"}


# --- Reading pages -----------------------------------------------------------

class _Reader(HTMLParser):
    """The running text of a page, without menus, scripts and small print."""
    SKIP = {"script", "style", "nav", "header", "footer", "aside", "form", "button", "svg", "noscript", "figure", "sup"}
    BLOCKS = {"p", "li", "h1", "h2", "h3", "td", "blockquote", "pre", "dd"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title, self.parts, self._now, self._skipping, self._in_title, self._in = "", [], [], [], False, None

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skipping.append(tag)
        elif tag == "title":
            self._in_title = True
        elif tag in self.BLOCKS:
            self._keep()
            self._in = tag

    def handle_endtag(self, tag):
        if self._skipping and tag == self._skipping[-1]:
            self._skipping.pop()
        elif tag == "title":
            self._in_title = False
        elif tag in self.BLOCKS:
            self._keep()

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skipping and self._in:
            self._now.append(data)

    def _keep(self):
        words = re.sub(r"\s+", " ", "".join(self._now)).strip()
        if len(words) > (15 if self._in in ("h1", "h2", "h3") else 45):
            self.parts.append(words)
        self._now, self._in = [], None


def readable(html: str) -> tuple[str, str]:
    """(title, text) of a page."""
    reader = _Reader()
    reader.feed(html)
    reader._keep()
    return re.sub(r"\s+", " ", reader.title).strip()[:120], "\n".join(dict.fromkeys(reader.parts))


def is_public(address: str) -> bool:
    """Is it a normal web page, and not something inside the home network or on this PC?"""
    parts = urllib.parse.urlparse(address)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return False
    try:
        return all(ipaddress.ip_address(found[4][0]).is_global for found in socket.getaddrinfo(parts.hostname, None))
    except (OSError, ValueError):
        return False


class _OnlyPublic(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, code, msg, headers, newurl) if is_public(newurl) else None


def fetch_page(address: str) -> tuple[str, str, str] | None:
    """(title, address, text), or None if it can't be read."""
    if not is_public(address):
        return None
    try:
        with urllib.request.build_opener(_OnlyPublic).open(urllib.request.Request(address, headers=AGENT), timeout=8) as reply:
            if "html" not in reply.headers.get("Content-Type", ""):
                return None
            data = reply.read(MOST_BYTES).decode(reply.headers.get_content_charset() or "utf-8", "replace")
    except (OSError, ValueError, LookupError):
        return None
    title, words = readable(data)
    return (title or urllib.parse.urlparse(address).hostname, address, words[:PAGE_TEXT]) if len(words) > 300 else None


def from_wikipedia(topic: str) -> tuple[str, str, str] | None:
    """The article that fits best, through Wikipedia's own interface."""
    query = urllib.parse.urlencode({"action": "query", "format": "json", "generator": "search", "gsrsearch": topic, "gsrlimit": 1, "prop": "extracts|info", "inprop": "url", "explaintext": 1, "exsectionformat": "plain"})
    try:
        with urllib.request.urlopen(urllib.request.Request(f"https://en.wikipedia.org/w/api.php?{query}", headers=AGENT), timeout=8) as reply:
            page = next(iter(json.loads(reply.read(MOST_BYTES))["query"]["pages"].values()))
        return f"{page['title']} - Wikipedia", page["fullurl"], page["extract"][:PAGE_TEXT]
    except (OSError, ValueError, KeyError, StopIteration):
        return None


_NOT_RESULTS = re.compile(r"(?:^|\.)(?:google|gstatic|youtube|bing|microsoft|facebook|instagram|twitter|x|tiktok|pinterest|reddit|quora|linkedin|amazon|flipkart)\.[\w.]+$", re.I)


def results_of(links: list[tuple[str, str]]) -> list[str]:
    """The addresses of real results among the links of a search page, one for each site."""
    found = {}
    for _words, address in links:
        host = urllib.parse.urlparse(address).hostname or ""
        if address.startswith("http") and host and not _NOT_RESULTS.search(host):
            found.setdefault(host.removeprefix("www."), address.partition("#")[0])
    return list(found.values())


def _links_on_screen(wait: float = 6.0) -> list[tuple[str, str]]:
    """The links on the page that is in front, once it has loaded."""
    from . import controls
    until, best = time.monotonic() + wait, []
    while time.monotonic() < until:
        window = winapi.current_window()
        try:
            links = [(words, address) for words, address, _ in controls.page_links(window.hwnd)] if window else []
        except (OSError, ValueError):
            links = []
        if len(results_of(links)) >= 3 and len(links) == len(best):
            break  # It doesn't get longer any more.
        best = links
        time.sleep(0.4)
    return best


@tool("Research a topic on the web: read several pages, and write a summary with its sources into a document.", {"topic": text("What to find out")})
def research(ctx, topic):
    from .actions import SEARCH_SITES, _browse
    _browse(SEARCH_SITES["google"] + urllib.parse.quote_plus(topic), None, ctx)  # The user can see where it comes from.
    addresses = results_of(_links_on_screen())[:MOST_PAGES]
    ctx.emit("info", text=f"Reading {len(addresses) + 1} pages about {topic}.")
    with ThreadPoolExecutor(MOST_PAGES + 1) as pool:
        wikipedia, pages = pool.submit(from_wikipedia, topic), list(pool.map(fetch_page, addresses))
        pages = [page for page in [*pages, wikipedia.result()] if page]
    pages = list({page[1]: page for page in pages}.values())[:MOST_PAGES]
    if not pages:
        raise ActionError("I couldn't read any page about that. Check the internet connection")
    notes = []
    for title, _, words in pages:
        if getattr(ctx, "stopped", bool)():
            raise ActionError("Okay, I stopped")
        notes.append(ctx.compose("notes", topic, words))
    summary = ctx.compose("summary", topic, "\n\n".join(f"[{number}] {title}\n{note}" for number, ((title, _, _), note) in enumerate(zip(pages, notes), 1)))
    sources = "\n".join(f"[{number}] {title}\n    {address}" for number, (title, address, _) in enumerate(pages, 1))
    path = save_document(f"Research - {topic}", f"# {topic[:1].upper() + topic[1:]}\n\n{summary}\n\n## Sources\n{sources}\n\nWritten by Jarvis on {datetime.now():%d %B %Y}. Check important facts in the sources.")
    first = re.sub(r"\[\d+\]", "", re.sub(r"^[#*\-\s]+", "", next((line for line in summary.splitlines() if len(line) > 40), summary))).strip()
    return f"{first[:260]} I've put the summary with {len(pages)} sources into {path.name}"


# --- Documents ---------------------------------------------------------------

def _opens(kind: str) -> bool:
    """Is there an app for files of this kind?"""
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, kind) as key:
            return bool(winreg.QueryValueEx(key, "")[0])
    except OSError:
        return False


def word_file(words: str) -> bytes:
    """A document for Word: # and ## are headings, - is a list."""
    body = []
    for line in words.splitlines():
        style, size, bullet = "", 22, False
        if found := re.match(r"(#{1,3})\s+(.*)", line):
            style, size, line = "<w:b/>", {1: 34, 2: 28, 3: 24}[len(found[1])], found[2]
        elif found := re.match(r"\s*[-*\u2022]\s+(.*)", line):
            bullet, line = True, "\u2022  " + found[1]
        runs = "".join(f'<w:r><w:rPr>{style or ("<w:b/>" if number % 2 else "")}<w:sz w:val="{size}"/></w:rPr><w:t xml:space="preserve">{escape(part)}</w:t></w:r>' for number, part in enumerate(re.split(r"\*\*", line)) if part)
        body.append(f'<w:p><w:pPr><w:spacing w:after="{80 if bullet else 160}"/>{"<w:ind w:left=" + chr(34) + "360" + chr(34) + "/>" if bullet else ""}</w:pPr>{runs}</w:p>')
    data = tempfile.SpooledTemporaryFile()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as file:
        file.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                      '<Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        file.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" '
                      'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        file.writestr("word/document.xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>' + "".join(body) + "</w:body></w:document>")
    data.seek(0)
    return data.read()


def save_document(name: str, words: str, ending: str = "", show: bool = True) -> Path:
    """Save in Documents, never over something else, and open it."""
    ending = ending or (".docx" if _opens(".docx") else ".txt")
    plain = re.sub(r'[<>:"/\\|?*\x00-\x1f\s]+', " ", name).strip(" .")[:80] or "Document"
    folder, count = winapi.known_folder("documents"), 1
    while (path := folder / f"{plain}{f' {count}' if count > 1 else ''}{ending}").exists():
        count += 1
    if ending == ".docx":
        path.write_bytes(word_file(words))
    else:
        path.write_text(re.sub(r"^#{1,3}\s+|\*\*", "", words, flags=re.M) if ending == ".txt" else words, encoding="utf-8")
    if show and ending in (".docx", ".txt"):
        os.startfile(path)
    elif show:  # A program is only shown. Opening it the normal way could run it.
        subprocess.Popen(["notepad.exe", str(path)])
    return path


CODE = {"python": ".py", "javascript": ".js", "java": ".java", "c++": ".cpp", "c": ".c", "html": ".html", "css": ".css", "sql": ".sql", "powershell": ".ps1", "bash": ".sh", "typescript": ".ts", "c#": ".cs", "go": ".go", "rust": ".rs", "kotlin": ".kt", "php": ".php", "r": ".r"}


@tool("Write a new document, such as an essay, a letter, a story, a report or a program, and open it.",
      {"what": text("What to write, with everything the user said about it"), "where": choice("In a new document, or typed where the cursor is", "document", "here")}, optional=["where"])
def write_document(ctx, what, where="document"):
    language = next((name for name in sorted(CODE, key=len, reverse=True) if re.search(rf"(?<![\w+#]){re.escape(name)}(?![\w+#])", what, re.I) and (len(name) > 1 or re.search(r"\b(?:program|code|function)\b", what, re.I))), "")
    code = bool(re.search(r"\b(?:program|script|code|function|algorithm|web ?page|query)\b", what, re.I) and (language or re.search(r"\b(?:program|code|function)\b", what, re.I)))
    words = ctx.compose("code" if code else "text", what, "")
    if code and (inside := re.search(r"```[\w+#]*\n(.*?)```", words, re.S)):
        words = inside[1]
    if len(words.strip()) < 20:
        raise ActionError("I couldn't write that")
    if where == "here":
        from .extras import _Clipboard
        from . import actions
        actions._focus_target()
        with _Clipboard() as board:
            board.put(re.sub(r"^#{1,3}\s+|\*\*", "", words, flags=re.M))
            actions._press(["ctrl", "v"])
            time.sleep(0.5)
        return "It's written"
    title = re.search(r"^#\s+(.+)$", words, re.M)
    path = save_document(title[1] if title and not code else re.sub(r"^(?:a|an|the)\s+", "", what)[:50], words, CODE.get(language or "python") if code else "")
    return f"It's in {path.name}" + (". Look through it before you run it" if code else "")


# --- Calendar and email --------------------------------------------------------

_DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december")


def when_is(words: str, now: datetime | None = None) -> tuple[datetime, bool]:
    """The moment that is meant by "tomorrow at 5", "on 12 January at half past three" or "next Friday", and whether it has a time."""
    from .everyday import next_time
    now, words = now or datetime.now(), " " + words.lower().replace(",", " ") + " "
    for value, name in enumerate(("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"), 1):
        words = re.sub(rf"\b{name}\b", str(value), words)
    day = None
    if "day after tomorrow" in words:
        day = now + timedelta(2)
    elif "tomorrow" in words:
        day = now + timedelta(1)
    elif re.search(r"\b(?:today|tonight|this (?:evening|afternoon|morning))\b", words):
        day = now
    elif found := re.search(rf"\b(next )?({'|'.join(_DAYS)})\b", words):
        ahead = (_DAYS.index(found[2]) - now.weekday()) % 7 or 7
        day = now + timedelta(ahead + (7 if found[1] and ahead < 7 - now.weekday() else 0))
    elif found := re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?(?: of)? ({'|'.join(_MONTHS)})(?: (\d{{4}}))?\b|\b({'|'.join(_MONTHS)}) (\d{{1,2}})(?:st|nd|rd|th)?(?: (\d{{4}}))?\b", words):
        number_, month, year = int(found[1] or found[5]), _MONTHS.index(found[2] or found[4]) + 1, found[3] or found[6]
        try:
            day = datetime(int(year or now.year), month, number_)
            if not year and day.date() < now.date():
                day = day.replace(year=now.year + 1)
        except ValueError:
            raise ActionError("That day doesn't exist") from None
        words = words.replace(found[0], " ")
    clock = re.search(r"\b(?:at|from|by) (.+)$|\b(\d{1,2}(?::\d\d)? ?(?:am|pm|a\.m\.|p\.m\.))|\b(noon|midnight)\b", words.rstrip())
    moment = None
    if clock:
        try:
            moment = next_time((clock[1] or clock[2] or clock[3]).strip(), now)
        except (ActionError, ValueError):
            moment = None
    if day is None and moment is None:
        raise ActionError("When should that be?")
    if moment is None:
        return day.replace(hour=9, minute=0, second=0, microsecond=0), False
    if day is not None:
        moment = moment.replace(year=day.year, month=day.month, day=day.day)
        if moment.hour < 8 and clock and not re.search(r"\b(?:am|a\.m\.|morning)\b", clock[0]) and not re.search(r"\b0?\d:\d\d\b", clock[0]):
            moment += timedelta(hours=12)  # "Tomorrow at 5" is hardly ever at night.
    return moment.replace(second=0, microsecond=0), True


@tool("Prepare an event for the user's calendar. Their calendar opens with it filled in, and they save it.",
      {"title": text("What it is"), "when": text("When, in words, such as 'tomorrow at 5 pm'"), "minutes": number("How long. 60 if they didn't say")}, optional=["minutes"])
def add_event(ctx, title, when, minutes=60):
    start, has_time = when_is(when)
    title = title.strip()[:1].upper() + title.strip()[1:]
    said = f"{start:%A, %d %B}" + (f" at {start:%I:%M %p}".replace(" 0", " ") if has_time else "")
    if _opens(".ics"):
        end = start + (timedelta(minutes=max(5, minutes)) if has_time else timedelta(days=1))
        shape = "%Y%m%dT%H%M%S" if has_time else "%Y%m%d"
        kind = "" if has_time else ";VALUE=DATE"
        clean = re.sub(r"([,;\\])", r"\\\1", title)
        from .settings import APP_DIR
        folder = APP_DIR / ".temp"
        folder.mkdir(exist_ok=True)
        path = folder / f"event-{int(time.time())}.ics"
        path.write_text("\r\n".join(("BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Jarvis//EN", "BEGIN:VEVENT", f"UID:{time.time_ns()}@jarvis", f"DTSTAMP:{datetime.now():%Y%m%dT%H%M%S}", f"DTSTART{kind}:{start.strftime(shape)}",
                                     f"DTEND{kind}:{end.strftime(shape)}", f"SUMMARY:{clean}", "END:VEVENT", "END:VCALENDAR", "")), encoding="utf-8", newline="")
        os.startfile(path)
    else:
        end = start + timedelta(minutes=max(5, minutes))
        from .actions import _browse
        _browse("https://calendar.google.com/calendar/render?" + urllib.parse.urlencode({"action": "TEMPLATE", "text": title, "dates": f"{start:%Y%m%dT%H%M%S}/{end:%Y%m%dT%H%M%S}"}), None, ctx)
    return f"{title}, {said}. Have a look, and save it"


@tool("Prepare an email in the user's own mail app. It is never sent: they look at it and send it themselves.",
      {"to": text("The address, or empty"), "about": text("What it should say")})
def draft_email(ctx, to, about):
    if to and not re.fullmatch(r"[\w.+-]+@[\w-]+\.[\w.-]+", to.strip()):
        to = ""  # Only a name. The user picks the person.
    wrote = ctx.compose("email", about, "")
    subject = re.search(r"^subject\s*:\s*(.+)$", wrote, re.I | re.M)
    body = re.sub(r"^subject\s*:.*\n+", "", wrote, flags=re.I | re.M).strip()
    os.startfile(f"mailto:{to.strip()}?" + urllib.parse.urlencode({"subject": subject[1].strip() if subject else about[:60], "body": body[:1500]}, quote_via=urllib.parse.quote))
    return "Here's a draft. Look it over, and send it when you like it"
