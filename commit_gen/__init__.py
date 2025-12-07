"""
AI Commit Message Generator

Generate conventional commit messages from git diffs using local LLMs.
"""

__version__ = "0.1.0"

from .analyzer import DiffAnalyzer
from .generator import CommitMessageGenerator
from .learner import StyleLearner
from .hooks import GitHookInstaller

__all__ = [
    "DiffAnalyzer",
    "CommitMessageGenerator",
    "StyleLearner",
    "GitHookInstaller",
]
