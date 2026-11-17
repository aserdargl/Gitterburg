"""Nine-specimen morph comparison export with per-mesh validation metadata."""

import csv
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np

from services.binary_stl_constants import BINARY_STL_TRIANGLE_DTYPE
from services.disk_mesh_validation import DiskMeshValidator, TOPOLOGY_BATCH_ROWS
from services.export_stl import export_model_stl
from services.mesh_chunk import MeshChunk
from services.model_service_fields import _raise_if_cancelled
from services.tpms_morph_field import VARIANTS, REFERENCE_VARIANTS
from services.tpms_morph_mesh import generate_morph
from services.work_directory import temporary_work_directory


def _verify_export(path, dimensions, expected_volume, cancel_check):
    """Check the written STL in bounded batches, including seams across batches."""
    with temporary_work_directory(prefix="gitterburg-morph-export-check-") as directory:
        with DiskMeshValidator(directory, dimensions, cancel_check) as validator:
            with path.open("rb") as stream:
                header = stream.read(84)
                if len(header) != 84:
                    raise ValueError(f"Export verification failed: {path}")
                count = int.from_bytes(header[80:], "little")
                if path.stat().st_size != 84 + count * BINARY_STL_TRIANGLE_DTYPE.itemsize:
                    raise ValueError(f"Export verification failed: {path}")
                for start in range(0, count, TOPOLOGY_BATCH_ROWS):
                    _raise_if_cancelled(cancel_check)
                    records = np.fromfile(stream, BINARY_STL_TRIANGLE_DTYPE,
                                          count=min(TOPOLOGY_BATCH_ROWS, count - start))
                    vertices = np.stack([records[name] for name in ("v1", "v2", "v3")], axis=1).reshape(-1, 3)
                    faces = np.arange(len(vertices), dtype=np.int32).reshape(-1, 3)
                    validator.append(MeshChunk(vertices, faces))
            quality = validator.finish()
            if not quality["valid"] or abs(validator.volume - expected_volume) > max(expected_volume * 1e-5, 1e-6):
                raise ValueError(f"Export verification failed: {path}")


def export_morph_batch(parameters, directory, cancel_check=None, progress=None, *, include_references=False):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    if any(directory.iterdir()):
        raise ValueError("Choose an empty output folder for the morph comparison.")
    rows = []
    variants = (*VARIANTS, *REFERENCE_VARIANTS) if include_references else VARIANTS
    for variant in variants:
        for cells in (2, 3, 4):
            p = replace(parameters, dimensions=(30., 30., 30.), cell=30 / cells, cell_2=30 / cells, variant=variant)
            if progress:
                progress(f"{variant}, {cells} x {cells} x {cells}")
            model = generate_morph(p, cancel_check)
            name = (f"TPMS_Morph_{variant}_N{cells}_L{p.cell:g}_A{round(p.amplitude * 100):03d}"
                    f"_Rho{round(p.target * 100):03d}.stl")
            output = directory / name
            if output.exists():
                raise ValueError(f"Output already exists: {output}. Choose an empty folder.")
            temporary = output.with_suffix(".stl.part")
            try:
                _raise_if_cancelled(cancel_check)
                export_model_stl(str(temporary), model, cancel_check)
                _verify_export(temporary, p.dimensions, model.stats.solid_volume, cancel_check)
                _raise_if_cancelled(cancel_check)
                temporary.replace(output)
            finally:
                temporary.unlink(missing_ok=True)
                chunks = getattr(model, "mesh_chunks", ())
                if hasattr(chunks, "close"):
                    chunks.close()
            rows.append({**asdict(p), "filename": name, "cells_per_axis": (cells,) * 3,
                         "actual_density": model.stats.relative_density,
                         "density_error": model.profile["morph_density_error"],
                         "sheet_thickness_mm": model.thickness_field,
                         "surface_area": model.stats.surface_area, "solid_volume": model.stats.solid_volume,
                         "triangle_count": model.profile.get("morph_triangle_count", len(model.faces)),
                         **model.profile["morph_quality"]})
            # Save completed results even if a later specimen fails or is cancelled.
            with (directory / "morph_comparison.csv").open("w", newline="", encoding="utf-8") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
    return rows
