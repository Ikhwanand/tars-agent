"""
TARS Agent — User Configuration

Manages user preferences stored in a JSON config file.
Supports humor level, voice settings, auto-approve mode,
vision defaults, and custom blocked paths.

Config is auto-created with sensible defaults on first run.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional

logger = logging.getLogger("tars.config")

# Default config location
DEFAULT_CONFIG_DIR = Path.home() / ".tars"
DEFAULT_CONFIG_FILE = DEFAULT_CONFIG_DIR / "config.json"


# ---------------------------------------------------------------------------
# Config Dataclass
# ---------------------------------------------------------------------------

@dataclass
class TarsConfig:
    """TARS user preferences.

    Attributes:
        humor_level: TARS humor setting (0–100, like in the movie).
        auto_approve: If True, skip permission prompts for MODERATE actions.
        voice_enabled: Enable TTS/STT voice interaction.
        vision_model: NVIDIA NIM vision model identifier.
        llm_model: NVIDIA NIM LLM model identifier.
        tts_model: NVIDIA NIM TTS model identifier.
        screenshot_max_dimension: Max pixel dimension for vision screenshots.
        webcam_camera_index: Default webcam index.
        command_timeout: Default timeout for shell commands (seconds).
        blocked_paths: Additional paths to block from file operations.
        session_dir: Directory for session persistence files.
        log_level: Logging level (DEBUG, INFO, WARNING, ERROR).
        max_history: Max commands to keep in history.
    """

    humor_level: int = 75
    auto_approve: bool = False
    voice_enabled: bool = True
    vision_model: str = "meta/llama-3.2-90b-vision-instruct"
    llm_model: str = "nvidia/llama-3.3-nemotron-super-49b-v1"
    tts_model: str = "nvidia/fastpitch-hifigan-tts"
    screenshot_max_dimension: int = 1024
    webcam_camera_index: int = 0
    command_timeout: int = 30
    blocked_paths: list[str] = field(default_factory=list)
    session_dir: str = ""
    log_level: str = "INFO"
    max_history: int = 500

    def __post_init__(self) -> None:
        """Validate and clamp values."""
        self.humor_level = max(0, min(100, self.humor_level))
        self.command_timeout = max(5, min(300, self.command_timeout))
        self.max_history = max(10, min(10000, self.max_history))
        self.screenshot_max_dimension = max(256, min(4096, self.screenshot_max_dimension))

        if not self.session_dir:
            self.session_dir = str(DEFAULT_CONFIG_DIR / "sessions")

        valid_levels = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if self.log_level.upper() not in valid_levels:
            self.log_level = "INFO"
        else:
            self.log_level = self.log_level.upper()


# ---------------------------------------------------------------------------
# Load / Save
# ---------------------------------------------------------------------------

def load_config(path: Optional[Path] = None) -> TarsConfig:
    """Load config from a JSON file. Creates defaults if file doesn't exist.

    Args:
        path: Path to config file. Defaults to ~/.tars/config.json.

    Returns:
        A TarsConfig instance.
    """
    config_path = path or DEFAULT_CONFIG_FILE

    if config_path.exists():
        try:
            data = json.loads(config_path.read_text(encoding="utf-8"))
            # Only pass known fields to avoid errors on stale keys
            known_fields = {f.name for f in TarsConfig.__dataclass_fields__.values()}
            filtered = {k: v for k, v in data.items() if k in known_fields}
            config = TarsConfig(**filtered)
            logger.info("Config loaded from %s", config_path)
            return config
        except (json.JSONDecodeError, TypeError) as e:
            logger.warning("Invalid config at %s: %s — using defaults", config_path, e)
            return TarsConfig()
    else:
        config = TarsConfig()
        save_config(config, config_path)
        logger.info("Created default config at %s", config_path)
        return config


def save_config(config: TarsConfig, path: Optional[Path] = None) -> Path:
    """Save config to a JSON file.

    Args:
        config: The TarsConfig to persist.
        path: Path to config file. Defaults to ~/.tars/config.json.

    Returns:
        The path where config was saved.
    """
    config_path = path or DEFAULT_CONFIG_FILE
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(
        json.dumps(asdict(config), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    logger.info("Config saved to %s", config_path)
    return config_path
