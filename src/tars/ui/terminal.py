"""
TARS Agent — Rich Terminal Layout

Full-screen terminal interface with:
  - Header: TARS branding + connection status
  - EVA Eyes: Animated state display
  - Status Bar: Agent state, humor level, uptime
  - Conversation log: Recent messages
  - Audio waveform: Visualizer during TTS playback
"""

from __future__ import annotations

import time
from typing import Optional

from rich.console import Console, Group
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich.align import Align

from tars.ui.eva_eyes import (
    AgentState,
    EvaEyes,
    render_permission_prompt,
    render_waveform,
)


# ---------------------------------------------------------------------------
# Conversation Message
# ---------------------------------------------------------------------------

class Message:
    """A single conversation message."""

    __slots__ = ("role", "content", "timestamp")

    def __init__(self, role: str, content: str) -> None:
        self.role = role
        self.content = content
        self.timestamp = time.strftime("%H:%M:%S")

    def to_text(self) -> Text:
        """Render as Rich Text."""
        if self.role == "user":
            line = Text()
            line.append(f"  [{self.timestamp}] ", style="dim")
            line.append("YOU: ", style="bold bright_green")
            line.append(self.content, style="white")
            return line
        elif self.role == "tars":
            line = Text()
            line.append(f"  [{self.timestamp}] ", style="dim")
            line.append("TARS: ", style="bold cyan")
            line.append(self.content, style="bright_white")
            return line
        else:
            line = Text()
            line.append(f"  [{self.timestamp}] ", style="dim")
            line.append(f"{self.role.upper()}: ", style="bold yellow")
            line.append(self.content, style="dim white")
            return line


# ---------------------------------------------------------------------------
# TARS Terminal
# ---------------------------------------------------------------------------

class TarsTerminal:
    """Rich terminal interface for the TARS agent.

    Provides a structured terminal display with EVA eyes, conversation
    log, status bar, and permission prompts.

    Usage::

        terminal = TarsTerminal(humor_level=75)
        terminal.set_state(AgentState.LISTENING)
        terminal.add_message("user", "Hello TARS!")
        terminal.add_message("tars", "Hello. I read you.")
        terminal.print_display()
    """

    MAX_MESSAGES = 20

    def __init__(
        self,
        humor_level: int = 75,
        console: Optional[Console] = None,
    ) -> None:
        self._console = console or Console()
        self._eyes = EvaEyes(humor_level=humor_level)
        self._humor_level = humor_level
        self._messages: list[Message] = []
        self._start_time = time.monotonic()
        self._waveform_levels: list[float] = []
        self._permission_pending: Optional[dict] = None

    # -- State --

    @property
    def eyes(self) -> EvaEyes:
        """Access the underlying EvaEyes renderer."""
        return self._eyes

    def set_state(self, state: AgentState) -> None:
        """Update the agent state (propagates to eyes)."""
        self._eyes.set_state(state)

    @property
    def state(self) -> AgentState:
        """Current agent state."""
        return self._eyes.state

    # -- Messages --

    def add_message(self, role: str, content: str) -> None:
        """Add a conversation message."""
        self._messages.append(Message(role, content))
        if len(self._messages) > self.MAX_MESSAGES:
            self._messages = self._messages[-self.MAX_MESSAGES:]

    def clear_messages(self) -> None:
        """Clear the conversation log."""
        self._messages.clear()

    @property
    def message_count(self) -> int:
        """Number of messages in the log."""
        return len(self._messages)

    # -- Waveform --

    def set_waveform(self, levels: list[float]) -> None:
        """Set audio waveform levels for visualization."""
        self._waveform_levels = levels

    def clear_waveform(self) -> None:
        """Clear the audio waveform."""
        self._waveform_levels = []

    # -- Permission --

    def show_permission(
        self,
        action: str,
        description: str,
        risk_level: str = "MODERATE",
    ) -> None:
        """Show a permission prompt overlay."""
        self._permission_pending = {
            "action": action,
            "description": description,
            "risk_level": risk_level,
        }
        self._eyes.set_state(AgentState.PERMISSION)

    def clear_permission(self) -> None:
        """Clear the permission prompt."""
        self._permission_pending = None
        self._eyes.set_state(AgentState.IDLE)

    # -- Rendering --

    def _render_header(self) -> Panel:
        """Render the TARS header bar."""
        header = Text()
        header.append(" ◆ ", style="bold cyan")
        header.append("T.A.R.S", style="bold bright_white")
        header.append("  —  ", style="dim")
        header.append("Technical Autonomous Reasoning System", style="dim cyan")

        return Panel(
            Align.center(header),
            style="cyan",
            padding=(0, 1),
        )

    def _render_status_bar(self) -> Table:
        """Render the bottom status bar."""
        uptime = time.monotonic() - self._start_time
        hours = int(uptime // 3600)
        minutes = int((uptime % 3600) // 60)
        seconds = int(uptime % 60)

        table = Table(show_header=False, show_edge=False, pad_edge=False, expand=True)
        table.add_column("status", ratio=1)
        table.add_column("humor", ratio=1, justify="center")
        table.add_column("uptime", ratio=1, justify="right")

        state_color = self._eyes.state_color
        state_label = self._eyes.state_label

        status_text = Text()
        status_text.append(" ◆ ", style=f"bold {state_color}")
        status_text.append(state_label, style=f"bold {state_color}")

        humor_text = Text()
        humor_text.append("Humor: ", style="dim")
        humor_text.append(f"{self._humor_level}%", style="bold white")

        uptime_text = Text()
        uptime_text.append("Uptime: ", style="dim")
        uptime_text.append(f"{hours:02d}:{minutes:02d}:{seconds:02d} ", style="white")

        table.add_row(status_text, humor_text, uptime_text)
        return table

    def _render_conversation(self) -> Panel:
        """Render the conversation log panel."""
        if not self._messages:
            content = Align.center(
                Text("No conversation yet.\n  Say something to TARS...", style="dim"),
                vertical="middle",
            )
        else:
            lines = [msg.to_text() for msg in self._messages[-10:]]
            content = Group(*lines)

        return Panel(
            content,
            title="[bold white]◆ Conversation[/]",
            border_style="dim cyan",
            padding=(1, 1),
        )

    def _render_waveform_panel(self) -> Optional[Panel]:
        """Render the audio waveform panel (only during SPEAKING)."""
        if self._eyes.state != AgentState.SPEAKING or not self._waveform_levels:
            return None

        waveform = render_waveform(
            self._waveform_levels,
            width=36,
            color="bright_cyan",
        )
        return Panel(
            Align.center(waveform),
            title="[bold bright_cyan]◆ Audio[/]",
            border_style="dim cyan",
            padding=(0, 1),
        )

    def render_full(self) -> Group:
        """Render the complete terminal display as a Rich Group.

        Returns a ``rich.console.Group`` containing all UI components,
        suitable for printing with ``console.print()``.
        """
        components = []

        # Header
        components.append(self._render_header())

        # Eyes
        components.append(Align.center(self._eyes.render()))

        # Permission prompt overlay (if active)
        if self._permission_pending:
            components.append(
                Align.center(
                    render_permission_prompt(**self._permission_pending)
                )
            )

        # Audio waveform (if speaking)
        waveform = self._render_waveform_panel()
        if waveform:
            components.append(Align.center(waveform))

        # Conversation log
        components.append(self._render_conversation())

        # Status bar
        components.append(self._render_status_bar())

        return Group(*components)

    def print_display(self, clear: bool = True) -> None:
        """Print the full display to the console.

        Args:
            clear: If True, clear the screen before printing.
        """
        if clear:
            self._console.clear()
        self._console.print(self.render_full())

    def print_eyes_only(self) -> None:
        """Print just the EVA eyes panel (for quick status display)."""
        self._console.print(Align.center(self._eyes.render()))
