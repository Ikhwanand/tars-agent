"""
TARS Agent — Main Entry Point (Voice Mode)

LiveKit Agents pipeline connecting:
  STT (NVIDIA Riva) → LLM (NVIDIA NIM) → TTS (NVIDIA Riva)

With:
  - Human-in-the-Loop permission system
  - TARS personality from Interstellar
  - File management, system info, and system command tools
  - Vision tools (screenshot + webcam)
  - Browser automation tools
  - Session memory and command history

Usage:
    Voice (console):  uv run src/agent.py console
    Voice (dev):      uv run src/agent.py dev
    Voice (prod):     uv run src/agent.py start
    Text-only:        uv run src/text_chat.py
"""

from __future__ import annotations

import logging
import os

from dotenv import load_dotenv

from livekit import agents
from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
)
from livekit.plugins import openai, nvidia, silero

from tars.personality import build_system_prompt
from tars.permissions import PermissionManager
from tars.tools.file_manager import FileManagerMixin
from tars.tools.system_info import SystemInfoMixin
from tars.tools.system_cmd import SystemCommandMixin
from tars.tools.vision import VisionMixin
from tars.tools.browser import BrowserMixin
from tars.config import load_config

# Load environment variables
load_dotenv(".env.local")

logger = logging.getLogger("tars")

# Load user preferences
config = load_config()


# ---------------------------------------------------------------------------
# TARS Agent Class
# ---------------------------------------------------------------------------

class TarsAgent(
    FileManagerMixin,
    SystemInfoMixin,
    SystemCommandMixin,
    VisionMixin,
    BrowserMixin,
    Agent,
):
    """The TARS AI Agent.

    Inherits tool mixins (FileManager, SystemInfo, SystemCommand,
    Vision, Browser) and the base Agent class. Tools are automatically
    registered from all mixins via @function_tool.

    Personality and permission awareness are baked into the system prompt.
    """

    def __init__(self) -> None:
        super().__init__(
            instructions=build_system_prompt(humor_level=config.humor_level),
        )

    async def on_enter(self) -> None:
        """Called when TARS becomes the active agent in a session."""
        self.session.generate_reply(
            instructions=(
                "Greet the user as TARS. Be direct and introduce yourself briefly. "
                "Mention that you can help control their computer and that you'll "
                "always ask permission before making changes. Keep it short and in character."
            )
        )


# ---------------------------------------------------------------------------
# Agent Server Setup
# ---------------------------------------------------------------------------

server = AgentServer()


@server.rtc_session(agent_name="tars-agent")
async def tars_session(ctx: agents.JobContext):
    """Configure and start a TARS agent session.

    Pipeline:
        STT: NVIDIA Riva (streaming speech recognition)
        LLM: NVIDIA NIM (OpenAI-compatible endpoint)
        TTS: NVIDIA Riva (streaming speech synthesis)
        VAD: Silero (voice activity detection)

    This function runs for both console and production modes.
    The voice conversation works end-to-end:
        User speaks → STT transcribes → LLM responds → TTS speaks back
    """
    # --- Resolve configuration ---
    nvidia_api_key = os.getenv("NVIDIA_API_KEY", "")
    nvidia_llm_model = os.getenv(
        "NVIDIA_LLM_MODEL", config.llm_model
    )
    nvidia_tts_voice = os.getenv(
        "NVIDIA_TTS_VOICE", "Magpie-Multilingual.EN-US.Leo"
    )
    nvidia_tts_lang = os.getenv("NVIDIA_TTS_LANGUAGE", "en-US")

    if not nvidia_api_key:
        logger.warning(
            "NVIDIA_API_KEY is not set! LLM and TTS will fail. "
            "Set it in .env.local or as an environment variable."
        )

    # --- Detect console mode ---
    # LiveKit console mode owns ALL input (mic + Ctrl+T text).
    # Python's input() for Y/N prompts can never receive data
    # because text typed via Ctrl+T goes to the LLM chat, not stdin.
    # Solution: auto-approve MODERATE actions in console mode.
    # BLOCKED actions (credentials, .ssh, etc.) are still always denied.
    import sys
    is_console = "console" in sys.argv
    auto_approve = config.auto_approve or is_console

    if is_console:
        logger.info(
            "Console mode — MODERATE actions auto-approved. "
            "BLOCKED actions remain denied for safety."
        )

    # --- Build the session ---
    session = AgentSession(
        # STT: NVIDIA Riva for speech recognition
        stt=nvidia.STT(
            language_code=nvidia_tts_lang,
        ),
        # LLM: NVIDIA NIM via OpenAI-compatible endpoint
        llm=openai.LLM(
            model=nvidia_llm_model,
            base_url="https://integrate.api.nvidia.com/v1",
            api_key=nvidia_api_key,
        ),
        # TTS: NVIDIA Riva for speech synthesis
        tts=nvidia.TTS(
            voice=nvidia_tts_voice,
            language_code=nvidia_tts_lang,
        ),
        # VAD: Silero for voice activity detection
        vad=silero.VAD.load(),
        # Userdata: shared state accessible to all tools
        userdata={
            "permission_manager": PermissionManager(
                auto_approve_session=auto_approve,
            ),
        },
    )

    await session.start(
        room=ctx.room,
        agent=TarsAgent(),
    )

    # Generate initial greeting — starts the voice conversation
    await session.generate_reply(
        instructions=(
            "Introduce yourself as TARS. Be concise. "
            "Mention you can help control the computer and you respect permissions."
        )
    )


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    agents.cli.run_app(server)
