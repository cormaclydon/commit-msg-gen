"""Comprehensive tests for the StyleLearner module."""

import pytest
from commit_gen.learner import StyleLearner


class TestStyleLearnerInit:
    """Tests for StyleLearner initialization."""

    def test_init(self):
        """Test basic initialization."""
        learner = StyleLearner()
        assert learner._cached_style is None
        assert learner._cached_messages is None

    def test_conventional_types_defined(self):
        """Test that conventional types are defined."""
        expected = {'feat', 'fix', 'docs', 'style', 'refactor',
                   'perf', 'test', 'chore', 'ci', 'build', 'revert'}
        assert StyleLearner.CONVENTIONAL_TYPES == expected


class TestAnalyzeStyle:
    """Tests for analyze_style method."""

    def test_empty_messages(self):
        """Test with empty message list."""
        learner = StyleLearner()
        style = learner.analyze_style([])

        assert style['total_analyzed'] == 0
        assert style['conventional_count'] == 0
        assert style['preferred_types'] == ['feat', 'fix', 'chore']

    def test_conventional_messages(self, sample_commit_messages):
        """Test with conventional commit messages."""
        learner = StyleLearner()
        style = learner.analyze_style(sample_commit_messages)

        assert style['total_analyzed'] == len(sample_commit_messages)
        assert style['conventional_count'] > 0
        assert style['uses_conventional'] > 0.5
        assert 'feat' in style['preferred_types']

    def test_non_conventional_messages(self, sample_non_conventional_messages):
        """Test with non-conventional messages."""
        learner = StyleLearner()
        style = learner.analyze_style(sample_non_conventional_messages)

        assert style['conventional_count'] == 0
        assert style['uses_conventional'] == 0

    def test_mixed_messages(self, sample_mixed_messages):
        """Test with mixed messages."""
        learner = StyleLearner()
        style = learner.analyze_style(sample_mixed_messages)

        assert 0 < style['uses_conventional'] < 1

    def test_scope_detection(self, sample_commit_messages):
        """Test scope detection in messages."""
        learner = StyleLearner()
        style = learner.analyze_style(sample_commit_messages)

        assert style['uses_scope'] is True
        assert 'api' in style['common_scopes']

    def test_no_scope_messages(self):
        """Test messages without scopes."""
        messages = [
            "feat: add feature",
            "fix: fix bug",
            "docs: update docs",
        ]
        learner = StyleLearner()
        style = learner.analyze_style(messages)

        assert style['uses_scope'] is False
        assert style['common_scopes'] == []

    def test_tense_detection_imperative(self):
        """Test detection of imperative tense."""
        messages = [
            "feat: add feature",
            "fix: fix bug",
            "refactor: update code",
        ]
        learner = StyleLearner()
        style = learner.analyze_style(messages)

        assert style['tense'] == 'imperative'

    def test_tense_detection_past(self):
        """Test detection of past tense."""
        messages = [
            "feat: added feature",
            "fix: fixed bug",
            "refactor: updated code",
        ]
        learner = StyleLearner()
        style = learner.analyze_style(messages)

        assert style['tense'] == 'past'

    def test_tense_detection_mixed(self):
        """Test detection of mixed tense."""
        messages = [
            "feat: add feature",
            "fix: fixed bug",
            "refactor: update code",
            "chore: removed file",
        ]
        learner = StyleLearner()
        style = learner.analyze_style(messages)

        assert style['tense'] == 'mixed'

    def test_capitalization_lowercase(self):
        """Test detection of lowercase preference."""
        messages = [
            "feat: add feature",
            "fix: fix bug",
            "docs: update docs",
        ]
        learner = StyleLearner()
        style = learner.analyze_style(messages)

        assert style['capitalization'] == 'lowercase'

    def test_capitalization_uppercase(self):
        """Test detection of uppercase preference."""
        messages = [
            "feat: Add feature",
            "fix: Fix bug",
            "docs: Update docs",
        ]
        learner = StyleLearner()
        style = learner.analyze_style(messages)

        assert style['capitalization'] == 'uppercase'

    def test_capitalization_mixed(self):
        """Test detection of mixed capitalization."""
        messages = [
            "feat: add feature",
            "fix: Fix bug",
            "docs: Update docs",
            "chore: remove file",
        ]
        learner = StyleLearner()
        style = learner.analyze_style(messages)

        assert style['capitalization'] == 'mixed'

    def test_avg_length_calculation(self):
        """Test average length calculation."""
        messages = [
            "feat: short",       # 5 chars
            "fix: medium length", # 13 chars
        ]
        learner = StyleLearner()
        style = learner.analyze_style(messages)

        assert style['avg_length'] > 0

    def test_empty_message_handling(self):
        """Test handling of empty messages in list."""
        messages = [
            "feat: add feature",
            "",
            "   ",
            "fix: fix bug",
        ]
        learner = StyleLearner()
        style = learner.analyze_style(messages)

        # Should skip empty messages
        assert style['conventional_count'] == 2

    def test_multiline_message_handling(self):
        """Test handling of multi-line messages."""
        messages = [
            "feat: add feature\n\nThis is the body of the commit.",
            "fix: fix bug\n\nExtended description here.",
        ]
        learner = StyleLearner()
        style = learner.analyze_style(messages)

        assert style['conventional_count'] == 2


class TestParseConventional:
    """Tests for _parse_conventional method."""

    def test_parse_with_scope(self):
        """Test parsing message with scope."""
        learner = StyleLearner()
        result = learner._parse_conventional("feat(api): add endpoint")

        assert result['type'] == 'feat'
        assert result['scope'] == 'api'
        assert result['description'] == 'add endpoint'

    def test_parse_without_scope(self):
        """Test parsing message without scope."""
        learner = StyleLearner()
        result = learner._parse_conventional("fix: resolve bug")

        assert result['type'] == 'fix'
        assert result['scope'] is None
        assert result['description'] == 'resolve bug'

    def test_parse_multiline(self):
        """Test parsing multi-line message."""
        learner = StyleLearner()
        result = learner._parse_conventional("feat: add feature\n\nBody text")

        assert result['type'] == 'feat'
        assert result['description'] == 'add feature'

    def test_parse_invalid_format(self):
        """Test parsing invalid format."""
        learner = StyleLearner()
        result = learner._parse_conventional("no colon here")

        assert result is None

    def test_parse_accepts_any_type(self):
        """Test that any type is accepted (lenient)."""
        learner = StyleLearner()
        result = learner._parse_conventional("custom: some description")

        assert result is not None
        assert result['type'] == 'custom'


class TestBuildStyleNotes:
    """Tests for _build_style_notes method."""

    def test_imperative_notes(self):
        """Test notes for imperative tense."""
        learner = StyleLearner()
        notes = learner._build_style_notes('lowercase', 'imperative', False, 0.9)

        assert 'imperative' in notes.lower()

    def test_past_tense_notes(self):
        """Test notes for past tense."""
        learner = StyleLearner()
        notes = learner._build_style_notes('lowercase', 'past', False, 0.5)

        assert 'past' in notes.lower()

    def test_mixed_tense_notes(self):
        """Test notes for mixed tense."""
        learner = StyleLearner()
        notes = learner._build_style_notes('lowercase', 'mixed', False, 0.5)

        assert 'mixed' in notes.lower()

    def test_lowercase_notes(self):
        """Test notes for lowercase preference."""
        learner = StyleLearner()
        notes = learner._build_style_notes('lowercase', 'imperative', False, 0.5)

        assert 'lowercase' in notes.lower()

    def test_uppercase_notes(self):
        """Test notes for uppercase preference."""
        learner = StyleLearner()
        notes = learner._build_style_notes('uppercase', 'imperative', False, 0.5)

        assert 'uppercase' in notes.lower()

    def test_high_conventional_notes(self):
        """Test notes for high conventional usage."""
        learner = StyleLearner()
        notes = learner._build_style_notes('lowercase', 'imperative', False, 0.9)

        assert 'strictly' in notes.lower()

    def test_moderate_conventional_notes(self):
        """Test notes for moderate conventional usage."""
        learner = StyleLearner()
        notes = learner._build_style_notes('lowercase', 'imperative', False, 0.6)

        assert 'mostly' in notes.lower()

    def test_low_conventional_notes(self):
        """Test notes for low conventional usage."""
        learner = StyleLearner()
        notes = learner._build_style_notes('lowercase', 'imperative', False, 0.3)

        assert 'sometimes' in notes.lower()

    def test_scope_usage_notes(self):
        """Test notes when scopes are used."""
        learner = StyleLearner()
        notes = learner._build_style_notes('lowercase', 'imperative', True, 0.5)

        assert 'scopes' in notes.lower()

    def test_empty_notes(self):
        """Test when no clear pattern is detected."""
        learner = StyleLearner()
        notes = learner._build_style_notes('mixed', 'mixed', False, 0.1)

        assert notes  # Should not be empty


class TestDefaultStyle:
    """Tests for _default_style method."""

    def test_default_values(self):
        """Test default style values."""
        learner = StyleLearner()
        style = learner._default_style()

        assert style['preferred_types'] == ['feat', 'fix', 'chore']
        assert style['avg_length'] == 50
        assert style['uses_scope'] is False
        assert style['common_scopes'] == []
        assert style['uses_conventional'] == 0
        assert style['capitalization'] == 'lowercase'
        assert style['tense'] == 'imperative'
        assert style['total_analyzed'] == 0
        assert style['conventional_count'] == 0


class TestGetStyleExamples:
    """Tests for get_style_examples method."""

    def test_returns_conventional_only(self, sample_mixed_messages):
        """Test that only conventional messages are returned."""
        learner = StyleLearner()
        examples = learner.get_style_examples(sample_mixed_messages)

        for example in examples:
            assert ':' in example

    def test_respects_limit(self, sample_commit_messages):
        """Test that limit is respected."""
        learner = StyleLearner()
        examples = learner.get_style_examples(sample_commit_messages, limit=3)

        assert len(examples) <= 3

    def test_empty_input(self):
        """Test with empty input."""
        learner = StyleLearner()
        examples = learner.get_style_examples([])

        assert examples == []

    def test_no_conventional_messages(self, sample_non_conventional_messages):
        """Test when no conventional messages exist."""
        learner = StyleLearner()
        examples = learner.get_style_examples(sample_non_conventional_messages)

        assert examples == []

    def test_filters_invalid_types(self):
        """Test that invalid types are filtered."""
        messages = [
            "feat: valid feature",
            "custom: invalid type",
            "fix: valid fix",
        ]
        learner = StyleLearner()
        examples = learner.get_style_examples(messages)

        assert "custom: invalid type" not in examples

    def test_handles_empty_messages(self):
        """Test handling of empty messages in input."""
        messages = [
            "feat: add feature",
            "",
            "   ",
            "fix: fix bug",
        ]
        learner = StyleLearner()
        examples = learner.get_style_examples(messages)

        assert len(examples) == 2


class TestGetScopeSuggestions:
    """Tests for get_scope_suggestions method."""

    def test_historical_scopes_included(self, sample_commit_messages):
        """Test that historical scopes are included."""
        learner = StyleLearner()
        suggestions = learner.get_scope_suggestions(
            sample_commit_messages,
            ['src/other/file.py']
        )

        assert 'api' in suggestions

    def test_path_scopes_included(self):
        """Test that scopes from paths are included."""
        learner = StyleLearner()
        suggestions = learner.get_scope_suggestions(
            [],
            ['src/components/Button.tsx']
        )

        assert 'components' in suggestions

    def test_prioritizes_matching_scopes(self, sample_commit_messages):
        """Test that matching scopes are prioritized."""
        learner = StyleLearner()
        suggestions = learner.get_scope_suggestions(
            sample_commit_messages,
            ['src/api/users.py']
        )

        # 'api' should be first since it's in both history and paths
        assert suggestions[0] == 'api'

    def test_excludes_common_dirs(self):
        """Test that common directories are excluded."""
        learner = StyleLearner()
        suggestions = learner.get_scope_suggestions(
            [],
            ['src/lib/app/module.py']
        )

        assert 'src' not in suggestions
        assert 'lib' not in suggestions
        assert 'app' not in suggestions

    def test_handles_windows_paths(self):
        """Test handling of Windows-style paths."""
        learner = StyleLearner()
        suggestions = learner.get_scope_suggestions(
            [],
            ['src\\api\\users.py']
        )

        assert 'api' in suggestions

    def test_limits_to_five(self):
        """Test that maximum 5 suggestions are returned."""
        learner = StyleLearner()
        suggestions = learner.get_scope_suggestions(
            [],
            [f'src/dir{i}/file.py' for i in range(10)]
        )

        assert len(suggestions) <= 5


class TestSuggestType:
    """Tests for suggest_type method."""

    def test_docs_type_for_markdown(self, sample_analysis_docs):
        """Test docs type for documentation files."""
        learner = StyleLearner()
        commit_type, reason = learner.suggest_type(sample_analysis_docs)

        assert commit_type == 'docs'
        assert 'documentation' in reason.lower()

    def test_test_type_for_tests(self, sample_analysis_test_files):
        """Test test type for test files."""
        learner = StyleLearner()
        commit_type, reason = learner.suggest_type(sample_analysis_test_files)

        assert commit_type == 'test'
        assert 'test' in reason.lower()

    def test_feat_type_for_new_files(self, sample_analysis_new_files):
        """Test feat type for new files."""
        learner = StyleLearner()
        commit_type, reason = learner.suggest_type(sample_analysis_new_files)

        assert commit_type == 'feat'
        assert 'new' in reason.lower() or 'adding' in reason.lower()

    def test_chore_type_for_deleted_files(self, sample_analysis_deleted_files):
        """Test chore type for deleted files."""
        learner = StyleLearner()
        commit_type, reason = learner.suggest_type(sample_analysis_deleted_files)

        assert commit_type == 'chore'
        assert 'removing' in reason.lower()

    def test_ci_type_for_github_actions(self):
        """Test CI type for GitHub Actions files."""
        analysis = {
            'files_changed': ['.github/workflows/ci.yml'],
            'files_added': [],
            'files_deleted': [],
            'files_modified': ['.github/workflows/ci.yml'],
        }
        learner = StyleLearner()
        commit_type, reason = learner.suggest_type(analysis)

        assert commit_type == 'ci'

    def test_build_type_for_package_json(self):
        """Test build type for package.json."""
        analysis = {
            'files_changed': ['package.json'],
            'files_added': [],
            'files_deleted': [],
            'files_modified': ['package.json'],
        }
        learner = StyleLearner()
        commit_type, reason = learner.suggest_type(analysis)

        assert commit_type == 'build'

    def test_build_type_for_pyproject(self):
        """Test build type for pyproject.toml."""
        analysis = {
            'files_changed': ['pyproject.toml'],
            'files_added': [],
            'files_deleted': [],
            'files_modified': ['pyproject.toml'],
        }
        learner = StyleLearner()
        commit_type, reason = learner.suggest_type(analysis)

        assert commit_type == 'build'

    def test_uses_preferred_type_from_style(self, sample_analysis):
        """Test that preferred type from style is used."""
        learner = StyleLearner()
        style = {'preferred_types': ['refactor', 'feat']}
        commit_type, reason = learner.suggest_type(sample_analysis, style)

        assert commit_type == 'refactor'

    def test_default_to_chore(self):
        """Test default to chore for general changes."""
        analysis = {
            'files_changed': ['random_file.xyz'],
            'files_added': [],
            'files_deleted': [],
            'files_modified': ['random_file.xyz'],
        }
        learner = StyleLearner()
        commit_type, reason = learner.suggest_type(analysis)

        assert commit_type == 'chore'

    def test_partial_docs_not_docs_type(self):
        """Test that partial docs changes don't get docs type."""
        analysis = {
            'files_changed': ['README.md', 'src/main.py'],
            'files_added': [],
            'files_deleted': [],
            'files_modified': ['README.md', 'src/main.py'],
        }
        learner = StyleLearner()
        commit_type, reason = learner.suggest_type(analysis)

        # Should not be 'docs' since not all files are docs
        assert commit_type != 'docs'

    def test_partial_tests_not_test_type(self):
        """Test that partial test changes don't get test type."""
        analysis = {
            'files_changed': ['tests/test_main.py', 'src/main.py'],
            'files_added': [],
            'files_deleted': [],
            'files_modified': ['tests/test_main.py', 'src/main.py'],
        }
        learner = StyleLearner()
        commit_type, reason = learner.suggest_type(analysis)

        # Should not be 'test' since not all files are tests
        assert commit_type != 'test'
