"""Claude as the big brain, with the user's own API key.

It runs through Anthropic's own program (the Claude Agent SDK). The key comes from the environment variable ANTHROPIC_API_KEY, and Jarvis never saves it.
What Claude uses is billed to that key. Claude gets no tools of its own here, only Jarvis's, so everything it wants to do goes
through the same checks as always (actions.py). Pictures and words aren't written to disk.
"""
from __future__ import annotations

import asyncio
import json
import os
import queue
import re
import subprocess
import threading
import time
from concurrent.futures import Future

from . import bigbrain
from .bigbrain import Trouble
from .settings import APP_DIR

MODEL = "opus"  # In 18 jobs on 26 December 2026 it did all right, Sonnet 17, at 2.0 and 1.6 seconds for each look. Haiku was quicker still, but left more undone.
NEXT = "sonnet"  # Helps out if only the best one has reached its limit.
TALK = bigbrain.TALK
KEPT = 8  # Seconds that a request which was asked ahead waits to be used.
OLD = 3 * 3600  # Seconds after which a connection that was made ahead is made anew.
KEY_NAME = "ANTHROPIC_API_KEY"
WIDTH = 1280  # Of the pictures. Claude points at places in them in pixels.
_ENV = {"ENABLE_TOOL_SEARCH": "false", "CLAUDE_CODE_MAX_RETRIES": "2", "DISABLE_AUTOUPDATER": "1", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "API_TIMEOUT_MS": "60000"}

INSTRUCTIONS = bigbrain.INSTRUCTIONS + """

The tool screen works inside windows and web pages. Places are in pixels of the latest picture, x from the left and y from the top. Aim at the middle of a thing, and name it as it is called there, in a few words. \
Each call costs the owner two seconds of waiting, so do the whole job in one call whenever you can. \
For what is in the picture, use click X Y. For what only appears after a click, don't stop to look: tap NAME clicks the button, link or box with that name as soon as it is there, and fill NAME = TEXT writes into the box with that name. They also find what is further down on the page, so never scroll for that. \
show NAME scrolls to something by its words and gives you a picture, if you have to see what is around it: that is quicker than scrolling and looking. \
You know what things are mostly called. To reply to a message that is in the list: click 400 210 Maya, tap Reply, fill Message = ..., tap Send. A new mail in Gmail: open mail.google.com, tap Compose, fill To = ..., press tab, fill Subject? = ..., fill Message Body = ..., tap Send. A ? after a name means that it may be missing there, and is left out then. \
If a name is a little different there, he finds it mostly. If he doesn't, nothing wrong happens: the steps after it aren't done, and you get a picture and the names that are there. \
Look first only if you have to read, compare or choose something that you can't see yet. A wait is hardly ever needed, because he waits for the app by himself after each step. Write no words before you are done, only call tools. \
Set last to true in a call after which the job is finished, if all goes well. Then the owner can go on at once, and you still get a picture to check it. \
Leave last out if more has to be done or read after it, or if they asked a question."""

STEP = {"type": "string", "description": "One of: click X Y what | double X Y what | right X Y what | triple X Y what | move X Y | type TEXT | press KEYS | tap NAME | fill NAME = TEXT | show NAME | open APP or ADDRESS | scroll down 5 | scroll X Y up 5 | drag X Y X2 Y2 what | wait SECONDS | look"}
LAST = {"type": "boolean", "description": "true if the job is finished once this has worked"}
SCREEN = {"type": "object", "properties": {"steps": {"type": "array", "items": STEP, "minItems": 1, "maxItems": 12}, "last": LAST}, "required": ["steps"]}
_GO = object()  # Everything is done, so the user can go on. Claude still gets a picture, to check it.
_ANSWERS = {"find_files", "list_open_windows", "system_info", "read_clipboard", "folder_info", "pc_fact", "weather", "recall", "list_routines", "selected_text", "what_i_did", "research"}  # They look something up, so what they say has to be read first.
_WAYS = {"click": "click", "double_click": "double", "right_click": "right", "triple_click": "triple", "move": "hover"}


def installed() -> bool:
    return _program().exists()


def _program():
    return APP_DIR / ".venv" / "Lib" / "site-packages" / "claude_agent_sdk" / "_bundled" / "claude.exe"


def _clean_env() -> dict:
    """Only the API key counts, and no other setting for Claude that may be lying around."""
    return {name: value for name, value in os.environ.items() if name.upper() == KEY_NAME or not name.upper().startswith(("ANTHROPIC", "CLAUDE"))}


def has_key() -> bool:
    """Whether there is an API key for Claude on this PC."""
    return bool(os.environ.get(KEY_NAME, "").strip())


def _no_window() -> None:
    """Anthropic's program is one for the command line, so Windows opened a black window each time it was started. The SDK has no option against that."""
    import anyio
    from claude_agent_sdk._internal.transport import subprocess_cli

    class Hidden:
        def __getattr__(self, name):
            return getattr(anyio, name)

        @staticmethod
        async def open_process(*command, **options):
            return await anyio.open_process(*command, **{"creationflags": subprocess.CREATE_NO_WINDOW, **options})
    if not hasattr(subprocess_cli, "_hidden"):
        subprocess_cli.anyio = subprocess_cli._hidden = Hidden()


class ClaudeBrain:
    """Works like BigBrain in bigbrain.py, so that brain.py can use either."""
    name = "Claude"

    def __init__(self, model: str = "", make=None):
        self.model, self._make = model or MODEL, make or self._client
        self._rests_until, self._talk, self.asked = 0.0, [], 0
        self._loop = asyncio.new_event_loop()
        threading.Thread(target=self._loop.run_forever, daemon=True, name="claude").start()
        self._waiting_room: Future | None = None  # A connection that is made ahead of time, because that takes a second.
        self._made = 0.0  # When that connection was made.
        self._after = None  # The check of the last job, which goes on while the user is free again.
        self.tell_later = lambda kind, what: None  # Set by the engine: ("say", words) or ("go on", a function that does the rest).
        self._begun = None  # A request that was asked while the user was still speaking: (its words, picture, when, client, answer).
        self._lock = threading.RLock()

    @property
    def ready(self) -> bool:
        return time.monotonic() >= self._rests_until

    @property
    def waiting(self) -> bool:
        return bool(self._talk) and self._talk[-1][2].rstrip().endswith("?") and time.monotonic() - self._talk[-1][0] < 90

    def forget(self) -> None:
        self._talk = []

    def warm_up(self) -> None:
        if self._waiting_room is None:
            self._made = time.time()
            self._waiting_room = asyncio.run_coroutine_threadsafe(self._connect(), self._loop)

    def check(self) -> None:
        """Does it answer? Raises Trouble if not. Nothing private is sent."""
        self._ask([{"type": "text", "text": "Reply with the word ready."}], lambda *_: {"content": []}, lambda: False)

    def write(self, instructions: str, wish: str) -> str:
        return self._ask([{"type": "text", "text": f"{instructions}\n\n{wish}\n\nWrite only that, and call no tools."}], lambda *_: {"content": [{"type": "text", "text": "No tools now."}]}, lambda: False)

    # --- The connection ---

    def _client(self):
        from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient, create_sdk_mcp_server, tool
        _no_window()
        tools, calls = [], queue.Queue()  # What Claude wants to be done. It is done by the thread that asked.
        for name, description, schema in self._offered():
            async def call(args, name=name):
                done = Future()
                calls.put((name, args, done))
                return await asyncio.wrap_future(done)
            tools.append(tool(name, description, schema)(call))
        for name in [name for name in os.environ if name.upper().startswith(("ANTHROPIC", "CLAUDE"))]:
            del os.environ[name]
        client = ClaudeSDKClient(ClaudeAgentOptions(
            model=self.model, system_prompt=INSTRUCTIONS, tools=[], setting_sources=[], strict_mcp_config=True, mcp_servers={"pc": create_sdk_mcp_server("pc", tools=tools)}, allowed_tools=["mcp__pc__*"],
            include_partial_messages=True, effort="low", max_turns=bigbrain.MOST_LOOKS, cwd=str(APP_DIR), env=_ENV, extra_args={"no-session-persistence": None}, max_buffer_size=20_000_000, stderr=lambda line: None))
        client.calls = calls
        return client

    @staticmethod
    def _offered() -> list[tuple]:
        def with_last(one):
            schema = bigbrain.schema(one)
            return schema if one.name in _ANSWERS else {**schema, "properties": {**schema["properties"], "last": {"type": "boolean"}}}  # What it means is in the instructions. Said 66 times it only takes longer to read.
        others = [(one.name, one.description, with_last(one)) for one in bigbrain._chosen(None)]
        return [("screen", "Work on the screen with the mouse and keyboard: one or more steps in order. Returns a new picture.", SCREEN), *others,
                ("not_for_me", "Call this if the words were clearly said to somebody else.", {"type": "object", "properties": {}})]

    async def _connect(self):
        client = self._make()
        await client.connect()
        return client

    async def _turn(self, client, content: list) -> str:
        """One request, with everything that Claude does for it. Returns its last words."""
        async def message():
            yield {"type": "user", "message": {"role": "user", "content": content}}
        await client.query(message())
        words, writing, seen, tools = "", None, 0, 0  # writing: the steps on the screen that are just being written down, as far as they have come.
        async for said in client.receive_response():
            kind = type(said).__name__
            if kind == "StreamEvent":  # Each step is done as soon as it can be read, not when the last one is written.
                event = said.event
                if event.get("type") == "message_start":
                    tools = 0
                elif event.get("type") == "content_block_start":
                    block = event.get("content_block") or {}
                    writing, seen = ("" if block.get("type") == "tool_use" and str(block.get("name", "")).endswith("__screen") and not tools else None), 0  # What another tool has to do before comes first.
                    tools += block.get("type") == "tool_use"
                elif event.get("type") == "content_block_delta" and writing is not None:
                    writing += (event.get("delta") or {}).get("partial_json") or ""
                    steps = steps_so_far(writing)
                    for number in range(seen, len(steps)):
                        client.calls.put(("early", {"number": number, "step": steps[number]}, None))
                    seen = max(seen, len(steps))
                continue
            if kind == "AssistantMessage":
                self.asked += 1
                if problem := getattr(said, "error", None):
                    raise _trouble(problem, " ".join(getattr(block, "text", "") for block in said.content))
                spoken = " ".join(block.text for block in said.content if hasattr(block, "text")).strip()
                words = spoken or ("" if any(type(block).__name__ == "ToolUseBlock" for block in said.content) else words)
            elif kind == "RateLimitEvent" and said.rate_limit_info.status == "rejected":
                raise _trouble("rate_limit", "", getattr(said.rate_limit_info, "resets_at", None))
            elif kind == "ResultMessage" and said.is_error:
                raise _trouble(str(said.subtype), str(said.result or ""))
        return words

    def _start(self, content: list) -> tuple:
        """Ask, through the connection that was made ahead. Returns the client and the answer to come."""
        self.warm_up()
        room, self._waiting_room = self._waiting_room, None
        if time.time() - self._made > OLD and room.done() and not room.exception():  # The PC may have slept meanwhile.
            asyncio.run_coroutine_threadsafe(_close(room.result()), self._loop)
            room = asyncio.run_coroutine_threadsafe(self._connect(), self._loop)
        try:
            client = room.result(20)
        except Exception as error:
            raise Trouble("away", "Claude doesn't start", f"{type(error).__name__}: {error}") from None
        return client, asyncio.run_coroutine_threadsafe(self._turn(client, content), self._loop)

    def begin(self, request: str, said: str, picture) -> None:
        """Ask already, while the user may still go on speaking. Nothing is done before do() is called with the same words."""
        content, _ = self._content(request, said, picture, [])
        with self._lock:
            self.drop()
            client, answer = self._start(content)
            self._begun = begun = ((request, said), picture, time.monotonic(), client, answer)
            self.warm_up()  # The next one shouldn't have to wait if this one isn't used.
        timer = threading.Timer(KEPT, lambda: self._begun is begun and self.drop())
        timer.daemon = True
        timer.start()

    def drop(self) -> None:
        """The user said something else after all."""
        with self._lock:
            begun, self._begun = self._begun, None
            if begun:
                begun[4].cancel()
                asyncio.run_coroutine_threadsafe(_close(begun[3]), self._loop)

    def _take(self, request: str, said: str):
        with self._lock:
            begun = self._begun
            if begun and begun[0] == (request, said) and not (begun[4].done() and (begun[4].cancelled() or begun[4].exception())):
                self._begun = None
                return begun
            self.drop()
            return None

    def _ask(self, content: list, do, stopped, begun=None, later=None) -> str | None:
        """Ask, and do what Claude wants meanwhile, on this thread. None if the user stopped it. later is for going on with a job that was
        thought to be finished: (client, answer, the call that came)."""
        client, first = None, None
        try:
            client, answer, *first = later or (begun[3:] if begun else self._start(content))
            while True:
                try:
                    name, args, done = first.pop() if first else client.calls.get(timeout=0.05)
                except queue.Empty:
                    if answer.done():
                        try:
                            return answer.result()
                        except Trouble:
                            raise
                        except Exception as error:  # Its program ended, or the internet went away.
                            raise Trouble("other", "The connection to Claude broke off", f"{type(error).__name__}: {error}") from None
                    if stopped():
                        answer.cancel()
                        return None
                    continue
                if name == "early":
                    try:
                        do(name, args)
                    except Exception:
                        pass  # The same step comes again with the whole call, and is told about there.
                    continue
                try:
                    told = do(name, args)
                    if isinstance(told, tuple) and told[0] is _GO:
                        self._check_later(client, answer, done, *told[1:])
                        client = None  # It is still in use.
                        return "(done)"
                    done.set_result(told)
                except Exception as error:  # Claude is told, and can try something else.
                    done.set_result({"content": [{"type": "text", "text": f"FAILED: {type(error).__name__}: {error}"}], "is_error": True})
                if stopped():
                    answer.cancel()
                    return None
        except Trouble as trouble:
            self._rests_until = time.monotonic() + {"key": 3600, "limit": trouble.wait or 900}.get(trouble.kind, 20)
            raise
        finally:
            if client is not None:
                asyncio.run_coroutine_threadsafe(_close(client), self._loop)
            if self.ready:
                self.warm_up()  # For the next request.

    def _check_later(self, client, answer, done, told, look, words, resume) -> None:
        """Show Claude how the screen looks now, while the user is free again. Mostly it only says that all is well. If not, the engine is told."""
        def check():
            picture = _when_calm(getattr(look, "only_look", look))
            if picture is not None:
                data, _ = _shown(picture)
                told["content"].append({"type": "image", "data": data, "mimeType": "image/jpeg"})
            done.set_result(told)
            until = time.monotonic() + 15
            while self._after is mine and time.monotonic() < until:
                try:
                    call = client.calls.get(timeout=0.05)
                except queue.Empty:
                    if not answer.done():
                        continue
                    if self._after is mine and not answer.cancelled() and not answer.exception():
                        reply = re.sub(r"[*_`#]+", "", answer.result()).strip()
                        self._talk = [*self._talk[:-1], (time.monotonic(), words, reply or "(done)")]
                        if reply and not reply.lower().startswith("(done)"):
                            self.tell_later("say", reply)
                    break
                if call[0] == "early":  # Its real call follows.
                    continue
                if self._after is mine:  # It wasn't finished after all.
                    self._after = None
                    self.tell_later("go on", lambda: resume(client, answer, call, picture))
                    return
            answer.cancel()
            asyncio.run_coroutine_threadsafe(_close(client), self._loop)
        mine = self._after = threading.Thread(target=check, daemon=True, name="check")
        mine.start()

    def leave(self) -> None:
        """The user has gone on with something else, so the last job isn't checked any more."""
        self._after = None

    def _content(self, request: str, said: str, picture, done: list) -> tuple[list, tuple[int, int]]:
        """What Claude is asked, and how large its picture is."""
        words = _heard(request, said)
        recent = "\n".join(f"Owner: {asked}\nYou: {answer}" for when, asked, answer in self._talk if time.monotonic() - when < TALK)
        text = (f"What was said before:\n{recent}\n\n" if recent else "") + f"{time.strftime('It is %A, %d %B %Y, %H:%M.')} The owner says: {words}"
        if done:
            text += f"\n(You had begun with this already. Done so far: {'; '.join(done[-12:])}. Go on from there.)"
        content = [{"type": "text", "text": text}]
        size = (WIDTH, 800)
        if picture is not None:
            data, size = _shown(picture)
            content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": data}})
            content.append({"type": "text", "text": f"This is the screen now, {size[0]} x {size[1]} pixels."})
        return content, size

    # --- What the user asked for ---

    def do(self, request: str, said: str, ctx, run, stopped, look, heard=lambda: "", settled=None, tools=None, done=None) -> str | None:
        """See BigBrain.do."""
        self.leave()
        settled, done = settled or look, [] if done is None else done
        before, begun = len(done), None if done else self._take(request, said)
        state = {"picture": look(begun[1]) if begun else look(), "size": (WIDTH, 800), "ignored": False, "early": [], "settled": settled, "ctx": ctx}
        content, state["size"] = self._content(request, said, state["picture"], done)

        def one(name, args):
            """Do what Claude asks for, and show it the screen afterwards."""
            if name == "not_for_me":
                state["ignored"] = True
                return _told("OK. Say nothing more.")
            results, early, last = [], state["early"], bool(args.pop("last", False))
            ctx.in_a_hurry = last  # Then opening an app doesn't have to wait for its window.
            if name == "early":  # A step from a call that is still being written.
                number, step = args["number"], args["step"]
                if number < len(early) and early[number][0] == step or any(not result.startswith("OK") for _, result in early) or stopped():
                    return None  # Done already, because Claude began anew, or something before it failed.
                early.append((step, _step(step, state, run, stopped)))
                return None
            if name == "screen":
                for step in map(read_step, args.get("steps") or []):
                    if stopped():
                        break
                    result = early.pop(0)[1] if early and early[0][0] == step else _step(step, state, run, stopped)
                    label = f"{step.get('do')} {step.get('what') or step.get('text') or step.get('keys') or step.get('direction') or ''}".strip()
                    results.append(f"{label[:80]}: {result}")
                    done.append(label[:120] + ("" if result.startswith("OK") else " (didn't work)"))
                    if not result.startswith("OK"):
                        results.append("The steps after this one were not done.")
                        break
                early.clear()
            else:
                results.append(run(name, args))
                done.append(f"{name.replace('_', ' ')} {' '.join(str(value)[:60] for value in args.values())}".strip() + ("" if results[0].startswith("OK") else " (didn't work)"))
            if correction := heard():
                results.append(f"The owner has just said, while you work: {correction}. This is newer, so it counts more.")
            else:
                correction = ""
            told = _told("\n".join(results) or "Nothing was done")
            if last and not correction and not stopped() and results and all(": OK" in f": {result}" for result in results):
                return _GO, told, look, _heard(request, said), resume
            if (name == "screen" or name in bigbrain._CHANGES_SCREEN) and not stopped() and (picture := settled()) is not None:
                state["picture"] = picture
                data, state["size"] = _shown(picture)
                told["content"].append({"type": "image", "data": data, "mimeType": "image/jpeg"})
            return told

        def resume(client, answer, call, picture):
            """Go on with it, after it was thought to be finished."""
            if picture is not None:
                state["picture"] = look(picture)
                state["size"] = _shown(picture)[1]
            state["early"].clear()
            state["old"] = None
            ctx.asks_instead = True
            try:
                reply = self._ask([], one, stopped, later=(client, answer, call))
            except Trouble as trouble:
                reply = f"{trouble}, so I stopped in the middle"
            finally:
                ctx.asks_instead = ctx.in_a_hurry = False
            return "Stopped" if reply is None else bigbrain._honest(re.sub(r"[*_`#]+", "", reply).strip() or "(done)", done)
        ctx.asks_instead = True
        try:
            try:
                reply = self._ask(content, one, stopped, begun)
            except Trouble as trouble:
                if trouble.kind not in ("other", "away") or len(done) != before or stopped():
                    raise
                self._rests_until = 0.0  # Nothing was done yet, so once more with a new connection. That mostly helps.
                reply = self._ask(content, one, stopped)
        except Trouble as trouble:
            if len(done) == before:
                raise
            reply = f"{trouble}, so I stopped in the middle. Say go on, and I'll go on"
        finally:
            ctx.asks_instead = ctx.in_a_hurry = False
        if reply is None:
            return "Stopped"
        if state["ignored"] and len(done) == before:
            return None
        reply = bigbrain._honest(re.sub(r"[*_`#]+", "", reply).strip() or "(done)", done)
        self._talk = [*self._talk, (time.monotonic(), _heard(request, said), reply)][-4:]
        return reply


def _when_calm(look, most: float = 2.0):
    """A picture of the screen once it stands still. It doesn't use the microphone, unlike the one for a job, so that he can listen meanwhile."""
    from PIL import ImageChops
    time.sleep(0.25)
    last, until = None, time.monotonic() + most
    while True:
        picture = look()
        full = getattr(picture, "full", None)
        if picture is None or full is None:
            return picture
        small = full.reduce(max(1, full.width // 180)).convert("L")
        if last is not None and last.size == small.size and max(ImageChops.difference(small, last).getextrema()) < 24 or time.monotonic() > until:
            return picture
        last = small
        time.sleep(0.12)


def _heard(request: str, said: str) -> str:
    if said.startswith("\u2248"):  # Not a translation, but what the other ear heard.
        return f"{request}\n(the same words, as the ear for Telugu wrote them down: {said[1:]})"
    return f"{said}\n(automatic translation: {request})" if said and said != request else request


_NUMBERS = r"(-?\d+)[ ,]+(-?\d+)"


def read_step(step) -> dict:
    """One step as Claude writes it, in few words, because every word takes time: "click 568 131 Bank mail"."""
    if isinstance(step, dict):
        return step
    word, _, rest = str(step).strip().partition(" ")
    word, rest = word.lower().strip(":"), rest.strip(" ") if word.lower() != "type" else rest
    kinds = {"click": "click", "double": "double_click", "double_click": "double_click", "right": "right_click", "right_click": "right_click", "triple": "triple_click", "triple_click": "triple_click", "move": "move"}
    if word in kinds:
        place = re.match(rf"{_NUMBERS}\s*(.*)", rest, re.S)
        return {"do": kinds[word], "x": int(place[1]), "y": int(place[2]), "what": place[3].strip()} if place else {"do": kinds[word], "what": rest}
    if word == "type":
        return {"do": "type", "text": rest}
    if word == "press":
        return {"do": "press", "keys": rest}
    if word == "fill":
        name, _, text = rest.partition(" = ") if " = " in rest else rest.partition("=")
        return {"do": "fill", "what": name.strip(), "text": text.strip()}
    if word in ("tap", "open", "show"):
        return {"do": word, "what": rest}
    if word == "drag" and (found := re.match(rf"{_NUMBERS}(?: to)?[ ,]+{_NUMBERS}\s*(.*)", rest)):
        return {"do": "drag", "x": int(found[1]), "y": int(found[2]), "to_x": int(found[3]), "to_y": int(found[4]), "what": found[5]}
    if word == "scroll" and (found := re.match(rf"(?:{_NUMBERS} )?(up|down|left|right)(?: (\d+))?", rest)):
        return {"do": "scroll", "direction": found[3], "amount": int(found[4] or 5), **({"x": int(found[1]), "y": int(found[2])} if found[1] else {})}
    if word == "wait":
        return {"do": "wait", "amount": float(re.match(r"[\d.]*", rest)[0].strip(".") or 1)}
    return {"do": word or "nothing"}


def steps_so_far(text: str) -> list[dict]:
    """The finished steps in a call that is still being written: '{"steps": ["click 5 5 To", "ty' has one."""
    begin = text.find("[")
    if begin < 0:
        return []
    reader, at, steps = json.JSONDecoder(), begin + 1, []
    while True:
        while at < len(text) and text[at] in " ,\r\n\t":
            at += 1
        try:
            step, at = reader.raw_decode(text, at)
        except ValueError:
            return steps
        if not isinstance(step, (dict, str)):
            return steps
        steps.append(read_step(step))


def _step(step: dict, state: dict, run, stopped) -> str:
    """One step on the screen, in Jarvis's own words."""
    kind = step.get("do")
    wide, high = state["size"]

    def place(x, y):
        return (step.get(x) or 0) * 1000 / wide, (step.get(y) or 0) * 1000 / high
    if kind == "look":
        return "OK"
    if kind == "wait":
        until = time.monotonic() + min(max(step.get("amount") or 1, 0.2), 5)
        if (step.get("amount") or 1) <= 1 and state.get("settled"):  # Long enough is when the screen stands still again.
            time.sleep(0.2)
            state["settled"]()
            return "OK"
        while time.monotonic() < until and not stopped():
            time.sleep(0.05)
        return "OK"
    if kind == "open":
        return _open(str(step.get("what") or ""), state, run)
    if kind == "show":
        bring = getattr(state.get("ctx"), "bring", None)
        if not bring or not bring(str(step.get("what") or "")):
            return f"OK: it is visible already, or nothing here is called '{step.get('what')}'. Look at the picture"
        time.sleep(0.25)
        return "OK: scrolled there"
    if kind in ("tap", "fill"):
        return _by_name(step, state, run, stopped)
    x, y = place("x", "y")
    details = {"name": bigbrain._plain(str(step.get("what") or "that")), "x": x, "y": y}
    if kind in _WAYS:
        if step.get("x") is None or step.get("y") is None:
            return "FAILED: x and y are missing"
        steps = [(_WAYS[kind], details)]
    elif kind == "type":
        steps = [("write", {"text": step.get("text") or ""})]
    elif kind == "press":
        steps = [("press", {"keys": "+".join(bigbrain._KEYS.get(part.strip().lower().replace("_", ""), part.strip().lower()) for part in str(step.get("keys") or "").split("+"))})]
    elif kind == "scroll":
        steps = [("scroll", {"direction": step.get("direction") or "down", "amount": max(1, min(30, step.get("amount") or 5)), **({"x": x, "y": y} if step.get("x") is not None else {})})]
    elif kind == "drag":
        to_x, to_y = place("to_x", "to_y")
        steps = [("drag", {**details, "to": "there", "to_x": to_x, "to_y": to_y})]
    else:
        return "FAILED: there is no such step"
    for way, what in steps:
        result = run("work_step", {"kind": way, "details": json.dumps(what)})
        time.sleep(0.06)  # Lets the app take it before the next one.
    return result


def _open(what: str, state: dict, run) -> str:
    """An app or a page, in the middle of a job."""
    from .phrases import SITES
    address = SITES.get(what.lower().removeprefix("www.")) or (what if re.fullmatch(r"(?:https?://)?[\w-]+(?:\.[\w-]+)+(?:[/?#]\S*)?", what) else "")
    result = run("open_website", {"url": address}) if address else run("open_app", {"name": what})
    state["old"], state["opening"] = None, True  # Everything is new now.
    if result.startswith("OK") and state.get("settled"):
        state["settled"]()
    return result


def _by_name(step: dict, state: dict, run, stopped) -> str:
    """A click on something, or writing into it, by what it is called. It may only just be opening."""
    from . import names
    look, seen = getattr(state.get("ctx"), "things", None), getattr(state.get("ctx"), "seen", None)
    if look is None or seen is None or (now := look()) is None:
        return "FAILED: that doesn't work here. Use click X Y with the picture"
    name, first, opening = (step.get("what") or "").strip(), [now], state.pop("opening", False)
    perhaps, name = name.endswith("?"), name.rstrip("? ")
    try:
        thing, there = names.wait_for(name, lambda texts=False: look(texts=True) or [] if texts else first.pop() if first else look() or [], step["do"] == "fill", state.get("old") or (),
                                      state.get("settled") or (lambda: None), stopped, opening, perhaps, getattr(state["ctx"], "bring", None))
    except names.NotThere as problem:
        return f"OK: there is no {name}, so that was left out" if perhaps else f"FAILED: {problem}"
    place = seen.relative(thing.place)
    if place is None:
        return "FAILED: it is on another screen"
    details = {"name": thing.name[:120], "x": place[0], "y": place[1]}
    result = run("work_step", {"kind": "fill", "details": json.dumps({**details, "text": step.get("text") or ""})} if step["do"] == "fill" else {"kind": "click", "details": json.dumps(details)})
    state["old"] = there if step["do"] == "tap" else None  # What was there before the click. Writing doesn't change the page.
    return result


def _told(words: str) -> dict:
    return {"content": [{"type": "text", "text": words}]}


def _shown(picture) -> tuple[str, tuple[int, int]]:
    """The picture as Claude gets it, and its size in pixels. That is worked out only once for each."""
    if ready := getattr(picture, "shown", None):
        return ready
    import base64
    import io
    full = getattr(picture, "full", None)
    if full is None:
        from PIL import Image
        full = Image.open(io.BytesIO(picture.data))
    full = full.convert("RGB")
    if full.width > WIDTH:
        full = full.resize((WIDTH, round(full.height * WIDTH / full.width)))
    packed = io.BytesIO()
    full.save(packed, "JPEG", quality=82)
    picture.shown = base64.b64encode(packed.getvalue()).decode(), full.size
    return picture.shown


def _trouble(problem: str, words: str, resets=None) -> Trouble:
    if "authentic" in problem or "auth login" in words or "billing" in problem:
        return Trouble("key", f"Claude didn't accept your API key. Check {KEY_NAME} and restart Jarvis", f"{problem}: {words}")
    if "rate_limit" in problem or "limit" in words.lower():
        trouble = Trouble("limit", "The limit of your Claude API key is reached for now", f"{problem}: {words}")
        trouble.wait = min(max(resets - time.time(), 60), 6 * 3600) if isinstance(resets, (int, float)) else 900
        return trouble
    return Trouble("other", "Claude had a problem", f"{problem}: {words}")


async def _close(client) -> None:
    try:
        await asyncio.wait_for(client.disconnect(), 8)
    except Exception:
        pass  # It has ended by itself.


class Several:
    """The big brains that the user has, the best first. If one can't help just now, the next one does."""

    def __init__(self, *brains):
        self.brains, self._last = list(brains), None

    @property
    def ready(self) -> bool:
        return any(one.ready for one in self.brains)

    @property
    def waiting(self) -> bool:
        return self._last in self.brains and self._last.ready and self._last.waiting

    @property
    def name(self) -> str:
        return next((one.name for one in self.brains if one.ready), "")

    def forget(self) -> None:
        for one in self.brains:
            one.forget()

    def begin(self, *args) -> None:
        for one in self.brains:
            if one.ready:
                if hasattr(one, "begin"):
                    one.begin(*args)
                return

    def leave(self) -> None:
        for one in self.brains:
            if hasattr(one, "leave"):
                one.leave()

    def drop(self) -> None:
        for one in self.brains:
            if hasattr(one, "drop"):
                one.drop()

    def _first(self, ask):
        trouble = None
        for one in self.brains:
            if one.ready:
                try:
                    answer = ask(one)
                    self._last = one
                    return answer
                except Trouble as problem:
                    trouble = trouble or problem
        raise trouble or Trouble("away", "No big brain is ready")

    def do(self, *args, **more):
        return self._first(lambda one: one.do(*args, **more))

    def write(self, *args):
        return self._first(lambda one: one.write(*args))
