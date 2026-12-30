from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from .providers import find_provider, merge_providers


def default_config_path() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "tinycode" / "config.json"


@dataclass
class Config:
    base_url: str = "https://api.openai.com/v1"
    api_key: str = ""
    model: str = "gpt-4o-mini"
    temperature: float = 0.2
    max_tokens: int = 0
    max_steps: int = 30
    stream: bool = True
    show_reasoning: bool = False
    max_history_chars: int = 120_000
    compact_history: bool = True
    check_updates: bool = True
    update_check_hours: int = 24
    approve_shell: bool = False
    allow_outside_root: bool = False
    confirm_outside_root: bool = True
    theme: str = "lightcode"
    active_provider: str = ""
    providers: list = field(default_factory=list)
    mcp_servers: list = field(default_factory=list)
    custom_themes: list = field(default_factory=list)

    @classmethod
    def load(cls, path: str | None = None) -> "Config":
        cfg = cls()
        cfg_path = Path(path) if path else default_config_path()
        cfg._config_path = str(cfg_path)
        cfg._config_existed = cfg_path.exists()
        if cfg._config_existed:
            try:
                data = json.loads(cfg_path.read_text())
            except (OSError, json.JSONDecodeError):
                data = {}
            if isinstance(data, dict):
                for key in cls.__dataclass_fields__:
                    if key in data:
                        setattr(cfg, key, data[key])

        cfg.providers = merge_providers(cfg.providers)
        if not isinstance(cfg.custom_themes, list):
            cfg.custom_themes = []

        env = os.environ
        base_url = env.get("TINYCODE_BASE_URL") or env.get("OPENAI_BASE_URL")
        if base_url:
            cfg.base_url = base_url
        api_key = env.get("TINYCODE_API_KEY") or env.get("OPENAI_API_KEY")
        if api_key:
            cfg.api_key = api_key
        if env.get("TINYCODE_MODEL"):
            cfg.model = env["TINYCODE_MODEL"]
        if env.get("TINYCODE_MAX_STEPS"):
            try:
                cfg.max_steps = int(env["TINYCODE_MAX_STEPS"])
            except ValueError:
                pass
        if env.get("TINYCODE_NO_STREAM"):
            cfg.stream = False
        if env.get("TINYCODE_SHOW_REASONING"):
            cfg.show_reasoning = True
        if env.get("TINYCODE_NO_UPDATE_CHECK"):
            cfg.check_updates = False
        if env.get("TINYCODE_UPDATE_CHECK_HOURS"):
            try:
                cfg.update_check_hours = int(env["TINYCODE_UPDATE_CHECK_HOURS"])
            except ValueError:
                pass
        return cfg

    def config_path(self) -> Path:
        return Path(getattr(self, "_config_path", default_config_path()))

    def find_provider(self, name: str) -> dict | None:
        return find_provider(self.providers, name)

    def active_provider_dict(self) -> dict | None:
        return self.find_provider(self.active_provider)

    def apply_provider(self, provider: dict, api_key: str | None = None) -> None:
        self.active_provider = str(provider.get("name", ""))
        if provider.get("base_url"):
            self.base_url = provider["base_url"]
        if provider.get("model"):
            self.model = provider["model"]
        try:
            self.max_tokens = max(0, int(provider.get("max_tokens", 0) or 0))
        except (TypeError, ValueError):
            self.max_tokens = 0
        env_name = provider.get("api_key_env") or ""
        if api_key is None:
            key = provider.get("api_key") or (os.environ.get(env_name, "") if env_name else "")
        else:
            key = api_key
        self.api_key = key or ""
        if self.api_key:
            provider["api_key"] = self.api_key

    def save(self, path: str | None = None) -> Path:
        target = Path(path) if path else self.config_path()
        data = {key: getattr(self, key) for key in self.__dataclass_fields__}
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_text(json.dumps(data, indent=2) + "\n")
        try:
            os.chmod(target.parent, 0o700)
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, target)
        return target
