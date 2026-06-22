from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import cast

from services.model_entities import GeneratedModel
from services.model_generation_result import generate_model_result
from services.generated_model_npz import save_generated_model_npz


def main(argv: list[str]) -> int:
    """Generate and persist one structured interphase model from CLI arguments."""
    if len(argv) != 3:
        return 2
    input_path = Path(argv[1])
    output_path = Path(argv[2])
    save_generated_model_npz(_generate_model_from_payload(_payload_from_path(input_path)), output_path)
    return 0


def _payload_from_path(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _generate_model_from_payload(payload: dict) -> GeneratedModel:
    result = generate_model_result(
        str(payload["mode"]),
        dict(payload["values"]),
        mesh_pts_override=int(payload["mesh"]),
        point_budget=int(payload["point_budget"]),
        cancel_check=None,
        is_preview=False,
    )
    if not result.is_success:
        raise RuntimeError(f"Region interphase generation failed: {result.error}")
    return cast(GeneratedModel, result.value)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
