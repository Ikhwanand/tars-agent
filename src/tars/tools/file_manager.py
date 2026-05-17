"""
TARS Agent — File Manager Tool

Provides basic file system operations with Human-in-the-Loop permission checks.
This is the first tool implementation, demonstrating the permission gate pattern
that all future tools will follow.
"""

from __future__ import annotations

import logging
from pathlib import Path

from livekit.agents import RunContext, function_tool
from livekit.agents.llm import ToolError

from tars.permissions import PermissionManager

logger = logging.getLogger("tars.tools.file_manager")


def _get_permission_manager(context: RunContext) -> PermissionManager:
    """Get the PermissionManager from the session userdata."""
    return context.userdata.get("permission_manager", PermissionManager())


class FileManagerMixin:
    """Mixin providing file management tools for a TARS Agent.

    Tools:
        - list_directory: List contents of a directory (SAFE)
        - read_file: Read contents of a file (SAFE)
        - write_file: Write content to a file (MODERATE — requires permission)
        - create_directory: Create a new directory (MODERATE — requires permission)
    """

    @function_tool()
    async def list_directory(
        self,
        context: RunContext,
        path: str,
    ) -> dict:
        """List the contents of a directory on the user's computer.

        Args:
            path: The absolute or relative path to the directory to list.
        """
        pm = _get_permission_manager(context)
        perm = await pm.check_permission("list_directory", f"List contents of: {path}", path)

        if perm.denied:
            raise ToolError(f"Permission denied: {perm.reason}")

        try:
            target = Path(path).expanduser().resolve()
            if not target.exists():
                raise ToolError(f"Directory not found: {path}")
            if not target.is_dir():
                raise ToolError(f"Not a directory: {path}")

            entries = []
            for entry in sorted(target.iterdir()):
                entry_type = "dir" if entry.is_dir() else "file"
                size = entry.stat().st_size if entry.is_file() else None
                entries.append({
                    "name": entry.name,
                    "type": entry_type,
                    "size_bytes": size,
                })

            return {
                "path": str(target),
                "count": len(entries),
                "entries": entries[:50],  # Limit to avoid context bloat
            }
        except PermissionError as exc:
            raise ToolError(f"OS permission denied for: {path}") from exc
        except Exception as e:
            raise ToolError(f"Error listing directory: {e}") from e

    @function_tool()
    async def read_file(
        self,
        context: RunContext,
        path: str,
        max_lines: int = 100,
    ) -> dict:
        """Read the contents of a text file on the user's computer.

        Args:
            path: The absolute or relative path to the file to read.
            max_lines: Maximum number of lines to read (default 100, to keep context small).
        """
        pm = _get_permission_manager(context)
        perm = await pm.check_permission("read_file", f"Read file: {path}", path)

        if perm.denied:
            raise ToolError(f"Permission denied: {perm.reason}")

        try:
            target = Path(path).expanduser().resolve()
            if not target.exists():
                raise ToolError(f"File not found: {path}")
            if not target.is_file():
                raise ToolError(f"Not a file: {path}")

            # Read with line limit to prevent context bloat
            lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
            truncated = len(lines) > max_lines
            content = "\n".join(lines[:max_lines])

            return {
                "path": str(target),
                "total_lines": len(lines),
                "truncated": truncated,
                "content": content,
            }
        except PermissionError as exc:
            raise ToolError(f"OS permission denied for: {path}") from exc
        except UnicodeDecodeError as exc:
            raise ToolError(f"Cannot read binary file: {path}") from exc
        except Exception as e:
            raise ToolError(f"Error reading file: {e}") from e

    @function_tool()
    async def write_file(
        self,
        context: RunContext,
        path: str,
        content: str,
    ) -> str:
        """Write content to a file on the user's computer. Creates the file if it doesn't exist.

        Args:
            path: The absolute or relative path to the file to write.
            content: The text content to write to the file.
        """
        pm = _get_permission_manager(context)
        perm = await pm.check_permission(
            "write_file",
            f"Write to file: {path} ({len(content)} characters)",
            path,
        )

        if perm.denied:
            raise ToolError(f"Permission denied: {perm.reason}")

        # Disallow interruptions for write operations
        context.disallow_interruptions()

        try:
            target = Path(path).expanduser().resolve()
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            return f"Successfully wrote {len(content)} characters to {target}"
        except PermissionError as exc:
            raise ToolError(f"OS permission denied for: {path}") from exc
        except Exception as e:
            raise ToolError(f"Error writing file: {e}") from e

    @function_tool()
    async def create_directory(
        self,
        context: RunContext,
        path: str,
    ) -> str:
        """Create a new directory on the user's computer.

        Args:
            path: The absolute or relative path for the new directory.
        """
        pm = _get_permission_manager(context)
        perm = await pm.check_permission(
            "create_directory",
            f"Create directory: {path}",
            path,
        )

        if perm.denied:
            raise ToolError(f"Permission denied: {perm.reason}")

        context.disallow_interruptions()

        try:
            target = Path(path).expanduser().resolve()
            target.mkdir(parents=True, exist_ok=True)
            return f"Directory created: {target}"
        except PermissionError as exc:
            raise ToolError(f"OS permission denied for: {path}") from exc
        except Exception as e:
            raise ToolError(f"Error creating directory: {e}") from e
