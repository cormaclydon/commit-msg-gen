"""
CLI Module

Command-line interface for the AI Commit Message Generator.
"""

import sys
import subprocess
from pathlib import Path
from typing import Optional

import click

from .analyzer import DiffAnalyzer
from .generator import CommitMessageGenerator
from .learner import StyleLearner
from .hooks import GitHookInstaller


# ANSI color codes for terminal output
class Colors:
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    BLUE = '\033[94m'
    CYAN = '\033[96m'
    BOLD = '\033[1m'
    DIM = '\033[2m'
    RESET = '\033[0m'


def colored(text: str, color: str) -> str:
    """Apply color to text if stdout is a terminal."""
    if sys.stdout.isatty():
        return f"{color}{text}{Colors.RESET}"
    return text


@click.group()
@click.version_option(version='0.1.0', prog_name='ai-commit')
def cli():
    """
    AI-powered commit message generator.

    Generate conventional commit messages from staged git changes
    using local LLMs (Ollama).
    """
    pass


@cli.command()
@click.option(
    '--model', '-m',
    default='qwen2.5-coder:7b',
    help='Ollama model to use for generation'
)
@click.option(
    '--num', '-n',
    default=3,
    type=int,
    help='Number of suggestions to generate'
)
@click.option(
    '--learn-style/--no-learn-style',
    default=True,
    help='Learn from commit history'
)
@click.option(
    '--write-to',
    type=click.Path(),
    help='Write suggestions to file (for git hooks)'
)
@click.option(
    '--auto-commit',
    is_flag=True,
    help='Automatically commit with the best suggestion'
)
def suggest(model: str, num: int, learn_style: bool, write_to: Optional[str], auto_commit: bool):
    """
    Generate commit message suggestions for staged changes.

    Analyzes your staged git changes and generates conventional
    commit message suggestions using a local LLM.

    \b
    Example:
        git add .
        ai-commit suggest
    """
    try:
        analyzer = DiffAnalyzer()
    except Exception as e:
        click.echo(colored(f"Error: {e}", Colors.RED), err=True)
        sys.exit(1)

    # Analyze staged changes
    analysis = analyzer.analyze_staged_changes()

    if not analysis['files_changed']:
        click.echo(colored("No staged changes found. Run 'git add' first.", Colors.YELLOW))
        sys.exit(0)

    # Show analysis summary
    click.echo(f"\n{colored('Analyzing changes...', Colors.CYAN)}")
    click.echo(f"  Files changed: {len(analysis['files_changed'])}")
    insertions = f"+{analysis['diff_summary']['insertions']}"
    deletions = f"-{analysis['diff_summary']['deletions']}"
    click.echo(f"  Insertions: {colored(insertions, Colors.GREEN)}")
    click.echo(f"  Deletions: {colored(deletions, Colors.RED)}")
    click.echo(f"  Primary language: {analysis['primary_language']}")

    # Learn style if requested
    style_examples = None
    style = None

    if learn_style:
        commits = analyzer.get_recent_commits(limit=50)

        if commits:
            learner = StyleLearner()
            style = learner.analyze_style([c['message'] for c in commits])
            style_examples = learner.get_style_examples([c['message'] for c in commits])

            click.echo(f"\n{colored('Learned from commit history:', Colors.CYAN)}")
            click.echo(f"  Analyzed: {style['total_analyzed']} commits")
            click.echo(f"  Conventional: {style['conventional_count']} ({style['uses_conventional']:.0%})")
            click.echo(f"  Style: {style['style_notes']}")

    # Generate suggestions
    click.echo(f"\n{colored(f'Generating suggestions using {model}...', Colors.CYAN)}\n")

    generator = CommitMessageGenerator(model)
    suggestions = generator.generate(analysis, num, style_examples)

    # If writing to file (hook mode)
    if write_to:
        _write_suggestions_to_file(write_to, suggestions)
        return

    # Display suggestions
    click.echo(colored("Suggestions:", Colors.BOLD))
    click.echo("")

    for i, suggestion in enumerate(suggestions, 1):
        confidence_color = Colors.GREEN if suggestion['confidence'] >= 0.7 else (
            Colors.YELLOW if suggestion['confidence'] >= 0.5 else Colors.DIM
        )

        click.echo(f"  {colored(str(i) + '.', Colors.BOLD)} {suggestion['message']}")
        click.echo(f"     {colored(suggestion['reasoning'], Colors.DIM)}")
        confidence_str = f"{suggestion['confidence']:.0%}"
        click.echo(f"     Confidence: {colored(confidence_str, confidence_color)}")
        click.echo("")

    # Auto-commit mode
    if auto_commit:
        best = suggestions[0]
        click.echo(f"Auto-committing with: {best['message']}")
        _run_git_commit(best['message'])
        return

    # Interactive selection
    if click.confirm('Use one of these messages?', default=True):
        choice = click.prompt(
            'Enter number',
            type=click.IntRange(1, len(suggestions)),
            default=1
        )

        selected = suggestions[choice - 1]['message']

        if click.confirm(f"Commit with: '{selected}'?", default=True):
            _run_git_commit(selected)
            click.echo(colored(f"\n✓ Committed with message: {selected}", Colors.GREEN))
        else:
            # Copy to clipboard option
            click.echo(f"\nSelected message: {selected}")
            click.echo("You can copy this message and use it manually.")


def _write_suggestions_to_file(file_path: str, suggestions: list) -> None:
    """Write suggestions to a file for git hooks."""
    path = Path(file_path)

    # Read existing content (might have template)
    existing_content = ""
    if path.exists():
        existing_content = path.read_text()

    # Build content with suggestions as comments
    lines = [
        "# AI-generated commit message suggestions:",
        "# (Uncomment one or edit to your liking)",
        "#",
    ]

    for i, suggestion in enumerate(suggestions, 1):
        lines.append(f"# {i}. {suggestion['message']}")
        lines.append(f"#    {suggestion['reasoning']}")
        lines.append("#")

    lines.append("")
    lines.append("# Your commit message below:")
    lines.append(suggestions[0]['message'])  # Pre-fill with best suggestion
    lines.append("")

    # Add original content as comments
    if existing_content.strip():
        lines.append("# --- Original template ---")
        for line in existing_content.split('\n'):
            if not line.startswith('#'):
                lines.append(f"# {line}")

    path.write_text('\n'.join(lines))


def _run_git_commit(message: str) -> None:
    """Run git commit with the given message."""
    try:
        subprocess.run(
            ['git', 'commit', '-m', message],
            check=True
        )
    except subprocess.CalledProcessError as e:
        click.echo(colored(f"Git commit failed: {e}", Colors.RED), err=True)
        sys.exit(1)


@cli.command()
@click.argument('commit_msg_file', type=click.Path(exists=True))
def validate(commit_msg_file: str):
    """
    Validate commit message format.

    Used by the commit-msg git hook to validate that commit
    messages follow the Conventional Commits format.

    \b
    Example:
        ai-commit validate .git/COMMIT_EDITMSG
    """
    with open(commit_msg_file) as f:
        content = f.read()

    # Get first non-comment, non-empty line
    message = ""
    for line in content.split('\n'):
        line = line.strip()
        if line and not line.startswith('#'):
            message = line
            break

    if not message:
        click.echo(colored("Error: Empty commit message", Colors.RED), err=True)
        sys.exit(1)

    generator = CommitMessageGenerator()
    result = generator.validate_message(message)

    if not result['is_valid']:
        click.echo(colored("Error: Invalid commit message format", Colors.RED), err=True)
        for error in result['errors']:
            click.echo(f"  - {error}", err=True)
        click.echo("\nExpected format: type(scope): description", err=True)
        click.echo("Example: feat(auth): add login functionality", err=True)
        sys.exit(1)

    if result['warnings']:
        click.echo(colored("Warnings:", Colors.YELLOW))
        for warning in result['warnings']:
            click.echo(f"  - {warning}")

    click.echo(colored("✓ Commit message format is valid", Colors.GREEN))


@cli.command('install-hooks')
@click.option(
    '--force', '-f',
    is_flag=True,
    help='Overwrite existing hooks'
)
def install_hooks(force: bool):
    """
    Install git hooks for automatic suggestions.

    Installs prepare-commit-msg hook that automatically
    generates commit message suggestions when you run 'git commit'.
    """
    installer = GitHookInstaller()
    results = installer.install_all_hooks(force)

    all_success = True
    for hook_name, success, msg in results:
        if success:
            click.echo(colored(f"✓ {msg}", Colors.GREEN))
        else:
            click.echo(colored(f"✗ {hook_name}: {msg}", Colors.RED))
            all_success = False

    if all_success:
        click.echo(colored("\n✓ Git hooks installed!", Colors.GREEN))
        click.echo("Now when you run 'git commit', suggestions will appear automatically.")
    else:
        click.echo(colored("\nSome hooks could not be installed.", Colors.YELLOW))


@cli.command('uninstall-hooks')
def uninstall_hooks():
    """
    Remove installed git hooks.

    Removes hooks installed by ai-commit-gen. Does not affect
    hooks installed by other tools.
    """
    installer = GitHookInstaller()
    results = installer.uninstall_all_hooks()

    for hook_name, success, msg in results:
        if success:
            click.echo(colored(f"✓ {msg}", Colors.GREEN))
        else:
            click.echo(colored(f"✗ {msg}", Colors.YELLOW))

    click.echo(colored("\n✓ Git hooks removed", Colors.GREEN))


@cli.command('hook-status')
def hook_status():
    """
    Show status of git hooks.

    Displays which hooks are installed and their source.
    """
    installer = GitHookInstaller()
    statuses = installer.get_hook_status()

    click.echo("\nGit hook status:\n")

    for hook_name, status in statuses:
        if status == 'installed (ai-commit-gen)':
            status_colored = colored(status, Colors.GREEN)
        elif status == 'installed (other)':
            status_colored = colored(status, Colors.YELLOW)
        else:
            status_colored = colored(status, Colors.DIM)

        click.echo(f"  {hook_name}: {status_colored}")


@cli.command('analyze-style')
@click.option(
    '--limit', '-l',
    default=100,
    help='Number of commits to analyze'
)
def analyze_style(limit: int):
    """
    Analyze commit history to show style patterns.

    Shows what commit message patterns are commonly used
    in your repository.
    """
    try:
        analyzer = DiffAnalyzer()
    except Exception as e:
        click.echo(colored(f"Error: {e}", Colors.RED), err=True)
        sys.exit(1)

    commits = analyzer.get_recent_commits(limit=limit)

    if not commits:
        click.echo(colored("No commit history found", Colors.YELLOW))
        sys.exit(0)

    learner = StyleLearner()
    style = learner.analyze_style([c['message'] for c in commits])

    click.echo(f"\n{colored('Commit Style Analysis', Colors.BOLD)} (last {len(commits)} commits)\n")

    click.echo(f"  {colored('Format:', Colors.CYAN)}")
    click.echo(f"    Conventional Commits: {style['conventional_count']}/{style['total_analyzed']} ({style['uses_conventional']:.0%})")
    click.echo(f"    Uses scopes: {'Yes' if style['uses_scope'] else 'No'}")

    if style['preferred_types']:
        click.echo(f"\n  {colored('Preferred types:', Colors.CYAN)}")
        click.echo(f"    {', '.join(style['preferred_types'])}")

    if style['common_scopes']:
        click.echo(f"\n  {colored('Common scopes:', Colors.CYAN)}")
        click.echo(f"    {', '.join(style['common_scopes'])}")

    click.echo(f"\n  {colored('Writing style:', Colors.CYAN)}")
    click.echo(f"    {style['style_notes']}")
    click.echo(f"    Average description length: {style['avg_length']} characters")

    # Show examples
    examples = learner.get_style_examples([c['message'] for c in commits], limit=5)
    if examples:
        click.echo(f"\n  {colored('Recent examples:', Colors.CYAN)}")
        for example in examples:
            click.echo(f"    - {example}")


@cli.command()
def config():
    """
    Show or edit configuration.

    Display current configuration settings.
    """
    click.echo("\nConfiguration:\n")
    click.echo("  Model: qwen2.5-coder:7b (default)")
    click.echo("  Suggestions: 3")
    click.echo("  Learn from history: Yes")
    click.echo("\nConfiguration file support coming soon.")


def main():
    """Entry point for the CLI."""
    cli()


if __name__ == '__main__':
    main()
