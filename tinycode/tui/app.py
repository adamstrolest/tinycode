from __future__ import annotations

import os
import time
from concurrent.futures import Future
from pathlib import Path
from urllib.parse import urlparse

from rich.markup import escape
from rich.text import Text
from textual import events, on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.css.query import NoMatches
from textual.screen import Screen
from textual.widgets import Input, Static

from ..agent import Agent
from ..config import Config
from ..easter_eggs import friday_meme, is_friday
from ..gitinfo import GitInfo, read_git
from ..mcp.client import MCPManager
from ..mcp.defaults import bundled_ddg_argv, default_mcp_servers
from ..sessions import Session, SessionStore, new_session, title_from_text
from ..update import UpdateStatus, check_for_update, format_update
from . import themes
from .logo import render_logo
from .screens import (
    ApiKeyScreen,
    CustomProviderScreen,
    ModelPicker,
    OutsidePermission,
    ProviderPicker,
    SessionPicker,
)
from .tips import quick_tip, random_joke, random_tip, start_page_lines
from .widgets import ChatLog

HELP = (
    "commands: /mode  /chat  /theme [name|ai <prompt>]  /reasoning  /provider  /key  /models  /model  /git  /outside  /compact  /update\n"
    "          /sessions  /new  /rename  /clear  /settings  /tip  /joke  /help  /exit\n"
    "keys: ctrl+o mode · ctrl+t theme · ctrl+b git · ctrl+l new · esc esc stop · ctrl+q quit\n"
    "mouse: drag to select text (copied automatically) · ctrl+c also copies"
)

SPINNER = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
IDLE_HINT = "enter send  ·  double esc stops  ·  ctrl+o mode"
INTERRUPT_WINDOW = 0.9


def _patch_textual_selection() -> None:
    original = Screen.get_widget_and_offset_at
    if getattr(original, "_tinycode_safe", False):
        return

    def get_widget_and_offset_at(self, x, y):
        widget, offset = original(self, x, y)
        if widget is not None and not widget.is_attached:
            return None, None
        return widget, offset

    get_widget_and_offset_at._tinycode_safe = True
    Screen.get_widget_and_offset_at = get_widget_and_offset_at


_patch_textual_selection()


class TinyCodeApp(App):
    CSS = """
    Screen {
        background: $background;
        color: $foreground;
    }
    #logo {
        width: 1fr;
        text-align: center;
        padding: 1 0 0 0;
    }
    #tip {
        width: 1fr;
        text-align: center;
        padding: 0 0 1 0;
        color: $text-muted;
    }
    #body {
        height: 1fr;
    }
    #chat {
        width: 1fr;
        padding: 0 2 12 2;
        scrollbar-size-vertical: 1;
    }
    #sidebar {
        width: 38;
        display: none;
        background: $panel;
        padding: 1 2;
        border-left: solid $surface;
    }
    #sidebar.visible {
        display: block;
    }
    #composer-wrap {
        overlay: screen;
        width: 100%;
        height: 10;
        offset: 0 -100%;
        align-horizontal: center;
    }
    #composer {
        width: 84%;
        max-width: 120;
        height: 9;
        margin-bottom: 1;
        padding: 1 2;
        background: $surface 94%;
        border: round $secondary 45%;
    }
    #composer:focus-within {
        border: round $accent 80%;
    }
    #composer-head {
        height: 1;
    }
    #composer-title {
        width: auto;
        text-style: bold;
        color: $foreground;
    }
    #composer-hint {
        width: 1fr;
        text-align: right;
        color: $text-muted;
    }
    #composer-hint.busy {
        color: $accent;
        text-style: bold;
    }
    #input {
        border: none;
        background: $surface 0%;
        padding: 0;
        height: 3;
        margin: 0;
    }
    #input:focus {
        border: none;
        background: $surface 0%;
    }
    #mode {
        text-style: bold;
        color: $accent;
        dock: bottom;
        height: 1;
    }
    #status {
        height: 1;
        dock: bottom;
        background: $background;
        color: $text-muted;
        border-top: solid $surface;
        padding: 0 2;
    }
    .user-msg {
        margin: 1 0 0 0;
        padding: 0 1;
        border-left: thick $secondary;
    }
    .assistant-msg {
        margin: 1 0 0 0;
    }
    .reasoning-msg {
        margin: 1 0 0 0;
        padding: 0 1;
        border-left: thick $primary;
        color: $text-muted;
        opacity: 85%;
    }
    .tool-card {
        margin: 1 0 0 0;
        width: 1fr;
        padding: 0 1;
        border: round $secondary;
    }
    .tool-card.shell {
        border: round #f2e600;
        border-title-color: #f2e600;
    }
    .tool-card.search {
        border: round #4a5bd4;
        border-title-color: #4a5bd4;
    }
    .tool-card.edit, .tool-card.write {
        border: round #7ee787;
        border-title-color: #7ee787;
    }
    .tool-card.read, .tool-card.list {
        border: round #8a8a95;
        border-title-color: #8a8a95;
    }
    .tool-card.mcp {
        border: round #c586c0;
        border-title-color: #c586c0;
    }
    .tool-card.failed {
        border: round #ff6b6b;
        border-title-color: #ff6b6b;
    }
    .notice {
        margin: 1 0 0 0;
    }
    .friday {
        margin: 0;
        color: $text-muted;
        text-style: italic;
    }
    """

    BINDINGS = [
        Binding("ctrl+o", "toggle_mode", "edit/chat", priority=True),
        Binding("ctrl+t", "cycle_theme", "theme", priority=True),
        Binding("ctrl+b", "toggle_sidebar", "git", priority=True),
        Binding("ctrl+l", "clear_chat", "new", priority=True),
        Binding("ctrl+q", "quit", "quit", priority=True),
        Binding("escape", "interrupt", "interrupt"),
    ]

    def __init__(
        self,
        cfg: Config,
        root: str | Path | None = None,
        start_mcp: bool = True,
        session_id: str | None = None,
        resume_latest: bool = False,
    ) -> None:
        super().__init__()
        self.cfg = cfg
        self.root = Path(root).resolve() if root else Path.cwd().resolve()
        self._start_mcp = start_mcp
        self.agent = Agent(cfg, root=self.root, on_event=self._on_agent_event)
        self.agent.set_outside_confirmer(self._confirm_outside)
        self.mcp: MCPManager | None = None
        self.read_only = False
        self._busy = False
        self._git: GitInfo = GitInfo(is_repo=False, root=str(self.root))
        self._text_buf: list[str] = []
        self._last_text_flush = 0.0
        self._reasoning_buf: list[str] = []
        self._last_reasoning_flush = 0.0
        self._reasoning = False
        self._frame = 0
        self._activity_timer = None
        self._escape_armed = False
        self._interrupting = False
        self.store = SessionStore()
        self.session: Session | None = None
        self._resume_id = session_id
        self._resume_latest = resume_latest
        self._session_dirty = False
        self._start_tips = start_page_lines()
        self._quick_tip = quick_tip()
        self._logo_compact: bool | None = None
        self._update_info: UpdateStatus | None = None
        self._pending_update_notice: tuple[str, bool] | None = None

    def compose(self) -> ComposeResult:
        yield Static(render_logo(), id="logo")
        yield Static(Text(self._start_tips, style="dim"), id="tip")
        with Horizontal(id="body"):
            yield ChatLog(id="chat")
            yield Static("", id="sidebar")
        with Vertical(id="composer-wrap"):
            with Vertical(id="composer"):
                with Horizontal(id="composer-head"):
                    yield Static("prompt", id="composer-title")
                    yield Static("enter send  ·  ctrl+o mode", id="composer-hint")
                yield Input(placeholder="Ask, or describe an edit…", id="input")
                yield Static("edit mode", id="mode")
        yield Static("", id="status")

    def on_text_selected(self, event: events.TextSelected) -> None:
        selected = self.screen.get_selected_text()
        if not selected or not selected.strip():
            return
        self.copy_to_clipboard(selected)
        count = len(selected)
        self.notify(f"copied {count} character{'s' if count != 1 else ''}", timeout=1.5)

    def on_mount(self) -> None:
        themes.register(self, self.cfg.custom_themes)
        default_theme = self.cfg.theme or "lightcode"
        try:
            self.theme = default_theme
        except Exception:
            self.theme = "lightcode"
        if not getattr(self.cfg, "_config_existed", True):
            self._save_config()
        self._update_mode_label()
        self._refresh_git()
        self._update_status()
        self.query_one(Input).focus()
        if self._start_mcp:
            self._launch_mcps()
        self._init_session()
        chat = self.query_one(ChatLog)
        if is_friday():
            chat.add_friday(friday_meme())
        self._sync_chrome()
        if self.cfg.check_updates:
            self._check_updates_worker(auto=True)

    def on_resize(self, event) -> None:
        self._sync_chrome(event.size)

    def on_click(self, event) -> None:
        composer = self.query_one("#composer", Vertical)
        if composer.region.contains(event.screen_x, event.screen_y):
            self.query_one(Input).focus()

    def _sync_chrome(self, size=None) -> None:
        width = self.size.width if size is None else size.width
        height = self.size.height if size is None else size.height
        compact = height < 28
        try:
            logo = self.query_one("#logo", Static)
            tip = self.query_one("#tip", Static)
        except NoMatches:
            return
        start = not self._busy and len(self.agent.messages) <= 1
        logo.display = not compact and start
        tip.display = not compact
        if not compact:
            tip.update(Text(self._start_tips if start else self._quick_tip, style="dim"))
        logo_compact = width < 72
        if logo_compact != self._logo_compact:
            self._logo_compact = logo_compact
            logo.update(render_logo(width=width))

    def _init_session(self) -> None:
        chat = self.query_one(ChatLog)
        session = None
        if self._resume_id:
            session = self.store.resolve(self._resume_id, root=self.root)
            if session is None:
                chat.add_notice(f"session not found: {self._resume_id}")
        elif self._resume_latest:
            sessions = self.store.list(root=self.root)
            session = sessions[0] if sessions else None
            if session is None:
                chat.add_notice("no saved sessions for this workspace")
        if session is None:
            self._new_session(notify=False)
        else:
            self._activate_session(session)

    def _refresh_tips(self) -> None:
        self._start_tips = start_page_lines()
        self._quick_tip = quick_tip()

    def _new_session(self, notify: bool = True) -> None:
        if self.session is not None:
            self._save_session()
        self._refresh_tips()
        self.session = new_session(
            self.root,
            provider=self.cfg.active_provider,
            model=self.cfg.model,
        )
        self.session.read_only = self.read_only
        self._session_dirty = False
        self.agent.load_history([], read_only=self.read_only)
        chat = self.query_one(ChatLog)
        chat.reset()
        if notify:
            chat.add_notice(f"new session {self.session.id}")
        self._update_status()
        sidebar = self.query_one("#sidebar", Static)
        if sidebar.has_class("visible"):
            self._render_sidebar()
        self._sync_chrome()

    def _activate_session(self, session: Session) -> None:
        if self.session is not None and self.session.id != session.id:
            self._save_session()
        self.session = session
        self._session_dirty = False
        preset = self.cfg.find_provider(session.provider) if session.provider else None
        if preset is not None:
            self.cfg.apply_provider(preset)
        if session.model:
            self.cfg.model = session.model
        self._sync_client()
        self.agent.load_history(session.messages, read_only=session.read_only)
        self.read_only = session.read_only
        self._update_mode_label()
        chat = self.query_one(ChatLog)
        chat.reset()
        chat.load_messages(session.messages)
        chat.add_notice(
            f"resumed “{session.display_title()}”  ·  "
            f"{len(session.messages)} messages  ·  {session.id}"
        )
        self._update_status()
        sidebar = self.query_one("#sidebar", Static)
        if sidebar.has_class("visible"):
            self._render_sidebar()
        self._sync_chrome()

    def _save_session(self) -> None:
        if self.session is None or not self._session_dirty:
            return
        messages = self.agent.export_messages()
        if not messages:
            return
        self.session.messages = messages
        self.session.provider = self.cfg.active_provider or ""
        self.session.model = self.cfg.model
        self.session.read_only = self.read_only
        try:
            self.store.save(self.session)
        except (OSError, ValueError) as exc:
            try:
                self.query_one(ChatLog).add_error(f"session save failed: {exc}")
            except NoMatches:
                pass
            return
        self._session_dirty = False
        sidebar = self.query_one("#sidebar", Static)
        if sidebar.has_class("visible"):
            self._render_sidebar()

    def _sync_session_identity(self) -> None:
        if self.session is None:
            return
        self.session.provider = self.cfg.active_provider or ""
        self.session.model = self.cfg.model
        self._session_dirty = True
        if not self._busy:
            self._save_session()

    def action_show_sessions(self) -> None:
        if self._busy:
            self.query_one(ChatLog).add_notice("wait for the current task to finish")
            return
        self._save_session()
        sessions = self.store.list(root=self.root)
        if not sessions:
            self.query_one(ChatLog).add_notice("no saved sessions for this workspace")
            return
        self.push_screen(
            SessionPicker(sessions, self.session.id if self.session else ""),
            self._on_session_chosen,
        )

    def _on_session_chosen(self, session: Session | None) -> None:
        if session is None:
            return
        if self.session is not None and session.id == self.session.id:
            self.query_one(ChatLog).add_notice("already in this session")
            return
        self._activate_session(session)

    @work(thread=True, exclusive=True, group="mcp")
    def _launch_mcps(self) -> None:
        manager = MCPManager()
        defaults = default_mcp_servers()
        for server in defaults:
            argv = server["argv"]
            manager.add(server["name"], argv[0], argv[1:], server.get("env"))
        for server in self.cfg.mcp_servers or []:
            if not isinstance(server, dict) or not server.get("command"):
                continue
            manager.add(
                server.get("name", "mcp"),
                server["command"],
                server.get("args"),
                server.get("env"),
            )
        manager.start_all()
        if defaults and not manager.tools:
            manager.stop_all()
            fallback = MCPManager()
            argv = bundled_ddg_argv()
            fallback.add("ddg-search", argv[0], argv[1:])
            fallback.start_all()
            if fallback.tools:
                manager = fallback
            else:
                manager.errors.extend(fallback.errors)
        self.call_from_thread(self._mcp_ready, manager)

    def _mcp_ready(self, manager: MCPManager) -> None:
        self.mcp = manager
        self.agent.set_mcp(manager)
        chat = self.query_one(ChatLog)
        if manager.tools:
            servers = sorted({name.split("__")[0] for name in (t["function"]["name"] for t in manager.tools)})
            chat.add_notice(f"mcp ready: {', '.join(servers)} ({len(manager.tools)} tools)")
        for error in manager.errors:
            chat.add_notice(f"mcp error: {error}")
        self._update_status()

    def _on_agent_event(self, event: dict) -> None:
        kind = event.get("type")
        if kind == "text":
            self._text_buf.append(event["text"])
            now = time.monotonic()
            if now - self._last_text_flush >= 0.05:
                self._flush_text(now)
            return
        if kind == "reasoning":
            self._reasoning_buf.append(event.get("text", ""))
            now = time.monotonic()
            if now - self._last_reasoning_flush >= 0.05:
                self._flush_reasoning(now)
            return
        self._flush_reasoning(time.monotonic())
        self._flush_text(time.monotonic())
        self.call_from_thread(self._apply_event, event)

    def _flush_reasoning(self, now: float) -> None:
        if not self._reasoning_buf:
            return
        text = "".join(self._reasoning_buf)
        self._reasoning_buf.clear()
        self._last_reasoning_flush = now
        if text:
            self.call_from_thread(self._apply_event, {"type": "reasoning", "text": text})

    def _flush_text(self, now: float) -> None:
        if not self._text_buf:
            return
        text = "".join(self._text_buf)
        self._text_buf.clear()
        self._last_text_flush = now
        self.call_from_thread(self._apply_event, {"type": "text", "text": text})

    def _apply_event(self, event: dict) -> None:
        chat = self.query_one(ChatLog)
        kind = event.get("type")
        if kind == "reasoning":
            if self._busy and not self._reasoning:
                self._reasoning = True
                self._refresh_hint()
                self._update_status()
            if self.cfg.show_reasoning:
                chat.stream_reasoning(event.get("text", ""))
            return
        self._clear_reasoning()
        chat.end_reasoning()
        if kind == "text":
            chat.stream_assistant(event["text"])
        elif kind == "turn_end":
            chat.end_assistant()
        elif kind == "tool_call":
            chat.add_tool_call(event["name"], event["args"])
        elif kind == "tool_result":
            chat.add_tool_result(event["text"])
            self._refresh_git()
            self._update_status()
        elif kind == "info":
            chat.add_notice(event["text"])
        elif kind == "error":
            chat.add_error(event["text"])

    @on(Input.Submitted)
    def _on_submit(self, event: Input.Submitted) -> None:
        text = event.value.strip()
        if not text:
            return
        if text.startswith("/"):
            event.input.value = ""
            self._handle_command(text)
            return
        if self._busy:
            self.query_one(ChatLog).add_notice(
                "still working — message kept, press enter again when done"
            )
            return
        event.input.value = ""
        if self.session is not None and not self.session.title:
            self.session.title = title_from_text(text)
        self._session_dirty = True
        self.query_one(ChatLog).add_user(text)
        self._set_busy(True)
        self._run_agent(text)

    @work(thread=True, exclusive=True, group="agent")
    def _run_agent(self, text: str) -> None:
        self._text_buf.clear()
        self._reasoning_buf.clear()
        self._last_reasoning_flush = 0.0
        try:
            self.agent.run(text)
        except Exception as exc:
            self._flush_reasoning(time.monotonic())
            self._flush_text(time.monotonic())
            self.call_from_thread(self._agent_failed, str(exc))
        finally:
            self._flush_reasoning(time.monotonic())
            self._flush_text(time.monotonic())
            self.call_from_thread(self._set_busy, False)

    def _agent_failed(self, message: str) -> None:
        hint = ""
        if "401" in message or "403" in message:
            hint = " — run /key to update the key"
        chat = self.query_one(ChatLog)
        chat.end_assistant()
        chat.add_error(message + hint)

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        if busy:
            self._escape_armed = False
            self._interrupting = False
            self._start_activity()
        else:
            self._escape_armed = False
            self._interrupting = False
            self._stop_activity()
            self._save_session()
            if len(self.screen_stack) == 1:
                self.query_one(Input).focus()
            self._flush_update_notice()
        self._sync_chrome()
        self._update_status()

    def _refresh_hint(self) -> None:
        try:
            hint = self.query_one("#composer-hint", Static)
        except NoMatches:
            return
        if not self._busy:
            hint.update(IDLE_HINT)
            hint.remove_class("busy")
            return
        frame = SPINNER[self._frame % len(SPINNER)]
        if self._interrupting:
            hint.update("stopping…")
        elif self._escape_armed:
            hint.update(f"{frame} esc again to stop")
        else:
            label = "thinking" if self._reasoning else "working"
            hint.update(f"{frame} {label}…")
        hint.add_class("busy")

    def action_interrupt(self) -> None:
        if not self._busy or self._interrupting:
            return
        if not self._escape_armed:
            self._escape_armed = True
            self.set_timer(INTERRUPT_WINDOW, self._disarm_interrupt)
            self._refresh_hint()
            return
        self._escape_armed = False
        self._interrupting = True
        self.agent.interrupt()
        self._refresh_hint()
        self._update_status()

    def _disarm_interrupt(self) -> None:
        if self._interrupting:
            return
        self._escape_armed = False
        if self._busy:
            self._refresh_hint()
            self._update_status()

    def _tick_activity(self) -> None:
        self._frame += 1
        self._refresh_hint()

    def _start_activity(self) -> None:
        self._reasoning = False
        self._frame = 0
        if self._activity_timer is None:
            self._activity_timer = self.set_interval(0.12, self._tick_activity)
        self._refresh_hint()

    def _stop_activity(self) -> None:
        if self._activity_timer is not None:
            self._activity_timer.stop()
            self._activity_timer = None
        self._reasoning = False
        self._refresh_hint()

    def _clear_reasoning(self) -> None:
        if self._reasoning:
            self._reasoning = False
            self._refresh_hint()
            self._update_status()

    def _handle_command(self, text: str) -> None:
        parts = text.split(maxsplit=1)
        command = parts[0].lower()
        argument = parts[1].strip() if len(parts) > 1 else ""
        chat = self.query_one(ChatLog)
        if self._busy and command in ("/provider", "/connect", "/key", "/models"):
            chat.add_notice("wait for the current task to finish")
            return
        if self._busy and command == "/model" and argument:
            chat.add_notice("wait for the current task to finish")
            return
        if command in ("/exit", "/quit"):
            self.exit()
        elif command == "/mode":
            self.action_toggle_mode()
        elif command == "/chat":
            self._set_mode(True)
        elif command == "/edit":
            self._set_mode(False)
        elif command == "/theme":
            lowered = argument.lower()
            if lowered == "ai" or lowered.startswith("ai "):
                description = argument[2:].strip()
                if not description:
                    chat.add_notice("usage: /theme ai <description>")
                elif self._busy:
                    chat.add_notice("wait for the current task to finish")
                else:
                    self._generate_theme(description)
            elif argument:
                self._apply_theme(argument)
            else:
                self.action_cycle_theme()
        elif command == "/reasoning":
            self.cfg.show_reasoning = not self.cfg.show_reasoning
            self._save_config()
            self.query_one(ChatLog).add_notice(
                f"reasoning: {'shown' if self.cfg.show_reasoning else 'hidden'}"
            )
        elif command == "/git":
            self.action_toggle_sidebar()
        elif command == "/outside":
            self._handle_outside(argument)
        elif command == "/compact":
            self.action_compact()
        elif command == "/update":
            chat.add_notice("checking for updates…")
            self._check_updates_worker(auto=False)
        elif command in ("/clear", "/new", "/reset"):
            self.action_clear_chat()
        elif command == "/sessions":
            self.action_show_sessions()
        elif command == "/resume":
            if self._busy:
                chat.add_notice("wait for the current task to finish")
            elif argument:
                session = self.store.resolve(argument, root=self.root)
                if session is None:
                    chat.add_notice(f"session not found: {argument}")
                else:
                    self._activate_session(session)
            else:
                self.action_show_sessions()
        elif command == "/session":
            if self.session is None:
                chat.add_notice("no active session")
            else:
                chat.add_notice(
                    f"{self.session.id}  ·  {self.session.display_title()}  ·  "
                    f"{len(self.agent.messages) - 1} messages"
                )
        elif command == "/rename":
            if not argument:
                chat.add_notice("usage: /rename <title>")
            elif self.session is None:
                chat.add_notice("no active session")
            else:
                self.session.title = title_from_text(argument)
                self._session_dirty = True
                self._save_session()
                chat.add_notice(f"renamed: {self.session.display_title()}")
        elif command == "/tip":
            chat.add_notice(f"tip: {random_tip()}")
        elif command == "/joke":
            chat.add_notice(f"joke: {random_joke()}")
        elif command in ("/help", "/?"):
            chat.add_notice(HELP)
        elif command in ("/provider", "/connect"):
            if argument:
                provider = self.cfg.find_provider(argument)
                if provider is None:
                    chat.add_notice(f"unknown provider: {argument} (try /provider)")
                else:
                    self._connect_provider(provider)
            else:
                self.action_show_providers()
        elif command == "/key":
            self.action_set_key()
        elif command == "/models":
            self.action_show_models()
        elif command == "/model":
            if argument:
                self._set_model(argument)
            else:
                chat.add_notice(f"model: {self.cfg.model}")
        elif command in ("/settings", "/save"):
            self._save_config(notify=True)
        else:
            chat.add_notice(f"unknown command: {command} (try /help)")

    def action_compact(self) -> None:
        chat = self.query_one(ChatLog)
        if self._busy:
            chat.add_notice("wait for the current task to finish")
            return
        if self.session is None or len(self.agent.messages) <= 2:
            chat.add_notice("nothing to compact")
            return
        self._set_busy(True)
        self._compact_worker()

    @work(thread=True, exclusive=True, group="compact")
    def _compact_worker(self) -> None:
        try:
            changed = self.agent.compact_history(force=True)
            self.call_from_thread(self._compact_done, changed, "")
        except Exception as exc:
            self.call_from_thread(self._compact_done, False, str(exc))

    def _compact_done(self, changed: bool, error: str) -> None:
        if error:
            self.query_one(ChatLog).add_error(f"compaction failed: {error}")
        if changed:
            self._session_dirty = True
        self._set_busy(False)

    @work(thread=True, exclusive=True, group="update")
    def _check_updates_worker(self, auto: bool) -> None:
        try:
            status = check_for_update(interval_hours=self.cfg.update_check_hours)
        except Exception as exc:
            status = UpdateStatus(error=str(exc))
        self.call_from_thread(self._updates_ready, status, auto)

    def _updates_ready(self, status: UpdateStatus, auto: bool) -> None:
        self._update_info = status
        self._update_status()
        if not status.available and auto:
            return
        is_error = bool(status.error and not status.latest)
        text = format_update(status)
        if self._busy:
            self._pending_update_notice = (text, is_error)
            return
        self._show_update_notice(text, is_error)

    def _show_update_notice(self, text: str, is_error: bool) -> None:
        chat = self.query_one(ChatLog)
        if is_error:
            chat.add_error(text)
        else:
            chat.add_notice(text)

    def _flush_update_notice(self) -> None:
        if self._pending_update_notice is None:
            return
        text, is_error = self._pending_update_notice
        self._pending_update_notice = None
        self._show_update_notice(text, is_error)

    def _handle_outside(self, argument: str) -> None:
        chat = self.query_one(ChatLog)
        if self._busy:
            chat.add_notice("wait for the current task to finish")
            return
        parts = argument.split()
        if not parts:
            self._set_outside_enabled(not self.cfg.allow_outside_root)
            return
        key = parts[0].lower()
        if key in ("on", "off", "allow", "block"):
            self._set_outside_enabled(key in ("on", "allow"))
        elif key in ("confirm", "ask"):
            if len(parts) == 1:
                state = "on" if self.cfg.confirm_outside_root else "off"
                chat.add_notice(f"outside confirmation: {state}")
                return
            value = parts[1].lower() in ("on", "yes", "true", "1")
            self.cfg.confirm_outside_root = value
            self.agent.tools.confirm_outside_root = value
            self._save_config()
            self._update_status()
            chat.add_notice(f"outside confirmation: {'on' if value else 'off'}")
        elif key in ("status", "show"):
            allowed = "allowed" if self.cfg.allow_outside_root else "blocked"
            confirm = "on" if self.cfg.confirm_outside_root else "off"
            chat.add_notice(f"outside workspace: {allowed}  ·  confirmation: {confirm}")
        else:
            chat.add_notice("usage: /outside [on|off|confirm on|off|status]")

    def _set_outside_enabled(self, enabled: bool) -> None:
        self.cfg.allow_outside_root = enabled
        self.agent.tools.allow_outside_root = enabled
        self._save_config()
        self._update_status()
        if not enabled:
            state = "blocked"
        elif self.cfg.confirm_outside_root:
            state = "allowed, asks before each access"
        else:
            state = "allowed without confirmation"
        self.query_one(ChatLog).add_notice(f"outside workspace: {state}")

    def _confirm_outside(self, action: str, path: Path) -> bool:
        future: Future = Future()
        self.call_from_thread(self._outside_prompt, action, str(path), future)
        return bool(future.result())

    def _outside_prompt(self, action: str, path: str, future: Future) -> None:
        def done(allowed) -> None:
            if not future.done():
                future.set_result(bool(allowed))

        try:
            self.push_screen(
                OutsidePermission(action, path, str(self.root)),
                done,
            )
        except Exception:
            if not future.done():
                future.set_result(False)

    def _set_mode(self, read_only: bool) -> None:
        self.read_only = read_only
        self.agent.set_read_only(read_only)
        if self.session is not None:
            self.session.read_only = read_only
            self._session_dirty = True
            self._save_session()
        self._update_mode_label()
        self._update_status()

    def _update_mode_label(self) -> None:
        label = self.query_one("#mode", Static)
        prompt = self.query_one(Input)
        if self.read_only:
            label.update(Text("chat mode  (read-only)", style="bold #4a5bd4"))
            prompt.placeholder = "Ask about the code…"
        else:
            label.update(Text("edit mode", style="bold #f2e600"))
            prompt.placeholder = "Ask, or describe an edit…"

    def _refresh_git(self) -> None:
        self._refresh_git_worker()

    @work(thread=True, exclusive=True, group="git")
    def _refresh_git_worker(self) -> None:
        info = read_git(self.root)
        self.call_from_thread(self._git_ready, info)

    def _git_ready(self, info: GitInfo) -> None:
        self._git = info
        self._update_status()
        sidebar = self.query_one("#sidebar", Static)
        if sidebar.has_class("visible"):
            self._render_sidebar()

    def _update_status(self) -> None:
        mode_style = "bold #4a5bd4" if self.read_only else "bold #f2e600"
        parts = [Text("chat" if self.read_only else "edit", style=mode_style)]
        provider = self.cfg.active_provider or _host(self.cfg.base_url)
        if provider:
            parts.append(Text(provider, style="bold"))
        parts.append(Text(self.cfg.model, style="dim"))
        if self._git.is_repo:
            branch = self._git.branch
            label = f"{branch} ±{self._git.dirty}" if self._git.dirty else branch
            parts.append(Text(label, style="#c9c9d4"))
        else:
            parts.append(Text("no git", style="dim"))
        if self.cfg.allow_outside_root:
            parts.append(Text("outside", style="bold #f2e600"))
        tool_count = len(self.mcp.tools) if self.mcp is not None else 0
        parts.append(Text(f"mcp {tool_count}", style="#7ee787" if tool_count else "dim"))
        if self._update_info is not None and self._update_info.available:
            parts.append(Text("update", style="bold #7ee787"))
        if self._busy:
            if self._interrupting:
                label = "stopping…"
            elif self._escape_armed:
                label = "esc again to stop"
            else:
                label = "thinking…" if self._reasoning else "working…"
            parts.append(Text(label, style="bold #f2e600"))
        self.query_one("#status", Static).update(Text("  ·  ", style="dim").join(parts))

    def _sync_client(self) -> None:
        client = self.agent.client
        client.base_url = self.cfg.base_url.rstrip("/")
        client.api_key = self.cfg.api_key
        client.model = self.cfg.model
        client.temperature = self.cfg.temperature
        client.max_tokens = self.cfg.max_tokens

    def _set_model(self, model: str) -> None:
        self.cfg.model = model
        self.agent.client.model = model
        self._save_config()
        self._sync_session_identity()
        self._update_status()
        self.query_one(ChatLog).add_notice(f"model: {model}")

    def _save_config(self, notify: bool = False) -> None:
        try:
            path = self.cfg.save()
        except Exception as exc:
            self.query_one(ChatLog).add_error(f"settings save failed: {exc}")
            return
        if notify:
            self.query_one(ChatLog).add_notice(f"settings saved to {path}")

    def action_show_providers(self) -> None:
        providers = self.cfg.providers or []
        if not providers:
            self.query_one(ChatLog).add_notice("no providers configured; edit the settings file")
            return
        self.push_screen(
            ProviderPicker(providers, active=self.cfg.active_provider),
            self._on_provider_chosen,
        )

    def _on_provider_chosen(self, provider: dict | None) -> None:
        if provider:
            self._connect_provider(provider)

    def _connect_provider(self, provider: dict) -> None:
        if provider.get("custom"):
            self.push_screen(CustomProviderScreen(provider), self._on_custom_provider)
            return
        env_name = provider.get("api_key_env") or ""
        key = provider.get("api_key") or (os.environ.get(env_name, "") if env_name else "")
        if key or not env_name:
            self._apply_provider(provider)
            return
        name = provider.get("name", "provider")
        self.query_one(ChatLog).add_notice(f"connecting {name}: paste its API key")
        self.push_screen(ApiKeyScreen(name), lambda entered: self._on_key_entered(provider, entered))

    def _on_key_entered(self, provider: dict, key: str | None) -> None:
        if not key:
            self.query_one(ChatLog).add_notice("provider connection cancelled")
            return
        self._apply_provider(provider, api_key=key)

    def _on_custom_provider(self, provider: dict | None) -> None:
        if not provider:
            self.query_one(ChatLog).add_notice("custom provider cancelled")
            return
        existing = next((item for item in self.cfg.providers if item.get("custom")), None)
        if existing is not None:
            existing.update(provider)
            provider = existing
        else:
            self.cfg.providers.append(provider)
        self._apply_provider(provider, api_key=provider.get("api_key") or "", fetch_models=False)

    def _apply_provider(
        self, provider: dict, api_key: str | None = None, fetch_models: bool = True
    ) -> None:
        self.cfg.apply_provider(provider, api_key=api_key)
        self._sync_client()
        self._save_config(notify=api_key is not None)
        self._sync_session_identity()
        self._update_status()
        self.query_one(ChatLog).add_notice(
            f"provider: {self.cfg.active_provider}  {self.cfg.base_url}  model: {self.cfg.model}"
            f"  max_tokens: {self.cfg.max_tokens or 'provider default'}"
        )
        if fetch_models:
            self.action_show_models()

    def action_set_key(self) -> None:
        provider = self.cfg.active_provider_dict()
        name = (provider or {}).get("name") or _host(self.cfg.base_url)
        self.push_screen(ApiKeyScreen(name), self._on_active_key)

    def _on_active_key(self, key: str | None) -> None:
        if not key:
            self.query_one(ChatLog).add_notice("key update cancelled")
            return
        provider = self.cfg.active_provider_dict()
        if provider is None:
            self.cfg.api_key = key
            self._sync_client()
            self._save_config(notify=True)
            self._update_status()
            return
        self._apply_provider(provider, api_key=key)

    def action_show_models(self) -> None:
        self.query_one(ChatLog).add_notice(f"loading models from {self.cfg.base_url} …")
        self._fetch_models()

    @work(thread=True, exclusive=True, group="models")
    def _fetch_models(self) -> None:
        try:
            models = self.agent.client.list_models()
        except Exception as exc:
            self.call_from_thread(self._models_failed, str(exc))
            return
        self.call_from_thread(self._models_loaded, models)

    def _models_failed(self, message: str) -> None:
        hint = ""
        if "401" in message or "403" in message:
            hint = " — use /key to re-enter the key and enable free models in the provider dashboard"
        self.query_one(ChatLog).add_error(f"could not list models: {message}{hint}")

    def _models_loaded(self, models: list[str]) -> None:
        if not models:
            self.query_one(ChatLog).add_error("provider returned no models")
            return
        self.push_screen(ModelPicker(models, self.cfg.model), self._on_model_chosen)

    def _on_model_chosen(self, model: str | None) -> None:
        if model:
            self._set_model(model)

    def action_toggle_mode(self) -> None:
        self._set_mode(not self.read_only)

    def action_toggle_sidebar(self) -> None:
        sidebar = self.query_one("#sidebar", Static)
        sidebar.toggle_class("visible")
        if sidebar.has_class("visible"):
            self._render_sidebar()

    def _render_sidebar(self) -> None:
        info = self._git
        provider = self.cfg.active_provider or "custom"
        lines: list[str] = []
        if self.session is not None:
            lines.extend(
                [
                    "[bold #c9c9d4]SESSION[/]",
                    f"title  [bold]{escape(self.session.display_title())}[/]",
                    f"msgs   [dim]{max(0, len(self.agent.messages) - 1)}[/]",
                    "",
                ]
            )
        lines.extend(
            [
                "[bold #c9c9d4]PROJECT[/]",
                f"[dim]{escape(str(self.root))}[/]",
                "",
                "[bold #c9c9d4]MODEL[/]",
                f"provider  [bold]{escape(provider)}[/]",
                f"model     [#4a5bd4]{escape(self.cfg.model)}[/]",
                f"budget    [dim]{self.cfg.max_tokens or 'provider default'}[/]",
                f"endpoint  [dim]{escape(_host(self.cfg.base_url))}[/]",
                "",
            ]
        )
        if info.is_repo:
            lines.append("[bold #c9c9d4]GIT[/]")
            lines.append(f"branch   [#4a5bd4]{escape(info.branch)}[/]")
            color = "#f2e600" if info.dirty else "#7ee787"
            lines.append(f"changes  [{color}]{info.dirty}[/]")
            lines.append("")
            if info.changes:
                lines.append("[bold #c9c9d4]CHANGED[/]")
                lines.extend(f"[dim]{escape(line)}[/]" for line in info.changes[:30])
            else:
                lines.append("[#7ee787]working tree clean[/]")
        else:
            lines.append("[#ff6b6b]not a git repository[/]")
        lines.append("")
        lines.append("[bold #c9c9d4]MCP[/]")
        if self.mcp is None:
            lines.append("[dim]starting…[/]")
        elif not self.mcp.status():
            lines.append("[dim]none[/]")
        else:
            for name, alive, count in self.mcp.status():
                mark = "[#7ee787]●[/]" if alive else "[#ff6b6b]●[/]"
                lines.append(f"{mark} {escape(name)} [dim]({count} tools)[/]")
        self.query_one("#sidebar", Static).update("\n".join(lines))

    def action_cycle_theme(self) -> None:
        names = themes.cycle_names(self.cfg.custom_themes)
        start = names.index(self.theme) if self.theme in names else 0
        for name in names[start + 1 :] + names[: start + 1]:
            if self._apply_theme(name):
                return

    def _generate_theme(self, description: str) -> None:
        self.query_one(ChatLog).add_notice(f"generating theme: {description} …")
        self._theme_worker(description)

    @work(thread=True, exclusive=True, group="theme")
    def _theme_worker(self, description: str) -> None:
        try:
            message, _ = self.agent.client.chat(themes.ai_messages(description), [])
            content = message.get("content") if isinstance(message, dict) else ""
            if isinstance(content, list):
                content = "".join(
                    str(part.get("text", "")) if isinstance(part, dict) else str(part)
                    for part in content
                )
            if not isinstance(content, str):
                content = str(content or "")
            data = themes.parse_ai_theme(content, description)
        except Exception as exc:
            self.call_from_thread(self._theme_failed, str(exc))
            return
        self.call_from_thread(self._theme_ready, data)

    def _theme_ready(self, data: dict) -> None:
        name = str(data.get("name", ""))
        if not name:
            self._theme_failed("generated theme had no name")
            return
        custom = [item for item in self.cfg.custom_themes if isinstance(item, dict) and item.get("name") != name]
        custom.append(data)
        self.cfg.custom_themes = custom
        themes.register(self, self.cfg.custom_themes)
        if self._apply_theme(name):
            self.query_one(ChatLog).add_notice(f"generated theme: {name}")

    def _theme_failed(self, message: str) -> None:
        self.query_one(ChatLog).add_error(f"theme generation failed: {message}")

    def _apply_theme(self, name: str) -> bool:
        try:
            self.theme = name
        except Exception:
            self.query_one(ChatLog).add_notice(f"unknown theme: {name}")
            return False
        self.cfg.theme = name
        self._save_config()
        self._update_mode_label()
        self._update_status()
        self.query_one(ChatLog).add_notice(f"theme: {name}")
        return True

    def action_clear_chat(self) -> None:
        if self._busy:
            self.query_one(ChatLog).add_notice("wait for the current task to finish")
            return
        self._new_session()

    def on_unmount(self) -> None:
        if not self._busy:
            self._save_session()
        if self._activity_timer is not None:
            self._activity_timer.stop()
        if self.mcp is not None:
            self.mcp.stop_all()


def _host(url: str) -> str:
    try:
        return urlparse(url).hostname or url
    except ValueError:
        return url


def launch(
    cfg: Config,
    root: str | Path | None = None,
    session_id: str | None = None,
    resume_latest: bool = False,
) -> None:
    os.environ.setdefault("TEXTUAL_ANIMATIONS", "none")
    TinyCodeApp(
        cfg,
        root=root,
        session_id=session_id,
        resume_latest=resume_latest,
    ).run()
