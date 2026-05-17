"""
TARS Agent — Configuration Tests

Tests for:
- TarsConfig dataclass defaults and validation
- Config load/save operations
- Edge cases (missing file, corrupt JSON, unknown keys)
"""

from __future__ import annotations

import json
from pathlib import Path

from tars.config import TarsConfig, load_config, save_config


# ---------------------------------------------------------------------------
# TarsConfig Defaults
# ---------------------------------------------------------------------------

class TestTarsConfigDefaults:
    """Test default values."""

    def test_default_humor_level(self):
        config = TarsConfig()
        assert config.humor_level == 75

    def test_default_auto_approve(self):
        config = TarsConfig()
        assert config.auto_approve is False

    def test_default_voice_enabled(self):
        config = TarsConfig()
        assert config.voice_enabled is True

    def test_default_command_timeout(self):
        config = TarsConfig()
        assert config.command_timeout == 30

    def test_default_log_level(self):
        config = TarsConfig()
        assert config.log_level == "INFO"

    def test_default_max_history(self):
        config = TarsConfig()
        assert config.max_history == 500

    def test_default_screenshot_dimension(self):
        config = TarsConfig()
        assert config.screenshot_max_dimension == 1024


# ---------------------------------------------------------------------------
# TarsConfig Validation
# ---------------------------------------------------------------------------

class TestTarsConfigValidation:
    """Test value clamping and validation."""

    def test_humor_clamped_high(self):
        config = TarsConfig(humor_level=200)
        assert config.humor_level == 100

    def test_humor_clamped_low(self):
        config = TarsConfig(humor_level=-10)
        assert config.humor_level == 0

    def test_timeout_clamped_low(self):
        config = TarsConfig(command_timeout=1)
        assert config.command_timeout == 5

    def test_timeout_clamped_high(self):
        config = TarsConfig(command_timeout=999)
        assert config.command_timeout == 300

    def test_max_history_clamped_low(self):
        config = TarsConfig(max_history=1)
        assert config.max_history == 10

    def test_screenshot_clamped_low(self):
        config = TarsConfig(screenshot_max_dimension=50)
        assert config.screenshot_max_dimension == 256

    def test_screenshot_clamped_high(self):
        config = TarsConfig(screenshot_max_dimension=9999)
        assert config.screenshot_max_dimension == 4096

    def test_invalid_log_level_defaults_to_info(self):
        config = TarsConfig(log_level="BANANA")
        assert config.log_level == "INFO"

    def test_log_level_uppercased(self):
        config = TarsConfig(log_level="debug")
        assert config.log_level == "DEBUG"

    def test_session_dir_auto_populated(self):
        config = TarsConfig()
        assert config.session_dir != ""
        assert "sessions" in config.session_dir


# ---------------------------------------------------------------------------
# Save / Load
# ---------------------------------------------------------------------------

class TestConfigPersistence:
    """Test config file I/O."""

    def test_save_creates_file(self, tmp_path):
        config = TarsConfig(humor_level=42)
        filepath = tmp_path / "config.json"
        save_config(config, filepath)
        assert filepath.exists()

    def test_save_creates_valid_json(self, tmp_path):
        config = TarsConfig()
        filepath = tmp_path / "config.json"
        save_config(config, filepath)
        data = json.loads(filepath.read_text(encoding="utf-8"))
        assert data["humor_level"] == 75

    def test_load_reads_saved_config(self, tmp_path):
        original = TarsConfig(humor_level=42, auto_approve=True)
        filepath = tmp_path / "config.json"
        save_config(original, filepath)

        loaded = load_config(filepath)
        assert loaded.humor_level == 42
        assert loaded.auto_approve is True

    def test_load_creates_default_if_missing(self, tmp_path):
        filepath = tmp_path / "nonexistent.json"
        config = load_config(filepath)
        assert config.humor_level == 75
        assert filepath.exists()  # File created automatically

    def test_load_handles_corrupt_json(self, tmp_path):
        filepath = tmp_path / "corrupt.json"
        filepath.write_text("not valid json!!!", encoding="utf-8")
        config = load_config(filepath)
        assert config.humor_level == 75  # Falls back to defaults

    def test_load_ignores_unknown_keys(self, tmp_path):
        filepath = tmp_path / "extra.json"
        filepath.write_text(
            json.dumps({"humor_level": 50, "unknown_key": "ignored"}),
            encoding="utf-8",
        )
        config = load_config(filepath)
        assert config.humor_level == 50

    def test_round_trip_all_fields(self, tmp_path):
        original = TarsConfig(
            humor_level=33,
            auto_approve=True,
            voice_enabled=False,
            log_level="DEBUG",
            max_history=100,
            blocked_paths=["/secret", "/private"],
        )
        filepath = tmp_path / "roundtrip.json"
        save_config(original, filepath)

        loaded = load_config(filepath)
        assert loaded.humor_level == 33
        assert loaded.auto_approve is True
        assert loaded.voice_enabled is False
        assert loaded.log_level == "DEBUG"
        assert loaded.max_history == 100
        assert loaded.blocked_paths == ["/secret", "/private"]

    def test_save_creates_parent_dirs(self, tmp_path):
        filepath = tmp_path / "deep" / "nested" / "config.json"
        save_config(TarsConfig(), filepath)
        assert filepath.exists()
