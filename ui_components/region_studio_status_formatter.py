from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ui_components.region_studio_status_constants import (
    REGION_STUDIO_DEFAULT_WARNING_NAME,
    REGION_STUDIO_DEFAULT_WARNING_REASON,
    REGION_STUDIO_DEFAULT_WARNING_RECOMMENDATION,
    REGION_STUDIO_STATUS_EN_TEMPLATE,
    REGION_STUDIO_STATUS_NO_STATS_TEMPLATE,
    REGION_STUDIO_STATUS_TR_TEMPLATE,
    REGION_STUDIO_WARNING_APPLIED_TEMPLATE,
    REGION_STUDIO_WARNING_INTRO,
    REGION_STUDIO_WARNING_POROUS_TEMPLATE,
    REGION_STUDIO_WARNING_REASON_TEMPLATE,
    REGION_STUDIO_WARNING_RECOMMENDATION_TEMPLATE,
    REGION_STUDIO_WARNING_TITLE,
)


@dataclass(frozen=True)
class RegionStudioWarningMessage:
    """Warning dialog payload for Region Studio generation."""

    title: str
    body: str


class RegionStudioStatusFormatter:
    """Formats Region Studio status and generation warning text."""

    def model_status(self, prefix: str, model: object, language: str, resolution_summary: str) -> str:
        """Return status text for a generated Region Studio model."""
        stats = getattr(model, "stats", None)
        faces = len(getattr(model, "faces", []))
        if stats is None:
            return REGION_STUDIO_STATUS_NO_STATS_TEMPLATE.format(
                prefix=prefix, faces=faces, resolution_summary=resolution_summary
            )
        template = REGION_STUDIO_STATUS_TR_TEMPLATE if language == "TR" else REGION_STUDIO_STATUS_EN_TEMPLATE
        return self._stats_status(template, prefix, stats, faces, resolution_summary)

    def warning_message(self, model: object) -> RegionStudioWarningMessage | None:
        """Return a warning message payload when a generated model has warnings."""
        warnings = self._warnings(model)
        if not warnings:
            return None
        lines = [REGION_STUDIO_WARNING_INTRO]
        for warning in warnings:
            lines.extend(self._warning_lines(warning))
        return RegionStudioWarningMessage(REGION_STUDIO_WARNING_TITLE, "\n".join(lines))

    def _stats_status(self, template: str, prefix: str, stats: object, faces: int, resolution_summary: str) -> str:
        return template.format(
            prefix=prefix,
            surface_area=stats.surface_area,
            solid_volume=stats.solid_volume,
            volume_fraction=stats.relative_density,
            density=stats.relative_density * 100,
            porosity=stats.porosity * 100,
            faces=faces,
            resolution_summary=resolution_summary,
        )

    def _warnings(self, model: object) -> list[dict[str, Any]]:
        overlay = getattr(model, "overlay_info", None)
        warnings = overlay.get("warnings", []) if isinstance(overlay, dict) else []
        return warnings if isinstance(warnings, list) else []

    def _warning_lines(self, warning: dict[str, Any]) -> list[str]:
        lines = ["", str(warning.get("name", REGION_STUDIO_DEFAULT_WARNING_NAME))]
        lines.append(self._warning_reason(warning))
        lines.append(self._warning_applied(warning))
        if "grid_size" in warning:
            lines.append(self._warning_porous(warning))
        lines.append(self._warning_recommendation(warning))
        return lines

    def _warning_reason(self, warning: dict[str, Any]) -> str:
        return REGION_STUDIO_WARNING_REASON_TEMPLATE.format(
            reason=warning.get("reason", REGION_STUDIO_DEFAULT_WARNING_REASON)
        )

    def _warning_applied(self, warning: dict[str, Any]) -> str:
        return REGION_STUDIO_WARNING_APPLIED_TEMPLATE.format(
            requested_mesh=warning.get("requested_mesh"),
            applied_mesh=warning.get("applied_mesh"),
            requested_point_budget=warning.get("requested_point_budget"),
            applied_point_budget=warning.get("applied_point_budget"),
        )

    def _warning_porous(self, warning: dict[str, Any]) -> str:
        return REGION_STUDIO_WARNING_POROUS_TEMPLATE.format(
            grid_size=warning.get("grid_size"),
            seed_count=warning.get("seed_count"),
            iterations=warning.get("centroidal_iterations"),
        )

    def _warning_recommendation(self, warning: dict[str, Any]) -> str:
        return REGION_STUDIO_WARNING_RECOMMENDATION_TEMPLATE.format(
            recommendation=warning.get("recommendation", REGION_STUDIO_DEFAULT_WARNING_RECOMMENDATION)
        )
