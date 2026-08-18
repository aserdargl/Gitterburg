REGION_RENDER_COLORS = [
    "#E53935",
    "#1E88E5",
    "#43A047",
    "#FDD835",
    "#8E24AA",
    "#FB8C00",
    "#00ACC1",
    "#3949AB",
]

SURFACE_MESH_EDGE_COLOR = "#1F2937"
SURFACE_MESH_EDGE_OPACITY = 100
SURFACE_MESH_EDGE_LINE_WIDTH = 0.7
MATERIAL_OPACITY_MIN = 0
MATERIAL_OPACITY_MAX = 100
MATERIAL_OPACITY_DEFAULT = 100
TETRA_SECTION_EDGE_COLOR = "#183B56"
TETRA_SECTION_EDGE_LINE_WIDTH = 1.1
TETRA_SECTION_EDGE_OPACITY = 0.9
TETRA_VOLUME_DEFAULT_COLOR = "#C62828"
SURFACE_MESH_EDGE_COLOR_SWATCHES = (
    "#111827",
    "#334155",
    "#64748B",
    "#FFFFFF",
    "#DC2626",
    "#2563EB",
    "#16A34A",
    "#D97706",
)

MAIN_VIEWPORT_BACKGROUND_RGB = (0.965, 0.972, 0.965)

LIGHTING_SLIDER_MIN = 0
LIGHTING_SLIDER_MAX = 200
LIGHTING_SLIDER_DEFAULT = 100
MAIN_RENDER_AMBIENT_BASE = 0.58
MAIN_RENDER_DIFFUSE_BASE = 0.58
MAIN_RENDER_SPECULAR_BASE = 0.02
MAIN_RENDER_SPECULAR_POWER = 6
MAIN_RENDER_LIGHTING_MAX_COEFFICIENT = 1.0
PREVIEW_LIGHT_DISTANCE = 6.0
PREVIEW_LIGHT_FOCAL_POINT = (0.0, 0.0, 0.0)
PREVIEW_KEY_LIGHT_COLOR = "white"
PREVIEW_LIGHT_BASE_INTENSITIES = (1.35, 0.62, 0.42, 0.28)
PREVIEW_FILL_OPPOSING_XY_FACTOR = -0.6
PREVIEW_FILL_OPPOSING_Z_FACTOR = 0.4
PREVIEW_FILL_SIDE_FACTOR = 0.4
PREVIEW_FILL_SIDE_Z_FACTOR = -0.3
PREVIEW_BACK_LIGHT_Z_FACTOR = -0.5
PREVIEW_FILL_LIGHT_COLORS = (
    (1.0, 1.0, 1.0),
    (0.92, 0.96, 1.0),
    (1.0, 0.98, 0.95),
)

SCALAR_BAR_FONT_OPTIONS = (
    ("times", "Times New Roman", ("times.ttf", "timesnewroman.ttf")),
    ("cambria", "Cambria", ("cambria.ttc", "cambria.ttf")),
    ("calibri", "Calibri", ("calibri.ttf",)),
    ("arial", "Arial", ("arial.ttf",)),
    ("segoe", "Segoe UI", ("segoeui.ttf",)),
    ("georgia", "Georgia", ("georgia.ttf",)),
    ("garamond", "Garamond", ("gara.ttf", "garamond.ttf")),
    ("palatino", "Palatino Linotype", ("pala.ttf", "palatino.ttf")),
    ("courier", "Courier New", ("cour.ttf", "courier.ttf")),
    ("consolas", "Consolas", ("consola.ttf",)),
)
SCALAR_BAR_FONT_SIZE_MIN = 8
SCALAR_BAR_FONT_SIZE_MAX = 16
SCALAR_BAR_FONT_SIZE_OPTIONS = tuple(range(SCALAR_BAR_FONT_SIZE_MIN, SCALAR_BAR_FONT_SIZE_MAX + 1))

SCALAR_BAR_TEXT_COLORS = (
    ("charcoal", "Charcoal", "#2A2A2A"),
    ("black", "Black", "#000000"),
    ("slate", "Slate", "#334155"),
    ("navy", "Navy", "#1E3A5F"),
    ("graphite", "Graphite", "#4B5563"),
    ("maroon", "Maroon", "#7F1D1D"),
    ("forest", "Forest", "#14532D"),
    ("white", "White", "#FFFFFF"),
)

SCALAR_BAR_DEFAULT_PRECISION = 2
SCALAR_BAR_DEFAULT_FONT_FAMILY = "times"
SCALAR_BAR_DEFAULT_FONT_SIZE = 10
SCALAR_BAR_DEFAULT_TEXT_COLOR = "#2A2A2A"
SCALAR_BAR_DEFAULT_TEXT_BOLD = False
SCALAR_BAR_DEFAULT_TEXT_ITALIC = False
SCALAR_BAR_DEFAULT_PALETTE = "smooth"
SCALAR_ARRAY_NAME = "ALDScalar"
SCALAR_BAR_PRECISION_OPTIONS = (
    (0, "Integer"),
    (1, "1 decimal"),
    (2, "2 decimals"),
    (3, "3 decimals"),
    (4, "4 decimals"),
)
SCALAR_BAR_LABEL_FORMAT = f"%.{SCALAR_BAR_DEFAULT_PRECISION}f"
SCALAR_BAR_DEFAULT_TITLE = "Density"
SCALAR_BAR_DEFAULT_POSITION = (0.86, 0.17)
VEDO_SCALAR_BAR_LABEL_FORMAT = ":.2f"
