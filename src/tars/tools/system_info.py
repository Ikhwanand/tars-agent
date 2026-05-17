"""
TARS Agent — System Information Tool

Provides safe, read-only system information gathering.
All operations are PermissionLevel.SAFE (auto-approved).
"""

from __future__ import annotations

import logging
import os
import platform
import shutil

from livekit.agents import RunContext, function_tool
from livekit.agents.llm import ToolError

logger = logging.getLogger("tars.tools.system_info")


class SystemInfoMixin:
    """Mixin providing system information tools for a TARS Agent.

    All tools here are read-only and auto-approved (SAFE level).
    """

    @function_tool()
    async def get_system_info(
        self,
        context: RunContext,
    ) -> dict:
        """Get basic system information about the user's computer.
        Includes OS, hostname, CPU, memory, and disk usage.
        """
        try:
            disk = shutil.disk_usage("/")
            return {
                "os": platform.system(),
                "os_version": platform.version(),
                "hostname": platform.node(),
                "architecture": platform.machine(),
                "processor": platform.processor(),
                "python_version": platform.python_version(),
                "username": os.getlogin(),
                "disk_total_gb": round(disk.total / (1024**3), 1),
                "disk_free_gb": round(disk.free / (1024**3), 1),
                "disk_used_percent": round((disk.used / disk.total) * 100, 1),
            }
        except Exception as e:
            raise ToolError(f"Error getting system info: {e}")

    @function_tool()
    async def get_current_directory(
        self,
        context: RunContext,
    ) -> str:
        """Get the current working directory."""
        return os.getcwd()

    @function_tool()
    async def get_environment_variable(
        self,
        context: RunContext,
        name: str,
    ) -> str:
        """Get the value of a non-sensitive environment variable.

        Args:
            name: The name of the environment variable to read.
        """
        # Block sensitive env vars
        sensitive_prefixes = (
            "api_key", "api_secret", "password", "secret", "token",
            "credential", "livekit_api", "nvidia_api", "aws_", "azure_",
        )
        if name.lower().startswith(sensitive_prefixes) or "key" in name.lower():
            raise ToolError(
                f"Cannot read '{name}' — this appears to be a sensitive credential. "
                "Access to credentials is blocked for security."
            )

        value = os.getenv(name)
        if value is None:
            return f"Environment variable '{name}' is not set."
        return value
