"""Constants owned by the web engine adapter."""

from constants import (
    MESH_SPACING_MAX_MM,
    MESH_SPACING_MIN_MM,
    MODEL_PREVIEW_POINT_BUDGET,
)

API_PREFIX = "/api/v1"
API_REVISION = 8
CAPABILITIES_PATH = f"{API_PREFIX}/capabilities"
PREVIEWS_PATH = f"{API_PREFIX}/previews"
MODELS_PATH = f"{API_PREFIX}/models"
FUSION_PREVIEWS_PATH = f"{API_PREFIX}/fusion-previews"
FUSION_MODELS_PATH = f"{API_PREFIX}/fusion-models"
EXPORTS_PATH = f"{API_PREFIX}/exports"
HIGH_RESOLUTION_EXPORTS_PATH = f"{API_PREFIX}/high-resolution-exports"
HIGH_RESOLUTION_DOWNLOADS_PATH = f"{API_PREFIX}/high-resolution-downloads"
PROGRESS_PATH = f"{API_PREFIX}/progress"
DEFAULT_HOST = "127.0.0.1"
FIXED_BROWSER_HOST = "localhost"
DEFAULT_PORT = 8765
DEFAULT_POINT_BUDGET = MODEL_PREVIEW_POINT_BUDGET
DEFAULT_MODE = "Normal"
DEFAULT_BOUNDARY = "Cuboid"
DEFAULT_FAMILY = "tpms"
DEFAULT_RADIUS = 0.0
DEFAULT_VORONOI_SEED_COUNT = 24
DEFAULT_RANDOM_SEED = 42
DEFAULT_FOAM_SIGMA = 1.6
DEFAULT_WEIGHT_SCALE = 0.35
DEFAULT_CENTROIDAL_ITERATIONS = 2
TPMS_FAMILY = "tpms"
LATTICE_FAMILY = "lattice"
POROUS_FAMILY = "porous"
TPMS_LABEL = "TPMS"
POROUS_LABEL = "Porous"
FUSION_MODE = "Fusion"
FUSION_AXES = ("X", "Y", "Z")
MIN_CELL_SIZE_MM = 0.2
MAX_CELL_SIZE_MM = 50.0
MIN_DENSITY_PERCENT = 1.0
MAX_DENSITY_PERCENT = 99.0
DIMENSIONS_VALUE_ERROR = "Dimensions must be finite numbers greater than 0."
CELL_SIZE_RANGE_ERROR = (
    f"Cell size is outside the supported preview range. "
    f"Supported range: {MIN_CELL_SIZE_MM:g} to {MAX_CELL_SIZE_MM:g} mm."
)
DENSITY_RANGE_ERROR = (
    f"Density is outside the supported preview range. "
    f"Supported range: {MIN_DENSITY_PERCENT:g} to {MAX_DENSITY_PERCENT:g}%."
)
MESH_SIZE_RANGE_ERROR = (
    f"Mesh size is outside the supported millimeter range. "
    f"Supported range: {MESH_SPACING_MIN_MM:g} to {MESH_SPACING_MAX_MM:g} mm."
)
JSON_CONTENT_TYPE = "application/json; charset=utf-8"
BINARY_MESH_CONTENT_TYPE = "application/vnd.gitterburg.mesh"
NO_STORE_CACHE_CONTROL = "no-store, no-cache, must-revalidate, max-age=0"
NO_CACHE_PRAGMA = "no-cache"
EXPIRED_HTTP_DATE = "0"
STEP_EXPORT_FORMAT = "step"
STEP_EXPORT_FILENAME = "gitterburg-solid.step"
STEP_EXPORT_CONTENT_TYPE = "model/step"
THREE_MF_EXPORT_FORMAT = "3mf"
THREE_MF_EXPORT_FILENAME = "gitterburg-model.3mf"
THREE_MF_EXPORT_CONTENT_TYPE = "model/3mf"
SUPPORTED_SERVER_EXPORT_FORMATS = (STEP_EXPORT_FORMAT, THREE_MF_EXPORT_FORMAT)
MAX_EXPORT_VERTICES = 500_000
MAX_EXPORT_FACES = 1_000_000
BROWSER_SLOW_REQUEST_MS = 250.0
BROWSER_PERFORMANCE_LOG_NAME = "browser_performance.log"
SERVER_TIMING_HEADER = "Server-Timing"
