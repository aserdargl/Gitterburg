from __future__ import annotations

from dataclasses import dataclass
import unittest

from services.generation_request_builder import (
    GenerationRequestBuildInput,
    GenerationRequestBuilder,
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
) -> GenerationRequestBuildInput:
    """Build request input used in builder tests."""
    return GenerationRequestBuildInput(
        generation_id=7,
        mode="Normal",
        values=values,
        preview=True,
        mesh_override=20,
        point_budget=1000,
        performance_profile="Normal",
        imported_geometry=imported_geometry,
    )


class GenerationRequestBuilderTest(unittest.TestCase):
    """Regression tests for generation request construction."""

    def test_builder_adds_preview_budget_and_cache_key(self) -> None:
        """Builder must normalize request values before cache key generation."""
        recorder = CacheKeyRecorder()
        request = GenerationRequestBuilder(recorder.build_key).build(build_input({"mesh": 16}))
        self.assertTrue(request.values["_preview"])
        self.assertEqual(1000, request.values["_point_budget"])
        self.assertEqual("Normal:20:False", request.cache_key)
        self.assertEqual(request.values, recorder.values)

    def test_builder_attaches_matching_imported_geometry(self) -> None:
        """Imported geometry must be attached only when boundary matches it."""
        geometry = Geometry("Custom Mesh")
        request = GenerationRequestBuilder(lambda *_args: "key").build(
            build_input({"boundary": "Custom Mesh"}, geometry)
        )
        self.assertIs(geometry, request.values["imported_geometry"])

    def test_builder_does_not_mutate_source_values(self) -> None:
        """Collected UI values must not be mutated while building a request."""
        values = {"mesh": 16}
        GenerationRequestBuilder(lambda *_args: "key").build(build_input(values))
        self.assertEqual({"mesh": 16}, values)


if __name__ == "__main__":
    unittest.main()
