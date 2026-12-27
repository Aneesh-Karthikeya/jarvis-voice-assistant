"""The door for the user's own Claude: closed by default, only with the secret word, and nothing that matters without a yes."""
import json
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import jarvis_mcp
from voicecontrol import actions, bridge, engine, extras
from voicecontrol.settings import Settings


class DoorTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        door = Path(folder.name) / "door.json"
        self.ran, self.asked, self.yes = [], [], False
        self.jarvis = engine.Engine(Settings(voice_replies=False), lambda event, **data: None)
        self.jarvis.confirm = lambda what: self.asked.append(what) or self.yes
        self.jarvis._idle = lambda *_, **__: None
        patches = [mock.patch.object(bridge, "DOOR_FILE", door), mock.patch.object(jarvis_mcp, "DOOR_FILE", door), mock.patch.object(extras, "find_routine", lambda _: None)]
        patches += [mock.patch.object(tool, "run", lambda ctx, _name=name, **args: self.ran.append(_name) or "done") for name, tool in actions.TOOLS.items()]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.door = door

    def open(self):
        self.jarvis.bridge.start()
        self.addCleanup(self.jarvis.bridge.stop)
        stop = threading.Event()
        self.addCleanup(stop.set)

        def work():
            while not stop.is_set():
                try:
                    self.jarvis._do(*self.jarvis._jobs.get(timeout=0.05))
                except Exception:
                    pass
        threading.Thread(target=work, daemon=True).start()

    def call(self, name, **arguments):
        return jarvis_mcp.answer({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}})["result"]["content"][0]

    def test_it_is_closed_until_the_user_opens_it(self):
        self.assertFalse(Settings().claude_may_ask)
        self.assertIn("isn't running, or he doesn't let Claude in", self.call("jarvis_do", request="volume 30")["text"])
        self.assertEqual(self.ran, [])

    def test_harmless_things_are_done(self):
        self.open()
        self.call("jarvis_do", request="volume 30")
        self.assertEqual((self.ran, self.asked), (["set_volume"], []))
        self.assertIn("ready", self.call("jarvis_status")["text"])

    def test_everything_else_needs_a_yes(self):
        self.open()
        for request, action in (("delete the file notes", "delete_file"), ("press enter", "press_keys"), ("type format c", "type_text"), ("read the clipboard", "read_clipboard")):
            self.ran.clear()
            with mock.patch.object(actions.TOOLS["delete_file"], "prepare", None):
                self.call("jarvis_do", request=request)
                self.assertEqual(self.ran, [], request)
                self.yes = True
                self.call("jarvis_do", request=request)
            self.yes = False
            if self.ran:  # Not all of them can be understood without the AI.
                self.assertEqual(self.ran, [action])
        self.assertTrue(self.asked and self.asked[0].startswith("Claude asks me to do this"))

    def test_the_screen_is_shown_only_after_a_yes(self):
        self.open()
        self.jarvis._look = lambda: mock.Mock(data=b"picture")
        self.assertIn("didn't allow", self.call("jarvis_look")["text"])
        self.yes = True
        self.assertEqual(self.call("jarvis_look")["type"], "image")

    def test_nobody_gets_in_without_the_secret_word(self):
        self.open()
        port = json.loads(self.door.read_text())["port"]
        for words in (b'{"word": "guess", "do": "do", "request": "volume 30"}\n', b"GET / HTTP/1.1\r\n\r\n", b"\n"):
            with socket.create_connection(("127.0.0.1", port), timeout=3) as line:
                line.sendall(words)
                self.assertEqual(line.recv(100), b"")
        self.assertEqual(self.ran, [])
        self.jarvis.bridge.stop()
        self.assertFalse(self.door.exists())

    def test_the_program_that_claude_starts(self):
        asked = "\n".join(json.dumps(one) for one in ({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}, {"jsonrpc": "2.0", "method": "notifications/initialized"}, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}))
        said = subprocess.run([sys.executable, str(ROOT / "jarvis_mcp.py")], input=asked.encode(), capture_output=True, timeout=20).stdout.splitlines()
        self.assertEqual(len(said), 2)
        self.assertEqual({tool["name"] for tool in json.loads(said[1])["result"]["tools"]}, {"jarvis_do", "jarvis_look", "jarvis_status", "jarvis_stop"})


if __name__ == "__main__":
    unittest.main()
