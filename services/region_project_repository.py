from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from constants import DEFAULT_TPMS_ITEM
from services.region_project_domain import (
    CAD_BOUNDARY_PADDING_MM,
    DEFAULT_STRUCTURE_BY_FAMILY,
    RegionProject,
    RegionRecipe,
    TransitionRecipe,
)
from services.structure_family_visibility import VISIBLE_REGION_FAMILIES
from services.cad_region_mapping import normalized_preserved_shell_thickness
from services.merge_method_labels import short_merge_method_label
from services.merge_methods import MERGE_METHODS
from services.merge_methods.no_merge_constants import NO_MERGE_DISPLAY_NAME, NO_MERGE_KEY
from services.mesh_spacing import normalized_mesh_spacing
from services.model_service_constants import (
    DEFAULT_FIELD_THICKNESS_MM,
    DENSITY_CONTROL_MODE,
    FIELD_THICKNESS_KEY,
    THICKNESS_CONTROL_MODE,
    THICKNESS_CONTROL_MODE_KEY,
)
from services.region_attachment_spec import region_attachment_spec_from_dict
from services.region_geometry_spec import region_geometry_spec_from_dict


_DEFAULT_MERGE_METHOD_DISPLAY_NAME = "Hermite Interpolation / Smoothstep"
_LEGACY_MERGE_METHOD_ALIASES = {
    NO_MERGE_KEY: NO_MERGE_DISPLAY_NAME,
    "no merge": NO_MERGE_DISPLAY_NAME,
    "smoothstep": _DEFAULT_MERGE_METHOD_DISPLAY_NAME,
    "sigmoid": _DEFAULT_MERGE_METHOD_DISPLAY_NAME,
    "r-function": "R-Function Based Merge",
    "r function": "R-Function Based Merge",
    "iq smooth min": "Polynomial Smooth Boolean / IQ Smooth Min",
    "radial": "Gaussian Local Transition",
    "threshold grading": "Thickness Grading / Threshold Grading",
    "boolean union": "Voxel Boolean Union",
    "boolean intersection": "Voxel Boolean Intersection",
    "boolean difference": "Voxel Boolean Difference",
    "masking / spatial partition": "Masking / Spatial Partitioning",
    "raised cosine": "Raised Cosine Transition",
    "gradient normalized distance": "Gradient-Normalized Distance Blend",
    "wendland c2": "Wendland C2 Compact Blend",
}


def normalized_region_thickness_mode(value: Any) -> str:
    """Return a supported region density/thickness mode."""
    return THICKNESS_CONTROL_MODE if str(value or "").lower() == THICKNESS_CONTROL_MODE else DENSITY_CONTROL_MODE


def load_region_project(path: str | Path) -> RegionProject:
    """Load a persisted region project from disk."""
    raw = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    return region_project_from_dict(raw)


def save_region_project(project: RegionProject, path: str | Path) -> None:
    """Serialize region project to JSON."""
    Path(path).write_text(json.dumps(region_project_to_dict(project), indent=2), encoding="utf-8")


def region_project_from_dict(raw: dict[str, Any]) -> RegionProject:
    """Convert raw json dictionary to RegionProject."""
    regions = []
    for index, item in enumerate(raw.get("regions", []), start=1):
        family = _visible_family(item.get("family"))
        structure = str(item.get("structure") or DEFAULT_STRUCTURE_BY_FAMILY.get(family, DEFAULT_TPMS_ITEM))
        transparent = bool(item.get("transparent", False))
        hidden = bool(item.get("hidden", False))
        regions.append(
            RegionRecipe(
                name=str(item.get("name") or f"Region {index}"),
                input=str(item.get("input") or item.get("path") or ""),
                family=family,
                structure=structure,
                cell=float(item.get("cell", 5.0)),
                density=float(item.get("density", 30.0)),
                feature_mode=str(item.get("feature_mode", "Normal")),
                gradient_axis=str(item.get("gradient_axis", "Z")),
                gradient_start=float(item.get("gradient_start", item.get("density", 30.0))),
                gradient_middle=(float(item["gradient_middle"]) if item.get("gradient_middle") is not None else None),
                gradient_end=float(item.get("gradient_end", item.get("density", 30.0))),
                hybrid_family=str(item.get("hybrid_family", family)),
                hybrid_structure=str(item.get("hybrid_structure") or structure),
                hybrid_cell=float(item.get("hybrid_cell", item.get("cell", 5.0))),
                hybrid_density=float(item.get("hybrid_density", item.get("density", 30.0))),
                hybrid_axis=str(item.get("hybrid_axis", "Z")),
                hybrid_width=float(item.get("hybrid_width", 0.16)),
                thickness_control_mode=normalized_region_thickness_mode(item.get(THICKNESS_CONTROL_MODE_KEY)),
                field_thickness=max(float(item.get(FIELD_THICKNESS_KEY, DEFAULT_FIELD_THICKNESS_MM) or DEFAULT_FIELD_THICKNESS_MM), 0.0),
                mesh=normalized_mesh_spacing(item.get("mesh", raw.get("mesh", 0.05))),
                point_budget=int(item.get("point_budget", raw.get("point_budget", 1_200_000))),
                input_unit_scale=_region_input_unit_scale(item, raw),
                color=str(item.get("color")) if item.get("color") else None,
                transparent=transparent,
                hidden=hidden,
                invisibility=int(item.get("invisibility", 100 if hidden else (70 if transparent else 0))),
                preserve_shell_thickness=normalized_preserved_shell_thickness(item.get("preserve_shell_thickness", item.get("cad_preserve_shell_thickness", 0.0))),
                contact_tolerance=float(item.get("contact_tolerance", raw.get("contact_tolerance", CAD_BOUNDARY_PADDING_MM))),
                parameters=dict(item.get("parameters", {})),
                geometry=region_geometry_spec_from_dict(item.get("geometry")),
                attachment=region_attachment_spec_from_dict(item.get("attachment")),
                phase_origin_mm=_phase_origin(item.get("phase_origin_mm")),
            )
        )

    transitions = [
        TransitionRecipe(
            left=str(item.get("left", "")),
            right=str(item.get("right", "")),
            method=normalize_merge_method_name(str(item.get("method", "Hermite Interpolation / Smoothstep"))),
            contact_tolerance=float(item.get("contact_tolerance", raw.get("contact_tolerance", CAD_BOUNDARY_PADDING_MM))),
            interphase_enabled=bool(item.get("interphase_enabled", False)),
            interphase_thickness=float(item.get("interphase_thickness", 0.25)),
            interphase_family=_visible_family(item.get("interphase_family")),
            interphase_structure=str(item.get("interphase_structure", "Solid")),
            interphase_cell=float(item.get("interphase_cell", 1.0)),
            interphase_density=float(item.get("interphase_density", 30.0)),
            interphase_shape=str(item.get("interphase_shape", "box")),
            interphase_size=float(item.get("interphase_size", 0.0)),
            interphase_material_name=str(item.get("interphase_material_name", "Interphase")),
            interphase_elastic_modulus=float(item.get("interphase_elastic_modulus", 0.0)),
            interphase_poisson_ratio=float(item.get("interphase_poisson_ratio", 0.30)),
            width=float(item.get("width", 5.0)),
            strength=float(item.get("strength", 1.0)),
            center_shift=float(item.get("center_shift", 0.0)),
            profile_power=float(item.get("profile_power", 1.0)),
            parameters=dict(item.get("parameters", {})),
        )
        for item in raw.get("transitions", [])
    ]
    return RegionProject(
        regions=regions,
        transitions=transitions,
        output=raw.get("output"),
        contact_tolerance=float(raw.get("contact_tolerance", raw.get("boundary_padding", CAD_BOUNDARY_PADDING_MM))),
    )


def _visible_family(value: Any) -> str:
    visible = {family for family, _label in VISIBLE_REGION_FAMILIES}
    normalized = str(value or "solid").lower()
    return normalized if normalized in visible else "solid"


def _region_input_unit_scale(item: dict[str, Any], raw: dict[str, Any]) -> float:
    if "input_unit_scale" in item:
        return max(float(item.get("input_unit_scale") or 1.0), 1e-9)
    return 1.0


def _phase_origin(value: Any) -> tuple[float, float, float] | None:
    if value is None:
        return None
    data = tuple(float(item) for item in value)
    return data if len(data) == 3 else None


def region_project_to_dict(project: RegionProject) -> dict[str, Any]:
    """Convert a RegionProject to a serializable dictionary."""
    return {
        "regions": [asdict(region) for region in project.regions],
        "transitions": [asdict(transition) for transition in project.transitions],
        "output": project.output,
        "contact_tolerance": float(project.contact_tolerance),
    }


def normalize_merge_method_name(name: str) -> str:
    """Return the canonical display name for known merge aliases."""
    normalized = str(name or "").strip()
    if not normalized:
        return _DEFAULT_MERGE_METHOD_DISPLAY_NAME
    return _merge_method_aliases().get(normalized.lower(), normalized)


def _merge_method_aliases() -> dict[str, str]:
    aliases: dict[str, str] = {}
    for method in MERGE_METHODS.values():
        aliases[method.key.lower()] = method.display_name
        aliases[method.display_name.lower()] = method.display_name
        aliases[short_merge_method_label(method.display_name).lower()] = method.display_name
    aliases.update(_LEGACY_MERGE_METHOD_ALIASES)
    return aliases
