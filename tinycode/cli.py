from __future__ import annotations

import sys
from pathlib import Path
from typing import Callable, List, Optional

import typer

from . import __version__, ui
from .agent import Agent
from .config import Config
from .sessions import Session, SessionStore, new_session, title_from_text

try:
    import readline
except ImportError:
    readline = None

app = typer.Typer(add_completion=False, help="A tiny, low-RAM terminal coding agent.")


def _apply_overrides(cfg: Config, **overrides) -> None:
    for key, value in overrides.items():
        if value is not None:
            setattr(cfg, key, value)


@app.command()
def run(
    prompt: List[str] = typer.Argument(None, help="One-shot task; omit to start the interactive REPL."),
    base_url: Optional[str] = typer.Option(None, "--base-url", help="OpenAI-compatible base URL."),
    api_key: Optional[str] = typer.Option(None, "--api-key", help="Bearer token for the endpoint."),
    model: Optional[str] = typer.Option(None, "--model", "-m", help="Model identifier."),
    temperature: Optional[float] = typer.Option(None, "--temperature", "-t"),
    max_steps: Optional[int] = typer.Option(None, "--max-steps", help="Max tool-call rounds per task."),
    no_stream: bool = typer.Option(False, "--no-stream", help="Disable token streaming."),
    plain: bool = typer.Option(False, "--plain", help="Use the line-based REPL instead of the TUI."),
    theme: Optional[str] = typer.Option(None, "--theme", help="TUI theme name."),
    provider: Optional[str] = typer.Option(None, "--provider", help="Provider preset from settings."),
    continue_session: bool = typer.Option(
        False, "--continue", "-c", help="Resume the latest session for this workspace."
    ),
    session_id: Optional[str] = typer.Option(
        None, "--session", "-s", help="Resume a session by id or unique id prefix."
    ),
    list_sessions: bool = typer.Option(
        False, "--list-sessions", help="List saved sessions for this workspace and exit."
    ),
    init_config: bool = typer.Option(False, "--init-config", help="Write the default settings file and exit."),
    list_providers: bool = typer.Option(False, "--list-providers", help="List provider presets and exit."),
    workspace: Optional[str] = typer.Option(None, "--workspace", "-C", help="Workspace root (default: cwd)."),
    allow_outside: bool = typer.Option(
        False, "--allow-outside", help="Permit file tools outside the workspace (asks first)."
    ),
    no_confirm_outside: bool = typer.Option(
        False, "--no-confirm-outside", help="Do not ask before outside-workspace access."
    ),
    config: Optional[str] = typer.Option(None, "--config", help="Path to a JSON config file."),
    check_updates: bool = typer.Option(
        False, "--check-updates", help="Check GitHub for a newer commit and exit."
    ),
    no_update_check: bool = typer.Option(
        False, "--no-update-check", help="Skip the automatic update check."
    ),
    version: bool = typer.Option(False, "--version", help="Print version and exit."),
) -> None:
    if version:
        typer.echo(f"LightCode {__version__}")
        raise typer.Exit()

    cfg = Config.load(config)
    if check_updates:
        from .update import check_for_update, format_update

        status = check_for_update(force=True)
        typer.echo(format_update(status))
        raise typer.Exit(code=1 if status.error else 0)
    if init_config:
        path = cfg.save()
        typer.echo(f"wrote {path}")
        raise typer.Exit()
    if list_providers:
        typer.echo(f"{'NAME':<28} {'BASE URL':<50} {'MODEL':<44} MAX")
        for preset in cfg.providers:
            budget = int(preset.get("max_tokens") or 0)
            budget_text = f"{budget // 1024}k" if budget and budget % 1024 == 0 else (str(budget) if budget else "auto")
            typer.echo(
                f"{preset.get('name', ''):<28} "
                f"{preset.get('base_url', ''):<50} "
                f"{preset.get('model', ''):<44} "
                f"{budget_text}"
            )
        raise typer.Exit()
    if provider:
        preset = cfg.find_provider(provider)
        if preset is None:
            ui.error(f"unknown provider: {provider}")
            raise typer.Exit(code=1)
        cfg.apply_provider(preset)
    _apply_overrides(
        cfg,
        base_url=base_url,
        api_key=api_key,
        model=model,
        temperature=temperature,
        max_steps=max_steps,
        theme=theme,
    )
    if no_stream:
        cfg.stream = False
    if no_update_check:
        cfg.check_updates = False
    if allow_outside:
        cfg.allow_outside_root = True
    if no_confirm_outside:
        cfg.confirm_outside_root = False

    root_path = Path(workspace).resolve() if workspace else Path.cwd()
    store = SessionStore()
    if list_sessions:
        _print_sessions(store, root_path, "")
        raise typer.Exit()

    resume: Session | None = None
    if session_id:
        resume = store.resolve(session_id, root=root_path)
        if resume is None:
            ui.error(f"session not found: {session_id}")
            raise typer.Exit(code=1)
    elif continue_session:
        sessions = store.list(root=root_path)
        resume = sessions[0] if sessions else None
        if resume is None:
            ui.info(f"no saved sessions for {root_path}; starting new")

    text = " ".join(prompt).strip() if prompt else ""
    if not text and not plain:
        try:
            from .tui.app import launch
        except ImportError as exc:
            ui.error(f"TUI unavailable ({exc}); falling back to plain mode")
        else:
            try:
                launch(cfg, root=workspace, session_id=resume.id if resume else None)
            except KeyboardInterrupt:
                pass
            return

    try:
        agent = Agent(cfg, root=workspace)
    except OSError as exc:
        ui.error(f"cannot open workspace: {exc}")
        raise typer.Exit(code=1)
    agent.set_outside_confirmer(_outside_confirmer())

    if text:
        if resume is not None:
            if not resume.title:
                resume.title = title_from_text(text)
            _apply_session(agent, cfg, resume)
            agent.load_history(resume.messages, read_only=resume.read_only)
        try:
            _run_once(agent, text)
        finally:
            if resume is not None:
                _persist_session(store, resume, cfg, agent)
        return

    _repl(agent, store, resume, cfg)


def _outside_confirmer() -> Callable[[str, Path], bool] | None:
    if not sys.stdin.isatty():
        return None

    def confirm(action: str, path: Path) -> bool:
        ui.info(f"outside workspace: {action} {path}")
        try:
            answer = input("allow? [y/N] ")
        except (EOFError, KeyboardInterrupt):
            return False
        return answer.strip().lower() in ("y", "yes")

    return confirm


def _run_once(agent: Agent, text: str) -> None:
    try:
        agent.run(text)
    except KeyboardInterrupt:
        ui.error("interrupted")
        raise typer.Exit(code=130)
    except Exception as exc:
        ui.error(str(exc))
        raise typer.Exit(code=1)


def _apply_session(agent: Agent, cfg: Config, session: Session) -> None:
    preset = cfg.find_provider(session.provider) if session.provider else None
    if preset is not None:
        cfg.apply_provider(preset)
    if session.model:
        cfg.model = session.model
    client = agent.client
    client.base_url = cfg.base_url.rstrip("/")
    client.api_key = cfg.api_key
    client.model = cfg.model
    client.temperature = cfg.temperature
    client.max_tokens = cfg.max_tokens


def _persist_session(store: SessionStore, session: Session, cfg: Config, agent: Agent) -> None:
    messages = agent.export_messages()
    if not messages:
        return
    session.messages = messages
    session.provider = cfg.active_provider or ""
    session.model = cfg.model
    session.read_only = agent.read_only
    try:
        store.save(session)
    except (OSError, ValueError) as exc:
        ui.error(f"session save failed: {exc}")


def _print_sessions(store: SessionStore, root: str | Path, current_id: str = "") -> None:
    sessions = store.list(root=root)
    if not sessions:
        ui.info(f"no sessions for {root}")
        return
    for index, session in enumerate(sessions, 1):
        mark = "*" if session.id == current_id else " "
        stamp = session.updated.replace("T", " ")[:16]
        ui.info(
            f"{mark}{index:>2}. {stamp}  {len(session.messages):>3} msgs  "
            f"{session.model}  {session.display_title()}"
        )


def _pick_session(store: SessionStore, root: str | Path, token: str) -> Session | None:
    if token.isdigit():
        sessions = store.list(root=root)
        index = int(token) - 1
        if 0 <= index < len(sessions):
            return sessions[index]
        return None
    return store.resolve(token, root=root)


def _repl(
    agent: Agent,
    store: SessionStore,
    resume: Session | None,
    cfg: Config,
) -> None:
    root = agent.tools.root
    session = resume or new_session(root, provider=cfg.active_provider, model=cfg.model)
    if resume is not None:
        _apply_session(agent, cfg, resume)
        agent.load_history(resume.messages, read_only=resume.read_only)
        ui.info(f"resumed {resume.display_title()}  ·  {len(resume.messages)} messages")
    ui.banner(agent.cfg.model, agent.cfg.base_url)
    while True:
        try:
            line = input("\001\033[36m\002> \001\033[0m\002")
        except (EOFError, KeyboardInterrupt):
            sys.stdout.write("\n")
            break
        line = line.strip()
        if not line:
            continue
        if line in ("/exit", "/quit", "exit", "quit"):
            break
        if line in ("/help", "/?"):
            _print_help()
            continue
        if line in ("/new", "/clear", "/reset"):
            _persist_session(store, session, cfg, agent)
            session = new_session(root, provider=cfg.active_provider, model=cfg.model)
            agent.load_history([])
            ui.info(f"new session {session.id}")
            continue
        if line == "/compact":
            agent.compact_history(force=True)
            _persist_session(store, session, cfg, agent)
            continue
        if line == "/update":
            from .update import check_for_update, format_update

            ui.info("checking for updates…")
            status = check_for_update(force=True, interval_hours=cfg.update_check_hours)
            if status.error and not status.latest:
                ui.error(format_update(status))
            else:
                ui.info(format_update(status))
            continue
        if line == "/sessions":
            _print_sessions(store, root, session.id)
            continue
        if line.startswith("/resume"):
            parts = line.split(maxsplit=1)
            if len(parts) == 1:
                _print_sessions(store, root, session.id)
                continue
            loaded = _pick_session(store, root, parts[1].strip())
            if loaded is None:
                ui.error(f"session not found: {parts[1].strip()}")
                continue
            _persist_session(store, session, cfg, agent)
            session = loaded
            _apply_session(agent, cfg, session)
            agent.load_history(session.messages, read_only=session.read_only)
            ui.info(f"resumed {session.display_title()}  ·  {len(session.messages)} messages")
            continue
        if line == "/session":
            ui.info(
                f"{session.id}  ·  {session.display_title()}  ·  "
                f"{len(agent.messages) - 1} messages"
            )
            continue
        if line.startswith("/rename"):
            parts = line.split(maxsplit=1)
            if len(parts) == 2:
                session.title = title_from_text(parts[1])
                _persist_session(store, session, cfg, agent)
                ui.info(f"renamed: {session.display_title()}")
            else:
                ui.info("usage: /rename <title>")
            continue
        if line in ("/tip", "/joke"):
            from .tui.tips import random_joke, random_tip

            value = random_tip() if line == "/tip" else random_joke()
            ui.info(f"{line[1:]}: {value}")
            continue
        if line.startswith("/model"):
            parts = line.split(maxsplit=1)
            if len(parts) == 2:
                agent.client.model = parts[1].strip()
                agent.cfg.model = agent.client.model
                ui.info(f"model set to {agent.cfg.model}")
            else:
                ui.info(f"model: {agent.cfg.model}")
            continue
        if not session.title:
            session.title = title_from_text(line)
        try:
            agent.run(line)
        except KeyboardInterrupt:
            ui.error("interrupted")
        except Exception as exc:
            ui.error(str(exc))
        _persist_session(store, session, cfg, agent)
    _persist_session(store, session, cfg, agent)


def _print_help() -> None:
    lines = [
        "/help                 show this help",
        "/sessions             list saved sessions",
        "/resume <n|id>        resume a session",
        "/new                  start a new session",
        "/compact              summarize older messages",
        "/update               check GitHub for a newer commit",
        "/rename <title>       rename this session",
        "/session              show the current session",
        "/tip                  show a random tip",
        "/joke                 show a random coding joke",
        "/model [name]         show or switch the model",
        "/exit                 quit",
    ]
    for line in lines:
        ui.info(line)


def main() -> None:
    app()


if __name__ == "__main__":
    main()
