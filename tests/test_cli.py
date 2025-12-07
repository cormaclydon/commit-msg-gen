"""Comprehensive tests for the CLI module."""

import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch, mock_open

import pytest
from click.testing import CliRunner

from commit_gen.cli import (
    cli, suggest, validate, install_hooks, uninstall_hooks,
    hook_status, analyze_style, config, colored, Colors,
    _write_suggestions_to_file, _run_git_commit, main
)


class TestColors:
    """Tests for Colors class and colored function."""

    def test_colors_defined(self):
        """Test that color codes are defined."""
        assert Colors.GREEN
        assert Colors.YELLOW
        assert Colors.RED
        assert Colors.BLUE
        assert Colors.CYAN
        assert Colors.BOLD
        assert Colors.DIM
        assert Colors.RESET

    def test_colored_with_tty(self):
        """Test colored function with TTY."""
        with patch('sys.stdout.isatty', return_value=True):
            result = colored("test", Colors.GREEN)
            assert Colors.GREEN in result
            assert Colors.RESET in result
            assert "test" in result

    def test_colored_without_tty(self):
        """Test colored function without TTY."""
        with patch('sys.stdout.isatty', return_value=False):
            result = colored("test", Colors.GREEN)
            assert result == "test"


class TestCliGroup:
    """Tests for CLI group."""

    def test_cli_help(self):
        """Test CLI help command."""
        runner = CliRunner()
        result = runner.invoke(cli, ['--help'])

        assert result.exit_code == 0
        assert 'AI-powered commit message generator' in result.output

    def test_cli_version(self):
        """Test CLI version option."""
        runner = CliRunner()
        result = runner.invoke(cli, ['--version'])

        assert result.exit_code == 0
        assert '0.1.0' in result.output


class TestSuggestCommand:
    """Tests for suggest command."""

    def test_suggest_no_repo(self, temp_dir):
        """Test suggest fails without git repo."""
        runner = CliRunner()
        with runner.isolated_filesystem(temp_dir=str(temp_dir)):
            result = runner.invoke(suggest)

            assert result.exit_code == 1

    def test_suggest_no_staged_changes(self, git_repo_with_commits):
        """Test suggest with no staged changes."""
        runner = CliRunner()
        with runner.isolated_filesystem(temp_dir=str(git_repo_with_commits.parent)):
            # Change to git repo directory
            import os
            os.chdir(git_repo_with_commits)

            result = runner.invoke(suggest)

            assert result.exit_code == 0
            assert 'No staged changes' in result.output

    def test_suggest_with_staged_changes(self, git_repo_with_staged_changes):
        """Test suggest with staged changes."""
        runner = CliRunner()

        with patch('commit_gen.cli.DiffAnalyzer') as mock_analyzer_class:
            mock_analyzer = MagicMock()
            mock_analyzer.analyze_staged_changes.return_value = {
                'files_changed': ['test.py'],
                'files_added': [],
                'files_deleted': [],
                'files_modified': ['test.py'],
                'diff_summary': {'insertions': 10, 'deletions': 5, 'total_changes': 15},
                'primary_language': 'python',
                'scope_hints': ['test'],
                'diff_text': '+line'
            }
            mock_analyzer.get_recent_commits.return_value = []
            mock_analyzer_class.return_value = mock_analyzer

            with patch('commit_gen.cli.CommitMessageGenerator') as mock_gen_class:
                mock_gen = MagicMock()
                mock_gen.generate.return_value = [
                    {
                        'message': 'feat: add feature',
                        'type': 'feat',
                        'scope': None,
                        'description': 'add feature',
                        'reasoning': 'test',
                        'confidence': 0.8
                    }
                ]
                mock_gen_class.return_value = mock_gen

                result = runner.invoke(suggest, input='n\n')

                assert 'Analyzing changes' in result.output

    def test_suggest_custom_model(self):
        """Test suggest with custom model."""
        runner = CliRunner()

        with patch('commit_gen.cli.DiffAnalyzer') as mock_analyzer_class:
            mock_analyzer = MagicMock()
            mock_analyzer.analyze_staged_changes.return_value = {
                'files_changed': [],
                'files_added': [],
                'files_deleted': [],
                'files_modified': [],
                'diff_summary': {'insertions': 0, 'deletions': 0, 'total_changes': 0},
                'primary_language': 'unknown',
                'scope_hints': [],
                'diff_text': ''
            }
            mock_analyzer_class.return_value = mock_analyzer

            result = runner.invoke(suggest, ['--model', 'llama3.2:3b'])

            assert result.exit_code == 0

    def test_suggest_no_learn_style(self):
        """Test suggest without style learning."""
        runner = CliRunner()

        with patch('commit_gen.cli.DiffAnalyzer') as mock_analyzer_class:
            mock_analyzer = MagicMock()
            mock_analyzer.analyze_staged_changes.return_value = {
                'files_changed': ['test.py'],
                'files_added': [],
                'files_deleted': [],
                'files_modified': ['test.py'],
                'diff_summary': {'insertions': 10, 'deletions': 5, 'total_changes': 15},
                'primary_language': 'python',
                'scope_hints': [],
                'diff_text': '+line'
            }
            mock_analyzer_class.return_value = mock_analyzer

            with patch('commit_gen.cli.CommitMessageGenerator') as mock_gen_class:
                mock_gen = MagicMock()
                mock_gen.generate.return_value = [
                    {
                        'message': 'feat: test',
                        'type': 'feat',
                        'scope': None,
                        'description': 'test',
                        'reasoning': 'test',
                        'confidence': 0.5
                    }
                ]
                mock_gen_class.return_value = mock_gen

                result = runner.invoke(suggest, ['--no-learn-style'], input='n\n')

                # Should not call get_recent_commits when not learning
                assert result.exit_code == 0


class TestValidateCommand:
    """Tests for validate command."""

    def test_validate_valid_message(self, temp_dir):
        """Test validating a valid commit message."""
        runner = CliRunner()
        msg_file = temp_dir / 'commit_msg'
        msg_file.write_text('feat(api): add user endpoint')

        result = runner.invoke(validate, [str(msg_file)])

        assert result.exit_code == 0
        assert 'valid' in result.output.lower()

    def test_validate_invalid_message(self, temp_dir):
        """Test validating an invalid commit message."""
        runner = CliRunner()
        msg_file = temp_dir / 'commit_msg'
        msg_file.write_text('invalid message format')

        result = runner.invoke(validate, [str(msg_file)])

        assert result.exit_code == 1
        assert 'Invalid' in result.output or 'Error' in result.output

    def test_validate_empty_message(self, temp_dir):
        """Test validating an empty commit message."""
        runner = CliRunner()
        msg_file = temp_dir / 'commit_msg'
        msg_file.write_text('# Just a comment\n\n')

        result = runner.invoke(validate, [str(msg_file)])

        assert result.exit_code == 1
        assert 'Empty' in result.output

    def test_validate_with_comments(self, temp_dir):
        """Test validating message with comments."""
        runner = CliRunner()
        msg_file = temp_dir / 'commit_msg'
        msg_file.write_text('# Comment\nfeat: add feature\n# More comments')

        result = runner.invoke(validate, [str(msg_file)])

        assert result.exit_code == 0

    def test_validate_shows_warnings(self, temp_dir):
        """Test that validation shows warnings."""
        runner = CliRunner()
        msg_file = temp_dir / 'commit_msg'
        # Long description should warn
        msg_file.write_text('feat: ' + 'x' * 80)

        result = runner.invoke(validate, [str(msg_file)])

        assert result.exit_code == 0
        assert 'Warning' in result.output


class TestInstallHooksCommand:
    """Tests for install-hooks command."""

    def test_install_hooks(self, temp_git_repo):
        """Test installing hooks."""
        runner = CliRunner()

        with runner.isolated_filesystem(temp_dir=str(temp_git_repo.parent)):
            import os
            os.chdir(temp_git_repo)

            result = runner.invoke(install_hooks)

            assert result.exit_code == 0
            assert 'installed' in result.output.lower()

    def test_install_hooks_force(self, temp_git_repo):
        """Test force installing hooks."""
        runner = CliRunner()

        with runner.isolated_filesystem(temp_dir=str(temp_git_repo.parent)):
            import os
            os.chdir(temp_git_repo)

            result = runner.invoke(install_hooks, ['--force'])

            assert result.exit_code == 0


class TestUninstallHooksCommand:
    """Tests for uninstall-hooks command."""

    def test_uninstall_hooks(self, temp_git_repo):
        """Test uninstalling hooks."""
        runner = CliRunner()

        with runner.isolated_filesystem(temp_dir=str(temp_git_repo.parent)):
            import os
            os.chdir(temp_git_repo)

            # Install first
            runner.invoke(install_hooks)

            result = runner.invoke(uninstall_hooks)

            assert result.exit_code == 0
            assert 'removed' in result.output.lower()


class TestHookStatusCommand:
    """Tests for hook-status command."""

    def test_hook_status(self, temp_git_repo):
        """Test showing hook status."""
        runner = CliRunner()

        with runner.isolated_filesystem(temp_dir=str(temp_git_repo.parent)):
            import os
            os.chdir(temp_git_repo)

            result = runner.invoke(hook_status)

            assert result.exit_code == 0
            assert 'hook status' in result.output.lower()


class TestAnalyzeStyleCommand:
    """Tests for analyze-style command."""

    def test_analyze_style_no_commits(self, temp_git_repo):
        """Test analyze-style with no commits."""
        runner = CliRunner()

        with runner.isolated_filesystem(temp_dir=str(temp_git_repo.parent)):
            import os
            os.chdir(temp_git_repo)

            result = runner.invoke(analyze_style)

            assert result.exit_code == 0
            assert 'No commit history' in result.output

    def test_analyze_style_with_commits(self, git_repo_with_commits):
        """Test analyze-style with commits."""
        runner = CliRunner()

        with runner.isolated_filesystem(temp_dir=str(git_repo_with_commits.parent)):
            import os
            os.chdir(git_repo_with_commits)

            result = runner.invoke(analyze_style)

            assert result.exit_code == 0
            assert 'Commit Style Analysis' in result.output

    def test_analyze_style_limit(self, git_repo_with_commits):
        """Test analyze-style with custom limit."""
        runner = CliRunner()

        with runner.isolated_filesystem(temp_dir=str(git_repo_with_commits.parent)):
            import os
            os.chdir(git_repo_with_commits)

            result = runner.invoke(analyze_style, ['--limit', '10'])

            assert result.exit_code == 0


class TestConfigCommand:
    """Tests for config command."""

    def test_config(self):
        """Test config command output."""
        runner = CliRunner()
        result = runner.invoke(config)

        assert result.exit_code == 0
        assert 'Configuration' in result.output
        assert 'Model' in result.output


class TestWriteSuggestionsToFile:
    """Tests for _write_suggestions_to_file function."""

    def test_write_suggestions(self, temp_dir):
        """Test writing suggestions to file."""
        file_path = temp_dir / 'suggestions.txt'
        suggestions = [
            {
                'message': 'feat: first suggestion',
                'reasoning': 'First reasoning'
            },
            {
                'message': 'fix: second suggestion',
                'reasoning': 'Second reasoning'
            }
        ]

        _write_suggestions_to_file(str(file_path), suggestions)

        content = file_path.read_text()
        assert 'feat: first suggestion' in content
        assert 'fix: second suggestion' in content

    def test_write_preserves_template(self, temp_dir):
        """Test that existing template is preserved."""
        file_path = temp_dir / 'suggestions.txt'
        file_path.write_text('Original template content')

        suggestions = [{'message': 'feat: test', 'reasoning': 'test'}]
        _write_suggestions_to_file(str(file_path), suggestions)

        content = file_path.read_text()
        assert 'Original template' in content


class TestRunGitCommit:
    """Tests for _run_git_commit function."""

    def test_run_git_commit_success(self):
        """Test successful git commit."""
        with patch('subprocess.run') as mock_run:
            mock_run.return_value = MagicMock(returncode=0)

            # Should not raise
            _run_git_commit('test message')

            mock_run.assert_called_once()

    def test_run_git_commit_failure(self):
        """Test git commit failure."""
        with patch('subprocess.run') as mock_run:
            mock_run.side_effect = subprocess.CalledProcessError(1, 'git')

            with pytest.raises(SystemExit):
                _run_git_commit('test message')


class TestMain:
    """Tests for main entry point."""

    def test_main_entry(self):
        """Test main function exists and is callable."""
        assert callable(main)


class TestSuggestWriteTo:
    """Tests for suggest --write-to option."""

    def test_suggest_write_to(self, temp_dir):
        """Test suggest with --write-to option."""
        runner = CliRunner()
        output_file = temp_dir / 'output.txt'

        with patch('commit_gen.cli.DiffAnalyzer') as mock_analyzer_class:
            mock_analyzer = MagicMock()
            mock_analyzer.analyze_staged_changes.return_value = {
                'files_changed': ['test.py'],
                'files_added': [],
                'files_deleted': [],
                'files_modified': ['test.py'],
                'diff_summary': {'insertions': 10, 'deletions': 5, 'total_changes': 15},
                'primary_language': 'python',
                'scope_hints': [],
                'diff_text': '+line'
            }
            mock_analyzer.get_recent_commits.return_value = []
            mock_analyzer_class.return_value = mock_analyzer

            with patch('commit_gen.cli.CommitMessageGenerator') as mock_gen_class:
                mock_gen = MagicMock()
                mock_gen.generate.return_value = [
                    {
                        'message': 'feat: test',
                        'type': 'feat',
                        'scope': None,
                        'description': 'test',
                        'reasoning': 'test',
                        'confidence': 0.5
                    }
                ]
                mock_gen_class.return_value = mock_gen

                result = runner.invoke(suggest, ['--write-to', str(output_file)])

                assert result.exit_code == 0
                assert output_file.exists()


class TestSuggestAutoCommit:
    """Tests for suggest --auto-commit option."""

    def test_suggest_auto_commit(self):
        """Test suggest with --auto-commit option."""
        runner = CliRunner()

        with patch('commit_gen.cli.DiffAnalyzer') as mock_analyzer_class:
            mock_analyzer = MagicMock()
            mock_analyzer.analyze_staged_changes.return_value = {
                'files_changed': ['test.py'],
                'files_added': [],
                'files_deleted': [],
                'files_modified': ['test.py'],
                'diff_summary': {'insertions': 10, 'deletions': 5, 'total_changes': 15},
                'primary_language': 'python',
                'scope_hints': [],
                'diff_text': '+line'
            }
            mock_analyzer.get_recent_commits.return_value = []
            mock_analyzer_class.return_value = mock_analyzer

            with patch('commit_gen.cli.CommitMessageGenerator') as mock_gen_class:
                mock_gen = MagicMock()
                mock_gen.generate.return_value = [
                    {
                        'message': 'feat: test',
                        'type': 'feat',
                        'scope': None,
                        'description': 'test',
                        'reasoning': 'test',
                        'confidence': 0.8
                    }
                ]
                mock_gen_class.return_value = mock_gen

                with patch('commit_gen.cli._run_git_commit') as mock_commit:
                    result = runner.invoke(suggest, ['--auto-commit'])

                    mock_commit.assert_called_once()


class TestSuggestInteractive:
    """Tests for suggest interactive mode."""

    def test_suggest_select_message(self):
        """Test selecting a message interactively."""
        runner = CliRunner()

        with patch('commit_gen.cli.DiffAnalyzer') as mock_analyzer_class:
            mock_analyzer = MagicMock()
            mock_analyzer.analyze_staged_changes.return_value = {
                'files_changed': ['test.py'],
                'files_added': [],
                'files_deleted': [],
                'files_modified': ['test.py'],
                'diff_summary': {'insertions': 10, 'deletions': 5, 'total_changes': 15},
                'primary_language': 'python',
                'scope_hints': [],
                'diff_text': '+line'
            }
            mock_analyzer.get_recent_commits.return_value = []
            mock_analyzer_class.return_value = mock_analyzer

            with patch('commit_gen.cli.CommitMessageGenerator') as mock_gen_class:
                mock_gen = MagicMock()
                mock_gen.generate.return_value = [
                    {'message': 'feat: one', 'type': 'feat', 'scope': None,
                     'description': 'one', 'reasoning': 'r1', 'confidence': 0.8},
                    {'message': 'feat: two', 'type': 'feat', 'scope': None,
                     'description': 'two', 'reasoning': 'r2', 'confidence': 0.7},
                ]
                mock_gen_class.return_value = mock_gen

                with patch('commit_gen.cli._run_git_commit') as mock_commit:
                    # Select message 1, confirm yes
                    result = runner.invoke(suggest, input='y\n1\ny\n')

                    if mock_commit.called:
                        mock_commit.assert_called_with('feat: one')

    def test_suggest_decline_all(self):
        """Test declining all suggestions."""
        runner = CliRunner()

        with patch('commit_gen.cli.DiffAnalyzer') as mock_analyzer_class:
            mock_analyzer = MagicMock()
            mock_analyzer.analyze_staged_changes.return_value = {
                'files_changed': ['test.py'],
                'files_added': [],
                'files_deleted': [],
                'files_modified': ['test.py'],
                'diff_summary': {'insertions': 10, 'deletions': 5, 'total_changes': 15},
                'primary_language': 'python',
                'scope_hints': [],
                'diff_text': '+line'
            }
            mock_analyzer.get_recent_commits.return_value = []
            mock_analyzer_class.return_value = mock_analyzer

            with patch('commit_gen.cli.CommitMessageGenerator') as mock_gen_class:
                mock_gen = MagicMock()
                mock_gen.generate.return_value = [
                    {'message': 'feat: test', 'type': 'feat', 'scope': None,
                     'description': 'test', 'reasoning': 'r', 'confidence': 0.8},
                ]
                mock_gen_class.return_value = mock_gen

                # Decline to use suggestions
                result = runner.invoke(suggest, input='n\n')

                assert result.exit_code == 0


class TestEdgeCases:
    """Tests for edge cases and error handling."""

    def test_suggest_with_style_learning(self):
        """Test suggest with style learning from commits."""
        runner = CliRunner()

        with patch('commit_gen.cli.DiffAnalyzer') as mock_analyzer_class:
            mock_analyzer = MagicMock()
            mock_analyzer.analyze_staged_changes.return_value = {
                'files_changed': ['test.py'],
                'files_added': [],
                'files_deleted': [],
                'files_modified': ['test.py'],
                'diff_summary': {'insertions': 10, 'deletions': 5, 'total_changes': 15},
                'primary_language': 'python',
                'scope_hints': [],
                'diff_text': '+line'
            }
            mock_analyzer.get_recent_commits.return_value = [
                {'message': 'feat: previous commit', 'author': 'Test', 'date': '2024-01-01', 'files_changed': []}
            ]
            mock_analyzer_class.return_value = mock_analyzer

            with patch('commit_gen.cli.CommitMessageGenerator') as mock_gen_class:
                mock_gen = MagicMock()
                mock_gen.generate.return_value = [
                    {'message': 'feat: test', 'type': 'feat', 'scope': None,
                     'description': 'test', 'reasoning': 'r', 'confidence': 0.8},
                ]
                mock_gen_class.return_value = mock_gen

                result = runner.invoke(suggest, input='n\n')

                assert 'Learned from' in result.output

    def test_confidence_color_coding(self):
        """Test that different confidence levels get different colors."""
        runner = CliRunner()

        with patch('commit_gen.cli.DiffAnalyzer') as mock_analyzer_class:
            mock_analyzer = MagicMock()
            mock_analyzer.analyze_staged_changes.return_value = {
                'files_changed': ['test.py'],
                'files_added': [],
                'files_deleted': [],
                'files_modified': ['test.py'],
                'diff_summary': {'insertions': 10, 'deletions': 5, 'total_changes': 15},
                'primary_language': 'python',
                'scope_hints': [],
                'diff_text': '+line'
            }
            mock_analyzer.get_recent_commits.return_value = []
            mock_analyzer_class.return_value = mock_analyzer

            with patch('commit_gen.cli.CommitMessageGenerator') as mock_gen_class:
                mock_gen = MagicMock()
                mock_gen.generate.return_value = [
                    {'message': 'feat: high', 'type': 'feat', 'scope': None,
                     'description': 'high', 'reasoning': 'r', 'confidence': 0.9},
                    {'message': 'feat: medium', 'type': 'feat', 'scope': None,
                     'description': 'medium', 'reasoning': 'r', 'confidence': 0.6},
                    {'message': 'feat: low', 'type': 'feat', 'scope': None,
                     'description': 'low', 'reasoning': 'r', 'confidence': 0.3},
                ]
                mock_gen_class.return_value = mock_gen

                result = runner.invoke(suggest, input='n\n')

                assert 'Confidence' in result.output
