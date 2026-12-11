from __future__ import annotations

import json
import os
import re
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

_ID_RE = re.compile(r"^[0-9A-Za-z._-]+$")


def sessions_dir() -> Path:
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "tinycode" / "sessions"


def _iso(moment: datetime) -> str:
    return (
        moment.astimezone(timezone.utc)
        .isoformat(timespec="microseconds")
        .replace("+00:00", "Z")
    )


def title_from_text(text: str, limit: int = 70) -> str:
    line = " ".join(text.strip().split())
    if len(line) <= limit:
        return line
    return line[: limit - 1].rstrip() + "…"


@dataclass
class Session:
    id: str
    title: str = ""
    created: str = ""
    updated: str = ""
    root: str = ""
    provider: str = ""
    model: str = ""
    read_only: bool = False
    messages: list = field(default_factory=list)

    def display_title(self) -> str:
        title = " ".join((self.title or "").split())
        return title or "(untitled)"

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Session":
        messages = data.get("messages")
        return cls(
            id=str(data.get("id", "")),
            title=str(data.get("title", "")),
            created=str(data.get("created", "")),
            updated=str(data.get("updated", "")),
            root=str(data.get("root", "")),
            provider=str(data.get("provider", "")),
            model=str(data.get("model", "")),
            read_only=bool(data.get("read_only", False)),
            messages=[m for m in messages if isinstance(m, dict)]
            if isinstance(messages, list)
            else [],
        )


def new_session(root: str | Path, provider: str = "", model: str = "") -> Session:
    moment = datetime.now(timezone.utc)
    session_id = moment.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    now = _iso(moment)
    return Session(
        id=session_id,
        created=now,
        updated=now,
        root=str(Path(root).resolve()),
        provider=provider,
        model=model,
    )


def _clean_id(value: str) -> str:
    value = str(value or "").strip()
    return value if _ID_RE.match(value) else ""


class SessionStore:
    def __init__(self, directory: str | Path | None = None) -> None:
        self.directory = Path(directory) if directory else sessions_dir()

    def _path(self, session_id: str) -> Path:
        return self.directory / f"{session_id}.json"

    def list(self, root: str | Path | None = None) -> list[Session]:
        try:
            paths = sorted(self.directory.glob("*.json"))
        except OSError:
            return []
        wanted = str(Path(root).resolve()) if root else ""
        sessions: list[Session] = []
        for path in paths:
            try:
                data = json.loads(path.read_text())
            except (OSError, json.JSONDecodeError):
                continue
            if not isinstance(data, dict):
                continue
            session = Session.from_dict(data)
            if not session.id:
                continue
            if wanted and session.root != wanted:
                continue
            sessions.append(session)
        sessions.sort(key=lambda session: (session.updated, session.id), reverse=True)
        return sessions

    def load(self, session_id: str, root: str | Path | None = None) -> Session | None:
        sid = _clean_id(session_id)
        if not sid:
            return None
        try:
            data = json.loads(self._path(sid).read_text())
        except (OSError, json.JSONDecodeError):
            return None
        if not isinstance(data, dict):
            return None
        session = Session.from_dict(data)
        if not session.id:
            return None
        if root and session.root != str(Path(root).resolve()):
            return None
        return session

    def resolve(self, token: str, root: str | Path | None = None) -> Session | None:
        token = str(token or "").strip()
        if not token:
            return None
        sessions = self.list(root=root)
        for session in sessions:
            if session.id == token:
                return session
        matches = [session for session in sessions if session.id.startswith(token)]
        return matches[0] if len(matches) == 1 else None

    def save(self, session: Session) -> Path:
        if not session.id or not _clean_id(session.id):
            raise ValueError("invalid session id")
        self.directory.mkdir(parents=True, exist_ok=True)
        session.updated = _iso(datetime.now(timezone.utc))
        target = self._path(session.id)
        tmp = target.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(session.to_dict(), indent=2) + "\n")
        try:
            os.chmod(self.directory, 0o700)
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, target)
        return target

    def delete(self, session_id: str) -> bool:
        sid = _clean_id(session_id)
        if not sid:
            return False
        try:
            self._path(sid).unlink()
        except OSError:
            return False
        return True
