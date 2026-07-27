from __future__ import annotations

from constants import LATTICE_ITEMS, POROUS_ITEMS, TPMS_ITEMS, TRUSS_LATTICE_LABEL
from core.libraries import get_lattice_equation
from mode_catalog import FUSION_GROUPS, MAIN_TABS, SUB_TABS
from services.cad_structure_modes import CAD_STRUCTURE_MODE_DEFINITIONS
from services.custom_equation_catalog import CUSTOM_EQUATION_FAMILY_LABELS
from services.equation_templates import EQUATION_TEMPLATES
from services.advanced_porous_generators import ADVANCED_POROUS_MODES, get_advanced_porous_generator
from services.model_service_constants import (
    CORE_LAYERS_MODE,
    FDM_DEFAULT_LAYER_THICKNESS,
    FDM_DEFAULT_NOZZLE_DIAMETER,
    WALL_LAYERS_MODE,
)
from services.merge_methods.base_merge_method import BaseMergeMethod, MergeMethodParameter
from services.merge_methods import merge_method_by_display_name, merge_method_options
from services.merge_parameter_presentation import (
    merge_parameter_detail,
    merge_parameter_symbol_caption,
)


CORE_ACADEMIC_NOTE_LINES = (
    "GITTERBURG - ACADEMIC NOTES",
    "",
    "1. Geometry generation model",
    "The program represents TPMS, lattice, porous, hybrid, and CAD-derived regions as scalar fields or imported triangle meshes.",
    "For implicit structures, a field phi(x,y,z) is sampled on a Cartesian grid. A target density is converted to an iso-threshold, and the final surface is extracted as an iso-surface. Mesh Spacing controls the target sampling interval in millimeters: lower values preserve details but increase memory, generation time, and render cost.",
    "",
    "2. Display and visualization buttons",
    "Preview: uses the selected mesh quality with memory-bounded field storage for inspection.",
    "Generate: generates the current model with the selected mesh density and parameters.",
    "Export Mesh: writes the visible generated mesh to STL or the relevant export target.",
    "Section: applies a clipping plane in the viewport. In the fast view this uses renderer clipping, so it is quick and non-destructive.",
    "Front / Side / Top / Iso: camera presets. Front, Side, and Top are intended for orthographic inspection of geometric errors.",
    "Rotate left/right: rolls the current camera by 90 degrees without changing the model.",
    "Vedo: opens the higher-quality rendering view with lighting, axes, and visual controls.",
    "",
    "3. Field button",
    "Field displays the model's stored or generating scalar field. For stochastic porous structures this can be the random, filtered, phase, occupancy, or reconstruction field that produced the final thresholded geometry. For CAD Region Studio it can be an overlap or penetration-related scalar used to inspect contact intensity.",
    "Academically, Field is the closest view to the underlying continuous quantity before or during surface extraction. It answers: which scalar values created this geometry, and where is the field high or low in the generated domain?",
    "Field uses a broad field palette, currently blue -> cyan -> green -> yellow -> orange -> red, so it reads like a scientific scalar-map view rather than a material color assignment.",
    "",
    "4. Gradient button",
    "Gradient displays a diagnostic scalar overlay on the visible mesh. It samples the available visualization field at mesh vertices and maps the sampled values onto the extracted surface. In Hybrid/Fusion this is commonly the merge, blend, thickness, or transition scalar; in CAD it can be used to inspect overlap-aware contact or penetration effects when such a scalar is available.",
    "Academically, Gradient is an interpretation layer for spatial variation on the final surface. It answers: how does the relevant density, transition, thickness, merge, or contact scalar vary across the visible mesh?",
    "Gradient uses the engineering ramp green -> yellow -> orange -> red. Low values are greenish; high values become warmer. It is not a separate material by itself and does not change the exported geometry.",
    "Important distinction: in models that store only one visualization scalar, Field and Gradient may use the same numerical scalar values. In that case the main practical difference is the intended interpretation and color map. When separate raw-field and transition/gradient scalars are stored in future models, Field should show the raw generating field, while Gradient should show the derived engineering/transition diagnostic.",
    "",
    "5. CAD Region Studio",
    f"Imported geometry is split into regions R1, R2, ... when separate mesh components can be detected. Each region can be kept Solid or converted to TPMS, {TRUSS_LATTICE_LABEL}, or Porous. Region color affects the card background and the rendered mesh region for easier inspection.",
    "Transparent and Invisible controls are display states. They do not delete geometry; they help inspect contacts and internal areas.",
    "Local region Generate regenerates the selected region only when possible. Full Generate evaluates the full Region Studio project and should be used when contact/merge relations must be recomputed consistently.",
    "",
    "6. Contact and merge interpretation",
    "Contacts define which region pairs physically interact. Merge tolerance is interpreted as penetration/transition depth at a specified contact, not as a global shape scaling parameter. A contact can have a method, tolerance, penetrating side, and method-specific parameters.",
    f"CAD Interphase is separate from tolerance. When enabled for a contact, the program inserts an additional interphase material band between the two selected regions. The MVP uses an axis-aligned contact band from the pair bounding boxes; Solid creates a dense solid band, while TPMS, {TRUSS_LATTICE_LABEL}, and Porous fill that band with the chosen structure, cell size, and density.",
)

HYBRID_ACADEMIC_NOTE_LINES = (
    "7. Hybrid and Fusion",
    "Hybrid/Fusion combine multiple structures along a selected merge axis. Each S region has its own structure type, density, optional custom equation, and color. The colored card background and rendered colored bands help track which scalar field belongs to which structure.",
    f"Hybrid Interphase creates a controlled transition band between adjacent scalar-field structures. The thickness is entered in millimeters and converted to a normalized merge width along the selected merge axis. Solid is the default because it represents a dense physical interphase layer. Blend remains available as a lightweight mathematical option: it widens and smooths the scalar transition only, without inserting an additional material structure. TPMS, {TRUSS_LATTICE_LABEL}, and Porous modes evaluate an intermediate structured field and merge through it in two stages.",
    "Hybrid does not use contact tolerance as physical penetration. CAD Contacts keep tolerance because they operate on explicit region contact pairs and can apply local penetration.",
    "The Field button in Hybrid/Fusion shows the merge/thickness scalar, while normal color rendering shows assigned structure colors across the merge axis.",
    "",
    "8. Structure families and equations",
)

MODE_ACADEMIC_NOTE_LINES = (
    "9. Mode workspace coverage",
    "Main workspaces: " + ", ".join(title for _key, title in MAIN_TABS) + ".",
    f"{TRUSS_LATTICE_LABEL} and TPMS modes share the same single-structure, Gradient, Hybrid, Anisotropic, Graded, Shift, and Hierarchic ideas where applicable.",
    "Normal creates one architecture; Gradient varies density or field intensity along a selected axis; Anisotropic scales unit cells independently along X/Y/Z; Graded changes cell size across the model; Shift offsets phase along an axis; Hierarchic combines primary and secondary architectures at different scales.",
    f"{WALL_LAYERS_MODE} adds multiple concentric solid shells around the generated implicit structure. Each layer uses the entered thickness, and the layer count sets how many alternating solid shells are produced from the surface inward.",
    f"{CORE_LAYERS_MODE} builds explicit layer volumes for TPMS workflows. Cartesian uses rectangular layer volumes, Cylindrical uses radial XY bands, and Spherical uses full radial distance bands. Optional subtract volumes remove a local box-shaped area from a layer.",
    "Custom Field lets the user enter a direct implicit expression F(X,Y,Z) with safe math functions; the generated surface is extracted from that field.",
    f"CAD structure tabs generate simple TPMS, {TRUSS_LATTICE_LABEL}, or Porous bodies without entering Region Studio first. They use cuboid, cylindrical, or spherical boundaries.",
    "Texture Studio operates on selected mesh faces through four purpose-specific workflows: solid geometric Pattern, projected Relief, stochastic Roughness, and safe equation-driven normal displacement. Surface preparation can locally remesh or subdivide the selected region before an effect is previewed and applied.",
    f"3D Printing / FDM is a post-processing workspace for a target model. It stores mesh size, layer thickness, and nozzle diameter settings; defaults are {FDM_DEFAULT_LAYER_THICKNESS} mm layer thickness and {FDM_DEFAULT_NOZZLE_DIAMETER} mm nozzle diameter.",
    "",
)

ADVANCED_EQUATION_NOTE_LINES = (
    "10. Advanced Equation workspace",
    "The Equation workspace is for designing and checking custom mathematical surface representations before using them as structures.",
    "Implicit equations use F(X,Y,Z)=0 style fields and are sampled on a Cartesian domain.",
    "RBF equations represent a radial-basis implicit field from weighted centers.",
    "Parametric and Discrete representations are defined in the UI as representation types; their analysis path is intentionally marked as not implemented until a full evaluator is added.",
    "Diagnostics estimate whether the sampled equation has a zero surface, low mean curvature near F=0, periodic boundary consistency, smoothness, two-sided separation, and singularity risk.",
    f"Custom equation catalog entries can be saved for TPMS, {TRUSS_LATTICE_LABEL}, and Porous families and then reused in normal mode selectors.",
    "",
)

CAD_ACADEMIC_NOTE_LINES = (
    "11. CAD, contacts, and interphase",
    f"Region Studio splits imported geometry into detected regions R1, R2, ... and lets each region remain Solid or become TPMS, {TRUSS_LATTICE_LABEL}, or Porous.",
    "Contacts define pairwise relationships between regions. Tolerance is a local penetration or transition depth for that contact pair, not a global scale factor.",
    f"CAD Interphase inserts a material band between selected contacting regions. Solid creates a dense band; TPMS, {TRUSS_LATTICE_LABEL}, and Porous interphase types generate an intermediate structured band inside the contact volume.",
    "Local Live and local Generate are for selected-region preview or regeneration. Full Generate recomputes the complete Region Studio project when contact or merge relations must stay consistent.",
    "",
)

PARAMETER_ACADEMIC_NOTE_LINES = (
    "12. Parameter interpretation",
    "Cell / Unit Cell Size: spatial period of the implicit lattice pattern.",
    "Density: target relative density or porosity-derived threshold target depending on family.",
    "Mesh Spacing: target sampling interval in millimeters; lower spacing improves detail but slows generation and rendering.",
    "Blend / transition width: the normalized distance over which neighboring fields are mixed.",
    "Interphase thickness: physical transition-band thickness in millimeters for Hybrid merges. With Solid or structured interphase types it defines the intermediate material band. With Blend it only controls the width of the mathematical scalar transition.",
    "Shift / center shift: moves a transition center along the merge coordinate.",
    "Smoothing factor / smoothness: controls how sharp or soft a contact blend becomes.",
    "Random seed: fixes stochastic generation so a random porous geometry can be reproduced.",
    "Opacity controls in cards affect UI/card readability only; transparent/invisible controls affect viewport display.",
    "",
    "13. Practical interpretation",
    "Use structure colors to verify region assignment. Use Field/Gradient to inspect scalar intensity, transition quality, overlap, and stochastic field behavior. Use section and orthographic camera views to inspect geometric errors. Use full Generate when changes affect global relationships, and local Generate only for isolated region edits.",
)

STRUCTURE_GROUPS = (
    ("TPMS", "tpms", TPMS_ITEMS),
    (TRUSS_LATTICE_LABEL, "lattice", LATTICE_ITEMS),
    ("Porous", "porous", POROUS_ITEMS),
)
MAX_EQUATION_TEXT_LENGTH = 240
EQUATION_ELLIPSIS_LENGTH = 237


def build_academic_notes_text() -> str:
    """Build the complete academic notes text for the Science dialog."""
    lines = [
        *CORE_ACADEMIC_NOTE_LINES,
        build_merge_methods_text(),
        "",
        *HYBRID_ACADEMIC_NOTE_LINES,
        build_structure_equations_text(),
        "",
        build_advanced_equation_text(),
        "",
        build_mode_catalog_text(),
        "",
        *MODE_ACADEMIC_NOTE_LINES,
        build_cad_structure_text(),
        "",
        *ADVANCED_EQUATION_NOTE_LINES,
        build_equation_template_text(),
        "",
        *CAD_ACADEMIC_NOTE_LINES,
        *PARAMETER_ACADEMIC_NOTE_LINES,
    ]
    return "\n".join(lines)


def build_merge_methods_text() -> str:
    """Build the academic notes section for merge methods."""
    lines = ["Merge methods:"]
    for display_name in merge_method_options():
        method = merge_method_by_display_name(display_name)
        lines.extend(_build_merge_method_lines(method))
    return "\n".join(lines)


def build_structure_equations_text() -> str:
    """Build the academic notes section for structure equations."""
    lines: list[str] = []
    for title, family, items in STRUCTURE_GROUPS:
        lines.extend(_build_structure_group_lines(title, family, items))
    lines.extend(_build_advanced_porous_lines())
    return "\n".join(lines).strip()


def _build_merge_method_lines(method: BaseMergeMethod) -> list[str]:
    lines = [f"- {method.display_name}"]
    if method.equation_text:
        lines.append(f"  Equation: {method.equation_text}")
    lines.extend(_build_merge_method_metadata_lines(method))
    if method.academic_note:
        lines.append(f"  Academic note: {method.academic_note}")
    lines.extend(_build_parameter_lines(method.parameter_definitions()))
    return lines


def _build_merge_method_metadata_lines(method: BaseMergeMethod) -> list[str]:
    lines = [f"  Domain: {method.domain}", f"  Exactness: {method.exactness}"]
    lines.extend(f"  Limitation: {item}" for item in method.limitations)
    return lines


def _build_parameter_lines(parameters: list[MergeMethodParameter]) -> list[str]:
    if not parameters:
        return []
    lines = ["  Parameters:"]
    for parameter in parameters:
        lines.append(_format_parameter_line(parameter))
    return lines


def _format_parameter_line(parameter: MergeMethodParameter) -> str:
    span = _format_parameter_span(parameter)
    unit = f" {parameter.unit}" if parameter.unit else ""
    caption = merge_parameter_symbol_caption(parameter)
    detail = merge_parameter_detail(parameter)
    suffix = f" - {caption}{detail}" if caption or detail else ""
    return f"    {parameter.label} ({parameter.key}) default={parameter.default}{unit}{span}{suffix}"


def _format_parameter_span(parameter: MergeMethodParameter) -> str:
    if parameter.minimum is None and parameter.maximum is None:
        return ""
    minimum = parameter.minimum if parameter.minimum is not None else "-inf"
    maximum = parameter.maximum if parameter.maximum is not None else "+inf"
    return f" [{minimum}..{maximum}]"


def _build_structure_group_lines(title: str, family: str, items: list[str]) -> list[str]:
    lines = [f"{title}:"]
    for name in items:
        lines.append(f"- {name}: {_compact_equation_text(name, family)}")
    lines.append("")
    return lines


def build_advanced_equation_text() -> str:
    """Build the academic notes section for custom equation families."""
    lines = ["Custom equation catalog families:"]
    for key, label in CUSTOM_EQUATION_FAMILY_LABELS.items():
        lines.append(f"- {label} ({key}): saved user equations become selectable structures.")
    return "\n".join(lines)


def build_mode_catalog_text() -> str:
    """Build a compact mode catalog from the real navigation registry."""
    lines = ["Current navigation modes:"]
    for tab_key, tab_title in MAIN_TABS:
        modes = ", ".join(SUB_TABS.get(tab_key, ()))
        lines.append(f"- {tab_title}: {modes}")
    lines.append("Fusion method groups:")
    for group, modes in FUSION_GROUPS.items():
        lines.append(f"- {group}: {', '.join(modes)}")
    return "\n".join(lines)


def build_cad_structure_text() -> str:
    """Build the academic notes section for CAD structure tabs."""
    lines = ["CAD structure tabs:"]
    for mode, definition in CAD_STRUCTURE_MODE_DEFINITIONS.items():
        lines.append(f"- {mode}: {definition.title}; selector={definition.structure_label}; scale={definition.cell_label}.")
    return "\n".join(lines)


def build_equation_template_text() -> str:
    """Build the academic notes section for Advanced Equation templates."""
    lines = ["Advanced Equation templates:"]
    for equation_type, templates in EQUATION_TEMPLATES.items():
        names = ", ".join(template.name for template in templates)
        lines.append(f"- {equation_type}: {names}")
    return "\n".join(lines)


def _compact_equation_text(name: str, family: str) -> str:
    compact = " ".join(str(get_lattice_equation(name, family)).split())
    if len(compact) <= MAX_EQUATION_TEXT_LENGTH:
        return compact
    return compact[:EQUATION_ELLIPSIS_LENGTH] + "..."


def _build_advanced_porous_lines() -> list[str]:
    if not ADVANCED_POROUS_MODES:
        return []
    lines = ["Advanced porous generators:"]
    for mode in ADVANCED_POROUS_MODES:
        lines.append(_format_advanced_porous_line(mode))
    return lines


def _format_advanced_porous_line(mode: str) -> str:
    generator = get_advanced_porous_generator(mode)
    params = ", ".join(param.label for param in generator.parameter_definitions()) or "no exposed parameters"
    return f"- {mode}: {getattr(generator, 'summary', mode)} Parameters: {params}."
