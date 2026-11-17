from __future__ import annotations

from dataclasses import dataclass
import unittest

from services.generation_request_builder import (
    GenerationRequestBuildInput,
    GenerationRequestBuilder,
)
from services.model_service_constants import (
    PREVIEW_MEMORY_OPTIMIZED_KEY,
    RETAIN_MESH_CHUNKS_KEY,
    STREAMED_GENERATION_REQUESTED_KEY,
)


@dataclass(frozen=True)
class Geometry:
    """Small imported geometry test double."""

    name: str


class CacheKeyRecorder:
    """Records cache key input while returning a fixed key."""

    def __init__(self) -> None:
        self.values: dict | None = None

    def build_key(
        self,
        mode: str,
        values: dict,
        mesh_override: int | None,
        imported_geometry: object | None,
    ) -> str:
        """Record input and return a stable key."""
        self.values = values
        return f"{mode}:{mesh_override}:{imported_geometry is not None}"


def build_input(
    values: dict,
    imported_geometry: object | None = None,
    preview: bool = True,
) -> GenerationRequestBuildInput:
    """Build request input used in builder tests."""
    return GenerationRequestBuildInput(
        generation_id=7,
        mode="Normal",
        values=values,
        preview=preview,
        mesh_override=20,
        point_budget=1000,
        performance_profile="Normal",
        imported_geometry=imported_geometry,
    )


class GenerationRequestBuilderTest(unittest.TestCase):
    """Regression tests for generation request construction."""

    def test_builder_snapshots_button_state_and_overrides_stale_values(self) -> None:
        from unittest.mock import patch

        for enabled in (False, True):
            with patch("services.generation_request_builder.streamed_generation_enabled", return_value=enabled):
                request = GenerationRequestBuilder(lambda *_args: "key").build(
                    build_input({"mesh": .2, STREAMED_GENERATION_REQUESTED_KEY: not enabled})
                )
            self.assertEqual(request.values[STREAMED_GENERATION_REQUESTED_KEY], enabled)

    def test_builder_adds_coarse_preview_policy_before_cache_key(self) -> None:
        """Preview must use coarse geometry without changing Generate settings."""
        recorder = CacheKeyRecorder()
        request = GenerationRequestBuilder(recorder.build_key).build(build_input({"mesh": 0.05}))
        self.assertTrue(request.values["_preview"])
        self.assertTrue(request.values[PREVIEW_MEMORY_OPTIMIZED_KEY])
        self.assertAlmostEqual(0.05, request.values["mesh"])
        self.assertNotIn("preview_preserve_mesh_spacing", request.values)
        self.assertTrue(request.values[RETAIN_MESH_CHUNKS_KEY])
        self.assertFalse(request.values[STREAMED_GENERATION_REQUESTED_KEY])
        self.assertEqual(1000, request.values["_point_budget"])
        self.assertEqual("Normal:20:False", request.cache_key)
        self.assertEqual(request.values, recorder.values)

    def test_generate_does_not_inherit_preview_memory_policy(self) -> None:
        """Generate must remain on its existing production request path."""
        request = GenerationRequestBuilder(lambda *_args: "key").build(
            build_input({"mesh": 16}, preview=False)
        )
        self.assertFalse(request.values["_preview"])
        self.assertNotIn(PREVIEW_MEMORY_OPTIMIZED_KEY, request.values)
        self.assertEqual(16, request.values["mesh"])
        self.assertTrue(request.values[RETAIN_MESH_CHUNKS_KEY])
        self.assertFalse(request.values[STREAMED_GENERATION_REQUESTED_KEY])

    def test_builder_attaches_matching_imported_geometry(self) -> None:
        """Imported geometry must be attached only when boundary matches it."""
        geometry = Geometry("Custom Mesh")
        request = GenerationRequestBuilder(lambda *_args: "key").build(
            build_input({"boundary": "Custom Mesh", "mesh": 0.05}, geometry)
        )
        self.assertIs(geometry, request.values["imported_geometry"])

    def test_builder_does_not_mutate_source_values(self) -> None:
        """Collected UI values must not be mutated while building a request."""
        values = {"mesh": 16}
        GenerationRequestBuilder(lambda *_args: "key").build(build_input(values))
        self.assertEqual({"mesh": 16}, values)


if __name__ == "__main__":
    unittest.main()
