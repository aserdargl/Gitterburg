"""Mouse and geometry regressions for the DoE Variables table."""

from types import SimpleNamespace

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QComboBox, QLineEdit, QSpinBox

from styles import get_global_stylesheet
from ui_components.sample_batch_parameters import SampleBatchParameters
from ui_components.sample_naming_styles import doe_stylesheet


def test_variable_controls_fill_rows_and_respond_to_one_click(qt_application, monkeypatch):
    monkeypatch.setattr("ui_components.sample_batch_form.active_mode_form", lambda _: None)
    owner = SimpleNamespace(current_mode="Normal", inputs={}, input_meta={})
    choice = QComboBox()
    choice.addItems(["BCC", "FCC"])
    fields = [("form", "Lattice", "BCC", choice),
              ("cell", "Cell size", 2, QSpinBox()),
              ("name", "Sample name", "Prototype", QLineEdit())]
    parameters = SampleBatchParameters(owner, fields, {})
    parameters.setObjectName("DoePage")
    parameters.setStyleSheet(get_global_stylesheet() + doe_stylesheet())
    table = parameters.variables
    parameters.layout().addWidget(table)
    try:
        for factor in parameters.factors.values():
            factor.variable.setChecked(True)
        parameters.resize(430, 380)
        parameters.show()
        QTest.qWait(10)

        text = parameters.factors["name"].selection
        numeric = parameters.factors["cell"]
        dropdown = parameters.factors["form"]
        assert text.height() == table.cellWidget(2, 1).height()
        assert dropdown.selection.height() == table.cellWidget(0, 0).height()
        assert numeric.mode.height() + numeric.first.height() == table.cellWidget(1, 1).height()
        assert numeric.first.height() == numeric.last.height()

        QTest.mouseClick(text, Qt.MouseButton.LeftButton, pos=text.rect().bottomLeft())
        assert text.hasFocus()
        QTest.keyClicks(text, "Updated")
        assert parameters.values("name") == ("Updated",)

        QTest.mouseClick(numeric.mode, Qt.MouseButton.LeftButton, pos=numeric.mode.rect().center())
        assert numeric.mode.view().isVisible()
        QTest.keyClick(numeric.mode.view(), Qt.Key.Key_Escape)

        QTest.mouseClick(dropdown.selection, Qt.MouseButton.LeftButton, pos=dropdown.selection.rect().center())
        assert dropdown.menu.isVisible()
        QTest.keyClick(dropdown.menu, Qt.Key.Key_Escape)
    finally:
        table.close()
        parameters.close()
        parameters.deleteLater()
