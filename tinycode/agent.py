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

SUMMARY_MARKER = "Summary of earlier conversation:\n"
COMPACT_PROMPT = """You compress conversation history for a coding agent.

Write a concise, information-dense summary of the earlier transcript so the agent can
continue the work. Preserve the user's goals and constraints, important decisions,
files and code changed, commands and key results, errors, open questions, and next steps.
Do not invent facts and do not include filler. Return only the summary."""
COMPACT_INPUT_CHARS = 48_000
COMPACT_MESSAGE_CHARS = 4_000
MAX_SUMMARY_CHARS = 8_000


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
        self.tools = Tools(
            root or Path.cwd(),
            approve_shell=cfg.approve_shell,
            allow_outside_root=cfg.allow_outside_root,
            confirm_outside_root=cfg.confirm_outside_root,
        )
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

    def set_outside_confirmer(self, confirm: Callable[[str, Path], bool] | None) -> None:
        self.tools.outside_confirm = confirm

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
                        self.emit({"type": "reasoning", "text": event["text"]})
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
        if message.get("reasoning_content"):
            self.emit({"type": "reasoning", "text": message["reasoning_content"]})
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

    @staticmethod
    def _message_chars(message: dict) -> int:
        total = len(str(message.get("content") or ""))
        for call in message.get("tool_calls") or []:
            function = call.get("function") or {}
            total += len(str(function.get("name") or ""))
            total += len(str(function.get("arguments") or ""))
        return total

    def _history_chars(self) -> int:
        return sum(self._message_chars(message) for message in self.messages)

    def _summary_index(self) -> int | None:
        if len(self.messages) < 2:
            return None
        message = self.messages[1]
        if message.get("role") == "system" and str(message.get("content") or "").startswith(
            SUMMARY_MARKER
        ):
            return 1
        return None

    def _last_user_index(self, start: int = 1) -> int | None:
        for index in range(len(self.messages) - 1, start - 1, -1):
            if self.messages[index].get("role") == "user":
                return index
        return None

    @staticmethod
    def _clip_text(value: str, limit: int) -> str:
        return value if len(value) <= limit else value[:limit].rstrip() + "\n… (truncated)"

    @classmethod
    def _compact_transcript(cls, messages: list) -> str:
        parts: list[str] = []
        labels = {
            "system": "summary",
            "user": "user",
            "assistant": "assistant",
            "tool": "tool result",
        }
        for message in messages:
            role = str(message.get("role") or "message")
            content = str(message.get("content") or "")
            if content:
                parts.append(
                    f"{labels.get(role, role)}: "
                    f"{cls._clip_text(content, COMPACT_MESSAGE_CHARS)}"
                )
            for call in message.get("tool_calls") or []:
                function = call.get("function") or {}
                name = str(function.get("name") or "tool")
                arguments = str(function.get("arguments") or "")
                parts.append(f"assistant tool call: {name}({cls._clip_text(arguments, 1000)})")
        transcript = "\n\n".join(parts)
        if len(transcript) > COMPACT_INPUT_CHARS:
            head = COMPACT_INPUT_CHARS // 3
            tail = COMPACT_INPUT_CHARS - head
            transcript = (
                transcript[:head]
                + "\n\n[... middle of transcript omitted ...]\n\n"
                + transcript[-tail:]
            )
        return transcript

    def compact_history(self, force: bool = False) -> bool:
        if not force and not self.cfg.compact_history:
            return False
        summary_index = self._summary_index()
        last_user = self._last_user_index()
        if last_user is None or last_user < 2:
            return False
        prefix = self.messages[1:last_user]
        if not any(message.get("role") != "system" for message in prefix):
            return False
        if self._cancel.is_set():
            return False
        transcript = self._compact_transcript(prefix)
        if not transcript.strip():
            return False
        try:
            message, _ = self.client.chat(
                [
                    {"role": "system", "content": COMPACT_PROMPT},
                    {"role": "user", "content": f"Summarize this earlier conversation:\n\n{transcript}"},
                ],
                [],
            )
        except Exception as exc:
            self.emit({"type": "info", "text": f"history compaction failed: {exc}"})
            return False
        summary = str(message.get("content") or "").strip()
        if not summary:
            self.emit({"type": "info", "text": "history compaction returned an empty summary"})
            return False
        if len(summary) > MAX_SUMMARY_CHARS:
            summary = summary[:MAX_SUMMARY_CHARS].rstrip() + "\n…"
        tail = self.messages[last_user:]
        removed = last_user - 1
        self.messages = [
            self.messages[0],
            {"role": "system", "content": SUMMARY_MARKER + summary},
            *tail,
        ]
        self.emit(
            {
                "type": "info",
                "text": f"compacted {removed} earlier messages into a summary",
            }
        )
        return True

    def _drop_old_messages(self, budget: int) -> None:
        total = self._history_chars()
        if total <= budget:
            return
        start = 2 if self._summary_index() is not None else 1
        last_user = self._last_user_index(start)
        keep_from = last_user if last_user is not None else len(self.messages)
        while total > budget and len(self.messages) > start + 1 and start < keep_from:
            removed = self.messages.pop(start)
            total -= self._message_chars(removed)
            keep_from -= 1
        while (
            start < len(self.messages)
            and self.messages[start].get("role") == "tool"
        ):
            removed = self.messages.pop(start)
            total -= self._message_chars(removed)

    def _trim_history(self) -> None:
        budget = self.cfg.max_history_chars
        if self._history_chars() <= budget:
            return
        if self.cfg.compact_history:
            self.compact_history(force=True)
        self._drop_old_messages(budget)
