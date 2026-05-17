"""
TARS Agent — EVA Eyes Renderer

ASCII/Unicode rendering of EVA-inspired eyes for terminal feedback.
Inspired by EVA from WALL-E, the eyes express the agent's current state
through shape, animation frames, and color.

States:
  - IDLE:       Normal eyes, occasional blink animation
  - LISTENING:  Wide-open eyes, attentive
  - THINKING:   Squinting eyes with animated dots
  - SPEAKING:   Pulsing/glowing eyes
  - ERROR:      X-shaped eyes (something went wrong)
  - PERMISSION: Question-mark eyes (awaiting user approval)
"""

from __future__ import annotations

import enum
import time
from typing import Optional

from rich.text import Text
from rich.panel import Panel
from rich.align import Align


# ---------------------------------------------------------------------------
# Agent State Enum
# ---------------------------------------------------------------------------

class AgentState(enum.Enum):
    """Visual states for the TARS agent."""

    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    SPEAKING = "speaking"
    ERROR = "error"
    PERMISSION = "permission"


# ---------------------------------------------------------------------------
# Eye Frame Definitions
# ---------------------------------------------------------------------------

# Each state maps to a list of animation frames (cycled during live display).
# Each frame is a list of strings (lines).

_EYE_FRAMES: dict[AgentState, list[list[str]]] = {
    # --- IDLE: Normal eyes with a blink cycle ---
    AgentState.IDLE: [
        [
            "  ╭─────────╮   ╭─────────╮",
            "  │  ●   ●  │   │  ●   ●  │",
            "  ╰─────────╯   ╰─────────╯",
        ],
        [
            "  ╭─────────╮   ╭─────────╮",
            "  │  ●   ●  │   │  ●   ●  │",
            "  ╰─────────╯   ╰─────────╯",
        ],
        [
            "  ╭─────────╮   ╭─────────╮",
            "  │  ●   ●  │   │  ●   ●  │",
            "  ╰─────────╯   ╰─────────╯",
        ],
        # Blink frame (appears briefly)
        [
            "  ╭─────────╮   ╭─────────╮",
            "  │  ─   ─  │   │  ─   ─  │",
            "  ╰─────────╯   ╰─────────╯",
        ],
    ],

    # --- LISTENING: Wide open, attentive ---
    AgentState.LISTENING: [
        [
            "  ╭─────────╮   ╭─────────╮",
            "  │         │   │         │",
            "  │  ◉   ◉  │   │  ◉   ◉  │",
            "  │         │   │         │",
            "  ╰─────────╯   ╰─────────╯",
        ],
        [
            "  ╭─────────╮   ╭─────────╮",
            "  │         │   │         │",
            "  │  ◎   ◎  │   │  ◎   ◎  │",
            "  │         │   │         │",
            "  ╰─────────╯   ╰─────────╯",
        ],
    ],

    # --- THINKING: Squinting with animated dots ---
    AgentState.THINKING: [
        [
            "  ╭─────────╮   ╭─────────╮",
            "  │  ━   ━  │   │  ━   ━  │",
            "  ╰─────────╯   ╰─────────╯",
            "          ·                  ",
        ],
        [
            "  ╭─────────╮   ╭─────────╮",
            "  │  ━   ━  │   │  ━   ━  │",
            "  ╰─────────╯   ╰─────────╯",
            "          · ·                ",
        ],
        [
            "  ╭─────────╮   ╭─────────╮",
            "  │  ━   ━  │   │  ━   ━  │",
            "  ╰─────────╯   ╰─────────╯",
            "          · · ·              ",
        ],
    ],

    # --- SPEAKING: Pulsing glow effect ---
    AgentState.SPEAKING: [
        [
            "  ╭─────────╮   ╭─────────╮",
            "  │  ◉   ◉  │   │  ◉   ◉  │",
            "  ╰─────────╯   ╰─────────╯",
            "       ░░░░░░░░░░░░░        ",
        ],
        [
            "  ╭─────────╮   ╭─────────╮",
            "  │  ●   ●  │   │  ●   ●  │",
            "  ╰─────────╯   ╰─────────╯",
            "       ▒▒▒▒▒▒▒▒▒▒▒▒▒        ",
        ],
        [
            "  ╭─────────╮   ╭─────────╮",
            "  │  ◉   ◉  │   │  ◉   ◉  │",
            "  ╰─────────╯   ╰─────────╯",
            "       ▓▓▓▓▓▓▓▓▓▓▓▓▓        ",
        ],
        [
            "  ╭─────────╮   ╭─────────╮",
            "  │  ●   ●  │   │  ●   ●  │",
            "  ╰─────────╯   ╰─────────╯",
            "       ▒▒▒▒▒▒▒▒▒▒▒▒▒        ",
        ],
    ],

    # --- ERROR: X eyes ---
    AgentState.ERROR: [
        [
            "  ╭─────────╮   ╭─────────╮",
            "  │  ✕   ✕  │   │  ✕   ✕  │",
            "  ╰─────────╯   ╰─────────╯",
        ],
    ],

    # --- PERMISSION: Question mark eyes ---
    AgentState.PERMISSION: [
        [
            "  ╭─────────╮   ╭─────────╮",
            "  │  ?   ?  │   │  ?   ?  │",
            "  ╰─────────╯   ╰─────────╯",
        ],
        [
            "  ╭─────────╮   ╭─────────╮",
            "  │  ◉   ◉  │   │  ◉   ◉  │",
            "  ╰─────────╯   ╰─────────╯",
        ],
    ],
}

# Color mapping for each state
_STATE_COLORS: dict[AgentState, str] = {
    AgentState.IDLE: "cyan",
    AgentState.LISTENING: "bright_green",
    AgentState.THINKING: "yellow",
    AgentState.SPEAKING: "bright_cyan",
    AgentState.ERROR: "bright_red",
    AgentState.PERMISSION: "bright_magenta",
}

# Label mapping for status display
_STATE_LABELS: dict[AgentState, str] = {
    AgentState.IDLE: "STANDBY",
    AgentState.LISTENING: "LISTENING",
    AgentState.THINKING: "PROCESSING",
    AgentState.SPEAKING: "SPEAKING",
    AgentState.ERROR: "ERROR",
    AgentState.PERMISSION: "AWAITING PERMISSION",
}


# ---------------------------------------------------------------------------
# EvaEyes Renderer
# ---------------------------------------------------------------------------

class EvaEyes:
    """Renders animated EVA-style eyes in the terminal.

    Usage::

        eyes = EvaEyes()
        eyes.set_state(AgentState.LISTENING)
        panel = eyes.render()  # Returns a Rich Panel
        frame = eyes.get_frame_text()  # Returns raw text

    For animated display, call ``next_frame()`` in a loop to cycle
    through animation frames, then ``render()`` to get the updated panel.
    """

    def __init__(self, humor_level: int = 75) -> None:
        self._state = AgentState.IDLE
        self._frame_index = 0
        self._humor_level = humor_level
        self._last_frame_time = time.monotonic()
        self._subtitle: Optional[str] = None

    # -- State Management --

    @property
    def state(self) -> AgentState:
        """Current agent state."""
        return self._state

    def set_state(self, state: AgentState) -> None:
        """Change the agent state, resetting the animation frame."""
        if state != self._state:
            self._state = state
            self._frame_index = 0
            self._subtitle = None

    @property
    def state_label(self) -> str:
        """Human-readable label for the current state."""
        return _STATE_LABELS.get(self._state, "UNKNOWN")

    @property
    def state_color(self) -> str:
        """Rich color string for the current state."""
        return _STATE_COLORS.get(self._state, "white")

    # -- Animation --

    @property
    def frame_count(self) -> int:
        """Number of animation frames for the current state."""
        return len(_EYE_FRAMES.get(self._state, [[]]))

    def next_frame(self) -> int:
        """Advance to the next animation frame. Returns the new frame index."""
        frames = _EYE_FRAMES.get(self._state, [[]])
        self._frame_index = (self._frame_index + 1) % len(frames)
        self._last_frame_time = time.monotonic()
        return self._frame_index

    def get_frame_lines(self) -> list[str]:
        """Get the current frame as a list of strings (one per line)."""
        frames = _EYE_FRAMES.get(self._state, [[""]])
        return frames[self._frame_index % len(frames)]

    def get_frame_text(self) -> str:
        """Get the current frame as a single string."""
        return "\n".join(self.get_frame_lines())

    # -- Subtitle --

    def set_subtitle(self, text: Optional[str]) -> None:
        """Set a subtitle displayed below the eyes (e.g., permission description)."""
        self._subtitle = text

    # -- Rendering --

    def render(self) -> Panel:
        """Render the current eye state as a Rich Panel.

        Returns a ``rich.panel.Panel`` suitable for printing or embedding
        in a Rich layout.
        """
        frame_text = self.get_frame_text()
        color = self.state_color
        label = self.state_label

        # Build the Rich Text with color
        styled = Text(frame_text, style=color)

        # Add subtitle if present
        if self._subtitle:
            styled.append(f"\n\n  {self._subtitle}", style="dim white")

        content = Align.center(styled)

        return Panel(
            content,
            title=f"[bold {color}]◆ TARS ◆[/]",
            subtitle=f"[{color}][ {label} ][/]",
            border_style=color,
            padding=(1, 2),
            width=42,
        )

    def render_compact(self) -> Text:
        """Render a compact single-line status indicator.

        Useful for embedding in a status bar.
        """
        color = self.state_color
        indicators = {
            AgentState.IDLE: "◆ ● ●",
            AgentState.LISTENING: "◆ ◉ ◉",
            AgentState.THINKING: "◆ ━ ━",
            AgentState.SPEAKING: "◆ ◎ ◎",
            AgentState.ERROR: "◆ ✕ ✕",
            AgentState.PERMISSION: "◆ ? ?",
        }
        indicator = indicators.get(self._state, "◆ ? ?")
        return Text(f" {indicator}  {self.state_label} ", style=f"bold {color}")


# ---------------------------------------------------------------------------
# Audio Waveform Visualizer
# ---------------------------------------------------------------------------

# Characters ordered by visual density (low → high)
_WAVE_CHARS = " ░▒▓█"


def render_waveform(
    levels: list[float],
    width: int = 30,
    color: str = "bright_cyan",
) -> Text:
    """Render an audio waveform as a horizontal bar using block characters.

    Args:
        levels: List of amplitude values (0.0–1.0). Will be resampled to width.
        width: Character width of the waveform display.
        color: Rich color for the waveform.

    Returns:
        A ``rich.text.Text`` object containing the waveform.
    """
    if not levels:
        levels = [0.0]

    # Resample to target width
    step = max(1, len(levels) / width)
    bars: list[str] = []
    for i in range(width):
        idx = int(i * step) % len(levels)
        val = max(0.0, min(1.0, levels[idx]))
        char_idx = int(val * (len(_WAVE_CHARS) - 1))
        bars.append(_WAVE_CHARS[char_idx])

    waveform_str = "".join(bars)
    return Text(f"♪ {waveform_str} ♪", style=color)


# ---------------------------------------------------------------------------
# Permission Prompt Renderer
# ---------------------------------------------------------------------------

def render_permission_prompt(
    action: str,
    description: str,
    risk_level: str = "MODERATE",
) -> Panel:
    """Render a styled permission request panel.

    Args:
        action: The action name (e.g., "run_command").
        description: Human-readable description of what will happen.
        risk_level: Risk level string (SAFE / MODERATE / BLOCKED).

    Returns:
        A ``rich.panel.Panel`` with the permission prompt.
    """
    risk_colors = {
        "SAFE": "green",
        "MODERATE": "yellow",
        "BLOCKED": "red",
    }
    risk_color = risk_colors.get(risk_level.upper(), "yellow")

    content = Text()
    content.append("  TARS requests permission to:\n\n", style="bold white")
    content.append("  Action:  ", style="dim")
    content.append(f"{action}\n", style="bold cyan")
    content.append("  Risk:    ", style="dim")
    content.append(f"{risk_level}\n", style=f"bold {risk_color}")
    content.append("  Detail:  ", style="dim")
    content.append(f"{description}\n\n", style="white")
    content.append("  [Y]es  /  [N]o  /  [A]lways", style="bold bright_magenta")

    return Panel(
        Align.center(content),
        title="[bold bright_magenta]◆ PERMISSION REQUEST ◆[/]",
        subtitle="[bright_magenta][ AWAITING RESPONSE ][/]",
        border_style="bright_magenta",
        padding=(1, 2),
        width=50,
    )
