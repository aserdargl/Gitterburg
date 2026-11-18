from __future__ import annotations

from PyQt6.QtCore import QLocale, Qt
from PyQt6.QtWidgets import QDoubleSpinBox

from resources import image_asset_path


class NumericStepper(QDoubleSpinBox):
    """Provide the shared compact numeric stepper used by application forms."""

    def __init__(self, minimum: float, maximum: float, decimals: int, step: float) -> None:
        super().__init__()
        self.setLocale(QLocale(QLocale.Language.C))
        self.setRange(minimum, maximum)
        self.setDecimals(decimals)
        self.setSingleStep(step)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setKeyboardTracking(False)
        self.setStyleSheet(numeric_stepper_style())

    def wheelEvent(self, event) -> None:
        """Ignore wheel input so scrolling a form cannot change the value."""
        event.ignore()


def numeric_stepper_style() -> str:
    """Return the shared compact numeric-stepper stylesheet."""
    up_icon = image_asset_path("spin-up-blue.svg").as_posix()
    down_icon = image_asset_path("spin-down-blue.svg").as_posix()
    return _numeric_stepper_base_style() + _numeric_stepper_button_style(up_icon, down_icon)


def _numeric_stepper_base_style() -> str:
    return (
        "QDoubleSpinBox { background: #FFFFFF; color: #18212F; border: 1px solid #B8C3D1; "
        "border-radius: 4px; padding: 0px; font-size: 10pt; }"
        "QDoubleSpinBox:focus { background: #FCFDFF; border-color: #7F8B9D; }"
        "QDoubleSpinBox:disabled { background: #ECF1F7; color: #8B98A9; border-color: #D5DFEA; }"
    )


def _numeric_stepper_button_style(up_icon: str, down_icon: str) -> str:
    return (
        "QDoubleSpinBox::up-button, QDoubleSpinBox::down-button { width: 12px; border: none; }"
        f"QDoubleSpinBox::up-arrow {{ image: url({up_icon}); width: 8px; height: 8px; }}"
        f"QDoubleSpinBox::down-arrow {{ image: url({down_icon}); width: 8px; height: 8px; }}"
        "QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover { background: rgba(37,99,235,0.10); }"
        "QDoubleSpinBox::up-button:pressed, QDoubleSpinBox::down-button:pressed { background: rgba(37,99,235,0.18); }"
    )
