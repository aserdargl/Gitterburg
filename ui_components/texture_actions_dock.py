"""Route Texture workspaces through the standard bottom command slots."""

from services.texture.surface_style_catalog import PATTERN_MODE, TEXTURE_STUDIO_MODE, TEXTURE_WORKSPACE_MODES


def sync_workspace_preview_label(owner) -> None:
    """Expose Architecture preview with a readable label in its existing slot."""
    from ui_components.command_bar import command_button_width
    from ui_components.command_bar_constants import COMMAND_TEXT_OPTIONS_PROPERTY
    from ui_components.sticky_actions_bar_constants import STICKY_PREVIEW_BUTTON_TEXT

    button = owner.sticky_preview_btn
    label = "Onizleme" if owner.current_language == "TR" else "Preview"
    # Keep this shared slot compact so naming stays accessible beside Objects.
    button.setProperty(COMMAND_TEXT_OPTIONS_PROPERTY, (STICKY_PREVIEW_BUTTON_TEXT,))
    button.setText(STICKY_PREVIEW_BUTTON_TEXT)
    if owner.current_mode == PATTERN_MODE:
        button.setToolTip(label)
    button.setAccessibleName(label)
    button.setFixedWidth(command_button_width(button, bool(button.property("commandCompact"))))


def register_texture_action_buttons(owner) -> None:
    """Register shared controls without adding a second command row."""
    for mode in TEXTURE_WORKSPACE_MODES:
        owner.inputs[f"{mode}_preview_btn"] = owner.sticky_preview_btn
        owner.inputs[f"{mode}_apply_btn"] = owner.sticky_generate_btn
        owner.inputs[f"{mode}_export_btn"] = owner.sticky_output_btn


def preview_workspace(owner) -> None:
    """Dispatch the fixed Preview slot to the active workspace."""
    if owner.current_mode == TEXTURE_STUDIO_MODE:
        owner.preview_texture_operation()
    elif owner.current_mode == PATTERN_MODE:
        owner.preview_advanced_brick_pattern()
    else:
        owner.run_parametric_generator(owner.current_mode)


def apply_workspace(owner) -> None:
    """Dispatch the fixed Generate/Apply slot to the active workspace."""
    commands = getattr(owner, "workspace_commands", None)
    if commands is not None and commands.busy():
        commands.stop()
    elif owner.current_mode == "Topology Optimization":
        owner.topology_workspace.optimize()
    elif owner.current_mode == "FDM":
        owner.apply_fdm_printing_settings()
    elif owner.current_mode == TEXTURE_STUDIO_MODE:
        owner.apply_texture_operation()
    elif owner.current_mode == PATTERN_MODE:
        owner.apply_advanced_brick_pattern()
    else:
        owner.run_generator(owner.current_mode)
