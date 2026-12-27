"""Lets Claude use Jarvis, as an MCP server. Claude starts it by itself; it only passes things on to the Jarvis that is running.

Say "let Claude use you" to Jarvis first. Then, for Claude Code:
    claude mcp add jarvis -- "<this folder>\\.venv\\Scripts\\python.exe" "<this folder>\\jarvis_mcp.py"
"""
import json
import socket
import sys
from pathlib import Path

DOOR_FILE = Path(__file__).resolve().parent / "claude door.json"
TOOLS = {
    "jarvis_do": ("do", "Ask Jarvis, the voice assistant on the user's Windows PC, to do something there, in plain English, such as 'open Chrome and set the volume to 30' or 'put Word on the left'. "
                  "One request at a time. Jarvis asks the user before anything risky, so this can take a while.", {"request": {"type": "string", "description": "What to do, in one sentence"}}),
    "jarvis_look": ("look", "See the user's screen as a picture. The user is asked every time.", {}),
    "jarvis_status": ("status", "Whether Jarvis is busy, which tasks wait, and what he did last.", {}),
    "jarvis_stop": ("stop", "Stop whatever Jarvis is doing right now.", {})}


def ask_jarvis(do: str, request: str = "") -> dict:
    try:
        door = json.loads(DOOR_FILE.read_text(encoding="utf-8"))
        with socket.create_connection(("127.0.0.1", door["port"]), timeout=5) as line:
            line.settimeout(120)
            line.sendall(json.dumps({"word": door["word"], "do": do, "request": request}).encode() + b"\n")
            with line.makefile("rb") as answer:
                said = answer.readline()
        return json.loads(said) if said else {"text": "Jarvis didn't answer."}
    except (OSError, ValueError, KeyError):
        return {"text": "Jarvis isn't running, or he doesn't let Claude in. The user can say: let Claude use you."}


def answer(message: dict) -> dict | None:
    """The answer to one message, or None if it needs none."""
    method, params = message.get("method", ""), message.get("params") or {}
    if "id" not in message:
        return None
    if method == "initialize":
        result = {"protocolVersion": params.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}}, "serverInfo": {"name": "jarvis", "version": "1.0"}}
    elif method == "tools/list":
        result = {"tools": [{"name": name, "description": about, "inputSchema": {"type": "object", "properties": fields, "required": list(fields)}} for name, (_, about, fields) in TOOLS.items()]}
    elif method == "tools/call" and params.get("name") in TOOLS:
        said = ask_jarvis(TOOLS[params["name"]][0], str((params.get("arguments") or {}).get("request", "")))
        result = {"content": [{"type": "image", "data": said["picture"], "mimeType": "image/jpeg"} if "picture" in said else {"type": "text", "text": said.get("text", "")}]}
    elif method == "ping":
        result = {}
    else:
        return {"jsonrpc": "2.0", "id": message["id"], "error": {"code": -32601, "message": f"Unknown: {method}"}}
    return {"jsonrpc": "2.0", "id": message["id"], "result": result}


if __name__ == "__main__":
    for line in sys.stdin.buffer:
        try:
            reply = answer(json.loads(line))
        except ValueError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "That isn't JSON"}}
        if reply:
            sys.stdout.buffer.write(json.dumps(reply).encode() + b"\n")
            sys.stdout.buffer.flush()
