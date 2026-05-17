"""
TARS Agent — Structured Logging & Command History

Provides:
  - Configured Rich-based logging with colored output
  - Command history logger for audit trails
  - Error recovery utilities with structured error wrapping
"""

from __future__ import annotations

import json
import logging
import traceback
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Callable, TypeVar, Any

from rich.logging import RichHandler

T = TypeVar("T")

# ---------------------------------------------------------------------------
# Logging Setup
# ---------------------------------------------------------------------------

_LOGGER_CONFIGURED = False


def setup_logging(
    level: str = "INFO",
    log_file: Optional[Path] = None,
) -> logging.Logger:
    """Configure structured logging for TARS with Rich.

    Args:
        level: Log level string (DEBUG, INFO, WARNING, ERROR).
        log_file: Optional path to a log file for persistent logging.

    Returns:
        The root 'tars' logger.
    """
    global _LOGGER_CONFIGURED  # noqa: PLW0603

    tars_logger = logging.getLogger("tars")

    if _LOGGER_CONFIGURED:
        return tars_logger

    tars_logger.setLevel(getattr(logging, level.upper(), logging.INFO))

    # Rich console handler
    console_handler = RichHandler(
        show_time=True,
        show_path=False,
        markup=True,
        rich_tracebacks=True,
        tracebacks_show_locals=False,
    )
    console_handler.setLevel(logging.DEBUG)
    console_fmt = logging.Formatter("%(message)s", datefmt="[%H:%M:%S]")
    console_handler.setFormatter(console_fmt)
    tars_logger.addHandler(console_handler)

    # File handler (if requested)
    if log_file:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(str(log_file), encoding="utf-8")
        file_handler.setLevel(logging.DEBUG)
        file_fmt = logging.Formatter(
            "%(asctime)s | %(name)s | %(levelname)s | %(message)s"
        )
        file_handler.setFormatter(file_fmt)
        tars_logger.addHandler(file_handler)

    _LOGGER_CONFIGURED = True
    tars_logger.info("[bold cyan]TARS logging initialized[/]", extra={"markup": True})
    return tars_logger


# ---------------------------------------------------------------------------
# Command History Logger
# ---------------------------------------------------------------------------

@dataclass
class CommandRecord:
    """A record of a command execution."""

    timestamp: str
    command: str
    exit_code: Optional[int] = None
    output_preview: str = ""
    approved: bool = True
    error: Optional[str] = None


class CommandHistory:
    """Persistent command history for audit and replay.

    Stores executed commands with their results in a JSON lines file.

    Usage::

        history = CommandHistory(Path("~/.tars/history.jsonl"))
        history.record("ls -la", exit_code=0, output_preview="total 42...")
        recent = history.recent(10)
    """

    def __init__(self, filepath: Path, max_entries: int = 500) -> None:
        self._filepath = filepath
        self._max_entries = max_entries
        self._filepath.parent.mkdir(parents=True, exist_ok=True)

    @property
    def filepath(self) -> Path:
        """Path to the history file."""
        return self._filepath

    def record(
        self,
        command: str,
        exit_code: Optional[int] = None,
        output_preview: str = "",
        approved: bool = True,
        error: Optional[str] = None,
    ) -> None:
        """Record a command execution."""
        entry = CommandRecord(
            timestamp=datetime.now(timezone.utc).isoformat(),
            command=command,
            exit_code=exit_code,
            output_preview=output_preview[:200],  # Truncate preview
            approved=approved,
            error=error,
        )

        with self._filepath.open("a", encoding="utf-8") as f:
            f.write(json.dumps(asdict(entry), ensure_ascii=False) + "\n")

        self._trim_if_needed()

    def recent(self, count: int = 20) -> list[CommandRecord]:
        """Get the most recent command records."""
        if not self._filepath.exists():
            return []

        lines = self._filepath.read_text(encoding="utf-8").strip().split("\n")
        records = []
        for line in lines[-count:]:
            try:
                data = json.loads(line)
                records.append(CommandRecord(**data))
            except (json.JSONDecodeError, TypeError):
                continue

        return records

    def search(self, query: str, limit: int = 10) -> list[CommandRecord]:
        """Search command history for matching entries."""
        if not self._filepath.exists():
            return []

        lines = self._filepath.read_text(encoding="utf-8").strip().split("\n")
        results = []
        for line in reversed(lines):
            try:
                data = json.loads(line)
                if query.lower() in data.get("command", "").lower():
                    results.append(CommandRecord(**data))
                    if len(results) >= limit:
                        break
            except (json.JSONDecodeError, TypeError):
                continue

        return results

    @property
    def total_count(self) -> int:
        """Total number of recorded commands."""
        if not self._filepath.exists():
            return 0
        return sum(1 for _ in self._filepath.open(encoding="utf-8"))

    def _trim_if_needed(self) -> None:
        """Trim history file if it exceeds max entries."""
        if not self._filepath.exists():
            return

        lines = self._filepath.read_text(encoding="utf-8").strip().split("\n")
        if len(lines) > self._max_entries:
            # Keep only the most recent entries
            trimmed = lines[-self._max_entries:]
            self._filepath.write_text(
                "\n".join(trimmed) + "\n",
                encoding="utf-8",
            )


# ---------------------------------------------------------------------------
# Error Handling Utilities
# ---------------------------------------------------------------------------

@dataclass
class TarsError:
    """Structured error wrapper for graceful recovery."""

    category: str        # e.g., "tool", "api", "permission", "config"
    message: str
    recoverable: bool = True
    suggestion: str = ""
    original_error: Optional[str] = None


def safe_execute(
    func: Callable[..., T],
    *args: Any,
    category: str = "tool",
    fallback: Optional[T] = None,
    logger_inst: Optional[logging.Logger] = None,
    **kwargs: Any,
) -> tuple[Optional[T], Optional[TarsError]]:
    """Execute a function with structured error handling.

    Returns a (result, error) tuple. If the function succeeds,
    error is None. If it fails, result is the fallback value
    and error contains structured details.

    Usage::

        result, error = safe_execute(risky_function, arg1, arg2, category="api")
        if error:
            print(f"Failed: {error.message}")
        else:
            print(f"Success: {result}")
    """
    log = logger_inst or logging.getLogger("tars")

    try:
        result = func(*args, **kwargs)
        return result, None
    except PermissionError as e:
        err = TarsError(
            category="permission",
            message=f"Permission denied: {e}",
            recoverable=False,
            suggestion="Check file permissions or run with elevated privileges.",
            original_error=traceback.format_exc(),
        )
        log.error("Permission error in %s: %s", category, e)
        return fallback, err
    except FileNotFoundError as e:
        err = TarsError(
            category="file",
            message=f"File not found: {e}",
            recoverable=True,
            suggestion="Verify the file path exists.",
            original_error=traceback.format_exc(),
        )
        log.error("File not found in %s: %s", category, e)
        return fallback, err
    except TimeoutError as e:
        err = TarsError(
            category="timeout",
            message=f"Operation timed out: {e}",
            recoverable=True,
            suggestion="Try again or increase the timeout setting.",
            original_error=traceback.format_exc(),
        )
        log.warning("Timeout in %s: %s", category, e)
        return fallback, err
    except Exception as e:  # noqa: BLE001
        err = TarsError(
            category=category,
            message=str(e),
            recoverable=True,
            suggestion="Check logs for details.",
            original_error=traceback.format_exc(),
        )
        log.error("Error in %s: %s", category, e)
        return fallback, err
