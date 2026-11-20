"""Installer music remains opt-in and release filenames use display names."""
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import pytest

import build_setup
from services.update_release_parser import parse_latest_update

ROOT = Path(__file__).resolve().parents[1]


def test_packaging_extracts_zipped_tcl_and_tk_libraries(tmp_path, monkeypatch):
    from PyInstaller.utils.hooks import tcl_tk

    libraries = tmp_path / "tcl"
    libraries.mkdir()
    for name, script in (("tcl", "init.tcl"), ("tk", "tk.tcl")):
        with ZipFile(libraries / f"lib{name}9.0.4.zip", "w") as archive:
            archive.writestr(f"{name}_library/{script}", "startup script")

    monkeypatch.setattr(sys, "base_prefix", str(tmp_path))
    monkeypatch.setattr(tcl_tk, "tcltk_info", SimpleNamespace(
        available=True, tcl_version=(9, 0), tk_version=(9, 0),
        tcl_data_dir="//zipfs:/lib/tcl/tcl_library", tk_data_dir="//zipfs:/lib/tcl/tk9.0",
    ))

    staging = tmp_path / "staging"
    assert build_setup.setup_tk_data_arguments(staging) == [
        "--add-data", f"{staging / 'tcl_library'};_tcl_data",
        "--add-data", f"{staging / 'tk_library'};_tk_data",
    ]
    assert (staging / "tcl_library" / "init.tcl").read_text() == "startup script"
    assert (staging / "tk_library" / "tk.tcl").read_text() == "startup script"


@pytest.mark.parametrize('label', ['Tesla 1.0', '1.0 tesla', '1.0', 'V1.0'])
def test_setup_filename_uses_selected_label_and_application(label):
    assert build_setup.setup_name_for_version(label) == f'{label} Gitterburg'
    result = parse_latest_update({'tag_name': 'V1.0', 'body': build_setup.release_notes(label, 42),
                                  'assets': [{'name': f'{label} Gitterburg.exe'}]}, label, 41)
    assert result.is_success and result.value is not None
    assert result.value.installer_name == f'{label} Gitterburg.exe'


def test_generated_wizard_starts_silent_and_music_button_toggles():
    script = r'''
from pathlib import Path
from unittest.mock import Mock
import build_setup

namespace = {"__name__": "wizard_test", "__file__": str(Path(build_setup.__file__))}
source = build_setup.SETUP_WIZARD_SOURCE.replace('__APP_VERSION__', 'Tesla 1.0')
source = source.replace('__APP_UPDATE_SEQUENCE__', '42')
exec(compile(source, "wizard.py", "exec"), namespace)
start = Mock(return_value=True)
stop = Mock()
namespace['start_setup_music'], namespace['stop_setup_music'] = start, stop
wizard = namespace['SetupWizard']()
wizard.root.update()
assert not wizard.music_playing
assert wizard.music_btn.cget('text') == 'Music: Off'
start.assert_not_called()
assert wizard.music_btn.winfo_rootx() < wizard.back_btn.winfo_rootx()
assert wizard.music_btn.winfo_rooty() == wizard.cancel_btn.winfo_rooty()
wizard.music_btn.invoke()
assert wizard.music_playing and wizard.music_btn.cget('text') == 'Music: On'
start.assert_called_once()
wizard.music_btn.invoke()
assert not wizard.music_playing and wizard.music_btn.cget('text') == 'Music: Off'
stop.assert_called_once()
start.return_value = False
wizard.music_btn.invoke()
assert not wizard.music_playing and wizard.music_btn.cget('text') == 'Music: Off'
wizard.show_page(1)
assert wizard.music_btn.winfo_exists()
wizard.finish_close()
assert stop.call_count == 2
'''
    result = subprocess.run([sys.executable, '-c', script], cwd=ROOT,
                            capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stdout + result.stderr
