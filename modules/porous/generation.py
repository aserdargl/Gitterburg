"""Porous-specific generation entry point using shared validation/progress."""

from collections.abc import Callable
from typing import Any, cast

from services.advanced_porous_registry import get_advanced_porous_generator
from services.model_entities import GeneratedModel
from services.model_generation_registry import ModelGenerationCommand


def generate_advanced_porous(
    command: ModelGenerationCommand,
    validate_values: Callable[[str, dict[str, Any]], None],
    set_stage: Callable[[str], None],
) -> GeneratedModel:
    """Keep generator, cancellation and progress semantics unchanged."""
    set_stage("input validation")
    validate_values(command.mode, command.values)
    set_stage("advanced porous generator")
    generator = get_advanced_porous_generator(command.mode)
    return cast(GeneratedModel, generator.generate(
        command.values,
        command.cancel_check,
        set_stage,
    ))
