"""
Commit Message Generator Module

Generate commit messages using local LLMs via Ollama.
"""

import re
from typing import List, Dict, Optional

try:
    import ollama
    OLLAMA_AVAILABLE = True
except ImportError:
    OLLAMA_AVAILABLE = False


class CommitMessageGenerator:
    """
    Generate commit messages using LLM.
    """

    CONVENTIONAL_TYPES = [
        ('feat', 'New feature for the user'),
        ('fix', 'Bug fix'),
        ('docs', 'Documentation changes'),
        ('style', 'Code style changes (formatting, semicolons, etc)'),
        ('refactor', 'Code refactoring without feature/fix'),
        ('perf', 'Performance improvements'),
        ('test', 'Adding or updating tests'),
        ('chore', 'Maintenance tasks, dependencies'),
        ('ci', 'CI/CD configuration changes'),
        ('build', 'Build system or dependency changes'),
        ('revert', 'Reverting a previous commit'),
    ]

    # Just the type names for quick lookup
    VALID_TYPES = [t[0] for t in CONVENTIONAL_TYPES]

    def __init__(self, model: str = 'qwen2.5-coder:7b'):
        """
        Initialize the generator with an Ollama model.

        Args:
            model: Name of the Ollama model to use
        """
        self.model = model
        self.client = None

        if OLLAMA_AVAILABLE:
            try:
                self.client = ollama.Client()
            except Exception:
                pass

    def generate(
        self,
        analysis: Dict,
        num_suggestions: int = 3,
        style_examples: Optional[List[str]] = None
    ) -> List[Dict]:
        """
        Generate commit message suggestions.

        Args:
            analysis: Output from DiffAnalyzer.analyze_staged_changes()
            num_suggestions: Number of alternatives to generate
            style_examples: Recent commit messages for style learning

        Returns:
            List of suggestion dicts containing:
                - message: Full commit message
                - type: Conventional commit type
                - scope: Optional scope
                - description: Commit description
                - reasoning: Why this message fits
                - confidence: Confidence score (0-1)
        """
        if not self.client:
            # Fallback if Ollama not available
            return self._generate_fallback_suggestions(analysis, num_suggestions)

        prompt = self._build_prompt(analysis, style_examples)

        try:
            response = self.client.generate(
                model=self.model,
                prompt=prompt,
                options={
                    'temperature': 0.3,  # Low temperature for consistency
                    'num_predict': 800,
                    'top_p': 0.9,
                }
            )

            suggestions = self._parse_suggestions(response['response'])

            # Ensure we have enough suggestions
            while len(suggestions) < num_suggestions:
                suggestions.append(self._generate_fallback(analysis))

            return suggestions[:num_suggestions]

        except Exception as e:
            # If LLM fails, use fallback
            return self._generate_fallback_suggestions(analysis, num_suggestions)

    def _build_prompt(
        self,
        analysis: Dict,
        style_examples: Optional[List[str]] = None
    ) -> str:
        """
        Build the prompt for the LLM.

        Args:
            analysis: Diff analysis results
            style_examples: Optional style examples from history

        Returns:
            Formatted prompt string
        """
        prompt_parts = [
            "You are an expert at writing git commit messages following the Conventional Commits specification.",
            "",
            "## Format",
            "<type>(<scope>): <description>",
            "",
            "## Valid Types",
        ]

        for type_name, type_desc in self.CONVENTIONAL_TYPES:
            prompt_parts.append(f"- {type_name}: {type_desc}")

        prompt_parts.extend([
            "",
            "## Rules",
            "- Description should be lowercase and not end with a period",
            "- Keep description under 72 characters",
            "- Use imperative mood (add, fix, update - not added, fixed, updated)",
            "- Scope is optional but helpful for larger projects",
            "",
            "## Changes Analysis",
            f"- Files modified: {len(analysis['files_modified'])}",
            f"- Files added: {len(analysis['files_added'])}",
            f"- Files deleted: {len(analysis['files_deleted'])}",
            f"- Lines added: +{analysis['diff_summary']['insertions']}",
            f"- Lines removed: -{analysis['diff_summary']['deletions']}",
            f"- Primary language: {analysis['primary_language']}",
        ])

        if analysis['scope_hints']:
            prompt_parts.append(f"- Suggested scopes: {', '.join(analysis['scope_hints'])}")

        prompt_parts.extend(["", "## Files Changed"])

        # List files (limit to first 15)
        for file in analysis['files_changed'][:15]:
            status = ""
            if file in analysis['files_added']:
                status = " (new)"
            elif file in analysis['files_deleted']:
                status = " (deleted)"
            prompt_parts.append(f"  - {file}{status}")

        if len(analysis['files_changed']) > 15:
            prompt_parts.append(f"  ... and {len(analysis['files_changed']) - 15} more files")

        # Include diff preview (truncated)
        prompt_parts.extend(["", "## Diff Preview"])

        diff_preview = analysis['diff_text'][:2000]
        if len(analysis['diff_text']) > 2000:
            diff_preview += "\n... (diff truncated)"

        prompt_parts.append("```diff")
        prompt_parts.append(diff_preview)
        prompt_parts.append("```")

        # Add style examples if provided
        if style_examples:
            prompt_parts.extend(["", "## Style Examples (match this style)"])
            for example in style_examples[:5]:
                prompt_parts.append(f"  - {example}")

        prompt_parts.extend([
            "",
            "## Task",
            f"Generate exactly {3} commit message suggestions for these changes.",
            "For each suggestion, provide the commit message and brief reasoning.",
            "",
            "## Response Format",
            "Use this exact format for each suggestion:",
            "---",
            "MESSAGE: <type>(scope): description",
            "REASONING: Brief explanation of why this message fits",
            "---",
            "",
            "Generate your suggestions now:"
        ])

        return '\n'.join(prompt_parts)

    def _parse_suggestions(self, response_text: str) -> List[Dict]:
        """
        Parse LLM response into structured suggestions.

        Args:
            response_text: Raw LLM response

        Returns:
            List of parsed suggestion dictionaries
        """
        suggestions = []

        # Split by separator
        blocks = re.split(r'-{3,}', response_text)

        for block in blocks:
            block = block.strip()
            if not block:
                continue

            # Extract message
            message_match = re.search(
                r'MESSAGE:\s*(.+?)(?:\n|$)',
                block,
                re.IGNORECASE
            )

            # Extract reasoning
            reasoning_match = re.search(
                r'REASONING:\s*(.+?)(?:\n---|\n\n|$)',
                block,
                re.IGNORECASE | re.DOTALL
            )

            if message_match:
                message = message_match.group(1).strip()
                # Clean up any markdown formatting
                message = message.strip('`').strip()

                reasoning = ""
                if reasoning_match:
                    reasoning = reasoning_match.group(1).strip()

                # Parse the conventional commit format
                parsed = self._parse_commit_message(message)

                if parsed:
                    suggestions.append({
                        'message': message,
                        'type': parsed['type'],
                        'scope': parsed['scope'],
                        'description': parsed['description'],
                        'reasoning': reasoning,
                        'confidence': self._calculate_confidence(parsed, message)
                    })

        return suggestions

    def _parse_commit_message(self, message: str) -> Optional[Dict]:
        """
        Parse a conventional commit message.

        Examples:
            'feat(api): add endpoint' -> {type: 'feat', scope: 'api', description: 'add endpoint'}
            'fix: resolve bug' -> {type: 'fix', scope: None, description: 'resolve bug'}

        Args:
            message: Commit message to parse

        Returns:
            Parsed components or None if invalid
        """
        # Pattern: type(scope): description OR type: description
        pattern = r'^(\w+)(?:\(([^)]+)\))?\s*:\s*(.+)$'
        match = re.match(pattern, message.strip())

        if match:
            commit_type, scope, description = match.groups()
            commit_type = commit_type.lower()

            # Validate type
            if commit_type in self.VALID_TYPES:
                return {
                    'type': commit_type,
                    'scope': scope.lower() if scope else None,
                    'description': description.strip()
                }

        return None

    def _calculate_confidence(self, parsed: Dict, full_message: str) -> float:
        """
        Calculate a confidence score for the suggestion.

        Args:
            parsed: Parsed commit message components
            full_message: Original full message

        Returns:
            Confidence score between 0 and 1
        """
        score = 0.5  # Base score

        # Valid type: +0.25
        if parsed['type'] in self.VALID_TYPES:
            score += 0.25

        # Has scope: +0.1
        if parsed['scope']:
            score += 0.1

        # Good description length (10-72 chars per convention): +0.1
        desc_len = len(parsed['description'])
        if 10 <= desc_len <= 72:
            score += 0.1
        elif desc_len < 10:
            score -= 0.1

        # Starts with imperative verb: +0.05
        imperative_verbs = {
            'add', 'fix', 'update', 'remove', 'create', 'delete',
            'implement', 'refactor', 'improve', 'change', 'move',
            'rename', 'extract', 'merge', 'split', 'optimize',
            'simplify', 'clean', 'enable', 'disable', 'configure'
        }
        first_word = parsed['description'].split()[0].lower() if parsed['description'] else ''
        if first_word in imperative_verbs:
            score += 0.05

        return min(max(score, 0.0), 1.0)

    def _generate_fallback(self, analysis: Dict) -> Dict:
        """
        Generate a simple fallback suggestion when LLM fails.

        Args:
            analysis: Diff analysis results

        Returns:
            Fallback suggestion dictionary
        """
        # Determine type based on changes
        if analysis['files_added'] and not analysis['files_modified']:
            commit_type = 'feat'
            action = 'add'
        elif analysis['files_deleted'] and not analysis['files_modified']:
            commit_type = 'chore'
            action = 'remove'
        elif len(analysis['files_modified']) > 0:
            # Check for common patterns
            files = ' '.join(analysis['files_changed']).lower()
            if 'test' in files:
                commit_type = 'test'
                action = 'update'
            elif 'readme' in files or 'doc' in files:
                commit_type = 'docs'
                action = 'update'
            elif 'config' in files or '.yml' in files or '.json' in files:
                commit_type = 'chore'
                action = 'update'
            else:
                commit_type = 'chore'
                action = 'update'
        else:
            commit_type = 'chore'
            action = 'update'

        # Use first scope hint or None
        scope = analysis['scope_hints'][0] if analysis['scope_hints'] else None

        # Build description
        num_files = len(analysis['files_changed'])
        if num_files == 1:
            filename = analysis['files_changed'][0].split('/')[-1]
            description = f"{action} {filename}"
        else:
            description = f"{action} {num_files} files"

        # Build full message
        if scope:
            message = f"{commit_type}({scope}): {description}"
        else:
            message = f"{commit_type}: {description}"

        return {
            'message': message,
            'type': commit_type,
            'scope': scope,
            'description': description,
            'reasoning': 'Fallback suggestion based on file analysis',
            'confidence': 0.4
        }

    def _generate_fallback_suggestions(
        self,
        analysis: Dict,
        num_suggestions: int
    ) -> List[Dict]:
        """
        Generate multiple fallback suggestions when LLM is unavailable.

        Args:
            analysis: Diff analysis results
            num_suggestions: Number of suggestions to generate

        Returns:
            List of fallback suggestions
        """
        suggestions = []

        # First suggestion: based on change type
        suggestions.append(self._generate_fallback(analysis))

        # Second suggestion: without scope
        if len(suggestions) < num_suggestions:
            base = self._generate_fallback(analysis)
            base['scope'] = None
            base['message'] = f"{base['type']}: {base['description']}"
            base['confidence'] = 0.35
            suggestions.append(base)

        # Third suggestion: different type
        if len(suggestions) < num_suggestions:
            base = self._generate_fallback(analysis)
            alt_types = ['chore', 'refactor', 'feat']
            for alt_type in alt_types:
                if alt_type != base['type']:
                    base['type'] = alt_type
                    if base['scope']:
                        base['message'] = f"{alt_type}({base['scope']}): {base['description']}"
                    else:
                        base['message'] = f"{alt_type}: {base['description']}"
                    base['confidence'] = 0.3
                    suggestions.append(base)
                    break

        return suggestions[:num_suggestions]

    def validate_message(self, message: str) -> Dict:
        """
        Validate a commit message against conventional commits format.

        Args:
            message: Commit message to validate

        Returns:
            Validation result with is_valid, errors, and warnings
        """
        result = {
            'is_valid': True,
            'errors': [],
            'warnings': [],
            'parsed': None
        }

        # Try to parse
        parsed = self._parse_commit_message(message)

        if not parsed:
            result['is_valid'] = False
            result['errors'].append(
                "Message does not follow Conventional Commits format. "
                "Expected: type(scope): description"
            )
            return result

        result['parsed'] = parsed

        # Check description length
        if len(parsed['description']) > 72:
            result['warnings'].append(
                f"Description is {len(parsed['description'])} characters "
                "(recommended: <= 72)"
            )

        if len(parsed['description']) < 5:
            result['warnings'].append("Description seems too short")

        # Check for period at end
        if parsed['description'].endswith('.'):
            result['warnings'].append(
                "Description should not end with a period"
            )

        # Check capitalization
        if parsed['description'] and parsed['description'][0].isupper():
            result['warnings'].append(
                "Description should start with lowercase letter"
            )

        return result
