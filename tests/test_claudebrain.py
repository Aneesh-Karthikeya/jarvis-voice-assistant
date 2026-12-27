"""Claude as the big brain, against a stand-in for Anthropic's program. Nothing is sent anywhere, and nothing is clicked."""
import asyncio
import json
import os
import queue
import sys
import time
import unittest
from concurrent.futures import Future
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from voicecontrol import assist, bigbrain, claude, claudebrain, engine, extras, names  # noqa: F401  (they add their actions)


def picture():
    return SimpleNamespace(data=b"x", full=Image.new("RGB", (2560, 1600), "white"), position=lambda x, y: (x, y))


class AssistantMessage:
    def __init__(self, text="", error=None):
        self.content, self.error = [SimpleNamespace(text=text)] if text else [ToolUseBlock()], error


class ToolUseBlock:
    pass


class RateLimitEvent:
    def __init__(self):
        self.rate_limit_info = SimpleNamespace(status="rejected", resets_at=time.time() + 600)


class ResultMessage:
    is_error, subtype, result = False, "success", ""


class Program:
    """Plays a list: (tool, its details) is a call, words are an answer, anything else is a message."""

    def __init__(self, brain, plays, log):
        self.brain, self.plays, self.log, self.calls = brain, plays, log, queue.Queue()

    async def connect(self):
        self.log.append("connected")

    async def disconnect(self):
        self.log.append("closed")

    async def query(self, messages):
        async for message in messages:
            self.log.append(message)

    async def receive_response(self):
        for play in self.plays:
            if isinstance(play, tuple):
                yield AssistantMessage()
                done = Future()
                self.calls.put((*play, done))
                self.log.append(await asyncio.wrap_future(done))
            else:
                yield AssistantMessage(play) if isinstance(play, str) else play
        yield ResultMessage()


class Owner:
    def __init__(self):
        self.asks_instead, self.behind, self.in_a_hurry = False, None, False


class ClaudeTests(unittest.TestCase):
    def do(self, *plays, result="OK: done", stopped=lambda: False, heard=lambda: "", said="", request="write to Sam", brain=None, owner=None):
        log, did, owner = [], [], owner or Owner()
        brain = brain or claudebrain.ClaudeBrain(make=lambda: Program(brain_box[0], plays, log))
        brain_box = [brain]
        brain._make = lambda: Program(brain, plays, log)
        brain._waiting_room = None

        def run(name, args):
            self.assertTrue(owner.asks_instead)
            did.append((args["kind"], json.loads(args["details"])) if name == "work_step" else (name, args))
            return result(name, args) if callable(result) else result
        reply = brain.do(request, said, owner, run, stopped, picture, heard)
        self.assertFalse(owner.asks_instead)
        return reply, did, log, brain

    def test_several_steps_in_one_go(self):
        reply, did, log, _ = self.do(("screen", {"steps": [{"do": "click", "what": "To box", "x": 640, "y": 400}, {"do": "type", "text": "sam@example.com"}, {"do": "press", "keys": "Ctrl+Enter"}, {"do": "scroll", "direction": "down", "amount": 3}]}), "It's sent.")
        self.assertEqual(reply, "It's sent.")
        self.assertEqual([kind for kind, _ in did], ["click", "write", "press", "scroll"])
        self.assertEqual((did[0][1]["x"], did[0][1]["y"], did[2][1]["keys"]), (500.0, 500.0, "ctrl+enter"))  # Pixels become parts of a thousand.
        first = next(entry for entry in log if isinstance(entry, dict) and "message" in entry)["message"]["content"]
        self.assertEqual([part["type"] for part in first], ["text", "image", "text"])
        self.assertIn("1280 x 800", first[2]["text"])
        told = next(entry for entry in log if isinstance(entry, dict) and "content" in entry)
        self.assertEqual([part["type"] for part in told["content"]], ["text", "image"])  # One new picture for all four.

    def test_stops_at_the_first_step_that_fails(self):
        _, did, log, _ = self.do(("screen", {"steps": [{"do": "click", "what": "Send", "x": 1, "y": 1}, {"do": "press", "keys": "enter"}]}), "I left it.", result="CANCELLED: the user did not approve this.")
        self.assertEqual(len(did), 1)
        self.assertIn("were not done", str(log))

    def test_steps_are_done_while_the_rest_is_still_written(self):
        click, words = {"do": "click", "what": "To", "x": 1, "y": 1}, {"do": "type", "text": "hello, [you]"}
        whole = json.dumps({"steps": [click, words]})
        self.assertEqual([len(claudebrain.steps_so_far(whole[:n])) for n in (5, 20, whole.index("}") + 1, len(whole) - 4, len(whole))], [0, 0, 1, 1, 2])

        class StreamEvent:
            def __init__(self, kind, **more):
                self.event = {"type": kind, **more}
        half = whole.index("}") + 3
        events = [StreamEvent("content_block_start", content_block={"type": "tool_use", "name": "mcp__pc__screen"}), StreamEvent("content_block_delta", delta={"partial_json": whole[:half]}), StreamEvent("content_block_delta", delta={"partial_json": whole[half:]})]
        order = []
        _, did, log, _ = self.do(*events, ("screen", {"steps": [click, words]}), "Done", result=lambda name, args: order.append(args["kind"]) or "OK: done")
        self.assertEqual([kind for kind, _ in did], ["click", "write"])  # Each only once.
        self.assertIn("type hello, [you]: OK", str(log))
        # One that is refused stops the others, and Claude is told.
        _, did, log, _ = self.do(*events, ("screen", {"steps": [click, words]}), "I left it.", result="CANCELLED: the user did not approve this.")
        self.assertEqual(len(did), 1)
        self.assertIn("were not done", str(log))

    def test_steps_in_few_words(self):
        for words, step in {"click 568 131 Bank mail": {"do": "click", "x": 568, "y": 131, "what": "Bank mail"}, "type see you at 5, ok?": {"do": "type", "text": "see you at 5, ok?"}, "press ctrl+s": {"do": "press", "keys": "ctrl+s"},
                            "scroll down 8": {"do": "scroll", "direction": "down", "amount": 8}, "scroll 300 400 up": {"do": "scroll", "direction": "up", "amount": 5, "x": 300, "y": 400}, "wait 2": {"do": "wait", "amount": 2.0}, "look": {"do": "look"},
                            "drag 10 20 to 300 400 Report": {"do": "drag", "x": 10, "y": 20, "to_x": 300, "to_y": 400, "what": "Report"}, "double 5 6 Report.docx": {"do": "double_click", "x": 5, "y": 6, "what": "Report.docx"}}.items():
            self.assertEqual(claudebrain.read_step(words), step, words)
        self.assertEqual(claudebrain.steps_so_far('{"steps": ["click 5 6 To", "type a \\"b\\"", "pre'), [{"do": "click", "x": 5, "y": 6, "what": "To"}, {"do": "type", "text": 'a "b"'}])
        self.assertEqual(claudebrain.read_step("type two\nlines")["text"], "two\nlines")
        _, did, *_ = self.do(("screen", {"steps": ["click 640 400 To box", "type sam@example.com", "press Enter"]}), "(done)")
        self.assertEqual([kind for kind, _ in did], ["click", "write", "press"])
        self.assertIn("x and y are missing", str(self.do(("screen", {"steps": ["click the box"]}), "Done")[2]))

    def test_goes_on_by_name_on_a_page_that_only_opens_then(self):
        """Without a new look: that saves two seconds for each page."""
        for words, step in {"tap Reply": {"do": "tap", "what": "Reply"}, "fill To = sam@example.com": {"do": "fill", "what": "To", "text": "sam@example.com"}, "fill Message = 1 + 1 = 2": {"do": "fill", "what": "Message", "text": "1 + 1 = 2"},
                            "open mail.google.com": {"do": "open", "what": "mail.google.com"}, "show Dosti": {"do": "show", "what": "Dosti"}}.items():
            self.assertEqual(claudebrain.read_step(words), step)
        owner, pages = Owner(), {"list": ["Compose", "Inbox"], "mail": ["Compose", "To", "Message", "Send", "Send feedback"]}
        owner.page, owner.seen = "list", SimpleNamespace(relative=lambda place: place)
        owner.things = lambda texts=False: [names.Thing(name, (number, 7), name in ("To", "Message")) for number, name in enumerate(pages[owner.page])]

        def result(name, args):
            if name == "work_step" and json.loads(args["details"])["name"] == "Compose":
                owner.page = "mail"
            return "OK: done"
        steps = ["open mail.google.com", "tap Compose", "fill To = sam@example.com", "fill Subject? = Hi", "fill Message = I'm late", "tap Send"]
        reply, did, log, _ = self.do(("screen", {"steps": steps, "last": True}), "(done)", result=result, owner=owner)
        self.assertEqual([(kind, args.get("name") or args.get("url"), args.get("text")) for kind, args in did], [("open_website", "mail.google.com", None), ("click", "Compose", None), ("fill", "To", "sam@example.com"), ("fill", "Message", "I'm late"), ("click", "Send", None)])
        self.assertEqual((reply, sum(isinstance(entry, dict) and "message" in entry for entry in log)), ("(done)", 1))
        owner.page = "list"  # What isn't there stops the rest, and Claude is told what is there instead.
        _, did, log, _ = self.do(("screen", {"steps": ["tap Archive", "tap Compose"]}), "Hm.", result=result, owner=owner)
        self.assertEqual(did, [])
        self.assertIn("nothing here is called 'Archive'. What is here: Compose; Inbox", str(log))
        self.assertIn("were not done", str(log))
        self.assertIn("doesn't work here", str(self.do(("screen", {"steps": ["tap Compose"]}), "Hm.")[2]))  # In a window behind the others.

    def test_nothing_overtakes_what_another_tool_has_to_do_first(self):
        class StreamEvent:
            def __init__(self, kind, **more):
                self.event = {"type": kind, **more}
        whole = json.dumps({"steps": ["tap Compose"]})
        events = [StreamEvent("message_start"), StreamEvent("content_block_start", content_block={"type": "tool_use", "name": "mcp__pc__open_app"}), StreamEvent("content_block_start", content_block={"type": "tool_use", "name": "mcp__pc__screen"}),
                  StreamEvent("content_block_delta", delta={"partial_json": whole})]
        order, owner = [], Owner()
        owner.seen, owner.things = SimpleNamespace(relative=lambda place: place), lambda texts=False: [names.Thing("Compose", (1, 1))]
        self.do(*events, ("open_app", {"name": "Mail"}), ("screen", {"steps": ["tap Compose"]}), "(done)", result=lambda name, args: order.append(name) or "OK: done", owner=owner)
        self.assertEqual(order, ["open_app", "work_step"])

    def test_other_actions_and_mistakes(self):
        def broken(name, args):
            raise ValueError("oh")
        _, did, log, _ = self.do(("open_app", {"name": "Word"}), "Done")
        self.assertEqual(did, [("open_app", {"name": "Word"})])
        self.assertIn("ValueError", str(self.do(("set_volume", {"level": 3}), "Done", result=broken)[2]))
        self.assertIn("x and y are missing", str(self.do(("screen", {"steps": [{"do": "click"}]}), "Done")[2]))

    def test_not_for_him_and_stop(self):
        self.assertIsNone(self.do(("not_for_me", {}), "")[0])
        self.assertEqual(self.do(("screen", {"steps": [{"do": "look"}]}), "Done", stopped=lambda: True)[0], "Stopped")

    def test_telugu_corrections_and_what_was_said_before(self):
        reply, _, log, brain = self.do("ఏది?", said="అది ఓపెన్ చెయి", request="open that")
        self.assertIn("అది ఓపెన్ చెయి", str(log))
        self.assertTrue(brain.waiting)
        words = iter(["no, the second"])
        _, _, log, brain = self.do(("screen", {"steps": [{"do": "look"}]}), "Done", heard=lambda: next(words, ""), brain=brain)
        self.assertIn("ఏది?", str(log))
        self.assertIn("no, the second", str(log))

    def test_trouble(self):
        class Broken:
            @property
            def content(self):
                raise OSError("gone")
        Broken.__name__ = "AssistantMessage"
        for play, kind in ((Broken(), "other"), (AssistantMessage("Run claude auth login", "authentication_failed"), "key"), (RateLimitEvent(), "limit"), (AssistantMessage("x", "server_error"), "other")):
            brain = claudebrain.ClaudeBrain(make=lambda: None)
            with self.assertRaises(bigbrain.Trouble) as caught:
                self.do(play, brain=brain)
            self.assertEqual((caught.exception.kind, brain.ready), (kind, False))
        self.assertIn("stopped in the middle", self.do(("open_app", {"name": "Word"}), RateLimitEvent())[0])

    def test_asks_while_the_user_is_still_speaking(self):
        log, did = [], []
        brain = claudebrain.ClaudeBrain(make=lambda: None)
        brain._make = lambda: Program(brain, [("open_app", {"name": "Word"}), "Done"], log)
        shown = picture()

        def do(request):
            return brain.do(request, "", Owner(), lambda *a: did.append(a) or "OK: x", lambda: False, lambda given=None: log.append(("looked", given is shown)) or shown)
        brain.begin("open it", "", shown)
        time.sleep(0.3)
        self.assertEqual(did, [])  # Asked, but nothing is done yet.
        self.assertEqual(do("open it"), "Done")
        self.assertEqual((len(did), sum(isinstance(entry, dict) and "message" in entry for entry in log), log.count(("looked", True))), (1, 1, 1))  # Asked only once, with that picture.
        brain.begin("open", "", shown)  # The user went on: "open the other one".
        time.sleep(0.2)
        self.assertEqual(do("open the other one"), "Done")
        self.assertEqual(len(did), 2)
        self.assertIsNone(brain._begun)

    def later(self, *plays):
        """A job whose first call says that it is the last one. Returns what the user got, what was told later, and what was done."""
        log, did, told, owner = [], [], [], Owner()
        brain = claudebrain.ClaudeBrain(make=lambda: None)
        brain._make = lambda: Program(brain, plays, log)
        brain.tell_later = lambda *what: told.append(what)
        reply = brain.do("open it", "", owner, lambda name, args: did.append((name, owner.in_a_hurry)) or "OK: x", lambda: False, lambda given=None: given or picture())
        return reply, told, did, log, brain

    def wait(self, true, seconds=4):
        until = time.monotonic() + seconds
        while not true() and time.monotonic() < until:
            time.sleep(0.02)

    def test_the_user_is_free_at_once_and_the_result_is_checked_later(self):
        began = time.monotonic()
        reply, told, did, log, brain = self.later(("screen", {"steps": [{"do": "look"}], "last": True}), "(done) It is open")
        self.assertEqual(reply, "(done)")
        self.assertLess(time.monotonic() - began, 1.5)
        self.wait(lambda: brain._talk[-1][2] != "(done)")
        self.assertEqual((told, brain._talk[-1][2]), ([], "(done) It is open"))  # All is well, so nobody is told.
        self.assertIn("image", [part["type"] for entry in log if isinstance(entry, dict) and "content" in entry for part in entry["content"]])
        _, told, did, *_ = self.later(("open_app", {"name": "Word", "last": True}), "Word didn't open")
        self.assertEqual(did, [("open_app", True)])  # He doesn't wait for its window then.
        self.wait(lambda: told)
        self.assertEqual(told, [("say", "Word didn't open")])

    def test_goes_on_if_it_was_not_finished_after_all(self):
        _, told, did, _, _ = self.later(("open_app", {"name": "Word", "last": True}), ("open_app", {"name": "Excel"}), "(done)")
        self.wait(lambda: told)
        self.assertEqual([kind for kind, _ in told], ["go on"])
        self.assertEqual(len(did), 1)  # Not before the engine lets it.
        self.assertEqual(told[0][1](), "(done)")
        self.assertEqual(len(did), 2)

    def test_something_new_ends_the_check(self):
        _, told, _, log, brain = self.later(("open_app", {"name": "Word", "last": True}), "It didn't open")
        brain.leave()
        self.wait(lambda: log.count("closed") > 0)
        self.assertEqual(told, [])

    def test_a_question_or_a_failure_is_not_let_go(self):
        self.assertNotIn("last", next(schema for name, _, schema in claudebrain.ClaudeBrain._offered() if name == "system_info")["properties"])
        reply, *_ = self.do(("screen", {"steps": [{"do": "press", "keys": "enter"}], "last": True}), "I left it.", result="CANCELLED: no")
        self.assertEqual(reply, "I left it.")

    def test_tries_once_more_if_nothing_was_done_yet(self):
        tries, log = [], []
        brain = claudebrain.ClaudeBrain(make=lambda: None)

        def make():
            tries.append(1)
            return Program(brain, [AssistantMessage("x", "server_error")] if len(tries) == 1 else ["Done"], log)
        brain._make = make
        self.assertEqual(brain.do("x", "", Owner(), lambda *a: "OK: x", lambda: False, picture), "Done")

    def test_the_next_brain_helps_out(self):
        def one(name, answer, ready=True):
            def do(*_, **__):
                if isinstance(answer, Exception):
                    raise answer
                return answer
            return SimpleNamespace(name=name, ready=ready, do=do, waiting=False, forget=lambda: None)
        self.assertEqual(claudebrain.Several(one("Claude", bigbrain.Trouble("limit", "x")), one("Gemini", "Hi")).do(), "Hi")
        self.assertEqual(claudebrain.Several(one("Claude", "Hello"), one("Gemini", "Hi")).do(), "Hello")
        self.assertEqual(claudebrain.Several(one("Claude", "x", False), one("Gemini", "Hi")).name, "Gemini")
        with self.assertRaises(bigbrain.Trouble) as caught:
            claudebrain.Several(one("Claude", bigbrain.Trouble("limit", "first")), one("Gemini", bigbrain.Trouble("away", "second"))).do()
        self.assertEqual(str(caught.exception), "first")

    @unittest.skipUnless(claudebrain.installed(), "the program for Claude isn't installed")
    def test_claude_gets_only_our_tools(self):
        options = claudebrain.ClaudeBrain()._client().options
        self.assertEqual((options.tools, options.setting_sources, options.strict_mcp_config, options.allowed_tools, list(options.mcp_servers)), ([], [], True, ["mcp__pc__*"], ["pc"]))
        self.assertIn("no-session-persistence", options.extra_args)  # Pictures of the screen don't end up in files.
        names = {name for name, *_ in claudebrain.ClaudeBrain._offered()}
        self.assertFalse(names & {"click_seen", "work_step", "claude_access", "press_keys"})


class KeyTests(unittest.TestCase):
    def test_only_the_key_is_passed_on(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "made up", "ANTHROPIC_BASE_URL": "x", "CLAUDE_CODE_OAUTH_TOKEN": "x", "PLAIN": "1"}, clear=True):
            self.assertEqual(claudebrain._clean_env(), {"ANTHROPIC_API_KEY": "made up", "PLAIN": "1"})

    def test_without_a_key_there_is_no_claude(self):
        for value, found in ((None, False), ("  ", False), ("made up", True)):
            with mock.patch.dict(os.environ, {} if value is None else {"ANTHROPIC_API_KEY": value}, clear=True):
                self.assertEqual(claudebrain.has_key(), found)


if __name__ == "__main__":
    unittest.main()
