"""
TARS Agent — Session Memory & Context Persistence

Saves and loads conversation sessions so TARS can recall past interactions.
Each session stores messages, tool usage history, and metadata.

Sessions are stored as timestamped JSON files in the sessions directory.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional
from datetime import datetime, timezone

logger = logging.getLogger("tars.session")


# ---------------------------------------------------------------------------
# Data Structures
# ---------------------------------------------------------------------------

@dataclass
class HistoryEntry:
    """A single interaction record."""

    timestamp: str
    role: str        # "user", "tars", "system", "tool"
    content: str
    tool_name: Optional[str] = None
    tool_result: Optional[str] = None

    @staticmethod
    def now(role: str, content: str, **kwargs) -> "HistoryEntry":
        """Create an entry timestamped to now."""
        return HistoryEntry(
            timestamp=datetime.now(timezone.utc).isoformat(),
            role=role,
            content=content,
            **kwargs,
        )


@dataclass
class Session:
    """A TARS conversation session.

    Attributes:
        session_id: Unique session identifier (timestamp-based).
        created_at: ISO timestamp of session creation.
        updated_at: ISO timestamp of last update.
        history: Ordered list of conversation entries.
        metadata: Arbitrary key-value metadata.
        command_history: List of commands executed in this session.
    """

    session_id: str = ""
    created_at: str = ""
    updated_at: str = ""
    history: list[dict] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)
    command_history: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        import random
        import string
        now = datetime.now(timezone.utc).isoformat()
        if not self.session_id:
            suffix = "".join(random.choices(string.ascii_lowercase + string.digits, k=6))
            self.session_id = f"tars_{int(time.time())}_{suffix}"
        if not self.created_at:
            self.created_at = now
        if not self.updated_at:
            self.updated_at = now

    def add_entry(self, entry: HistoryEntry) -> None:
        """Add a history entry to the session."""
        self.history.append(asdict(entry))
        self.updated_at = datetime.now(timezone.utc).isoformat()

    def add_command(self, command: str) -> None:
        """Record a command in the session history."""
        self.command_history.append(command)
        self.updated_at = datetime.now(timezone.utc).isoformat()

    @property
    def message_count(self) -> int:
        """Number of history entries."""
        return len(self.history)

    @property
    def duration_label(self) -> str:
        """Human-readable session duration."""
        try:
            start = datetime.fromisoformat(self.created_at)
            end = datetime.fromisoformat(self.updated_at)
            delta = end - start
            seconds = int(delta.total_seconds())
            if seconds < 60:
                return f"{seconds}s"
            elif seconds < 3600:
                return f"{seconds // 60}m {seconds % 60}s"
            else:
                return f"{seconds // 3600}h {(seconds % 3600) // 60}m"
        except (ValueError, TypeError):
            return "unknown"


# ---------------------------------------------------------------------------
# Session Manager
# ---------------------------------------------------------------------------

class SessionManager:
    """Manages session persistence on disk.

    Usage::

        manager = SessionManager(Path("~/.tars/sessions"))
        session = manager.create_session()
        session.add_entry(HistoryEntry.now("user", "Hello TARS"))
        manager.save_session(session)

        # Later...
        sessions = manager.list_sessions()
        loaded = manager.load_session(sessions[0])
    """

    def __init__(self, session_dir: Path) -> None:
        self._dir = Path(session_dir)
        self._dir.mkdir(parents=True, exist_ok=True)

    @property
    def session_dir(self) -> Path:
        """The directory where sessions are stored."""
        return self._dir

    def create_session(self, metadata: Optional[dict] = None) -> Session:
        """Create a new session."""
        session = Session(metadata=metadata or {})
        logger.info("Created session %s", session.session_id)
        return session

    def save_session(self, session: Session) -> Path:
        """Save a session to disk.

        Returns the path of the saved file.
        """
        session.updated_at = datetime.now(timezone.utc).isoformat()
        filepath = self._dir / f"{session.session_id}.json"
        filepath.write_text(
            json.dumps(asdict(session), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        logger.info("Saved session %s (%d entries)", session.session_id, session.message_count)
        return filepath

    def load_session(self, session_id: str) -> Optional[Session]:
        """Load a session from disk by ID.

        Returns None if the session file doesn't exist or is invalid.
        """
        filepath = self._dir / f"{session_id}.json"
        if not filepath.exists():
            logger.warning("Session file not found: %s", filepath)
            return None

        try:
            data = json.loads(filepath.read_text(encoding="utf-8"))
            session = Session(**data)
            logger.info("Loaded session %s (%d entries)", session.session_id, session.message_count)
            return session
        except (json.JSONDecodeError, TypeError) as e:
            logger.error("Failed to load session %s: %s", session_id, e)
            return None

    def list_sessions(self, limit: int = 20) -> list[dict]:
        """List recent sessions with metadata.

        Returns a list of dicts with session_id, created_at, message_count.
        """
        sessions = []
        for filepath in sorted(self._dir.glob("tars_*.json"), reverse=True):
            try:
                data = json.loads(filepath.read_text(encoding="utf-8"))
                sessions.append({
                    "session_id": data.get("session_id", filepath.stem),
                    "created_at": data.get("created_at", ""),
                    "message_count": len(data.get("history", [])),
                    "commands": len(data.get("command_history", [])),
                })
            except (json.JSONDecodeError, KeyError):
                continue

            if len(sessions) >= limit:
                break

        return sessions

    def delete_session(self, session_id: str) -> bool:
        """Delete a session file. Returns True if deleted."""
        filepath = self._dir / f"{session_id}.json"
        if filepath.exists():
            filepath.unlink()
            logger.info("Deleted session %s", session_id)
            return True
        return False
