"""
TARS Agent — Human-in-the-Loop Prompt Tests

Tests for:
- HiL callback creation
- Permission prompt rendering via EVA Eyes
- User input handling (Y/N/A)
- Always-approve tracking
- State restoration after prompt
"""

from __future__ import annotations

import asyncio
from unittest.mock import MagicMock, patch

from tars.ui.eva_eyes import AgentState, EvaEyes
from tars.ui.hil_prompt import (
    _terminal_approval_prompt,
    create_hil_callback,
    was_always_approved,
)


# ---------------------------------------------------------------------------
# Helper to run async in tests
# ---------------------------------------------------------------------------

def _run(coro):
    return asyncio.get_event_loop().run_until_complete(coro)


# ---------------------------------------------------------------------------
# create_hil_callback Tests
# ---------------------------------------------------------------------------

class TestCreateHilCallback:
    """Test factory function."""

    def test_returns_callable(self):
        callback = create_hil_callback()
        assert callable(callback)

    def test_callback_is_async(self):
        callback = create_hil_callback()
        assert asyncio.iscoroutinefunction(callback)

    def test_accepts_console_and_eyes(self):
        console = MagicMock()
        eyes = EvaEyes()
        callback = create_hil_callback(console, eyes)
        assert callable(callback)


# ---------------------------------------------------------------------------
# Approval Prompt Tests
# ---------------------------------------------------------------------------

class TestTerminalApprovalPrompt:
    """Test _terminal_approval_prompt logic."""

    @patch("tars.ui.hil_prompt.asyncio.to_thread")
    def test_yes_approves(self, mock_to_thread):
        mock_to_thread.return_value = "y"
        console = MagicMock()
        result = _run(_terminal_approval_prompt("run_command", "ls", console))
        assert result is True

    @patch("tars.ui.hil_prompt.asyncio.to_thread")
    def test_no_denies(self, mock_to_thread):
        mock_to_thread.return_value = "n"
        console = MagicMock()
        result = _run(_terminal_approval_prompt("run_command", "ls", console))
        assert result is False

    @patch("tars.ui.hil_prompt.asyncio.to_thread")
    def test_yes_full_word(self, mock_to_thread):
        mock_to_thread.return_value = "yes"
        console = MagicMock()
        result = _run(_terminal_approval_prompt("write_file", "test.txt", console))
        assert result is True

    @patch("tars.ui.hil_prompt.asyncio.to_thread")
    def test_always_approves(self, mock_to_thread):
        mock_to_thread.return_value = "a"
        console = MagicMock()
        result = _run(_terminal_approval_prompt("run_command", "apt install", console))
        assert result is True

    @patch("tars.ui.hil_prompt.asyncio.to_thread")
    def test_always_sets_flag(self, mock_to_thread):
        mock_to_thread.return_value = "always"
        console = MagicMock()
        _run(_terminal_approval_prompt("run_command", "ls", console))
        assert _terminal_approval_prompt._last_was_always is True

    @patch("tars.ui.hil_prompt.asyncio.to_thread")
    def test_random_input_denies(self, mock_to_thread):
        mock_to_thread.return_value = "maybe"
        console = MagicMock()
        result = _run(_terminal_approval_prompt("run_command", "ls", console))
        assert result is False

    @patch("tars.ui.hil_prompt.asyncio.to_thread")
    def test_empty_input_denies(self, mock_to_thread):
        mock_to_thread.return_value = ""
        console = MagicMock()
        result = _run(_terminal_approval_prompt("run_command", "ls", console))
        assert result is False

    @patch("tars.ui.hil_prompt.asyncio.to_thread")
    def test_interrupt_denies(self, mock_to_thread):
        mock_to_thread.side_effect = KeyboardInterrupt()
        console = MagicMock()
        result = _run(_terminal_approval_prompt("run_command", "ls", console))
        assert result is False

    @patch("tars.ui.hil_prompt.asyncio.to_thread")
    def test_eof_denies(self, mock_to_thread):
        mock_to_thread.side_effect = EOFError()
        console = MagicMock()
        result = _run(_terminal_approval_prompt("run_command", "ls", console))
        assert result is False


# ---------------------------------------------------------------------------
# EVA Eyes State Integration
# ---------------------------------------------------------------------------

class TestEvaEyesIntegration:
    """Test that EVA Eyes state changes correctly during prompts."""

    @patch("tars.ui.hil_prompt.asyncio.to_thread")
    def test_eyes_set_to_permission(self, mock_to_thread):
        mock_to_thread.return_value = "y"
        console = MagicMock()
        eyes = EvaEyes()
        eyes.set_state(AgentState.IDLE)

        _run(_terminal_approval_prompt("test", "desc", console, eyes))
        # After approval, eyes should be restored to previous state
        assert eyes.state == AgentState.IDLE

    @patch("tars.ui.hil_prompt.asyncio.to_thread")
    def test_eyes_restored_after_deny(self, mock_to_thread):
        mock_to_thread.return_value = "n"
        console = MagicMock()
        eyes = EvaEyes()
        eyes.set_state(AgentState.THINKING)

        _run(_terminal_approval_prompt("test", "desc", console, eyes))
        assert eyes.state == AgentState.THINKING

    @patch("tars.ui.hil_prompt.asyncio.to_thread")
    def test_eyes_restored_after_interrupt(self, mock_to_thread):
        mock_to_thread.side_effect = KeyboardInterrupt()
        console = MagicMock()
        eyes = EvaEyes()
        eyes.set_state(AgentState.SPEAKING)

        _run(_terminal_approval_prompt("test", "desc", console, eyes))
        assert eyes.state == AgentState.SPEAKING


# ---------------------------------------------------------------------------
# was_always_approved Tests
# ---------------------------------------------------------------------------

class TestWasAlwaysApproved:
    """Test the always-approve flag tracking."""

    @patch("tars.ui.hil_prompt.asyncio.to_thread")
    def test_returns_true_after_always(self, mock_to_thread):
        mock_to_thread.return_value = "a"
        console = MagicMock()
        callback = create_hil_callback(console)
        _run(callback("test", "desc"))
        assert was_always_approved() is True

    @patch("tars.ui.hil_prompt.asyncio.to_thread")
    def test_returns_false_after_yes(self, mock_to_thread):
        mock_to_thread.return_value = "y"
        console = MagicMock()
        callback = create_hil_callback(console)
        _run(callback("test", "desc"))
        assert was_always_approved() is False

    def test_resets_after_read(self):
        _terminal_approval_prompt._last_was_always = True
        assert was_always_approved() is True
        assert was_always_approved() is False  # Should reset
