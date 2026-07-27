"""Operation-chain dialog behavior for the Multiple workspace."""

from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from services.multiple_design_constants import (
    MULTIPLE_SAMPLE_VARIANT_NORMAL,
    MULTIPLE_SAMPLE_VARIANTS,
)


class MultipleChainDialogMixin:
    """Own creation and acceptance of the Multiple operation-chain dialog."""

    def _on_multiple_chain_clicked(self) -> None:
        previous_variant = self._selected_multiple_variant()
        previous_chain = self._selected_multiple_chain()
        previous_inputs = self._embedded_mode_inputs_by_variant()
        if self._exec_multiple_chain_dialog():
            self._accept_multiple_chain_dialog()
            return
        self._restore_multiple_embedded_inputs(previous_inputs)
        self.app.multiple_selected_variant = previous_variant
        self.app.multiple_operation_chain = previous_chain
        self._sync_multiple_variant_panels()

    def _accept_multiple_chain_dialog(self) -> None:
        chain = self._selected_multiple_chain()
        self.app.multiple_selected_variant = chain[-1] if chain else MULTIPLE_SAMPLE_VARIANT_NORMAL
        self._sync_multiple_variant_panels()
        self.store_selected_multiple_sample()
        self._schedule_multiple_state_save()

    def _exec_multiple_chain_dialog(self) -> bool:
        return self._create_multiple_chain_dialog().exec() == QDialog.DialogCode.Accepted

    def _create_multiple_chain_dialog(self) -> QDialog:
        dialog = QDialog(self.app)
        dialog.setWindowTitle("Chain")
        dialog.resize(420, 180)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)
        self._add_multiple_chain_rows(layout)
        layout.addWidget(self._multiple_dialog_buttons(dialog))
        return dialog

    def _add_multiple_chain_rows(self, layout) -> None:
        chain = self._selected_multiple_chain()
        self.app.multiple_chain_combos = []
        for index in range(2):
            layout.addLayout(self._multiple_chain_row(index, chain))
        self._sync_multiple_chain_from_dialog()

    def _multiple_chain_row(self, index: int, chain: list[str]) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        label = QLabel(str(index + 1))
        combo = self._multiple_chain_combo(index, chain)
        edit = QPushButton("Settings")
        edit.clicked.connect(lambda _checked=False, source=combo: self._edit_multiple_chain_step(source))
        row.addWidget(label)
        row.addWidget(combo)
        row.addWidget(edit)
        return row

    def _multiple_chain_combo(self, index: int, chain: list[str]) -> QComboBox:
        combo = QComboBox()
        combo.addItems((MULTIPLE_SAMPLE_VARIANT_NORMAL, *MULTIPLE_SAMPLE_VARIANTS))
        combo.setCurrentText(chain[index] if index < len(chain) else MULTIPLE_SAMPLE_VARIANT_NORMAL)
        combo.currentTextChanged.connect(lambda _text: self._sync_multiple_chain_from_dialog())
        self.app.multiple_chain_combos.append(combo)
        return combo

    def _edit_multiple_chain_step(self, combo: QComboBox) -> None:
        variant = combo.currentText()
        if variant in MULTIPLE_SAMPLE_VARIANTS:
            self._accept_multiple_variant_inline(variant)

    def _sync_multiple_chain_from_dialog(self) -> None:
        self.app.multiple_operation_chain = self._chain_from_dialog()

    def _chain_from_dialog(self) -> list[str]:
        return [
            combo.currentText()
            for combo in getattr(self.app, "multiple_chain_combos", [])
            if combo.currentText() in MULTIPLE_SAMPLE_VARIANTS
        ]

    def _multiple_dialog_buttons(self, dialog: QDialog) -> QDialogButtonBox:
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, dialog)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Apply")
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        return buttons

