"""Interactive navigation scheduling without changing synchronous state APIs."""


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
        self._navigation_page_building = True

        def complete(_result):
            self._navigation_page_building = False
            if self._pending_navigation_mode != mode:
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

            if self.current_mode != mode:
                complete(None)
                return
            GuiSlices(self, self._finish_navigation_steps(mode), complete, self._navigation_page_failed)

        if mode in self._created_mode_pages:
            finished(None)
            return

        from services.mode_page_data import prepare_mode_page_data

        family = self.page_builder._family_for_mode(mode)
        self.submit_background(
            "navigation-page-data", lambda: prepare_mode_page_data(family, mode),
            lambda prepared: self._build_mode_page_incrementally(mode, finished, prepared),
            lambda reason: self._navigation_page_failed(reason), latest=False,
            lane="navigation-page-data",
        )

    def _navigation_page_failed(self, reason):
        self._navigation_page_building = False
        self._pending_navigation_generation = None
        self._background_error(reason)


    def _finish_navigation_steps(self, mode):
        from ui_components.language_update_helpers import refresh_active_inspector_labels

        self._sync_mode_controls(mode)
        yield
        if self.current_mode != mode:
            return
        self._sync_mode_workspace(mode)
        yield
        if self.current_mode != mode:
            return
        self._sync_texture_workspace(mode)
        yield
        if self.current_mode != mode:
            return
        yield from self.page_builder.refresh_lattice_family_ui_steps(active_only=True)
        self._sync_tpms_morphology_selector_visibility()
        yield
        if self.current_mode != mode:
            return
        refresh_active_inspector_labels(self, mode)
        yield
        if self.current_mode != mode:
            return
        self.navigation_builder._apply_tab_styles()
        self._apply_mode_panel_width(mode)
        yield
        if self.current_mode != mode:
            return
        yield from self._normalize_button_layout_steps(self.stacked_widget.currentWidget())
        if self.current_mode != mode:
            return
        self._apply_pending_tpms_default(mode)
        self.status.setText(self.tr("ready"))
        self._schedule_left_panel_state_save()
