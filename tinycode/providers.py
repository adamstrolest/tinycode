from __future__ import annotations

DEFAULT_PROVIDERS = [
    {
        "name": "NVIDIA NIM",
        "base_url": "https://integrate.api.nvidia.com/v1",
        "api_key": "",
        "api_key_env": "NVIDIA_API_KEY",
        "model": "moonshotai/kimi-k3.1-pro",
    },
    {
        "name": "Token Harbor (free)",
        "base_url": "https://tokenharbor.ai/v1",
        "api_key": "",
        "api_key_env": "TOKENHARBOR_API_KEY",
        "model": "deepseek-v4.1-flash:free",
    },
    {
        "name": "DeepSeek",
        "base_url": "https://api.deepseek.com/v1",
        "api_key": "",
        "api_key_env": "DEEPSEEK_API_KEY",
        "model": "deepseek-flash",
    },
    {
        "name": "OpenAI",
        "base_url": "https://api.openai.com/v1",
        "api_key": "",
        "api_key_env": "OPENAI_API_KEY",
        "model": "gpt-4.1-mini",
    },
    {
        "name": "OpenRouter",
        "base_url": "https://openrouter.ai/api/v1",
        "api_key": "",
        "api_key_env": "OPENROUTER_API_KEY",
        "model": "deepseek/deepseek-v4.1-flash-1017",
    },
    {
        "name": "Ollama (local)",
        "base_url": "http://localhost:11434/v1",
        "api_key": "",
        "api_key_env": "",
        "model": "llama3.1",
    },
    {
        "name": "LM Studio (local)",
        "base_url": "http://localhost:1234/v1",
        "api_key": "",
        "api_key_env": "",
        "model": "local-model",
    },
]


def find_provider(providers: list, name: str) -> dict | None:
    if not name:
        return None
    lowered = name.lower()
    for provider in providers:
        if str(provider.get("name", "")).lower() == lowered:
            return provider
    return None
