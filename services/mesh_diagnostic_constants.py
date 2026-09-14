"""Limits and locations for persistent geometry investigations."""

from pathlib import Path

MESH_DIAGNOSTIC_DIRECTORY = Path(__file__).resolve().parents[1] / "logs" / "mesh_diagnostics"
MESH_DIAGNOSTIC_SAMPLE_LIMIT = 10
MESH_DIAGNOSTIC_ARRAY_LIMIT = 256
MESH_DIAGNOSTIC_SNAPSHOT_LIMIT_BYTES = 256 * 1024 * 1024
MESH_TRIANGLE_WIDTH = 3
MESH_MANIFOLD_EDGE_INCIDENCE = 2

