from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QTimer, QUrl, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from constants import C_BG_PANEL, C_BORDER, C_BTN_BLUE, C_BTN_GREEN

EXPORT_NOTIFICATION_TIMEOUT_MS = 3000
EXPORT_NOTIFICATION_WIDTH = 312
EXPORT_NOTIFICATION_MARGIN = 18


def show_export_notification(parent: QWidget, exported_path: str) -> None:
    """Show a temporary export notification with file/folder actions."""
    previous = getattr(parent, "_export_notification", None)
    if previous is not None:
        previous.close()
    notification = ExportNotification(parent, Path(exported_path))
    parent._export_notification = notification
    notification.show_near_bottom_right()


class ExportNotification(QFrame):
    """Small temporary popup shown after a file export succeeds."""

    def __init__(self, parent: QWidget, exported_path: Path) -> None:
        super().__init__(parent)
        self.exported_path = exported_path
        self.setObjectName("ExportNotification")
        self.setWindowFlags(Qt.WindowType.Widget)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedWidth(EXPORT_NOTIFICATION_WIDTH)
        self._build()
        QTimer.singleShot(EXPORT_NOTIFICATION_TIMEOUT_MS, self.close)

    def show_near_bottom_right(self) -> None:
        """Position the popup inside the parent window and show it."""
        self.adjustSize()
        parent_rect = self.parentWidget().rect()
        x_pos = parent_rect.right() - self.width() - EXPORT_NOTIFICATION_MARGIN
        y_pos = parent_rect.bottom() - self.height() - EXPORT_NOTIFICATION_MARGIN
        self.move(max(EXPORT_NOTIFICATION_MARGIN, x_pos), max(EXPORT_NOTIFICATION_MARGIN, y_pos))
        self.show()
        self.raise_()

    def _build(self) -> None:
        self.setStyleSheet(_notification_style())
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)
        title = QLabel("Export complete")
        title.setObjectName("ExportNotificationTitle")
        filename = QLabel(self.exported_path.name)
        filename.setObjectName("ExportNotificationPath")
        filename.setWordWrap(True)
        actions = QHBoxLayout()
        actions.setSpacing(6)
        folder_button = QPushButton("Open Folder")
        folder_button.clicked.connect(self._open_folder)
        file_button = QPushButton("Open File")
        file_button.clicked.connect(self._open_file)
        actions.addWidget(folder_button)
        actions.addWidget(file_button)
        layout.addWidget(title)
        layout.addWidget(filename)
        layout.addLayout(actions)

    def _open_folder(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.exported_path.parent)))
        self.close()

    def _open_file(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.exported_path)))
        self.close()


def _notification_style() -> str:
    return f"""
        QFrame#ExportNotification {{
            background: {C_BG_PANEL};
            border: 1px solid {C_BORDER};
            border-radius: 8px;
        }}
        QFrame#ExportNotification QLabel {{
            background: transparent;
            color: #26311F;
        }}
        QLabel#ExportNotificationTitle {{
            font-weight: 700;
            font-size: 12px;
        }}
        QLabel#ExportNotificationPath {{
            font-size: 11px;
        }}
        QFrame#ExportNotification QPushButton {{
            min-height: 24px;
            padding: 3px 8px;
            border-radius: 5px;
            border: 1px solid {C_BORDER};
            background: {C_BTN_GREEN};
            color: white;
            font-size: 11px;
        }}
        QFrame#ExportNotification QPushButton:hover {{
            background: {C_BTN_BLUE};
        }}
    """

