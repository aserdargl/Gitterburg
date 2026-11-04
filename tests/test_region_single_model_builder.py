from __future__ import annotations

from dataclasses import dataclass
import unittest

from services.region_project_domain import RegionProject, RegionRecipe
from services.region_single_model_builder import (
    RegionSingleModelBuildInput,
    RegionSingleModelBuilder,
)


@dataclass
class Model:
    """Small generated-model test double."""

    overlay_info: dict | None = None


class RegionModelDependencies:
    """Records builder dependency calls."""

    def __init__(self) -> None:
        self.region_model = Model()
        self.generated_model = Model()
        self.replaced_model = Model()
        self.project_call = None
        self.replace_call = None

    def generate_region_model(self, recipe: RegionRecipe, preview: bool) -> Model:
        """Return a generated single-region model."""
        return self.region_model

    def generate_region_project(self, project: RegionProject, preview: bool) -> Model:
        """Record project generation and return a model."""
        self.project_call = (project, preview)
        return self.generated_model

    def replace_region(self, current_model: Model, project: RegionProject, index: int, region_model: Model) -> Model:
        """Record replacement and return a model."""
        self.replace_call = (current_model, project, index, region_model)
        return self.replaced_model


class RegionSingleModelBuilderTest(unittest.TestCase):
    """Regression tests for local Region Studio model replacement."""

    def test_generates_single_project_when_no_current_model_exists(self) -> None:
        """No current model must generate a one-region project."""
        deps = RegionModelDependencies()
        result = _builder(deps).build(_input(current_model=None))
        self.assertIs(result, deps.generated_model)
        self.assertEqual(["R2"], [recipe.name for recipe in deps.project_call[0].regions])

    def test_replaces_matching_full_project_region(self) -> None:
        """Full region overlay must replace the changed project region."""
        deps = RegionModelDependencies()
        current = Model({"mode": "regions", "regions": [{}, {}]})
        result = _builder(deps).build(_input(current_model=current))
        self.assertIs(result, deps.replaced_model)
        self.assertEqual(1, deps.replace_call[2])

    def test_replaces_single_overlay_at_zero(self) -> None:
        """Single-region overlay must replace index zero in a one-region project."""
        deps = RegionModelDependencies()
        current = Model({"mode": "regions", "regions": [{}]})
        _builder(deps).build(_input(current_model=current))
        self.assertEqual(0, deps.replace_call[2])
        self.assertEqual(["R2"], [recipe.name for recipe in deps.replace_call[1].regions])

    def test_mismatched_overlay_falls_back_to_single_project(self) -> None:
        """Mismatched overlays must fall back to a fresh single-region project."""
        deps = RegionModelDependencies()
        current = Model({"mode": "regions", "regions": [{}, {}, {}]})
        result = _builder(deps).build(_input(current_model=current))
        self.assertIs(result, deps.generated_model)
        self.assertIsNone(deps.replace_call)

    def test_region_mixin_delegates_single_model_building(self) -> None:
        from types import SimpleNamespace
        from unittest.mock import Mock, patch
        from PySide6.QtCore import QProcess
        from ui_components import region_studio_generation_mixin as module
        import tempfile

        host = module.RegionStudioGenerationMixin()
        raw, integrated, input_data = Model(), Model(), _input(None)
        with tempfile.NamedTemporaryFile() as output:
            host.app = SimpleNamespace(_region_generation_output_path=output.name, _region_generation_single_input=input_data, _region_generation_preview=True, region_single_model_builder=Mock(), product_action_queue=Mock(), _gradient_data_available=lambda mode: False, _render_current_model=Mock())
            from tests.test_keyed_background_tasks import TaskHost
            from tests.qt_heartbeat import measure_operation
            from services.region_model_cache_loader import RegionModelCacheLoader
            scheduler = TaskHost()
            scheduler.__dict__.update(vars(host.app))
            scheduler.region_model_cache_loader = RegionModelCacheLoader()
            host.app = scheduler
            host.app.region_single_model_builder.integrate_generated_model.return_value = integrated
            host._qobject_is_valid = lambda obj: False
            host._region_studio_set_status = Mock()
            host._region_studio_model_status = Mock(return_value="done")
            host._region_studio_show_generation_warnings = Mock()
            host._region_studio_generation_cleanup = Mock()
            with patch.object(module, "load_generated_model_npz", return_value=raw):
                measure_operation(lambda: host._region_studio_generation_finished(None, 0, QProcess.ExitStatus.NormalExit, []),
                                  lambda: not host.app._background_tasks and not host.app._background_pending)
        host.app.region_single_model_builder.integrate_generated_model.assert_called_once_with(input_data, raw)
        self.assertIs(integrated, host.app.current_model)
        host.app._render_current_model.assert_called_once_with("Region Studio", preview=True)
        host._region_studio_generation_cleanup.assert_called_once_with([])

    def test_integrates_worker_model_without_regenerating_on_ui_thread(self) -> None:
        """A worker model must replace the selected region without generation calls."""
        deps = RegionModelDependencies()
        current = Model({"mode": "regions", "regions": [{}, {}]})
        result = _builder(deps).integrate_generated_model(_input(current), deps.generated_model)
        self.assertIs(result, deps.replaced_model)
        self.assertEqual(1, deps.replace_call[2])
        self.assertIsNone(deps.project_call)


def _builder(deps: RegionModelDependencies) -> RegionSingleModelBuilder:
    return RegionSingleModelBuilder(
        deps.generate_region_model,
        deps.generate_region_project,
        deps.replace_region,
    )


def _input(current_model: Model | None) -> RegionSingleModelBuildInput:
    project = RegionProject(regions=[RegionRecipe("R1", "a.stl"), RegionRecipe("R2", "b.stl")])
    return RegionSingleModelBuildInput(project, project.regions[1], current_model, 1, True)


if __name__ == "__main__":
    unittest.main()
