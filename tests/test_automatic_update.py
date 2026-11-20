from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import build_setup
from services.update_installation import UPDATE_SCRIPT_NAME, replace_application, register_update_task
from services.automatic_update_task import request_automatic_update

ROOT = Path(__file__).resolve().parents[1]


class AutomaticUpdateTests(unittest.TestCase):
    def test_source_runs_do_not_request_privileged_updates(self):
        with patch("services.automatic_update_task.subprocess.Popen") as launch:
            self.assertFalse(request_automatic_update().is_success)
            launch.assert_not_called()

    def test_legacy_or_changed_installer_is_not_advertised_as_silent(self):
        with tempfile.TemporaryDirectory() as directory:
            installer = Path(directory) / "setup.exe"
            installer.write_bytes(b"new setup")
            self.assertFalse(build_setup.installer_supports_silent_update(installer, 99))
            with patch.object(build_setup, "read_build_sequence", return_value=99):
                build_setup.write_installer_update_manifest(installer)
            self.assertTrue(build_setup.installer_supports_silent_update(installer, 99))
            self.assertFalse(build_setup.installer_supports_silent_update(installer, 98))
            installer.write_bytes(b"different setup")
            self.assertFalse(build_setup.installer_supports_silent_update(installer, 99))

    def make_payload(self, root: Path, name: str, content: str) -> Path:
        folder = root / name
        (folder / "_internal").mkdir(parents=True)
        (folder / "Gitterburg.exe").write_text(content)
        (folder / "_internal" / "library.dll").write_text(content)
        return folder

    def test_update_preserves_user_files_and_replaces_internal_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = self.make_payload(root, "source", "new")
            target = self.make_payload(root, "installed", "old")
            (target / "project.stl").write_text("user geometry")
            (target / "_internal" / "obsolete.dll").write_text("old")
            replace_application(source, target)
            self.assertEqual("new", (target / "Gitterburg.exe").read_text())
            self.assertEqual("new", (target / "_internal" / "library.dll").read_text())
            self.assertEqual("user geometry", (target / "project.stl").read_text())
            self.assertFalse((target / "_internal" / "obsolete.dll").exists())
            self.assertEqual([], list(root.glob("GitterburgUpdate_*")))

    def test_locked_file_rolls_back_the_old_application(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = self.make_payload(root, "source", "new")
            target = self.make_payload(root, "installed", "old")
            original = Path.rename

            def fail_internal(path, destination):
                if path == target / "_internal":
                    raise PermissionError("Application is still running")
                return original(path, destination)

            with patch.object(Path, "rename", fail_internal), self.assertRaises(PermissionError):
                replace_application(source, target)
            self.assertEqual("old", (target / "Gitterburg.exe").read_text())
            self.assertEqual("old", (target / "_internal" / "library.dll").read_text())

    @unittest.skipUnless(os.name == "nt", "Windows open-file sharing")
    def test_interactive_setup_keeps_existing_files_when_a_runtime_file_is_open(self):
        namespace = {"__name__": "test_setup", "__APP_UPDATE_SEQUENCE__": 99}
        exec(compile(build_setup.SETUP_WIZARD_SOURCE, "setup.py", "exec"), namespace)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = self.make_payload(root, "source", "new")
            target = self.make_payload(root, "installed", "old")
            runtime_file = target / "_internal" / "library.dll"
            errors = []
            wizard = SimpleNamespace(
                root=SimpleNamespace(after=lambda delay, callback: callback()),
                source_dir=lambda temp_dir: source,
                update_install_status=lambda message: None,
                finish_error=errors.append,
            )
            namespace["remove_existing_gitterburg_installations"] = lambda target_dir: None
            with runtime_file.open("rb"):
                namespace["SetupWizard"].install(wizard, target)
            self.assertEqual(1, len(errors))
            self.assertIn("Close all Gitterburg windows", errors[0])
            self.assertEqual("old", (target / "Gitterburg.exe").read_text())
            self.assertEqual("old", runtime_file.read_text())
            self.assertEqual([], list(root.glob("gitterburg-install-*")))

    def test_interactive_setup_repairs_partial_install_with_readonly_leftover(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = self.make_payload(root, "source", "new")
            target = self.make_payload(root, "installed", "old")
            (target / "Gitterburg.exe").unlink()
            leftover = target / "_internal" / "library.dll"
            leftover.chmod(0o444)
            (target / "project.stl").write_text("user geometry")
            try:
                replace_application(source, target, allow_repair=True)
                self.assertEqual("new", (target / "Gitterburg.exe").read_text())
                self.assertEqual("new", leftover.read_text())
                self.assertEqual("user geometry", (target / "project.stl").read_text())
                self.assertEqual([], list(root.glob("gitterburg-install-*")))
            finally:
                if leftover.exists():
                    leftover.chmod(0o666)

    def test_incomplete_payload_cannot_touch_installation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "bad"
            source.mkdir()
            target = self.make_payload(root, "installed", "old")
            with self.assertRaises(ValueError):
                replace_application(source, target)
            self.assertEqual("old", (target / "Gitterburg.exe").read_text())

    @unittest.skipUnless(os.name == "nt", "Windows ACL rollback")
    def test_permission_failure_restores_old_application(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = self.make_payload(root, "source", "new")
            target = self.make_payload(root, "installed", "old")
            failure = subprocess.CalledProcessError(5, ["icacls.exe"])
            with patch("services.update_installation._inherit_installation_permissions", side_effect=failure):
                with self.assertRaises(subprocess.CalledProcessError):
                    replace_application(source, target)
            self.assertEqual("old", (target / "Gitterburg.exe").read_text())
            self.assertEqual("old", (target / "_internal" / "library.dll").read_text())

    def test_unprotected_install_cannot_register_privileged_task(self):
        with tempfile.TemporaryDirectory() as directory, patch("subprocess.run") as run:
            self.assertFalse(register_update_task(Path(directory), ROOT / "installer_assets/gitterburg_auto_update.ps1"))
            run.assert_not_called()

    def test_generated_silent_setup_runs_without_window_or_shortcuts(self):
        namespace = {"__name__": "test_setup"}
        source = build_setup.SETUP_WIZARD_SOURCE.replace("__APP_VERSION__", "V9.0")
        source = source.replace("__APP_UPDATE_SEQUENCE__", "99")
        exec(compile(source, "setup.py", "exec"), namespace)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            payload = self.make_payload(root, "Gitterburg", "new")
            target = self.make_payload(root, "installed", "old")
            archive = root / "payload.zip"
            import zipfile
            with zipfile.ZipFile(archive, "w") as output:
                for path in payload.rglob("*"):
                    output.write(path, path.relative_to(root))
            script = root / UPDATE_SCRIPT_NAME
            script.write_text("new updater")
            (target / UPDATE_SCRIPT_NAME).write_text("old updater")
            namespace["bundled_path"] = lambda name: script if name == UPDATE_SCRIPT_NAME else archive
            namespace["is_running_as_admin"] = lambda: True
            namespace["register_uninstaller"] = lambda *args: None
            namespace["SetupWizard"] = lambda: self.fail("Silent setup created a UI")
            self.assertEqual(0, namespace["run_silent_update"](target))
            self.assertEqual(99, json.loads((target / "update_state.json").read_text())["sequence"])
            self.assertEqual("new", (target / "Gitterburg.exe").read_text())
            self.assertEqual("new updater", (target / UPDATE_SCRIPT_NAME).read_text())

    def test_powershell_feed_hash_download_and_launch_in_isolation(self):
        script = ROOT / "installer_assets/gitterburg_auto_update.ps1"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "Gitterburg.exe").write_text("installed")
            (root / "update_state.json").write_text('{"sequence":1}')
            wrapper = root / "test.ps1"
            quoted = str(script).replace("'", "''")
            wrapper.write_text(f". '{quoted}' -ValidateOnly\n" + r'''
$installDir = $PSScriptRoot
$application = Join-Path $installDir 'Gitterburg.exe'
$statePath = Join-Path $installDir 'update_state.json'
$cache = Join-Path $installDir '.updates'
$bytes = [Text.Encoding]::UTF8.GetBytes('verified installer')
$hash = [BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash($bytes)).Replace('-','')
$script:installerName = 'V9.0 SetUp_Gitterburg.exe'
$script:installerDeclaration = ''
function Invoke-RestMethod {
    $assets = @(@{
        name=$script:installerName; digest="sha256:$hash";
        browser_download_url='https://github.com/aserdargl/Gitterburg-Releases/releases/download/V9.0/setup.exe'
    })
    if ($script:installerDeclaration) {
        $assets = @(@{name='tools.exe'; digest=('sha256:' + ('0' * 64));
                      browser_download_url='https://github.com/aserdargl/Gitterburg-Releases/releases/download/V9.0/tools.exe'}) + $assets
    }
    return @{body="updateSequence: 2`nsilentUpdate: 1`n$script:installerDeclaration"; assets=$assets}
}
function Invoke-WebRequest { param($Uri,$Headers,$OutFile,[switch]$UseBasicParsing,$TimeoutSec)
    if ($Uri -notlike '*/setup.exe') { throw 'Wrong asset selected' }
    [IO.File]::WriteAllBytes($OutFile,$bytes)
}
$script:applicationRunning = $true
$script:waited = $false
function Test-ApplicationRunning { return $script:applicationRunning }
function Start-Sleep { param($Seconds)
    $script:waited = $true
    $script:applicationRunning = $false
}
function Start-Process { param($FilePath,$ArgumentList,$WindowStyle,[switch]$Wait,[switch]$PassThru)
    if ($script:applicationRunning -or -not $script:waited) { throw 'Setup did not wait for application exit' }
    if ($ArgumentList -ne ('--silent-update "{0}"' -f $installDir)) { throw 'Wrong target' }
    if ($WindowStyle -ne 'Hidden' -or -not $Wait) { throw 'Visible or detached installation' }
    Set-Content -LiteralPath (Join-Path $installDir 'launched.txt') -Value $FilePath
    return @{ExitCode=0}
}
Invoke-AutomaticUpdate
if (-not (Test-Path (Join-Path $installDir 'launched.txt'))) { throw 'Setup never started' }
# A bad digest must never execute a downloaded program.
Remove-Item -LiteralPath (Join-Path $installDir 'launched.txt')
foreach ($newName in @('Tesla 1.0 Gitterburg.exe', '1.0 tesla Gitterburg.exe', '1.1.Paderborn.Gitterburg.exe')) {
    $script:installerName = $newName
    Invoke-AutomaticUpdate
    if (-not (Test-Path (Join-Path $installDir 'launched.txt'))) { throw 'Named setup never started' }
    Remove-Item -LiteralPath (Join-Path $installDir 'launched.txt')
}
$script:installerDeclaration = "installerSha256: $hash"
$script:installerName = 'any-name.EXE'
Invoke-AutomaticUpdate
if (-not (Test-Path (Join-Path $installDir 'launched.txt'))) { throw 'Declared setup never started' }
Remove-Item -LiteralPath (Join-Path $installDir 'launched.txt')
$script:installerDeclaration = 'installerSha256: invalid'
try { Invoke-AutomaticUpdate; throw 'Invalid declaration accepted' } catch {
    if ($_.Exception.Message -ne 'No verified silent-update installer is available.') { throw }
}
$script:installerDeclaration = ''
$hash = '0' * 64
try { Invoke-AutomaticUpdate; throw 'Bad hash accepted' } catch {
    if ($_.Exception.Message -ne 'Installer SHA-256 verification failed.') { throw }
}
if (Test-Path (Join-Path $installDir 'launched.txt')) { throw 'Corrupt setup executed' }
''', encoding="utf-8")
            result = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(wrapper)], capture_output=True, text=True)
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
