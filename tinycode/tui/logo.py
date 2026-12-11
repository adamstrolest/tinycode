from __future__ import annotations

import pyfiglet
from rich.text import Text

LOGO_LEFT = "light"
LOGO_RIGHT = "code"
LOGO_FONT = "ansi_regular"
GREY = "#c9c9d4"
BLUE = "#3b4cca"


def _art(word: str, font: str) -> list[str]:
    lines = pyfiglet.figlet_format(word, font=font).rstrip("\n").split("\n")
    lines = [line.rstrip() for line in lines]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return lines or [word]


def _wordmark() -> Text:
    text = Text()
    text.append(LOGO_LEFT, style=f"bold {GREY}")
    text.append(" | ", style=f"bold {BLUE}")
    text.append(LOGO_RIGHT, style=f"bold {BLUE}")
    return text


def render_logo(font: str = LOGO_FONT, width: int | None = None) -> Text:
    if width is not None and width < 72:
        return _wordmark()
    try:
        left = _art(LOGO_LEFT, font)
        right = _art(LOGO_RIGHT, font)
    except Exception:
        return _wordmark()

    height = max(len(left), len(right))
    left += [""] * (height - len(left))
    right += [""] * (height - len(right))
    pad = max((len(line) for line in left), default=0)
    total = pad + 3 + max((len(line) for line in right), default=0)

    text = Text()
    for index, (left_line, right_line) in enumerate(zip(left, right)):
        text.append(left_line.ljust(pad), style=GREY)
        if left_line.strip() and right_line.strip():
            text.append(" █ ", style=BLUE)
        else:
            text.append("   ")
        text.append(right_line, style=BLUE)
        text.append(" " * (total - pad - 3 - len(right_line)))
        if index != height - 1:
            text.append("\n")
    return text
