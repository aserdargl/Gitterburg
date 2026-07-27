from __future__ import annotations

from typing import cast

from services.model_entities import GeneratedModel
from services.model_generation_registry import (
    ModelGenerationCommand,
    ModelGenerationRegistry,
    ModelGenerationRoute,
)


def _command(mode: str) -> ModelGenerationCommand:
    return ModelGenerationCommand(
        mode=mode,
        values={},
        generator=lambda *_args, **_kwargs: _model(),
        mesh_pts_override=None,
        point_budget=None,
        cancel_check=None,
        is_preview=False,
        mesh_chunk_reporter=None,
    )


def _model() -> GeneratedModel:
    return cast(GeneratedModel, object())


def test_registry_routes_specialized_generation() -> None:
    """A matching strategy should own its specialized generation path."""
    expected = _model()
    registry = ModelGenerationRegistry((
        ModelGenerationRoute(
            lambda command: command.mode == "Special",
            lambda _command: expected,
        ),
    ))

    result = registry.resolve(_command("Special"))

    assert result.matched
    assert result.model is expected


def test_registry_keeps_standard_generation_unmatched() -> None:
    """A standard mode should continue through the shared pipeline."""
    result = ModelGenerationRegistry(()).resolve(_command("Normal"))

    assert not result.matched
    assert result.model is None


def test_registry_supports_open_extension() -> None:
    """A new strategy should be added without changing existing routes."""
    original = ModelGenerationRegistry(())
    extended = original.with_route(
        ModelGenerationRoute(
            lambda command: command.mode == "Extension",
            lambda _command: _model(),
        )
    )

    assert not original.resolve(_command("Extension")).matched
    assert extended.resolve(_command("Extension")).matched
