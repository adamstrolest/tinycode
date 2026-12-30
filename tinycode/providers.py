from __future__ import annotations

DEFAULT_PROVIDERS = [
    {
        "name": "Token Harbor (free)",
        "base_url": "https://tokenharbor.ai/v1",
        "api_key": "",
        "api_key_env": "TOKENHARBOR_API_KEY",
        "model": "deepseek-v4.1-flash:free",
        "max_tokens": 4096,
    },
    {
        "name": "Groq (free)",
        "base_url": "https://api.groq.com/openai/v1",
        "api_key": "",
        "api_key_env": "GROQ_API_KEY",
        "model": "llama-3.3-70b-versatile",
        "max_tokens": 4096,
    },
    {
        "name": "Google Gemini (free)",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "api_key": "",
        "api_key_env": "GEMINI_API_KEY",
        "model": "gemini-2.5-flash",
        "max_tokens": 8192,
    },
    {
        "name": "Mistral (free)",
        "base_url": "https://api.mistral.ai/v1",
        "api_key": "",
        "api_key_env": "MISTRAL_API_KEY",
        "model": "mistral-small-latest",
        "max_tokens": 4096,
    },
    {
        "name": "Cerebras (free)",
        "base_url": "https://api.cerebras.ai/v1",
        "api_key": "",
        "api_key_env": "CEREBRAS_API_KEY",
        "model": "llama-3.3-70b",
        "max_tokens": 8192,
    },
    {
        "name": "SambaNova (free)",
        "base_url": "https://api.sambanova.ai/v1",
        "api_key": "",
        "api_key_env": "SAMBANOVA_API_KEY",
        "model": "Meta-Llama-3.3-70B-Instruct",
        "max_tokens": 4096,
    },
    {
        "name": "GitHub Models (free)",
        "base_url": "https://models.inference.ai.azure.com",
        "api_key": "",
        "api_key_env": "GITHUB_TOKEN",
        "model": "gpt-4o-mini",
        "max_tokens": 4096,
    },
    {
        "name": "Together (free)",
        "base_url": "https://api.together.xyz/v1",
        "api_key": "",
        "api_key_env": "TOGETHER_API_KEY",
        "model": "meta-llama/Llama-3.3-70B-Instruct-Turbo-Free",
        "max_tokens": 4096,
    },
    {
        "name": "OpenRouter",
        "base_url": "https://openrouter.ai/api/v1",
        "api_key": "",
        "api_key_env": "OPENROUTER_API_KEY",
        "model": "deepseek/deepseek-v4.1-flash-1017",
        "max_tokens": 4096,
    },
    {
        "name": "NVIDIA NIM",
        "base_url": "https://integrate.api.nvidia.com/v1",
        "api_key": "",
        "api_key_env": "NVIDIA_API_KEY",
        "model": "moonshotai/kimi-k3.1-pro",
        "max_tokens": 4096,
    },
    {
        "name": "DeepSeek",
        "base_url": "https://api.deepseek.com/v1",
        "api_key": "",
        "api_key_env": "DEEPSEEK_API_KEY",
        "model": "deepseek-flash",
        "max_tokens": 0,
    },
    {
        "name": "OpenAI",
        "base_url": "https://api.openai.com/v1",
        "api_key": "",
        "api_key_env": "OPENAI_API_KEY",
        "model": "gpt-4.1-mini",
        "max_tokens": 0,
    },
    {
        "name": "Anthropic (Claude)",
        "base_url": "https://api.anthropic.com/v1",
        "api_key": "",
        "api_key_env": "ANTHROPIC_API_KEY",
        "model": "claude-sonnet-5",
        "max_tokens": 0,
    },
    {
        "name": "Qwen (free quota)",
        "base_url": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
        "api_key": "",
        "api_key_env": "DASHSCOPE_API_KEY",
        "model": "qwen-plus",
        "max_tokens": 4096,
    },
    {
        "name": "Ollama (local)",
        "base_url": "http://localhost:11434/v1",
        "api_key": "",
        "api_key_env": "",
        "model": "llama3.1",
        "max_tokens": 0,
    },
    {
        "name": "LM Studio (local)",
        "base_url": "http://localhost:1234/v1",
        "api_key": "",
        "api_key_env": "",
        "model": "local-model",
        "max_tokens": 0,
    },
    {
        "name": "Custom (OpenAI-compatible)",
        "base_url": "",
        "api_key": "",
        "api_key_env": "",
        "model": "",
        "max_tokens": 0,
        "custom": True,
    },
]


def merge_providers(existing: list) -> list[dict]:
    defaults = [dict(provider) for provider in DEFAULT_PROVIDERS]
    if not isinstance(existing, list) or not existing:
        return defaults
    old = [dict(item) for item in existing if isinstance(item, dict)]
    used: set[int] = set()
    merged: list[dict] = []
    for default in defaults:
        item = dict(default)
        if default.get("custom"):
            match = next(
                (index for index, provider in enumerate(old) if provider.get("custom") and index not in used),
                None,
            )
        else:
            key = str(default.get("name", "")).lower()
            match = next(
                (
                    index
                    for index, provider in enumerate(old)
                    if index not in used and str(provider.get("name", "")).lower() == key
                ),
                None,
            )
        if match is not None:
            item.update(old[match])
            used.add(match)
        merged.append(item)
    for index, provider in enumerate(old):
        if index not in used:
            merged.append(provider)
    return merged


def find_provider(providers: list, name: str) -> dict | None:
    if not name:
        return None
    lowered = name.lower()
    for provider in providers:
        if str(provider.get("name", "")).lower() == lowered:
            return provider
    return None
