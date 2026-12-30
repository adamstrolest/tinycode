from __future__ import annotations

import os
import sys

from .easter_eggs import friday_meme, is_friday

_ENABLED = sys.stdout.isatty() and not os.environ.get("NO_COLOR")


def _paint(code: str, text: str) -> str:
    if not _ENABLED:
        return text
    return f"\033[{code}m{text}\033[0m"


def info(text: str) -> None:
    sys.stdout.write(_paint("2", text) + "\n")
    sys.stdout.flush()


def error(text: str) -> None:
    sys.stderr.write(_paint("31", text) + "\n")
    sys.stderr.flush()


def assistant_text(text: str) -> None:
    if text.strip():
        sys.stdout.write(text.rstrip() + "\n")
        sys.stdout.flush()


def stream_text(text: str) -> None:
    sys.stdout.write(text)
    sys.stdout.flush()


def end_stream() -> None:
    sys.stdout.write("\n")
    sys.stdout.flush()


def tool_call(name: str, args: dict) -> None:
    preview = ", ".join(f"{k}={_short(v)}" for k, v in args.items())
    sys.stdout.write(_paint("36", f"-> {name}") + _paint("2", f"({preview})") + "\n")
    sys.stdout.flush()


def tool_result(text: str) -> None:
    preview = text if len(text) <= 500 else text[:500] + " ..."
    body = "\n".join("   " + line for line in preview.splitlines()) if preview else "   (empty)"
    sys.stdout.write(_paint("2", body) + "\n")
    sys.stdout.flush()


def banner(model: str, base_url: str) -> None:
    sys.stdout.write(_paint("1", "LightCode") + _paint("2", f"  model={model}  endpoint={base_url}") + "\n")
    sys.stdout.write(_paint("2", "Type a task, or /help for commands. Ctrl-D or /exit to quit.") + "\n")
    if is_friday():
        sys.stdout.write(_paint("33;1", friday_meme()) + "\n")
    sys.stdout.write("\n")
    sys.stdout.flush()


def _short(value: object, limit: int = 40) -> str:
    text = str(value).replace("\n", "\\n")
    return text if len(text) <= limit else text[: limit - 3] + "..."
