"""
TARS Permission Manager

Implements a 3-tier permission system for the Human-in-the-Loop approval gate.

Permission Levels:
    🟢 SAFE       — Auto-approved. Read-only, non-destructive operations.
    🟡 MODERATE   — Requires user approval. Modifies state or installs packages.
    🔴 BLOCKED    — Always denied. Sensitive data, credentials, system-critical files.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable

logger = logging.getLogger("tars.permissions")


class PermissionLevel(Enum):
    """Permission tier for an action."""

    SAFE = "safe"           # 🟢 Auto-approve
    MODERATE = "moderate"   # 🟡 Ask permission
    BLOCKED = "blocked"     # 🔴 Always deny


@dataclass
class PermissionResult:
    """Result of a permission check."""

    level: PermissionLevel
    approved: bool
    reason: str
    action: str

    @property
    def denied(self) -> bool:
        return not self.approved


# Default action-to-permission mapping
# Maps tool/action names to their permission level
DEFAULT_ACTION_PERMISSIONS: dict[str, PermissionLevel] = {
    # 🟢 SAFE — Read-only, non-destructive
    "read_file": PermissionLevel.SAFE,
    "list_directory": PermissionLevel.SAFE,
    "get_system_info": PermissionLevel.SAFE,
    "search_files": PermissionLevel.SAFE,
    "open_url": PermissionLevel.SAFE,
    "screenshot": PermissionLevel.SAFE,
    "webcam_capture": PermissionLevel.SAFE,
    "get_process_list": PermissionLevel.SAFE,
    "get_clipboard": PermissionLevel.SAFE,

    # 🟡 MODERATE — Requires approval
    "write_file": PermissionLevel.MODERATE,
    "create_file": PermissionLevel.MODERATE,
    "delete_file": PermissionLevel.MODERATE,
    "move_file": PermissionLevel.MODERATE,
    "copy_file": PermissionLevel.MODERATE,
    "run_command": PermissionLevel.MODERATE,
    "install_package": PermissionLevel.MODERATE,
    "kill_process": PermissionLevel.MODERATE,
    "git_commit": PermissionLevel.MODERATE,
    "git_push": PermissionLevel.MODERATE,
    "modify_settings": PermissionLevel.MODERATE,
    "create_directory": PermissionLevel.MODERATE,
    "delete_directory": PermissionLevel.MODERATE,
    "navigate_to": PermissionLevel.MODERATE,
    "click_element": PermissionLevel.MODERATE,
    "fill_input": PermissionLevel.MODERATE,
    "execute_javascript": PermissionLevel.MODERATE,

    # 🔴 BLOCKED — Always denied
    "access_credentials": PermissionLevel.BLOCKED,
    "read_env_file": PermissionLevel.BLOCKED,
    "modify_system_files": PermissionLevel.BLOCKED,
    "access_ssh_keys": PermissionLevel.BLOCKED,
    "access_browser_passwords": PermissionLevel.BLOCKED,
    "format_disk": PermissionLevel.BLOCKED,
    "modify_registry": PermissionLevel.BLOCKED,
}

# Paths that are always blocked (sensitive locations)
BLOCKED_PATHS: list[str] = [
    ".ssh",
    ".gnupg",
    ".env",
    ".env.local",
    "credentials",
    "secrets",
    ".aws",
    ".azure",
    "id_rsa",
    "id_ed25519",
    ".git-credentials",
]


@dataclass
class PermissionManager:
    """Manages the Human-in-the-Loop permission system for TARS.

    Attributes:
        action_permissions: Mapping of action names to their permission level.
        auto_approve_session: If True, skip approval prompts for MODERATE actions.
        approval_callback: Async function called to get user approval.
            Receives (action, description) and returns True/False.
        audit_log: List of all permission decisions made during the session.
    """

    action_permissions: dict[str, PermissionLevel] = field(
        default_factory=lambda: dict(DEFAULT_ACTION_PERMISSIONS)
    )
    auto_approve_session: bool = False
    approval_callback: Callable[[str, str], asyncio.Future[bool]] | None = None
    audit_log: list[PermissionResult] = field(default_factory=list)

    def get_level(self, action: str) -> PermissionLevel:
        """Get the permission level for an action.

        Unknown actions default to MODERATE (ask permission).
        """
        return self.action_permissions.get(action, PermissionLevel.MODERATE)

    def is_path_blocked(self, path: str) -> bool:
        """Check if a file path involves sensitive/blocked locations."""
        path_lower = path.lower().replace("\\", "/")
        return any(blocked in path_lower for blocked in BLOCKED_PATHS)

    async def check_permission(
        self,
        action: str,
        description: str,
        target_path: str | None = None,
    ) -> PermissionResult:
        """Check if an action is permitted and request approval if needed.

        Args:
            action: The action identifier (e.g., "write_file", "run_command").
            description: Human-readable description of what will be done.
            target_path: Optional file/directory path involved in the action.

        Returns:
            PermissionResult with the decision.
        """
        # Check if path is blocked first
        if target_path and self.is_path_blocked(target_path):
            result = PermissionResult(
                level=PermissionLevel.BLOCKED,
                approved=False,
                reason=f"Path '{target_path}' contains sensitive data and is blocked.",
                action=action,
            )
            self._log_decision(result)
            return result

        level = self.get_level(action)

        if level == PermissionLevel.SAFE:
            result = PermissionResult(
                level=level,
                approved=True,
                reason="Safe action — auto-approved.",
                action=action,
            )
            self._log_decision(result)
            return result

        if level == PermissionLevel.BLOCKED:
            result = PermissionResult(
                level=level,
                approved=False,
                reason=f"Action '{action}' is blocked for security reasons.",
                action=action,
            )
            self._log_decision(result)
            return result

        # MODERATE — need user approval
        if self.auto_approve_session:
            result = PermissionResult(
                level=level,
                approved=True,
                reason="Session auto-approve is enabled.",
                action=action,
            )
            self._log_decision(result)
            return result

        # Request approval from user
        approved = await self._request_approval(action, description)
        result = PermissionResult(
            level=level,
            approved=approved,
            reason="User approved." if approved else "User denied.",
            action=action,
        )
        self._log_decision(result)
        return result

    async def _request_approval(self, action: str, description: str) -> bool:
        """Request user approval for an action.

        Uses the approval_callback if set, otherwise falls back to
        terminal input (for Phase 1).
        """
        if self.approval_callback:
            return await self.approval_callback(action, description)

        # Fallback: simple terminal prompt (will be replaced by EVA UI in Phase 4)
        logger.info(f"Permission requested: [{action}] {description}")
        try:
            response = await asyncio.to_thread(
                input,
                f"\n🔒 TARS needs permission:\n"
                f"   Action: {action}\n"
                f"   Detail: {description}\n"
                f"   Allow? (y/n): ",
            )
            return response.strip().lower() in ("y", "yes")
        except (EOFError, KeyboardInterrupt):
            return False

    def _log_decision(self, result: PermissionResult) -> None:
        """Log a permission decision to the audit trail."""
        self.audit_log.append(result)
        emoji = "✅" if result.approved else "❌"
        logger.info(
            f"{emoji} [{result.level.value}] {result.action}: {result.reason}"
        )

    def get_audit_summary(self) -> dict[str, int]:
        """Get a summary of permission decisions made in this session."""
        approved = sum(1 for r in self.audit_log if r.approved)
        denied = sum(1 for r in self.audit_log if r.denied)
        return {
            "total": len(self.audit_log),
            "approved": approved,
            "denied": denied,
            "safe_auto": sum(
                1
                for r in self.audit_log
                if r.level == PermissionLevel.SAFE and r.approved
            ),
            "moderate_approved": sum(
                1
                for r in self.audit_log
                if r.level == PermissionLevel.MODERATE and r.approved
            ),
            "blocked": sum(
                1
                for r in self.audit_log
                if r.level == PermissionLevel.BLOCKED
            ),
        }
