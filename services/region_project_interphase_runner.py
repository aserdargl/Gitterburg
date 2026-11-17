from __future__ import annotations

import json
import logging
import subprocess
import sys
from services.work_directory import temporary_work_directory
from pathlib import Path
from typing import Any

from services.generated_model_npz import load_generated_model_npz
from services.model_entities import GeneratedModel
from services.region_project_domain import STRUCTURED_INTERPHASE_WORKER_TIMEOUT_SEC


INTERPHASE_INPUT_FILENAME = "input.json"
INTERPHASE_OUTPUT_FILENAME = "output.npz"
INTERPHASE_TEMP_PREFIX = "gitterburg-interphase-"
INTERPHASE_WORKER_FLAG = "--interphase-worker"
INTERPHASE_WORKER_MODULE = "services.region_project_interphase_worker"

_log = logging.getLogger(__name__)


def run_structured_interphase_worker(
    mode: str,
    values: dict[str, Any],
    mesh: int,
    point_budget: int,
) -> GeneratedModel | None:
    """Run the isolated structured-interphase worker and load its model output."""
    try:
        with temporary_work_directory(prefix=INTERPHASE_TEMP_PREFIX) as tmp:
            return _run_worker_in_directory(Path(tmp), _payload(mode, values, mesh, point_budget))
    except Exception as exc:
        _log.warning("Structured interphase worker could not run: %s", exc)
        return None


def _run_worker_in_directory(work_dir: Path, payload: dict[str, Any]) -> GeneratedModel | None:
    input_path = work_dir / INTERPHASE_INPUT_FILENAME
    output_path = work_dir / INTERPHASE_OUTPUT_FILENAME
    input_path.write_text(json.dumps(payload), encoding="utf-8")
    result = _run_command(_worker_command(input_path, output_path), _project_root())
    if _worker_failed(result, output_path):
        _log.warning("Structured interphase worker failed: %s %s", result.returncode, result.stderr[-1000:])
        return None
    return load_generated_model_npz(output_path)


def _payload(mode: str, values: dict[str, Any], mesh: int, point_budget: int) -> dict[str, Any]:
    from services.streamed_generation_settings import streamed_generation_requested
    from services.model_service_constants import STREAMED_GENERATION_REQUESTED_KEY

    values = {**values, STREAMED_GENERATION_REQUESTED_KEY: streamed_generation_requested(values)}
    return {"mode": mode, "values": values, "mesh": mesh, "point_budget": point_budget}


def _worker_command(input_path: Path, output_path: Path) -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, INTERPHASE_WORKER_FLAG, str(input_path), str(output_path)]
    return [sys.executable, "-m", INTERPHASE_WORKER_MODULE, str(input_path), str(output_path)]


def _run_command(command: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=str(cwd),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=STRUCTURED_INTERPHASE_WORKER_TIMEOUT_SEC,
        check=False,
    )


def _worker_failed(result: subprocess.CompletedProcess[str], output_path: Path) -> bool:
    return result.returncode != 0 or not output_path.exists()


def _project_root() -> Path:
    return Path(__file__).resolve().parents[1]
