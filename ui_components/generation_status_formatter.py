from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from services.academic_generation_status import (
    AcademicGenerationStatusInput,
    build_academic_generation_status,
)
from services.multiple_design_constants import (
    MULTIPLE_SAMPLE_DENSITY_KEY,
    MULTIPLE_SAMPLE_FAMILY_KEY,
    MULTIPLE_SAMPLE_NAME_KEY,
    MULTIPLE_SAMPLE_POROSITY_KEY,
    MULTIPLE_SAMPLE_SOLID_VOLUME_KEY,
    MULTIPLE_SAMPLE_STRUCTURE_KEY,
    MULTIPLE_SAMPLE_SURFACE_AREA_KEY,
)
from services.streamed_generation_profile_constants import (
    STREAM_FIELD_CACHE_BYTES_KEY,
    STREAM_FIELD_CACHE_HITS_KEY,
    STREAM_FIELD_CACHE_MISSES_KEY,
    STREAM_MESH_SECONDS_KEY,
    STREAM_THRESHOLD_SECONDS_KEY,
)
from ui_components.main_window_generation_constants import (
    GENERATION_BUDGET_LIMITED_NOTE,
    GENERATION_EMPTY_STATUS_SUFFIX,
    GENERATION_PREVIEW_STATUS_TEMPLATE,
    GENERATION_PROFILE_APPLIED_MESH_KEY,
    GENERATION_PROFILE_APPLIED_POINTS_KEY,
    GENERATION_PROFILE_APPLIED_SPACING_KEY,
    GENERATION_PROFILE_APPLIED_X_KEY,
    GENERATION_PROFILE_APPLIED_Y_KEY,
    GENERATION_PROFILE_APPLIED_Z_KEY,
    GENERATION_PROFILE_BUDGET_LIMITED_KEY,
    GENERATION_PROFILE_BUDGET_LIMITED_THRESHOLD,
    GENERATION_PROFILE_FIELD_KEY,
    GENERATION_PROFILE_FIELD_BACKEND_KEY,
    GENERATION_PROFILE_GRID_KEY,
    GENERATION_PROFILE_MESH_EXTRACT_KEY,
    GENERATION_PROFILE_PHYSICAL_THICKNESS_KEY,
    GENERATION_PROFILE_PHYSICAL_THICKNESS_APPROXIMATE_KEY,
    GENERATION_PROFILE_REQUESTED_MESH_KEY,
    GENERATION_PROFILE_REQUESTED_SPACING_KEY,
    GENERATION_PROFILE_STATS_KEY,
    GENERATION_PROFILE_THICKNESS_KEY,
    GENERATION_PROFILE_TOTAL_KEY,
    GENERATION_PHYSICAL_THICKNESS_TEMPLATE,
    GENERATION_RATIO_PERCENT_THRESHOLD,
    GENERATION_RESOLUTION_SUMMARY_TEMPLATE,
    GENERATION_TIMING_SUMMARY_TEMPLATE,
    GENERATION_STREAM_TIMING_SUMMARY_TEMPLATE,
    GENERATION_VIEWPORT_UNAVAILABLE_NOTE,
    MULTIPLE_STATUS_EMPTY_SUFFIX,
    MULTIPLE_STATUS_PREFIX,
    MULTIPLE_STATUS_PROFILE_KEY,
    MULTIPLE_STATUS_SAMPLE_TEMPLATE,
)
from ui_components.hybrid_metrics_status_formatter import format_hybrid_metrics
from ui_components.status_product_information import cad_relative_density_line


@dataclass(frozen=True)
class GenerationStatusInput:
    """Input needed to format a generation status line."""

    model: Any
    stats_format: str
    descriptor: str
    preview: bool
    viewport_available: bool
    labels: dict[str, str] | None = None
    operation: str = ""
    academic_details: str = ""


class GenerationStatusFormatter:
    """Formats generation status lines for the main window."""

    def status_text(self, status_input: GenerationStatusInput) -> str:
        """Return the status text for a completed generation request."""
        profile = self._profile(status_input.model)
        resolution = self.resolution_status_summary(profile)
        viewport_note = self._viewport_note(status_input.viewport_available)
        if status_input.preview:
            return self._preview_status(status_input, profile, resolution, viewport_note)
        return self._final_status(status_input, profile, resolution, viewport_note)

    def resolution_status_summary(self, profile: dict[str, Any]) -> str:
        """Return a compact resolution summary from a model profile."""
        if not isinstance(profile, dict) or GENERATION_PROFILE_APPLIED_X_KEY not in profile:
            return GENERATION_EMPTY_STATUS_SUFFIX
        applied_points = self._profile_int(profile, GENERATION_PROFILE_APPLIED_POINTS_KEY)
        if applied_points <= 0:
            return GENERATION_EMPTY_STATUS_SUFFIX
        return self._resolution_summary(profile, applied_points)

    def _preview_status(
        self,
        status_input: GenerationStatusInput,
        profile: dict[str, Any],
        resolution: str,
        viewport_note: str,
    ) -> str:
        return (
            GENERATION_PREVIEW_STATUS_TEMPLATE.format(
                title=status_input.model.title,
                total=self._profile_float(profile, GENERATION_PROFILE_TOTAL_KEY),
            )
            + resolution
            + viewport_note
        )

    def _final_status(
        self,
        status_input: GenerationStatusInput,
        profile: dict[str, Any],
        resolution: str,
        viewport_note: str,
    ) -> str:
        hybrid_metrics = format_hybrid_metrics(profile, status_input.model.stats, status_input.labels or {})
        metrics_prefix = f"{hybrid_metrics} | " if hybrid_metrics else ""
        return (
            metrics_prefix
            + self._stats_status(status_input)
            + self._multiple_samples_summary(profile)
            + self._physical_thickness_summary(profile)
            + self._timing_summary(profile)
            + resolution
            + viewport_note
            + self._academic_status(status_input)
        )

    def _academic_status(self, status_input: GenerationStatusInput) -> str:
        return build_academic_generation_status(
            AcademicGenerationStatusInput(
                status_input.operation,
                status_input.descriptor,
                status_input.academic_details,
            )
        )

    def _stats_status(self, status_input: GenerationStatusInput) -> str:
        stats = status_input.model.stats
        cad_density = cad_relative_density_line(status_input.model)
        return status_input.stats_format.format(
            title=status_input.model.title,
            description=status_input.descriptor,
            volume_fraction=stats.relative_density,
            density=stats.relative_density * 100,
            cad_relative_density=f" | {cad_density}" if cad_density else "",
            porosity=stats.porosity * 100,
            area=stats.surface_area,
            volume=stats.solid_volume,
        )

    def _multiple_samples_summary(self, profile: dict[str, Any]) -> str:
        samples = profile.get(MULTIPLE_STATUS_PROFILE_KEY)
        if not isinstance(samples, list) or not samples:
            return MULTIPLE_STATUS_EMPTY_SUFFIX
        return MULTIPLE_STATUS_PREFIX + "; ".join(
            self._multiple_sample_summary(sample) for sample in samples if isinstance(sample, dict)
        )

    def _multiple_sample_summary(self, sample: dict[str, Any]) -> str:
        density = self._sample_percent(sample, MULTIPLE_SAMPLE_DENSITY_KEY)
        return MULTIPLE_STATUS_SAMPLE_TEMPLATE.format(
            name=str(sample.get(MULTIPLE_SAMPLE_NAME_KEY, "S?")),
            family=str(sample.get(MULTIPLE_SAMPLE_FAMILY_KEY, "")),
            structure=str(sample.get(MULTIPLE_SAMPLE_STRUCTURE_KEY, "")),
            density=density,
            volume_fraction=density / 100,
            porosity=self._sample_percent(sample, MULTIPLE_SAMPLE_POROSITY_KEY),
            area=self._sample_float(sample, MULTIPLE_SAMPLE_SURFACE_AREA_KEY),
            volume=self._sample_float(sample, MULTIPLE_SAMPLE_SOLID_VOLUME_KEY),
        )

    def _timing_summary(self, profile: dict[str, Any]) -> str:
        if not profile:
            return GENERATION_EMPTY_STATUS_SUFFIX
        if STREAM_THRESHOLD_SECONDS_KEY in profile:
            return self._streamed_timing_summary(profile)
        return GENERATION_TIMING_SUMMARY_TEMPLATE.format(
            total=self._profile_float(profile, GENERATION_PROFILE_TOTAL_KEY),
            grid=self._profile_float(profile, GENERATION_PROFILE_GRID_KEY),
            field=self._profile_float(profile, GENERATION_PROFILE_FIELD_KEY),
            thickness=self._profile_float(profile, GENERATION_PROFILE_THICKNESS_KEY),
            mesh=self._profile_float(profile, GENERATION_PROFILE_MESH_EXTRACT_KEY),
            stats=self._profile_float(profile, GENERATION_PROFILE_STATS_KEY),
        )

    def _streamed_timing_summary(self, profile: dict[str, Any]) -> str:
        hits = self._profile_int(profile, STREAM_FIELD_CACHE_HITS_KEY)
        misses = self._profile_int(profile, STREAM_FIELD_CACHE_MISSES_KEY)
        return GENERATION_STREAM_TIMING_SUMMARY_TEMPLATE.format(
            total=self._profile_float(profile, GENERATION_PROFILE_TOTAL_KEY),
            backend=str(profile.get(GENERATION_PROFILE_FIELD_BACKEND_KEY, "CPU")),
            threshold=self._profile_float(profile, STREAM_THRESHOLD_SECONDS_KEY),
            mesh=self._profile_float(profile, STREAM_MESH_SECONDS_KEY),
            hits=hits,
            requests=hits + misses,
            cache_mib=self._profile_float(profile, STREAM_FIELD_CACHE_BYTES_KEY) / (1024 ** 2),
        )

    def _physical_thickness_summary(self, profile: dict[str, Any]) -> str:
        if GENERATION_PROFILE_PHYSICAL_THICKNESS_KEY not in profile:
            return GENERATION_EMPTY_STATUS_SUFFIX
        marker = "~" if profile.get(GENERATION_PROFILE_PHYSICAL_THICKNESS_APPROXIMATE_KEY) else "="
        return GENERATION_PHYSICAL_THICKNESS_TEMPLATE.format(
            marker=marker,
            thickness=self._profile_float(profile, GENERATION_PROFILE_PHYSICAL_THICKNESS_KEY)
        )

    def _resolution_summary(self, profile: dict[str, Any], applied_points: int) -> str:
        applied = self._applied_resolution(profile)
        return GENERATION_RESOLUTION_SUMMARY_TEMPLATE.format(
            x=applied[0],
            y=applied[1],
            z=applied[2],
            requested_spacing=self._requested_spacing(profile),
            applied_spacing=self._applied_spacing(profile),
            applied_points=applied_points,
            limit_note=self._budget_limit_note(profile),
        )

    def _requested_spacing(self, profile: dict[str, Any]) -> float:
        spacing = self._profile_float(profile, GENERATION_PROFILE_REQUESTED_SPACING_KEY)
        return spacing if spacing > 0 else float(self._profile_int(profile, GENERATION_PROFILE_REQUESTED_MESH_KEY))

    def _applied_spacing(self, profile: dict[str, Any]) -> float:
        spacing = self._profile_float(profile, GENERATION_PROFILE_APPLIED_SPACING_KEY)
        return spacing if spacing > 0 else float(self._profile_int(profile, GENERATION_PROFILE_APPLIED_MESH_KEY))

    def _applied_resolution(self, profile: dict[str, Any]) -> tuple[int, int, int]:
        return (
            self._profile_int(profile, GENERATION_PROFILE_APPLIED_X_KEY),
            self._profile_int(profile, GENERATION_PROFILE_APPLIED_Y_KEY),
            self._profile_int(profile, GENERATION_PROFILE_APPLIED_Z_KEY),
        )

    def _budget_limit_note(self, profile: dict[str, Any]) -> str:
        budget_limited = self._profile_float(profile, GENERATION_PROFILE_BUDGET_LIMITED_KEY)
        if budget_limited >= GENERATION_PROFILE_BUDGET_LIMITED_THRESHOLD:
            return GENERATION_BUDGET_LIMITED_NOTE
        return GENERATION_EMPTY_STATUS_SUFFIX

    def _profile(self, model: Any) -> dict[str, Any]:
        profile = getattr(model, "profile", {})
        return profile if isinstance(profile, dict) else {}

    def _viewport_note(self, viewport_available: bool) -> str:
        if viewport_available:
            return GENERATION_EMPTY_STATUS_SUFFIX
        return GENERATION_VIEWPORT_UNAVAILABLE_NOTE

    def _profile_float(self, profile: dict[str, Any], key: str) -> float:
        return float(profile.get(key, 0.0))

    def _profile_int(self, profile: dict[str, Any], key: str) -> int:
        return int(round(self._profile_float(profile, key)))

    def _sample_float(self, sample: dict[str, Any], key: str) -> float:
        return float(sample.get(key, 0.0) or 0.0)

    def _sample_percent(self, sample: dict[str, Any], key: str) -> float:
        value = self._sample_float(sample, key)
        if value <= GENERATION_RATIO_PERCENT_THRESHOLD:
            return value * 100.0
        return value

