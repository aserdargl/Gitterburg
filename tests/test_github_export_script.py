from pathlib import Path


SCRIPT_PATH = Path("tools/export_gitterburg_to_github.ps1")
DEFAULT_BRANCH_ASSIGNMENT = '$DefaultBranch = "main"'
REMOVED_EXPORT_BRANCH_NAME = "codex/gitterburg-export"
REMOVED_EXPORT_BRANCH_VARIABLE = "$ExportBranch"
DEFAULT_BRANCH_PUSH = '@("push", "-u", $RemoteName, $DefaultBranch)'
DEFAULT_BRANCH_SWITCH = "function Set-DefaultBranch"
REMOTE_BRANCH_CLEANUP = "function Remove-NonDefaultRemoteBranches"
REMOTE_BRANCH_DELETE = '@("push", $RemoteName, "--delete", $branch)'


def test_github_export_script_targets_main_only() -> None:
    script = SCRIPT_PATH.read_text(encoding="utf-8")

    assert DEFAULT_BRANCH_ASSIGNMENT in script
    assert DEFAULT_BRANCH_SWITCH in script
    assert DEFAULT_BRANCH_PUSH in script
    assert REMOTE_BRANCH_CLEANUP in script
    assert REMOTE_BRANCH_DELETE in script
    assert REMOVED_EXPORT_BRANCH_NAME not in script
    assert REMOVED_EXPORT_BRANCH_VARIABLE not in script
