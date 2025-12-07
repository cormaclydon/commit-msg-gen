"""
Diff Analyzer Module

Analyze git diff to extract meaningful information for commit message generation.
"""

from git import Repo
from git.exc import InvalidGitRepositoryError, GitCommandError
from pathlib import Path
from typing import Dict, List, Optional


class DiffAnalyzer:
    """
    Analyze git diff to extract meaningful information.
    """

    # Map file extensions to language names
    LANGUAGE_MAP = {
        'py': 'python',
        'js': 'javascript',
        'ts': 'typescript',
        'tsx': 'typescript',
        'jsx': 'javascript',
        'rb': 'ruby',
        'go': 'go',
        'rs': 'rust',
        'java': 'java',
        'kt': 'kotlin',
        'swift': 'swift',
        'c': 'c',
        'cpp': 'cpp',
        'h': 'c',
        'hpp': 'cpp',
        'cs': 'csharp',
        'php': 'php',
        'md': 'markdown',
        'yml': 'yaml',
        'yaml': 'yaml',
        'json': 'json',
        'xml': 'xml',
        'html': 'html',
        'css': 'css',
        'scss': 'scss',
        'sql': 'sql',
        'sh': 'shell',
        'bash': 'shell',
        'dockerfile': 'docker',
    }

    def __init__(self, repo_path: str = '.'):
        """
        Initialize the analyzer with a git repository.

        Args:
            repo_path: Path to the git repository (default: current directory)

        Raises:
            InvalidGitRepositoryError: If the path is not a valid git repository
        """
        try:
            self.repo = Repo(repo_path)
        except InvalidGitRepositoryError:
            raise InvalidGitRepositoryError(
                f"'{repo_path}' is not a valid git repository"
            )

    def analyze_staged_changes(self) -> Dict:
        """
        Analyze currently staged changes.

        Returns:
            Dictionary containing:
                - files_changed: List of all changed file paths
                - files_added: List of newly added files
                - files_deleted: List of deleted files
                - files_modified: List of modified files
                - files_renamed: List of renamed files (tuples of old, new names)
                - diff_summary: Dict with insertions, deletions, total_changes
                - change_by_type: Dict mapping file extensions to change counts
                - diff_text: Full diff text for LLM processing
                - primary_language: Most common language in changes
                - scope_hints: Suggested scopes based on file paths
        """
        files_changed = []
        files_added = []
        files_deleted = []
        files_modified = []
        files_renamed = []
        change_by_type = {}

        # Check if there are any commits yet
        try:
            # Get staged diff against HEAD
            diff_index = self.repo.index.diff('HEAD')
        except GitCommandError:
            # No commits yet, compare against empty tree
            diff_index = self.repo.index.diff(None)

        # Also check for newly staged files (untracked -> staged)
        staged_new = self.repo.index.diff('HEAD', R=True) if self.repo.head.is_valid() else []

        for diff_item in diff_index:
            file_path = diff_item.a_path or diff_item.b_path
            files_changed.append(file_path)

            if diff_item.new_file:
                files_added.append(file_path)
            elif diff_item.deleted_file:
                files_deleted.append(file_path)
            elif diff_item.renamed_file:
                files_renamed.append((diff_item.rename_from, diff_item.rename_to))
                files_modified.append(file_path)
            else:
                files_modified.append(file_path)

            # Count changes by file type
            ext = Path(file_path).suffix.lstrip('.').lower()
            if ext:
                language = self.LANGUAGE_MAP.get(ext, ext)
                change_by_type[language] = change_by_type.get(language, 0) + 1

        # Get full diff text
        try:
            diff_text = self.repo.git.diff('--staged')
        except GitCommandError:
            diff_text = self.repo.git.diff('--cached')

        # Count insertions/deletions from diff
        insertions = 0
        deletions = 0

        for line in diff_text.split('\n'):
            if line.startswith('+') and not line.startswith('+++'):
                insertions += 1
            elif line.startswith('-') and not line.startswith('---'):
                deletions += 1

        # Determine primary language
        if change_by_type:
            primary_language = max(change_by_type.items(), key=lambda x: x[1])[0]
        else:
            primary_language = 'unknown'

        # Extract scope hints from file paths
        scope_hints = self._extract_scope_hints(files_changed)

        return {
            'files_changed': files_changed,
            'files_added': files_added,
            'files_deleted': files_deleted,
            'files_modified': files_modified,
            'files_renamed': files_renamed,
            'diff_summary': {
                'insertions': insertions,
                'deletions': deletions,
                'total_changes': insertions + deletions
            },
            'change_by_type': change_by_type,
            'diff_text': diff_text,
            'primary_language': primary_language,
            'scope_hints': scope_hints
        }

    def _extract_scope_hints(self, file_paths: List[str]) -> List[str]:
        """
        Extract potential commit scopes from file paths.

        Examples:
            src/api/users.py -> 'api', 'users'
            tests/test_auth.py -> 'auth'
            docs/README.md -> 'docs'

        Args:
            file_paths: List of changed file paths

        Returns:
            List of suggested scope names (max 3)
        """
        scopes = {}  # Use dict to track frequency

        # Directories/filenames to exclude as scopes
        exclude_dirs = {'.', '..', 'src', 'lib', 'app', 'pkg', 'internal', 'cmd'}
        exclude_files = {'index', 'main', '__init__', 'test', 'tests', 'spec', 'mod'}

        for file_path in file_paths:
            parts = Path(file_path).parts

            # Add directory names (weighted by depth - deeper = more specific)
            for i, part in enumerate(parts[:-1]):
                part_lower = part.lower()
                if part_lower not in exclude_dirs:
                    weight = i + 1  # Deeper directories get more weight
                    scopes[part_lower] = scopes.get(part_lower, 0) + weight

            # Add filename (without extension) if meaningful
            filename = Path(file_path).stem.lower()

            # Remove common prefixes/suffixes
            for prefix in ['test_', 'spec_', '_test', '_spec']:
                if filename.startswith(prefix):
                    filename = filename[len(prefix):]
                elif filename.endswith(prefix.lstrip('_')):
                    filename = filename[:-len(prefix.lstrip('_'))]

            if filename and filename not in exclude_files:
                scopes[filename] = scopes.get(filename, 0) + 2

        # Sort by frequency/weight and return top 3
        sorted_scopes = sorted(scopes.items(), key=lambda x: x[1], reverse=True)
        return [scope for scope, _ in sorted_scopes[:3]]

    def get_recent_commits(self, limit: int = 50) -> List[Dict]:
        """
        Get recent commit messages for style learning.

        Args:
            limit: Maximum number of commits to retrieve

        Returns:
            List of dicts containing:
                - message: Commit message
                - author: Author name
                - date: Commit date (YYYY-MM-DD)
                - files_changed: List of changed files
        """
        commits = []

        try:
            for commit in self.repo.iter_commits(max_count=limit):
                # Get first line of commit message
                message = commit.message.strip().split('\n')[0]

                commits.append({
                    'message': message,
                    'author': str(commit.author),
                    'date': commit.committed_datetime.strftime('%Y-%m-%d'),
                    'files_changed': list(commit.stats.files.keys())
                })
        except Exception:
            # Repository might have no commits yet
            pass

        return commits

    def get_unstaged_changes(self) -> Dict:
        """
        Get information about unstaged changes (for user awareness).

        Returns:
            Dictionary with unstaged file information
        """
        unstaged = {
            'modified': [],
            'deleted': [],
            'untracked': []
        }

        # Modified but not staged
        diff_unstaged = self.repo.index.diff(None)
        for diff_item in diff_unstaged:
            if diff_item.deleted_file:
                unstaged['deleted'].append(diff_item.a_path)
            else:
                unstaged['modified'].append(diff_item.a_path or diff_item.b_path)

        # Untracked files
        unstaged['untracked'] = self.repo.untracked_files

        return unstaged

    def is_binary_file(self, file_path: str) -> bool:
        """
        Check if a file is binary.

        Args:
            file_path: Path to the file

        Returns:
            True if the file appears to be binary
        """
        binary_extensions = {
            '.png', '.jpg', '.jpeg', '.gif', '.ico', '.bmp', '.webp',
            '.pdf', '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx',
            '.zip', '.tar', '.gz', '.rar', '.7z',
            '.exe', '.dll', '.so', '.dylib',
            '.pyc', '.pyo', '.class',
            '.woff', '.woff2', '.ttf', '.eot',
            '.mp3', '.mp4', '.wav', '.avi', '.mov',
            '.sqlite', '.db'
        }

        ext = Path(file_path).suffix.lower()
        return ext in binary_extensions
