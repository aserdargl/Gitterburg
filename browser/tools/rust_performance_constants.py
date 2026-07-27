"""Constants for repeatable Rust acceleration measurements."""

from __future__ import annotations


DEFAULT_ITERATIONS = 3
MINIMUM_ITERATIONS = 1
GEOMETRY_DECIMALS = 4
METRIC_RELATIVE_TOLERANCE = 1.0e-3
METRIC_ABSOLUTE_TOLERANCE = 1.0e-4

PYTHON_BACKEND = "python"
RUST_BACKEND = "rust"
UNAVAILABLE_VALUE = "unavailable"

TPMS_SCENARIO = "tpms_preview"
FUSION_SCENARIO = "fusion_preview"
SPINODAL_SCENARIO = "spinodal_preview"

TPMS_PAYLOAD: dict[str, object] = {
    "family": "tpms",
    "structure": "Gyroid",
    "morphology": "Solid",
    "mode": "Normal",
    "modeParameters": {},
    "length": 4,
    "width": 4,
    "height": 4,
    "cellSize": 2,
    "density": 30,
    "meshSize": 0.07,
}

FUSION_PAYLOAD: dict[str, object] = {
    **TPMS_PAYLOAD,
    "secondaryFamily": "lattice",
    "secondaryStructure": "BCC",
    "secondaryMorphology": "Sheet",
    "secondaryDensity": 35,
    "axis": "X",
    "mergeMethod": "Hermite Interpolation / Smoothstep",
}

SPINODAL_VALUES: dict[str, object] = {
    "length": 2.0,
    "width": 2.0,
    "height": 2.0,
    "grid_size": 26,
    "initial_noise": 0.05,
    "mobility": 1.0,
    "epsilon": 0.5,
    "time_step": 1.0,
    "iteration_count": 200,
    "random_seed": 42,
    "density": 30.0,
    "mesh": 0.1,
    "boundary": "Cuboid",
    "_preview": True,
}

