"""Representative generated-product matrix settings and output destinations."""

from pathlib import Path

OUTPUT_DIRECTORY = Path(__file__).resolve().parents[1] / "artifacts" / "step_quad_matrix"
DEFAULT_SIZE_MM = 2.
CELL_SIZE_MM = 2.
MESH_SPACING_MM = .4
DEFAULT_DENSITY = 30.
MORPHOLOGIES = ("Solid", "Sheet")
MULTICELL_STRUCTURES = ("Gyroid", "S. Primitive", "S. Diamond", "IWP")
DENSITY_CASES = (15., 70.)

