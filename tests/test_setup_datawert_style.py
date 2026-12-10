import json
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import build_setup
from setup_builder_ui import start_build_process
from setup_build_status import pyinstaller_stage, pyinstaller_status


ROOT = Path(__file__).resolve().parents[1]
REMOVED_ADDIN_NAME = "Solid" + "Works"
REMOVED_ADDIN_FUNCTION = "register_" + "solid" + "works" + "_addin"


class DataWertStyleSetupTests(unittest.TestCase):
    def setUp(self):
        runtime = tempfile.TemporaryDirectory(prefix="gitterburg-setup-test-")
        self.addCleanup(runtime.cleanup)
        scratch = Path(runtime.name)
        for name, value in (("gettempdir", lambda: runtime.name), ("BUILD_SEQUENCE_FILE", scratch / "build_sequence.txt")):
            setting = patch.object(build_setup, name, value)
            setting.start()
            self.addCleanup(setting.stop)
        self.build_source = (ROOT / "build_setup.py").read_text(encoding="utf-8")
        self.builder_source = (ROOT / "setup_builder_ui.py").read_text(encoding="utf-8")

    def test_build_uses_datawert_style_python_setup_not_inno(self):
        self.assertEqual("Tesla 1.0 Gitterburg", build_setup.setup_name_for_version("Tesla 1.0"))
        self.assertIn('SETUP_PAYLOAD_DIR = "GitterburgSetUpFiles"', self.build_source)
        self.assertIn("SETUP_WIZARD_SOURCE = r'''", self.build_source)
        self.assertIn('"--onefile"', self.build_source)
        self.assertIn('"--uac-admin"', self.build_source)
        self.assertNotIn("GitterburgSetup.iss", self.build_source)
        self.assertNotIn("ISCC.exe", self.build_source)

    def test_old_inno_setup_sources_are_removed(self):
        self.assertFalse((ROOT / "build_installer.ps1").exists())
        self.assertFalse((ROOT / "installer_assets" / "GitterburgSetup.iss").exists())

    def test_setup_wizard_registers_only_gitterburg_uninstaller(self):
        self.assertIn("def register_uninstaller", self.build_source)
        self.assertNotIn(REMOVED_ADDIN_FUNCTION, self.build_source)
        self.assertNotIn(f"SOFTWARE\\\\{REMOVED_ADDIN_NAME}\\\\AddIns", self.build_source)
        self.assertIn("QuietUninstallString", self.build_source)
        self.assertIn("Create a desktop shortcut", self.build_source)

    def test_setup_wizard_removes_legacy_program_files_install(self):
        self.assertIn("UNINSTALL_REGISTRY_ROOTS", build_setup.SETUP_WIZARD_SOURCE)
        self.assertIn("Software\\WOW6432Node\\Microsoft", build_setup.SETUP_WIZARD_SOURCE)
        self.assertIn("remove_existing_gitterburg_installations(target_dir)", self.build_source)
        self.assertIn("uses_inno_uninstaller", self.build_source)
        self.assertIn("/VERYSILENT", self.build_source)

    def test_setup_wizard_defaults_to_program_files(self):
        self.assertIn("DEFAULT_INSTALL_DIR", build_setup.SETUP_WIZARD_SOURCE)
        self.assertIn("ProgramFiles", build_setup.SETUP_WIZARD_SOURCE)
        self.assertIn("winreg.HKEY_LOCAL_MACHINE", build_setup.SETUP_WIZARD_SOURCE)
        self.assertIn('HKLM\\\\Software\\\\Microsoft', build_setup.SETUP_WIZARD_SOURCE)

    def test_generated_setup_wizard_source_compiles(self):
        compile(build_setup.SETUP_WIZARD_SOURCE, "gitterburg_setup_wizard.py", "exec")

    def test_setup_builder_uses_setupmaker_identity(self):
        self.assertIn('BUILDER_NAME = "SetUpMaker"', self.builder_source)
        self.assertIn("Gitterburg Setup Maker", self.builder_source)
        self.assertIn('"--publish-github"', self.builder_source)
        self.assertIn("QPlainTextEdit", self.builder_source)
        self.assertIn("--release-notes-file", self.builder_source)
        self.assertNotIn("build_installer.ps1", self.builder_source)

    def test_pyinstaller_output_has_user_facing_build_details(self):
        """Long PyInstaller stages must explain their current sub-operation."""
        self.assertIn("bagimliliklar analiz ediliyor", pyinstaller_status("checking Analysis").lower())
        self.assertIn("son klasorde", pyinstaller_status("Building COLLECT").lower())
        self.assertIn('line.startswith("DETAIL|")', self.builder_source)

    def test_pyinstaller_output_advances_setup_progress(self):
        """Long packaging work must advance instead of appearing frozen."""
        analysis = pyinstaller_stage("checking Analysis")
        collect = pyinstaller_stage("Building COLLECT")
        self.assertIsNotNone(analysis)
        self.assertIsNotNone(collect)
        self.assertLess(analysis[0], collect[0])
        with patch.object(build_setup, "progress") as report:
            value = build_setup.forward_pyinstaller_line("Building COLLECT", 18, 18, 68)
        self.assertGreater(value, 18)
        report.assert_called_once()

    def test_pyinstaller_progress_never_moves_backwards(self):
        """Repeated hook messages must not reduce visible progress."""
        with patch.object(build_setup, "progress"):
            value = build_setup.forward_pyinstaller_line("checking Analysis", 60, 18, 68)
        self.assertEqual(value, 60)

    def test_setup_builder_decodes_utf8_rust_output(self):
        """Maturin emoji output must not revive the Windows charmap failure."""
        command = [
            sys.executable, "-c",
            "import sys; sys.stdout.buffer.write('🐍 Rust hazır'.encode('utf-8'))",
        ]
        process = start_build_process(command, ROOT)
        stdout, _ = process.communicate()
        self.assertEqual(process.returncode, 0)
        self.assertEqual(stdout, "🐍 Rust hazır")

    def test_pyinstaller_specs_required_by_builder_paths_exist(self):
        self.assertTrue((ROOT / "Gitterburg.spec").is_file())
        self.assertTrue((ROOT / "SetupBuilder.spec").is_file())
        self.assertIn('"Gitterburg.spec"', self.build_source)
        builder_script = (ROOT / "build_setup_builder.ps1").read_text(encoding="utf-8")
        self.assertIn('"SetupBuilder.spec"', builder_script)

    def test_setup_builder_cleanup_does_not_emit_empty_glob_error(self):
        builder_script = (ROOT / "build_setup_builder.ps1").read_text(encoding="utf-8")
        self.assertNotIn('attrib -R "$path\\*"', builder_script)
        self.assertIn("Get-ChildItem -LiteralPath $path", builder_script)

    def test_publish_dir_matches_datawert_style_config(self):
        config = json.loads((ROOT / "update_publish_config.json").read_text(encoding="utf-8"))
        self.assertEqual(config["publish_dir"], r"C:\Users\Ahmet Serdar\MyDrive\X-MySoftware\Gitterburg")

    def test_remove_path_removes_readonly_build_directory(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            target = Path(temp_dir) / "old_build"
            child = target / "localpycs"
            child.mkdir(parents=True)
            child.chmod(stat.S_IREAD)
            build_setup.remove_path(target)
            self.assertFalse(target.exists())

    def test_build_keeps_only_setup_in_the_drive_folder(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            drive = root / "Drive"
            legacy = root / "dist_installer"
            legacy.mkdir()
            previous = legacy / "previous.exe"
            previous.write_bytes(b"previous")

            def fake_build(workspace):
                app = workspace / "dist_release/Gitterburg"
                app.mkdir(parents=True)
                (app / "Gitterburg.exe").write_bytes(b"app")

            def fake_installer(version, setup_zip):
                self.assertTrue(setup_zip.is_file())
                installer = setup_zip.parent / f"{build_setup.setup_name_for_version(version)}.exe"
                installer.write_bytes(b"setup")
                return installer

            with (patch.object(build_setup, "ROOT", root),
                  patch.object(build_setup, "TemporaryDirectory", wraps=tempfile.TemporaryDirectory) as workspace,
                  patch.object(build_setup, "write_version"),
                  patch.object(build_setup, "build_app", side_effect=fake_build),
                  patch.object(build_setup, "cache_orca_runtime", return_value=root / "orca.zip"),
                  patch.object(build_setup, "stage_orca_runtime"),
                  patch.object(build_setup, "cache_sla_runtimes", return_value=(
                      root / "prusa.zip", root / "uvtools.zip", root / "LICENSE",
                  )) as cache_sla,
                  patch.object(build_setup, "stage_sla_runtimes") as stage_sla,
                  patch.object(build_setup, "build_setup_exe", side_effect=fake_installer),
                  patch.object(build_setup, "publish_dir", return_value=drive),
                  patch.object(build_setup, "write_installer_update_manifest") as manifest):
                build_setup.run_build_steps("V3.3", 12, False, False)

            manifest.assert_not_called()
            cache_sla.assert_called_once_with()
            stage_sla.assert_called_once()
            archives, app_directory = stage_sla.call_args.args
            self.assertEqual(archives, cache_sla.return_value)
            self.assertEqual(app_directory.name, "Gitterburg")
            workspace.assert_called_once()
            self.assertEqual(list(legacy.iterdir()), [previous])
            installer, = drive.iterdir()
            self.assertEqual(installer.name, f"{build_setup.setup_name_for_version('V3.3')}.exe")
            self.assertEqual(installer.read_bytes(), b"setup")

    def test_github_publish_updates_existing_release(self):
        with tempfile.TemporaryDirectory() as directory:
            installer = Path(directory) / "V3.3 Gitterburg.exe"
            installer.write_bytes(b"setup")
            with (patch.object(build_setup, "find_github_cli", return_value="gh"),
                  patch.object(build_setup, "ensure_github_cli_ready"),
                  patch.object(build_setup, "require_current_release_sequence"),
                  patch.object(build_setup, "github_release_exists", return_value=True),
                  patch.object(build_setup, "installer_sha256", return_value="a" * 64),
                  patch.object(build_setup, "run") as run):
                build_setup.publish_github_release(installer, "V3.3", 12, False)
        self.assertEqual(run.call_count, 2)
        self.assertEqual(run.call_args_list[0].args[0][1:3], ["release", "upload"])
        self.assertEqual(run.call_args_list[1].args[0][1:3], ["release", "edit"])
        self.assertIn("updateSequence: 12", " ".join(run.call_args_list[1].args[0]))
        self.assertIn("installerSha256: " + "a" * 64, " ".join(run.call_args_list[1].args[0]))

    def test_powershell_github_publish_keeps_sequence_metadata(self):
        source = (ROOT / "publish_github_release.ps1").read_text(encoding="utf-8")
        self.assertIn("function Release-Notes", source)
        self.assertIn("updateSequence: $SequenceValue", source)
        self.assertIn("Read-BuildSequence", source)
        self.assertIn('"release", "edit"', source)
        self.assertNotIn('"Gitterburg $Version setup release."', source)

    def test_github_publish_fails_when_cli_is_missing(self):
        installer = ROOT / "dist_installer" / "V3.3 SetUp_Gitterburg.exe"
        with patch.object(build_setup, "find_github_cli", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "GitHub CLI was not found"):
                build_setup.publish_github_release(installer, "V3.3", 12, False)

    def test_github_publish_requires_configured_source_branch(self):
        """The legacy main path must never publish a new release."""
        with patch.object(build_setup, "current_git_branch", return_value="main"):
            with patch.object(build_setup, "release_source_branch", return_value="github-new"):
                with self.assertRaisesRegex(RuntimeError, "github-new"):
                    build_setup.ensure_release_source_branch()

    def test_github_publish_accepts_new_release_branch(self):
        """The configured development line must remain publishable."""
        with patch.object(build_setup, "current_git_branch", return_value="github-new"):
            with patch.object(build_setup, "release_source_branch", return_value="github-new"):
                build_setup.ensure_release_source_branch()

    def test_powershell_publish_uses_shared_branch_policy(self):
        """The standalone publisher must not bypass the shared config."""
        source = (ROOT / "publish_github_release.ps1").read_text(encoding="utf-8")
        self.assertIn("Read-ReleaseSourceBranch", source)
        self.assertIn("Assert-ReleaseSourceBranch", source)
        self.assertIn("release_source_branch", source)

    def test_cleanup_old_releases_uses_tag_name_not_release_title(self):
        delete_commands = []

        def fake_run(command, **_kwargs):
            if command[1:3] == ["release", "list"]:
                stdout = json.dumps([{"name": "Gitterburg V3.2", "tagName": "V3.2"}, {"tagName": "V3.3"}])
                return subprocess.CompletedProcess(command, 0, stdout=stdout, stderr="")
            delete_commands.append(command)
            return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

        with patch.object(build_setup.subprocess, "run", side_effect=fake_run):
            build_setup.cleanup_old_releases("gh", "aserdargl/Gitterburg-Releases", "V3.3")

        self.assertEqual(delete_commands[0][3], "V3.2")
        self.assertNotIn("Gitterburg", delete_commands[0])

    def test_delete_github_release_ignores_missing_old_release(self):
        result = subprocess.CompletedProcess(["gh"], 1, stdout="", stderr="release not found")

        with patch.object(build_setup.subprocess, "run", return_value=result):
            build_setup.delete_github_release("gh", "aserdargl/Gitterburg-Releases", "V3.2")

    def test_github_publish_progress_finishes_at_100(self):
        progress_values = []
        with (patch.object(build_setup, "write_version"),
              patch.object(build_setup, "build_app"),
              patch.object(build_setup, "cache_orca_runtime"),
              patch.object(build_setup, "stage_orca_runtime"),
              patch.object(build_setup, "cache_sla_runtimes"),
              patch.object(build_setup, "stage_sla_runtimes"),
              patch.object(build_setup, "write_setup_zip", return_value=ROOT / "setup.zip"),
              patch.object(build_setup, "build_setup_exe", return_value=ROOT / "setup.exe"),
              patch.object(build_setup, "write_installer_update_manifest"),
              patch.object(build_setup, "copy_installer_to_publish_dir", return_value=ROOT / "setup.exe"),
              patch.object(build_setup, "publish_github_release"),
              patch.object(build_setup, "progress", side_effect=lambda percent, _message: progress_values.append(percent))):
            build_setup.run_build_steps("V3.3", 12, True, False)

        self.assertLess(progress_values.index(92), progress_values.index(100))
        self.assertLess(progress_values.index(96), progress_values.index(100))
        self.assertEqual(progress_values[-1], 100)

    def test_build_lock_blocks_second_builder(self):
        lock = build_setup.acquire_build_lock()
        try:
            with self.assertRaisesRegex(RuntimeError, "already running"):
                build_setup.acquire_build_lock()
        finally:
            build_setup.release_build_lock(lock)

    def test_build_sequence_increments_each_setup(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            sequence_path = Path(temp_dir) / "build_sequence.txt"
            app_version_path = Path(temp_dir) / "app_version.py"
            with patch.object(build_setup, "BUILD_SEQUENCE_FILE", sequence_path), patch.object(build_setup, "APP_VERSION_FILE", app_version_path):
                self.assertEqual(build_setup.next_build_sequence(), 1)
                build_setup.write_build_sequence(41)
                self.assertEqual(build_setup.next_build_sequence(), 42)

    def test_build_sequence_never_reuses_embedded_update_number(self):
        """A stale counter must not cause a published update number to repeat."""
        with tempfile.TemporaryDirectory() as temp_dir:
            sequence_path = Path(temp_dir) / "build_sequence.txt"
            app_version_path = Path(temp_dir) / "app_version.py"
            sequence_path.write_text("12\n", encoding="utf-8")
            app_version_path.write_text("APP_UPDATE_SEQUENCE = 13\n", encoding="utf-8")
            with patch.object(build_setup, "BUILD_SEQUENCE_FILE", sequence_path), patch.object(build_setup, "APP_VERSION_FILE", app_version_path):
                self.assertEqual(build_setup.next_build_sequence(), 14)

    def test_manual_version_prevents_old_auto_increment_path(self):
        version = build_setup.resolve_build_version("V3.3.11", True, True, "V5.7")
        self.assertEqual("V5.7", version)

    def test_setup_build_keeps_current_version_by_default(self):
        """A setup build must not increment the version without explicit input."""
        with patch.object(sys, "argv", ["build_setup.py"]):
            args = build_setup.parse_args()
        version = build_setup.resolve_build_version("V3.3", args.bump_minor, args.bump_major, args.version)
        self.assertEqual("V3.3", version)

    def test_old_inverted_version_flags_are_removed(self):
        """The implicit auto-bump command path must not return."""
        self.assertNotIn("--no-version-increment", self.build_source)
        self.assertNotIn("--no-version-bump", self.build_source)
        self.assertEqual("V3.4", build_setup.resolve_build_version("V3.3", True, False, None))

    def test_versions_are_always_two_component(self):
        self.assertEqual("V1.0", build_setup.normalize_version("V1.0.2"))
        self.assertEqual("V1.1", build_setup.bump_minor("V1.0.9"))
        self.assertEqual("V2.0", build_setup.bump_major("V1.9.4"))
        self.assertNotIn("middle_spin", self.builder_source)


if __name__ == "__main__":
    unittest.main()
