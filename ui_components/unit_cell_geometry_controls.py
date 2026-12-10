"""Shared lattice unit-cell geometry controls."""

from __future__ import annotations

from PySide6.QtCore import QSignalBlocker

from services.unit_cell_metric import (
    UNIT_CELL_B_OVER_A_KEY,
    UNIT_CELL_C_OVER_A_KEY,
    UNIT_CELL_CUBIC,
    UNIT_CELL_ORTHORHOMBIC,
    UNIT_CELL_SYSTEM_KEY,
    UNIT_CELL_SYSTEMS,
)
from ui_components.collapsible_group_box import create_collapsible_group_box


UNIT_CELL_GROUP_TITLE = "Unit Cell Geometry Parameters"
UNIT_CELL_SYSTEM_LABEL = "System"
UNIT_CELL_B_OVER_A_LABEL = "b / a"
UNIT_CELL_C_OVER_A_LABEL = "c / a"
UNIT_CELL_TOOLTIP = "Changes the periodic unit-cell metric without changing the lattice topology."


def create_unit_cell_geometry_group(page_builder, mode: str):
    """Create the standalone metric-control group for a lattice generation page."""
    from ui_components.gui_slices import drain_slices

    return drain_slices(create_unit_cell_geometry_group_steps(page_builder, mode))


def create_unit_cell_geometry_group_steps(page_builder, mode: str, parent=None):
    """Create the standalone metric-control group for a lattice generation page."""
    group = create_collapsible_group_box(UNIT_CELL_GROUP_TITLE, parent or getattr(page_builder, "_incremental_page_container", None))
    group.setToolTip(UNIT_CELL_TOOLTIP)
    group_layout = group.layout()
    yield
    yield from page_builder.add_input_steps(group_layout, _key(mode, UNIT_CELL_SYSTEM_KEY), UNIT_CELL_SYSTEM_LABEL, is_dropdown=True, combo_items=list(UNIT_CELL_SYSTEMS), wide=196)
    yield from page_builder.add_input_steps(group_layout, _key(mode, UNIT_CELL_B_OVER_A_KEY), UNIT_CELL_B_OVER_A_LABEL, 1.0, "")
    yield from page_builder.add_input_steps(group_layout, _key(mode, UNIT_CELL_C_OVER_A_KEY), UNIT_CELL_C_OVER_A_LABEL, 1.0, "")
    _connect_visibility(page_builder, mode)
    return group


def collect_unit_cell_metric(page, mode: str) -> dict[str, float | str]:
    """Collect the metric when the generation page exposes its controls."""
    keys = unit_cell_metric_input_keys(mode)
    if not all(key in page.inputs for key in keys):
        return {}
    return {
        UNIT_CELL_SYSTEM_KEY: page.inputs[_key(mode, UNIT_CELL_SYSTEM_KEY)].currentText(),
        UNIT_CELL_B_OVER_A_KEY: page.get_val(_key(mode, UNIT_CELL_B_OVER_A_KEY)),
        UNIT_CELL_C_OVER_A_KEY: page.get_val(_key(mode, UNIT_CELL_C_OVER_A_KEY)),
    }


def unit_cell_metric_input_keys(mode: str) -> tuple[str, str, str]:
    """Return the UI input keys owned by a lattice metric group."""
    return tuple(_key(mode, key) for key in (
        UNIT_CELL_SYSTEM_KEY,
        UNIT_CELL_B_OVER_A_KEY,
        UNIT_CELL_C_OVER_A_KEY,
    ))


def reset_unit_cell_geometry_controls(app, mode: str) -> None:
    """Restore the same defaults as a newly created lattice metric form."""
    keys = unit_cell_metric_input_keys(mode)
    if not all(key in app.inputs for key in keys):
        return
    system, b_over_a, c_over_a = (app.inputs[key] for key in keys)
    with QSignalBlocker(system), QSignalBlocker(b_over_a), QSignalBlocker(c_over_a):
        system.setCurrentText(UNIT_CELL_CUBIC)
        b_over_a.setText("1.0")
        c_over_a.setText("1.0")
    _set_metric_visibility(app, mode, UNIT_CELL_CUBIC)


def _connect_visibility(page, mode: str) -> None:
    app = page.app
    selector = app.inputs[_key(mode, UNIT_CELL_SYSTEM_KEY)]
    selector.currentTextChanged.connect(lambda system: _set_metric_visibility(app, mode, system))
    _set_metric_visibility(app, mode, selector.currentText())


def _set_metric_visibility(page, mode: str, system: str) -> None:
    page.input_meta[_key(mode, UNIT_CELL_B_OVER_A_KEY)]["row"].setVisible(system == UNIT_CELL_ORTHORHOMBIC)
    page.input_meta[_key(mode, UNIT_CELL_C_OVER_A_KEY)]["row"].setVisible(system != UNIT_CELL_CUBIC)


def _key(mode: str, name: str) -> str:
    return f"{mode}_{name}"
