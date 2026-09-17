"""Build double-precision strut endpoints directly from the canonical graph."""

from math import pi
import numpy as np

from core.analysis import find_density_threshold
from core.libraries import lattice_library
from services.beam_lattice_catalog import classic_beam_edges
from services.beam_preview_constants import BEAM_PREVIEW_SAMPLE_POINTS, BEAM_PREVIEW_FULL_ROTATION
from services.model_service_constants import FIELD_THICKNESS_KEY, THICKNESS_CONTROL_MODE, THICKNESS_CONTROL_MODE_KEY
from services.production_model_constants import CAD_HALF


def cad_lattice_segments(values: dict, counts: tuple) -> np.ndarray:
    """Repeat canonical cell edges in float64 without extracting a mesh."""
    edges = np.asarray(classic_beam_edges(values["tpms"]), dtype=np.float64)
    origins = np.asarray(tuple(np.ndindex(*counts)), dtype=np.float64)
    segments = (origins[:, None, None, :] + edges[None, :, :, :]) * float(values["cell"])
    return np.unique(segments.reshape(-1, 6), axis=0).reshape(-1, 2, 3)


def cad_lattice_radius(values: dict) -> float:
    """Use physical thickness or the existing sampled density calibration."""
    if values.get(THICKNESS_CONTROL_MODE_KEY) == THICKNESS_CONTROL_MODE:
        return float(values[FIELD_THICKNESS_KEY]) * CAD_HALF
    period = BEAM_PREVIEW_FULL_ROTATION * pi
    axis = np.linspace(0.0, period, BEAM_PREVIEW_SAMPLE_POINTS, endpoint=False, dtype=np.float64)
    field = lattice_library(values["tpms"], *np.meshgrid(axis, axis, axis, indexing="ij"))
    threshold = find_density_threshold(field, np.ones(field.shape, dtype=bool), float(values["density"]))
    return float(threshold) * float(values["cell"]) / period

