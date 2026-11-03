"""Factories for Texture Studio operation metadata."""

from __future__ import annotations

from .operation_descriptor import TextureOperationDescriptor


def build_texture_apply_descriptor(
    operation: str,
    options: dict,
    settings: dict,
) -> TextureOperationDescriptor:
    """Build editable metadata for one full-quality Texture Apply."""
    effect = options.get("texture_type", options.get("shape", "surface"))
    detail = "Equation" if operation == "equation" else str(effect).replace("_", " ").title()
    title = f"{operation.title()} · {detail}"
    return TextureOperationDescriptor("texture", title, operation, dict(options), dict(settings))


def build_baked_operation_descriptor(kind: str, title: str) -> TextureOperationDescriptor:
    """Build metadata for a baked operation that supports delete and undo."""
    return TextureOperationDescriptor(kind, title, editable=False)


def build_remesh_operation_descriptor(resolution: float) -> TextureOperationDescriptor:
    """Build editable metadata for one adaptive selected-surface remesh."""
    title = f"Adaptive Mesh · {resolution:g} mm"
    return TextureOperationDescriptor("remesh", title, settings={"resolution": resolution})
