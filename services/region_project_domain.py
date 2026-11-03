from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from constants import DEFAULT_TPMS_ITEM
from services.region_attachment_spec import RegionAttachmentSpec
from services.region_geometry_spec import RegionGeometrySpec
from services.model_service_constants import DEFAULT_FIELD_THICKNESS_MM, DENSITY_CONTROL_MODE


DEFAULT_STRUCTURE_BY_FAMILY = {
    "solid": "Solid",
    "tpms": DEFAULT_TPMS_ITEM,
    "lattice": "BCC",
    "porous": "Voronoi Cell",
}

CAD_BOUNDARY_PADDING_MM = 0.03
STRUCTURED_INTERPHASE_FAMILIES = {"tpms", "lattice", "porous"}
STRUCTURED_INTERPHASE_MIN_EXTENT_MM = 0.04
STRUCTURED_INTERPHASE_WORKER_TIMEOUT_SEC = 18
STRUCTURED_INTERPHASE_THIN_ASPECT = 8.0
STRUCTURED_INTERPHASE_HEAVY_POINTS = 160_000
CAD_REGION_DEFAULT_PRESERVED_SHELL_THICKNESS = 0.0
CAD_FULL_GENERATE_MAX_POINTS = 6_000_000


@dataclass
class RegionRecipe:
    name: str
    input: str
    family: str = "tpms"
    structure: str = DEFAULT_TPMS_ITEM
    cell: float = 1.0
    density: float = 30.0
    feature_mode: str = "Normal"
    gradient_axis: str = "Z"
    gradient_start: float = 30.0
    gradient_middle: float | None = None
    gradient_end: float = 30.0
    hybrid_family: str = "tpms"
    hybrid_structure: str = DEFAULT_TPMS_ITEM
    hybrid_cell: float = 1.0
    hybrid_density: float = 30.0
    hybrid_axis: str = "Z"
    hybrid_width: float = 0.16
    thickness_control_mode: str = DENSITY_CONTROL_MODE
    field_thickness: float = DEFAULT_FIELD_THICKNESS_MM
    mesh: float = 0.05
    point_budget: int = 1_200_000
    input_unit_scale: float = 1.0
    color: str | None = None
    transparent: bool = False
    hidden: bool = False
    invisibility: int = 0
    preserve_shell_thickness: float = CAD_REGION_DEFAULT_PRESERVED_SHELL_THICKNESS
    contact_tolerance: float = CAD_BOUNDARY_PADDING_MM
    parameters: dict[str, Any] = field(default_factory=dict)
    geometry: RegionGeometrySpec | None = None
    attachment: RegionAttachmentSpec | None = None
    phase_origin_mm: tuple[float, float, float] | None = None


@dataclass
class TransitionRecipe:
    left: str
    right: str
    method: str = "Hermite Interpolation / Smoothstep"
    contact_tolerance: float = CAD_BOUNDARY_PADDING_MM
    interphase_enabled: bool = False
    interphase_thickness: float = 0.25
    interphase_family: str = "solid"
    interphase_structure: str = "Solid"
    interphase_cell: float = 1.0
    interphase_density: float = 30.0
    interphase_shape: str = "box"
    interphase_size: float = 0.0
    interphase_material_name: str = "Interphase"
    interphase_elastic_modulus: float = 0.0
    interphase_poisson_ratio: float = 0.30
    width: float = 5.0
    strength: float = 1.0
    center_shift: float = 0.0
    profile_power: float = 1.0
    parameters: dict[str, Any] = field(default_factory=dict)


@dataclass
class RegionProject:
    regions: list[RegionRecipe] = field(default_factory=list)
    transitions: list[TransitionRecipe] = field(default_factory=list)
    output: str | None = None
    contact_tolerance: float = CAD_BOUNDARY_PADDING_MM
