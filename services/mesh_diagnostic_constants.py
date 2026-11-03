"""Limits and locations for persistent geometry investigations."""

from services.app_data_paths import diagnostic_log_dir

MESH_DIAGNOSTIC_DIRECTORY = diagnostic_log_dir() / "mesh_diagnostics"
MESH_DIAGNOSTIC_SAMPLE_LIMIT = 10
MESH_DIAGNOSTIC_ARRAY_LIMIT = 256
MESH_DIAGNOSTIC_SNAPSHOT_LIMIT_BYTES = 256 * 1024 * 1024
MESH_TRIANGLE_WIDTH = 3
MESH_MANIFOLD_EDGE_INCIDENCE = 2

