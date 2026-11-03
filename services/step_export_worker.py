"""Isolated Open CASCADE worker; never creates application windows."""

import sys
import json
from functools import partial
from pathlib import Path

import numpy as np

from services.step_export_progress import write_step_status
from services.step_geometry_constants import STEP_OPTIONS_FILE, STEP_REPORT_FILE, STEP_ALLOW_OPEN_KEY, STEP_REQUIRE_NATIVE_KEY
from services.step_solid_export_constants import (
    STEP_STAGE_COMPLETE, STEP_WORKER_VERTICES, STEP_WORKER_FACES,
)


def main(arguments: list[str]) -> int:
    """Convert staged arrays, reporting kernel failures at the process boundary."""
    directory, output = Path(arguments[1]), Path(arguments[2])
    try:
        _export(directory, output)
        write_step_status(directory, STEP_STAGE_COMPLETE)
        return 0
    except Exception as error:
        write_step_status(directory, "", f"{type(error).__name__}: {error}")
        return 1


def _export(directory: Path, output: Path) -> None:
    from services.step_solid_kernel import export_step_solid

    vertices = np.load(directory / STEP_WORKER_VERTICES, allow_pickle=False)
    faces = np.load(directory / STEP_WORKER_FACES, allow_pickle=False)
    options_path = directory / STEP_OPTIONS_FILE
    options = json.loads(options_path.read_text(encoding="utf-8")) if options_path.exists() else {}
    if options.get(STEP_REQUIRE_NATIVE_KEY) and "native_kind" not in options:
        raise ValueError("Direct STEP export requires native CAD geometry.")
    if "native_kind" in options:
        return _export_native(directory, output, options)
    report = export_step_solid(output, vertices, faces, lambda message: write_step_status(directory, message),
                               allow_open=options.get(STEP_ALLOW_OPEN_KEY, False))
    (directory / STEP_REPORT_FILE).write_text(json.dumps(report), encoding="utf-8")


def _export_native(directory, output, options):
    from services.step_native_kernel import native_step_shape
    from services.step_solid_kernel import export_independent_step, export_native_step

    shape = native_step_shape(options["native_kind"], options["native_payload"])
    progress = partial(write_step_status, directory)
    try:
        report = export_native_step(output, shape, progress, options.get("native_metadata"))
    except Exception as error:
        if options.get(STEP_REQUIRE_NATIVE_KEY):
            raise
        vertices = np.load(directory / STEP_WORKER_VERTICES, allow_pickle=False)
        faces = np.load(directory / STEP_WORKER_FACES, allow_pickle=False)
        report = export_independent_step(output, vertices, faces, progress, str(error))
    (directory / STEP_REPORT_FILE).write_text(json.dumps(report), encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
