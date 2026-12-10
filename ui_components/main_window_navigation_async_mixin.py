"""Interactive navigation scheduling without changing synchronous state APIs."""

from PySide6.QtWidgets import QLabel, QVBoxLayout


class MainWindowNavigationAsyncMixin:
    def request_main_tab_switch(self, main_tab_id) -> None:
        """Allow user navigation to paint before constructing a lazy page."""
        self._incremental_navigation_requested = True
        try:
            self.switch_main_tab(main_tab_id)
        finally:
            self._incremental_navigation_requested = False

    def request_sub_tab_switch(self, mode) -> None:
        self._incremental_navigation_requested = True
        try:
            self.switch_sub_tab(mode)
        finally:
            self._incremental_navigation_requested = False

    def _start_pending_navigation_page(self) -> None:
        if getattr(self, "_navigation_page_building", False):
            return
        mode = self._pending_navigation_mode
        family = self._pending_navigation_family
        self._navigation_page_building = True

        def is_pending():
            return (self._pending_navigation_family, self._pending_navigation_mode) == (family, mode)

        def complete(_result):
            self._navigation_page_building = False
            if not is_pending():
                self._start_pending_navigation_page()
                return
            pending = getattr(self, "_pending_navigation_generation", None)
            self._pending_navigation_generation = None
            if pending is not None:
                family, requested_mode, action = pending
                if (family, requested_mode) == (self.current_main_tab, self.current_mode):
                    action()

        def finished(_result):
            from ui_components.gui_slices import GuiSlices

            if (self.current_main_tab, self.current_mode) != (family, mode):
                complete(None)
                return
            GuiSlices(self, self._finish_navigation_steps(mode, family=family), complete, failed,
                      budget_seconds=.006, interval_ms=1)

        def failed(reason):
            if is_pending():
                self._navigation_page_failed(reason)
            else:
                complete(None)

        if mode in self._created_mode_pages:
            finished(None)
            return

        from services.mode_page_data import prepare_mode_page_data

        structure_family = self.page_builder._family_for_mode(mode)

        def build(prepared):
            if is_pending():
                self._build_mode_page_incrementally(mode, finished, failed, prepared)
            else:
                complete(None)

        self.submit_background(
            "navigation-page-data", lambda: prepare_mode_page_data(structure_family, mode),
            build,
            failed, latest=False,
            lane="navigation-page-data",
        )

    def _navigation_page_failed(self, reason):
        self._navigation_page_building = False
        self._pending_navigation_generation = None
        page = self.stacked_widget.currentWidget()
        if page is not None and (label := getattr(page, "_settings_loading_label", None)) is not None:
            label.setText("Ayarlar yüklenemedi." if self.current_language == "TR" else "Settings could not be loaded.")
        self._background_error(reason)

    def _show_pending_settings(self, mode):
        if mode in self._created_mode_pages:
            return
        page = self.stacked_widget.currentWidget()
        label = getattr(page, "_settings_loading_label", None)
        if label is None:
            label = page._settings_loading_label = QLabel()
            layout = QVBoxLayout(page)
            layout.addWidget(label)
            layout.addStretch()
        label.setText("Ayarlar hazırlanıyor..." if self.current_language == "TR" else "Loading settings...")
        label.show()

    def _finish_navigation_steps(self, mode, *, family=None):
        from ui_components.language_update_helpers import refresh_active_inspector_labels

        target = (self.current_main_tab if family is None else family, mode)

        def still_selected():
            return (self.current_main_tab, self.current_mode) == target

        if not still_selected():
            return
        self._sync_mode_controls(mode)
        yield
        if not still_selected():
            return
        self._sync_mode_workspace(mode)
        yield
        if not still_selected():
            return
        self._sync_texture_workspace(mode)
        yield
        if not still_selected():
            return
        yield from self.page_builder.refresh_lattice_family_ui_steps(active_only=True)
        if not still_selected():
            return
        self._sync_tpms_morphology_selector_visibility()
        yield
        if not still_selected():
            return
        refresh_active_inspector_labels(self, mode)
        yield
        if not still_selected():
            return
        self.navigation_builder._apply_tab_styles()
        self._apply_mode_panel_width(mode)
        yield
        if not still_selected():
            return
        yield from self._normalize_button_layout_steps(self.stacked_widget.currentWidget())
        if not still_selected():
            return
        self._apply_pending_tpms_default(mode)
        self.status.setText("")
        self._schedule_left_panel_state_save()
