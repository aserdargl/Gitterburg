from __future__ import annotations

from typing import Any

from .status_message_dialog_constants import (
    STATUS_MESSAGE_EMPTY_PRODUCT,
    STATUS_PRODUCT_CELLS_TEMPLATE,
    STATUS_PRODUCT_DENSITY_TEMPLATE,
    STATUS_PRODUCT_DESCRIPTION_TEMPLATE,
    STATUS_PRODUCT_FACES_TEMPLATE,
    STATUS_PRODUCT_GENERATED_KIND,
    STATUS_PRODUCT_GRID_SEPARATOR,
    STATUS_PRODUCT_GRID_TEMPLATE,
    STATUS_PRODUCT_IMPORTED_KIND,
    STATUS_PRODUCT_MISSING_VALUE,
    STATUS_PRODUCT_NAME_TEMPLATE,
    STATUS_PRODUCT_OUTPUT_TEMPLATE,
    STATUS_PRODUCT_POROSITY_TEMPLATE,
    STATUS_PRODUCT_PREVIEW_KIND,
    STATUS_PRODUCT_SOLID_VOLUME_TEMPLATE,
    STATUS_PRODUCT_SURFACE_AREA_TEMPLATE,
    STATUS_PRODUCT_UNTITLED,
    STATUS_PRODUCT_VERTICES_TEMPLATE,
)


def format_status_product_information(
    model: Any,
    mesh: Any = None,
    visual_preview: bool = False,
) -> str:
    """Return readable properties for the product currently in the workspace."""
    if model is None:
        return _format_mesh_information(mesh)
    lines = _model_identity_lines(model, visual_preview)
    lines.extend(_model_stat_lines(getattr(model, "stats", None)))
    lines.extend(_model_geometry_lines(model))
    return "\n".join(lines)


def _model_identity_lines(model: Any, visual_preview: bool) -> list[str]:
    output_kind = STATUS_PRODUCT_PREVIEW_KIND if visual_preview else STATUS_PRODUCT_GENERATED_KIND
    description = getattr(model, "description", "") or STATUS_PRODUCT_MISSING_VALUE
    return [
        STATUS_PRODUCT_NAME_TEMPLATE.format(value=getattr(model, "title", STATUS_PRODUCT_UNTITLED)),
        STATUS_PRODUCT_OUTPUT_TEMPLATE.format(value=output_kind),
        STATUS_PRODUCT_DESCRIPTION_TEMPLATE.format(value=description),
    ]


def _model_stat_lines(stats: Any) -> list[str]:
    if stats is None:
        return []
    return [
        STATUS_PRODUCT_DENSITY_TEMPLATE.format(value=_percent(stats, "relative_density")),
        STATUS_PRODUCT_POROSITY_TEMPLATE.format(value=_percent(stats, "porosity")),
        STATUS_PRODUCT_SURFACE_AREA_TEMPLATE.format(value=_number(stats, "surface_area")),
        STATUS_PRODUCT_SOLID_VOLUME_TEMPLATE.format(value=_number(stats, "solid_volume")),
    ]


def _model_geometry_lines(model: Any) -> list[str]:
    grid_shape = getattr(model, "grid_shape", ())
    grid_text = STATUS_PRODUCT_GRID_SEPARATOR.join(str(value) for value in grid_shape)
    grid_text = grid_text or STATUS_PRODUCT_MISSING_VALUE
    return [
        STATUS_PRODUCT_GRID_TEMPLATE.format(value=grid_text),
        STATUS_PRODUCT_VERTICES_TEMPLATE.format(value=_length(getattr(model, "vertices", None))),
        STATUS_PRODUCT_FACES_TEMPLATE.format(value=_length(getattr(model, "faces", None))),
    ]


def _format_mesh_information(mesh: Any) -> str:
    if mesh is None:
        return STATUS_MESSAGE_EMPTY_PRODUCT
    return "\n".join([
        STATUS_PRODUCT_NAME_TEMPLATE.format(value=STATUS_PRODUCT_IMPORTED_KIND),
        STATUS_PRODUCT_VERTICES_TEMPLATE.format(value=int(getattr(mesh, "n_points", 0))),
        STATUS_PRODUCT_CELLS_TEMPLATE.format(value=int(getattr(mesh, "n_cells", 0))),
    ])


def _percent(source: Any, name: str) -> str:
    return f"{float(getattr(source, name, 0.0)) * 100.0:.2f}%"


def _number(source: Any, name: str) -> str:
    return f"{float(getattr(source, name, 0.0)):,.4f}"


def _length(value: Any) -> int:
    return len(value) if value is not None else 0
