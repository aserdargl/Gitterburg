"""Assemble a renderable model retaining its authoritative CAD snapshot."""

from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
from time import perf_counter

from core.analysis import MeshStats
from services.brep_tessellation import tessellate_shape
from services.model_entities import GeneratedModel
from services.production_model_constants import (
    CAD_BACKEND_LABEL, CAD_BREP_KIND, CAD_DISPLAY_DEFLECTION, CAD_MODEL_DESCRIPTION,
    CAD_DENSITY_DESCRIPTION, CAD_DIAMETER_SCALE, CAD_MODEL_GRID_SHAPE,
)
from services.tpms_cad_constants import TPMS_CAD_DESCRIPTION
from services.model_service_constants import THICKNESS_CONTROL_MODE, THICKNESS_CONTROL_MODE_KEY
from services.step_native_kernel import snapshot_brep
from services.step_native_source import StepNativeSource, mesh_fingerprint
from services.z_origin import normalized_z_origin, Z_ORIGIN_APPLIED_PROFILE_KEY
from services.z_origin_constants import Z_ORIGIN_CENTERED, Z_ORIGIN_MODE_KEY
from services.cad_model_coordinates import position_cad_model


def assemble_cad_model(shape, values: dict, radius: float, started: float, metadata=None) -> GeneratedModel:
    """Tessellate only after native CAD construction and preserve STEP provenance."""
    shape, minimum, maximum, dimensions = position_cad_model(shape, values)
    centered = normalized_z_origin(values.get(Z_ORIGIN_MODE_KEY)) == Z_ORIGIN_CENTERED
    vertices, faces = tessellate_shape(shape, CAD_DISPLAY_DEFLECTION)
    source = StepNativeSource(CAD_BREP_KIND, snapshot_brep(shape), mesh_fingerprint(vertices, faces))
    profile = {"geometry_backend": CAD_BACKEND_LABEL, "total": perf_counter() - started, "cad_display_deflection_mm": CAD_DISPLAY_DEFLECTION}
    profile.update(metadata or {})
    if centered:
        profile[Z_ORIGIN_APPLIED_PROFILE_KEY] = Z_ORIGIN_CENTERED
    return GeneratedModel(vertices, faces, _stats(shape, dimensions), radius * CAD_DIAMETER_SCALE, None, "",
                          f'{values["tpms"]} | {CAD_BACKEND_LABEL}', _description(values),
                          profile, minimum, maximum,
                          CAD_MODEL_GRID_SHAPE, step_native_source=source)


def _description(values):
    if values.get("lattice_family") == "tpms":
        return TPMS_CAD_DESCRIPTION
    if values.get(THICKNESS_CONTROL_MODE_KEY) == THICKNESS_CONTROL_MODE:
        return CAD_MODEL_DESCRIPTION
    return CAD_MODEL_DESCRIPTION + " | " + CAD_DENSITY_DESCRIPTION


def _stats(shape, dimensions):
    volume, area = GProp_GProps(), GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, volume)
    BRepGProp.SurfaceProperties_s(shape, area)
    density = volume.Mass() / (dimensions[0] * dimensions[1] * dimensions[2])
    return MeshStats(density, 1.0 - density, volume.Mass(), area.Mass())
