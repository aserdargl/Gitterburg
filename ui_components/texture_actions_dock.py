"""Route Texture workspaces through the standard bottom command slots."""

from services.texture.surface_style_catalog import PATTERN_MODE, TEXTURE_STUDIO_MODE, TEXTURE_WORKSPACE_MODES


def register_texture_action_buttons(owner) -> None:
    """Register shared controls without adding a second command row."""
    for mode in TEXTURE_WORKSPACE_MODES:
        owner.inputs[f"{mode}_apply_btn"] = owner.sticky_generate_btn
        owner.inputs[f"{mode}_export_btn"] = owner.sticky_output_btn


def apply_workspace(owner) -> None:
    """Dispatch the fixed Generate/Apply slot to the active workspace."""
    commands = getattr(owner, "workspace_commands", None)
    if commands is not None and commands.busy():
        commands.stop()
    elif owner.current_mode == "FDM":
        controls = getattr(owner, "orca_slicer_controls", None)
        if controls is not None and controls.gcode_workflow:
            controls.slice_button.click()
        else:
            owner.apply_fdm_printing_settings()
    elif owner.current_mode == "SLA":
        controls = getattr(owner, "sla_slicer_controls", None)
        if controls is not None:
            controls.slice_model()
    elif owner.current_mode == TEXTURE_STUDIO_MODE:
        owner.apply_texture_operation()
    elif owner.current_mode == PATTERN_MODE:
        owner.apply_advanced_brick_pattern()
    else:
        owner.run_generator(owner.current_mode)
