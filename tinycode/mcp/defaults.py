from __future__ import annotations

import importlib.util
import shutil
import sys
from pathlib import Path


def bundled_ddg_argv() -> list[str]:
    return [sys.executable, "-m", "tinycode.mcp.ddg_server"]


def ddgr_available() -> bool:
    script = Path(sys.executable).with_name("ddgr")
    if script.exists():
        return True
    return shutil.which("ddgr") is not None


def is_32bit() -> bool:
    return sys.maxsize <= 2**32


def standard_ddg_argv() -> list[str]:
    if is_32bit():
        return bundled_ddg_argv()
    script = Path(sys.executable).with_name("duckduckgo-mcp-server")
    if script.exists():
        return [str(script)]
    if importlib.util.find_spec("duckduckgo_mcp_server") is not None:
        return [sys.executable, "-c", "from duckduckgo_mcp_server.server import main; main()"]
    if ddgr_available():
        return bundled_ddg_argv()
    if sys.maxsize > 2**32:
        uvx = shutil.which("uvx")
        if uvx:
            return [uvx, "duckduckgo-mcp-server"]
    return bundled_ddg_argv()


def standard_ddg_env() -> dict:
    if is_32bit():
        if ddgr_available():
            return {"TINYCODE_DDG_BACKEND": "ddgr"}
        return {}
    if importlib.util.find_spec("curl_cffi") is not None:
        return {"DDG_SEARCH_BACKEND": "curl"}
    return {}


def default_mcp_servers() -> list[dict]:
    return [
        {
            "name": "ddg-search",
            "argv": standard_ddg_argv(),
            "env": standard_ddg_env(),
        }
    ]
