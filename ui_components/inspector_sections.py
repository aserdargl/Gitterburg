"""Organize standard mode inputs into the shared compact inspector hierarchy."""

from PySide6.QtWidgets import QFrame

from constants import C_BORDER
from services.node_sphere_constants import NODE_SPHERE_DIAMETER_KEY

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


def organize_inspector_sections(builder, mode, layout, selector, sample, twist):
    """Group everyday cell inputs and move optional geometry into Advanced."""
    keys = _cell_input_keys(builder, mode)
    if not keys:
        return
    rows = []
    for key in keys:
        row = builder.app.input_meta.get(key, {}).get("row")
        if row is not None:
            rows.append(row)
    prepend_cell_rows(sample, rows)
    if mode in MODES_WITHOUT_ADVANCED_SECTION:
        return
    _add_advanced_section(builder, mode, layout, sample, twist)


def prepend_cell_rows(sample, rows):
    """Place cell controls above sample controls with one shared divider."""
    if not rows:
        return
    separator = QFrame(sample)
    separator.setObjectName("CellSampleSeparator")
    separator.setFrameShape(QFrame.Shape.HLine)
    separator.setFixedHeight(1)
    separator.setStyleSheet(f"background-color: {C_BORDER}; border: none;")
    for index, row in enumerate(rows):
        sample.layout().insertWidget(index, row)
    sample.layout().insertWidget(len(rows), separator)


def _cell_input_keys(builder, mode):
    """Return available rows that belong to the shared Cell section."""
    keys = list(CELL_INPUT_KEYS.get(mode, ()))
    sphere_key = f"{mode}_{NODE_SPHERE_DIAMETER_KEY}"
    if sphere_key in builder.app.input_meta:
        keys.append(sphere_key)
    return tuple(keys)


def _add_advanced_section(builder, mode, layout, sample, twist):
    advanced = create_collapsible_group_box("Advanced")
    geometry = builder.app.page_meta[mode]["unit_cell_geometry"]
    sequential = build_sequential_feature_controls(builder.app, mode)
    if sequential is not None:
        advanced.layout().addWidget(sequential)
    if geometry.get("group") is not None:
        advanced.layout().addWidget(geometry["group"])
    advanced.layout().addWidget(twist)
    layout.insertWidget(layout.indexOf(sample) + 1, advanced)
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
