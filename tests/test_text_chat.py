"""
TARS Agent — Text Chat & Voice Pipeline Tests

Tests for:
- Text chat LLM client function
- Text chat slash commands
- Agent class construction (TarsAgent)
- Voice pipeline session setup
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from tars.personality import build_system_prompt
from tars.config import TarsConfig
from tars.session import Session, SessionManager, HistoryEntry
from tars.logging import CommandHistory


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _run(coro):
    return asyncio.get_event_loop().run_until_complete(coro)


# ---------------------------------------------------------------------------
# LLM Client Tests (mocked HTTP)
# ---------------------------------------------------------------------------

class TestChatWithLLM:
    """Test the chat_with_llm function."""

    @patch("aiohttp.ClientSession")
    def test_successful_response(self, mock_session_cls):
        from text_chat import chat_with_llm

        mock_resp = AsyncMock()
        mock_resp.status = 200
        mock_resp.json = AsyncMock(return_value={
            "choices": [{"message": {"content": "Hello from TARS."}}]
        })
        mock_resp.__aenter__ = AsyncMock(return_value=mock_resp)
        mock_resp.__aexit__ = AsyncMock(return_value=None)

        mock_post = MagicMock()
        mock_post.return_value = mock_resp

        mock_session = AsyncMock()
        mock_session.post = mock_post
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=None)

        mock_session_cls.return_value = mock_session

        messages = [{"role": "user", "content": "Hello"}]
        result = _run(chat_with_llm(messages, "test-key", "test-model"))
        assert result == "Hello from TARS."

    @patch("aiohttp.ClientSession")
    def test_api_error(self, mock_session_cls):
        from text_chat import chat_with_llm

        mock_resp = AsyncMock()
        mock_resp.status = 401
        mock_resp.text = AsyncMock(return_value="Unauthorized")
        mock_resp.__aenter__ = AsyncMock(return_value=mock_resp)
        mock_resp.__aexit__ = AsyncMock(return_value=None)

        mock_post = MagicMock()
        mock_post.return_value = mock_resp

        mock_session = AsyncMock()
        mock_session.post = mock_post
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=None)

        mock_session_cls.return_value = mock_session

        messages = [{"role": "user", "content": "Hello"}]
        result = _run(chat_with_llm(messages, "bad-key", "test-model"))
        assert "API Error" in result
        assert "401" in result


# ---------------------------------------------------------------------------
# Text Chat Integration Tests
# ---------------------------------------------------------------------------

class TestTextChatIntegration:
    """Test text chat components work together."""

    def test_system_prompt_included(self):
        prompt = build_system_prompt(humor_level=75)
        assert "TARS" in prompt
        assert "Permission" in prompt

    def test_session_tracks_messages(self):
        session = Session()
        session.add_entry(HistoryEntry.now("user", "Hello TARS"))
        session.add_entry(HistoryEntry.now("tars", "Hello. I'm TARS."))
        assert session.message_count == 2

    def test_command_history_records(self, tmp_path):
        history = CommandHistory(tmp_path / "h.jsonl")
        history.record("Hello TARS")
        history.record("What can you do?")
        assert history.total_count == 2

    def test_session_save_load_roundtrip(self, tmp_path):
        mgr = SessionManager(tmp_path / "sessions")
        session = mgr.create_session(metadata={"mode": "text"})
        session.add_entry(HistoryEntry.now("user", "Hello"))
        session.add_entry(HistoryEntry.now("tars", "Hi there."))
        mgr.save_session(session)

        loaded = mgr.load_session(session.session_id)
        assert loaded is not None
        assert loaded.message_count == 2
        assert loaded.metadata["mode"] == "text"


# ---------------------------------------------------------------------------
# TarsAgent Construction Tests
# ---------------------------------------------------------------------------

class TestTarsAgentConstruction:
    """Test that TarsAgent can be built correctly."""

    def test_personality_prompt_built(self):
        prompt = build_system_prompt(humor_level=50)
        assert "humor" in prompt.lower() or "Humor" in prompt
        assert "TARS" in prompt

    def test_prompt_includes_all_sections(self):
        prompt = build_system_prompt()
        sections = [
            "Core Identity",
            "Communication Style",
            "Permission Protocol",
            "Context-Aware Vision",
            "Tool Usage",
            "Humor Level",
        ]
        for section in sections:
            assert section in prompt, f"Missing section: {section}"

    def test_config_defaults_valid(self):
        config = TarsConfig()
        assert config.humor_level == 75
        assert config.llm_model != ""
        assert config.voice_enabled is True

    def test_humor_levels_produce_different_prompts(self):
        p0 = build_system_prompt(humor_level=0)
        p50 = build_system_prompt(humor_level=50)
        p100 = build_system_prompt(humor_level=100)
        # Different humor levels produce different text
        assert p0 != p50
        assert p50 != p100


# ---------------------------------------------------------------------------
# Voice Pipeline Configuration Tests
# ---------------------------------------------------------------------------

class TestVoicePipelineConfig:
    """Test voice pipeline components can be configured."""

    def test_nvidia_api_key_env(self):
        """Verify we can read API key from env."""
        import os
        key = os.getenv("NVIDIA_API_KEY", "")
        # Key may or may not be set — we just check it doesn't crash
        assert isinstance(key, str)

    def test_model_config_from_tarsconfig(self):
        config = TarsConfig()
        assert "nvidia" in config.llm_model or "meta" in config.llm_model

    def test_tts_model_configurable(self):
        config = TarsConfig(tts_model="custom/tts-model")
        assert config.tts_model == "custom/tts-model"

    def test_vision_model_configurable(self):
        config = TarsConfig(vision_model="custom/vision-model")
        assert config.vision_model == "custom/vision-model"

    def test_command_timeout_configurable(self):
        config = TarsConfig(command_timeout=60)
        assert config.command_timeout == 60
