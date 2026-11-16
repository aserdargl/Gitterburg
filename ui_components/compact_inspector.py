"""Grouped settings for the main inspector."""

from PySide6.QtWidgets import QFrame, QLabel, QScrollArea, QVBoxLayout, QWidget

from constants import C_BG_PANEL, C_BORDER, C_TEXT_BLUE
from localization import UI_LABELS

from .collapsible_group_box import CollapsibleGroupBox
from .inspector_control_heights import InspectorControlHeights
from .inspector_profiles import inspector_profile

STRUCTURE_CONTROL = "latticeStructureControl"
CELL_CONTROL = "latticeCellControl"
SAMPLE_CONTROL = "latticeSampleControl"
STRUCTURE, SAMPLE = 0, 1


class CompactInspector:
    """Move existing settings into labeled panels."""

    def __init__(self, page: QScrollArea, meta: dict, language: str, mode: str) -> None:
        self.profile = inspector_profile(mode)
        self.meta = meta
        self.layout = page.widget().layout()
        self.sections = {**meta.get("section_titles", {}), **meta.get("inspector_sections", {})}
        self.sample = self.sections.get("sample")
        self.host = QWidget()
        host_layout = QVBoxLayout(self.host)
        host_layout.setContentsMargins(0, 0, 0, 0)
        host_layout.setSpacing(6)
        self.headings = []
        self.panels = [self._add_panel(host_layout) for _ in self.profile]
        self.cell_heading = QLabel()
        self.cell_heading.setStyleSheet(f"color: {C_TEXT_BLUE}; font-weight: 600;")
        self.set_language(language)
        self._populate()
        for panel, heading in zip(self.panels, self.headings):
            frame = panel.parentWidget()
            frame.setVisible(panel.count() > 0)
            if not frame.isHidden():
                panel.insertWidget(0, heading)
        self.control_heights = InspectorControlHeights(page.widget(), self.host)

    def _add_panel(self, host_layout):
        frame = QFrame()
        frame.setObjectName("GroupedSettingsPanel")
        frame.setStyleSheet(
            f"QFrame#GroupedSettingsPanel {{ background: {C_BG_PANEL}; "
            f"border: 1px solid {C_BORDER}; border-radius: 5px; }}"
        )
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(6, 10, 6, 10)
        layout.setSpacing(6)
        heading = QLabel(parent=frame)
        heading.setStyleSheet(f"color: {C_TEXT_BLUE}; font-size: 13px; font-weight: 700;")
        self.headings.append(heading)
        host_layout.addWidget(frame)
        return layout

    def set_language(self, language: str) -> None:
        labels = UI_LABELS[language]
        for heading, (key, _) in zip(self.headings, self.profile):
            heading.setText(labels[f"inspector_{key}"])
        self.cell_heading.setText(labels["inspector_cell"])

    def _populate(self) -> None:
        widgets = _layout_widgets(self.layout)
        first_section = next((widget for widget in widgets if self._is_section(widget)), None)
        if first_section is None:
            return
        margins = self.layout.contentsMargins()
        self.layout.setContentsMargins(4, margins.top(), 4, margins.bottom())
        self.layout.insertWidget(self.layout.indexOf(first_section), self.host)
        for widget in widgets[widgets.index(first_section):]:
            self._move(widget, self.layout, self._panel_index(widget))
        self._move_cell_controls()
        subtitle = self.meta.get("inspector_subtitle", self.meta.get("subtitle"))
        if subtitle is not None:
            subtitle.hide()
        geometry = self.meta.get("unit_cell_geometry")
        if geometry is not None and geometry["layout"] is self.layout:
            geometry.update(layout=self.panels[-1], before=self.sections.get("twist"))

    def _is_section(self, widget) -> bool:
        return (isinstance(widget, CollapsibleGroupBox) or widget.property(STRUCTURE_CONTROL) is True
                or widget in self.sections.values())

    def _panel_index(self, widget) -> int:
        if widget.property(STRUCTURE_CONTROL) is True:
            return STRUCTURE
        if widget.property(SAMPLE_CONTROL) is True:
            return SAMPLE
        for index, (_, keys) in enumerate(self.profile):
            if any(widget is self.sections.get(key) for key in keys):
                return index
        return len(self.profile) - 1

    def _move_cell_controls(self) -> None:
        if not isinstance(self.sample, CollapsibleGroupBox):
            return
        source = self.sample.layout()
        widgets = _layout_widgets(source)
        cells = [widget for widget in widgets if widget.property(CELL_CONTROL) is True]
        if not cells:
            return
        expanded = self.sample.isChecked()
        self.sample.setChecked(True)
        structure = self.panels[STRUCTURE]
        selector = next((widget for widget in _layout_widgets(structure)
                         if widget.property(STRUCTURE_CONTROL) is True), None)
        start = structure.indexOf(selector) + 1 if selector is not None else 0
        structure.insertWidget(start, self.cell_heading)
        for index, widget in enumerate(cells, start + 1):
            self._move(widget, source, STRUCTURE, index)
        self.sample.setChecked(expanded)

    def _move(self, widget, source, panel_index: int, index: int = -1) -> None:
        visible = not widget.isHidden()
        source.removeWidget(widget)
        self.panels[panel_index].insertWidget(index, widget)
        widget.setVisible(visible)


def _layout_widgets(layout) -> list[QWidget]:
    return [widget for index in range(layout.count()) if (widget := layout.itemAt(index).widget()) is not None]
