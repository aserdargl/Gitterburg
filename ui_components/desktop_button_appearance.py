"""Raise Qt command faces while letting each screen own its palette and geometry."""

from functools import lru_cache
import re
from weakref import ref

from PySide6.QtCore import QEvent, QObject, QTimer, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QAbstractSpinBox, QPushButton, QTabBar, QToolButton, QWidget
from shiboken6 import isValid

from constants import C_BTN_GREEN
from .button_styles import CompactCommandShadow


_BUTTONS = (QPushButton, QToolButton)
_RAISED = '[gitterburgRaisedButton="true"]'
_RULE = re.compile(r"([^{}]+)\{([^{}]*)\}")
_FACE = re.compile(r"(?<![\w-])background(?:-color)?\s*:\s*([^;]+)", re.IGNORECASE)
_SELECTOR = re.compile(
    r"(?:^|[\s>+~])(Q(?:Push|Tool|Abstract)Button|QWidget|#[\w-]+)"
    r"(?:[.#][\w-]+|\[[^\]]+\]|:!?[\w-]+)*$"
)
_FLAT_STATES = re.compile(r":(?:pressed|disabled|!enabled)(?![\w-])")
_BEGIN = "\n/* Gitterburg raised button faces */\n"
_END = "\n/* End Gitterburg raised button faces */\n"
_GENERATED = re.compile(re.escape(_BEGIN) + r".*?" + re.escape(_END), re.DOTALL)


def button_face_gradient(top: str, bottom: str) -> str:
    return f"qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {top}, stop:1 {bottom})"


BLUE_BUTTON_EDGE = "#1E4D8D"
BLUE_BUTTON_FACE = button_face_gradient("#2D67B5", BLUE_BUTTON_EDGE)
GREEN_BUTTON_EDGE = QColor(C_BTN_GREEN).darker(118).name()
GREEN_BUTTON_FACE = button_face_gradient(QColor(C_BTN_GREEN).lighter(109).name(), GREEN_BUTTON_EDGE)


def _raised_background(value: str) -> str:
    color = QColor(value)
    if not color.isValid() or color.alpha() != 255:
        return value
    if color.name() in {"#ffffff", "#f1f5f9", "#f3f4f6"}:
        return button_face_gradient("#FFFFFF", "#E4EDF6")
    if color.name() == "#285ea6":
        return BLUE_BUTTON_FACE
    if color.name() == C_BTN_GREEN.lower():
        return GREEN_BUTTON_FACE
    strong = color.saturation() >= 100
    return button_face_gradient(color.lighter(115 if strong else 105).name(),
                                color.darker(130 if strong else 107).name())


@lru_cache(maxsize=512)
def _with_raised_faces(style: str, button: bool = False) -> str:
    """Layer face colors over the original QSS only in raised, unpressed states."""
    original = _GENERATED.sub("", style)
    if button and "{" not in original and _FACE.search(original):
        original = f"QPushButton, QToolButton {{ {original} }}"
    faces = []
    for rule in _RULE.finditer(original):
        selectors, body = rule.groups()
        backgrounds = _FACE.findall(body)
        if not backgrounds:
            continue
        raised_selectors = []
        for selector in selectors.split(","):
            selector = selector.strip()
            match = _SELECTOR.search(selector)
            if match and "::" not in selector and not _FLAT_STATES.search(selector):
                end = match.end(1)
                raised_selectors.append(selector[:end] + _RAISED + selector[end:] + ":enabled:!pressed")
        if raised_selectors:
            value = _raised_background(backgrounds[-1].strip())
            faces.append(f"{', '.join(raised_selectors)} {{ background: {value}; }}")
    return original + _BEGIN + "\n".join(faces) + _END if faces else original


def _is_raised_button(button) -> bool:
    if button.property("_custom_ui_3d_enabled") is False:
        return False
    if isinstance(button, QToolButton) and button.autoRaise():
        return False
    parent = button.parentWidget()
    while parent is not None:
        if isinstance(parent, (QAbstractSpinBox, QTabBar)) or parent.metaObject().className() in {
            "CompactButtonStepper", "CompactDoubleButtonStepper", "CompactDecimalStepper",
        }:
            return False
        parent = parent.parentWidget()
    return True


def configure_button_shadow(button) -> None:
    """Reuse the compact command shadow without replacing component effects."""
    if button.graphicsEffect() is None and _is_raised_button(button):
        CompactCommandShadow(button)


class _DesktopButtonAppearance(QObject):
    def __init__(self, app):
        super().__init__(app)
        self._pending = {}
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._apply_pending)

    def eventFilter(self, widget, event):
        kind = event.type()
        if kind == QEvent.Type.Polish and isinstance(widget, _BUTTONS) and _is_raised_button(widget):
            widget.setProperty("gitterburgRaisedButton", True)
            configure_button_shadow(widget)
        if kind in (QEvent.Type.Polish, QEvent.Type.StyleChange) and isinstance(widget, QWidget):
            self.queue_stylesheet(widget)
        return False

    def queue_stylesheet(self, widget) -> None:
        if isinstance(widget, _BUTTONS) and (
            widget.property("bottomCommandButton") or widget.property("_custom_ui_3d_enabled") is False
        ):
            return
        style = widget.styleSheet()
        if "background" in style and not style.endswith(_END):
            self._pending[id(widget)] = ref(widget)
            if not self._timer.isActive():
                self._timer.start(0)

    def _apply_pending(self) -> None:
        pending, self._pending = self._pending, {}
        for widget_ref in pending.values():
            widget = widget_ref()
            if widget is None or not isValid(widget):
                continue
            style = widget.styleSheet()
            updated = _with_raised_faces(style, isinstance(widget, _BUTTONS))
            if style != updated:
                widget.setStyleSheet(updated)


def install_desktop_button_appearance(app) -> None:
    """Cover existing command styles and Qt's unstyled dialog buttons."""
    if hasattr(app, "_desktop_button_appearance"):
        return
    guard = _DesktopButtonAppearance(app)
    app._desktop_button_appearance = guard
    app.installEventFilter(guard)
    neutral = button_face_gradient("#FFFFFF", "#E4EDF6")
    app.setStyleSheet(app.styleSheet() + f"""
        QPushButton{_RAISED}, QToolButton{_RAISED} {{
            background: {neutral}; color: #0F172A; border: 1px solid #A6B8CA; border-radius: 4px;
        }}
        QPushButton{_RAISED}:checked, QToolButton{_RAISED}:checked {{
            background: {BLUE_BUTTON_FACE}; color: white; border-color: {BLUE_BUTTON_EDGE};
        }}
        QPushButton{_RAISED}:hover, QToolButton{_RAISED}:hover {{ border-color: #3978BE; }}
        QPushButton{_RAISED}:focus, QToolButton{_RAISED}:focus {{ border-color: #285EA6; }}
        QPushButton{_RAISED}:pressed, QToolButton{_RAISED}:pressed {{ background: #D7E6F6; color: #0F172A; }}
        QPushButton{_RAISED}:disabled, QToolButton{_RAISED}:disabled {{
            background: #E9EDF2; color: #526174; border-color: #CBD5E1;
        }}
    """)
    for widget in app.allWidgets():
        if widget.testAttribute(Qt.WidgetAttribute.WA_WState_Polished):
            guard.eventFilter(widget, QEvent(QEvent.Type.Polish))
