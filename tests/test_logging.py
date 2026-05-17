"""
TARS Agent — Logging & Error Handling Tests

Tests for:
- Logging setup
- CommandHistory recording and search
- safe_execute error recovery
- TarsError structured errors
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from tars.logging import (
    setup_logging,
    CommandHistory,
    CommandRecord,
    TarsError,
    safe_execute,
)


# ---------------------------------------------------------------------------
# Logging Setup
# ---------------------------------------------------------------------------

class TestLoggingSetup:
    """Test logging initialization."""

    def test_setup_returns_logger(self):
        logger = setup_logging(level="WARNING")
        assert isinstance(logger, logging.Logger)
        assert logger.name == "tars"

    def test_logger_has_handlers(self):
        logger = setup_logging()
        assert len(logger.handlers) > 0


# ---------------------------------------------------------------------------
# CommandRecord
# ---------------------------------------------------------------------------

class TestCommandRecord:
    """Test CommandRecord dataclass."""

    def test_create_record(self):
        record = CommandRecord(
            timestamp="2026-01-01T00:00:00Z",
            command="ls -la",
            exit_code=0,
        )
        assert record.command == "ls -la"
        assert record.exit_code == 0
        assert record.approved is True

    def test_default_values(self):
        record = CommandRecord(timestamp="now", command="test")
        assert record.exit_code is None
        assert record.output_preview == ""
        assert record.error is None


# ---------------------------------------------------------------------------
# CommandHistory
# ---------------------------------------------------------------------------

class TestCommandHistory:
    """Test command history persistence."""

    def test_record_creates_file(self, tmp_path):
        history = CommandHistory(tmp_path / "history.jsonl")
        history.record("echo hello", exit_code=0)
        assert history.filepath.exists()

    def test_record_appends(self, tmp_path):
        history = CommandHistory(tmp_path / "history.jsonl")
        history.record("cmd1")
        history.record("cmd2")
        history.record("cmd3")
        assert history.total_count == 3

    def test_recent_returns_records(self, tmp_path):
        history = CommandHistory(tmp_path / "history.jsonl")
        history.record("first", exit_code=0)
        history.record("second", exit_code=1)

        recent = history.recent(10)
        assert len(recent) == 2
        assert recent[0].command == "first"
        assert recent[1].command == "second"

    def test_recent_limit(self, tmp_path):
        history = CommandHistory(tmp_path / "history.jsonl")
        for i in range(10):
            history.record(f"cmd_{i}")

        recent = history.recent(3)
        assert len(recent) == 3

    def test_search_finds_match(self, tmp_path):
        history = CommandHistory(tmp_path / "history.jsonl")
        history.record("git status")
        history.record("git log")
        history.record("echo hello")

        results = history.search("git")
        assert len(results) == 2

    def test_search_case_insensitive(self, tmp_path):
        history = CommandHistory(tmp_path / "history.jsonl")
        history.record("Git Status")

        results = history.search("git")
        assert len(results) == 1

    def test_search_no_results(self, tmp_path):
        history = CommandHistory(tmp_path / "history.jsonl")
        history.record("echo hello")

        results = history.search("nonexistent")
        assert len(results) == 0

    def test_empty_history_recent(self, tmp_path):
        history = CommandHistory(tmp_path / "empty.jsonl")
        assert history.recent() == []

    def test_empty_history_count(self, tmp_path):
        history = CommandHistory(tmp_path / "empty.jsonl")
        assert history.total_count == 0

    def test_output_preview_truncated(self, tmp_path):
        history = CommandHistory(tmp_path / "history.jsonl")
        long_output = "x" * 500
        history.record("cmd", output_preview=long_output)

        recent = history.recent(1)
        assert len(recent[0].output_preview) <= 200

    def test_trim_respects_max(self, tmp_path):
        history = CommandHistory(tmp_path / "history.jsonl", max_entries=5)
        for i in range(10):
            history.record(f"cmd_{i}")

        assert history.total_count <= 5

    def test_record_with_error(self, tmp_path):
        history = CommandHistory(tmp_path / "history.jsonl")
        history.record("bad_cmd", exit_code=1, error="Not found")

        recent = history.recent(1)
        assert recent[0].error == "Not found"

    def test_record_denied_command(self, tmp_path):
        history = CommandHistory(tmp_path / "history.jsonl")
        history.record("rm -rf /", approved=False)

        recent = history.recent(1)
        assert recent[0].approved is False


# ---------------------------------------------------------------------------
# TarsError
# ---------------------------------------------------------------------------

class TestTarsError:
    """Test structured error wrapper."""

    def test_create_error(self):
        err = TarsError(
            category="tool",
            message="Something broke",
        )
        assert err.category == "tool"
        assert err.recoverable is True

    def test_non_recoverable(self):
        err = TarsError(
            category="permission",
            message="Access denied",
            recoverable=False,
        )
        assert err.recoverable is False

    def test_with_suggestion(self):
        err = TarsError(
            category="api",
            message="Rate limited",
            suggestion="Wait 60 seconds",
        )
        assert err.suggestion == "Wait 60 seconds"


# ---------------------------------------------------------------------------
# safe_execute
# ---------------------------------------------------------------------------

class TestSafeExecute:
    """Test the safe_execute error handler."""

    def test_success_returns_result(self):
        result, error = safe_execute(lambda: 42)
        assert result == 42
        assert error is None

    def test_success_with_args(self):
        result, error = safe_execute(lambda x, y: x + y, 3, 7)
        assert result == 10
        assert error is None

    def test_exception_returns_fallback(self):
        def failing():
            raise ValueError("boom")

        result, error = safe_execute(failing, fallback="default")
        assert result == "default"
        assert error is not None
        assert "boom" in error.message

    def test_exception_error_category(self):
        def failing():
            raise RuntimeError("oops")

        _, error = safe_execute(failing, category="api")
        assert error is not None
        assert error.category == "api"

    def test_permission_error_handled(self):
        def denied():
            raise PermissionError("nope")

        _, error = safe_execute(denied)
        assert error is not None
        assert error.category == "permission"
        assert error.recoverable is False

    def test_file_not_found_handled(self):
        def missing():
            raise FileNotFoundError("gone")

        _, error = safe_execute(missing)
        assert error is not None
        assert error.category == "file"
        assert error.recoverable is True

    def test_timeout_handled(self):
        def slow():
            raise TimeoutError("too slow")

        _, error = safe_execute(slow)
        assert error is not None
        assert error.category == "timeout"

    def test_error_includes_traceback(self):
        def failing():
            raise ValueError("detailed error")

        _, error = safe_execute(failing)
        assert error is not None
        assert error.original_error is not None
        assert "ValueError" in error.original_error

    def test_fallback_default_none(self):
        def failing():
            raise RuntimeError("fail")

        result, _ = safe_execute(failing)
        assert result is None
