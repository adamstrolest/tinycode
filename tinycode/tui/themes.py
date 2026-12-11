from __future__ import annotations

from textual.theme import Theme

LIGHTCODE = Theme(
    name="lightcode",
    primary="#c9c9d4",
    secondary="#4a5bd4",
    accent="#f2e600",
    foreground="#d4d4dc",
    background="#050507",
    surface="#0a0a11",
    panel="#0d0d15",
    success="#7ee787",
    warning="#f2e600",
    error="#ff6b6b",
    dark=True,
    variables={
        "input-selection-background": "#2a2a3a 60%",
        "block-cursor-background": "#f2e600",
        "block-cursor-foreground": "#050507",
    },
)

PAPER = Theme(
    name="lightcode-paper",
    primary="#1a1a22",
    secondary="#3b4cca",
    accent="#b59f00",
    foreground="#1c1c22",
    background="#f4f3ee",
    surface="#eceae2",
    panel="#e4e1d6",
    success="#2e7d32",
    warning="#a67c00",
    error="#c62828",
    dark=False,
)

CYCLE = ["lightcode", "textual-dark", "nord", "gruvbox", "catppuccin-mocha", "lightcode-paper"]


def register(app) -> None:
    app.register_theme(LIGHTCODE)
    app.register_theme(PAPER)
