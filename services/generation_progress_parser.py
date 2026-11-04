from __future__ import annotations

import re

from services.generation_progress_constants import (
    GENERATION_PROGRESS_START_PERCENT,
    GENERATION_STAGE_PERCENTAGES,
    STREAM_EXPORT_PROGRESS_RANGE,
    STREAM_FINALIZATION_PERCENT,
    STREAM_GRADIENT_PROGRESS_RANGE,
    STREAM_MESH_PROGRESS_RANGE,
    STREAM_STAGE_DISPLAY_NAMES,
    STREAM_THRESHOLD_REDUCTION_PERCENT,
    STREAM_THRESHOLD_PROGRESS_RANGE,
    STREAM_THICKNESS_ESTIMATE_PERCENT,
)

_PARTITION_STAGE_PATTERN = re.compile(r"^(.*) (\d+)/(\d+)$")
# Longest names first so "stream threshold reduction" wins over shorter prefixes.
_STREAM_STAGE_PATTERN = re.compile(
    "|".join(re.escape(name) for name in sorted(STREAM_STAGE_DISPLAY_NAMES, key=len, reverse=True)),
    re.IGNORECASE,
)


def generation_stage_display_text(stage: str) -> str:
    """Return the user-facing wording of a stage, keeping any prefix and block counter."""
    return _STREAM_STAGE_PATTERN.sub(
        lambda match: STREAM_STAGE_DISPLAY_NAMES[match.group(0).lower()], str(stage or ""),
    )


def generation_stage_percent(stage: str) -> int:
    """Return the real pipeline percentage represented by a stage."""
    normalized = str(stage or "").strip().lower()
    if normalized == "stream finalization":
        return STREAM_FINALIZATION_PERCENT
    if normalized == "stream threshold reduction":
        return STREAM_THRESHOLD_REDUCTION_PERCENT
    if normalized == "stream thickness estimate":
        return STREAM_THICKNESS_ESTIMATE_PERCENT
    partition = _partition_progress(normalized)
    return partition if partition is not None else GENERATION_STAGE_PERCENTAGES.get(
        normalized, GENERATION_PROGRESS_START_PERCENT,
    )


def _partition_progress(stage: str) -> int | None:
    match = _PARTITION_STAGE_PATTERN.match(stage)
    if match is None:
        return None
    progress_range = _partition_range(match.group(1))
    if progress_range is None:
        return None
    return _scaled_partition_percent(
        int(match.group(2)), int(match.group(3)), progress_range,
    )


def _partition_range(prefix: str) -> tuple[int, int] | None:
    ranges = {
        "stream gradient brick": STREAM_GRADIENT_PROGRESS_RANGE,
        "stream threshold brick": STREAM_THRESHOLD_PROGRESS_RANGE,
        "stream mesh brick": STREAM_MESH_PROGRESS_RANGE,
        "stream export brick": STREAM_EXPORT_PROGRESS_RANGE,
    }
    return ranges.get(prefix)


def _scaled_partition_percent(
    completed: int,
    total: int,
    progress_range: tuple[int, int],
) -> int:
    ratio = min(max(completed / max(total, 1), 0.0), 1.0)
    start, end = progress_range
    return int(round(start + ratio * (end - start)))
