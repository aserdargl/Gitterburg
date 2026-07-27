from __future__ import annotations

from typing import Any

from services.advanced_porous_mode_constants import SPINODAL_CAHN_HILLIARD_MODE
from services.advanced_porous_spinodal_constants import (
    DEFAULT_EPSILON,
    DEFAULT_INITIAL_NOISE,
    DEFAULT_ITERATION_COUNT,
    DEFAULT_MOBILITY,
    DEFAULT_RANDOM_SEED,
    DEFAULT_TIME_STEP,
    EPSILON_KEY,
    INITIAL_NOISE_KEY,
    ITERATION_COUNT_KEY,
    MOBILITY_KEY,
    RANDOM_SEED_KEY,
    TIME_STEP_KEY,
)

LEGACY_SPINODAL_STATE_VERSION = 5
PHYSICAL_EPSILON_STATE_VERSION = 6
LEGACY_THRESHOLD_KEY = "threshold"
SPINODAL_INPUT_PREFIX = f"{SPINODAL_CAHN_HILLIARD_MODE}_"
SPINODAL_SOLVER_DEFAULTS = {
    MOBILITY_KEY: DEFAULT_MOBILITY,
    EPSILON_KEY: DEFAULT_EPSILON,
    TIME_STEP_KEY: DEFAULT_TIME_STEP,
    ITERATION_COUNT_KEY: DEFAULT_ITERATION_COUNT,
    INITIAL_NOISE_KEY: DEFAULT_INITIAL_NOISE,
    RANDOM_SEED_KEY: DEFAULT_RANDOM_SEED,
}


def migrate_spinodal_saved_inputs(inputs: dict[str, Any], version: int) -> dict[str, Any]:
    """Remove the legacy threshold path and reset its incompatible solver state."""
    migrated = dict(inputs)
    threshold_key = f"{SPINODAL_INPUT_PREFIX}{LEGACY_THRESHOLD_KEY}"
    if version <= LEGACY_SPINODAL_STATE_VERSION and threshold_key in migrated:
        migrated.pop(threshold_key)
        _reset_solver_values(migrated)
    elif version == PHYSICAL_EPSILON_STATE_VERSION:
        migrated[f"{SPINODAL_INPUT_PREFIX}{EPSILON_KEY}"] = DEFAULT_EPSILON
    return migrated


def _reset_solver_values(inputs: dict[str, Any]) -> None:
    for key, default in SPINODAL_SOLVER_DEFAULTS.items():
        inputs[f"{SPINODAL_INPUT_PREFIX}{key}"] = default
