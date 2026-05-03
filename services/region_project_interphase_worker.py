from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

from services.model_service import generate_model


def _field_payload(field: Any) -> tuple[str, np.ndarray]:
    if field is None:
        return "none", np.zeros(1, dtype=np.float32)
    if np.isscalar(field):
        return "scalar", np.asarray([float(field)], dtype=np.float32)
    return "array", np.asarray(field, dtype=np.float32)


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        return 2
    input_path = Path(argv[1])
    output_path = Path(argv[2])
    payload = json.loads(input_path.read_text(encoding="utf-8"))
    model = generate_model(
        str(payload["mode"]),
        dict(payload["values"]),
        mesh_pts_override=int(payload["mesh"]),
        point_budget=int(payload["point_budget"]),
    )
    field_kind, field_values = _field_payload(model.visualization_field)
    metadata = {
        "visualization_field": field_kind,
        "visualization_label": model.visualization_label,
        "title": model.title,
        "description": model.description,
        "profile": model.profile,
        "grid_min": model.grid_min,
        "grid_max": model.grid_max,
        "grid_shape": model.grid_shape,
        "thickness_field": float(model.thickness_field) if np.isscalar(model.thickness_field) else 0.0,
    }
    np.savez_compressed(
        output_path,
        vertices=np.asarray(model.vertices, dtype=np.float32),
        faces=np.asarray(model.faces, dtype=np.int32),
        stats=np.asarray(
            [
                model.stats.relative_density,
                model.stats.porosity,
                model.stats.solid_volume,
                model.stats.surface_area,
            ],
            dtype=np.float64,
        ),
        visualization_field=field_values,
        metadata=np.asarray(json.dumps(metadata), dtype=np.str_),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
