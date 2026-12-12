from __future__ import annotations

from urllib.parse import urlparse

from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Input, OptionList, Static

from ..sessions import Session

PICKER_CSS = """
ProviderPicker, ModelPicker, SessionPicker, ApiKeyScreen, OutsidePermission {
    align: center middle;
}
#dialog {
    width: 72;
    max-width: 94%;
    height: auto;
    max-height: 84%;
    background: $surface;
    border: tall $accent;
    padding: 1 2;
}
#picker-title {
    text-style: bold;
    color: $accent;
    padding: 0 0 1 0;
}
.picker-hint {
    color: $text-muted;
    padding: 1 0 0 0;
}
#picker-list {
    height: auto;
    max-height: 16;
    background: $surface;
}
#model-filter {
    width: 1fr;
    margin: 0 0 1 0;
}
#key-input {
    width: 1fr;
}
#outside-body {
    padding: 0 0 1 0;
}
"""


def _host(url: str) -> str:
    try:
        return urlparse(url).hostname or url
    except ValueError:
        return url


class OutsidePermission(ModalScreen[bool]):
    CSS = PICKER_CSS
    BINDINGS = [Binding("escape", "deny", "deny")]

    def __init__(self, action: str, path: str, root: str) -> None:
        super().__init__()
        self.action = action
        self.path = path
        self.root = root

    def compose(self) -> ComposeResult:
        body = Text.assemble(
            ("action   ", "dim"),
            (self.action, "bold"),
            ("\ntarget   ", "dim"),
            (self.path, "bold #f2e600"),
            ("\nworkspace ", "dim"),
            (self.root, "dim"),
        )
        with Vertical(id="dialog"):
            yield Static("allow access outside the workspace?", id="picker-title")
            yield Static(body, id="outside-body")
            yield Static("y allow once · n or esc deny", classes="picker-hint")

    def on_key(self, event) -> None:
        if event.key.lower() == "y":
            event.stop()
            self.action_allow()
        elif event.key.lower() == "n":
            event.stop()
            self.action_deny()

    def action_allow(self) -> None:
        self.dismiss(True)

    def action_deny(self) -> None:
        self.dismiss(False)


class ProviderPicker(ModalScreen):
    CSS = PICKER_CSS
    BINDINGS = [Binding("escape", "cancel", "cancel")]

    def __init__(self, providers: list[dict], active: str = "") -> None:
        super().__init__()
        self.providers = providers
        self.active = active

    def _label(self, provider: dict) -> Text:
        selected = provider.get("name") == self.active
        marker = "●" if selected else "○"
        text = Text()
        text.append(f" {marker} ", style="bold #7ee787" if selected else "dim")
        text.append(str(provider.get("name", "?")), style="bold")
        text.append(f"  {_host(str(provider.get('base_url', '')))}", style="dim")
        model = provider.get("model")
        if model:
            text.append(f"  ·  {model}", style="dim #4a5bd4")
        return text

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Static(f"connect a provider  ·  {len(self.providers)} presets", id="picker-title")
            yield OptionList(
                *[self._label(provider) for provider in self.providers],
                markup=False,
                id="picker-list",
            )
            yield Static("↑/↓ move · enter connect · esc cancel", classes="picker-hint")

    def on_mount(self) -> None:
        option_list = self.query_one(OptionList)
        names = [provider.get("name") for provider in self.providers]
        if self.active in names:
            option_list.highlighted = names.index(self.active)
        option_list.focus()

    @on(OptionList.OptionSelected)
    def _selected(self, event: OptionList.OptionSelected) -> None:
        event.stop()
        self.dismiss(self.providers[event.option_index])

    def action_cancel(self) -> None:
        self.dismiss(None)


class SessionPicker(ModalScreen):
    CSS = PICKER_CSS
    BINDINGS = [Binding("escape", "cancel", "cancel")]

    def __init__(self, sessions: list[Session], current_id: str = "") -> None:
        super().__init__()
        self.sessions = sessions
        self.current_id = current_id

    def _label(self, session: Session) -> Text:
        selected = session.id == self.current_id
        marker = "●" if selected else "○"
        title = session.display_title()
        if len(title) > 38:
            title = title[:37].rstrip() + "…"
        text = Text()
        text.append(f" {marker} ", style="bold #7ee787" if selected else "dim")
        text.append(title, style="bold")
        text.append(f"  ·  {len(session.messages)} msgs", style="dim")
        stamp = session.updated.replace("T", " ")[5:16] if session.updated else ""
        if stamp:
            text.append(f"  ·  {stamp}", style="dim")
        if session.model:
            text.append(f"  ·  {session.model}", style="dim #4a5bd4")
        return text

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Static(f"resume a session  ·  {len(self.sessions)}", id="picker-title")
            yield OptionList(
                *[self._label(session) for session in self.sessions],
                markup=False,
                id="picker-list",
            )
            yield Static("↑/↓ move · enter resume · esc cancel", classes="picker-hint")

    def on_mount(self) -> None:
        option_list = self.query_one(OptionList)
        ids = [session.id for session in self.sessions]
        if self.current_id in ids:
            option_list.highlighted = ids.index(self.current_id)
        option_list.focus()

    @on(OptionList.OptionSelected)
    def _selected(self, event: OptionList.OptionSelected) -> None:
        event.stop()
        self.dismiss(self.sessions[event.option_index])

    def action_cancel(self) -> None:
        self.dismiss(None)


class ApiKeyScreen(ModalScreen):
    CSS = PICKER_CSS
    BINDINGS = [Binding("escape", "cancel", "cancel")]

    def __init__(self, provider_name: str) -> None:
        super().__init__()
        self.provider_name = provider_name

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Static(f"connect {self.provider_name}", id="picker-title")
            yield Static("paste the API key — it is saved to settings", classes="picker-hint")
            yield Input(placeholder="sk-…", password=True, id="key-input")
            yield Static("enter connect · esc cancel", classes="picker-hint")

    def on_mount(self) -> None:
        self.query_one(Input).focus()

    @on(Input.Submitted)
    def _submitted(self, event: Input.Submitted) -> None:
        event.stop()
        self.dismiss(event.value.strip() or None)

    def action_cancel(self) -> None:
        self.dismiss(None)


class ModelPicker(ModalScreen):
    CSS = PICKER_CSS
    BINDINGS = [Binding("escape", "cancel", "cancel")]

    def __init__(self, models: list[str], current: str = "") -> None:
        super().__init__()
        self.models = list(models)
        self.current = current
        self.filtered: list[str] = []

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Static("select a model", id="picker-title")
            yield Input(placeholder="filter…", id="model-filter")
            yield OptionList(markup=False, id="picker-list")
            yield Static(
                "type to filter · ↓/tab for list · enter select · esc cancel",
                classes="picker-hint",
            )

    def on_mount(self) -> None:
        self._refill("")
        self.query_one(Input).focus()

    def _refill(self, query: str) -> None:
        query = query.lower()
        self.filtered = [model for model in self.models if query in model.lower()]
        option_list = self.query_one(OptionList)
        option_list.clear_options()
        options = []
        for model in self.filtered:
            if model == self.current:
                options.append(Text.assemble(("● ", "bold #7ee787"), (model, "bold")))
            else:
                options.append(Text(f"  {model}", style="dim"))
        if options:
            option_list.add_options(options)
            index = self.filtered.index(self.current) if self.current in self.filtered else 0
            option_list.highlighted = index
        title = f"select a model  ·  {len(self.filtered)}/{len(self.models)}"
        if query:
            title += f"  “{query}”"
        self.query_one("#picker-title", Static).update(title)

    @on(Input.Changed, "#model-filter")
    def _changed(self, event: Input.Changed) -> None:
        self._refill(event.value.strip())

    @on(Input.Submitted, "#model-filter")
    def _submitted(self, event: Input.Submitted) -> None:
        event.stop()
        self._select_highlighted()

    def on_key(self, event) -> None:
        if event.key in ("down", "tab") and isinstance(self.focused, Input):
            event.stop()
            self.query_one(OptionList).focus()

    def _select_highlighted(self) -> None:
        option_list = self.query_one(OptionList)
        if option_list.highlighted is not None and self.filtered:
            self.dismiss(self.filtered[option_list.highlighted])

    @on(OptionList.OptionSelected)
    def _selected(self, event: OptionList.OptionSelected) -> None:
        event.stop()
        if self.filtered:
            self.dismiss(self.filtered[event.option_index])

    def action_cancel(self) -> None:
        self.dismiss(None)
