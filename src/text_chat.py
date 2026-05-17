"""
TARS Agent — Terminal Text I/O Chat

A standalone text-based chat interface for TARS that works without
LiveKit voice infrastructure. Uses NVIDIA NIM (OpenAI-compatible)
directly for LLM inference.

This provides:
  - Pure terminal text I/O (no voice, no LiveKit room needed)
  - TARS personality and system prompt
  - Rich-formatted conversation with EVA Eyes
  - Session memory persistence
  - Command history logging
  - Permission system integration

Usage::

    uv run src/text_chat.py               # Start text chat
    uv run src/text_chat.py --headless     # No EVA Eyes UI
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel
from rich.text import Text

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

from tars.personality import build_system_prompt
from tars.config import TarsConfig, load_config
from tars.session import SessionManager, Session, HistoryEntry
from tars.logging import setup_logging, CommandHistory
from tars.ui.eva_eyes import EvaEyes, AgentState
from tars.ui.terminal import TarsTerminal, Message

load_dotenv(".env.local")

logger = logging.getLogger("tars.text_chat")


# ---------------------------------------------------------------------------
# LLM Client (OpenAI-compatible)
# ---------------------------------------------------------------------------

async def chat_with_llm(
    messages: list[dict],
    api_key: str,
    model: str,
    base_url: str = "https://integrate.api.nvidia.com/v1",
) -> str:
    """Send messages to NVIDIA NIM and get a response.

    Uses aiohttp for async HTTP — no openai SDK required.
    """
    import aiohttp

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    payload = {
        "model": model,
        "messages": messages,
        "max_tokens": 1024,
        "temperature": 0.7,
    }

    async with aiohttp.ClientSession() as http_session:
        async with http_session.post(
            f"{base_url}/chat/completions",
            json=payload,
            headers=headers,
        ) as resp:
            if resp.status != 200:
                error_text = await resp.text()
                return f"[API Error {resp.status}]: {error_text[:200]}"

            data = await resp.json()
            return data["choices"][0]["message"]["content"]


# ---------------------------------------------------------------------------
# Text Chat Loop
# ---------------------------------------------------------------------------

async def text_chat_loop(headless: bool = False) -> None:
    """Run the TARS text chat in the terminal."""

    # Load config
    config = load_config()
    setup_logging(level=config.log_level)

    console = Console()
    eyes = EvaEyes() if not headless else None
    terminal = TarsTerminal(console) if not headless else None

    # Session setup
    session_mgr = SessionManager(Path(config.session_dir))
    session = session_mgr.create_session(metadata={"mode": "text"})
    cmd_history = CommandHistory(
        Path(config.session_dir).parent / "history.jsonl",
        max_entries=config.max_history,
    )

    # API setup
    api_key = os.getenv("NVIDIA_API_KEY", "")
    model = config.llm_model

    if not api_key:
        console.print(
            Panel(
                "[bold red]NVIDIA_API_KEY not set![/]\n\n"
                "Set it in .env.local or as environment variable.\n"
                "Text chat requires an API key for LLM inference.",
                title="⚠️ Configuration Error",
                border_style="red",
            )
        )
        return

    # System prompt
    system_prompt = build_system_prompt(humor_level=config.humor_level)
    messages: list[dict] = [{"role": "system", "content": system_prompt}]

    # Banner
    console.print()
    console.print(
        Panel(
            Text.from_markup(
                "[bold bright_cyan]╔══════════════════════════════════════╗[/]\n"
                "[bold bright_cyan]║[/]        [bold white]T A R S   v0.1.0[/]           [bold bright_cyan]║[/]\n"
                "[bold bright_cyan]║[/]   [dim]Text Chat Mode — Terminal I/O[/]   [bold bright_cyan]║[/]\n"
                "[bold bright_cyan]╚══════════════════════════════════════╝[/]\n\n"
                f"[dim]Model:[/] [bold]{model}[/]\n"
                f"[dim]Humor:[/] [bold]{config.humor_level}%[/]\n"
                f"[dim]Session:[/] [bold]{session.session_id}[/]\n\n"
                "[dim]Commands: /quit, /history, /clear, /humor <level>[/]"
            ),
            border_style="bright_cyan",
            padding=(1, 2),
        )
    )
    console.print()

    if eyes:
        eyes.set_state(AgentState.IDLE)

    # Generate initial greeting
    if eyes:
        eyes.set_state(AgentState.THINKING)
    greeting_msgs = messages + [
        {"role": "user", "content": "Greet me. Be concise and in character as TARS."}
    ]
    greeting = await chat_with_llm(greeting_msgs, api_key, model)
    messages.append({"role": "assistant", "content": greeting})
    session.add_entry(HistoryEntry.now("tars", greeting))

    if eyes:
        eyes.set_state(AgentState.SPEAKING)

    console.print(f"  [bold bright_cyan]TARS:[/] {greeting}\n")

    if eyes:
        eyes.set_state(AgentState.IDLE)

    # Main loop
    while True:
        try:
            user_input = await asyncio.to_thread(
                input, "  [You]: "
            )
        except (EOFError, KeyboardInterrupt):
            console.print("\n  [dim]Session ended.[/]")
            break

        user_input = user_input.strip()
        if not user_input:
            continue

        # Handle slash commands
        if user_input.startswith("/"):
            cmd = user_input.lower()

            if cmd in ("/quit", "/exit", "/q"):
                console.print("  [dim]TARS: Until next time.[/]")
                break

            elif cmd == "/history":
                recent = cmd_history.recent(10)
                if recent:
                    console.print("\n  [bold]Recent commands:[/]")
                    for r in recent:
                        console.print(f"    [dim]{r.timestamp[:19]}[/] {r.command}")
                else:
                    console.print("  [dim]No command history yet.[/]")
                console.print()
                continue

            elif cmd == "/clear":
                messages = [{"role": "system", "content": system_prompt}]
                console.print("  [dim]Context cleared.[/]\n")
                continue

            elif cmd.startswith("/humor"):
                parts = cmd.split()
                if len(parts) == 2 and parts[1].isdigit():
                    level = max(0, min(100, int(parts[1])))
                    config.humor_level = level
                    system_prompt = build_system_prompt(humor_level=level)
                    messages[0] = {"role": "system", "content": system_prompt}
                    console.print(f"  [dim]Humor level set to {level}%[/]\n")
                else:
                    console.print(f"  [dim]Current humor: {config.humor_level}%. Usage: /humor <0-100>[/]\n")
                continue

            else:
                console.print(f"  [dim]Unknown command: {cmd}[/]\n")
                continue

        # Record user message
        messages.append({"role": "user", "content": user_input})
        session.add_entry(HistoryEntry.now("user", user_input))
        cmd_history.record(user_input)

        # Get LLM response
        if eyes:
            eyes.set_state(AgentState.THINKING)
            console.print(eyes.render())

        try:
            response = await chat_with_llm(messages, api_key, model)
        except Exception as e:
            response = f"[Error communicating with LLM: {e}]"
            if eyes:
                eyes.set_state(AgentState.ERROR)
                console.print(eyes.render())

        messages.append({"role": "assistant", "content": response})
        session.add_entry(HistoryEntry.now("tars", response))

        if eyes:
            eyes.set_state(AgentState.SPEAKING)
            console.print(eyes.render())

        from rich.markdown import Markdown
        console.print("  [bold bright_cyan]TARS:[/]")
        console.print(Markdown(response))
        console.print()

        if eyes:
            eyes.set_state(AgentState.IDLE)

    # Save session on exit
    session_mgr.save_session(session)
    console.print(
        f"  [dim]Session saved: {session.session_id} "
        f"({session.message_count} messages)[/]\n"
    )


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------

def main():
    """CLI entry for text chat."""
    headless = "--headless" in sys.argv
    asyncio.run(text_chat_loop(headless=headless))


if __name__ == "__main__":
    main()
