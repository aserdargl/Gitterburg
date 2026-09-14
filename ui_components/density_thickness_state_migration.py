"""One-time migration from density/thickness toggle state to paired inputs."""

from __future__ import annotations

from .density_thickness_pair_constants import DENSITY_THICKNESS_INPUT_SUFFIX

DEFAULT_DENSITY = 30.0
DEFAULT_THICKNESS = 1.0
STANDARD_PAIR_MODES = ("Normal", "Shift", "Wall Layers")


def migrate_density_thickness_inputs(inputs: object) -> dict:
    """Return input state using paired values and no legacy toggle keys."""
    migrated = dict(inputs) if isinstance(inputs, dict) else {}
    for mode in STANDARD_PAIR_MODES:
        _migrate_mode(migrated, mode)
    return migrated


def _migrate_mode(inputs: dict, mode: str) -> None:
    toggle_key = f"{mode}_thickness_control_mode"
    old_mode = inputs.pop(toggle_key, None)
    thickness_key = f"{mode}{DENSITY_THICKNESS_INPUT_SUFFIX}"
    if thickness_key in inputs or old_mode is None:
        return
    density_key = f"{mode}_dens"
    inputs[thickness_key] = DEFAULT_THICKNESS
    if old_mode is False and density_key in inputs:
        inputs[thickness_key] = inputs[density_key]
        inputs[density_key] = DEFAULT_DENSITY

