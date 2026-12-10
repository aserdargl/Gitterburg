"""Select sample quantities for a DoE build plate."""

import os
from pathlib import Path
from shutil import which

from PySide6.QtCore import QProcess, Qt
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QHeaderView, QLabel, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from services.doe_slicer_plate import MAX_COPIES
from services.file_dialog_history import get_save_file_name
from services.window_size_state import bind_window_size_state
from ui_components.numeric_stepper import NumericStepper


def open_doe_plate(app, path):
    from services.orca_slicer import find_orca_executable

    controls = getattr(app, "orca_slicer_controls", None)
    configured = controls.selection.get("executable", "") if controls else ""
    orca = find_orca_executable(configured if isinstance(configured, str) else "")
    prusa = which("prusa-slicer")
    if not prusa and os.name == "nt" and os.environ.get("ProgramFiles"):
        installed = Path(os.environ["ProgramFiles"]) / "Prusa3D/PrusaSlicer/prusa-slicer.exe"
        if installed.is_file():
            prusa = installed
    for executable in (orca, prusa):
        if executable and QProcess.startDetached(str(executable), [str(path.resolve())])[0]:
            return True
    return False


class DoeSlicerDialog(QDialog):
    def __init__(self, batch, manifest, samples):
        super().__init__(batch)
        self.t = batch.t
        self.manifest = manifest
        self.samples = samples
        self.selection = None
        self.setObjectName("DoeSlicerDialog")
        self.setWindowTitle(self.t("Slicer aktar\u0131m\u0131", "Send to slicer"))
        self.setWindowFlag(Qt.WindowType.WindowMinMaxButtonsHint)
        self.setMinimumSize(450, 280)
        self.resize(540, 420)
        layout = QVBoxLayout(self)
        note = QLabel(self.t(
            "Her numune bas\u0131labilir bir \u00e7er\u00e7eveye yerle\u015ftirilir. Atlamak i\u00e7in kopya adedini 0 yap\u0131n.",
            "Each sample gets a printable frame. Set its copy count to 0 to skip it.",
        ))
        note.setWordWrap(True)
        layout.addWidget(note)
        table = QTableWidget(len(samples), 2)
        copies_label = self.t("Kopya", "Copies")
        table.setHorizontalHeaderLabels([self.t("Numune", "Sample"), copies_label])
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        table.verticalHeader().hide()
        table.verticalHeader().setDefaultSectionSize(28)
        self.quantities = []
        for row, sample in enumerate(samples):
            name = QTableWidgetItem(sample.name)
            name.setFlags(name.flags() & ~Qt.ItemFlag.ItemIsEditable)
            name.setToolTip(str(sample.path))
            table.setItem(row, 0, name)
            stepper = NumericStepper(0, MAX_COPIES, 0, 1)
            stepper.setFixedHeight(25)
            stepper.setAccessibleName(f"{sample.name} - {copies_label}")
            stepper.setValue(1)
            table.setCellWidget(row, 1, stepper)
            self.quantities.append(stepper)
        layout.addWidget(table)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.status)
        buttons = QDialogButtonBox()
        save = buttons.addButton(self.t("3MF kaydet", "Save 3MF"), QDialogButtonBox.ButtonRole.AcceptRole)
        send = buttons.addButton(self.t("Kaydet ve a\u00e7", "Save and open"), QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton(self.t("Vazge\u00e7", "Cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        save.clicked.connect(lambda: self._choose_destination(False))
        send.clicked.connect(lambda: self._choose_destination(True))
        buttons.rejected.connect(self.reject)
        for button in buttons.buttons():
            button.setAutoDefault(False)
            button.setFixedHeight(25)
        layout.addWidget(buttons)
        bind_window_size_state(self, "DoeSlicerDialog")

    def _choose_destination(self, open_in_slicer):
        quantities = tuple(int(stepper.value()) for stepper in self.quantities)
        copies = tuple((sample, count) for sample, count in zip(self.samples, quantities) if count)
        if not copies:
            self.status.setText(self.t("En az bir numune se\u00e7in.", "Choose at least one sample."))
            return
        path = get_save_file_name(
            self, self.t("Bask\u0131 tablas\u0131n\u0131 kaydet", "Save build plate"),
            str(self.manifest.with_name(f"{self.manifest.stem}-plate.3mf")), "3MF (*.3mf)",
        )
        if not path:
            return
        destination = Path(path)
        if destination.suffix.lower() != ".3mf":
            self.status.setText(self.t("Dosya ad\u0131 .3mf ile bitmeli.", "Use a filename ending in .3mf."))
            return
        if destination.resolve() in {sample.path.resolve() for sample in self.samples}:
            self.status.setText(self.t("Tabla i\u00e7in farkl\u0131 bir dosya ad\u0131 se\u00e7in.",
                                       "Choose a different filename for the plate."))
            return
        self.selection = destination, copies, open_in_slicer
        self.accept()
