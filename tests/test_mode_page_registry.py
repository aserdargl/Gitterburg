from __future__ import annotations

from types import SimpleNamespace

from ui_components.mode_page_registry import (
    ModePageRegistry,
    ModePageRoute,
    exact_route,
)


class _PageOwner:
    def __init__(self) -> None:
        self.app = SimpleNamespace(placeholder_modes=set())
        self.calls: list[str] = []

    def _is_fusion_mode(self, _mode: str) -> bool:
        return False

    def create_alpha(self) -> str:
        self.calls.append("alpha")
        return "alpha-page"


def test_registry_resolves_exact_mode_factory() -> None:
    """An exact route should call only its registered page factory."""
    owner = _PageOwner()
    registry = ModePageRegistry((exact_route("Alpha", "create_alpha"),))

    result = registry.resolve(owner, "Alpha")

    assert result.matched
    assert result.page == "alpha-page"
    assert owner.calls == ["alpha"]


def test_registry_reports_unmatched_standard_mode() -> None:
    """A standard mode should remain available to the generic page builder."""
    result = ModePageRegistry(()).resolve(_PageOwner(), "Standard")

    assert not result.matched
    assert result.page is None


def test_registry_can_be_extended_without_changing_existing_routes() -> None:
    """A caller should add a new mode through extension rather than branching."""
    original = ModePageRegistry(())
    extended = original.with_route(
        ModePageRoute(
            lambda _owner, mode: mode == "Beta",
            lambda _owner, _mode: "beta-page",
        )
    )

    assert not original.resolve(_PageOwner(), "Beta").matched
    assert extended.resolve(_PageOwner(), "Beta").page == "beta-page"

