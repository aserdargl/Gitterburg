"""Independent height controls for sections of the printing inspector."""

from PySide6.QtCore import QEvent, QSettings, Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QScrollArea, QTreeWidget, QVBoxLayout, QWidget

from constants import C_BORDER, C_BTN_BLUE
from services.app_data_paths import app_data_file
from ui_components.gui_slices import drain_slices


MIN_BODY_HEIGHT = 48
MAX_BODY_HEIGHT = 720
KEYBOARD_STEP = 16


def enable_printing_section_resize(mode, sections):
    drain_slices(enable_printing_section_resize_steps(mode, sections))


def enable_printing_section_resize_steps(mode, sections):
    path = app_data_file("printing_inspector.ini", create_parent=False)
    settings = QSettings(str(path), QSettings.Format.IniFormat)
    for name, group in sections.items():
        body = _SectionBody(settings, f"{mode}/{name}", group.accessibleName())
        group.wrap_content(body)
        body.scroll.setWidget(body.content)
        if name not in {"plate", "objects"}:
            body.content.layout().addStretch()
        yield


class PrintingSectionTree(QTreeWidget):
    """Keep the compact default height and use extra space in a resized card."""

    def set_preferred_height(self, height):
        self.setMinimumHeight(height)
        self.updateGeometry()

    def sizeHint(self):
        hint = super().sizeHint()
        hint.setHeight(self.minimumHeight())
        return hint


class _FormScrollArea(QScrollArea):
    def sizeHint(self):
        # Keep the natural form height until the user chooses a height.
        return self.widget().sizeHint() if self.widget() is not None else super().sizeHint()

    def eventFilter(self, watched, event):
        if watched is self.widget() and event.type() == QEvent.Type.LayoutRequest:
            self.updateGeometry()
        return super().eventFilter(watched, event)


class _SectionBody(QWidget):
    def __init__(self, settings, key, title):
        super().__init__()
        self.settings = settings
        self.key = key
        self.content = QWidget()
        self.scroll = _FormScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.grip = _SectionResizeGrip(self, title)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.scroll)
        layout.addWidget(self.grip)
        try:
            saved_height = int(settings.value(key, 0))
        except (TypeError, ValueError):
            saved_height = 0
        if saved_height > 0:
            self.resize_body(saved_height)

    def resize_body(self, height):
        self.scroll.setFixedHeight(max(MIN_BODY_HEIGHT, min(MAX_BODY_HEIGHT, height)))

    def save_height(self):
        self.settings.setValue(self.key, self.scroll.minimumHeight())


class _SectionResizeGrip(QFrame):
    def __init__(self, body, title):
        super().__init__(body)
        self.body = body
        self._drag_origin = None
        self.setObjectName("PrintingSectionResizeGrip")
        self.setFixedHeight(8)
        self.setCursor(Qt.CursorShape.SizeVerCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(f"Resize {title}")
        self.setToolTip("Drag to resize. Use Up or Down when focused.")
        marker = QFrame(self)
        marker.setObjectName("PrintingSectionResizeMarker")
        marker.setFixedSize(24, 2)
        marker.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(marker, alignment=Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet(f"""
            #PrintingSectionResizeMarker {{ background: {C_BORDER}; border-radius: 1px; }}
            #PrintingSectionResizeGrip:hover #PrintingSectionResizeMarker,
            #PrintingSectionResizeGrip:focus #PrintingSectionResizeMarker {{
                background: {C_BTN_BLUE};
            }}
        """)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            self._drag_origin = (event.globalPosition().toPoint().y(), self.body.scroll.height())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_origin is None:
            super().mouseMoveEvent(event)
            return
        anchor, height = self._drag_origin
        delta = event.globalPosition().toPoint().y() - anchor
        if delta or self.body.scroll.height() != height:
            self.body.resize_body(height + delta)
        event.accept()

    def mouseReleaseEvent(self, event):
        if self._drag_origin is not None and event.button() == Qt.MouseButton.LeftButton:
            if self.body.scroll.minimumHeight() == self.body.scroll.maximumHeight() and (
                self.body.scroll.minimumHeight() != self._drag_origin[1]
            ):
                self.body.save_height()
            self._drag_origin = None
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            delta = KEYBOARD_STEP if event.key() == Qt.Key.Key_Down else -KEYBOARD_STEP
            self.body.resize_body(self.body.scroll.height() + delta)
            self.body.save_height()
            event.accept()
            return
        super().keyPressEvent(event)
