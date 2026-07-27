from __future__ import annotations

from services.result import Result


def tetrahedral_section_edges(
    volume_mesh: object,
    normal: tuple[float, float, float],
    origin: tuple[float, float, float],
) -> Result[object]:
    """Build the visible intersection edges of tetrahedra crossing a section plane."""
    if int(getattr(volume_mesh, "n_cells", 0) or 0) <= 0:
        return Result.fail("Tetrahedral section requires volume cells.")
    try:
        section = volume_mesh.slice(normal=normal, origin=origin)
        return Result.ok(section.extract_all_edges().clean())
    except Exception as exc:
        return Result.fail(f"Tetrahedral section edge generation failed: {exc}")

