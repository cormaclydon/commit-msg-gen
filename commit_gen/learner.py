"""
Style Learner Module

Learn commit message style patterns from repository history.
"""

import re
from typing import List, Dict, Optional, Tuple
from collections import Counter


class StyleLearner:
    """
    Learn commit message style from history to provide personalized suggestions.
    """

    # Conventional commit types for pattern matching
    CONVENTIONAL_TYPES = {
        'feat', 'fix', 'docs', 'style', 'refactor', 'perf',
        'test', 'chore', 'ci', 'build', 'revert'
    }

    def __init__(self):
        """Initialize the style learner."""
        self._cached_style: Optional[Dict] = None
        self._cached_messages: Optional[List[str]] = None

    def analyze_style(self, commit_messages: List[str]) -> Dict:
        """
        Analyze commit history to learn patterns.

        Args:
            commit_messages: List of commit message strings

        Returns:
            Dictionary containing:
                - preferred_types: Most commonly used commit types
                - avg_length: Average description length
                - uses_scope: Whether scopes are commonly used
                - common_scopes: Most frequently used scopes
                - style_notes: Human-readable style description
                - uses_conventional: Percentage using conventional format
                - capitalization: 'lowercase', 'uppercase', or 'mixed'
                - tense: 'imperative', 'past', or 'mixed'
        """
        if not commit_messages:
            return self._default_style()

        types: List[str] = []
        scopes: List[str] = []
        lengths: List[int] = []
        conventional_count = 0
        lowercase_start_count = 0
        uppercase_start_count = 0

        # Tense detection
        present_tense_words = {'add', 'fix', 'update', 'remove', 'create', 'change', 'implement', 'refactor'}
        past_tense_words = {'added', 'fixed', 'updated', 'removed', 'created', 'changed', 'implemented', 'refactored'}
        present_count = 0
        past_count = 0

        for message in commit_messages:
            message = message.strip()
            if not message:
                continue

            # Try to parse as conventional commit
            parsed = self._parse_conventional(message)

            if parsed:
                conventional_count += 1
                types.append(parsed['type'])

                if parsed['scope']:
                    scopes.append(parsed['scope'])

                desc = parsed['description']
                lengths.append(len(desc))

                # Check capitalization
                if desc and desc[0].islower():
                    lowercase_start_count += 1
                elif desc and desc[0].isupper():
                    uppercase_start_count += 1

                # Check tense
                first_word = desc.split()[0].lower() if desc else ''
                if first_word in present_tense_words:
                    present_count += 1
                elif first_word in past_tense_words:
                    past_count += 1

            else:
                # Non-conventional commit - still analyze
                lengths.append(len(message.split('\n')[0]))  # First line only

                if message and message[0].islower():
                    lowercase_start_count += 1
                elif message and message[0].isupper():
                    uppercase_start_count += 1

                first_word = message.split()[0].lower() if message else ''
                if first_word in present_tense_words:
                    present_count += 1
                elif first_word in past_tense_words:
                    past_count += 1

        # Calculate statistics
        type_counts = Counter(types)
        scope_counts = Counter(scopes)

        preferred_types = [t for t, _ in type_counts.most_common(5)]
        common_scopes = [s for s, _ in scope_counts.most_common(5)]
        avg_length = int(sum(lengths) / len(lengths)) if lengths else 50
        uses_scope = len(scopes) / len(commit_messages) > 0.3 if commit_messages else False
        uses_conventional = conventional_count / len(commit_messages) if commit_messages else 0

        # Determine capitalization preference
        total_cap = lowercase_start_count + uppercase_start_count
        if total_cap > 0:
            if lowercase_start_count / total_cap > 0.7:
                capitalization = 'lowercase'
            elif uppercase_start_count / total_cap > 0.7:
                capitalization = 'uppercase'
            else:
                capitalization = 'mixed'
        else:
            capitalization = 'lowercase'

        # Determine tense preference
        total_tense = present_count + past_count
        if total_tense > 0:
            if present_count / total_tense > 0.6:
                tense = 'imperative'
            elif past_count / total_tense > 0.6:
                tense = 'past'
            else:
                tense = 'mixed'
        else:
            tense = 'imperative'

        # Build style notes
        style_notes = self._build_style_notes(
            capitalization, tense, uses_scope, uses_conventional
        )

        return {
            'preferred_types': preferred_types,
            'avg_length': avg_length,
            'uses_scope': uses_scope,
            'common_scopes': common_scopes,
            'style_notes': style_notes,
            'uses_conventional': uses_conventional,
            'capitalization': capitalization,
            'tense': tense,
            'total_analyzed': len(commit_messages),
            'conventional_count': conventional_count
        }

    def _parse_conventional(self, message: str) -> Optional[Dict]:
        """
        Parse a conventional commit message.

        Args:
            message: Commit message to parse

        Returns:
            Parsed components or None if not conventional format
        """
        # Pattern: type(scope): description OR type: description
        pattern = r'^(\w+)(?:\(([^)]+)\))?\s*:\s*(.+)$'
        first_line = message.split('\n')[0].strip()
        match = re.match(pattern, first_line)

        if match:
            commit_type, scope, description = match.groups()
            commit_type = commit_type.lower()

            # Be lenient - accept any type, not just standard ones
            return {
                'type': commit_type,
                'scope': scope.lower() if scope else None,
                'description': description.strip()
            }

        return None

    def _build_style_notes(
        self,
        capitalization: str,
        tense: str,
        uses_scope: bool,
        uses_conventional: float
    ) -> str:
        """
        Build human-readable style notes.

        Args:
            capitalization: Capitalization preference
            tense: Tense preference
            uses_scope: Whether scopes are used
            uses_conventional: Percentage using conventional format

        Returns:
            Style notes string
        """
        notes = []

        # Tense
        if tense == 'imperative':
            notes.append('Uses imperative mood (add, fix, update)')
        elif tense == 'past':
            notes.append('Uses past tense (added, fixed, updated)')
        else:
            notes.append('Mixed tenses')

        # Capitalization
        if capitalization == 'lowercase':
            notes.append('starts with lowercase')
        elif capitalization == 'uppercase':
            notes.append('starts with uppercase')

        # Conventional format
        if uses_conventional >= 0.8:
            notes.append('follows Conventional Commits strictly')
        elif uses_conventional >= 0.5:
            notes.append('mostly follows Conventional Commits')
        elif uses_conventional >= 0.2:
            notes.append('sometimes uses Conventional Commits')

        # Scope usage
        if uses_scope:
            notes.append('uses scopes')

        return ', '.join(notes) if notes else 'No clear style pattern detected'

    def _default_style(self) -> Dict:
        """
        Return default style when no history is available.

        Returns:
            Default style configuration
        """
        return {
            'preferred_types': ['feat', 'fix', 'chore'],
            'avg_length': 50,
            'uses_scope': False,
            'common_scopes': [],
            'style_notes': 'No commit history to analyze - using defaults',
            'uses_conventional': 0,
            'capitalization': 'lowercase',
            'tense': 'imperative',
            'total_analyzed': 0,
            'conventional_count': 0
        }

    def get_style_examples(
        self,
        commit_messages: List[str],
        limit: int = 5
    ) -> List[str]:
        """
        Get representative examples of user's commit style.

        Prioritizes conventional commits that demonstrate the user's style.

        Args:
            commit_messages: List of commit messages
            limit: Maximum number of examples to return

        Returns:
            List of example commit messages
        """
        # Filter to conventional commits only
        conventional = []

        for msg in commit_messages:
            msg = msg.strip()
            if not msg:
                continue

            first_line = msg.split('\n')[0]
            parsed = self._parse_conventional(first_line)

            if parsed and parsed['type'] in self.CONVENTIONAL_TYPES:
                conventional.append(first_line)

        # Return most recent conventional commits
        return conventional[:limit]

    def get_scope_suggestions(
        self,
        commit_messages: List[str],
        file_paths: List[str]
    ) -> List[str]:
        """
        Suggest scopes based on history and current file paths.

        Args:
            commit_messages: Historical commit messages
            file_paths: Current changed file paths

        Returns:
            List of suggested scopes
        """
        # Get historical scopes
        historical_scopes = []
        for msg in commit_messages:
            parsed = self._parse_conventional(msg)
            if parsed and parsed['scope']:
                historical_scopes.append(parsed['scope'])

        scope_counts = Counter(historical_scopes)
        common_historical = [s for s, _ in scope_counts.most_common(10)]

        # Extract potential scopes from file paths
        path_scopes = set()
        for path in file_paths:
            parts = path.replace('\\', '/').split('/')
            for part in parts[:-1]:  # Exclude filename
                if part and part not in {'.', '..', 'src', 'lib', 'app'}:
                    path_scopes.add(part.lower())

        # Prioritize path scopes that match historical patterns
        suggestions = []
        for scope in path_scopes:
            if scope in common_historical:
                suggestions.insert(0, scope)  # Prioritize matches
            else:
                suggestions.append(scope)

        # Add remaining historical scopes
        for scope in common_historical:
            if scope not in suggestions:
                suggestions.append(scope)

        return suggestions[:5]

    def suggest_type(
        self,
        analysis: Dict,
        style: Optional[Dict] = None
    ) -> Tuple[str, str]:
        """
        Suggest a commit type based on changes and style.

        Args:
            analysis: Diff analysis from DiffAnalyzer
            style: Optional style analysis

        Returns:
            Tuple of (suggested_type, reason)
        """
        files = analysis.get('files_changed', [])
        added = analysis.get('files_added', [])
        deleted = analysis.get('files_deleted', [])
        modified = analysis.get('files_modified', [])

        files_lower = ' '.join(files).lower()

        # Check for documentation
        if any(f.endswith('.md') or 'readme' in f.lower() or 'doc' in f.lower() for f in files):
            if all(f.endswith('.md') or 'readme' in f.lower() or 'doc' in f.lower() for f in files):
                return ('docs', 'All changes are documentation files')

        # Check for tests
        if any('test' in f.lower() or 'spec' in f.lower() for f in files):
            if all('test' in f.lower() or 'spec' in f.lower() for f in files):
                return ('test', 'All changes are test files')

        # Check for CI/CD
        ci_patterns = ['.github', 'jenkins', 'gitlab-ci', 'circleci', '.travis']
        if any(pattern in files_lower for pattern in ci_patterns):
            return ('ci', 'Changes include CI/CD configuration')

        # Check for config/build
        config_patterns = ['package.json', 'pyproject.toml', 'setup.py', 'cargo.toml', 'go.mod']
        if any(pattern in files_lower for pattern in config_patterns):
            return ('build', 'Changes include build/dependency configuration')

        # New files suggest feat
        if added and not modified and not deleted:
            return ('feat', 'Adding new files')

        # Only deletions suggest refactor or chore
        if deleted and not added and not modified:
            return ('chore', 'Removing files')

        # Default based on preferred types
        if style and style.get('preferred_types'):
            preferred = style['preferred_types'][0]
            return (preferred, f'Most commonly used type in this repository')

        return ('chore', 'General changes')
