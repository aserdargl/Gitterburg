from __future__ import annotations

from pathlib import Path

from services.lattice_export_filename_constants import INVALID_EXPORT_FILENAME_CHARACTERS


def build_lattice_export_filename(lattice_name: str, fallback: str) -> str:
    """Return a filesystem-safe export filename based on the lattice name."""
    name = str(lattice_name).partition("|")[0].strip()
    safe_name = _sanitize_export_name(name)
    if not safe_name:
        return fallback
    return f"{safe_name}{Path(fallback).suffix}"


def _sanitize_export_name(name: str) -> str:
    normalized = " ".join(name.split()).strip(". ")
    for character in INVALID_EXPORT_FILENAME_CHARACTERS:
        normalized = normalized.replace(character, "_")
    return normalized.strip(". ")
