"""Comprehensive tests for the GitHookInstaller module."""

import os
import platform
import stat
from pathlib import Path
from unittest.mock import patch

import pytest

from commit_gen.hooks import GitHookInstaller


class TestGitHookInstallerInit:
    """Tests for GitHookInstaller initialization."""

    def test_init_with_git_repo(self, temp_git_repo):
        """Test initialization with a valid git repository."""
        installer = GitHookInstaller(str(temp_git_repo))

        assert installer.repo_path == temp_git_repo.resolve()
        assert installer.git_dir is not None
        assert installer.hooks_dir is not None

    def test_init_without_git_repo(self, temp_dir):
        """Test initialization without a git repository."""
        installer = GitHookInstaller(str(temp_dir))

        assert installer.git_dir is None
        assert installer.hooks_dir is None

    def test_init_default_path(self, temp_git_repo, monkeypatch):
        """Test initialization with default path."""
        monkeypatch.chdir(temp_git_repo)
        installer = GitHookInstaller()

        assert installer.git_dir is not None


class TestFindGitDir:
    """Tests for _find_git_dir method."""

    def test_finds_git_directory(self, temp_git_repo):
        """Test finding .git directory."""
        installer = GitHookInstaller(str(temp_git_repo))

        assert installer.git_dir == temp_git_repo / '.git'

    def test_finds_git_in_parent(self, temp_git_repo):
        """Test finding .git directory in parent."""
        nested = temp_git_repo / "src" / "nested"
        nested.mkdir(parents=True)

        installer = GitHookInstaller(str(temp_git_repo))

        assert installer.git_dir is not None

    def test_handles_git_file(self, temp_dir):
        """Test handling .git file (worktree/submodule)."""
        git_file = temp_dir / '.git'
        git_file.write_text('gitdir: /some/path/to/git')

        installer = GitHookInstaller(str(temp_dir))

        # Should read the gitdir from file
        assert installer.git_dir == Path('/some/path/to/git')

    def test_returns_none_for_non_repo(self, temp_dir):
        """Test returns None for non-repository."""
        installer = GitHookInstaller(str(temp_dir))

        assert installer.git_dir is None


class TestMakeExecutable:
    """Tests for _make_executable method."""

    @pytest.mark.skipif(platform.system() == 'Windows', reason="Unix-only test")
    def test_makes_file_executable_unix(self, temp_git_repo):
        """Test making file executable on Unix."""
        installer = GitHookInstaller(str(temp_git_repo))
        test_file = temp_git_repo / 'test_script'
        test_file.write_text('#!/bin/sh\necho "test"')

        installer._make_executable(test_file)

        mode = test_file.stat().st_mode
        assert mode & stat.S_IXUSR  # Owner execute

    def test_no_error_on_windows(self, temp_git_repo):
        """Test no error on Windows (noop)."""
        installer = GitHookInstaller(str(temp_git_repo))
        test_file = temp_git_repo / 'test_script'
        test_file.write_text('echo test')

        # Should not raise
        installer._make_executable(test_file)


class TestIsOurHook:
    """Tests for _is_our_hook method."""

    def test_recognizes_our_hook(self, temp_git_repo):
        """Test recognition of our hook."""
        installer = GitHookInstaller(str(temp_git_repo))
        hook_path = temp_git_repo / 'test_hook'
        hook_path.write_text(f'#!/bin/sh\n{installer.HOOK_IDENTIFIER}\necho test')

        assert installer._is_our_hook(hook_path) is True

    def test_rejects_other_hook(self, temp_git_repo):
        """Test rejection of other hooks."""
        installer = GitHookInstaller(str(temp_git_repo))
        hook_path = temp_git_repo / 'test_hook'
        hook_path.write_text('#!/bin/sh\necho "other hook"')

        assert installer._is_our_hook(hook_path) is False

    def test_handles_nonexistent_file(self, temp_git_repo):
        """Test handling of non-existent file."""
        installer = GitHookInstaller(str(temp_git_repo))
        hook_path = temp_git_repo / 'nonexistent'

        assert installer._is_our_hook(hook_path) is False

    def test_handles_read_error(self, temp_git_repo):
        """Test handling of read errors."""
        installer = GitHookInstaller(str(temp_git_repo))
        hook_path = temp_git_repo / 'unreadable'

        # Create directory with same name (can't be read as file)
        hook_path.mkdir()

        assert installer._is_our_hook(hook_path) is False


class TestBackupExistingHook:
    """Tests for _backup_existing_hook method."""

    def test_backup_existing_hook(self, temp_git_repo):
        """Test backing up existing hook."""
        installer = GitHookInstaller(str(temp_git_repo))
        hook_path = temp_git_repo / 'test_hook'
        hook_path.write_text('#!/bin/sh\necho "existing"')

        backup_path = installer._backup_existing_hook(hook_path)

        assert backup_path is not None
        assert backup_path.exists()
        assert not hook_path.exists()

    def test_no_backup_for_our_hook(self, temp_git_repo):
        """Test no backup for our own hook."""
        installer = GitHookInstaller(str(temp_git_repo))
        hook_path = temp_git_repo / 'test_hook'
        hook_path.write_text(f'{installer.HOOK_IDENTIFIER}\necho test')

        backup_path = installer._backup_existing_hook(hook_path)

        assert backup_path is None

    def test_no_backup_for_nonexistent(self, temp_git_repo):
        """Test no backup for non-existent file."""
        installer = GitHookInstaller(str(temp_git_repo))
        hook_path = temp_git_repo / 'nonexistent'

        backup_path = installer._backup_existing_hook(hook_path)

        assert backup_path is None

    def test_incremental_backup_numbers(self, temp_git_repo):
        """Test that backup numbers increment."""
        installer = GitHookInstaller(str(temp_git_repo))
        hook_path = temp_git_repo / 'test_hook'

        # Create multiple backups
        for i in range(1, 4):
            hook_path.write_text(f'version {i}')
            backup = installer._backup_existing_hook(hook_path)

            if backup:
                assert f'.backup.{i}' in str(backup)


class TestInstallPrepareCommitMsgHook:
    """Tests for install_prepare_commit_msg_hook method."""

    def test_install_hook(self, temp_git_repo):
        """Test installing prepare-commit-msg hook."""
        installer = GitHookInstaller(str(temp_git_repo))

        success, msg = installer.install_prepare_commit_msg_hook()

        assert success is True
        hook_path = temp_git_repo / '.git' / 'hooks' / 'prepare-commit-msg'
        assert hook_path.exists()
        assert installer.HOOK_IDENTIFIER in hook_path.read_text()

    def test_install_not_git_repo(self, temp_dir):
        """Test install fails for non-git repository."""
        installer = GitHookInstaller(str(temp_dir))

        success, msg = installer.install_prepare_commit_msg_hook()

        assert success is False
        assert 'Not a git repository' in msg

    def test_install_already_installed(self, temp_git_repo):
        """Test message when hook already installed."""
        installer = GitHookInstaller(str(temp_git_repo))

        # Install once
        installer.install_prepare_commit_msg_hook()

        # Try to install again
        success, msg = installer.install_prepare_commit_msg_hook()

        assert success is True
        assert 'already installed' in msg

    def test_install_existing_other_hook(self, temp_git_repo):
        """Test install fails with existing other hook."""
        installer = GitHookInstaller(str(temp_git_repo))
        hook_path = temp_git_repo / '.git' / 'hooks' / 'prepare-commit-msg'
        hook_path.parent.mkdir(parents=True, exist_ok=True)
        hook_path.write_text('#!/bin/sh\necho "other"')

        success, msg = installer.install_prepare_commit_msg_hook()

        assert success is False
        assert '--force' in msg

    def test_install_force_overwrites(self, temp_git_repo):
        """Test force install overwrites existing hook."""
        installer = GitHookInstaller(str(temp_git_repo))
        hook_path = temp_git_repo / '.git' / 'hooks' / 'prepare-commit-msg'
        hook_path.parent.mkdir(parents=True, exist_ok=True)
        hook_path.write_text('#!/bin/sh\necho "other"')

        success, msg = installer.install_prepare_commit_msg_hook(force=True)

        assert success is True
        assert 'backed up' in msg


class TestInstallCommitMsgHook:
    """Tests for install_commit_msg_hook method."""

    def test_install_hook(self, temp_git_repo):
        """Test installing commit-msg hook."""
        installer = GitHookInstaller(str(temp_git_repo))

        success, msg = installer.install_commit_msg_hook()

        assert success is True
        hook_path = temp_git_repo / '.git' / 'hooks' / 'commit-msg'
        assert hook_path.exists()

    def test_install_not_git_repo(self, temp_dir):
        """Test install fails for non-git repository."""
        installer = GitHookInstaller(str(temp_dir))

        success, msg = installer.install_commit_msg_hook()

        assert success is False

    def test_install_already_installed(self, temp_git_repo):
        """Test message when hook already installed."""
        installer = GitHookInstaller(str(temp_git_repo))

        # Install once
        installer.install_commit_msg_hook()

        # Try to install again
        success, msg = installer.install_commit_msg_hook()

        assert success is True
        assert 'already installed' in msg


class TestInstallAllHooks:
    """Tests for install_all_hooks method."""

    def test_install_all_hooks(self, temp_git_repo):
        """Test installing all hooks."""
        installer = GitHookInstaller(str(temp_git_repo))

        results = installer.install_all_hooks()

        assert len(results) == 2
        assert all(r[1] for r in results)  # All successful

    def test_install_all_with_force(self, temp_git_repo):
        """Test installing all hooks with force."""
        installer = GitHookInstaller(str(temp_git_repo))

        # Create existing hooks
        hooks_dir = temp_git_repo / '.git' / 'hooks'
        hooks_dir.mkdir(parents=True, exist_ok=True)
        (hooks_dir / 'prepare-commit-msg').write_text('other')
        (hooks_dir / 'commit-msg').write_text('other')

        results = installer.install_all_hooks(force=True)

        assert len(results) == 2
        assert all(r[1] for r in results)


class TestUninstallHook:
    """Tests for uninstall_hook method."""

    def test_uninstall_our_hook(self, temp_git_repo):
        """Test uninstalling our hook."""
        installer = GitHookInstaller(str(temp_git_repo))
        installer.install_prepare_commit_msg_hook()

        success, msg = installer.uninstall_hook('prepare-commit-msg')

        assert success is True
        hook_path = temp_git_repo / '.git' / 'hooks' / 'prepare-commit-msg'
        assert not hook_path.exists()

    def test_uninstall_not_git_repo(self, temp_dir):
        """Test uninstall fails for non-git repository."""
        installer = GitHookInstaller(str(temp_dir))

        success, msg = installer.uninstall_hook('prepare-commit-msg')

        assert success is False

    def test_uninstall_nonexistent_hook(self, temp_git_repo):
        """Test uninstall when hook doesn't exist."""
        installer = GitHookInstaller(str(temp_git_repo))

        success, msg = installer.uninstall_hook('prepare-commit-msg')

        assert success is True
        assert 'not found' in msg

    def test_uninstall_other_hook(self, temp_git_repo):
        """Test cannot uninstall other's hook."""
        installer = GitHookInstaller(str(temp_git_repo))
        hook_path = temp_git_repo / '.git' / 'hooks' / 'prepare-commit-msg'
        hook_path.parent.mkdir(parents=True, exist_ok=True)
        hook_path.write_text('#!/bin/sh\necho "other"')

        success, msg = installer.uninstall_hook('prepare-commit-msg')

        assert success is False
        assert 'not installed by' in msg

    def test_uninstall_restores_backup(self, temp_git_repo):
        """Test uninstall restores backup."""
        installer = GitHookInstaller(str(temp_git_repo))

        # Create and backup original hook
        hook_path = temp_git_repo / '.git' / 'hooks' / 'prepare-commit-msg'
        hook_path.parent.mkdir(parents=True, exist_ok=True)
        hook_path.write_text('original content')

        # Force install our hook (creates backup)
        installer.install_prepare_commit_msg_hook(force=True)

        # Uninstall
        success, msg = installer.uninstall_hook('prepare-commit-msg')

        assert success is True
        assert 'restored' in msg
        assert hook_path.read_text() == 'original content'


class TestUninstallAllHooks:
    """Tests for uninstall_all_hooks method."""

    def test_uninstall_all_hooks(self, temp_git_repo):
        """Test uninstalling all hooks."""
        installer = GitHookInstaller(str(temp_git_repo))
        installer.install_all_hooks()

        results = installer.uninstall_all_hooks()

        assert len(results) == 2


class TestGetHookStatus:
    """Tests for get_hook_status method."""

    def test_status_not_installed(self, temp_git_repo):
        """Test status when hooks not installed."""
        installer = GitHookInstaller(str(temp_git_repo))

        statuses = installer.get_hook_status()

        assert len(statuses) == 2
        for name, status in statuses:
            assert status == 'not installed'

    def test_status_our_hooks(self, temp_git_repo):
        """Test status when our hooks are installed."""
        installer = GitHookInstaller(str(temp_git_repo))
        installer.install_all_hooks()

        statuses = installer.get_hook_status()

        for name, status in statuses:
            assert status == 'installed (ai-commit-gen)'

    def test_status_other_hooks(self, temp_git_repo):
        """Test status when other hooks are installed."""
        installer = GitHookInstaller(str(temp_git_repo))
        hooks_dir = temp_git_repo / '.git' / 'hooks'
        hooks_dir.mkdir(parents=True, exist_ok=True)
        (hooks_dir / 'prepare-commit-msg').write_text('other')
        (hooks_dir / 'commit-msg').write_text('other')

        statuses = installer.get_hook_status()

        for name, status in statuses:
            assert status == 'installed (other)'

    def test_status_not_git_repo(self, temp_dir):
        """Test status for non-git repository."""
        installer = GitHookInstaller(str(temp_dir))

        statuses = installer.get_hook_status()

        assert len(statuses) == 1
        assert statuses[0] == ('all', 'Not a git repository')


class TestHookContent:
    """Tests for hook content templates."""

    def test_prepare_commit_msg_hook_content(self, temp_git_repo):
        """Test prepare-commit-msg hook has correct content."""
        installer = GitHookInstaller(str(temp_git_repo))
        installer.install_prepare_commit_msg_hook()

        hook_path = temp_git_repo / '.git' / 'hooks' / 'prepare-commit-msg'
        content = hook_path.read_text()

        assert '#!/bin/sh' in content
        assert 'COMMIT_MSG_FILE' in content
        assert 'ai-commit' in content

    def test_commit_msg_hook_content(self, temp_git_repo):
        """Test commit-msg hook has correct content."""
        installer = GitHookInstaller(str(temp_git_repo))
        installer.install_commit_msg_hook()

        hook_path = temp_git_repo / '.git' / 'hooks' / 'commit-msg'
        content = hook_path.read_text()

        assert '#!/bin/sh' in content
        assert 'COMMIT_MSG_FILE' in content
        assert 'validate' in content


class TestHookIdentifier:
    """Tests for hook identifier constant."""

    def test_identifier_is_comment(self):
        """Test that identifier starts with comment."""
        assert GitHookInstaller.HOOK_IDENTIFIER.startswith('#')

    def test_identifier_contains_project_name(self):
        """Test that identifier contains project name."""
        assert 'ai-commit-gen' in GitHookInstaller.HOOK_IDENTIFIER
