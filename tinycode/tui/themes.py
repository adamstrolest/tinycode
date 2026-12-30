from __future__ import annotations

import json
import re
from typing import Any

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

AI_PROMPT = """You design terminal color themes for a coding agent TUI.

Return ONLY a JSON object, with no markdown fences or commentary, containing these keys:
name, dark, primary, secondary, accent, foreground, background, surface, panel,
success, warning, error.

Use six-digit hex colors for every color. Keep foreground readable against background
(contrast ratio at least 4.5), make surface and panel subtle variations of background,
and choose distinct, tasteful primary, secondary, and accent colors that fit the request.
`dark` must be true or false. The name should be a short descriptive slug.
"""

THEME_DEFAULTS = {
    "primary": "#8ab4f8",
    "secondary": "#c58af9",
    "accent": "#f2e600",
    "foreground": "#e5e5e5",
    "background": "#111118",
    "surface": "#181820",
    "panel": "#1d1d28",
    "success": "#7ee787",
    "warning": "#f2e600",
    "error": "#ff6b6b",
}

THEME_KEYS = tuple(THEME_DEFAULTS)


def ai_messages(description: str) -> list[dict]:
    return [
        {"role": "system", "content": AI_PROMPT},
        {"role": "user", "content": f"Create a theme for: {description}"},
    ]


def _slug(value: Any) -> str:
    text = re.sub(r"[^a-z0-9]+", "-", str(value or "").lower()).strip("-")
    text = text[:32] or "theme"
    if not text.startswith("ai-"):
        text = f"ai-{text}"
    return text


def _normalize_color(value: Any, fallback: str) -> str:
    if not isinstance(value, str):
        return fallback
    text = value.strip().lower()
    if re.fullmatch(r"#[0-9a-f]{6}", text):
        return text
    if re.fullmatch(r"#[0-9a-f]{3}", text):
        return "#" + "".join(char * 2 for char in text[1:])
    return fallback


def _luminance(color: str) -> float:
    channels = [int(color[index : index + 2], 16) / 255 for index in (1, 3, 5)]
    linear = [value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4 for value in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(first: str, second: str) -> float:
    a, b = _luminance(first), _luminance(second)
    high, low = max(a, b), min(a, b)
    return (high + 0.05) / (low + 0.05)


def _parse_bool(value: Any, fallback: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in ("true", "yes", "1", "dark"):
            return True
        if lowered in ("false", "no", "0", "light"):
            return False
    return fallback


def _raw_json(text: str) -> dict:
    raw = text.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.IGNORECASE)
        raw = re.sub(r"\s*```$", "", raw)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        start, end = raw.find("{"), raw.rfind("}")
        if start == -1 or end <= start:
            raise ValueError("model did not return a JSON theme") from None
        try:
            data = json.loads(raw[start : end + 1])
        except json.JSONDecodeError:
            raise ValueError("model returned invalid JSON for the theme") from None
    if not isinstance(data, dict):
        raise ValueError("model returned a non-object theme")
    return data


def prepare_theme_data(data: dict, fallback_name: str = "theme") -> dict:
    if not isinstance(data, dict):
        raise ValueError("theme data must be an object")
    name = _slug(data.get("name") or fallback_name)
    colors = {
        key: _normalize_color(data.get(key), THEME_DEFAULTS[key])
        for key in THEME_KEYS
    }
    dark = _parse_bool(data.get("dark"), _luminance(colors["background"]) < 0.5)
    if _contrast(colors["foreground"], colors["background"]) < 4.5:
        colors["foreground"] = "#111111" if _luminance(colors["background"]) > 0.5 else "#f5f5f5"
    return {"name": name, "dark": dark, **colors}


def parse_ai_theme(text: str, fallback_name: str = "theme") -> dict:
    return prepare_theme_data(_raw_json(text), fallback_name)


def theme_from_data(data: dict, fallback_name: str = "theme") -> Theme:
    clean = prepare_theme_data(data, fallback_name)
    background = clean["background"]
    return Theme(
        name=clean["name"],
        primary=clean["primary"],
        secondary=clean["secondary"],
        accent=clean["accent"],
        foreground=clean["foreground"],
        background=background,
        surface=clean["surface"],
        panel=clean["panel"],
        success=clean["success"],
        warning=clean["warning"],
        error=clean["error"],
        dark=clean["dark"],
        variables={
            "input-selection-background": f"{clean['secondary']} 60%",
            "block-cursor-background": clean["accent"],
            "block-cursor-foreground": background,
        },
    )


def register(app, custom_themes: list | None = None) -> None:
    app.register_theme(LIGHTCODE)
    app.register_theme(PAPER)
    for data in custom_themes or []:
        try:
            app.register_theme(theme_from_data(data))
        except Exception:
            continue


def cycle_names(custom_themes: list | None = None) -> list[str]:
    names = list(CYCLE)
    for data in custom_themes or []:
        try:
            name = theme_from_data(data).name
        except Exception:
            continue
        if name not in names:
            names.append(name)
    return names
