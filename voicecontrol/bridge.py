"""A door for the user's own Claude, closed until they open it: Claude can ask Jarvis to do something on this PC.

It listens only on this PC, and only to programs that know the secret word, which is new every time and lies in a file only this Windows
account can read. What comes in counts as the words of a stranger: harmless things are done, and for everything else Jarvis asks.
"""
from __future__ import annotations

import base64
import hmac
import json
import secrets
import socketserver
import threading

from .settings import APP_DIR

DOOR_FILE = APP_DIR / "claude door.json"
LONGEST = 90  # Seconds that Claude waits for an answer.


class Bridge:
    def __init__(self, engine):
        self._engine, self._server = engine, None

    @property
    def open(self) -> bool:
        return self._server is not None

    def start(self) -> None:
        if self._server:
            return
        word, engine = secrets.token_hex(32), self._engine

        class Visitor(socketserver.StreamRequestHandler):
            timeout = 10

            def handle(self):
                try:
                    asked = json.loads(self.rfile.readline(20_000))
                    if not hmac.compare_digest(str(asked.get("word", "")), word):
                        return
                    answer = answer_to(engine, str(asked.get("do", "")), str(asked.get("request", ""))[:2000])
                    self.wfile.write(json.dumps(answer).encode() + b"\n")
                except (OSError, ValueError, AttributeError):
                    pass

        class Server(socketserver.ThreadingTCPServer):
            daemon_threads, allow_reuse_address = True, False
        self._server = Server(("127.0.0.1", 0), Visitor)
        DOOR_FILE.write_text(json.dumps({"port": self._server.server_address[1], "word": word}), encoding="utf-8")
        threading.Thread(target=self._server.serve_forever, daemon=True, name="claude-door").start()

    def stop(self) -> None:
        if self._server:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        DOOR_FILE.unlink(missing_ok=True)


def answer_to(engine, what: str, request: str) -> dict:
    if what == "do" and request.strip():
        return engine.ask_from_outside(request.strip(), LONGEST)
    if what == "status":
        return {"text": f"Jarvis is {'busy' if engine.active else 'ready'}. {engine.jobs.spoken()}. {engine.history.last(5)}"}
    if what == "stop":
        engine.interrupt()
        return {"text": "Stopped."}
    if what == "look":
        picture = engine.look_from_outside()
        return {"picture": base64.b64encode(picture).decode()} if picture else {"text": "The user didn't allow it, or the screen can't be seen now."}
    return {"text": "Jarvis doesn't know that."}
