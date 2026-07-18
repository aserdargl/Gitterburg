"""DataWert-style compact decimal stepper for dense numeric controls."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDoubleSpinBox

from resources import image_asset_path


class DataWertDecimalStepper(QDoubleSpinBox):
    """Provide a compact DataWert-inspired decimal stepper."""

    def __init__(self, minimum: float, maximum: float, value: float, step: float, decimals: int) -> None:
        super().__init__()
        self.setRange(minimum, maximum)
        self.setValue(value)
        self.setSingleStep(step)
        self.setDecimals(decimals)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setKeyboardTracking(False)
        self.setStyleSheet(datawert_decimal_stepper_style())

    def wheelEvent(self, event) -> None:
        """Prevent form scrolling from changing the numeric value."""
        event.ignore()


def datawert_decimal_stepper_style() -> str:
    """Return the shared compact DataWert stepper stylesheet."""
    return _base_style() + _arrow_style()


def _base_style() -> str:
    return (
        "QDoubleSpinBox { background: #E5E7EB; color: #111827; border: 1px solid #9CA3AF; "
        "border-radius: 5px; padding: 0px 14px 0px 0px; font-size: 11px; }"
        "QDoubleSpinBox:hover { background: #ECEFF1; border-color: #6B7280; }"
        "QDoubleSpinBox:focus { border-color: #6B7280; }"
        "QDoubleSpinBox QLineEdit { background: transparent; border: none; padding: 0px; }"
    )


def _arrow_style() -> str:
    up_icon = image_asset_path("spin-up-blue.svg").as_posix()
    down_icon = image_asset_path("spin-down-blue.svg").as_posix()
    return (
        "QDoubleSpinBox::up-button, QDoubleSpinBox::down-button { width: 14px; border: none; }"
        "QDoubleSpinBox::up-button { subcontrol-origin: border; subcontrol-position: top right; }"
        "QDoubleSpinBox::down-button { subcontrol-origin: border; subcontrol-position: bottom right; }"
        f"QDoubleSpinBox::up-arrow {{ image: url({up_icon}); width: 8px; height: 8px; }}"
        f"QDoubleSpinBox::down-arrow {{ image: url({down_icon}); width: 8px; height: 8px; }}"
    )
