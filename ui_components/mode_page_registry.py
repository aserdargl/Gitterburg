from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

from services.advanced_porous_generators import ADVANCED_POROUS_MODES
from services.cad_sketch_mode import CAD_SKETCH_MODE
from services.cad_structure_modes import CAD_STRUCTURE_MODE_DEFINITIONS
from services.model_service_constants import CORE_LAYERS_MODE
from services.multiple_design_constants import MULTIPLE_MODE
from services.texture.surface_style_catalog import PATTERN_MODE


PLATE_MODES = frozenset({
    "Waffle Slabs",
    "Folded Plate Structures",
    "Shell Structures",
})
POROUS_MODES = frozenset({
    "Voronoi Cell",
    "Advanced Voronoi",
    "Stochastic Foam",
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


@dataclass(frozen=True)
class ModePageRoute:
    """Match one mode family to its specialized page factory."""

    matches: ModeMatcher
    create: ModePageFactory


@dataclass(frozen=True)
class ModePageResolution:
    """Represent a matched specialized page, including a None page value."""

    matched: bool
    page: Any = None


class ModePageRegistry:
    """Resolve specialized pages without central conditional dispatch."""

    def __init__(self, routes: tuple[ModePageRoute, ...]) -> None:
        self._routes = routes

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
        return ModePageRegistry((*self._routes, route))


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


DEFAULT_MODE_PAGE_REGISTRY = ModePageRegistry((
    exact_route("Texture Studio", "_create_texture_studio_page"),
    exact_route(PATTERN_MODE, "_create_pattern_page"),
    exact_route("FDM", "_create_fdm_printing_page"),
    exact_route(MULTIPLE_MODE, "_create_multiple_page"),
    exact_route(CAD_SKETCH_MODE, "_create_cad_sketch_page"),
    exact_route("Region Studio", "_create_region_studio_page"),
    exact_route("Contacts", "_create_region_contacts_page"),
    family_route(
        frozenset(CAD_STRUCTURE_MODE_DEFINITIONS),
        "_create_cad_structure_page",
    ),
    exact_route("Equation", "_create_advanced_equation_page"),
    family_route(WEIERSTRASS_MODES, "_create_weierstrass_page"),
    family_route(frozenset({CORE_LAYERS_MODE}), "_create_sequential_merge_page"),
    ModePageRoute(
        lambda owner, mode: owner._is_fusion_mode(mode),
        lambda owner, mode: owner._create_sequential_merge_page(mode),
    ),
    family_route(PLATE_MODES, "_create_plate_page"),
    family_route(
        frozenset(ADVANCED_POROUS_MODES),
        "_create_advanced_porous_page",
    ),
    family_route(POROUS_MODES, "_create_porous_page"),
    ModePageRoute(
        lambda owner, mode: mode in getattr(owner.app, "placeholder_modes", set()),
        lambda owner, mode: owner._create_placeholder_page(mode),
    ),
    exact_route("Custom Field", "_create_custom_field_page"),
    exact_route("Hybrid", "_create_hybrid_page"),
))

