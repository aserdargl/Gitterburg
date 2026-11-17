from __future__ import annotations

from pathlib import Path
from typing import Any

from services.generated_model_npz import load_generated_model_npz, save_generated_model_npz
from services.mesh_export_constants import MESH_EXPORT_FORMAT_STL
from services.mesh_exporter import export_mesh
from services.model_entities import GeneratedModel
from services.region_project_domain import (
    RegionProject,
)
from services.region_project_contact_penetration import apply_contact_penetrations
from services.region_contact_field_merge import merge_contact_region_models
from services.region_project_interphase_builder import generate_contact_interphases
from services.region_project_fields import (
    _region_contact_tolerance,
    _should_generate_merged_region_project,
    generate_merged_region_project,
)
from services.region_project_model_assembler import (
    assemble_region_project_model,
    clone_generated_model,
    replace_region_in_project_model,
)
from services.region_project_mesh import (
    generate_region_model,
)

__all__ = [
    "export_region_project",
    "generate_region_project",
    "generate_region_project_from_region_models",
    "generate_region_project_with_region_cache",
    "load_generated_model_npz",
    "replace_region_in_project_model",
    "save_generated_model_npz",
]

def _generate_project_region_models(project: RegionProject, preview: bool = False, force_large_grid: bool = False) -> tuple[GeneratedModel, dict[str, GeneratedModel]]:
    if not project.regions:
        raise ValueError("Region project has no regions.")

    first_model: GeneratedModel | None = None
    region_models: dict[str, GeneratedModel] = {}
    for recipe in project.regions:
        recipe.contact_tolerance = _region_contact_tolerance(project, recipe.name)
        model = generate_region_model(recipe, preview=preview, force_large_grid=force_large_grid)
        region_models[recipe.name] = model
        if first_model is None:
            first_model = model
    assert first_model is not None
    return first_model, region_models

def _assemble_region_project_model(
    project: RegionProject,
    _first_model: GeneratedModel,
    region_models: dict[str, GeneratedModel],
    *,
    preview: bool = False,
) -> GeneratedModel:
    interphase_models = generate_contact_interphases(project, region_models, preview=preview)
    merged_model = merge_contact_region_models(project, region_models, interphase_models)
    if merged_model is not None:
        return merged_model
    apply_contact_penetrations(project, region_models)
    return assemble_region_project_model(project, region_models, interphase_models)

def generate_region_project_with_region_cache(
    project: RegionProject,
    preview: bool = False,
) -> tuple[GeneratedModel, dict[str, GeneratedModel]]:
    if not project.regions:
        raise ValueError("Region project has no regions.")
    if _should_generate_merged_region_project(project):
        return generate_merged_region_project(project, preview=preview), {}

    first_model, region_models = _generate_project_region_models(project, preview=preview)
    model = _assemble_region_project_model(project, first_model, region_models, preview=preview)
    return model, _cloned_region_models(region_models)

def generate_region_project_from_region_models(
    project: RegionProject,
    base_region_models: dict[str, GeneratedModel],
    preview: bool = False,
) -> GeneratedModel:
    if not project.regions:
        raise ValueError("Region project has no regions.")
    _raise_if_region_cache_missing(project, base_region_models)
    first_model, region_models = _cached_region_models(project, base_region_models)
    return _assemble_region_project_model(project, first_model, region_models, preview=preview)


def _cloned_region_models(region_models: dict[str, GeneratedModel]) -> dict[str, GeneratedModel]:
    return {name: clone_generated_model(model) for name, model in region_models.items()}


def _raise_if_region_cache_missing(project: RegionProject, base_region_models: dict[str, GeneratedModel]) -> None:
    missing = [recipe.name for recipe in project.regions if recipe.name not in base_region_models]
    if missing:
        raise ValueError(f"Region cache missing: {', '.join(missing)}")


def _cached_region_models(
    project: RegionProject,
    base_region_models: dict[str, GeneratedModel],
) -> tuple[GeneratedModel, dict[str, GeneratedModel]]:
    first_model: GeneratedModel | None = None
    region_models: dict[str, GeneratedModel] = {}
    for recipe in project.regions:
        recipe.contact_tolerance = _region_contact_tolerance(project, recipe.name)
        cloned = clone_generated_model(base_region_models[recipe.name])
        region_models[recipe.name] = cloned
        if first_model is None:
            first_model = cloned
    assert first_model is not None
    return first_model, region_models

def generate_region_project(project: RegionProject, preview: bool = False, force_large_grid: bool = False) -> GeneratedModel:
    if not project.regions:
        raise ValueError("Region project has no regions.")
    if _should_generate_merged_region_project(project):
        return generate_merged_region_project(project, preview=preview, force_large_grid=force_large_grid)
    first_model, region_models = _generate_project_region_models(project, preview=preview, force_large_grid=force_large_grid)
    return _assemble_region_project_model(project, first_model, region_models, preview=preview)

def export_region_project(
    project: RegionProject,
    output_path: str,
    preview: bool = False,
    mesh_format: str = MESH_EXPORT_FORMAT_STL,
) -> dict[str, Any]:
    model = generate_region_project(project, preview=preview)
    from services.mesh_exporter import export_model_mesh

    export_model_mesh(output_path,model,mesh_format)
    return {
        "output": str(Path(output_path).resolve()),
        "regions": len(project.regions),
        "vertices": int(len(model.vertices)),
        "faces": int(model.mesh_chunks.face_count if getattr(model,"mesh_chunks",()) else len(model.faces)),
        "description": model.description,
    }
