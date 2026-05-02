from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from services.export_stl import export_binary_stl
from services.import_geometry import load_imported_geometry
from services.model_service import generate_model
from services.region_project import export_region_project, load_region_project


def _mesh_extents(path: str) -> tuple[np.ndarray, np.ndarray]:
    imported = load_imported_geometry(path)
    bounds = np.array(imported.mesh.bounds, dtype=float)
    mins = np.array([bounds[0], bounds[2], bounds[4]], dtype=float)
    maxs = np.array([bounds[1], bounds[3], bounds[5]], dtype=float)
    extents = np.maximum(maxs - mins, 1e-6)
    return mins, extents


def _build_values(args: argparse.Namespace) -> dict:
    mins, extents = _mesh_extents(args.input)
    imported_geometry = load_imported_geometry(args.input)
    return {
        "length": float(extents[0]),
        "width": float(extents[1]),
        "height": float(extents[2]),
        "mesh": int(args.mesh),
        "cell": float(args.cell),
        "density": float(args.density),
        "tpms": args.structure,
        "boundary": imported_geometry.name,
        "radius": 1.0,
        "lattice_family": args.family,
        "imported_geometry": imported_geometry,
        "sandwich_enabled": False,
        "_origin": mins.tolist(),
    }


def generate_lattice(input_path: str, output_path: str, args: argparse.Namespace) -> dict:
    values = _build_values(args)
    model = generate_model(
        "Normal",
        values,
        mesh_pts_override=int(args.mesh),
        point_budget=args.point_budget,
    )
    origin = np.asarray(values["_origin"], dtype=np.float32)
    vertices = np.asarray(model.vertices, dtype=np.float32) + origin
    export_binary_stl(output_path, vertices, model.faces, solid_name="ALD SolidWorks Lattice")
    return {
        "input": str(Path(input_path).resolve()),
        "output": str(Path(output_path).resolve()),
        "family": args.family,
        "structure": args.structure,
        "cell": float(args.cell),
        "density": float(args.density),
        "mesh": int(args.mesh),
        "vertices": int(len(model.vertices)),
        "faces": int(len(model.faces)),
        "grid_shape": list(model.grid_shape),
        "profile": model.profile,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate an ALD TPMS/lattice STL inside a SolidWorks-exported region body."
    )
    parser.add_argument("--input", help="Input region body, usually STL exported from SolidWorks.")
    parser.add_argument("--project", help="Region project JSON with multiple SolidWorks bodies and recipes.")
    parser.add_argument("--output", required=True, help="Output lattice STL path.")
    parser.add_argument("--family", choices=["tpms", "lattice", "auxetic"], default="tpms")
    parser.add_argument("--structure", default="Gyroid", help="Structure name, for example Gyroid.")
    parser.add_argument("--cell", type=float, default=5.0, help="Unit cell size in model units.")
    parser.add_argument("--density", type=float, default=30.0, help="Relative density percentage.")
    parser.add_argument("--mesh", type=int, default=80, help="Sampling points per base axis.")
    parser.add_argument("--point-budget", type=int, default=1_200_000)
    parser.add_argument("--json", action="store_true", help="Print machine-readable result JSON.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.project:
        result = export_region_project(load_region_project(args.project), args.output, preview=False)
    else:
        if not args.input:
            raise SystemExit("--input is required unless --project is used.")
        result = generate_lattice(args.input, args.output, args)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"Generated {result['faces']} faces: {result['output']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
