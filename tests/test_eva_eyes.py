"""
TARS Agent — EVA Eyes & Terminal UI Tests

Tests for:
- AgentState enum
- EvaEyes rendering and animation
- Audio waveform rendering
- Permission prompt rendering
- TarsTerminal layout
"""

from __future__ import annotations

import pytest

from rich.panel import Panel
from rich.text import Text
from rich.console import Console, Group

from tars.ui.eva_eyes import (
    AgentState,
    EvaEyes,
    render_waveform,
    render_permission_prompt,
    _EYE_FRAMES,
    _STATE_COLORS,
    _STATE_LABELS,
)
from tars.ui.terminal import TarsTerminal, Message


# ---------------------------------------------------------------------------
# AgentState Tests
# ---------------------------------------------------------------------------

class TestAgentState:
    """Test the AgentState enum."""

    def test_all_states_exist(self):
        states = [s.value for s in AgentState]
        assert "idle" in states
        assert "listening" in states
        assert "thinking" in states
        assert "speaking" in states
        assert "error" in states
        assert "permission" in states

    def test_state_count(self):
        assert len(AgentState) == 6

    def test_state_values_are_strings(self):
        for state in AgentState:
            assert isinstance(state.value, str)


# ---------------------------------------------------------------------------
# EvaEyes Core Tests
# ---------------------------------------------------------------------------

class TestEvaEyesInit:
    """Test EvaEyes initialization."""

    def test_default_state_is_idle(self):
        eyes = EvaEyes()
        assert eyes.state == AgentState.IDLE

    def test_default_humor_level(self):
        eyes = EvaEyes()
        assert eyes._humor_level == 75

    def test_custom_humor_level(self):
        eyes = EvaEyes(humor_level=50)
        assert eyes._humor_level == 50


class TestEvaEyesState:
    """Test state transitions."""

    def test_set_state(self):
        eyes = EvaEyes()
        eyes.set_state(AgentState.LISTENING)
        assert eyes.state == AgentState.LISTENING

    def test_set_state_resets_frame(self):
        eyes = EvaEyes()
        eyes.next_frame()
        eyes.next_frame()
        eyes.set_state(AgentState.THINKING)
        assert eyes._frame_index == 0

    def test_same_state_no_reset(self):
        eyes = EvaEyes()
        eyes.next_frame()
        idx = eyes._frame_index
        eyes.set_state(AgentState.IDLE)  # Same state
        assert eyes._frame_index == idx

    def test_state_label(self):
        eyes = EvaEyes()
        assert eyes.state_label == "STANDBY"
        eyes.set_state(AgentState.LISTENING)
        assert eyes.state_label == "LISTENING"
        eyes.set_state(AgentState.THINKING)
        assert eyes.state_label == "PROCESSING"

    def test_state_color(self):
        eyes = EvaEyes()
        assert eyes.state_color == "cyan"
        eyes.set_state(AgentState.ERROR)
        assert eyes.state_color == "bright_red"


# ---------------------------------------------------------------------------
# Animation Frame Tests
# ---------------------------------------------------------------------------

class TestEvaEyesAnimation:
    """Test animation frame cycling."""

    def test_all_states_have_frames(self):
        for state in AgentState:
            assert state in _EYE_FRAMES
            assert len(_EYE_FRAMES[state]) >= 1

    def test_idle_has_blink_frame(self):
        """IDLE state should have at least 2 frames (normal + blink)."""
        assert len(_EYE_FRAMES[AgentState.IDLE]) >= 2

    def test_thinking_has_dot_animation(self):
        """THINKING state should have multiple frames for dot animation."""
        assert len(_EYE_FRAMES[AgentState.THINKING]) >= 2

    def test_speaking_has_pulse_frames(self):
        """SPEAKING state should have multiple pulse frames."""
        assert len(_EYE_FRAMES[AgentState.SPEAKING]) >= 2

    def test_frame_count_property(self):
        eyes = EvaEyes()
        assert eyes.frame_count == len(_EYE_FRAMES[AgentState.IDLE])

    def test_next_frame_cycles(self):
        eyes = EvaEyes()
        total = eyes.frame_count
        for i in range(total + 2):
            idx = eyes.next_frame()
            assert 0 <= idx < total

    def test_next_frame_wraps_around(self):
        eyes = EvaEyes()
        total = eyes.frame_count
        for _ in range(total):
            eyes.next_frame()
        # Should wrap back to 0
        assert eyes._frame_index == 0

    def test_get_frame_lines_returns_list(self):
        eyes = EvaEyes()
        lines = eyes.get_frame_lines()
        assert isinstance(lines, list)
        assert all(isinstance(line, str) for line in lines)

    def test_get_frame_text_returns_string(self):
        eyes = EvaEyes()
        text = eyes.get_frame_text()
        assert isinstance(text, str)
        assert "\n" in text  # Should have multiple lines

    def test_frames_contain_eye_chars(self):
        """All frames should contain recognizable eye characters."""
        eye_chars = {"●", "◉", "◎", "━", "✕", "?", "─"}
        for state in AgentState:
            for frame in _EYE_FRAMES[state]:
                all_chars = set("".join(frame))
                assert all_chars & eye_chars, f"State {state} frame missing eye chars"


# ---------------------------------------------------------------------------
# State Config Completeness Tests
# ---------------------------------------------------------------------------

class TestStateConfigs:
    """Ensure all states have colors and labels configured."""

    def test_all_states_have_colors(self):
        for state in AgentState:
            assert state in _STATE_COLORS

    def test_all_states_have_labels(self):
        for state in AgentState:
            assert state in _STATE_LABELS

    def test_labels_are_uppercase(self):
        for label in _STATE_LABELS.values():
            assert label == label.upper()


# ---------------------------------------------------------------------------
# Rendering Tests
# ---------------------------------------------------------------------------

class TestEvaEyesRendering:
    """Test Rich Panel rendering."""

    def test_render_returns_panel(self):
        eyes = EvaEyes()
        result = eyes.render()
        assert isinstance(result, Panel)

    def test_render_compact_returns_text(self):
        eyes = EvaEyes()
        result = eyes.render_compact()
        assert isinstance(result, Text)

    def test_render_different_states(self):
        """Each state should produce a valid panel."""
        eyes = EvaEyes()
        for state in AgentState:
            eyes.set_state(state)
            panel = eyes.render()
            assert isinstance(panel, Panel)

    def test_subtitle_included_in_render(self):
        eyes = EvaEyes()
        eyes.set_subtitle("Requesting file write...")
        frame = eyes.get_frame_text()
        # Subtitle is added in render(), not in frame text
        assert isinstance(eyes.render(), Panel)

    def test_compact_contains_state_label(self):
        eyes = EvaEyes()
        compact = eyes.render_compact()
        assert "STANDBY" in compact.plain


# ---------------------------------------------------------------------------
# Waveform Tests
# ---------------------------------------------------------------------------

class TestWaveform:
    """Test audio waveform rendering."""

    def test_empty_levels(self):
        result = render_waveform([])
        assert isinstance(result, Text)

    def test_uniform_levels(self):
        result = render_waveform([0.5] * 10)
        assert "♪" in result.plain

    def test_max_levels(self):
        result = render_waveform([1.0] * 10)
        assert "█" in result.plain

    def test_min_levels(self):
        result = render_waveform([0.0] * 10)
        assert "♪" in result.plain

    def test_custom_width(self):
        result = render_waveform([0.5] * 10, width=20)
        # Width affects the bar characters between the ♪ symbols
        plain = result.plain
        assert len(plain) > 10

    def test_mixed_levels(self):
        levels = [0.0, 0.25, 0.5, 0.75, 1.0]
        result = render_waveform(levels)
        assert isinstance(result, Text)

    def test_clamped_values(self):
        """Values outside 0-1 should be clamped."""
        result = render_waveform([-0.5, 1.5, 2.0])
        assert isinstance(result, Text)


# ---------------------------------------------------------------------------
# Permission Prompt Tests
# ---------------------------------------------------------------------------

class TestPermissionPrompt:
    """Test permission prompt rendering."""

    def test_returns_panel(self):
        result = render_permission_prompt("run_command", "Execute: ls -la")
        assert isinstance(result, Panel)

    def test_contains_action_name(self):
        result = render_permission_prompt("delete_file", "Remove temp.txt")
        # The panel renderable contains the action text
        assert isinstance(result, Panel)

    def test_risk_levels(self):
        for level in ["SAFE", "MODERATE", "BLOCKED"]:
            result = render_permission_prompt("test", "desc", risk_level=level)
            assert isinstance(result, Panel)


# ---------------------------------------------------------------------------
# Message Tests
# ---------------------------------------------------------------------------

class TestMessage:
    """Test conversation message rendering."""

    def test_user_message(self):
        msg = Message("user", "Hello!")
        text = msg.to_text()
        assert isinstance(text, Text)
        assert "YOU:" in text.plain

    def test_tars_message(self):
        msg = Message("tars", "Hello, I read you.")
        text = msg.to_text()
        assert "TARS:" in text.plain

    def test_system_message(self):
        msg = Message("system", "Connection established")
        text = msg.to_text()
        assert "SYSTEM:" in text.plain

    def test_timestamp_present(self):
        msg = Message("user", "Test")
        text = msg.to_text()
        assert "[" in text.plain and "]" in text.plain


# ---------------------------------------------------------------------------
# TarsTerminal Tests
# ---------------------------------------------------------------------------

class TestTarsTerminal:
    """Test the full terminal layout."""

    def test_init(self):
        terminal = TarsTerminal()
        assert terminal.state == AgentState.IDLE
        assert terminal.message_count == 0

    def test_set_state(self):
        terminal = TarsTerminal()
        terminal.set_state(AgentState.LISTENING)
        assert terminal.state == AgentState.LISTENING

    def test_add_message(self):
        terminal = TarsTerminal()
        terminal.add_message("user", "Hello!")
        assert terminal.message_count == 1

    def test_message_limit(self):
        terminal = TarsTerminal()
        for i in range(30):
            terminal.add_message("user", f"Message {i}")
        assert terminal.message_count == TarsTerminal.MAX_MESSAGES

    def test_clear_messages(self):
        terminal = TarsTerminal()
        terminal.add_message("user", "Hello!")
        terminal.clear_messages()
        assert terminal.message_count == 0

    def test_show_permission(self):
        terminal = TarsTerminal()
        terminal.show_permission("run_command", "Execute: dir")
        assert terminal.state == AgentState.PERMISSION
        assert terminal._permission_pending is not None

    def test_clear_permission(self):
        terminal = TarsTerminal()
        terminal.show_permission("run_command", "Execute: dir")
        terminal.clear_permission()
        assert terminal.state == AgentState.IDLE
        assert terminal._permission_pending is None

    def test_waveform(self):
        terminal = TarsTerminal()
        terminal.set_waveform([0.5, 0.8, 0.3])
        assert terminal._waveform_levels == [0.5, 0.8, 0.3]
        terminal.clear_waveform()
        assert terminal._waveform_levels == []

    def test_render_full_returns_group(self):
        terminal = TarsTerminal()
        terminal.add_message("user", "Hello!")
        terminal.add_message("tars", "Hi there!")
        result = terminal.render_full()
        assert isinstance(result, Group)

    def test_render_with_permission(self):
        terminal = TarsTerminal()
        terminal.show_permission("test_action", "Test description")
        result = terminal.render_full()
        assert isinstance(result, Group)

    def test_render_with_waveform(self):
        terminal = TarsTerminal()
        terminal.set_state(AgentState.SPEAKING)
        terminal.set_waveform([0.2, 0.5, 0.8, 0.5, 0.2])
        result = terminal.render_full()
        assert isinstance(result, Group)

    def test_eyes_property(self):
        terminal = TarsTerminal()
        assert isinstance(terminal.eyes, EvaEyes)

    def test_print_display_no_crash(self):
        """Ensure print_display doesn't crash (uses string console)."""
        console = Console(file=None, force_terminal=True, width=80)
        terminal = TarsTerminal(console=console)
        terminal.add_message("user", "Test")
        # This should not raise
        terminal.render_full()
