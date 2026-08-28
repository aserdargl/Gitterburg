"""Feature routes exposed by the workbench navigation."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FeatureRoute:
    """Describe one scientifically valid application mode route."""

    main_tab_id: str
    category_label: str
    mode: str
    display_label: str

    @property
    def key(self) -> str:
        """Return a stable tree and action identifier."""
        return f"{self.main_tab_id}:{self.mode}"


def build_feature_routes(app) -> tuple[FeatureRoute, ...]:
    """Build available feature routes from the edition-filtered mode catalog."""
    routes = []
    for main_tab_id, category_label in app.main_tabs:
        routes.extend(_category_routes(app, main_tab_id, category_label))
    return tuple(routes)


def _category_routes(app, main_tab_id: str, category_label: str) -> list[FeatureRoute]:
    modes = app.sub_tabs_by_main.get(main_tab_id, ())
    return [
        FeatureRoute(main_tab_id, category_label, mode, _display_label(app, mode))
        for mode in modes
    ]


def _display_label(app, mode: str) -> str:
    return str(app.mode_titles.get(mode, mode))

