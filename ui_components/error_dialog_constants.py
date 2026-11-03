"""Shared visual constants for detailed error dialogs."""

from constants import C_BG_PANEL, C_BG_SOFT, C_BORDER, C_ERROR_TEXT


ERROR_DIALOG_MINIMUM_WIDTH = 720
ERROR_DIALOG_MINIMUM_HEIGHT = 460
ERROR_DIALOG_MARGIN = 22
ERROR_DIALOG_SPACING = 12
ERROR_DIALOG_TITLE_FONT_PT = 16
ERROR_DIALOG_REASON_FONT_PT = 12
ERROR_DIALOG_DETAILS_FONT_PT = 11
ERROR_DIALOG_STYLE = f"""
QDialog#DetailedErrorDialog {{ background: {C_BG_PANEL}; }}
QLabel#ErrorDialogTitle {{ color: {C_ERROR_TEXT}; font-size: {ERROR_DIALOG_TITLE_FONT_PT}pt; font-weight: 700; }}
QLabel#ErrorDialogReason {{ color: {C_ERROR_TEXT}; font-size: {ERROR_DIALOG_REASON_FONT_PT}pt; }}
QLabel#ErrorDialogDetailsLabel {{ color: {C_ERROR_TEXT}; font-size: 10pt; font-weight: 600; }}
QTextEdit#ErrorDialogDetails {{ background: {C_BG_SOFT}; border: 1px solid {C_BORDER}; border-radius: 6px; color: {C_ERROR_TEXT}; font-size: {ERROR_DIALOG_DETAILS_FONT_PT}pt; padding: 8px; }}
QPushButton {{ min-width: 104px; min-height: 30px; font-size: 11pt; padding: 2px 12px; }}
"""
