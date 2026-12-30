from __future__ import annotations

import fnmatch
import os
import re
import subprocess
from pathlib import Path
from typing import Callable

MAX_READ_LINES = 4000
MAX_OUTPUT_CHARS = 60_000
MAX_GREP_FILES = 1000
MAX_LIST_ENTRIES = 1000
WRITE_TOOL_NAMES = {"write_file", "edit_file", "run_shell"}

SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a text file from the workspace. Returns numbered lines. Use offset/limit for large files.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "File path relative to the workspace root"},
                    "offset": {"type": "integer", "description": "1-based first line to read"},
                    "limit": {"type": "integer", "description": "Maximum number of lines to read"},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Create or overwrite a file with the given content.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_file",
            "description": "Replace an exact string in a file. Fails if old_string is missing or ambiguous.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "old_string": {"type": "string"},
                    "new_string": {"type": "string"},
                    "replace_all": {"type": "boolean"},
                },
                "required": ["path", "old_string", "new_string"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_dir",
            "description": "List files and directories under a path in the workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Directory path, defaults to the workspace root"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "grep",
            "description": "Search file contents with a regular expression, recursively by default.",
            "parameters": {
                "type": "object",
                "properties": {
                    "pattern": {"type": "string", "description": "Python regular expression"},
                    "path": {"type": "string", "description": "File or directory to search"},
                    "include": {"type": "string", "description": "Glob to filter file names, e.g. '*.py'"},
                    "max_matches": {"type": "integer"},
                },
                "required": ["pattern"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_shell",
            "description": "Run a shell command in the workspace root and return combined stdout/stderr.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string"},
                    "timeout": {"type": "integer", "description": "Seconds before the command is killed"},
                },
                "required": ["command"],
            },
        },
    },
]


class Tools:
    def __init__(
        self,
        root: str | os.PathLike,
        approve_shell: bool = False,
        read_only: bool = False,
        allow_outside_root: bool = False,
        confirm_outside_root: bool = True,
    ) -> None:
        self.root = Path(root).resolve()
        self.approve_shell = approve_shell
        self.read_only = read_only
        self.allow_outside_root = allow_outside_root
        self.confirm_outside_root = confirm_outside_root
        self.outside_confirm: Callable[[str, Path], bool] | None = None
        self._handlers = {
            "read_file": self.read_file,
            "write_file": self.write_file,
            "edit_file": self.edit_file,
            "list_dir": self.list_dir,
            "grep": self.grep,
            "run_shell": self.run_shell,
        }

    @property
    def schemas(self) -> list:
        if not self.read_only:
            return SCHEMAS
        return [s for s in SCHEMAS if s["function"]["name"] not in WRITE_TOOL_NAMES]

    def call(self, name: str, args: dict) -> str:
        if self.read_only and name in WRITE_TOOL_NAMES:
            return f"error: '{name}' is disabled in chat (read-only) mode"
        handler = self._handlers.get(name)
        if not handler:
            return f"error: unknown tool '{name}'"
        try:
            return handler(args or {})
        except KeyError as exc:
            return f"error: missing argument {exc}"
        except Exception as exc:
            return f"error: {exc}"

    def _resolve(self, raw: str, action: str = "access") -> Path:
        candidate = Path(raw)
        path = candidate.resolve() if candidate.is_absolute() else (self.root / candidate).resolve()
        try:
            path.relative_to(self.root)
        except ValueError:
            if not self.allow_outside_root:
                raise ValueError(
                    f"path escapes workspace: {raw} "
                    "(outside access is disabled; enable it with /outside or allow_outside_root)"
                )
            if self.confirm_outside_root:
                if self.outside_confirm is None:
                    raise PermissionError(
                        f"{action} denied outside workspace: {path} "
                        "(no permission prompt is available)"
                    )
                if not self.outside_confirm(action, path):
                    raise PermissionError(f"{action} denied outside workspace: {path}")
        return path

    def _label(self, path: Path) -> str:
        try:
            return str(path.relative_to(self.root))
        except ValueError:
            return str(path)

    def read_file(self, args: dict) -> str:
        path = self._resolve(args["path"], "read")
        if not path.exists():
            return f"error: no such file: {args['path']}"
        if path.is_dir():
            return f"error: is a directory: {args['path']}"
        offset = max(1, int(args.get("offset", 1)))
        limit = min(MAX_READ_LINES, max(1, int(args.get("limit", 2000))))
        lines = path.read_text(errors="replace").splitlines()
        total = len(lines)
        window = lines[offset - 1 : offset - 1 + limit]
        numbered = "\n".join(f"{i + offset:6d}\t{line}" for i, line in enumerate(window))
        try:
            label = path.relative_to(self.root)
        except ValueError:
            label = path
        out = f"# {label} ({total} lines)\n{numbered}"
        remaining = total - (offset - 1 + len(window))
        if remaining > 0:
            out += f"\n... ({remaining} more lines)"
        return out

    def write_file(self, args: dict) -> str:
        path = self._resolve(args["path"], "write")
        content = args.get("content", "")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        return f"wrote {len(content)} bytes to {self._label(path)}"

    def edit_file(self, args: dict) -> str:
        path = self._resolve(args["path"], "edit")
        if not path.exists():
            return f"error: no such file: {args['path']}"
        old = args.get("old_string", "")
        new = args.get("new_string", "")
        if not old:
            return "error: old_string must not be empty"
        text = path.read_text()
        count = text.count(old)
        if count == 0:
            return "error: old_string not found in file"
        if count > 1 and not args.get("replace_all"):
            return (
                f"error: old_string appears {count} times; "
                "pass replace_all=true or include more surrounding context"
            )
        updated = text.replace(old, new) if args.get("replace_all") else text.replace(old, new, 1)
        path.write_text(updated)
        return f"edited {self._label(path)}"

    def list_dir(self, args: dict) -> str:
        path = self._resolve(args.get("path", "."), "list")
        if not path.is_dir():
            return f"error: not a directory: {args.get('path', '.')}"
        entries = sorted(path.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        lines = []
        for entry in entries[:MAX_LIST_ENTRIES]:
            if entry.is_dir():
                lines.append(f"{entry.name}/")
            else:
                try:
                    size = entry.stat().st_size
                except OSError:
                    size = 0
                lines.append(f"{entry.name} ({size} bytes)")
        return "\n".join(lines) or "(empty)"

    def _grep_path_allowed(self, candidate: Path) -> bool:
        try:
            resolved = candidate.resolve()
        except OSError:
            return False
        try:
            resolved.relative_to(self.root)
        except ValueError:
            return self.allow_outside_root and not self.confirm_outside_root
        return True

    def grep(self, args: dict) -> str:
        try:
            pattern = re.compile(args["pattern"])
        except re.error as exc:
            return f"error: invalid regex: {exc}"
        target = self._resolve(args.get("path", "."), "search")
        include = args.get("include")
        max_matches = max(1, int(args.get("max_matches", 200)))
        try:
            target.relative_to(self.root)
            target_inside = True
        except ValueError:
            target_inside = False

        files: list[Path] = []
        if target.is_file():
            files.append(target)
        else:
            for candidate in target.rglob("*"):
                if len(files) >= MAX_GREP_FILES:
                    break
                if not candidate.is_file():
                    continue
                if include and not fnmatch.fnmatch(candidate.name, include):
                    continue
                if target_inside and not self._grep_path_allowed(candidate):
                    continue
                files.append(candidate)

        results: list[str] = []
        for file_path in files:
            try:
                text = file_path.read_text(errors="replace")
            except OSError:
                continue
            for line_no, line in enumerate(text.splitlines(), 1):
                if pattern.search(line):
                    try:
                        label = file_path.relative_to(self.root)
                    except ValueError:
                        label = file_path
                    results.append(f"{label}:{line_no}: {line}")
                    if len(results) >= max_matches:
                        break
            if len(results) >= max_matches:
                break
        return "\n".join(results) or "(no matches)"

    def run_shell(self, args: dict) -> str:
        command = args["command"]
        timeout = max(1, int(args.get("timeout", 120)))
        try:
            proc = subprocess.run(
                command,
                shell=True,
                cwd=self.root,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return f"error: command timed out after {timeout}s"
        combined = proc.stdout or ""
        if proc.stderr:
            combined += ("\n" if combined else "") + proc.stderr
        combined = combined[-MAX_OUTPUT_CHARS:]
        status = "ok" if proc.returncode == 0 else f"exit {proc.returncode}"
        return f"[{status}]\n{combined}".rstrip()
