"""Adapter that hosts a mode page inside the Multiple workspace."""

from __future__ import annotations

from types import MethodType
from ui_components.sequential_page_state import SequentialPageState, create_sequential_pages


class _MultipleEmbeddedModeApp:
    """Expose the narrow app surface required by embedded mode-page builders."""

    def __init__(self, main_app, mode: str) -> None:
        self._main_app = main_app
        self.current_mode = mode
        self.current_main_tab = getattr(main_app, "current_main_tab", "tpms")
        self.current_language = getattr(main_app, "current_language", "EN")
        self.inputs = {}
        self.sequential_pages: dict[str, SequentialPageState] = create_sequential_pages()
        self.input_meta = {}
        self.page_meta = {}
        self.live_preview_widgets = {}

    def __getattr__(self, name: str):
        owner_attr = getattr(type(self._main_app), name, None)
        if callable(owner_attr):
            return MethodType(owner_attr, self)
        return getattr(self._main_app, name)

    def get_val(self, key: str) -> float:
        """Read a numeric value from an embedded input widget."""
        widget = self.inputs[key]
        return float(widget.text()) if hasattr(widget, "text") else float(widget.value())

    def register_live_preview_widget(self, widget, mode: str) -> None:
        """Record a preview widget without scheduling main-window updates."""
        self.live_preview_widgets.setdefault(mode, []).append(widget)

    def schedule_live_preview(self, _mode: str) -> None:
        """Suppress preview scheduling while embedded controls are assembled."""
        return None

    def snapshot_inputs(self) -> dict:
        """Return serializable values from all embedded controls."""
        return {key: self._read_widget(widget) for key, widget in self.inputs.items()}

    def write_mode_values(self, _mode: str, values: dict) -> None:
        """Restore values into matching embedded controls."""
        self.write_inputs(values)

    def write_inputs(self, values: dict) -> None:
        """Restore values into matching embedded controls."""
        for key, value in values.items():
            widget = self.inputs.get(key)
            if widget is not None:
                self._write_widget(widget, value)

    def _read_widget(self, widget):
        if hasattr(widget, "toPlainText"):
            return widget.toPlainText()
        if hasattr(widget, "isChecked"):
            return widget.isChecked()
        if hasattr(widget, "currentText"):
            return widget.currentText()
        return widget.text() if hasattr(widget, "text") else None

    def _write_widget(self, widget, value) -> None:
        if widget is None or value is None:
            return
        if hasattr(widget, "setPlainText"):
            widget.setPlainText(str(value))
        elif hasattr(widget, "setChecked") and isinstance(value, bool):
            widget.setChecked(value)
        elif hasattr(widget, "setValue"):
            self._write_numeric_widget(widget, value)
        elif hasattr(widget, "setCurrentText"):
            self._write_combo_widget(widget, value)
        elif hasattr(widget, "setText"):
            widget.setText(str(value))

    def _write_numeric_widget(self, widget, value) -> None:
        try:
            widget.setValue(float(value))
        except (TypeError, ValueError):
            return

    def _write_combo_widget(self, widget, value) -> None:
        text = str(value)
        finder = getattr(widget, "findData", None)
        if callable(finder):
            index = finder(text)
            if index >= 0:
                widget.setCurrentIndex(index)
                return
        widget.setCurrentText(text)
