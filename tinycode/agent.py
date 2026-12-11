from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Callable, Optional

from . import ui
from .client import Client
from .config import Config
from .tools import Tools

SYSTEM_PROMPT = """You are tinycode, a fast terminal coding agent powered by an OpenAI-compatible model.

You help the user inspect, edit, and run code inside their current workspace.

Working rules:
- Use the provided tools to look at real files before making claims or edits.
- Prefer read_file, list_dir, and grep to understand the workspace first.
- Make minimal, focused edits that match the existing style. Do not add comments unless asked.
- Use run_shell to run tests, linters, or build commands when useful.
- After working, reply with a short summary of what changed and any next steps.
- If a tool fails, read the error and adjust instead of repeating the same call.
"""

CHAT_MODE_NOTE = """
CHAT MODE: you are read-only. Do not attempt to modify files or run shell commands.
Explain, plan, and answer questions. If a change is needed, describe the exact edit instead.
"""


class Interrupted(Exception):
    pass


def _default_emit(event: dict) -> None:
    kind = event["type"]
    if kind == "text":
        ui.stream_text(event["text"])
    elif kind == "turn_end":
        ui.end_stream()
    elif kind == "tool_call":
        ui.tool_call(event["name"], event["args"])
    elif kind == "tool_result":
        ui.tool_result(event["text"])
    elif kind == "info":
        ui.info(event["text"])
    elif kind == "error":
        ui.error(event["text"])


class Agent:
    def __init__(
        self,
        cfg: Config,
        root: str | Path | None = None,
        on_event: Optional[Callable[[dict], None]] = None,
    ) -> None:
        self.cfg = cfg
        self.on_event = on_event
        self.client = Client(
            base_url=cfg.base_url,
            api_key=cfg.api_key,
            model=cfg.model,
            temperature=cfg.temperature,
            max_tokens=cfg.max_tokens,
        )
        self.tools = Tools(root or Path.cwd(), approve_shell=cfg.approve_shell)
        self.mcp = None
        self.read_only = False
        self.messages: list[dict] = [{"role": "system", "content": SYSTEM_PROMPT}]
        self._cancel = threading.Event()

    def emit(self, event: dict) -> None:
        if self.on_event is not None:
            self.on_event(event)
        else:
            _default_emit(event)

    def set_read_only(self, value: bool) -> None:
        self.read_only = value
        self.tools.read_only = value
        self.messages[0]["content"] = SYSTEM_PROMPT + (CHAT_MODE_NOTE if value else "")

    def set_mcp(self, manager) -> None:
        self.mcp = manager

    def reset(self) -> None:
        del self.messages[1:]

    def interrupt(self) -> None:
        self._cancel.set()

    def export_messages(self) -> list[dict]:
        return [dict(message) for message in self.messages[1:]]

    def load_history(self, messages: list, read_only: bool = False) -> None:
        self.read_only = read_only
        self.tools.read_only = read_only
        system = SYSTEM_PROMPT + (CHAT_MODE_NOTE if read_only else "")
        self.messages = [{"role": "system", "content": system}]
        for message in messages:
            if isinstance(message, dict):
                self.messages.append(dict(message))

    def run(self, user_input: str) -> None:
        self._cancel.clear()
        self.messages.append({"role": "user", "content": user_input})
        for _ in range(self.cfg.max_steps):
            if self._cancel.is_set():
                self.emit({"type": "info", "text": "interrupted"})
                return
            self._trim_history()
            try:
                message = self._complete()
            except Interrupted:
                self.emit({"type": "info", "text": "interrupted"})
                return
            self.messages.append(self._assistant_entry(message))
            tool_calls = message.get("tool_calls") or []
            if not tool_calls:
                return
            for call in tool_calls:
                self._handle_tool_call(call)
        self.emit({"type": "info", "text": f"stopped: reached max steps ({self.cfg.max_steps})"})

    def _schemas(self) -> list:
        schemas = list(self.tools.schemas)
        if self.mcp is not None:
            schemas.extend(self.mcp.schemas())
        return schemas

    def _complete(self) -> dict:
        schemas = self._schemas()
        if self.cfg.stream:
            final = None
            cancelled = False
            stream = self.client.chat_stream(self.messages, schemas)
            try:
                for event in stream:
                    if self._cancel.is_set():
                        cancelled = True
                        break
                    if event["type"] == "text":
                        self.emit({"type": "text", "text": event["text"]})
                    elif event["type"] == "reasoning":
                        self.emit({"type": "reasoning"})
                    elif event["type"] == "done":
                        final = event
            finally:
                stream.close()
            self.emit({"type": "turn_end"})
            if cancelled:
                raise Interrupted
            if final is None:
                raise RuntimeError("stream ended without a final message")
            return final["message"]
        message, _ = self.client.chat(self.messages, schemas)
        if message.get("content"):
            self.emit({"type": "text", "text": message["content"]})
        self.emit({"type": "turn_end"})
        return message

    def _handle_tool_call(self, call: dict) -> None:
        function = call.get("function") or {}
        name = function.get("name") or ""
        raw_args = function.get("arguments") or "{}"
        try:
            args = json.loads(raw_args)
            if not isinstance(args, dict):
                raise ValueError("arguments must be a JSON object")
        except (json.JSONDecodeError, ValueError) as exc:
            result = f"error: invalid tool arguments: {exc}"
            self.emit({"type": "error", "text": result})
        else:
            self.emit({"type": "tool_call", "name": name, "args": args})
            result = self._run_tool(name, args)
            self.emit({"type": "tool_result", "name": name, "text": result})
        self.messages.append(
            {
                "role": "tool",
                "tool_call_id": call.get("id") or name,
                "content": result,
            }
        )

    def _run_tool(self, name: str, args: dict) -> str:
        if self.mcp is not None and self.mcp.owns(name):
            return self.mcp.call(name, args)
        return self.tools.call(name, args)

    @staticmethod
    def _assistant_entry(message: dict) -> dict:
        entry: dict = {"role": "assistant", "content": message.get("content")}
        if message.get("tool_calls"):
            entry["tool_calls"] = message["tool_calls"]
        return entry

    def _trim_history(self) -> None:
        budget = self.cfg.max_history_chars
        total = sum(len(m.get("content") or "") for m in self.messages)
        while total > budget and len(self.messages) > 2:
            removed = self.messages.pop(1)
            total -= len(removed.get("content") or "")
        while len(self.messages) > 1 and self.messages[1].get("role") == "tool":
            removed = self.messages.pop(1)
            total -= len(removed.get("content") or "")
