"""Real production scenarios used by the Rust performance matrix."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from browser.api.application import WebApplication, create_web_application
from browser.api.fusion_preview_request import parse_fusion_preview_request
from browser.api.preview_request import parse_preview_request
from browser.tools.rust_performance_constants import (
    FUSION_PAYLOAD,
    FUSION_SCENARIO,
    SPINODAL_SCENARIO,
    SPINODAL_VALUES,
    TPMS_PAYLOAD,
    TPMS_SCENARIO,
)
from services.advanced_porous_generators import get_advanced_porous_generator
from services.result import Result


@dataclass(frozen=True)
class PerformanceScenario:
    """One deterministic production generation scenario."""

    name: str
    generate: Callable[[], Result[object]]


def build_performance_scenarios() -> Result[tuple[PerformanceScenario, ...]]:
    """Build TPMS, Fusion, and Advanced Porous benchmark scenarios."""
    application = create_web_application()
    tpms = _tpms_scenario(application)
    fusion = _fusion_scenario(application)
    if not tpms.is_success:
        return Result.fail(tpms.error or "Invalid TPMS benchmark scenario.")
    if not fusion.is_success:
        return Result.fail(fusion.error or "Invalid Fusion benchmark scenario.")
    return Result.ok((tpms.value, fusion.value, _spinodal_scenario()))


def _tpms_scenario(application: WebApplication) -> Result[PerformanceScenario]:
    request = parse_preview_request(TPMS_PAYLOAD, application.previews.family_catalog)
    if not request.is_success or request.value is None:
        return Result.fail(request.error or "Invalid TPMS benchmark request.")
    def generate() -> Result[object]:
        return application.previews.generate(request.value)

    return Result.ok(PerformanceScenario(TPMS_SCENARIO, generate))


def _fusion_scenario(application: WebApplication) -> Result[PerformanceScenario]:
    methods = tuple(application.capabilities.get()["fusion"]["mergeMethods"])
    request = parse_fusion_preview_request(
        FUSION_PAYLOAD, application.previews.family_catalog, methods,
    )
    if not request.is_success or request.value is None:
        return Result.fail(request.error or "Invalid Fusion benchmark request.")
    def generate() -> Result[object]:
        return application.fusion_previews.generate(request.value)

    return Result.ok(PerformanceScenario(FUSION_SCENARIO, generate))


def _spinodal_scenario() -> PerformanceScenario:
    generator = get_advanced_porous_generator("Spinodal / Cahn-Hilliard")

    def generate() -> Result[object]:
        return Result.ok(generator.generate(dict(SPINODAL_VALUES)))

    return PerformanceScenario(SPINODAL_SCENARIO, generate)
