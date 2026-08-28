"""Contextual navigation synchronization for the feature workbench."""


class NavigationBuilder:
    """Synchronize feature navigation and mode-specific command tools."""

    def __init__(self, app) -> None:
        self.app = app

    def refresh_sub_tabs(self) -> None:
        """Synchronize the workbench after a mode-family change."""
        workbench = getattr(self.app, "feature_workbench", None)
        if workbench is not None:
            workbench.refresh_selection()

    def refresh_theme(self) -> None:
        """Refresh workbench selection styling."""
        self._apply_tab_styles()

    def _apply_tab_styles(self) -> None:
        """Keep mode-switch callers synchronized with the feature workbench."""
        workbench = getattr(self.app, "feature_workbench", None)
        if workbench is not None:
            workbench.refresh_selection()
