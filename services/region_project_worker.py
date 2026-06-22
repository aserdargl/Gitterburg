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
    if len(argv) != 3:
        return 2
    input_path = Path(argv[1])
    output_path = Path(argv[2])
    payload = json.loads(input_path.read_text(encoding="utf-8"))
    project = region_project_from_dict(dict(payload["project"]))
    preview = bool(payload.get("preview", False))
    model = generate_region_project(project, preview=preview)
    save_generated_model_npz(model, output_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
