"""Compact decimal input used by dense Gitterburg controls."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDoubleSpinBox

from resources import image_asset_path


class CompactDecimalStepper(QDoubleSpinBox):
    """Provide a compact numeric stepper for Gitterburg input panels."""

    def __init__(self, minimum: float, maximum: float, value: float, step: float, decimals: int) -> None:
        super().__init__()
        self.setRange(minimum, maximum)
        self.setValue(value)
        self.setSingleStep(step)
        self.setDecimals(decimals)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setKeyboardTracking(False)
        self.setStyleSheet(compact_decimal_stepper_style())

    def wheelEvent(self, event) -> None:
        """Prevent scrolling forms from changing a numeric value."""
        event.ignore()


def compact_decimal_stepper_style() -> str:
    """Return the shared compact decimal-stepper stylesheet."""
    up_icon = image_asset_path("spin-up-blue.svg").as_posix()
    down_icon = image_asset_path("spin-down-blue.svg").as_posix()
    return (
        "QDoubleSpinBox { background: #E5E7EB; color: #111827; border: 1px solid #9CA3AF; "
        "border-radius: 5px; padding: 0px; font-size: 11px; }"
        "QDoubleSpinBox:hover { background: #ECEFF1; border-color: #6B7280; }"
        "QDoubleSpinBox:focus { border-color: #6B7280; }"
        "QDoubleSpinBox QLineEdit { background: transparent; border: none; padding: 0px; }"
        "QDoubleSpinBox::up-button, QDoubleSpinBox::down-button { width: 14px; border: none; }"
        "QDoubleSpinBox::up-button { subcontrol-origin: border; subcontrol-position: top right; }"
        "QDoubleSpinBox::down-button { subcontrol-origin: border; subcontrol-position: bottom right; }"
        f"QDoubleSpinBox::up-arrow {{ image: url({up_icon}); width: 8px; height: 8px; }}"
        f"QDoubleSpinBox::down-arrow {{ image: url({down_icon}); width: 8px; height: 8px; }}"
    )
