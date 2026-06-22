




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


from .render_camera_scene_mixin import RenderCameraSceneMixin
from .render_scalar_mixin import RenderScalarMixin
from .render_section_mixin import RenderSectionMixin
from .render_export_mixin import RenderExportMixin

class RenderMixin(RenderCameraSceneMixin, RenderScalarMixin, RenderSectionMixin, RenderExportMixin):
    """Rendering, lighting, colour, and camera logic for the Gitterburg application."""


    # â”€â”€ Camera â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


    # â”€â”€ Rendering â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


    # ------------------------------------------------------------------ SubD --
    _SUBD_FACE_CAP: int = 300_000   # skip subdivision above this face count


    # â”€â”€ Lighting â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


    # â”€â”€ Colour â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


    # â”€â”€ Viewport export â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


    # â”€â”€ Compare windows â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
