"""Shared popup styling for application dropdowns."""

from constants import DROPDOWN_BACKGROUND


def standard_dropdown_popup_style() -> str:
    """Return the shared light popup style for every combo-box family."""
    return (
        f"QComboBox QAbstractItemView {{ background: {DROPDOWN_BACKGROUND}; color: #18212F; "
        "border: 1px solid #D5DFEA; border-radius: 4px; selection-background-color: #DEE4D6; "
        "selection-color: #0F172A; outline: 0px; padding: 4px; }"
        f"QComboBox QAbstractItemView::viewport {{ background: {DROPDOWN_BACKGROUND}; }}"
        f"QComboBox QAbstractItemView::item {{ background: {DROPDOWN_BACKGROUND}; "
        "min-height: 24px; padding: 4px 10px; "
        "border-radius: 8px; font-size: 10pt; }"
        "QComboBox QAbstractItemView::item:selected { background: #DEE4D6; color: #0F172A; }"
        "QComboBox QAbstractItemView::item:hover { background: #EEF4FF; }"
    )
