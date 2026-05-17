"""
TARS Agent — Session Memory Tests

Tests for:
- HistoryEntry creation
- Session lifecycle (create, add, metadata)
- SessionManager persistence (save, load, list, delete)
"""

from __future__ import annotations

import json
from pathlib import Path

from tars.session import HistoryEntry, Session, SessionManager


# ---------------------------------------------------------------------------
# HistoryEntry Tests
# ---------------------------------------------------------------------------

class TestHistoryEntry:
    """Test HistoryEntry creation."""

    def test_now_creates_entry(self):
        entry = HistoryEntry.now("user", "Hello!")
        assert entry.role == "user"
        assert entry.content == "Hello!"
        assert entry.timestamp != ""

    def test_now_with_tool(self):
        entry = HistoryEntry.now(
            "tool", "Executed command",
            tool_name="run_command",
            tool_result="OK",
        )
        assert entry.tool_name == "run_command"
        assert entry.tool_result == "OK"

    def test_timestamp_is_iso_format(self):
        entry = HistoryEntry.now("tars", "Response")
        # Should contain T separator for ISO format
        assert "T" in entry.timestamp


# ---------------------------------------------------------------------------
# Session Tests
# ---------------------------------------------------------------------------

class TestSession:
    """Test Session dataclass."""

    def test_auto_generates_id(self):
        session = Session()
        assert session.session_id.startswith("tars_")

    def test_auto_generates_timestamps(self):
        session = Session()
        assert session.created_at != ""
        assert session.updated_at != ""

    def test_add_entry(self):
        session = Session()
        entry = HistoryEntry.now("user", "Test message")
        session.add_entry(entry)
        assert session.message_count == 1

    def test_add_multiple_entries(self):
        session = Session()
        for i in range(5):
            session.add_entry(HistoryEntry.now("user", f"Message {i}"))
        assert session.message_count == 5

    def test_add_command(self):
        session = Session()
        session.add_command("ls -la")
        assert "ls -la" in session.command_history

    def test_message_count(self):
        session = Session()
        assert session.message_count == 0
        session.add_entry(HistoryEntry.now("user", "Hello"))
        assert session.message_count == 1

    def test_duration_label_seconds(self):
        session = Session()
        # Same timestamps → 0s
        label = session.duration_label
        assert "s" in label

    def test_history_stored_as_dicts(self):
        session = Session()
        session.add_entry(HistoryEntry.now("user", "Hello"))
        assert isinstance(session.history[0], dict)
        assert session.history[0]["role"] == "user"

    def test_metadata(self):
        session = Session(metadata={"source": "console"})
        assert session.metadata["source"] == "console"


# ---------------------------------------------------------------------------
# SessionManager Tests
# ---------------------------------------------------------------------------

class TestSessionManager:
    """Test session persistence."""

    def test_create_session(self, tmp_path):
        manager = SessionManager(tmp_path / "sessions")
        session = manager.create_session()
        assert session.session_id.startswith("tars_")

    def test_save_and_load(self, tmp_path):
        manager = SessionManager(tmp_path / "sessions")
        session = manager.create_session()
        session.add_entry(HistoryEntry.now("user", "Hello TARS"))
        session.add_entry(HistoryEntry.now("tars", "Hello, I read you."))
        manager.save_session(session)

        loaded = manager.load_session(session.session_id)
        assert loaded is not None
        assert loaded.message_count == 2
        assert loaded.history[0]["content"] == "Hello TARS"

    def test_load_nonexistent_returns_none(self, tmp_path):
        manager = SessionManager(tmp_path / "sessions")
        result = manager.load_session("nonexistent_id")
        assert result is None

    def test_load_corrupt_returns_none(self, tmp_path):
        manager = SessionManager(tmp_path / "sessions")
        corrupt_file = manager.session_dir / "tars_corrupt.json"
        corrupt_file.write_text("NOT JSON", encoding="utf-8")
        result = manager.load_session("tars_corrupt")
        assert result is None

    def test_list_sessions(self, tmp_path):
        manager = SessionManager(tmp_path / "sessions")
        for _ in range(3):
            session = manager.create_session()
            session.add_entry(HistoryEntry.now("user", "Hi"))
            manager.save_session(session)

        sessions = manager.list_sessions()
        assert len(sessions) == 3
        assert all("session_id" in s for s in sessions)
        assert all("message_count" in s for s in sessions)

    def test_list_sessions_limit(self, tmp_path):
        manager = SessionManager(tmp_path / "sessions")
        for _ in range(5):
            session = manager.create_session()
            manager.save_session(session)

        sessions = manager.list_sessions(limit=2)
        assert len(sessions) == 2

    def test_delete_session(self, tmp_path):
        manager = SessionManager(tmp_path / "sessions")
        session = manager.create_session()
        manager.save_session(session)

        assert manager.delete_session(session.session_id) is True
        assert manager.load_session(session.session_id) is None

    def test_delete_nonexistent(self, tmp_path):
        manager = SessionManager(tmp_path / "sessions")
        assert manager.delete_session("ghost") is False

    def test_session_dir_created(self, tmp_path):
        session_dir = tmp_path / "deep" / "nested" / "sessions"
        manager = SessionManager(session_dir)
        assert session_dir.exists()

    def test_save_with_commands(self, tmp_path):
        manager = SessionManager(tmp_path / "sessions")
        session = manager.create_session()
        session.add_command("dir /w")
        session.add_command("git status")
        manager.save_session(session)

        loaded = manager.load_session(session.session_id)
        assert loaded is not None
        assert loaded.command_history == ["dir /w", "git status"]

    def test_list_includes_command_count(self, tmp_path):
        manager = SessionManager(tmp_path / "sessions")
        session = manager.create_session()
        session.add_command("echo hello")
        manager.save_session(session)

        sessions = manager.list_sessions()
        assert sessions[0]["commands"] == 1
