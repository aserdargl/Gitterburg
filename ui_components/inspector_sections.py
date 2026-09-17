"""Organize standard mode inputs into the shared compact inspector hierarchy."""

from services.node_sphere_constants import NODE_SPHERE_DIAMETER_KEY

from .collapsible_group_box import create_collapsible_group_box
from .inspector_section_constants import CELL_INPUT_KEYS, INSPECTOR_SECTION_LABELS


def organize_inspector_sections(builder, mode, layout, selector, sample, twist):
    """Group everyday cell inputs and move optional geometry into Advanced."""
    keys = _cell_input_keys(builder, mode)
    if not keys:
        return
    cell = create_collapsible_group_box("Cell")
    for key in keys:
        row = builder.app.input_meta.get(key, {}).get("row")
        if row is not None:
            cell.layout().addWidget(row)
    layout.insertWidget(layout.indexOf(selector) + 1, cell)
    builder.app.page_meta[mode]["cell_group"] = cell
    _add_advanced_section(builder, mode, layout, sample, twist)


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
    if geometry.get("group") is not None:
        advanced.layout().addWidget(geometry["group"])
    advanced.layout().addWidget(twist)
    layout.insertWidget(layout.indexOf(sample) + 1, advanced)
    geometry.update(layout=advanced.layout(), before=twist)
    builder.app.page_meta[mode]["advanced_group"] = advanced
    advanced.setChecked(False)



def apply_inspector_section_language(owner, meta):
    """Translate the shared sections without recreating their controls or state."""
    labels = INSPECTOR_SECTION_LABELS.get(owner.current_language, INSPECTOR_SECTION_LABELS["EN"])
    for key, title in labels.items():
        group = meta.get(key)
        if group is not None:
            group.setTitle(title)
