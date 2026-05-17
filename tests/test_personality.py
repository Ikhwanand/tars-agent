"""
TARS Agent — Personality Tests

Tests for the TARS personality system prompt generation.
"""

from __future__ import annotations

from tars.personality import build_system_prompt, get_humor_level, _humor_instructions


class TestHumorLevel:
    """Test humor level configuration."""

    def test_default_humor_level(self, monkeypatch):
        """Default humor level should be 75."""
        monkeypatch.delenv("TARS_HUMOR_LEVEL", raising=False)
        assert get_humor_level() == 75

    def test_custom_humor_level(self, monkeypatch):
        monkeypatch.setenv("TARS_HUMOR_LEVEL", "50")
        assert get_humor_level() == 50

    def test_humor_level_clamped_high(self, monkeypatch):
        """Humor level should be clamped to 100 max."""
        monkeypatch.setenv("TARS_HUMOR_LEVEL", "200")
        assert get_humor_level() == 100

    def test_humor_level_clamped_low(self, monkeypatch):
        """Humor level should be clamped to 0 min."""
        monkeypatch.setenv("TARS_HUMOR_LEVEL", "-10")
        assert get_humor_level() == 0

    def test_humor_level_invalid_value(self, monkeypatch):
        """Invalid value should fallback to 75."""
        monkeypatch.setenv("TARS_HUMOR_LEVEL", "not_a_number")
        assert get_humor_level() == 75


class TestHumorInstructions:
    """Test humor-specific instruction generation."""

    def test_zero_humor(self):
        result = _humor_instructions(0)
        assert "completely serious" in result.lower()

    def test_low_humor(self):
        result = _humor_instructions(25)
        assert "dry wit" in result.lower()

    def test_medium_humor(self):
        result = _humor_instructions(50)
        assert "subtle" in result.lower()

    def test_high_humor(self):
        result = _humor_instructions(75)
        assert "humor" in result.lower() or "wit" in result.lower()

    def test_max_humor(self):
        result = _humor_instructions(100)
        assert "humorous" in result.lower() or "witty" in result.lower()


class TestSystemPrompt:
    """Test the complete system prompt generation."""

    def test_prompt_contains_tars_identity(self):
        prompt = build_system_prompt(humor_level=75)
        assert "TARS" in prompt

    def test_prompt_contains_permission_protocol(self):
        prompt = build_system_prompt(humor_level=75)
        assert "permission" in prompt.lower()
        assert "BLOCKED" in prompt or "blocked" in prompt.lower()

    def test_prompt_contains_humor_level(self):
        prompt = build_system_prompt(humor_level=42)
        assert "42%" in prompt

    def test_prompt_with_different_humor_levels(self):
        """Different humor levels should produce different prompts."""
        prompt_0 = build_system_prompt(humor_level=0)
        prompt_100 = build_system_prompt(humor_level=100)
        # They should differ in the humor instruction section
        assert prompt_0 != prompt_100

    def test_prompt_contains_voice_guidance(self):
        """Prompt should include voice-appropriate guidance."""
        prompt = build_system_prompt(humor_level=75)
        assert "concise" in prompt.lower() or "short" in prompt.lower()

    def test_prompt_mentions_computer_control(self):
        prompt = build_system_prompt(humor_level=75)
        assert "computer" in prompt.lower()
        assert "action" in prompt.lower() or "act" in prompt.lower()
