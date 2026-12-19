"""Grouped settings for the main inspector."""

from PySide6.QtWidgets import QFrame, QLabel, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from localization import UI_LABELS

from .collapsible_group_box import CollapsibleGroupBox, StaticSectionGroupBox
from .gui_slices import drain_slices
from .inspector_control_heights import InspectorControlHeights
from .inspector_profiles import inspector_profile
from .section_header_constants import COMPACT_CARD_INSET, COMPACT_HEADER_HEIGHT
from .workbench_styles import inspector_section_stylesheet

STRUCTURE_CONTROL = "latticeStructureControl"
CELL_CONTROL = "latticeCellControl"
SAMPLE_CONTROL = "latticeSampleControl"
PREVIOUS_SECTION_TITLES = "previousInspectorSectionTitles"
STRUCTURE, SAMPLE = 0, 1
SECTION_SPACING = 4
FORM_SPACING = 3


class CompactInspector:
    """Move existing settings into labeled panels."""

    def __init__(self, page: QScrollArea, meta: dict, language: str, mode: str, *, incremental: bool = False) -> None:
        self._page_root = page.widget()
        self.profile = inspector_profile(mode)
        self.meta = meta
        self.layout = page.widget().layout()
        self.sections = {**meta.get("section_titles", {}), **meta.get("inspector_sections", {})}
        self.sample = self.sections.get("sample")
        self.host = QWidget()
        self.host.setStyleSheet(inspector_section_stylesheet())
        host_layout = QVBoxLayout(self.host)
        host_layout.setContentsMargins(0, 0, 0, 0)
        host_layout.setSpacing(SECTION_SPACING)
        self.headings = []
        self._section_captions = {}
        self.panels = [self._add_panel(host_layout) for _ in self.profile]
        self.set_language(language)
        if not incremental:
            drain_slices(self.build_steps())

    def build_steps(self):
        """Prepare and group controls before exposing the page to the user."""
        yield from self.group_steps()
        yield from self.size_control_steps()

    def group_steps(self):
        yield from self._populate_steps()
        for panel, heading, (key, _) in zip(self.panels, self.headings, self.profile):
            self._present_panel(panel, heading, key)
            yield
            for widget in _layout_widgets(panel):
                if isinstance(widget, (CollapsibleGroupBox, StaticSectionGroupBox)):
                    widget.use_compact_header()
                    yield

    def size_control_steps(self):
        self.control_heights = InspectorControlHeights(self._page_root, self.host, defer_sync=True)
        yield
        yield from self.control_heights.sync_steps()

    def _add_panel(self, host_layout):
        frame = QFrame()
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SECTION_SPACING)
        heading = QLabel(parent=frame)
        heading.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.headings.append(heading)
        host_layout.addWidget(frame)
        return layout

    def _present_panel(self, panel, heading, key):
        widgets = _layout_widgets(panel)
        frame = panel.parentWidget()
        frame.setVisible(bool(widgets))
        if not widgets:
            return
        groups = [widget for widget in widgets if isinstance(widget, (CollapsibleGroupBox, StaticSectionGroupBox))]
        has_form_rows = any(widget not in groups and not widget.property(SAMPLE_CONTROL) for widget in widgets)
        if groups and not has_form_rows:
            # Existing section boxes already supply the frame and caption.
            if len(groups) == 1:
                if key in {"structure", "boundary"}:
                    group = groups[0]
                    if group.property(PREVIOUS_SECTION_TITLES) is None:
                        group.setProperty(PREVIOUS_SECTION_TITLES, [group.accessibleName()])
                    self._section_captions[key] = group
                    group.setTitle(heading.text())
                heading.hide()
            else:
                heading.setObjectName("InspectorSectionDivider")
                panel.insertWidget(0, heading)
            return
        frame.setObjectName("GroupedSettingsPanel")
        inset = COMPACT_CARD_INSET
        panel.setContentsMargins(inset, inset, inset, inset)
        panel.setSpacing(FORM_SPACING)
        heading.setObjectName("InspectorSectionCaption")
        heading.setFixedHeight(COMPACT_HEADER_HEIGHT)
        panel.insertWidget(0, heading)

    def set_language(self, language: str) -> None:
        labels = UI_LABELS[language]
        for heading, (key, _) in zip(self.headings, self.profile):
            if key is None:
                continue
            heading.setText(labels[f"inspector_{key}"])
            heading.setToolTip(heading.text())
            if key in self._section_captions:
                self._section_captions[key].setTitle(heading.text())

    def _populate_steps(self):
        widgets = _layout_widgets(self.layout)
        first_section = next((widget for widget in widgets if self._is_section(widget)), None)
        if first_section is None:
            return
        margins = self.layout.contentsMargins()
        self.layout.setContentsMargins(4, margins.top(), 4, margins.bottom())
        self.layout.setSpacing(SECTION_SPACING)
        self.layout.insertWidget(self.layout.indexOf(first_section), self.host)
        yield
        footer = self.meta.get("inspector_footer")
        for widget in widgets[widgets.index(first_section):]:
            if widget is footer:
                continue
            self._move(widget, self.layout, self._panel_index(widget))
            yield
        self._move_cell_controls()
        yield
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
        for index, widget in enumerate(cells, start):
            self._move(widget, source, STRUCTURE, index)
        self.sample.setChecked(expanded)

    def _move(self, widget, source, panel_index: int, index: int = -1) -> None:
        visible = not widget.isHidden()
        source.removeWidget(widget)
        self.panels[panel_index].insertWidget(index, widget)
        widget.setVisible(visible)


def _layout_widgets(layout) -> list[QWidget]:
    return [widget for index in range(layout.count()) if (widget := layout.itemAt(index).widget()) is not None]
