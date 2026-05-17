"""
TARS Agent — System Command Execution Tool

Allows TARS to execute shell commands on the user's computer.
All command execution requires MODERATE permission (user approval)
unless explicitly blocked by the safety filter.

Dangerous commands (format, shutdown, registry edits, etc.) are
always BLOCKED and will never execute regardless of user input.
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
from pathlib import Path

from livekit.agents import RunContext, function_tool
from livekit.agents.llm import ToolError

from tars.permissions import PermissionManager

logger = logging.getLogger("tars.tools.system_cmd")


# ---------------------------------------------------------------------------
# Safety: commands that are ALWAYS blocked (case-insensitive match)
# ---------------------------------------------------------------------------

BLOCKED_COMMANDS: list[str] = [
    # Disk / partition destruction
    "format",
    "diskpart",
    "fdisk",
    "mkfs",
    "dd",
    # Shutdown / restart
    "shutdown",
    "restart",
    "reboot",
    "halt",
    "poweroff",
    # Windows registry
    "reg",
    "regedit",
    # User / account manipulation
    "net user",
    "net localgroup",
    "useradd",
    "userdel",
    "passwd",
    # Recursive force delete from root
    "rm -rf /",
    "rm -rf /*",
    "del /s /q c:\\",
    "rmdir /s /q c:\\",
    # Credential / secret harvesting
    "mimikatz",
    "lazagne",
    "credential",
    # Firewall / network manipulation
    "netsh advfirewall",
    "iptables",
    "ufw",
    # Service manipulation
    "sc delete",
    "sc stop",
    "systemctl disable",
    # Crypto mining
    "xmrig",
    "minerd",
    "cpuminer",
]

# Patterns that indicate dangerous intent (regex, case-insensitive)
BLOCKED_PATTERNS: list[str] = [
    r">\s*/dev/sd",                # overwrite disk device
    r"mkfs\.",                     # format filesystem
    r":(){ :\|:& };:",             # fork bomb
    r"rm\s+-rf\s+/(?!\w)",         # rm -rf / (but not /some/dir)
    r"del\s+/[sfq]+\s+c:\\\\",     # del /s /q c:\
]


def _get_permission_manager(context: RunContext) -> PermissionManager:
    """Get the PermissionManager from the session userdata."""
    return context.userdata.get("permission_manager", PermissionManager())


def is_command_blocked(command: str) -> str | None:
    """Check if a command matches the blocklist.

    Returns the reason string if blocked, or None if allowed.
    """
    cmd_lower = command.lower().strip()

    # Check exact blocked commands
    for blocked in BLOCKED_COMMANDS:
        if cmd_lower.startswith(blocked.lower()):
            return f"Command '{blocked}' is blocked for safety."

    # Check regex patterns
    for pattern in BLOCKED_PATTERNS:
        if re.search(pattern, cmd_lower):
            return "Command matches a dangerous pattern and is blocked."

    return None


class SystemCommandMixin:
    """Mixin providing system command execution tools for a TARS Agent.

    Tools:
        - run_command: Execute a shell command (MODERATE — requires permission)
        - run_powershell: Execute a PowerShell script (MODERATE — requires permission)
        - get_running_processes: List running processes (SAFE)
        - kill_process: Kill a process by name or PID (MODERATE — requires permission)
    """

    @function_tool()
    async def run_command(
        self,
        context: RunContext,
        command: str,
        working_directory: str | None = None,
        timeout_seconds: int = 30,
    ) -> dict:
        """Execute a shell command on the user's computer and return the output.

        Args:
            command: The command to execute (e.g., "dir", "ls -la", "git status").
            working_directory: Optional directory to run the command in. Defaults to current dir.
            timeout_seconds: Max time in seconds before the command is killed (default 30).
        """
        # Safety check — blocked commands are ALWAYS denied
        blocked_reason = is_command_blocked(command)
        if blocked_reason:
            raise ToolError(f"🔴 BLOCKED: {blocked_reason}")

        # Permission check — all command execution requires approval
        pm = _get_permission_manager(context)
        perm = await pm.check_permission(
            "run_command",
            f"Execute: `{command}`" + (f" in {working_directory}" if working_directory else ""),
        )

        if perm.denied:
            raise ToolError(f"Permission denied: {perm.reason}")

        # Disallow interruptions — command execution should not be cancelled mid-run
        context.disallow_interruptions()

        # Resolve working directory
        cwd = None
        if working_directory:
            cwd = Path(working_directory).expanduser().resolve()
            if not cwd.exists():
                raise ToolError(f"Working directory not found: {working_directory}")
            if not cwd.is_dir():
                raise ToolError(f"Not a directory: {working_directory}")

        try:
            process = await asyncio.create_subprocess_shell(
                command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=str(cwd) if cwd else None,
                env={**os.environ},
            )

            try:
                stdout, stderr = await asyncio.wait_for(
                    process.communicate(),
                    timeout=timeout_seconds,
                )
            except asyncio.TimeoutError:
                process.kill()
                await process.wait()
                raise ToolError(
                    f"Command timed out after {timeout_seconds}s and was killed: `{command}`"
                )

            stdout_str = stdout.decode("utf-8", errors="replace").strip()
            stderr_str = stderr.decode("utf-8", errors="replace").strip()

            # Truncate output to prevent context bloat (max ~4000 chars)
            max_len = 4000
            if len(stdout_str) > max_len:
                stdout_str = stdout_str[:max_len] + f"\n... (truncated, {len(stdout_str)} total chars)"
            if len(stderr_str) > max_len:
                stderr_str = stderr_str[:max_len] + f"\n... (truncated, {len(stderr_str)} total chars)"

            return {
                "command": command,
                "exit_code": process.returncode,
                "stdout": stdout_str or "(no output)",
                "stderr": stderr_str or "",
                "success": process.returncode == 0,
            }

        except ToolError:
            raise
        except Exception as e:
            raise ToolError(f"Error executing command: {e}") from e

    @function_tool()
    async def run_powershell(
        self,
        context: RunContext,
        script: str,
        timeout_seconds: int = 30,
    ) -> dict:
        """Execute a PowerShell script on the user's Windows computer.

        Args:
            script: The PowerShell script or command to execute.
            timeout_seconds: Max time in seconds before the script is killed (default 30).
        """
        # Safety check
        blocked_reason = is_command_blocked(script)
        if blocked_reason:
            raise ToolError(f"🔴 BLOCKED: {blocked_reason}")

        # Permission check
        pm = _get_permission_manager(context)
        perm = await pm.check_permission(
            "run_command",
            f"Execute PowerShell: `{script[:200]}`",
        )

        if perm.denied:
            raise ToolError(f"Permission denied: {perm.reason}")

        context.disallow_interruptions()

        # Wrap in powershell -Command
        full_command = f'powershell -NoProfile -NonInteractive -Command "{script}"'

        try:
            process = await asyncio.create_subprocess_shell(
                full_command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env={**os.environ},
            )

            try:
                stdout, stderr = await asyncio.wait_for(
                    process.communicate(),
                    timeout=timeout_seconds,
                )
            except asyncio.TimeoutError:
                process.kill()
                await process.wait()
                raise ToolError(
                    f"PowerShell script timed out after {timeout_seconds}s and was killed."
                )

            stdout_str = stdout.decode("utf-8", errors="replace").strip()
            stderr_str = stderr.decode("utf-8", errors="replace").strip()

            max_len = 4000
            if len(stdout_str) > max_len:
                stdout_str = stdout_str[:max_len] + "\n... (truncated)"
            if len(stderr_str) > max_len:
                stderr_str = stderr_str[:max_len] + "\n... (truncated)"

            return {
                "script": script[:200],
                "exit_code": process.returncode,
                "stdout": stdout_str or "(no output)",
                "stderr": stderr_str or "",
                "success": process.returncode == 0,
            }

        except ToolError:
            raise
        except Exception as e:
            raise ToolError(f"Error executing PowerShell: {e}") from e

    @function_tool()
    async def get_running_processes(
        self,
        context: RunContext,
        filter_name: str | None = None,
    ) -> dict:
        """List currently running processes on the user's computer.

        Args:
            filter_name: Optional filter — only show processes matching this name.
        """
        import psutil

        try:
            processes = []
            for proc in psutil.process_iter(["pid", "name", "cpu_percent", "memory_info"]):
                try:
                    info = proc.info
                    if filter_name and filter_name.lower() not in info["name"].lower():
                        continue
                    processes.append({
                        "pid": info["pid"],
                        "name": info["name"],
                        "cpu_percent": info.get("cpu_percent", 0.0),
                        "memory_mb": round(
                            info["memory_info"].rss / (1024 * 1024), 1
                        ) if info.get("memory_info") else 0,
                    })
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue

            # Sort by memory usage, show top 50
            processes.sort(key=lambda p: p["memory_mb"], reverse=True)
            return {
                "total_count": len(processes),
                "processes": processes[:50],
            }

        except ImportError:
            raise ToolError(
                "psutil is not installed. Cannot list processes. "
                "Install with: pip install psutil"
            )
        except Exception as e:
            raise ToolError(f"Error listing processes: {e}") from e

    @function_tool()
    async def kill_process(
        self,
        context: RunContext,
        process_name: str | None = None,
        pid: int | None = None,
    ) -> str:
        """Kill a running process by name or PID.

        Args:
            process_name: The name of the process to kill (e.g., "notepad.exe").
            pid: The process ID to kill. Either name or PID must be provided.
        """
        if not process_name and not pid:
            raise ToolError("Please provide either a process_name or pid to kill.")

        import psutil

        # Permission check
        pm = _get_permission_manager(context)
        target = process_name or f"PID {pid}"
        perm = await pm.check_permission(
            "kill_process",
            f"Kill process: {target}",
        )

        if perm.denied:
            raise ToolError(f"Permission denied: {perm.reason}")

        context.disallow_interruptions()

        try:
            killed = 0
            if pid:
                proc = psutil.Process(pid)
                proc.terminate()
                killed = 1
            elif process_name:
                for proc in psutil.process_iter(["name"]):
                    try:
                        if proc.info["name"].lower() == process_name.lower():
                            proc.terminate()
                            killed += 1
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        continue

            if killed == 0:
                return f"No process found matching '{target}'."
            return f"Successfully terminated {killed} process(es) matching '{target}'."

        except psutil.NoSuchProcess:
            raise ToolError(f"Process not found: {target}") from None
        except psutil.AccessDenied:
            raise ToolError(f"Access denied — cannot kill {target}. Try running as admin.") from None
        except ImportError:
            raise ToolError("psutil is not installed. Install with: pip install psutil")
        except Exception as e:
            raise ToolError(f"Error killing process: {e}") from e
