"""
TARS Agent — Human-in-the-Loop Terminal Prompt

Bridges the PermissionManager with the EVA Eyes terminal UI.
Provides a Rich-rendered permission prompt with Y/N/A input handling,
replacing the basic text fallback in the PermissionManager.

Usage::

    from tars.ui.hil_prompt import create_hil_callback

    permission_manager = PermissionManager(
        approval_callback=create_hil_callback(console, eyes)
    )
"""

from __future__ import annotations

import asyncio
import logging
from typing import Optional

from rich.console import Console

from tars.ui.eva_eyes import (
    AgentState,
    EvaEyes,
    render_permission_prompt,
)

logger = logging.getLogger("tars.hil")


async def _terminal_approval_prompt(
    action: str,
    description: str,
    console: Console,
    eyes: Optional[EvaEyes] = None,
) -> bool:
    """Render a Rich permission prompt and wait for user input.

    Args:
        action: The action name (e.g., "run_command").
        description: Human-readable description.
        console: Rich Console instance.
        eyes: Optional EvaEyes to update state visually.

    Returns:
        True if user approved, False otherwise.
    """
    # Update eyes to PERMISSION state
    previous_state = None
    if eyes:
        previous_state = eyes.state
        eyes.set_state(AgentState.PERMISSION)
        eyes.set_subtitle(f"{action}: {description[:60]}")

    # Render the permission panel
    panel = render_permission_prompt(action, description, risk_level="MODERATE")
    console.print()
    console.print(panel)

    # Get user input (async-safe via to_thread)
    try:
        response = await asyncio.to_thread(
            input,
            "\n  ➤ Your decision (Y/N/A): ",
        )
        choice = response.strip().lower()

        if choice in ("y", "yes"):
            logger.info("✅ User APPROVED: %s", action)
            approved = True
        elif choice in ("a", "always"):
            logger.info("✅ User ALWAYS-APPROVED: %s (session auto-approve ON)", action)
            approved = True
            # Note: The caller should set auto_approve_session = True
            # when "always" is selected. We return True here and signal
            # via a special attribute.
            _terminal_approval_prompt._last_was_always = True  # type: ignore[attr-defined]
        else:
            logger.info("❌ User DENIED: %s", action)
            approved = False
    except (EOFError, KeyboardInterrupt):
        logger.warning("⚠️ Permission prompt interrupted — defaulting to DENIED")
        approved = False

    # Restore eyes state
    if eyes and previous_state:
        eyes.set_state(previous_state)
        eyes.set_subtitle(None)

    return approved


# Reset the always flag
_terminal_approval_prompt._last_was_always = False  # type: ignore[attr-defined]


def create_hil_callback(
    console: Optional[Console] = None,
    eyes: Optional[EvaEyes] = None,
) -> callable:
    """Create an approval callback for the PermissionManager.

    Returns an async function compatible with
    ``PermissionManager.approval_callback``.

    Args:
        console: Rich Console. Creates one if not provided.
        eyes: Optional EvaEyes for visual state feedback.

    Returns:
        An async callback ``(action, description) -> bool``.
    """
    _console = console or Console()

    async def _callback(action: str, description: str) -> bool:
        _terminal_approval_prompt._last_was_always = False  # type: ignore[attr-defined]
        result = await _terminal_approval_prompt(
            action, description, _console, eyes
        )
        return result

    return _callback


def was_always_approved() -> bool:
    """Check if the last approval used 'Always' mode.

    Call this after an approval to decide whether to enable
    ``auto_approve_session`` on the PermissionManager.
    """
    result = getattr(_terminal_approval_prompt, "_last_was_always", False)
    _terminal_approval_prompt._last_was_always = False  # type: ignore[attr-defined]
    return result
