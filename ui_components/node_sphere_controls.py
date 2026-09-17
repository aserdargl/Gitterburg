"""Shared millimeter control for supported truss workspaces."""

from services.node_sphere_constants import (
    NODE_JUNCTION_DEFAULT_SHAPE, NODE_JUNCTION_SHAPE_KEY, NODE_JUNCTION_SHAPES,
    NODE_SPHERE_DEFAULT_DIAMETER, NODE_SPHERE_DIAMETER_KEY,
    NODE_SPHERE_MODES, NODE_SPHERE_TOOLTIP,
)


def add_node_sphere_control(builder, layout, mode: str) -> None:
    """Create a framed junction-shape selector beside its millimeter size."""
    if mode not in NODE_SPHERE_MODES:
        return
    key = f"{mode}_{NODE_SPHERE_DIAMETER_KEY}"
    builder.add_input(layout, key, "", NODE_SPHERE_DEFAULT_DIAMETER, "mm")
    _replace_label_with_shape_selector(builder, mode, key)
    builder.app.inputs[key].setToolTip(NODE_SPHERE_TOOLTIP)
    refresh_node_sphere_control(builder, mode)


def _replace_label_with_shape_selector(builder, mode: str, size_key: str) -> None:
    meta = builder.app.input_meta[size_key]
    label = meta["label"]
    selector = builder._make_combo(NODE_JUNCTION_SHAPES)
    selector.setCurrentText(NODE_JUNCTION_DEFAULT_SHAPE)
    selector.setMinimumWidth(builder._form_label_min_width_px())
    selector.setMaximumWidth(builder._form_label_min_width_px())
    meta["row"].layout().replaceWidget(label, selector)
    label.hide()
    label.deleteLater()
    meta["label"] = None
    _register_shape_selector(builder, mode, meta["row"], selector)
    selector.currentTextChanged.connect(lambda shape: _sync_size_state(builder, size_key, shape))


def _register_shape_selector(builder, mode: str, row, selector) -> None:
    key = f"{mode}_{NODE_JUNCTION_SHAPE_KEY}"
    builder.app.inputs[key] = selector
    builder.app.input_meta[key] = {
        "label": None, "unit": None, "base_text": "Junction Shape", "row": row,
    }


def _sync_size_state(builder, size_key: str, shape: str) -> None:
    enabled = shape != NODE_JUNCTION_SHAPES[0]
    builder.app.inputs[size_key].setEnabled(enabled)
    unit = builder.app.input_meta[size_key].get("unit")
    if unit is not None:
        unit.setEnabled(enabled)


def refresh_node_sphere_control(builder, mode: str) -> None:
    """Keep the diameter control restricted to the lattice family."""
    meta = builder.app.input_meta.get(f"{mode}_{NODE_SPHERE_DIAMETER_KEY}", {})
    if meta.get("row") is not None:
        meta["row"].setVisible(builder._family_for_mode(mode) == "lattice")


def collect_node_sphere_control(app, mode: str) -> dict:
    """Collect the standard input so project snapshots retain its value."""
    size_key = f"{mode}_{NODE_SPHERE_DIAMETER_KEY}"
    shape_key = f"{mode}_{NODE_JUNCTION_SHAPE_KEY}"
    if size_key not in app.inputs:
        return {}
    shape = app.inputs[shape_key].currentText()
    return {NODE_SPHERE_DIAMETER_KEY: app.get_val(size_key), NODE_JUNCTION_SHAPE_KEY: shape}
