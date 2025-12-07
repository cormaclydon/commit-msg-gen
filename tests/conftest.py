"""
Shared test fixtures and configuration for pytest.
"""

import os
import subprocess
import tempfile
from pathlib import Path
from typing import Generator
from unittest.mock import MagicMock, patch

import pytest


@pytest.fixture
def temp_dir() -> Generator[Path, None, None]:
    """Create a temporary directory for tests."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def temp_git_repo(temp_dir: Path) -> Generator[Path, None, None]:
    """Create a temporary git repository for testing."""
    repo_path = temp_dir / "test_repo"
    repo_path.mkdir()

    # Initialize git repo
    subprocess.run(
        ['git', 'init'],
        cwd=repo_path,
        capture_output=True,
        check=True
    )
    subprocess.run(
        ['git', 'config', 'user.email', 'test@test.com'],
        cwd=repo_path,
        capture_output=True,
        check=True
    )
    subprocess.run(
        ['git', 'config', 'user.name', 'Test User'],
        cwd=repo_path,
        capture_output=True,
        check=True
    )

    yield repo_path


@pytest.fixture
def git_repo_with_commits(temp_git_repo: Path) -> Generator[Path, None, None]:
    """Create a git repository with some commits."""
    # Create initial commit
    readme = temp_git_repo / "README.md"
    readme.write_text("# Test Project\n")

    subprocess.run(
        ['git', 'add', 'README.md'],
        cwd=temp_git_repo,
        capture_output=True,
        check=True
    )
    subprocess.run(
        ['git', 'commit', '-m', 'docs: add readme'],
        cwd=temp_git_repo,
        capture_output=True,
        check=True
    )

    # Create more commits with conventional format
    src_dir = temp_git_repo / "src"
    src_dir.mkdir()

    main_py = src_dir / "main.py"
    main_py.write_text('print("hello")\n')

    subprocess.run(
        ['git', 'add', 'src/main.py'],
        cwd=temp_git_repo,
        capture_output=True,
        check=True
    )
    subprocess.run(
        ['git', 'commit', '-m', 'feat(src): add main module'],
        cwd=temp_git_repo,
        capture_output=True,
        check=True
    )

    # Add another commit
    utils_py = src_dir / "utils.py"
    utils_py.write_text('def helper(): pass\n')

    subprocess.run(
        ['git', 'add', 'src/utils.py'],
        cwd=temp_git_repo,
        capture_output=True,
        check=True
    )
    subprocess.run(
        ['git', 'commit', '-m', 'feat(utils): add helper function'],
        cwd=temp_git_repo,
        capture_output=True,
        check=True
    )

    yield temp_git_repo


@pytest.fixture
def git_repo_with_staged_changes(git_repo_with_commits: Path) -> Generator[Path, None, None]:
    """Create a git repository with staged changes."""
    # Modify an existing file
    main_py = git_repo_with_commits / "src" / "main.py"
    main_py.write_text('print("hello world")\n\ndef new_function():\n    pass\n')

    subprocess.run(
        ['git', 'add', 'src/main.py'],
        cwd=git_repo_with_commits,
        capture_output=True,
        check=True
    )

    yield git_repo_with_commits


@pytest.fixture
def git_repo_with_new_file(git_repo_with_commits: Path) -> Generator[Path, None, None]:
    """Create a git repository with a new staged file."""
    # Add a new file
    new_file = git_repo_with_commits / "src" / "new_feature.py"
    new_file.write_text('def new_feature():\n    return "new"\n')

    subprocess.run(
        ['git', 'add', 'src/new_feature.py'],
        cwd=git_repo_with_commits,
        capture_output=True,
        check=True
    )

    yield git_repo_with_commits


@pytest.fixture
def mock_ollama_client():
    """Create a mock Ollama client."""
    mock_client = MagicMock()
    mock_client.generate.return_value = {
        'response': '''---
MESSAGE: feat(api): add user authentication
REASONING: New authentication feature added
---
MESSAGE: feat: implement login functionality
REASONING: Login feature implementation
---
MESSAGE: chore(auth): update auth module
REASONING: Updates to authentication
---'''
    }
    return mock_client


@pytest.fixture
def sample_analysis():
    """Return a sample diff analysis result."""
    return {
        'files_changed': ['src/api/users.py', 'src/api/auth.py'],
        'files_added': [],
        'files_deleted': [],
        'files_modified': ['src/api/users.py', 'src/api/auth.py'],
        'files_renamed': [],
        'diff_summary': {
            'insertions': 45,
            'deletions': 10,
            'total_changes': 55
        },
        'change_by_type': {'python': 2},
        'diff_text': '''diff --git a/src/api/users.py b/src/api/users.py
index 1234567..abcdefg 100644
--- a/src/api/users.py
+++ b/src/api/users.py
@@ -1,5 +1,10 @@
+def authenticate_user(username, password):
+    """Authenticate a user."""
+    return True
+
 def get_user(user_id):
     """Get user by ID."""
     return {"id": user_id}
''',
        'primary_language': 'python',
        'scope_hints': ['api', 'users', 'auth']
    }


@pytest.fixture
def sample_analysis_new_files():
    """Return a sample analysis with new files."""
    return {
        'files_changed': ['src/new_feature.py'],
        'files_added': ['src/new_feature.py'],
        'files_deleted': [],
        'files_modified': [],
        'files_renamed': [],
        'diff_summary': {
            'insertions': 20,
            'deletions': 0,
            'total_changes': 20
        },
        'change_by_type': {'python': 1},
        'diff_text': '+def new_feature():\n+    pass\n',
        'primary_language': 'python',
        'scope_hints': ['new_feature']
    }


@pytest.fixture
def sample_analysis_deleted_files():
    """Return a sample analysis with deleted files."""
    return {
        'files_changed': ['src/old_module.py'],
        'files_added': [],
        'files_deleted': ['src/old_module.py'],
        'files_modified': [],
        'files_renamed': [],
        'diff_summary': {
            'insertions': 0,
            'deletions': 50,
            'total_changes': 50
        },
        'change_by_type': {'python': 1},
        'diff_text': '-def old_function():\n-    pass\n',
        'primary_language': 'python',
        'scope_hints': ['old_module']
    }


@pytest.fixture
def sample_analysis_test_files():
    """Return a sample analysis with test files."""
    return {
        'files_changed': ['tests/test_main.py', 'tests/test_utils.py'],
        'files_added': [],
        'files_deleted': [],
        'files_modified': ['tests/test_main.py', 'tests/test_utils.py'],
        'files_renamed': [],
        'diff_summary': {
            'insertions': 30,
            'deletions': 5,
            'total_changes': 35
        },
        'change_by_type': {'python': 2},
        'diff_text': '+def test_something():\n+    assert True\n',
        'primary_language': 'python',
        'scope_hints': ['main', 'utils']
    }


@pytest.fixture
def sample_analysis_docs():
    """Return a sample analysis with documentation files."""
    return {
        'files_changed': ['README.md', 'docs/guide.md'],
        'files_added': [],
        'files_deleted': [],
        'files_modified': ['README.md', 'docs/guide.md'],
        'files_renamed': [],
        'diff_summary': {
            'insertions': 15,
            'deletions': 3,
            'total_changes': 18
        },
        'change_by_type': {'markdown': 2},
        'diff_text': '+## New Section\n+Some documentation\n',
        'primary_language': 'markdown',
        'scope_hints': ['docs']
    }


@pytest.fixture
def sample_commit_messages():
    """Return sample conventional commit messages."""
    return [
        "feat(api): add user authentication",
        "fix(auth): resolve login issue",
        "feat(ui): add dark mode toggle",
        "docs: update readme",
        "chore(deps): update dependencies",
        "refactor(core): simplify logic",
        "test(api): add unit tests",
        "feat(api): implement logout",
        "fix: handle null values",
        "perf(db): optimize queries",
    ]


@pytest.fixture
def sample_non_conventional_messages():
    """Return sample non-conventional commit messages."""
    return [
        "Added new feature",
        "Fixed bug in login",
        "Updated documentation",
        "Misc changes",
        "WIP",
    ]


@pytest.fixture
def sample_mixed_messages():
    """Return a mix of conventional and non-conventional messages."""
    return [
        "feat(api): add endpoint",
        "Fixed something",
        "fix: resolve issue",
        "Updated files",
        "docs: add docs",
    ]
