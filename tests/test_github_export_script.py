from pathlib import Path
import subprocess

import pytest

SCRIPT_PATH = Path("tools/export_gitterburg_to_github.ps1")
BAT_PATH = Path("export_gitterburg_to_github.bat")
REMOTE_URL = "https://github.com/aserdargl/Gitterburg.git"


def run_command(*arguments: str, cwd: Path) -> str:
    """Run a command in the isolated export repository."""
    return subprocess.check_output(arguments, cwd=cwd, text=True, stderr=subprocess.STDOUT).strip()


def test_github_export_preserves_current_branch() -> None:
    script = SCRIPT_PATH.read_text(encoding="utf-8")
    assert '$DefaultBranch = "main"' in script
    assert '$PushReference = "HEAD:refs/heads/$DefaultBranch"' in script
    assert 'Set-Location -LiteralPath $RepositoryRoot' in script
    assert '"switch"' not in script
    assert '"--delete"' not in script
    assert 'Remove-NonDefaultRemoteBranches' not in script
    assert 'exit /b %EXPORT_EXIT_CODE%' in BAT_PATH.read_text()


def prepare_repository(root: Path, remote: Path) -> None:
    """Create a development branch and a dirty working tree."""
    run_command("git", "init", "--bare", str(remote), cwd=root)
    run_command("git", "init", "-b", "main", cwd=root)
    run_command("git", "config", "user.name", "Export Test", cwd=root)
    run_command("git", "config", "user.email", "export@example.invalid", cwd=root)
    (root / "project.txt").write_text("initial\n")
    run_command("git", "add", "project.txt", cwd=root)
    run_command("git", "commit", "-m", "Initial", cwd=root)
    run_command("git", "switch", "-c", "github-new", cwd=root)
    (root / "project.txt").write_text("current development\n")


@pytest.mark.parametrize("locked", [False, True])
def test_export_from_other_directory_with_dirty_branch(tmp_path: Path, locked: bool) -> None:
    root, remote = tmp_path / "project with spaces", tmp_path / "remote.git"
    root.mkdir()
    prepare_repository(root, remote)
    if locked:
        (remote / "hooks" / "pre-receive").write_text(
            '#!/bin/sh\nwhile read old new ref; do\n'
            'if [ "$ref" = "refs/heads/main" ]; then\n'
            'echo "Cannot change this locked branch" >&2\nexit 1\nfi\ndone\n'
        )
    tools = root / "tools"
    tools.mkdir()
    script = SCRIPT_PATH.read_text().replace(REMOTE_URL, remote.as_posix())
    (tools / SCRIPT_PATH.name).write_text(script)
    (root / BAT_PATH.name).write_bytes(BAT_PATH.read_bytes())
    run_command("cmd.exe", "/c", str(root / BAT_PATH.name), "-NonInteractive", "-SkipTests", cwd=tmp_path)
    assert run_command("git", "branch", "--show-current", cwd=root) == "github-new"
    assert run_command("git", "status", "--porcelain", cwd=root) == ""
    target = "codex/github-export-" + run_command("git", "rev-parse", "--short", "HEAD", cwd=root) if locked else "main"
    assert run_command("git", "rev-parse", "HEAD", cwd=root) == run_command("git", "--git-dir", str(remote), "rev-parse", target, cwd=root)
