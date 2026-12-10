import pytest
from PySide6.QtWidgets import QComboBox, QFileDialog, QLineEdit, QSpinBox, QTableWidget

from ui_components import form_controls, native_workbench


@pytest.mark.parametrize("native", [False, True])
def test_shared_form_sizing_preserves_explicit_and_embedded_layouts(native, monkeypatch):
    if native:
        library = native_workbench._native_workbench()
        if not hasattr(library, "gitterburg_apply_default_form_size"):
            pytest.skip("Qt Widgets library predates shared form sizing")
    else:
        monkeypatch.setattr(native_workbench, "_native_workbench", lambda: None)

    size_control = form_controls.apply_default_form_size
    width, height = form_controls.FORM_CONTROL_WIDTH, form_controls.FORM_CONTROL_HEIGHT

    spin = QSpinBox()
    spin.setFixedWidth(150)
    size_control(spin)
    assert (spin.minimumWidth(), spin.maximumHeight()) == (150, height)

    editor = QLineEdit()
    editor.setProperty(form_controls.KEEP_FORM_WIDTH, True)
    size_control(editor)
    assert editor.minimumWidth() == 0
    assert editor.maximumHeight() == height

    combo = QComboBox()
    combo.addItem("Wide selector " * 10)
    size_control(combo)
    assert combo.minimumWidth() == 0
    assert combo.maximumHeight() == height

    plain = QLineEdit()
    size_control(plain)
    assert (plain.maximumWidth(), plain.maximumHeight()) == (width, height)

    table = QTableWidget()
    dialog = QFileDialog()
    for child in (spin.lineEdit(), QLineEdit(table.viewport()), QLineEdit(dialog)):
        before = child.minimumSize(), child.maximumSize()
        size_control(child)
        assert (child.minimumSize(), child.maximumSize()) == before
