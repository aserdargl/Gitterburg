"""Named releases preserve display text across packaging and update discovery."""
import json
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from unittest.mock import patch

import pytest

import build_setup
from services.update_release_parser import parse_latest_update
from setup_release_version import (
    RELEASE_SETUP_ASSET_NAME, artifact_label, compose_version_name, release_tag,
    split_version_name, target_version,
)
from services.update_version import is_newer_version
from version_display import version_to_roman

ROOT = Path(__file__).resolve().parents[1]
LABELS = ('Tesla 1.5', 'X1.5.1', '\u00d6zel S\u00fcr\u00fcm', 'Tesla "New" \\ Test', "O'Brien", 'A/B')


@pytest.mark.parametrize('prefix,suffix,expected', [
    ('Tesla', '', 'Tesla 1.0'), ('', 'tesla', '1.0 tesla'),
    ('', '', '1.0'), ('  ', ' ', '1.0'),
    (' Tesla ', ' Edition ', 'Tesla 1.0 Edition'),
])
def test_composed_release_name_matches_preview_and_build(prefix, suffix, expected):
    assert compose_version_name(prefix, 1, 0, suffix) == expected
    assert build_setup.resolve_build_version('V3.3', False, False, expected) == expected
    restored_prefix, major, minor, restored_suffix = split_version_name(expected)
    assert compose_version_name(restored_prefix, major, minor, restored_suffix) == expected


@pytest.mark.parametrize("label", LABELS)
def test_name_survives_build_sources_and_update_transport(tmp_path, monkeypatch, label):
    monkeypatch.setattr(build_setup, "ROOT", tmp_path)
    monkeypatch.setattr(build_setup, "VERSION_FILE", tmp_path / "version.txt")
    monkeypatch.setattr(build_setup, "APP_VERSION_FILE", tmp_path / "app_version.py")
    (tmp_path / "pyproject.toml").write_text('[project]\nversion = "1.1"\n')
    build_setup.write_version(label, 42)
    namespace = {}
    exec((tmp_path / "app_version.py").read_text(encoding="utf-8"), namespace)
    assert namespace["APP_VERSION"] == label
    assert build_setup.read_version() == label
    assert tomllib.loads((tmp_path / "pyproject.toml").read_text())["project"]["version"] == "1.1"
    with patch.object(build_setup, "run_setup_pyinstaller"):
        build_setup.build_setup_exe(label, tmp_path / "payload.zip")
    source = (tmp_path / build_setup.WIZARD_FILE_NAME).read_text(encoding="utf-8")
    compile(source, "wizard.py", "exec")
    assert f"APP_VERSION = {json.dumps(label, ensure_ascii=False)}" in source
    result = parse_latest_update({"tag_name": artifact_label(label, tag=True),
                                  "body": build_setup.release_notes(label, 42),
                                  "assets": [{"name": build_setup.setup_name_for_version(label) + ".exe"}]},
                                 "1.1", 41)
    assert result.value.version == label
    assert result.value.update_sequence == 42


def test_artifacts_are_distinct_safe_and_bounded():
    labels = (*LABELS, 'A:B', 'A\\B', 'A..B', '@', 'Tesla.lock', 'x' * 200)
    names = [artifact_label(label) for label in labels]
    assert len(set(names)) == len(names)
    for name in names:
        assert Path(name).name == name
        assert len(name) <= 91
        assert not any(character in name for character in '<>:"/\\|?*')
    for label in labels:
        tag = artifact_label(label, tag=True)
        assert ' ' not in tag and '..' not in tag and not tag.endswith('.lock')


def test_preview_handles_named_and_numeric_versions():
    assert target_version('Tesla 1.5', 'keep') == 'Tesla 1.5'
    assert version_to_roman('Tesla 1.5') == 'Tesla 1.5'
    assert target_version('1.1', 'manual', 'Tesla 1.5') == 'Tesla 1.5'
    assert target_version('1.1', 'major') == 'V2.0'
    assert target_version('1.9', 'minor') == 'V2.0'
    with pytest.raises(ValueError):
        target_version('Tesla 1.5', 'minor')
    for label in ('', '   ', 'Tesla\n1.5'):
        with pytest.raises(ValueError):
            target_version('1.1', 'manual', label)


@pytest.mark.parametrize('label', ['Tesla 1.5', '1.0', 'updateSequence: 999'])
def test_publish_keeps_tag_and_display_name_separate(tmp_path, label):
    installer = tmp_path / 'setup.exe'
    installer.write_bytes(b'test installer')
    with patch.object(build_setup, 'find_github_cli', return_value='gh'), \
            patch.object(build_setup, 'ensure_github_cli_ready'), \
            patch.object(build_setup, 'require_current_release_sequence'), \
            patch.object(build_setup, 'github_release_exists', return_value=False), \
            patch.object(build_setup, 'run') as run:
        build_setup.publish_github_release(installer, label, 42, False,
                                           'owner/releases', 'Release changes')
    command, promotion = (call.args[0] for call in run.call_args_list)
    assert command[3] == release_tag(42) == 'v4.0.42'
    assert is_newer_version(command[3], '3.3.10')
    assert Path(command[4]).name == RELEASE_SETUP_ASSET_NAME
    assert 'setup' in RELEASE_SETUP_ASSET_NAME.lower()
    assert '--draft' in command
    assert promotion[1:4] == ['release', 'edit', release_tag(42)]
    assert '--latest' in promotion and '--draft=false' in promotion
    assert command[command.index('--title') + 1] == f'Gitterburg {label}'
    assert command[command.index('--repo') + 1] == 'owner/releases'
    notes = command[command.index('--notes') + 1]
    assert notes.startswith('updateSequence: 42\n')
    assert notes.endswith('\n\nRelease changes')
    payload = {'tag_name': command[3], 'body': notes, 'assets': [{
        'name': RELEASE_SETUP_ASSET_NAME, 'digest': f'sha256:{build_setup.installer_sha256(installer)}',
    }]}
    assert parse_latest_update(payload, 'Newer-looking 99', 41).value.version == label
    assert parse_latest_update(payload, 'Older-looking 1', 42).value is None


def test_publisher_rejects_a_sequence_older_than_latest():
    release = json.dumps({'body': 'updateSequence: 42'})
    completed = subprocess.CompletedProcess([], 0, stdout=release)
    with patch.object(build_setup.subprocess, 'run', return_value=completed):
        with pytest.raises(ValueError, match='older than published sequence 42'):
            build_setup.require_current_release_sequence('gh', 'owner/releases', 41)
        build_setup.require_current_release_sequence('gh', 'owner/releases', 42)


def test_setupmaker_runs_async_build_without_saving_logs(tmp_path):
    """Exercise real QProcess output and literal named arguments in a harmless project."""
    script = r'''
import json, sys, time
from pathlib import Path
from PySide6.QtWidgets import QApplication
from setup_builder_ui import SetupBuilderWindow
import setup_builder_ui
from setup_builder_support import configure_application

project = Path(sys.argv[1])
setup_builder_ui.python_executable = lambda root: sys.executable
app = QApplication([])
configure_application(app)
window = SetupBuilderWindow(project, project / "settings.json")
assert window.publish.isChecked()
assert [entry.width() for entry in (window.prefix, window.major_spin, window.minor_spin, window.suffix, window.target)] == [95, 62, 62, 95, 230]
assert (window.major_spin.value(), window.minor_spin.value()) == (1, 1)
assert window.target.text() == "1.1"
assert not hasattr(window, "mode_buttons")
window.prefix.setText("Tesla")
assert window.target.text() == "Tesla 1.1"
window.prefix.clear()
window.suffix.setText("tesla")
assert window.target.text() == "1.1 tesla"
window.major_spin.stepUp()
assert window.target.text() == "2.1 tesla"
window.minor_spin.setValue(9)
window.minor_spin.stepUp()
assert window.target.text() == "3.0 tesla"
window.suffix.clear()
assert window.target.text() == "3.0"
window.prefix.setText('Tesla "New"')
window.major_spin.setValue(1)
window.minor_spin.setValue(5)
assert window.target.text() == 'Tesla "New" 1.5'
window.notes.setPlainText("Release changes")
window.publish.setChecked(True)
window.repo.setText("owner/releases")
window._start_build()
assert window.job and not window.inputs.isEnabled()
deadline = time.monotonic() + 15
while window.job and time.monotonic() < deadline:
    app.processEvents()
    time.sleep(0.01)
assert window.job is None, window.log.toPlainText()
assert window.progress.value() == 100
assert window.inputs.isEnabled()
arguments = json.loads((project / "arguments.json").read_text())
assert arguments[arguments.index("--version") + 1] == 'Tesla "New" 1.5'
assert arguments[arguments.index("--github-repo") + 1] == 'owner/releases'
notes = Path(arguments[arguments.index("--release-notes-file") + 1])
assert not notes.exists()
assert (project / "captured_notes.txt").read_text() == "Release changes"
assert "PROGRESS|100|Done" in window.log.toPlainText()
assert not (project / "artifacts").exists()
window.setGeometry(45, 55, 700, 620)
normal_size = window.size()
window.showMaximized()
app.processEvents()
window.close()
restored = SetupBuilderWindow(project, project / "settings.json")
assert restored.isMaximized()
restored.showNormal()
app.processEvents()
assert restored.size() == normal_size
restored.close()
window.prefix.clear()
window.suffix.clear()
assert window.target.text() == "1.1"
assert window.build_button.isEnabled()
window.close()
'''
    # Validation uses a placeholder; the subprocess injects the test interpreter.
    interpreter = tmp_path / '.venv/Scripts/python.exe'
    interpreter.parent.mkdir(parents=True)
    interpreter.touch()
    (tmp_path / 'Gitterburg.spec').touch()
    (tmp_path / 'version.txt').write_text('1.1')
    (tmp_path / 'build_setup.py').write_text(
        'import json,sys\nfrom pathlib import Path\n'
        'Path("arguments.json").write_text(json.dumps(sys.argv[1:]))\n'
        'Path("captured_notes.txt").write_text(Path(sys.argv[sys.argv.index("--release-notes-file") + 1]).read_text())\n'
        'print("PROGRESS|100|Done", flush=True)\n')
    completed = subprocess.run([sys.executable, '-c', script, str(tmp_path)], cwd=ROOT,
                               capture_output=True, text=True, timeout=30)
    assert completed.returncode == 0, completed.stdout + completed.stderr


@pytest.mark.parametrize('label', ['V1.1', 'Paderborn 1.0'])
@pytest.mark.parametrize('published_sequence, expected', [(36, True), (35, False), (34, False)])
def test_same_release_name_detects_only_a_newer_build(label, published_sequence, expected):
    payload = {'tag_name': artifact_label(label, tag=True),
               'body': build_setup.release_notes(label, published_sequence),
               'assets': [{'name': build_setup.setup_name_for_version(label) + '.exe'}]}
    result = parse_latest_update(payload, label, 35)
    assert result.is_success
    assert (result.value is not None) is expected


def test_powershell_publisher_uses_the_same_release_identity(tmp_path):
    """Run only publisher helper definitions; never invoke publication."""
    shell = shutil.which('pwsh') or shutil.which('powershell')
    if not shell:
        pytest.skip('PowerShell is unavailable')
    input_path = tmp_path / 'labels.json'
    labels = (*LABELS, '1.0')
    input_path.write_text(json.dumps(labels), encoding='utf-8')
    script = tmp_path / 'helpers.ps1'
    script.write_text(r'''
param([string]$ProjectRoot, [string]$InputPath)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$root = $ProjectRoot
Set-Location -LiteralPath $root
$tokens = $null; $parseErrors = $null
$tree = [Management.Automation.Language.Parser]::ParseFile((Join-Path $root 'publish_github_release.ps1'), [ref]$tokens, [ref]$parseErrors)
if ($parseErrors.Count) { throw $parseErrors[0] }
foreach ($name in @('Normalize-Version', 'Release-Notes')) {
    $definition = $tree.Find({param($node) $node -is [Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq $name}, $true)
    . ([scriptblock]::Create($definition.Extent.Text))
}
$output = foreach ($label in (Get-Content -LiteralPath $InputPath -Raw | ConvertFrom-Json)) {
    $identity = Normalize-Version $label 42 42
    @{ version = $identity.version; tag = $identity.tag; filename = $identity.filename; asset = $identity.asset; notes = (Release-Notes $identity.version 42 $true ('a' * 64)) }
}
ConvertTo-Json -InputObject @($output) -Compress
''', encoding='utf-8')
    result = subprocess.run([shell, '-NoProfile', '-File', str(script), str(ROOT), str(input_path)],
                            capture_output=True, encoding='utf-8', timeout=30)
    assert result.returncode == 0, result.stderr
    for label, identity in zip(labels, json.loads(result.stdout)):
        assert identity['version'] == label
        assert identity['tag'] == release_tag(42)
        assert identity['asset'] == RELEASE_SETUP_ASSET_NAME
        assert identity['filename'] == build_setup.setup_name_for_version(label) + '.exe'
        assert 'updateSequence: 42' in identity['notes']
        assert 'installerSha256: ' + 'a' * 64 in identity['notes']
        metadata = identity['notes'].split('releaseLabel: ', 1)[1].splitlines()[0]
        assert json.loads(metadata) == label
