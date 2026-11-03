"""Restore Texture Studio controls from an element-tree operation."""

from __future__ import annotations

from services.texture.operation_descriptor import TextureOperationDescriptor
from services.texture.surface_style_catalog import TEXTURE_OPERATION_RELIEF, TEXTURE_RELIEF_TYPES, TEXTURE_ROUGHNESS_TYPES


from services.texture.surface_style_catalog import TEXTURE_PROJECTION_MODES


PROJECTION_INDEX = {mode: index for index, mode in enumerate(TEXTURE_PROJECTION_MODES)}


def restore_texture_operation_controls(owner, descriptor: TextureOperationDescriptor) -> None:
    """Load one operation into the shared Texture controls for editing."""
    if descriptor.kind == "remesh":
        _restore_settings(owner, descriptor.settings)
        return
    if descriptor.operation == "coating" and descriptor.settings.get("workspace") == "Pattern":
        from ui_components.texture_coating_controls import restore_coating_options
        owner.switch_sub_tab("Pattern")
        restore_coating_options(owner, descriptor.options, "Pattern")
        return
    _activate_operation(owner, descriptor.operation)
    controls = _editable_controls(owner)
    for control in controls:
        control.blockSignals(True)
    _restore_options(owner, descriptor)
    _restore_settings(owner, descriptor.settings)
    owner.page_builder._sync_texture_projection_effects()
    for control in controls:
        control.blockSignals(False)


def _activate_operation(owner, operation: str | None) -> None:
    if operation is None:
        return
    owner.page_builder._activate_texture_operation(
        operation,
        owner.texture_operation_buttons,
        owner.texture_operation_groups,
    )


def _editable_controls(owner) -> list:
    names = (
        "effect", "projection", "feature_size", "depth", "direction",
        "scale_u", "scale_v", "offset_u", "offset_v", "rotation",
        "texture_smoothing", "transition_smoothing", "mask_smoothing",
        "equation", "equation_amplitude", "equation_wavelength",
        "equation_direction", "adaptive_apply", "mesh_size",
    )
    controls = [owner.inputs[f"Texture Studio_{name}"] for name in (*names, "gap_mm") if f"Texture Studio_{name}" in owner.inputs]
    return controls + [control for key, control in owner.inputs.items() if key.startswith("Texture Studio_coating_")]


def _restore_options(owner, descriptor: TextureOperationDescriptor) -> None:
    options = descriptor.options
    if descriptor.operation == "coating":
        from ui_components.texture_coating_controls import restore_coating_options
        restore_coating_options(owner, options)
        return
    if descriptor.operation == "equation":
        _restore_equation(owner, options)
        return
    _restore_effect(owner, descriptor.operation, options.get("texture_type"))
    _set_index(owner, "projection", PROJECTION_INDEX.get(options.get("proj_mode"), PROJECTION_INDEX["triplanar"]))
    _set_text(owner, "direction", options.get("direction", "Raised"))
    _restore_numeric_options(owner, options)
    _set_value(owner, "feature_size", options.get("feature_size_mm", options.get("scale")))
    _set_value(owner, "gap_mm", options.get("gap_mm", 1.0))
    from services.texture.geometric_height import GEOMETRIC_TYPES
    gap = owner.inputs.get("Texture Studio_gap_mm")
    if gap is not None:
        gap.setEnabled(options.get("texture_type") in GEOMETRIC_TYPES)
    owner.custom_img_path = options.get("custom_img_path")


def _restore_effect(owner, operation: str | None, texture_type: str | None) -> None:
    types = TEXTURE_RELIEF_TYPES if operation == TEXTURE_OPERATION_RELIEF else TEXTURE_ROUGHNESS_TYPES
    if texture_type not in types:
        return
    owner.inputs["Texture Studio_effect"].setCurrentIndex(types.index(texture_type))


def _restore_numeric_options(owner, options: dict) -> None:
    names = {
        "feature_size": "scale", "depth": "strength", "scale_u": "scale_u",
        "scale_v": "scale_v", "offset_u": "offset_u", "offset_v": "offset_v",
        "rotation": "rotation_degrees", "texture_smoothing": "texture_smoothing",
        "transition_smoothing": "transition_smoothing", "mask_smoothing": "mask_smoothing",
    }
    for control_name, option_name in names.items():
        _set_value(owner, control_name, options.get(option_name))


def _restore_equation(owner, options: dict) -> None:
    owner.inputs["Texture Studio_equation"].setText(str(options.get("expression", "")))
    _set_value(owner, "equation_amplitude", options.get("amplitude_mm"))
    _set_value(owner, "equation_wavelength", options.get("wavelength_mm"))
    _set_text(owner, "equation_direction", options.get("direction", "Both"))


def _restore_settings(owner, settings: dict) -> None:
    adaptive = owner.inputs.get("Texture Studio_adaptive_apply")
    if adaptive is not None:
        adaptive.setChecked(bool(settings.get("adaptive", False)))
    _set_value(owner, "mesh_size", settings.get("resolution"))


def _set_value(owner, name: str, value) -> None:
    control = owner.inputs.get(f"Texture Studio_{name}")
    if control is not None and value is not None:
        control.setValue(value)


def _set_text(owner, name: str, value: str) -> None:
    control = owner.inputs.get(f"Texture Studio_{name}")
    if control is not None:
        control.setCurrentText(str(value))


def _set_index(owner, name: str, index: int) -> None:
    control = owner.inputs.get(f"Texture Studio_{name}")
    if control is not None:
        control.setCurrentIndex(index)
