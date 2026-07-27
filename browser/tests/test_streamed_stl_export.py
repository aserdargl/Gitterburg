from __future__ import annotations

import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
import trimesh

from browser.api.application import create_web_application
from browser.api.export_download_store import ExportDownloadStore
from browser.api.export_file_artifact import ExportFileArtifact
from browser.api.preview_generation_values import generation_mode, generation_values
from browser.api.preview_request import parse_preview_request
from browser.api.router import WebApiRouter
from services.binary_stl_constants import BINARY_STL_HEADER_BYTES
from services.binary_stl_stream_writer import BinaryStlStreamWriter
from services.generation_progress import DEFAULT_GENERATION_PROGRESS
from services.grid_partitioning import GridPartition
from services.model_slab_pipeline import stream_model_mesh_chunks
from services.streamed_stl_export import export_streamed_stl


class StreamedStlExportTest(unittest.TestCase):
    """Protect file-backed STL output from full-mesh accumulation regressions."""

    def test_writer_appends_chunks_and_finalizes_one_triangle_count(self) -> None:
        """Multiple chunks must produce one valid binary STL without joining."""
        with TemporaryDirectory() as directory:
            path = Path(directory) / "model.stl"
            writer = BinaryStlStreamWriter(path, "Gitterburg")
            writer.append(_vertices(), _faces())
            writer.append(_vertices() + 2.0, _faces())
            writer.finish()
            content = path.read_bytes()
        self.assertEqual(2, struct.unpack_from("<I", content, BINARY_STL_HEADER_BYTES)[0])
        self.assertEqual(BINARY_STL_HEADER_BYTES + 4 + (2 * 50), len(content))

    def test_mesh_chunks_are_emitted_without_one_combined_surface_array(self) -> None:
        """The export callback must receive each brick independently."""
        plan = type("Plan", (), {"partitions": _partitions()})()
        chunks: list[int] = []
        state = object()
        with patch("services.model_slab_pipeline._build_plan", return_value=plan), patch(
            "services.model_slab_pipeline._stream_state", return_value=state,
        ), patch(
            "services.model_slab_pipeline._export_partition",
            side_effect=[(_vertices(), _faces()), (_vertices(), _faces())],
        ):
            count = stream_model_mesh_chunks(
                "Normal", {}, object(), object(),
                lambda _vertices, faces: chunks.append(len(faces)), None,
            )
        self.assertEqual([1, 1], chunks)
        self.assertEqual(2, count)

    def test_download_store_is_single_use(self) -> None:
        """A generated file token must not expose or retain a reusable path."""
        with TemporaryDirectory() as directory:
            artifact = ExportFileArtifact(
                Path(directory) / "model.stl", "model/stl", "model.stl",
            )
            store = ExportDownloadStore()
            token = store.add(artifact)
            self.assertEqual(artifact, store.take(token))
            self.assertIsNone(store.take(token))

    def test_real_streamed_stl_is_closed_and_outward_oriented(self) -> None:
        """Independent bricks must reconstruct one printable solid surface."""
        application = create_web_application()
        request = parse_preview_request(
            _preview_payload(), application.previews.family_catalog,
        ).value
        family = application.previews.family_catalog.find(request.family)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "model.stl"
            result = export_streamed_stl(
                generation_mode(request, family), generation_values(request),
                path, DEFAULT_GENERATION_PROGRESS.set_stage,
            )
            mesh = trimesh.load_mesh(path, process=True)
        self.assertTrue(result.is_success, result.error)
        self.assertTrue(mesh.is_watertight)
        self.assertTrue(mesh.is_winding_consistent)
        self.assertGreater(mesh.volume, 0.0)

    def test_router_returns_a_single_use_native_download(self) -> None:
        """High-resolution export must return a URL instead of mesh bytes."""
        router = WebApiRouter(create_web_application())
        created = router.post(
            "/api/v1/high-resolution-exports",
            {"format": "stl", "request": _preview_payload()},
        )
        downloaded = router.get(created.payload["downloadUrl"])
        repeated = router.get(created.payload["downloadUrl"])
        self.assertEqual(200, created.status)
        self.assertEqual(200, downloaded.status)
        self.assertEqual("model/stl", downloaded.content_type)
        self.assertGreater(downloaded.file_path.stat().st_size, 84)
        self.assertEqual(404, repeated.status)
        downloaded.file_path.unlink(missing_ok=True)


def _vertices() -> np.ndarray:
    return np.asarray([[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype=np.float32)


def _faces() -> np.ndarray:
    return np.asarray([[0, 1, 2]], dtype=np.int32)


def _partitions() -> tuple[GridPartition, ...]:
    return (
        GridPartition((0, 1, 0, 1, 0, 1), (0, 0, 0), (1, 1, 2), 0, 2),
        GridPartition((0, 1, 0, 1, 1, 2), (0, 0, 1), (1, 1, 2), 1, 2),
    )


def _preview_payload() -> dict[str, object]:
    return {
        "family": "tpms", "structure": "Gyroid", "morphology": "Solid",
        "mode": "Normal", "modeParameters": {}, "length": 4, "width": 4,
        "height": 4, "cellSize": 2, "density": 30, "meshSize": 0.07,
        "meshRepresentation": "surface",
    }


if __name__ == "__main__":
    unittest.main()
