"""Organize standard mode inputs into the shared compact inspector hierarchy."""

from PySide6.QtWidgets import QFrame

from constants import C_BORDER
from services.node_sphere_constants import NODE_SPHERE_DIAMETER_KEY, NODE_SPHERE_MODES

from .collapsible_group_box import create_collapsible_group_box
from .inspector_section_constants import (
    CELL_INPUT_KEYS,
    INSPECTOR_SECTION_LABELS,
    MODES_WITHOUT_ADVANCED_SECTION,
)
from .sequential_feature_controls import (
    apply_sequential_feature_language,
    build_sequential_feature_controls,
)


def prepare_advanced_section(mode, layout):
    """Give optional controls their final parent before their children exist."""
    if (mode in MODES_WITHOUT_ADVANCED_SECTION
            or mode not in CELL_INPUT_KEYS and mode not in NODE_SPHERE_MODES):
        return None
    return create_collapsible_group_box("Advanced", layout.parentWidget())


def organize_inspector_sections(builder, mode, layout, selector, sample, twist):
    """Group everyday cell inputs and move optional geometry into Advanced."""
    from ui_components.gui_slices import drain_slices

    drain_slices(organize_inspector_sections_steps(builder, mode, layout, selector, sample, twist))


def organize_inspector_sections_steps(builder, mode, layout, selector, sample, twist):
    """Move one row or group per GUI slice without changing final ordering."""
    keys = _cell_input_keys(builder, mode)
    if not keys:
        return
    rows = [builder.app.input_meta[key]["row"] for key in keys
            if builder.app.input_meta.get(key, {}).get("row") is not None]
    yield from prepend_cell_rows_steps(sample, rows)
    if mode not in MODES_WITHOUT_ADVANCED_SECTION:
        yield from _add_advanced_section_steps(builder, mode, layout, sample, twist)


def prepend_cell_rows(sample, rows):
    """Place cell controls above sample controls with one shared divider."""
    from ui_components.gui_slices import drain_slices

    drain_slices(prepend_cell_rows_steps(sample, rows))


def prepend_cell_rows_steps(sample, rows):
    if not rows:
        return
    separator = QFrame(sample)
    separator.setObjectName("CellSampleSeparator")
    separator.setFrameShape(QFrame.Shape.HLine)
    separator.setFixedHeight(1)
    separator.setStyleSheet(f"background-color: {C_BORDER}; border: none;")
    for index, row in enumerate(rows):
        sample.layout().insertWidget(index, row)
        yield
    sample.layout().insertWidget(len(rows), separator)
    yield


def _cell_input_keys(builder, mode):
    """Return available rows that belong to the shared Cell section."""
    keys = list(CELL_INPUT_KEYS.get(mode, ()))
    sphere_key = f"{mode}_{NODE_SPHERE_DIAMETER_KEY}"
    if sphere_key in builder.app.input_meta:
        keys.append(sphere_key)
    return tuple(keys)


def _add_advanced_section_steps(builder, mode, layout, sample, twist):
    advanced = builder.app.page_meta[mode].get("advanced_group")
    if advanced is None:
        advanced = prepare_advanced_section(mode, layout)
    geometry = builder.app.page_meta[mode]["unit_cell_geometry"]
    sequential = build_sequential_feature_controls(builder.app, mode)
    if sequential is not None:
        advanced.layout().insertWidget(0, sequential)
        yield
    if geometry.get("group") is not None and geometry["group"].parentWidget() is not advanced:
        advanced.layout().addWidget(geometry["group"])
        yield
    if twist.parentWidget() is not advanced:
        advanced.layout().addWidget(twist)
        yield
    layout.insertWidget(layout.indexOf(sample) + 1, advanced)
    yield
    geometry.update(layout=advanced.layout(), before=twist)
    builder.app.page_meta[mode]["advanced_group"] = advanced
    builder.app.page_meta[mode]["sequential_feature_mode"] = mode
    advanced.setChecked(False)



def apply_inspector_section_language(owner, meta):
    """Translate the shared sections without recreating their controls or state."""
    labels = INSPECTOR_SECTION_LABELS.get(owner.current_language, INSPECTOR_SECTION_LABELS["EN"])
    for key, title in labels.items():
        group = meta.get(key)
        if group is not None:
            group.setTitle(title)
    apply_sequential_feature_language(owner, meta.get("sequential_feature_mode"))
