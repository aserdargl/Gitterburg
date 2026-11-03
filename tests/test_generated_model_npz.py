from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

import numpy as np

from core.analysis import MeshStats
from services.generated_model_npz import (
    load_generated_model_npz,
    save_generated_model_npz,
)
from services.model_entities import GeneratedModel
from services.region_project_generation import (
    save_generated_model_npz as legacy_save_generated_model_npz,
)


class GeneratedModelNpzTests(unittest.TestCase):
    """Regression tests for generated model NPZ persistence."""

    def test_roundtrip_preserves_render_metadata(self) -> None:
        """NPZ persistence must preserve field-view and overlay metadata."""
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "model.npz"
            save_generated_model_npz(_model(), path)
            loaded = load_generated_model_npz(path)

        self.assertEqual("Title", loaded.title)
        self.assertEqual("Implicit Field", loaded.field_view_label)
        self.assertEqual({"axis": "Y"}, loaded.overlay_info)
        field_view = loaded.field_view_field
        assert isinstance(field_view, np.ndarray)
        np.testing.assert_allclose(field_view, np.array([1.0, 2.0], dtype=np.float32))
        np.testing.assert_allclose(loaded.solid_signed_field, _solid_field())
        self.assertEqual(_solid_transform(), loaded.solid_point_transform)

    def test_legacy_region_project_import_stays_compatible(self) -> None:
        """Old region-project import path must still expose the shared saver."""
        self.assertIs(save_generated_model_npz, legacy_save_generated_model_npz)

    def test_roundtrip_preserves_brep_snapshot_without_json_expansion(self) -> None:
        """Region workers must return the exact B-Rep source beside mesh arrays."""
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
        from services.step_native_kernel import snapshot_brep
        from services.step_native_source import StepNativeSource, mesh_fingerprint

        model = _model()
        model.step_native_source = StepNativeSource(
            "brep",
            snapshot_brep(BRepPrimAPI_MakeBox(1.0, 1.0, 1.0).Shape()),
            mesh_fingerprint(model.vertices, model.faces),
            {"representation": "faceted"},
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "brep-model.npz"
            save_generated_model_npz(model, path)
            loaded = load_generated_model_npz(path)
        self.assertTrue(
            loaded.step_native_source.matches(loaded.vertices, loaded.faces)
        )
        self.assertEqual(
            "faceted", loaded.step_native_source.export_metadata["representation"]
        )

    def test_old_inline_persistence_paths_do_not_return(self):
        import services.region_project_generation as generation
        import services.region_project_interphase_worker as worker
        from unittest.mock import patch

        self.assertIs(save_generated_model_npz, generation.save_generated_model_npz)
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "request.json"
            target = Path(tmp) / "output.npz"
            source.write_text("{}")
            model = _model()
            with (
                patch.object(
                    worker, "_generate_model_from_payload", return_value=model
                ),
                patch.object(
                    worker, "save_generated_model_npz", wraps=save_generated_model_npz
                ) as save,
            ):
                self.assertEqual(0, worker.main(["worker", str(source), str(target)]))
            save.assert_called_once_with(model, target)
            loaded = load_generated_model_npz(target)
            np.testing.assert_array_equal(loaded.vertices, model.vertices)
            np.testing.assert_array_equal(loaded.faces, model.faces)


def _model() -> GeneratedModel:
    return GeneratedModel(
        vertices=np.array([[0.0, 0.0, 0.0]], dtype=np.float32),
        faces=np.array([[0, 0, 0]], dtype=np.int32),
        stats=MeshStats(0.5, 0.5, 1.0, 2.0),
        thickness_field=0.25,
        visualization_field=1.0,
        visualization_label="Scalar",
        title="Title",
        description="Description",
        profile={"total": 1.0},
        grid_min=(0.0, 0.0, 0.0),
        grid_max=(1.0, 1.0, 1.0),
        grid_shape=(2, 2, 2),
        debug_label="debug",
        overlay_info={"axis": "Y"},
        field_view_field=np.array([1.0, 2.0], dtype=np.float32),
        field_view_label="Implicit Field",
        solid_signed_field=_solid_field(),
        solid_point_transform=_solid_transform(),
    )


def _solid_field() -> np.ndarray:
    return np.array(
        [[[-1.0, 1.0], [1.0, 1.0]], [[1.0, 1.0], [1.0, 1.0]]],
        dtype=np.float32,
    )


def _solid_transform() -> dict:
    return {
        "lengths": [1.0, 1.0, 1.0],
        "system": "cartesian",
        "components": {"z": 45.0},
    }


if __name__ == "__main__":
    unittest.main()
