from __future__ import annotations

import asyncio
import json

from rich.text import Text
from textual.containers import VerticalScroll
from textual.widgets import Markdown, Static

SHELL = "#f2e600"
SEARCH = "#4a5bd4"
WRITE = "#7ee787"
ERROR = "#ff6b6b"
MUTED = "#8a8a95"
MCP = "#c586c0"


def _short(value: object, limit: int = 48) -> str:
    text = str(value).replace("\n", "\\n")
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _clip(value: str, limit: int = 180) -> str:
    return value if len(value) <= limit else value[: limit - 1] + "…"


def _tool_kind(name: str) -> tuple[str, str, str]:
    if name == "run_shell":
        return "shell", SHELL, "shell"
    if name == "grep":
        return "search", SEARCH, "search"
    if name == "edit_file":
        return "edit", WRITE, "edit"
    if name == "write_file":
        return "write", WRITE, "write"
    if name == "read_file":
        return "read", MUTED, "read"
    if name == "list_dir":
        return "list", MUTED, "list"
    if "__" in name:
        return f"mcp · {name.split('__', 1)[0]}", MCP, "mcp"
    return name or "tool", MUTED, "tool"


class ToolCard(Static):
    def __init__(self, name: str, args: dict) -> None:
        super().__init__("", classes="tool-card")
        self.tool_name = name
        self.args = args
        self.result: str | None = None
        kind, color, css_class = _tool_kind(name)
        self.add_class(css_class)
        self.border_title = Text(f" {kind} ", style=f"bold {color}")

    def _failed(self) -> bool:
        if self.result is None:
            return False
        return self.result.startswith("error:") or self.result.startswith("[exit ")

    def _summary(self) -> Text:
        args = self.args
        name = self.tool_name
        text = Text()
        if name == "run_shell":
            text.append("$ ", style=f"bold {SHELL}")
            text.append(str(args.get("command", "")), style="bold")
        elif name == "grep":
            text.append("pattern ", style="dim")
            text.append(str(args.get("pattern", "")), style=f"bold {SEARCH}")
            text.append("  in ", style="dim")
            text.append(str(args.get("path") or "."), style="bold")
            if args.get("include"):
                text.append(f"  ·  {args['include']}", style="dim")
        elif name in ("write_file", "edit_file", "read_file"):
            text.append(str(args.get("path", "")), style="bold")
            if name == "read_file":
                offset = args.get("offset")
                limit = args.get("limit")
                if offset or limit:
                    text.append(f"  lines {offset or 1}", style="dim")
                    if limit:
                        text.append(f"–{int(offset or 1) + int(limit) - 1}", style="dim")
        elif name == "list_dir":
            text.append(str(args.get("path") or "."), style="bold")
        else:
            text.append(name, style="bold")
            extra = json.dumps(args, separators=(",", ":"))
            text.append(f"  {_short(extra, 76)}", style="dim")
        return text

    @staticmethod
    def _add_line(body: Text, value: str, style: str = "") -> None:
        if len(body):
            body.append("\n")
        body.append(value, style=style)

    def _diff(self, body: Text) -> None:
        old = str(self.args.get("old_string", ""))
        new = str(self.args.get("new_string", ""))
        old_lines = old.splitlines() or [""]
        new_lines = new.splitlines() or [""]
        for line in old_lines[:8]:
            self._add_line(body, f"- {_clip(line)}", style=ERROR)
        if len(old_lines) > 8:
            self._add_line(body, f"  … {len(old_lines) - 8} more lines", style="dim")
        for line in new_lines[:10]:
            self._add_line(body, f"+ {_clip(line)}", style=WRITE)
        if len(new_lines) > 10:
            self._add_line(body, f"  … {len(new_lines) - 10} more lines", style="dim")

    def _addition(self, body: Text) -> None:
        content = str(self.args.get("content", ""))
        lines = content.splitlines() or [""]
        self._add_line(body, f"{len(lines)} lines · {len(content)} bytes", style="dim")
        for line in lines[:10]:
            self._add_line(body, f"+ {_clip(line)}", style=WRITE)
        if len(lines) > 10:
            self._add_line(body, f"  … {len(lines) - 10} more lines", style="dim")

    def _append_result(self, body: Text) -> None:
        assert self.result is not None
        result = self.result
        if self.tool_name == "run_shell":
            first, _, rest = result.partition("\n")
            style = WRITE if first == "[ok]" else ERROR
            self._add_line(body, first, style=f"bold {style}")
            lines = rest.splitlines()
            for line in lines[:14]:
                self._add_line(body, _clip(line), style="dim")
            if len(lines) > 14:
                self._add_line(body, f"… {len(lines) - 14} more lines", style="dim")
            return
        if self._failed():
            self._add_line(body, _clip(result.replace("\n", " "), 220), style=f"bold {ERROR}")
            return
        lines = result.splitlines() or [""]
        limit = 12 if self.tool_name in ("grep", "edit_file", "write_file") else 10
        success = self.tool_name in ("edit_file", "write_file")
        for line in lines[:limit]:
            self._add_line(body, _clip(line), style=WRITE if success else "dim")
        if len(lines) > limit:
            self._add_line(body, f"… {len(lines) - limit} more lines", style="dim")

    def _body(self) -> Text:
        body = Text()
        body.append_text(self._summary())
        if self.tool_name == "edit_file":
            body.append("\n")
            self._diff(body)
        elif self.tool_name == "write_file":
            body.append("\n")
            self._addition(body)
        if self.result is None:
            body.append("\n")
            body.append("running…", style="dim italic")
        else:
            body.append("\n")
            self._append_result(body)
        return body

    def on_mount(self) -> None:
        self.update(self._body())

    def finish(self, text: str) -> None:
        self.result = text
        if self._failed():
            self.add_class("failed")
            kind, _, _ = _tool_kind(self.tool_name)
            self.border_title = Text(f" {kind} ", style=f"bold {ERROR}")
        self.update(self._body())


class UserMessage(Static):
    def __init__(self, text: str) -> None:
        super().__init__(Text(text, style="bold"), classes="user-msg")


class AssistantMessage(Static):
    def __init__(self) -> None:
        super().__init__("", classes="assistant-msg")
        self.buffer = ""

    def append(self, text: str) -> None:
        self.buffer += text
        self.update(Text(self.buffer))


class ReasoningMessage(Markdown):
    def __init__(self, text: str = "") -> None:
        super().__init__(text, classes="reasoning-msg")
        self.buffer = text
        self._reasoning_task: asyncio.Task | None = None

    def append(self, text: str) -> None:
        if not text:
            return
        self.buffer += text
        if self._reasoning_task is None or self._reasoning_task.done():
            self._reasoning_task = asyncio.create_task(self._render_markdown())
            self._reasoning_task.add_done_callback(self._render_done)

    async def _render_markdown(self) -> None:
        while True:
            text = self.buffer
            await self.update(text)
            if text == self.buffer:
                break

    def _render_done(self, task: asyncio.Task) -> None:
        if task is self._reasoning_task:
            self._reasoning_task = None
        if not task.cancelled():
            task.exception()

    def cancel_render(self) -> None:
        if self._reasoning_task is not None:
            self._reasoning_task.cancel()
            self._reasoning_task = None

    def on_unmount(self) -> None:
        self.cancel_render()


class ChatLog(VerticalScroll):
    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self._current: AssistantMessage | None = None
        self._pending_tool: ToolCard | None = None
        self._reasoning: ReasoningMessage | None = None

    def reset(self) -> None:
        self._current = None
        self._pending_tool = None
        self._reasoning = None
        for child in list(self.children):
            if isinstance(child, ReasoningMessage):
                child.cancel_render()
            child.remove()

    def add_user(self, text: str) -> None:
        self.end_reasoning()
        self._current = None
        self.mount(UserMessage(text))
        self.scroll_end(animate=False)

    def add_notice(self, text: str) -> None:
        self.end_reasoning()
        self._current = None
        self.mount(Static(Text(text, style="dim"), classes="notice"))
        self.scroll_end(animate=False)

    def add_error(self, text: str) -> None:
        self.end_reasoning()
        self._current = None
        self.mount(Static(Text(f"! {text}", style="bold #ff6b6b"), classes="notice"))
        self.scroll_end(animate=False)

    def add_friday(self, text: str) -> None:
        self.end_reasoning()
        self._current = None
        self.mount(Static(Text(text, style="italic"), classes="friday"))
        self.scroll_end(animate=False)

    def stream_reasoning(self, text: str) -> None:
        if not text:
            return
        if self._reasoning is None:
            self._reasoning = ReasoningMessage(text)
            self.mount(self._reasoning)
        else:
            self._reasoning.append(text)
        self.scroll_end(animate=False)

    def end_reasoning(self) -> None:
        message = self._reasoning
        self._reasoning = None
        if message is None:
            return
        if not message.buffer.strip():
            message.cancel_render()
            message.remove()
            return
        self.scroll_end(animate=False)

    def begin_assistant(self) -> AssistantMessage:
        self.end_reasoning()
        message = AssistantMessage()
        self.mount(message)
        self._current = message
        self.scroll_end(animate=False)
        return message

    def stream_assistant(self, text: str) -> None:
        self.end_reasoning()
        if self._current is None:
            self.begin_assistant()
        assert self._current is not None
        self._current.append(text)
        self.scroll_end(animate=False)

    def end_assistant(self) -> None:
        self.end_reasoning()
        current = self._current
        if current is None:
            return
        self._current = None
        if not current.buffer.strip():
            current.display = False
            return
        final = Markdown(current.buffer, classes="assistant-msg")
        self.mount(final)
        current.remove()
        self.scroll_end(animate=False)

    def add_tool_call(self, name: str, args: dict) -> None:
        self.end_reasoning()
        if self._current is not None:
            self.end_assistant()
        if self._pending_tool is not None:
            self._pending_tool.finish("error: no result (interrupted)")
        card = ToolCard(name, args)
        self._pending_tool = card
        self.mount(card)
        self.scroll_end(animate=False)

    def add_tool_result(self, text: str) -> None:
        self.end_reasoning()
        if self._pending_tool is None:
            card = ToolCard("tool", {})
            self.mount(card)
        else:
            card = self._pending_tool
        self._pending_tool = None
        card.finish(text)
        self.scroll_end(animate=False)

    def add_assistant(self, text: str) -> None:
        self.end_reasoning()
        self._current = None
        if not text.strip():
            return
        self.mount(Markdown(text, classes="assistant-msg"))
        self.scroll_end(animate=False)

    @staticmethod
    def _tool_args(call: dict) -> tuple[str, dict]:
        function = call.get("function") or {}
        name = function.get("name") or "tool"
        raw = function.get("arguments") or "{}"
        try:
            args = json.loads(raw) if isinstance(raw, str) else raw
        except json.JSONDecodeError:
            args = {"arguments": raw}
        if not isinstance(args, dict):
            args = {"arguments": args}
        return name, args

    def load_messages(self, messages: list) -> None:
        index = 0
        while index < len(messages):
            message = messages[index]
            index += 1
            if not isinstance(message, dict):
                continue
            role = message.get("role")
            content = message.get("content")
            if role == "user":
                if isinstance(content, str) and content.strip():
                    self.add_user(content)
            elif role == "assistant":
                if isinstance(content, str) and content.strip():
                    self.add_assistant(content)
                calls = message.get("tool_calls") or []
                if not calls:
                    continue
                results: dict[str, str] = {}
                while index < len(messages):
                    nxt = messages[index]
                    if not isinstance(nxt, dict) or nxt.get("role") != "tool":
                        break
                    result = nxt.get("content")
                    if isinstance(result, str):
                        results[str(nxt.get("tool_call_id") or "")] = result
                    index += 1
                for call in calls:
                    name, args = self._tool_args(call)
                    self.add_tool_call(name, args)
                    key = str(call.get("id") or "")
                    if key in results:
                        result = results.pop(key)
                    elif results:
                        result = results.pop(next(iter(results)))
                    else:
                        result = None
                    if isinstance(result, str):
                        self.add_tool_result(result)
            elif role == "tool":
                if isinstance(content, str):
                    self.add_tool_result(content)
        if self._pending_tool is not None:
            self._pending_tool.finish("error: no result (interrupted)")
            self._pending_tool = None
