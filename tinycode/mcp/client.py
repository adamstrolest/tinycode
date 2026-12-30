from __future__ import annotations

import json
import os
import re
import subprocess
import threading


class MCPError(Exception):
    pass


class MCPClient:
    def __init__(self, name: str, command: str, args: list | None = None, env: dict | None = None) -> None:
        self.name = name
        self.command = command
        self.args = list(args or [])
        self.env = dict(env or {})
        self.proc: subprocess.Popen | None = None
        self.tools: list[dict] = []
        self._id = 0
        self._lock = threading.Lock()

    def start(self) -> None:
        env = dict(os.environ)
        env.update(self.env)
        self.proc = subprocess.Popen(
            [self.command, *self.args],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            bufsize=1,
            env=env,
        )
        try:
            self._request(
                "initialize",
                {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "lightcode", "version": "0.1.0"},
                },
            )
            self._notify("notifications/initialized", {})
            result = self._request("tools/list", {})
            self.tools = result.get("tools", []) if isinstance(result, dict) else []
        except Exception:
            self.stop()
            raise

    def _send(self, obj: dict) -> None:
        if self.proc is None or self.proc.stdin is None:
            raise MCPError(f"{self.name}: server not started")
        self.proc.stdin.write(json.dumps(obj) + "\n")
        self.proc.stdin.flush()

    def _notify(self, method: str, params: dict) -> None:
        self._send({"jsonrpc": "2.0", "method": method, "params": params})

    def _request(self, method: str, params: dict):
        if self.proc is None or self.proc.stdout is None:
            raise MCPError(f"{self.name}: server not started")
        with self._lock:
            self._id += 1
            request_id = self._id
            self._send(
                {
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "method": method,
                    "params": params,
                }
            )
            while True:
                line = self.proc.stdout.readline()
                if not line:
                    raise MCPError(f"{self.name}: server closed the connection")
                line = line.strip()
                if not line:
                    continue
                try:
                    message = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(message, dict):
                    continue
                if message.get("id") != request_id:
                    continue
                if message.get("error"):
                    raise MCPError(f"{self.name}: {message['error']}")
                return message.get("result", {})

    def call_tool(self, tool_name: str, arguments: dict):
        return self._request("tools/call", {"name": tool_name, "arguments": arguments})

    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def stop(self) -> None:
        if self.proc is None:
            return
        if self.proc.stdin is not None:
            try:
                self.proc.stdin.close()
            except OSError:
                pass
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.proc.kill()


class MCPManager:
    def __init__(self) -> None:
        self.clients: list[MCPClient] = []
        self.tools: list[dict] = []
        self.errors: list[str] = []
        self._routes: dict[str, tuple[MCPClient, str]] = {}

    def add(self, name: str, command: str, args: list | None = None, env: dict | None = None) -> None:
        self.clients.append(MCPClient(name, command, args, env))

    def start_all(self) -> None:
        for client in self.clients:
            try:
                client.start()
            except Exception as exc:
                self.errors.append(f"{client.name}: {exc}")
                continue
            for tool in client.tools:
                exposed = _sanitize(f"{client.name}__{tool.get('name', 'tool')}")
                self._routes[exposed] = (client, tool.get("name", "tool"))
                schema = tool.get("inputSchema") or {"type": "object", "properties": {}}
                self.tools.append(
                    {
                        "type": "function",
                        "function": {
                            "name": exposed,
                            "description": tool.get("description", ""),
                            "parameters": schema,
                        },
                    }
                )

    def schemas(self) -> list:
        return self.tools

    def owns(self, name: str) -> bool:
        return name in self._routes

    def call(self, name: str, arguments: dict) -> str:
        client, original = self._routes[name]
        try:
            result = client.call_tool(original, arguments)
        except Exception as exc:
            return f"error: {exc}"
        return _stringify(result)

    def status(self) -> list[tuple[str, bool, int]]:
        return [(c.name, c.alive(), len(c.tools)) for c in self.clients]

    def stop_all(self) -> None:
        for client in self.clients:
            client.stop()


def _sanitize(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_]", "_", name)


def _stringify(result) -> str:
    if isinstance(result, dict):
        content = result.get("content")
        if isinstance(content, list):
            parts = []
            for item in content:
                if isinstance(item, dict) and item.get("type") == "text":
                    parts.append(str(item.get("text", "")))
                elif isinstance(item, dict):
                    parts.append(json.dumps(item))
            text = "\n".join(p for p in parts if p)
            if result.get("isError"):
                return f"error: {text}"
            return text or "(empty result)"
        return json.dumps(result)
    return str(result)
