from __future__ import annotations

from collections.abc import Callable, Generator
from dataclasses import dataclass
from typing import Any, Protocol

from modules.truss.catalog import MODES as TRUSS_MODES
from modules.tpms.catalog import MODES as TPMS_MODES
from services.texture.surface_style_catalog import PATTERN_MODE, TEXTURE_STUDIO_MODE
from modules.porous.routes import page_routes as porous_page_routes
from modules.tpms.routes import page_routes as tpms_page_routes
from modules.printing.routes import page_routes as printing_page_routes
from modules.texture.routes import page_routes as texture_page_routes
from modules.cad.routes import page_routes as cad_page_routes
from services.model_service_constants import CORE_LAYERS_MODE
from services.multiple_design_constants import MULTIPLE_MODE
from services.advanced_assembly_constants import ADVANCED_ASSEMBLY_MODE, ARCHITECTURE_REGIONS_MODE


PLATE_MODES = frozenset({
    "Waffle Slabs",
    "Folded Plate Structures",
    "Shell Structures",
})
WEIERSTRASS_MODES = frozenset({
    "Weierstrass Parametric",
    "Weierstrass Implicit",
})


class ModePageOwner(Protocol):
    """Surface required by specialized mode-page factories."""

    app: Any

    def _is_fusion_mode(self, mode: str) -> bool:
        """Return whether the mode belongs to the Fusion family."""


ModeMatcher = Callable[[ModePageOwner, str], bool]
ModePageFactory = Callable[[ModePageOwner, str], Any]
ModePageSteps = Callable[[ModePageOwner, str, Any], Generator[None, None, Any]]


@dataclass(frozen=True)
class ModePageRoute:
    """Match one mode family to its specialized page factory."""

    matches: ModeMatcher
    create: ModePageFactory


@dataclass(frozen=True)
class ModePageStepRoute:
    matches: ModeMatcher
    build: ModePageSteps


@dataclass(frozen=True)
class ModePageResolution:
    """Represent a matched specialized page, including a None page value."""

    matched: bool
    page: Any = None


class ModePageRegistry:
    """Resolve specialized pages without central conditional dispatch."""

    def __init__(
        self,
        routes: tuple[ModePageRoute, ...],
        *,
        step_routes: tuple[ModePageStepRoute, ...] = (),
    ) -> None:
        self._routes = routes
        self._step_routes = step_routes

    def find_steps(self, owner: ModePageOwner, mode: str) -> ModePageSteps | None:
        return next((route.build for route in self._step_routes if route.matches(owner, mode)), None)

    def resolve(self, owner: ModePageOwner, mode: str) -> ModePageResolution:
        """Create the first specialized page matching the requested mode."""
        route = next(
            (item for item in self._routes if item.matches(owner, mode)),
            None,
        )
        if route is None:
            return ModePageResolution(False)
        return ModePageResolution(True, route.create(owner, mode))

    def with_route(self, route: ModePageRoute) -> "ModePageRegistry":
        """Return a registry extended without modifying existing routes."""
        return ModePageRegistry((*self._routes, route), step_routes=self._step_routes)


def exact_route(mode: str, method_name: str) -> ModePageRoute:
    """Build a route for a page factory that does not receive the mode."""
    return ModePageRoute(
        lambda _owner, candidate: candidate == mode,
        lambda owner, _mode: getattr(owner, method_name)(),
    )


def family_route(modes: frozenset[str], method_name: str) -> ModePageRoute:
    """Build a route for a page factory that receives the selected mode."""
    return ModePageRoute(
        lambda _owner, candidate: candidate in modes,
        lambda owner, candidate: getattr(owner, method_name)(candidate),
    )


def _truss_steps(owner, mode, prepared):
    from modules.truss.pages import page_steps

    return (yield from page_steps(owner, mode, prepared))


def _tpms_steps(owner, mode, prepared):
    from modules.tpms.pages import page_steps

    return (yield from page_steps(owner, mode, prepared))


def _texture_steps(owner, _mode, _prepared):
    page = yield from owner._create_texture_studio_page_steps()
    owner._place_dimensions_first(page)
    return page


def _sla_steps(owner, _mode, prepared):
    return (yield from owner._create_sla_printing_page_steps((prepared or {}).get("sla_printers")))


def _grouped_page_steps(owner, steps):
    page = yield from steps
    yield
    owner._place_dimensions_first(page)
    return page


def _sequential_steps(owner, mode, _prepared):
    from ui_components.fusion_pages import create_sequential_merge_page_steps

    page = yield from create_sequential_merge_page_steps(owner, mode)
    owner._place_dimensions_first(page)
    return page


SEQUENTIAL_MODES = frozenset({"Hybrid", ADVANCED_ASSEMBLY_MODE, ARCHITECTURE_REGIONS_MODE, CORE_LAYERS_MODE})


DEFAULT_MODE_PAGE_REGISTRY = ModePageRegistry((
    exact_route("Weave", "_create_weave_page"),
    *texture_page_routes(exact_route),
    *printing_page_routes(exact_route),
    exact_route(MULTIPLE_MODE, "_create_multiple_page"),
    *cad_page_routes(exact_route),
    exact_route("Equation", "_create_advanced_equation_page"),
    family_route(WEIERSTRASS_MODES, "_create_weierstrass_page"),
    family_route(frozenset({CORE_LAYERS_MODE}), "_create_sequential_merge_page"),
    ModePageRoute(
        lambda owner, mode: owner._is_fusion_mode(mode),
        lambda owner, mode: owner._create_sequential_merge_page(mode),
    ),
    family_route(PLATE_MODES, "_create_plate_page"),
    *porous_page_routes(family_route),
    ModePageRoute(
        lambda owner, mode: mode in getattr(owner.app, "placeholder_modes", set()),
        lambda owner, mode: owner._create_placeholder_page(mode),
    ),
    *tpms_page_routes(exact_route),
    exact_route(ADVANCED_ASSEMBLY_MODE, "_create_advanced_assembly_page"),
    exact_route(ARCHITECTURE_REGIONS_MODE, "_create_architecture_regions_page"),
    exact_route("Hybrid", "_create_hybrid_page"),
), step_routes=(
    ModePageStepRoute(lambda _owner, mode: mode == "Gyroid-Diamond Morphing",
                      lambda owner, _mode, _prepared: _grouped_page_steps(owner, owner._create_morph_page_steps())),
    ModePageStepRoute(lambda _owner, mode: mode == "Custom Field",
                      lambda owner, _mode, _prepared: _grouped_page_steps(owner, owner._create_custom_field_page_steps())),
    ModePageStepRoute(
        lambda _owner, mode: mode == "Equation",
        lambda owner, _mode, prepared: _grouped_page_steps(
            owner, owner._create_advanced_equation_page_steps((prepared or {}).get("equation_summary")),
        ),
    ),
    ModePageStepRoute(lambda _owner, mode: mode in WEIERSTRASS_MODES,
                      lambda owner, mode, _prepared: _grouped_page_steps(owner, owner._create_weierstrass_page_steps(mode))),
    ModePageStepRoute(
        lambda owner, mode: getattr(owner.app, "current_main_tab", None) == "lattice" and mode in TRUSS_MODES,
        _truss_steps,
    ),
    ModePageStepRoute(
        lambda owner, mode: getattr(owner.app, "current_main_tab", None) == "tpms" and mode in TPMS_MODES,
        _tpms_steps,
    ),
    ModePageStepRoute(lambda _owner, mode: mode == TEXTURE_STUDIO_MODE, _texture_steps),
    ModePageStepRoute(lambda _owner, mode: mode == PATTERN_MODE,
                      lambda owner, _mode, _prepared: _grouped_page_steps(owner, owner._create_pattern_page_steps())),
    ModePageStepRoute(lambda _owner, mode: mode == "FDM", lambda owner, _mode, _prepared: owner._create_fdm_printing_page_steps()),
    ModePageStepRoute(lambda _owner, mode: mode == "SLA", _sla_steps),
    ModePageStepRoute(lambda owner, mode: mode in SEQUENTIAL_MODES or owner._is_fusion_mode(mode), _sequential_steps),
))
