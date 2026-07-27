from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from services.model_entities import GeneratedModel
from services.region_project_domain import RegionProject, RegionRecipe

RegionModelGenerator = Callable[[RegionRecipe, bool], GeneratedModel]
ProjectModelGenerator = Callable[[RegionProject, bool], GeneratedModel]
RegionModelReplacer = Callable[[GeneratedModel, RegionProject, int, GeneratedModel], GeneratedModel]


@dataclass(frozen=True)
class RegionSingleModelBuildInput:
    """Input required to build or replace a single region model."""

    project: RegionProject
    recipe: RegionRecipe
    current_model: GeneratedModel | None
    index: int
    preview: bool


class RegionSingleModelBuilder:
    """Builds the local Region Studio model after one region changes."""

    def __init__(
        self,
        generate_region_model: RegionModelGenerator,
        generate_region_project: ProjectModelGenerator,
        replace_region_in_project_model: RegionModelReplacer,
    ) -> None:
        self._generate_region_model = generate_region_model
        self._generate_region_project = generate_region_project
        self._replace_region_in_project_model = replace_region_in_project_model

    def build(self, input_data: RegionSingleModelBuildInput) -> GeneratedModel:
        """Build the updated model for a single-region generation request."""
        region_model = self._generate_region_model(input_data.recipe, input_data.preview)
        return self._updated_model(input_data, region_model)

    def integrate_generated_model(
        self, input_data: RegionSingleModelBuildInput, generated_model: GeneratedModel
    ) -> GeneratedModel:
        """Integrate a worker-generated single-region project model."""
        overlay_regions = self._overlay_regions(input_data.current_model)
        if input_data.current_model is None or len(overlay_regions) not in {1, len(input_data.project.regions)}:
            return generated_model
        project, index = self._replacement_target(input_data, overlay_regions)
        return self._replace_region(input_data.current_model, project, index, generated_model)

    def _replacement_target(
        self, input_data: RegionSingleModelBuildInput, overlay_regions: list
    ) -> tuple[RegionProject, int]:
        if len(overlay_regions) == len(input_data.project.regions):
            return input_data.project, input_data.index
        return self._single_region_project(input_data.recipe), 0

    def _updated_model(
        self, input_data: RegionSingleModelBuildInput, region_model: GeneratedModel
    ) -> GeneratedModel:
        overlay_regions = self._overlay_regions(input_data.current_model)
        if input_data.current_model is None:
            return self._generate_single_region_project(input_data)
        if len(overlay_regions) == len(input_data.project.regions):
            return self._replace_region(
                input_data.current_model, input_data.project, input_data.index, region_model
            )
        if len(overlay_regions) == 1:
            project = self._single_region_project(input_data.recipe)
            return self._replace_region(input_data.current_model, project, 0, region_model)
        return self._generate_single_region_project(input_data)

    def _overlay_regions(self, current_model: GeneratedModel | None) -> list:
        overlay = getattr(current_model, "overlay_info", None)
        if isinstance(overlay, dict) and overlay.get("mode") == "regions":
            return overlay.get("regions", [])
        return []

    def _generate_single_region_project(self, input_data: RegionSingleModelBuildInput) -> GeneratedModel:
        return self._generate_region_project(
            self._single_region_project(input_data.recipe),
            input_data.preview,
        )

    def _single_region_project(self, recipe: RegionRecipe) -> RegionProject:
        return RegionProject(regions=[recipe], transitions=[])

    def _replace_region(
        self,
        current_model: GeneratedModel,
        project: RegionProject,
        index: int,
        region_model: GeneratedModel,
    ) -> GeneratedModel:
        return self._replace_region_in_project_model(current_model, project, index, region_model)
