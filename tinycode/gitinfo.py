from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from pathlib import Path


def _run(args: list[str], cwd: str | Path) -> str | None:
    try:
        proc = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout


@dataclass
class GitInfo:
    is_repo: bool = False
    root: str = ""
    branch: str = ""
    changes: list[str] = field(default_factory=list)

    @property
    def dirty(self) -> int:
        return len(self.changes)


def read_git(cwd: str | Path) -> GitInfo:
    root = _run(["git", "rev-parse", "--show-toplevel"], cwd)
    if not root:
        return GitInfo(is_repo=False, root=str(Path(cwd).resolve()))
    root = root.strip()
    branch = (_run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd) or "").strip()
    status = _run(["git", "status", "--porcelain"], cwd) or ""
    changes = [line for line in status.splitlines() if line.strip()]
    return GitInfo(
        is_repo=True,
        root=root,
        branch=branch or "detached",
        changes=changes[:100],
    )
