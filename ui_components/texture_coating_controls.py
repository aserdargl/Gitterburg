"""Compact controls and snapshots for solid surface coating."""

from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QPushButton

from ui_components.form_controls import KEEP_FORM_WIDTH

from services.file_dialog_history import get_open_file_name
from services.texture.coating_constants import BASIC_COATING_SHAPES, COATING_SHAPES
from ui_components.command_button import configure_command_button
from ui_components.command_bar_constants import STANDARD_COMMAND_BUTTON_HEIGHT


COATING_DEFAULTS = {"size_mm": 2.0, "length_mm": 2.0, "height_mm": 2.0, "protrusion_mm": 1.7, "gap_mm": 1.0, "embed_mm": 0.3, "rotation_degrees": 0.0}
COATING_LABELS = {"size_mm": "Width / Diameter", "length_mm": "Length", "protrusion_mm": "Above Surface", "gap_mm": "Gap", "embed_mm": "Embed Depth", "rotation_degrees": "Rotation"}
COATING_SHAPE_SELECTOR_WIDTH = 160


def build_coating_group(builder, mode="Texture Studio"):
    """Register coating inputs in the standard project persistence map."""
    from ui_components.collapsible_group_box import StaticSectionGroupBox
    group_factory = StaticSectionGroupBox if mode == "Pattern" else builder._make_group
    group = group_factory("3D Surface Coating")
    owner = builder.app
    from services.texture.architectural_patterns import ARCHITECTURAL_LABELS
    shape = builder._make_combo([*BASIC_COATING_SHAPES, *ARCHITECTURAL_LABELS.values(), "STL"] if mode == "Pattern" else list(COATING_SHAPES))
    shape.setFixedWidth(COATING_SHAPE_SELECTOR_WIDTH)
    path = QLineEdit()
    path.setProperty(KEEP_FORM_WIDTH, True)
    path.setReadOnly(True)
    path.setPlaceholderText("Coating STL (+Z points outward)")
    load = QPushButton("+")
    configure_command_button(load, STANDARD_COMMAND_BUTTON_HEIGHT)
    load.setToolTip("Import coating STL")
    load.setAccessibleName("Import coating STL")
    load.clicked.connect(lambda: _load_stl(owner, path, shape))
    builder._add_advanced_brick_row(group.layout(), "Shape", shape)
    source_row = QHBoxLayout()
    source_row.addWidget(path, 1)
    source_row.addWidget(load)
    group.layout().addLayout(source_row)
    owner.inputs[f"{mode}_coating_shape"] = shape
    owner.inputs[f"{mode}_coating_stl_path"] = path
    owner.inputs[f"{mode}_coating_load"] = load
    for name, value in COATING_DEFAULTS.items():
        rotation = name == "rotation_degrees"
        minimum = -180 if rotation else (0.0 if name == "gap_mm" else 0.01)
        control = builder._mapping_stepper(minimum, 180 if rotation else 100.0, value, 1.0 if rotation else 0.1, " deg" if rotation else " mm")
        if name == "height_mm":
            control.setParent(group)
            control.hide()
        else:
            builder._add_advanced_brick_row(group.layout(), COATING_LABELS[name], control)
        owner.inputs[f"{mode}_coating_{name}"] = control
        control.valueChanged.connect(lambda _value, field=name: _sync_dimensions(owner, mode, field))
    shape.currentIndexChanged.connect(lambda: _sync_source(owner, mode))
    path.textChanged.connect(owner.schedule_texture_preview)
    path.setEnabled(False)
    _sync_source(owner, mode)
    group.setToolTip("Element centers follow the selected surface; edges may overhang the selection. STL local +Z points outward.")
    return group


def restore_coating_inputs(owner, values, allowed_keys=None):
    """Restore interdependent coating inputs together, including legacy heights."""
    for mode in ("Pattern", "Texture Studio"):
        prefix = f"{mode}_coating_"
        options = {key[len(prefix):]: value for key, value in values.items()
                   if key.startswith(prefix) and (allowed_keys is None or key in allowed_keys)}
        if options and f"{prefix}shape" in owner.inputs:
            restore_coating_options(owner, options, mode)


def coating_options(owner, mode="Texture Studio"):
    """Snapshot scalar inputs before starting background geometry work."""
    options = {name: owner.inputs[f"{mode}_coating_{name}"].value() for name in COATING_DEFAULTS}
    options["shape"] = owner.inputs[f"{mode}_coating_shape"].currentText()
    options["stl_path"] = owner.inputs[f"{mode}_coating_stl_path"].text()
    return options


def restore_coating_options(owner, options, mode="Texture Studio"):
    """Restore a committed coating operation for editing."""
    restored = dict(options)
    restored.setdefault("protrusion_mm", restored.get("height_mm", 2.0) - restored.get("embed_mm", 0.3))
    for name, default in COATING_DEFAULTS.items():
        control = owner.inputs[f"{mode}_coating_{name}"]
        blocked = control.blockSignals(True)
        control.setValue(restored.get(name, default))
        control.blockSignals(blocked)
    owner.inputs[f"{mode}_coating_shape"].setCurrentText(options.get("shape", "Sphere"))
    owner.inputs[f"{mode}_coating_stl_path"].setText(options.get("stl_path", ""))
    owner.inputs[f"{mode}_coating_load"].setEnabled(True)
    _sync_source(owner, mode)


def _sync_source(owner, mode):
    """Enable the controls owned by the selected solid or architectural motif."""
    shape = owner.inputs[f"{mode}_coating_shape"].currentText()
    solid = shape in COATING_SHAPES
    owner.inputs[f"{mode}_coating_stl_path"].setEnabled(shape == "STL")
    for name in COATING_DEFAULTS:
        owner.inputs[f"{mode}_coating_{name}"].setEnabled(solid and (name != "length_mm" or shape == "Rectangular Prism"))
    if mode == "Pattern":
        for section in (owner.pattern_brick_group, owner.pattern_alignment_group):
            section.setEnabled(not solid)
        owner._clear_brick_pattern_preview()
        owner._restore_texture_preview_mesh()
    _sync_dimensions(owner, mode, "size_mm")


def _sync_dimensions(owner, mode, changed):
    """Keep total height and equal sphere/cube dimensions consistent."""
    controls = {name: owner.inputs[f"{mode}_coating_{name}"] for name in COATING_DEFAULTS}
    equal_dimensions = owner.inputs[f"{mode}_coating_shape"].currentText() in {"Sphere", "Cube"}
    if equal_dimensions and changed in {"size_mm", "embed_mm"}:
        name, value = "protrusion_mm", controls["size_mm"].value() - controls["embed_mm"].value()
    elif equal_dimensions and changed == "protrusion_mm":
        name, value = "size_mm", controls["protrusion_mm"].value() + controls["embed_mm"].value()
    else:
        name, value = "height_mm", controls["protrusion_mm"].value() + controls["embed_mm"].value()
    blocked = controls[name].blockSignals(True)
    controls[name].setValue(value)
    controls[name].blockSignals(blocked)
    total = controls["protrusion_mm"].value() + controls["embed_mm"].value()
    blocked = controls["height_mm"].blockSignals(True)
    controls["height_mm"].setValue(total)
    controls["height_mm"].blockSignals(blocked)
    owner.schedule_texture_preview()


def _load_stl(owner, path, shape):
    filename = get_open_file_name(owner, "Coating geometry", "", "STL files (*.stl)")
    if filename:
        path.setText(filename)
        shape.setCurrentText("STL")


def pattern_uses_coating(owner):
    """Return whether Pattern commands should place solid geometric motifs."""
    source = owner.inputs.get("Pattern_coating_shape")
    return source is not None and source.currentText() in COATING_SHAPES
