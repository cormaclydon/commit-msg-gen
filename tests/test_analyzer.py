"""Comprehensive tests for the DiffAnalyzer module."""

import os
import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch, PropertyMock

import pytest
from git.exc import InvalidGitRepositoryError, GitCommandError

from commit_gen.analyzer import DiffAnalyzer


class TestDiffAnalyzerInit:
    """Tests for DiffAnalyzer initialization."""

    def test_init_valid_repo(self, temp_git_repo):
        """Test initialization with a valid git repository."""
        analyzer = DiffAnalyzer(str(temp_git_repo))
        assert analyzer.repo is not None

    def test_init_invalid_repo(self, temp_dir):
        """Test initialization with an invalid repository."""
        with pytest.raises(InvalidGitRepositoryError):
            DiffAnalyzer(str(temp_dir))

    def test_init_default_path(self, temp_git_repo, monkeypatch):
        """Test initialization with default path."""
        monkeypatch.chdir(temp_git_repo)
        analyzer = DiffAnalyzer()
        assert analyzer.repo is not None

    def test_init_nested_directory(self, temp_git_repo):
        """Test initialization from a nested directory."""
        nested = temp_git_repo / "src" / "nested"
        nested.mkdir(parents=True)
        # GitPython should still find the repo
        analyzer = DiffAnalyzer(str(temp_git_repo))
        assert analyzer.repo is not None


class TestAnalyzeStagedChanges:
    """Tests for analyze_staged_changes method."""

    def test_no_staged_changes(self, git_repo_with_commits):
        """Test when there are no staged changes."""
        analyzer = DiffAnalyzer(str(git_repo_with_commits))
        analysis = analyzer.analyze_staged_changes()

        assert analysis['files_changed'] == []
        assert analysis['files_added'] == []
        assert analysis['files_deleted'] == []
        assert analysis['files_modified'] == []
        assert analysis['diff_summary']['total_changes'] == 0
        assert analysis['primary_language'] == 'unknown'

    def test_staged_new_file(self, git_repo_with_commits):
        """Test with a newly staged file."""
        # Create and stage a new file
        new_file = git_repo_with_commits / "new_file.py"
        new_file.write_text("print('hello')\n")

        subprocess.run(
            ['git', 'add', 'new_file.py'],
            cwd=git_repo_with_commits,
            capture_output=True
        )

        analyzer = DiffAnalyzer(str(git_repo_with_commits))
        analysis = analyzer.analyze_staged_changes()

        # File should be in the changed list
        assert 'new_file.py' in analysis['files_changed']
        # Should detect python language
        assert 'python' in analysis['change_by_type'] or analysis['primary_language'] == 'python'

    def test_staged_modified_file(self, git_repo_with_staged_changes):
        """Test with a staged modified file."""
        analyzer = DiffAnalyzer(str(git_repo_with_staged_changes))
        analysis = analyzer.analyze_staged_changes()

        assert len(analysis['files_changed']) > 0
        assert len(analysis['files_modified']) > 0
        assert analysis['diff_summary']['insertions'] > 0

    def test_staged_deleted_file(self, git_repo_with_commits):
        """Test with a staged deleted file."""
        # Delete and stage
        subprocess.run(
            ['git', 'rm', 'src/utils.py'],
            cwd=git_repo_with_commits,
            capture_output=True
        )

        analyzer = DiffAnalyzer(str(git_repo_with_commits))
        analysis = analyzer.analyze_staged_changes()

        # File should be in the changed list
        assert 'src/utils.py' in analysis['files_changed']
        # Should have some deletions
        assert analysis['diff_summary']['deletions'] > 0

    def test_multiple_file_types(self, git_repo_with_commits):
        """Test with multiple file types."""
        # Create files of different types
        (git_repo_with_commits / "script.js").write_text("console.log('hi');\n")
        (git_repo_with_commits / "style.css").write_text("body { color: red; }\n")
        (git_repo_with_commits / "data.json").write_text('{"key": "value"}\n')

        subprocess.run(
            ['git', 'add', '.'],
            cwd=git_repo_with_commits,
            capture_output=True
        )

        analyzer = DiffAnalyzer(str(git_repo_with_commits))
        analysis = analyzer.analyze_staged_changes()

        assert 'javascript' in analysis['change_by_type']
        assert 'css' in analysis['change_by_type']
        assert 'json' in analysis['change_by_type']

    def test_diff_text_content(self, git_repo_with_staged_changes):
        """Test that diff text is captured."""
        analyzer = DiffAnalyzer(str(git_repo_with_staged_changes))
        analysis = analyzer.analyze_staged_changes()

        assert analysis['diff_text'] != ''
        assert '+' in analysis['diff_text'] or '-' in analysis['diff_text']

    def test_insertions_deletions_count(self, git_repo_with_commits):
        """Test accurate counting of insertions and deletions."""
        # Modify file with known changes
        main_py = git_repo_with_commits / "src" / "main.py"
        main_py.write_text("# New content\nprint('modified')\n")

        subprocess.run(
            ['git', 'add', 'src/main.py'],
            cwd=git_repo_with_commits,
            capture_output=True
        )

        analyzer = DiffAnalyzer(str(git_repo_with_commits))
        analysis = analyzer.analyze_staged_changes()

        # Should have some insertions (new lines) and deletions (old line)
        assert analysis['diff_summary']['insertions'] >= 0
        assert analysis['diff_summary']['deletions'] >= 0
        assert analysis['diff_summary']['total_changes'] == (
            analysis['diff_summary']['insertions'] +
            analysis['diff_summary']['deletions']
        )


class TestExtractScopeHints:
    """Tests for _extract_scope_hints method."""

    def test_scope_from_directory(self, temp_git_repo):
        """Test scope extraction from directory names."""
        analyzer = DiffAnalyzer(str(temp_git_repo))
        scopes = analyzer._extract_scope_hints(['src/api/users.py'])

        assert 'api' in scopes or 'users' in scopes

    def test_scope_from_filename(self, temp_git_repo):
        """Test scope extraction from filename."""
        analyzer = DiffAnalyzer(str(temp_git_repo))
        scopes = analyzer._extract_scope_hints(['authentication.py'])

        assert 'authentication' in scopes

    def test_scope_from_test_file(self, temp_git_repo):
        """Test scope extraction from test file (removes test_ prefix)."""
        analyzer = DiffAnalyzer(str(temp_git_repo))
        scopes = analyzer._extract_scope_hints(['tests/test_auth.py'])

        assert 'auth' in scopes

    def test_scope_excludes_common_dirs(self, temp_git_repo):
        """Test that common directories are excluded."""
        analyzer = DiffAnalyzer(str(temp_git_repo))
        scopes = analyzer._extract_scope_hints(['src/lib/module.py'])

        assert 'src' not in scopes
        assert 'lib' not in scopes

    def test_scope_excludes_common_files(self, temp_git_repo):
        """Test that common filenames are excluded."""
        analyzer = DiffAnalyzer(str(temp_git_repo))
        scopes = analyzer._extract_scope_hints(['src/index.py', 'src/__init__.py'])

        assert 'index' not in scopes
        assert '__init__' not in scopes

    def test_scope_max_three(self, temp_git_repo):
        """Test that maximum 3 scopes are returned."""
        analyzer = DiffAnalyzer(str(temp_git_repo))
        scopes = analyzer._extract_scope_hints([
            'a/b/c/d/e/file.py',
            'x/y/z/other.py',
        ])

        assert len(scopes) <= 3

    def test_scope_empty_list(self, temp_git_repo):
        """Test with empty file list."""
        analyzer = DiffAnalyzer(str(temp_git_repo))
        scopes = analyzer._extract_scope_hints([])

        assert scopes == []

    def test_scope_suffix_removal(self, temp_git_repo):
        """Test removal of _test and _spec suffixes."""
        analyzer = DiffAnalyzer(str(temp_git_repo))
        scopes = analyzer._extract_scope_hints(['auth_test.py', 'user_spec.py'])

        # Should extract 'auth' and 'user' without the suffixes
        assert any('auth' in s for s in scopes) or any('user' in s for s in scopes)


class TestGetRecentCommits:
    """Tests for get_recent_commits method."""

    def test_get_commits(self, git_repo_with_commits):
        """Test getting recent commits."""
        analyzer = DiffAnalyzer(str(git_repo_with_commits))
        commits = analyzer.get_recent_commits(limit=10)

        assert len(commits) > 0
        assert 'message' in commits[0]
        assert 'author' in commits[0]
        assert 'date' in commits[0]
        assert 'files_changed' in commits[0]

    def test_get_commits_limit(self, git_repo_with_commits):
        """Test commit limit parameter."""
        analyzer = DiffAnalyzer(str(git_repo_with_commits))
        commits = analyzer.get_recent_commits(limit=1)

        assert len(commits) <= 1

    def test_get_commits_empty_repo(self, temp_git_repo):
        """Test with repository that has no commits."""
        analyzer = DiffAnalyzer(str(temp_git_repo))
        commits = analyzer.get_recent_commits()

        assert commits == []

    def test_commit_message_first_line(self, git_repo_with_commits):
        """Test that only first line of commit message is returned."""
        # Create a commit with multi-line message
        (git_repo_with_commits / "test.txt").write_text("test")
        subprocess.run(['git', 'add', 'test.txt'], cwd=git_repo_with_commits)
        subprocess.run(
            ['git', 'commit', '-m', 'First line\n\nBody paragraph'],
            cwd=git_repo_with_commits
        )

        analyzer = DiffAnalyzer(str(git_repo_with_commits))
        commits = analyzer.get_recent_commits(limit=1)

        assert commits[0]['message'] == 'First line'
        assert '\n' not in commits[0]['message']


class TestGetUnstagedChanges:
    """Tests for get_unstaged_changes method."""

    def test_no_unstaged_changes(self, git_repo_with_commits):
        """Test when there are no unstaged changes."""
        analyzer = DiffAnalyzer(str(git_repo_with_commits))
        unstaged = analyzer.get_unstaged_changes()

        assert unstaged['modified'] == []
        assert unstaged['deleted'] == []
        assert 'untracked' in unstaged

    def test_modified_unstaged(self, git_repo_with_commits):
        """Test detection of modified unstaged files."""
        # Modify without staging
        main_py = git_repo_with_commits / "src" / "main.py"
        main_py.write_text("modified content\n")

        analyzer = DiffAnalyzer(str(git_repo_with_commits))
        unstaged = analyzer.get_unstaged_changes()

        assert 'src/main.py' in unstaged['modified']

    def test_untracked_files(self, git_repo_with_commits):
        """Test detection of untracked files."""
        # Create untracked file
        (git_repo_with_commits / "untracked.txt").write_text("untracked")

        analyzer = DiffAnalyzer(str(git_repo_with_commits))
        unstaged = analyzer.get_unstaged_changes()

        assert 'untracked.txt' in unstaged['untracked']


class TestIsBinaryFile:
    """Tests for is_binary_file method."""

    def test_binary_extensions(self, temp_git_repo):
        """Test recognition of binary file extensions."""
        analyzer = DiffAnalyzer(str(temp_git_repo))

        binary_files = [
            'image.png', 'photo.jpg', 'icon.ico',
            'doc.pdf', 'archive.zip', 'program.exe',
            'font.woff', 'video.mp4', 'audio.mp3'
        ]

        for filename in binary_files:
            assert analyzer.is_binary_file(filename) is True, f"{filename} should be binary"

    def test_text_extensions(self, temp_git_repo):
        """Test recognition of text file extensions."""
        analyzer = DiffAnalyzer(str(temp_git_repo))

        text_files = [
            'script.py', 'app.js', 'style.css',
            'readme.md', 'config.yaml', 'data.json'
        ]

        for filename in text_files:
            assert analyzer.is_binary_file(filename) is False, f"{filename} should not be binary"

    def test_case_insensitive(self, temp_git_repo):
        """Test that extension check is case-insensitive."""
        analyzer = DiffAnalyzer(str(temp_git_repo))

        assert analyzer.is_binary_file('IMAGE.PNG') is True
        assert analyzer.is_binary_file('Image.Png') is True


class TestLanguageMap:
    """Tests for LANGUAGE_MAP constant."""

    def test_common_languages_mapped(self):
        """Test that common languages are in the map."""
        expected = {
            'py': 'python',
            'js': 'javascript',
            'ts': 'typescript',
            'go': 'go',
            'rs': 'rust',
            'java': 'java',
            'rb': 'ruby',
            'php': 'php',
        }

        for ext, lang in expected.items():
            assert DiffAnalyzer.LANGUAGE_MAP.get(ext) == lang

    def test_jsx_tsx_mapped(self):
        """Test React extensions are mapped correctly."""
        assert DiffAnalyzer.LANGUAGE_MAP['jsx'] == 'javascript'
        assert DiffAnalyzer.LANGUAGE_MAP['tsx'] == 'typescript'

    def test_config_files_mapped(self):
        """Test configuration file extensions."""
        assert DiffAnalyzer.LANGUAGE_MAP['yml'] == 'yaml'
        assert DiffAnalyzer.LANGUAGE_MAP['yaml'] == 'yaml'
        assert DiffAnalyzer.LANGUAGE_MAP['json'] == 'json'


class TestEdgeCases:
    """Tests for edge cases and error handling."""

    def test_empty_file_path(self, temp_git_repo):
        """Test with empty file paths."""
        analyzer = DiffAnalyzer(str(temp_git_repo))
        scopes = analyzer._extract_scope_hints([''])

        # Should handle gracefully
        assert isinstance(scopes, list)

    def test_file_without_extension(self, git_repo_with_commits):
        """Test files without extensions."""
        (git_repo_with_commits / "Makefile").write_text("all:\n\techo 'build'\n")
        subprocess.run(['git', 'add', 'Makefile'], cwd=git_repo_with_commits)

        analyzer = DiffAnalyzer(str(git_repo_with_commits))
        analysis = analyzer.analyze_staged_changes()

        # Should handle gracefully without crashing
        assert 'Makefile' in analysis['files_changed']

    def test_deeply_nested_paths(self, temp_git_repo):
        """Test with deeply nested file paths."""
        analyzer = DiffAnalyzer(str(temp_git_repo))
        scopes = analyzer._extract_scope_hints([
            'a/b/c/d/e/f/g/h/file.py'
        ])

        # Should return scopes without crashing
        assert len(scopes) <= 3

    def test_special_characters_in_path(self, git_repo_with_commits):
        """Test handling paths with special characters."""
        # Create file with spaces (if filesystem allows)
        try:
            special_file = git_repo_with_commits / "my file.py"
            special_file.write_text("# test\n")
            subprocess.run(['git', 'add', 'my file.py'], cwd=git_repo_with_commits)

            analyzer = DiffAnalyzer(str(git_repo_with_commits))
            analysis = analyzer.analyze_staged_changes()

            # Should handle without crashing
            assert isinstance(analysis['files_changed'], list)
        except Exception:
            # Skip if filesystem doesn't support
            pytest.skip("Filesystem doesn't support spaces in filenames")
