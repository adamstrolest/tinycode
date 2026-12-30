from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from . import __version__

REPO = "adamstrolest/tinycode"
API_ROOT = f"https://api.github.com/repos/{REPO}"
CACHE_VERSION = 1


@dataclass
class UpdateStatus:
    available: bool = False
    local: str | None = None
    latest: str | None = None
    date: str = ""
    summary: str = ""
    url: str = ""
    status: str = ""
    ahead: int = 0
    behind: int = 0
    error: str = ""
    cached: bool = False

    @property
    def local_short(self) -> str:
        return (self.local or "")[:7]

    @property
    def latest_short(self) -> str:
        return (self.latest or "")[:7]


def cache_path() -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "tinycode" / "update.json"


def _repo_root() -> Path | None:
    root = Path(__file__).resolve().parent.parent
    if not (root / ".git").exists():
        return None
    try:
        pyproject = (root / "pyproject.toml").read_text()
    except OSError:
        return None
    if 'name = "tinycode"' not in pyproject and "name = 'tinycode'" not in pyproject:
        return None
    return root


def local_commit() -> str | None:
    root = _repo_root()
    if root is None:
        return None
    git = shutil.which("git")
    if git:
        try:
            proc = subprocess.run(
                [git, "-C", str(root), "rev-parse", "HEAD"],
                capture_output=True,
                text=True,
                timeout=3,
            )
        except (OSError, subprocess.TimeoutExpired):
            proc = None
        if proc is not None and proc.returncode == 0:
            sha = proc.stdout.strip()
            if len(sha) >= 7:
                return sha
    return _read_git_head(root)


def _read_git_head(root: Path) -> str | None:
    dotgit = root / ".git"
    if dotgit.is_file():
        try:
            text = dotgit.read_text().strip()
        except OSError:
            return None
        if not text.startswith("gitdir: "):
            return None
        target = Path(text[8:].strip())
        dotgit = target if target.is_absolute() else (root / target).resolve()
    try:
        head = (dotgit / "HEAD").read_text().strip()
    except OSError:
        return None
    if not head.startswith("ref: "):
        return head if len(head) >= 7 else None
    ref = head[5:].strip()
    try:
        value = (dotgit / ref).read_text().strip()
    except OSError:
        value = ""
    if len(value) >= 7:
        return value
    try:
        packed = (dotgit / "packed-refs").read_text()
    except OSError:
        return None
    for line in packed.splitlines():
        if line.endswith(f" {ref}"):
            sha = line.split()[0]
            return sha if len(sha) >= 7 else None
    return None


def _api_request(path: str, timeout: float = 6) -> dict:
    headers = {
        "User-Agent": f"tinycode/{__version__}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = os.environ.get("TINYCODE_GITHUB_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(API_ROOT + path, headers=headers)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = json.load(response)
    if not isinstance(data, dict):
        raise ValueError("unexpected GitHub response")
    return data


def _fetch_latest() -> dict:
    data = _api_request("/commits/main")
    sha = str(data.get("sha") or "").strip()
    if len(sha) < 7:
        raise ValueError("latest commit missing from GitHub response")
    commit = data.get("commit") or {}
    committer = commit.get("committer") or commit.get("author") or {}
    message = str(commit.get("message") or "").strip()
    summary = message.splitlines()[0] if message else ""
    if len(summary) > 80:
        summary = summary[:77] + "..."
    return {
        "sha": sha,
        "date": str(committer.get("date") or "")[:10],
        "summary": summary,
        "url": str(data.get("html_url") or f"https://github.com/{REPO}/commit/{sha}"),
    }


def _compare(local: str, latest: str) -> tuple[str, int, int]:
    if local == latest:
        return "identical", 0, 0
    try:
        data = _api_request(f"/compare/{local}...main?per_page=1")
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return "unpublished", 0, 0
        raise
    status = str(data.get("status") or "unknown")
    ahead = int(data.get("ahead_by") or 0)
    behind = int(data.get("behind_by") or 0)
    return status, ahead, behind


def _error_text(exc: Exception) -> str:
    if isinstance(exc, urllib.error.HTTPError):
        if exc.code in (403, 429):
            return "GitHub rate limit reached; try again later"
        return f"GitHub HTTP {exc.code}"
    if isinstance(exc, urllib.error.URLError):
        return f"network error: {exc.reason}"
    return str(exc) or exc.__class__.__name__


def _fresh(cache: dict, interval_hours: float) -> bool:
    try:
        checked = float(cache.get("checked_at") or 0)
    except (TypeError, ValueError):
        return False
    return time.time() - checked < max(0.0, interval_hours) * 3600


def _read_cache() -> dict | None:
    try:
        data = json.loads(cache_path().read_text())
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict) or data.get("version") != CACHE_VERSION:
        return None
    return data


def _write_cache(status: UpdateStatus) -> None:
    data = {
        "version": CACHE_VERSION,
        "checked_at": time.time(),
        "available": status.available,
        "local": status.local,
        "latest": status.latest,
        "date": status.date,
        "summary": status.summary,
        "url": status.url,
        "status": status.status,
        "ahead": status.ahead,
        "behind": status.behind,
    }
    path = cache_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(data, indent=2) + "\n")
        os.replace(tmp, path)
    except OSError:
        pass


def _from_cache(data: dict) -> UpdateStatus:
    return UpdateStatus(
        available=bool(data.get("available")),
        local=data.get("local"),
        latest=data.get("latest"),
        date=str(data.get("date") or ""),
        summary=str(data.get("summary") or ""),
        url=str(data.get("url") or ""),
        status=str(data.get("status") or ""),
        ahead=int(data.get("ahead") or 0),
        behind=int(data.get("behind") or 0),
        cached=True,
    )


def check_for_update(force: bool = False, interval_hours: float = 24) -> UpdateStatus:
    try:
        interval_hours = float(interval_hours)
    except (TypeError, ValueError):
        interval_hours = 24
    local = local_commit()
    cache = _read_cache()
    if (
        not force
        and cache is not None
        and cache.get("local") == local
        and _fresh(cache, interval_hours)
    ):
        return _from_cache(cache)
    try:
        latest = _fetch_latest()
        if local is None:
            status_name, ahead, behind = "unknown", 0, 0
        else:
            status_name, ahead, behind = _compare(local, latest["sha"])
        status = UpdateStatus(
            available=status_name in ("behind", "diverged"),
            local=local,
            latest=latest["sha"],
            date=latest["date"],
            summary=latest["summary"],
            url=latest["url"],
            status=status_name,
            ahead=ahead,
            behind=behind,
        )
        _write_cache(status)
        return status
    except Exception as exc:
        if cache is not None and cache.get("local") == local:
            status = _from_cache(cache)
            status.error = _error_text(exc)
            return status
        return UpdateStatus(local=local, error=_error_text(exc))


def format_update(status: UpdateStatus) -> str:
    if status.available:
        head = f"update available: {status.latest_short}"
        if status.date:
            head += f" ({status.date})"
        if status.summary:
            head += f"  {status.summary}"
        if status.status == "behind" and status.behind:
            detail = f"{status.behind} commit(s) behind main"
        elif status.status == "diverged":
            detail = f"diverged from main ({status.ahead} ahead, {status.behind} behind)"
        else:
            detail = "new commits on main"
        lines = [head, f"  {detail}"]
        if status.status == "diverged":
            lines.append("  review the diff before pulling")
        else:
            lines.append("  update: git pull && ./setup.sh")
        if status.error:
            lines.append(f"  note: {status.error}")
        return "\n".join(lines)
    if status.error and not status.latest:
        return f"update check failed: {status.error}"
    if status.status == "identical":
        line = f"LightCode is up to date ({status.local_short or status.latest_short})"
    elif status.status == "ahead":
        line = f"local checkout is ahead of main ({status.local_short})"
    elif status.status == "unpublished":
        line = (
            f"local commit {status.local_short} is not on GitHub; "
            f"latest main is {status.latest_short}"
        )
    elif status.latest:
        line = f"latest main is {status.latest_short} ({status.date}); local commit unknown"
    else:
        line = "update check unavailable"
    if status.error:
        line += f"\n  note: {status.error}"
    return line
