"""Protection must succeed before setup creates a SYSTEM update task."""

from pathlib import Path
import ctypes
import os
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from services.update_installation import register_update_task


class UpdateInstallationPermissionTests(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "Windows ACL regression")
    def test_installed_files_remain_readable_but_not_writable(self):
        if ctypes.windll.shell32.IsUserAnAdmin():
            self.skipTest("Requires a normal desktop user token")
        real_run = subprocess.run
        user_sid = real_run(["whoami", "/user", "/fo", "csv", "/nh"],
                            capture_output=True, text=True, check=True).stdout.strip().split(',')[-1].strip('"')
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "installed"
            (target / "_internal").mkdir(parents=True)
            executable = target / "Gitterburg.exe"
            library = target / "_internal" / "library.dll"
            executable.write_bytes(b"application")
            library.write_bytes(b"library")

            def run_acl_only(command, **kwargs):
                if command[0] == "icacls.exe":
                    return real_run(command, **kwargs)
                return subprocess.CompletedProcess(command, 0)

            try:
                with patch("services.update_installation.is_protected_installation", return_value=True), \
                        patch("services.update_installation.shutil.copy2"), \
                        patch("services.update_installation.subprocess.run", side_effect=run_acl_only):
                    self.assertTrue(register_update_task(target, target / "source.ps1"))
                self.assertEqual(b"application", executable.read_bytes())
                self.assertEqual(b"library", library.read_bytes())
                with self.assertRaises(PermissionError):
                    executable.open("ab")
            finally:
                real_run(["icacls.exe", str(target), "/grant:r", f"*{user_sid}:F", "/T", "/Q"],
                         check=True, capture_output=True)

    def test_ownership_precedes_acl_changes_and_task_registration(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            with patch("services.update_installation.is_protected_installation", return_value=True), \
                    patch("services.update_installation.shutil.copy2"), \
                    patch("services.update_installation.subprocess.run") as run:
                self.assertTrue(register_update_task(target, target / "source.ps1"))
            commands = [call.args[0] for call in run.call_args_list]
            self.assertEqual(["takeown.exe", "/F", str(target), "/A", "/R"], commands[0])
            self.assertEqual(subprocess.DEVNULL, run.call_args_list[0].kwargs["stdin"])
            self.assertIn("/reset", commands[1])
            self.assertIn("*S-1-5-32-545:(OI)(CI)RX", commands[2])
            self.assertEqual("schtasks.exe", commands[3][0])
            self.assertTrue(all(call.kwargs["check"] for call in run.call_args_list))

    def test_failed_ownership_never_registers_a_system_task(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            failure = subprocess.CalledProcessError(5, ["takeown.exe"])
            with patch("services.update_installation.is_protected_installation", return_value=True), \
                    patch("services.update_installation.shutil.copy2"), \
                    patch("services.update_installation.subprocess.run", side_effect=failure) as run:
                with self.assertRaises(subprocess.CalledProcessError):
                    register_update_task(target, target / "source.ps1")
            run.assert_called_once()


if __name__ == "__main__":
    unittest.main()
