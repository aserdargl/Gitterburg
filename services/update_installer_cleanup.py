from __future__ import annotations

from pathlib import Path

from services.update_service_constants import UPDATE_INSTALLER_CLEANUP_PATTERNS


def cleanup_previous_installers(current_path: Path) -> int:
    """Remove old downloaded setup files while keeping the current installer."""
    removed_count = 0
    for path in _installer_cleanup_candidates(current_path):
        if _remove_file(path):
            removed_count += 1
    return removed_count


def _installer_cleanup_candidates(current_path: Path) -> list[Path]:
    current = current_path.resolve()
    candidates: list[Path] = []
    for pattern in UPDATE_INSTALLER_CLEANUP_PATTERNS:
        candidates.extend(path for path in current.parent.glob(pattern) if path.resolve() != current)
    return candidates


def _remove_file(path: Path) -> bool:
    try:
        path.unlink()
    except OSError:
        return False
    return True

