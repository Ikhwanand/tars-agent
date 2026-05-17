"""
TARS Agent — Permission System Tests

Unit tests for the 3-tier permission system (SAFE / MODERATE / BLOCKED).
These tests validate the core permission logic without requiring any API keys.
"""

from __future__ import annotations

import asyncio
import pytest

from tars.permissions.manager import (
    DEFAULT_ACTION_PERMISSIONS,
    PermissionLevel,
    PermissionManager,
    PermissionResult,
)


# ---------------------------------------------------------------------------
# Test PermissionLevel enum
# ---------------------------------------------------------------------------

class TestPermissionLevel:
    """Test that permission levels are correctly defined."""

    def test_safe_value(self):
        assert PermissionLevel.SAFE.value == "safe"

    def test_moderate_value(self):
        assert PermissionLevel.MODERATE.value == "moderate"

    def test_blocked_value(self):
        assert PermissionLevel.BLOCKED.value == "blocked"

    def test_all_levels_exist(self):
        levels = [level.value for level in PermissionLevel]
        assert "safe" in levels
        assert "moderate" in levels
        assert "blocked" in levels


# ---------------------------------------------------------------------------
# Test PermissionResult
# ---------------------------------------------------------------------------

class TestPermissionResult:
    """Test PermissionResult data class."""

    def test_approved_result(self):
        result = PermissionResult(
            level=PermissionLevel.SAFE,
            approved=True,
            reason="Auto-approved",
            action="read_file",
        )
        assert result.approved is True
        assert result.denied is False

    def test_denied_result(self):
        result = PermissionResult(
            level=PermissionLevel.BLOCKED,
            approved=False,
            reason="Blocked",
            action="access_credentials",
        )
        assert result.approved is False
        assert result.denied is True


# ---------------------------------------------------------------------------
# Test Default Action Mappings
# ---------------------------------------------------------------------------

class TestDefaultActionPermissions:
    """Verify the default action-to-permission mapping is correct."""

    def test_safe_actions(self):
        safe_actions = [
            "read_file", "list_directory", "get_system_info",
            "search_files", "screenshot", "webcam_capture",
        ]
        for action in safe_actions:
            assert DEFAULT_ACTION_PERMISSIONS[action] == PermissionLevel.SAFE, (
                f"{action} should be SAFE"
            )

    def test_moderate_actions(self):
        moderate_actions = [
            "write_file", "delete_file", "run_command",
            "install_package", "git_commit", "git_push",
        ]
        for action in moderate_actions:
            assert DEFAULT_ACTION_PERMISSIONS[action] == PermissionLevel.MODERATE, (
                f"{action} should be MODERATE"
            )

    def test_blocked_actions(self):
        blocked_actions = [
            "access_credentials", "read_env_file", "modify_system_files",
            "access_ssh_keys", "access_browser_passwords",
        ]
        for action in blocked_actions:
            assert DEFAULT_ACTION_PERMISSIONS[action] == PermissionLevel.BLOCKED, (
                f"{action} should be BLOCKED"
            )


# ---------------------------------------------------------------------------
# Test PermissionManager
# ---------------------------------------------------------------------------

class TestPermissionManager:
    """Test the PermissionManager logic."""

    def test_get_level_known_action(self):
        pm = PermissionManager()
        assert pm.get_level("read_file") == PermissionLevel.SAFE
        assert pm.get_level("write_file") == PermissionLevel.MODERATE
        assert pm.get_level("access_credentials") == PermissionLevel.BLOCKED

    def test_get_level_unknown_action_defaults_to_moderate(self):
        """Unknown actions should default to MODERATE (ask permission)."""
        pm = PermissionManager()
        assert pm.get_level("unknown_action") == PermissionLevel.MODERATE
        assert pm.get_level("do_something_weird") == PermissionLevel.MODERATE

    @pytest.mark.asyncio
    async def test_safe_action_auto_approved(self):
        """SAFE actions should be automatically approved."""
        pm = PermissionManager()
        result = await pm.check_permission("read_file", "Read a text file")
        assert result.approved is True
        assert result.level == PermissionLevel.SAFE

    @pytest.mark.asyncio
    async def test_blocked_action_always_denied(self):
        """BLOCKED actions should always be denied."""
        pm = PermissionManager()
        result = await pm.check_permission(
            "access_credentials", "Access stored credentials"
        )
        assert result.approved is False
        assert result.level == PermissionLevel.BLOCKED

    @pytest.mark.asyncio
    async def test_moderate_with_auto_approve_session(self):
        """MODERATE actions should auto-approve when session flag is set."""
        pm = PermissionManager(auto_approve_session=True)
        result = await pm.check_permission("write_file", "Write to test.txt")
        assert result.approved is True
        assert result.level == PermissionLevel.MODERATE

    @pytest.mark.asyncio
    async def test_moderate_with_callback_approved(self):
        """MODERATE actions should use the approval callback."""

        async def always_approve(action: str, desc: str) -> bool:
            return True

        pm = PermissionManager(
            approval_callback=lambda a, d: asyncio.coroutine(lambda: True)()
        )
        # Use a proper async callback
        pm.approval_callback = always_approve
        result = await pm.check_permission("write_file", "Write to output.txt")
        assert result.approved is True

    @pytest.mark.asyncio
    async def test_moderate_with_callback_denied(self):
        """MODERATE actions should respect denial from callback."""

        async def always_deny(action: str, desc: str) -> bool:
            return False

        pm = PermissionManager(approval_callback=always_deny)
        result = await pm.check_permission("delete_file", "Delete temp.txt")
        assert result.approved is False
        assert result.level == PermissionLevel.MODERATE

    @pytest.mark.asyncio
    async def test_blocked_path_overrides_safe_action(self):
        """A SAFE action on a blocked path should be denied."""
        pm = PermissionManager()
        result = await pm.check_permission(
            "read_file", "Read SSH key", target_path="/home/user/.ssh/id_rsa"
        )
        assert result.approved is False
        assert result.level == PermissionLevel.BLOCKED

    @pytest.mark.asyncio
    async def test_blocked_path_env_file(self):
        """Reading .env files should be blocked."""
        pm = PermissionManager()
        result = await pm.check_permission(
            "read_file", "Read env file", target_path="C:/project/.env.local"
        )
        assert result.approved is False

    def test_is_path_blocked(self):
        pm = PermissionManager()
        assert pm.is_path_blocked("/home/user/.ssh/id_rsa") is True
        assert pm.is_path_blocked("C:\\Users\\.aws\\credentials") is True
        assert pm.is_path_blocked("/home/user/.env") is True
        assert pm.is_path_blocked("/home/user/.env.local") is True
        assert pm.is_path_blocked("/home/user/documents/report.txt") is False
        assert pm.is_path_blocked("C:\\Projects\\myapp\\src\\main.py") is False


# ---------------------------------------------------------------------------
# Test Audit Log
# ---------------------------------------------------------------------------

class TestAuditLog:
    """Test the permission audit trail."""

    @pytest.mark.asyncio
    async def test_audit_log_records_decisions(self):
        pm = PermissionManager()
        await pm.check_permission("read_file", "Read config")
        await pm.check_permission("access_credentials", "Get password")

        assert len(pm.audit_log) == 2
        assert pm.audit_log[0].approved is True
        assert pm.audit_log[1].approved is False

    @pytest.mark.asyncio
    async def test_audit_summary(self):
        pm = PermissionManager(auto_approve_session=True)
        await pm.check_permission("read_file", "Read file")
        await pm.check_permission("write_file", "Write file")
        await pm.check_permission("access_credentials", "Get creds")

        summary = pm.get_audit_summary()
        assert summary["total"] == 3
        assert summary["approved"] == 2
        assert summary["denied"] == 1
        assert summary["safe_auto"] == 1
        assert summary["moderate_approved"] == 1
        assert summary["blocked"] == 1
