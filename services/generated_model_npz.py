from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Union

import numpy as np

from core.analysis import MeshStats
from services.model_entities import GeneratedModel
from services.model_mesh_parts import materialize_model_mesh
from services.solid_volume_constants import SIGNED_FIELD_ATTRIBUTE, SOLID_TRANSFORM_ATTRIBUTE


FIELD_KIND_ARRAY = "array"
FIELD_KIND_NONE = "none"
FIELD_KIND_SCALAR = "scalar"
FIELD_VIEW_FIELD_KEY = "field_view_field"
FIELD_VIEW_LABEL_KEY = "field_view_label"
METADATA_KEY = "metadata"
VISUALIZATION_FIELD_KEY = "visualization_field"
STEP_NATIVE_SOURCE_KEY = "step_native_source"
STEP_NATIVE_PAYLOAD_KEY = "step_native_payload"


def save_generated_model_npz(model: GeneratedModel, path: str | Path) -> None:
    """Persist a generated model as a compressed NPZ payload."""
    vertices, faces = materialize_model_mesh(model)
    np.savez_compressed(
        path,
        vertices=np.asarray(vertices, dtype=np.float32),
        faces=np.asarray(faces, dtype=np.int32),
        stats=_stats_payload(model),
        visualization_field=_field_payload(model.visualization_field)[1],
        field_view_field=_field_payload(getattr(model, FIELD_VIEW_FIELD_KEY, None))[1],
        solid_signed_field=_field_payload(getattr(model, SIGNED_FIELD_ATTRIBUTE, None))[1],
        step_native_payload=_step_native_payload(model),
        metadata=np.asarray(json.dumps(_metadata_payload(model)), dtype=np.str_),
    )


def load_generated_model_npz(path: str | Path) -> GeneratedModel:
    """Load a generated model from a compressed NPZ payload."""
    with np.load(path, allow_pickle=False) as data:
        metadata = json.loads(str(data[METADATA_KEY].item()))
        return _generated_model_from_payload(data, metadata)


def _generated_model_from_payload(data: Any, metadata: dict[str, Any]) -> GeneratedModel:
    stats_values = data["stats"].astype(np.float64, copy=False)
    return GeneratedModel(
        vertices=data["vertices"].astype(np.float32, copy=False),
        faces=data["faces"].astype(np.int32, copy=False),
        stats=_mesh_stats(stats_values),
        thickness_field=float(metadata.get("thickness_field", 0.0)),
        visualization_field=_field_from_payload(data, metadata, VISUALIZATION_FIELD_KEY),
        visualization_label=str(metadata.get("visualization_label", "") or ""),
        title=metadata.get("title", "Interphase"),
        description=metadata.get("description", ""),
        profile=dict(metadata.get("profile", {})),
        **_spatial_metadata(metadata),
        **_render_metadata(data, metadata),
    )


def _metadata_payload(model: GeneratedModel) -> dict[str, Any]:
    return {
        VISUALIZATION_FIELD_KEY: _field_payload(model.visualization_field)[0],
        "visualization_label": model.visualization_label,
        FIELD_VIEW_FIELD_KEY: _field_payload(getattr(model, FIELD_VIEW_FIELD_KEY, None))[0],
        FIELD_VIEW_LABEL_KEY: getattr(model, FIELD_VIEW_LABEL_KEY, None),
        SIGNED_FIELD_ATTRIBUTE: _field_payload(getattr(model, SIGNED_FIELD_ATTRIBUTE, None))[0],
        SOLID_TRANSFORM_ATTRIBUTE: getattr(model, SOLID_TRANSFORM_ATTRIBUTE, None),
        "title": model.title,
        "description": model.description,
        "profile": model.profile,
        **_spatial_payload(model),
        **_debug_payload(model),
        "thickness_field": _thickness_scalar(model),
    }


def _spatial_payload(model: GeneratedModel) -> dict[str, Any]:
    return {
        "grid_min": model.grid_min,
        "grid_max": model.grid_max,
        "grid_shape": model.grid_shape,
    }


def _debug_payload(model: GeneratedModel) -> dict[str, Any]:
    return {
        "debug_label": getattr(model, "debug_label", ""),
        "overlay_info": getattr(model, "overlay_info", None),
        STEP_NATIVE_SOURCE_KEY: _step_native_metadata(model),
    }


def _stats_payload(model: GeneratedModel) -> np.ndarray:
    return np.asarray(
        [model.stats.relative_density, model.stats.porosity, model.stats.solid_volume, model.stats.surface_area],
        dtype=np.float64,
    )


def _step_native_payload(model: GeneratedModel) -> np.ndarray:
    source = getattr(model, STEP_NATIVE_SOURCE_KEY, None)
    if source is None or source.kind != "brep":
        return np.empty(0, dtype=np.uint8)
    return np.frombuffer(bytes.fromhex(str(source.payload)), dtype=np.uint8)


def _step_native_metadata(model: GeneratedModel) -> dict[str, Any] | None:
    source = getattr(model, STEP_NATIVE_SOURCE_KEY, None)
    if source is None or source.kind != "brep":
        return None
    return {"kind": source.kind, "fingerprint": source.fingerprint,
            "export_metadata": source.export_metadata}


def _step_native_source(data: Any, metadata: dict[str, Any]):
    values = metadata.get(STEP_NATIVE_SOURCE_KEY)
    if not isinstance(values, dict) or STEP_NATIVE_PAYLOAD_KEY not in data:
        return None
    from services.step_native_source import StepNativeSource

    payload = data[STEP_NATIVE_PAYLOAD_KEY].astype(np.uint8, copy=False).tobytes().hex()
    return StepNativeSource(str(values["kind"]), payload, str(values["fingerprint"]),
                            values.get("export_metadata"))


def _mesh_stats(stats_values: np.ndarray) -> MeshStats:
    return MeshStats(
        relative_density=_float_value(stats_values[0]),
        porosity=_float_value(stats_values[1]),
        solid_volume=_float_value(stats_values[2]),
        surface_area=_float_value(stats_values[3]),
    )


def _spatial_metadata(metadata: dict[str, Any]) -> dict[str, Any]:
    return {
        "grid_min": _float3(metadata.get("grid_min", (0.0, 0.0, 0.0))),
        "grid_max": _float3(metadata.get("grid_max", (0.0, 0.0, 0.0))),
        "grid_shape": _int3(metadata.get("grid_shape", (1, 1, 1))),
    }


def _render_metadata(data: Any, metadata: dict[str, Any]) -> dict[str, Any]:
    return {
        "debug_label": str(metadata.get("debug_label", "") or ""),
        "overlay_info": metadata.get("overlay_info") if isinstance(metadata.get("overlay_info"), dict) else None,
        FIELD_VIEW_FIELD_KEY: _field_from_payload(data, metadata, FIELD_VIEW_FIELD_KEY),
        FIELD_VIEW_LABEL_KEY: metadata.get(FIELD_VIEW_LABEL_KEY),
        SIGNED_FIELD_ATTRIBUTE: _field_from_payload(data, metadata, SIGNED_FIELD_ATTRIBUTE),
        SOLID_TRANSFORM_ATTRIBUTE: metadata.get(SOLID_TRANSFORM_ATTRIBUTE),
        STEP_NATIVE_SOURCE_KEY: _step_native_source(data, metadata),
    }


def _field_from_payload(data: Any, metadata: dict[str, Any], key: str) -> Union[np.ndarray, float, None]:
    field_kind = str(metadata.get(key, FIELD_KIND_NONE))
    if field_kind == FIELD_KIND_ARRAY and key in data:
        return data[key].astype(np.float32, copy=False)
    if field_kind == FIELD_KIND_SCALAR and key in data:
        return float(data[key][0])
    return None


def _field_payload(field: Any) -> tuple[str, np.ndarray]:
    if field is None:
        return FIELD_KIND_NONE, np.zeros(1, dtype=np.float32)
    if np.isscalar(field):
        return FIELD_KIND_SCALAR, np.asarray([_float_value(field)], dtype=np.float32)
    return FIELD_KIND_ARRAY, np.asarray(field, dtype=np.float32)


def _thickness_scalar(model: GeneratedModel) -> float:
    if np.isscalar(model.thickness_field):
        return _float_value(model.thickness_field)
    return 0.0


def _float3(values: Any) -> tuple[float, float, float]:
    array = np.asarray(values, dtype=float).reshape(-1)
    return (float(array[0]), float(array[1]), float(array[2]))


def _int3(values: Any) -> tuple[int, int, int]:
    array = np.asarray(values, dtype=int).reshape(-1)
    return (int(array[0]), int(array[1]), int(array[2]))


def _float_value(value: Any, default: float = 0.0) -> float:
    try:
        return float(np.asarray(value, dtype=np.float64).reshape(-1)[0])
    except Exception:
        return default

