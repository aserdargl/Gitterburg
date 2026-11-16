from __future__ import annotations

import json
import sys
from pathlib import Path

from services.region_project import (
    generate_region_project,
    region_project_from_dict,
    save_generated_model_npz,
)


def main(argv: list[str]) -> int:
    try:
        return _run(argv)
    except Exception as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


def _run(argv: list[str]) -> int:
    if len(argv) != 3:
        return 2
    input_path = Path(argv[1])
    output_path = Path(argv[2])
    payload = json.loads(input_path.read_text(encoding="utf-8"))
    project = region_project_from_dict(dict(payload["project"]))
    preview = bool(payload.get("preview", False))
    force_large_grid = bool(payload.get("force_large_grid", False))
    from services.progressive_generation import progressive_generation
    from services.process_mesh_progress import ProcessMeshReporter
    from services.streamed_generation_settings import set_streamed_generation_enabled

    chunked = bool(payload.get("chunked_generation", False))
    set_streamed_generation_enabled(chunked)
    reporter = ProcessMeshReporter(output_path.parent, sys.stdout) if chunked else None
    with progressive_generation({}, reporter, enabled=chunked):
        model = generate_region_project(project, preview=preview, force_large_grid=force_large_grid)
    _attach_requested_brep(model, payload)
    save_generated_model_npz(model, output_path)
    return 0


def _attach_requested_brep(model, payload):
    if not payload.get("brep_requested"):
        return
    from services.generated_brep import attach_generated_brep

    result = attach_generated_brep(model, "Region Studio uses assembled mesh-derived B-Rep.")
    if not result.is_success:
        raise ValueError(result.error)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
