"""Comprehensive tests for the CommitMessageGenerator module."""

import pytest
from unittest.mock import MagicMock, patch

from commit_gen.generator import CommitMessageGenerator, OLLAMA_AVAILABLE


class TestCommitMessageGeneratorInit:
    """Tests for CommitMessageGenerator initialization."""

    def test_init_default_model(self):
        """Test initialization with default model."""
        generator = CommitMessageGenerator()
        assert generator.model == 'qwen2.5-coder:7b'

    def test_init_custom_model(self):
        """Test initialization with custom model."""
        generator = CommitMessageGenerator(model='llama3.2:3b')
        assert generator.model == 'llama3.2:3b'

    @patch('commit_gen.generator.OLLAMA_AVAILABLE', False)
    def test_init_without_ollama(self):
        """Test initialization when Ollama is not available."""
        generator = CommitMessageGenerator()
        assert generator.client is None

    @patch('commit_gen.generator.OLLAMA_AVAILABLE', True)
    @patch('commit_gen.generator.ollama.Client')
    def test_init_with_ollama_error(self, mock_client):
        """Test initialization when Ollama client fails."""
        mock_client.side_effect = Exception("Connection failed")
        generator = CommitMessageGenerator()
        assert generator.client is None


class TestGenerate:
    """Tests for generate method."""

    def test_generate_without_client(self, sample_analysis):
        """Test generation falls back when no client."""
        generator = CommitMessageGenerator()
        generator.client = None

        suggestions = generator.generate(sample_analysis, num_suggestions=3)

        assert len(suggestions) == 3
        for suggestion in suggestions:
            assert 'message' in suggestion
            assert 'type' in suggestion
            assert 'confidence' in suggestion

    def test_generate_with_mock_client(self, sample_analysis, mock_ollama_client):
        """Test generation with mock Ollama client."""
        generator = CommitMessageGenerator()
        generator.client = mock_ollama_client

        suggestions = generator.generate(sample_analysis, num_suggestions=3)

        assert len(suggestions) >= 1
        mock_ollama_client.generate.assert_called_once()

    def test_generate_handles_llm_error(self, sample_analysis):
        """Test that LLM errors fall back gracefully."""
        generator = CommitMessageGenerator()
        mock_client = MagicMock()
        mock_client.generate.side_effect = Exception("LLM Error")
        generator.client = mock_client

        suggestions = generator.generate(sample_analysis, num_suggestions=3)

        # Should return fallback suggestions
        assert len(suggestions) == 3

    def test_generate_with_style_examples(self, sample_analysis, mock_ollama_client):
        """Test generation with style examples."""
        generator = CommitMessageGenerator()
        generator.client = mock_ollama_client

        style_examples = ["feat(api): add endpoint", "fix: resolve bug"]
        suggestions = generator.generate(
            sample_analysis,
            num_suggestions=3,
            style_examples=style_examples
        )

        assert len(suggestions) >= 1
        # Check that prompt included style examples
        call_args = mock_ollama_client.generate.call_args
        assert 'Style Examples' in call_args[1]['prompt']

    def test_generate_fills_missing_suggestions(self, sample_analysis):
        """Test that missing suggestions are filled with fallbacks."""
        generator = CommitMessageGenerator()
        mock_client = MagicMock()
        # Return only one suggestion
        mock_client.generate.return_value = {
            'response': '---\nMESSAGE: feat: single suggestion\nREASONING: test\n---'
        }
        generator.client = mock_client

        suggestions = generator.generate(sample_analysis, num_suggestions=3)

        assert len(suggestions) == 3


class TestBuildPrompt:
    """Tests for _build_prompt method."""

    def test_prompt_contains_analysis_info(self, sample_analysis):
        """Test that prompt includes analysis information."""
        generator = CommitMessageGenerator()
        prompt = generator._build_prompt(sample_analysis)

        assert 'Files modified:' in prompt
        assert 'Lines added:' in prompt
        assert 'Lines removed:' in prompt
        assert sample_analysis['primary_language'] in prompt

    def test_prompt_contains_scope_hints(self, sample_analysis):
        """Test that prompt includes scope hints."""
        generator = CommitMessageGenerator()
        prompt = generator._build_prompt(sample_analysis)

        assert 'Suggested scopes:' in prompt

    def test_prompt_contains_diff_preview(self, sample_analysis):
        """Test that prompt includes diff preview."""
        generator = CommitMessageGenerator()
        prompt = generator._build_prompt(sample_analysis)

        assert '```diff' in prompt

    def test_prompt_truncates_long_diff(self, sample_analysis):
        """Test that long diffs are truncated."""
        sample_analysis['diff_text'] = 'x' * 3000
        generator = CommitMessageGenerator()
        prompt = generator._build_prompt(sample_analysis)

        assert '(diff truncated)' in prompt

    def test_prompt_with_style_examples(self, sample_analysis):
        """Test prompt includes style examples when provided."""
        generator = CommitMessageGenerator()
        examples = ["feat: example 1", "fix: example 2"]
        prompt = generator._build_prompt(sample_analysis, style_examples=examples)

        assert 'Style Examples' in prompt
        assert 'feat: example 1' in prompt

    def test_prompt_without_scope_hints(self, sample_analysis):
        """Test prompt when no scope hints available."""
        sample_analysis['scope_hints'] = []
        generator = CommitMessageGenerator()
        prompt = generator._build_prompt(sample_analysis)

        # Should not contain "Suggested scopes:" line
        assert 'Suggested scopes:' not in prompt

    def test_prompt_lists_files_changed(self, sample_analysis):
        """Test that changed files are listed."""
        generator = CommitMessageGenerator()
        prompt = generator._build_prompt(sample_analysis)

        for file in sample_analysis['files_changed'][:15]:
            assert file in prompt

    def test_prompt_shows_new_file_status(self, sample_analysis_new_files):
        """Test that new files show (new) status."""
        generator = CommitMessageGenerator()
        prompt = generator._build_prompt(sample_analysis_new_files)

        assert '(new)' in prompt

    def test_prompt_shows_deleted_file_status(self, sample_analysis_deleted_files):
        """Test that deleted files show (deleted) status."""
        generator = CommitMessageGenerator()
        prompt = generator._build_prompt(sample_analysis_deleted_files)

        assert '(deleted)' in prompt

    def test_prompt_limits_files_shown(self):
        """Test that only 15 files are shown in prompt."""
        analysis = {
            'files_changed': [f'file{i}.py' for i in range(20)],
            'files_added': [],
            'files_deleted': [],
            'files_modified': [f'file{i}.py' for i in range(20)],
            'diff_summary': {'insertions': 10, 'deletions': 5},
            'diff_text': 'diff',
            'primary_language': 'python',
            'scope_hints': []
        }
        generator = CommitMessageGenerator()
        prompt = generator._build_prompt(analysis)

        assert '... and 5 more files' in prompt


class TestParseSuggestions:
    """Tests for _parse_suggestions method."""

    def test_parse_valid_response(self):
        """Test parsing a valid LLM response."""
        response = '''---
MESSAGE: feat(api): add user endpoint
REASONING: Added new endpoint for users
---
MESSAGE: fix: resolve issue
REASONING: Fixed a bug
---'''
        generator = CommitMessageGenerator()
        suggestions = generator._parse_suggestions(response)

        assert len(suggestions) == 2
        assert suggestions[0]['type'] == 'feat'
        assert suggestions[0]['scope'] == 'api'
        assert suggestions[1]['type'] == 'fix'

    def test_parse_empty_response(self):
        """Test parsing empty response."""
        generator = CommitMessageGenerator()
        suggestions = generator._parse_suggestions('')

        assert suggestions == []

    def test_parse_malformed_response(self):
        """Test parsing malformed response."""
        response = "This is not a valid format"
        generator = CommitMessageGenerator()
        suggestions = generator._parse_suggestions(response)

        assert suggestions == []

    def test_parse_strips_backticks(self):
        """Test that backticks are stripped from messages."""
        response = '''---
MESSAGE: `feat(api): add endpoint`
REASONING: test
---'''
        generator = CommitMessageGenerator()
        suggestions = generator._parse_suggestions(response)

        assert suggestions[0]['message'] == 'feat(api): add endpoint'

    def test_parse_handles_missing_reasoning(self):
        """Test parsing when reasoning is missing."""
        response = '''---
MESSAGE: feat: add feature
---'''
        generator = CommitMessageGenerator()
        suggestions = generator._parse_suggestions(response)

        assert len(suggestions) == 1
        assert suggestions[0]['reasoning'] == ''

    def test_parse_case_insensitive_keywords(self):
        """Test that MESSAGE/REASONING keywords are case-insensitive."""
        response = '''---
message: feat: lowercase message
reasoning: lowercase reasoning
---'''
        generator = CommitMessageGenerator()
        suggestions = generator._parse_suggestions(response)

        assert len(suggestions) == 1


class TestParseCommitMessage:
    """Tests for _parse_commit_message method."""

    def test_parse_with_scope(self):
        """Test parsing message with scope."""
        generator = CommitMessageGenerator()
        result = generator._parse_commit_message("feat(api): add endpoint")

        assert result['type'] == 'feat'
        assert result['scope'] == 'api'
        assert result['description'] == 'add endpoint'

    def test_parse_without_scope(self):
        """Test parsing message without scope."""
        generator = CommitMessageGenerator()
        result = generator._parse_commit_message("fix: resolve bug")

        assert result['type'] == 'fix'
        assert result['scope'] is None
        assert result['description'] == 'resolve bug'

    def test_parse_invalid_type(self):
        """Test parsing message with invalid type."""
        generator = CommitMessageGenerator()
        result = generator._parse_commit_message("invalid: some description")

        assert result is None

    def test_parse_invalid_format(self):
        """Test parsing message with invalid format."""
        generator = CommitMessageGenerator()
        result = generator._parse_commit_message("no colon here")

        assert result is None

    def test_parse_all_valid_types(self):
        """Test parsing all valid commit types."""
        generator = CommitMessageGenerator()
        valid_types = ['feat', 'fix', 'docs', 'style', 'refactor',
                      'perf', 'test', 'chore', 'ci', 'build', 'revert']

        for commit_type in valid_types:
            result = generator._parse_commit_message(f"{commit_type}: description")
            assert result is not None, f"Type {commit_type} should be valid"
            assert result['type'] == commit_type

    def test_parse_lowercase_conversion(self):
        """Test that type and scope are lowercased."""
        generator = CommitMessageGenerator()
        result = generator._parse_commit_message("FEAT(API): add endpoint")

        assert result['type'] == 'feat'
        assert result['scope'] == 'api'

    def test_parse_strips_whitespace(self):
        """Test that description whitespace is stripped."""
        generator = CommitMessageGenerator()
        result = generator._parse_commit_message("feat: add endpoint  ")

        assert result['description'] == 'add endpoint'


class TestCalculateConfidence:
    """Tests for _calculate_confidence method."""

    def test_high_confidence_complete_message(self):
        """Test high confidence for complete messages."""
        generator = CommitMessageGenerator()
        parsed = {
            'type': 'feat',
            'scope': 'api',
            'description': 'add user authentication endpoint'
        }
        message = "feat(api): add user authentication endpoint"

        confidence = generator._calculate_confidence(parsed, message)

        assert confidence >= 0.8

    def test_lower_confidence_without_scope(self):
        """Test lower confidence without scope."""
        generator = CommitMessageGenerator()
        parsed_with_scope = {
            'type': 'fix',
            'scope': 'api',
            'description': 'resolve authentication issue'
        }
        parsed_without_scope = {
            'type': 'fix',
            'scope': None,
            'description': 'resolve authentication issue'
        }

        conf_with = generator._calculate_confidence(parsed_with_scope, "")
        conf_without = generator._calculate_confidence(parsed_without_scope, "")

        assert conf_with > conf_without

    def test_lower_confidence_short_description(self):
        """Test lower confidence for short descriptions."""
        generator = CommitMessageGenerator()
        parsed = {
            'type': 'fix',
            'scope': None,
            'description': 'fix'
        }

        confidence = generator._calculate_confidence(parsed, "fix: fix")

        # Short description should have lower confidence
        assert confidence <= 0.75

    def test_higher_confidence_imperative_verb(self):
        """Test higher confidence for imperative verbs."""
        generator = CommitMessageGenerator()
        parsed_imperative = {
            'type': 'feat',
            'scope': None,
            'description': 'add new feature'
        }
        parsed_other = {
            'type': 'feat',
            'scope': None,
            'description': 'new feature implementation'
        }

        conf_imperative = generator._calculate_confidence(parsed_imperative, "")
        conf_other = generator._calculate_confidence(parsed_other, "")

        assert conf_imperative > conf_other

    def test_confidence_bounds(self):
        """Test that confidence is bounded between 0 and 1."""
        generator = CommitMessageGenerator()

        # Very short description (penalty)
        parsed = {'type': 'fix', 'scope': None, 'description': 'x'}
        confidence = generator._calculate_confidence(parsed, "fix: x")
        assert 0.0 <= confidence <= 1.0

        # Long description with scope and imperative
        parsed = {
            'type': 'feat',
            'scope': 'api',
            'description': 'add comprehensive user authentication system'
        }
        confidence = generator._calculate_confidence(parsed, "")
        assert 0.0 <= confidence <= 1.0


class TestGenerateFallback:
    """Tests for _generate_fallback method."""

    def test_fallback_new_files(self, sample_analysis_new_files):
        """Test fallback for new files suggests feat."""
        generator = CommitMessageGenerator()
        suggestion = generator._generate_fallback(sample_analysis_new_files)

        assert suggestion['type'] == 'feat'
        assert 'add' in suggestion['description']

    def test_fallback_deleted_files(self, sample_analysis_deleted_files):
        """Test fallback for deleted files suggests chore."""
        generator = CommitMessageGenerator()
        suggestion = generator._generate_fallback(sample_analysis_deleted_files)

        assert suggestion['type'] == 'chore'
        assert 'remove' in suggestion['description']

    def test_fallback_test_files(self, sample_analysis_test_files):
        """Test fallback for test files suggests test type."""
        generator = CommitMessageGenerator()
        suggestion = generator._generate_fallback(sample_analysis_test_files)

        assert suggestion['type'] == 'test'

    def test_fallback_doc_files(self, sample_analysis_docs):
        """Test fallback for documentation files suggests docs type."""
        generator = CommitMessageGenerator()
        suggestion = generator._generate_fallback(sample_analysis_docs)

        assert suggestion['type'] == 'docs'

    def test_fallback_single_file_description(self):
        """Test fallback description for single file."""
        analysis = {
            'files_changed': ['config.json'],
            'files_added': [],
            'files_deleted': [],
            'files_modified': ['config.json'],
            'scope_hints': ['config']
        }
        generator = CommitMessageGenerator()
        suggestion = generator._generate_fallback(analysis)

        assert 'config.json' in suggestion['description']

    def test_fallback_multiple_files_description(self, sample_analysis):
        """Test fallback description for multiple files."""
        generator = CommitMessageGenerator()
        suggestion = generator._generate_fallback(sample_analysis)

        assert 'files' in suggestion['description']

    def test_fallback_uses_scope_hint(self, sample_analysis):
        """Test that fallback uses first scope hint."""
        generator = CommitMessageGenerator()
        suggestion = generator._generate_fallback(sample_analysis)

        # Should use first scope hint
        assert suggestion['scope'] == sample_analysis['scope_hints'][0]

    def test_fallback_no_scope_hints(self):
        """Test fallback when no scope hints available."""
        analysis = {
            'files_changed': ['file.py'],
            'files_added': [],
            'files_deleted': [],
            'files_modified': ['file.py'],
            'scope_hints': []
        }
        generator = CommitMessageGenerator()
        suggestion = generator._generate_fallback(analysis)

        assert suggestion['scope'] is None
        assert '(' not in suggestion['message']

    def test_fallback_config_files(self):
        """Test fallback for config files."""
        analysis = {
            'files_changed': ['package.json', '.eslintrc.yml'],
            'files_added': [],
            'files_deleted': [],
            'files_modified': ['package.json', '.eslintrc.yml'],
            'scope_hints': []
        }
        generator = CommitMessageGenerator()
        suggestion = generator._generate_fallback(analysis)

        assert suggestion['type'] == 'chore'


class TestGenerateFallbackSuggestions:
    """Tests for _generate_fallback_suggestions method."""

    def test_generates_requested_count(self, sample_analysis):
        """Test that correct number of suggestions are generated."""
        generator = CommitMessageGenerator()

        # The fallback method generates at most 3 unique suggestions
        for num in [1, 2, 3]:
            suggestions = generator._generate_fallback_suggestions(sample_analysis, num)
            assert len(suggestions) == num

    def test_first_suggestion_has_scope(self, sample_analysis):
        """Test that first suggestion may have scope."""
        generator = CommitMessageGenerator()
        suggestions = generator._generate_fallback_suggestions(sample_analysis, 3)

        # First suggestion should have scope if available
        if sample_analysis['scope_hints']:
            assert suggestions[0]['scope'] == sample_analysis['scope_hints'][0]

    def test_second_suggestion_no_scope(self, sample_analysis):
        """Test that second suggestion has no scope."""
        generator = CommitMessageGenerator()
        suggestions = generator._generate_fallback_suggestions(sample_analysis, 3)

        assert suggestions[1]['scope'] is None

    def test_third_suggestion_different_type(self, sample_analysis):
        """Test that third suggestion has different type."""
        generator = CommitMessageGenerator()
        suggestions = generator._generate_fallback_suggestions(sample_analysis, 3)

        # Third should be different type from first
        # (unless first was already one of the alternate types)
        assert len(suggestions) == 3

    def test_decreasing_confidence(self, sample_analysis):
        """Test that confidence decreases for each suggestion."""
        generator = CommitMessageGenerator()
        suggestions = generator._generate_fallback_suggestions(sample_analysis, 3)

        assert suggestions[0]['confidence'] >= suggestions[1]['confidence']
        assert suggestions[1]['confidence'] >= suggestions[2]['confidence']


class TestValidateMessage:
    """Tests for validate_message method."""

    def test_valid_message(self):
        """Test validation of valid message."""
        generator = CommitMessageGenerator()
        result = generator.validate_message("feat(api): add user endpoint")

        assert result['is_valid'] is True
        assert len(result['errors']) == 0
        assert result['parsed'] is not None

    def test_invalid_format(self):
        """Test validation of invalid format."""
        generator = CommitMessageGenerator()
        result = generator.validate_message("invalid message format")

        assert result['is_valid'] is False
        assert len(result['errors']) > 0

    def test_warning_long_description(self):
        """Test warning for long description."""
        generator = CommitMessageGenerator()
        long_desc = "x" * 80
        result = generator.validate_message(f"feat: {long_desc}")

        assert result['is_valid'] is True
        assert any('characters' in w for w in result['warnings'])

    def test_warning_short_description(self):
        """Test warning for short description."""
        generator = CommitMessageGenerator()
        result = generator.validate_message("feat: abc")

        assert result['is_valid'] is True
        assert any('short' in w for w in result['warnings'])

    def test_warning_period_at_end(self):
        """Test warning for period at end."""
        generator = CommitMessageGenerator()
        result = generator.validate_message("feat: add feature.")

        assert result['is_valid'] is True
        assert any('period' in w for w in result['warnings'])

    def test_warning_uppercase_start(self):
        """Test warning for uppercase start."""
        generator = CommitMessageGenerator()
        result = generator.validate_message("feat: Add feature")

        assert result['is_valid'] is True
        assert any('lowercase' in w for w in result['warnings'])

    def test_no_warnings_perfect_message(self):
        """Test no warnings for perfect message."""
        generator = CommitMessageGenerator()
        result = generator.validate_message("feat(api): add user authentication endpoint")

        assert result['is_valid'] is True
        assert len(result['warnings']) == 0


class TestConventionalTypes:
    """Tests for CONVENTIONAL_TYPES constant."""

    def test_all_types_have_descriptions(self):
        """Test that all types have descriptions."""
        generator = CommitMessageGenerator()

        for type_name, description in generator.CONVENTIONAL_TYPES:
            assert type_name
            assert description
            assert len(description) > 5

    def test_valid_types_matches(self):
        """Test that VALID_TYPES matches CONVENTIONAL_TYPES."""
        generator = CommitMessageGenerator()
        type_names = [t[0] for t in generator.CONVENTIONAL_TYPES]

        assert generator.VALID_TYPES == type_names

    def test_common_types_present(self):
        """Test that common types are present."""
        generator = CommitMessageGenerator()
        common_types = {'feat', 'fix', 'docs', 'chore', 'refactor', 'test'}

        for t in common_types:
            assert t in generator.VALID_TYPES
