import pytest

from services import qt_widgets_bundle
from ui_components import native_workbench


def test_widgets_bundle_uses_a_verified_dll_at_the_extraction_root(monkeypatch, tmp_path):
    installed = tmp_path / "installed" / "gitterburg_qt_widgets.dll"
    staged = tmp_path / "staged" / installed.name
    monkeypatch.setattr(qt_widgets_bundle.sys, "platform", "win32")
    monkeypatch.setattr(native_workbench, "native_workbench_library_path", lambda: installed)
    monkeypatch.setattr(native_workbench, "load_native_workbench", lambda path: path if path == staged else None)

    monkeypatch.delenv("GITTERBURG_STAGED_QT_WIDGETS", raising=False)
    assert qt_widgets_bundle.qt_widgets_binaries() == []

    monkeypatch.setenv("GITTERBURG_STAGED_QT_WIDGETS", str(staged))
    assert qt_widgets_bundle.qt_widgets_binaries() == [(str(staged), ".")]

    monkeypatch.setenv("GITTERBURG_STAGED_QT_WIDGETS", str(staged.with_name("invalid.dll")))
    with pytest.raises(RuntimeError, match="does not match the PySide runtime"):
        qt_widgets_bundle.qt_widgets_binaries()
