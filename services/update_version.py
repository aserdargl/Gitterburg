from __future__ import annotations

import re


def version_key(value: str) -> tuple[int, ...]:
    """Return a comparable numeric key for a version string."""
    parts = re.findall(r"\d+", value or "")
    return tuple(int(part) for part in parts) if parts else (0,)


def is_newer_version(candidate: str, current: str) -> bool:
    """Return whether candidate is newer than current."""
    candidate_key = version_key(candidate)
    current_key = version_key(current)
    length = max(len(candidate_key), len(current_key))
    return _pad(candidate_key, length) > _pad(current_key, length)


def _pad(value: tuple[int, ...], length: int) -> tuple[int, ...]:
    return value + (0,) * (length - len(value))

