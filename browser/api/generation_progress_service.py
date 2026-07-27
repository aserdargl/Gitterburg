from __future__ import annotations

import re
from collections.abc import Callable

from browser.api.generation_progress_constants import (
    SPINODAL_BASE,
    SPINODAL_ITERATION_PREFIX,
    SPINODAL_SPAN,
    STAGE_PROGRESS,
    STREAM_MESH_BASE,
    STREAM_MESH_PREFIX,
    STREAM_MESH_SPAN,
    STREAM_THRESHOLD_BASE,
    STREAM_THRESHOLD_PREFIX,
    STREAM_THRESHOLD_SPAN,
    UNKNOWN_STAGE_DESCRIPTION,
    UNKNOWN_STAGE_PERCENT,
)


class GenerationProgressService:
    """Translate production-engine stages into browser progress snapshots."""

    def __init__(self, stage_provider: Callable[[], str]) -> None:
        self._stage_provider = stage_provider

    def get(self) -> dict[str, object]:
        """Return the current real generation stage and derived milestone percentage."""
        stage = str(self._stage_provider() or "").strip()
        percent, description = progress_details(stage)
        return {"stage": stage, "percent": percent, "description": description}


def progress_details(stage: str) -> tuple[int, str]:
    """Map a reported engine stage to its truthful milestone percentage."""
    normalized = stage.lower().split("|")[-1].strip()
    ratio = _ratio_progress(normalized)
    if ratio is not None:
        return ratio
    for key, progress in STAGE_PROGRESS.items():
        if key in normalized:
            return progress
    return UNKNOWN_STAGE_PERCENT, UNKNOWN_STAGE_DESCRIPTION


def _ratio_progress(stage: str) -> tuple[int, str] | None:
    match = re.search(r"(\d+)/(\d+)", stage)
    if match is None:
        return None
    current, total = int(match.group(1)), max(int(match.group(2)), 1)
    if STREAM_THRESHOLD_PREFIX in stage:
        return _scaled(current, total, STREAM_THRESHOLD_BASE, STREAM_THRESHOLD_SPAN, "Sampling threshold")
    if STREAM_MESH_PREFIX in stage:
        return _scaled(current, total, STREAM_MESH_BASE, STREAM_MESH_SPAN, "Extracting streamed mesh")
    if SPINODAL_ITERATION_PREFIX in stage:
        return _scaled(current, total, SPINODAL_BASE, SPINODAL_SPAN, "Running Cahn-Hilliard iteration")
    return None


def _scaled(current: int, total: int, base: int, span: int, description: str) -> tuple[int, str]:
    percent = base + round(span * min(max(current, 0), total) / total)
    return percent, f"{description} {current}/{total}"

