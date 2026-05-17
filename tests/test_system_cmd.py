"""
TARS Agent — System Command Tests

Tests for the system command execution tool including:
- Safety blocklist enforcement
- Permission gating
- Command execution
- Output truncation
- Process management
"""

from __future__ import annotations

import pytest

from tars.tools.system_cmd import (
    BLOCKED_COMMANDS,
    BLOCKED_PATTERNS,
    is_command_blocked,
)
from tars.permissions.manager import (
    PermissionLevel,
    PermissionManager,
)


# ---------------------------------------------------------------------------
# Safety Blocklist Tests
# ---------------------------------------------------------------------------

class TestBlockedCommands:
    """Test that the command safety filter correctly blocks dangerous commands."""

    def test_format_command_blocked(self):
        result = is_command_blocked("format C:")
        assert result is not None
        assert "blocked" in result.lower()

    def test_shutdown_command_blocked(self):
        result = is_command_blocked("shutdown /s /t 0")
        assert result is not None

    def test_reboot_command_blocked(self):
        result = is_command_blocked("reboot")
        assert result is not None

    def test_diskpart_blocked(self):
        result = is_command_blocked("diskpart")
        assert result is not None

    def test_registry_edit_blocked(self):
        result = is_command_blocked("reg add HKLM\\Software")
        assert result is not None

    def test_regedit_blocked(self):
        result = is_command_blocked("regedit")
        assert result is not None

    def test_rm_rf_root_blocked(self):
        result = is_command_blocked("rm -rf /")
        assert result is not None

    def test_net_user_blocked(self):
        result = is_command_blocked("net user admin password123 /add")
        assert result is not None

    def test_mimikatz_blocked(self):
        result = is_command_blocked("mimikatz")
        assert result is not None

    def test_case_insensitive_block(self):
        """Blocklist should be case-insensitive."""
        result = is_command_blocked("SHUTDOWN /s")
        assert result is not None

    def test_sc_delete_blocked(self):
        result = is_command_blocked("sc delete MyService")
        assert result is not None


class TestAllowedCommands:
    """Test that normal, safe commands are NOT blocked."""

    def test_dir_allowed(self):
        assert is_command_blocked("dir") is None

    def test_ls_allowed(self):
        assert is_command_blocked("ls -la") is None

    def test_git_status_allowed(self):
        assert is_command_blocked("git status") is None

    def test_python_version_allowed(self):
        assert is_command_blocked("python --version") is None

    def test_pip_list_allowed(self):
        assert is_command_blocked("pip list") is None

    def test_echo_allowed(self):
        assert is_command_blocked("echo hello world") is None

    def test_cat_file_allowed(self):
        assert is_command_blocked("cat README.md") is None

    def test_npm_install_allowed(self):
        assert is_command_blocked("npm install") is None

    def test_curl_allowed(self):
        assert is_command_blocked("curl https://example.com") is None

    def test_mkdir_allowed(self):
        assert is_command_blocked("mkdir new_folder") is None

    def test_rm_specific_file_allowed(self):
        """rm on a specific file (not root) should be allowed."""
        assert is_command_blocked("rm temp.txt") is None

    def test_empty_command_allowed(self):
        assert is_command_blocked("") is None


# ---------------------------------------------------------------------------
# Permission Integration Tests
# ---------------------------------------------------------------------------

class TestCommandPermissions:
    """Test that command execution respects the permission system."""

    def test_run_command_is_moderate(self):
        pm = PermissionManager()
        assert pm.get_level("run_command") == PermissionLevel.MODERATE

    def test_kill_process_is_moderate(self):
        pm = PermissionManager()
        assert pm.get_level("kill_process") == PermissionLevel.MODERATE

    @pytest.mark.asyncio
    async def test_run_command_denied_without_approval(self):
        """Without auto-approve or callback, command should prompt."""
        pm = PermissionManager(
            approval_callback=lambda a, d: _async_false()
        )
        result = await pm.check_permission("run_command", "Execute: `dir`")
        assert result.denied

    @pytest.mark.asyncio
    async def test_run_command_approved_with_auto_approve(self):
        """With auto-approve session, commands are auto-approved."""
        pm = PermissionManager(auto_approve_session=True)
        result = await pm.check_permission("run_command", "Execute: `dir`")
        assert result.approved

    @pytest.mark.asyncio
    async def test_run_command_approved_with_callback(self):
        """With an approving callback, command is approved."""
        pm = PermissionManager(
            approval_callback=lambda a, d: _async_true()
        )
        result = await pm.check_permission("run_command", "Execute: `dir`")
        assert result.approved


# ---------------------------------------------------------------------------
# Blocklist Coverage Tests
# ---------------------------------------------------------------------------

class TestBlocklistCoverage:
    """Ensure the blocklist and patterns are well-formed."""

    def test_blocked_commands_not_empty(self):
        assert len(BLOCKED_COMMANDS) > 10

    def test_blocked_patterns_not_empty(self):
        assert len(BLOCKED_PATTERNS) > 0

    def test_all_blocked_commands_are_lowercase_or_mixed(self):
        """All entries should be non-empty strings."""
        for cmd in BLOCKED_COMMANDS:
            assert isinstance(cmd, str)
            assert len(cmd) > 0

    def test_format_variants(self):
        """Test multiple dangerous format variants."""
        for cmd in ["format C:", "FORMAT D:", "format /q E:"]:
            assert is_command_blocked(cmd) is not None

    def test_shutdown_variants(self):
        """Test shutdown/reboot variants."""
        for cmd in ["shutdown", "shutdown /s", "shutdown -h now", "reboot", "halt", "poweroff"]:
            assert is_command_blocked(cmd) is not None


# ---------------------------------------------------------------------------
# Audit Trail Tests
# ---------------------------------------------------------------------------

class TestCommandAuditTrail:
    """Test that command permission checks are logged."""

    @pytest.mark.asyncio
    async def test_command_decisions_logged(self):
        pm = PermissionManager(auto_approve_session=True)

        await pm.check_permission("run_command", "Execute: `dir`")
        await pm.check_permission("run_command", "Execute: `git status`")

        summary = pm.get_audit_summary()
        assert summary["total"] == 2
        assert summary["moderate_approved"] == 2

    @pytest.mark.asyncio
    async def test_denied_command_logged(self):
        pm = PermissionManager(
            approval_callback=lambda a, d: _async_false()
        )

        await pm.check_permission("run_command", "Execute: `pip install something`")

        summary = pm.get_audit_summary()
        assert summary["total"] == 1
        assert summary["denied"] == 1


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

async def _async_true():
    return True


async def _async_false():
    return False
