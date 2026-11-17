"""Two-level native tab navigation for application modes."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QTabBar, QVBoxLayout

from .navigation_constants import (
    MAIN_MODE_TAB_OBJECT_NAME,
    MAIN_MODE_TAB_HEIGHT,
    MODE_NAVIGATION_FRAME_OBJECT_NAME,
    MODE_NAVIGATION_MARGIN,
    MODE_NAVIGATION_SPACING,
    SUB_MODE_TAB_OBJECT_NAME,
)
from .navigation_styles import mode_navigation_stylesheet


class NavigationBuilder:
    """Build and synchronize the main and contextual sub-tab rows."""

    def __init__(self, app) -> None:
        self.app = app

    def build(self) -> QFrame:
        """Build the two-row native tab navigation surface."""
        frame = QFrame()
        frame.setObjectName(MODE_NAVIGATION_FRAME_OBJECT_NAME)
        layout = self._layout(frame)
        layout.addWidget(self.build_main_tabs())
        layout.addWidget(self._build_sub_tabs())
        frame.setStyleSheet(mode_navigation_stylesheet())
        return frame

    def build_main_tabs(self) -> QTabBar:
        """Build the main mode tabs for placement in the command toolbar."""
        self.app.main_tab_bar = self._main_tab_bar()
        self.app.main_tab_bar.setStyleSheet(mode_navigation_stylesheet())
        return self.app.main_tab_bar

    def build_sub_navigation(self) -> QFrame:
        """Build the contextual mode row below the command toolbar."""
        frame = QFrame()
        frame.setObjectName(MODE_NAVIGATION_FRAME_OBJECT_NAME)
        self._layout(frame).addWidget(self._build_sub_tabs())
        frame.setStyleSheet(mode_navigation_stylesheet())
        return frame

    def _build_sub_tabs(self) -> QTabBar:
        self.app.sub_tab_bar = self._sub_tab_bar()
        return self.app.sub_tab_bar

    @staticmethod
    def _layout(frame: QFrame) -> QVBoxLayout:
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(*(MODE_NAVIGATION_MARGIN,) * 4)
        layout.setSpacing(MODE_NAVIGATION_SPACING)
        return layout

    def _main_tab_bar(self) -> QTabBar:
        bar = self._tab_bar(MAIN_MODE_TAB_OBJECT_NAME)
        bar.setFixedHeight(MAIN_MODE_TAB_HEIGHT)
        bar.blockSignals(True)
        for tab_id, label in self.app.main_tabs:
            bar.setTabData(bar.addTab(label), tab_id)
        bar.blockSignals(False)
        bar.currentChanged.connect(self._on_main_tab_changed)
        return bar

    def _sub_tab_bar(self) -> QTabBar:
        bar = self._tab_bar(SUB_MODE_TAB_OBJECT_NAME)
        bar.currentChanged.connect(self._on_sub_tab_changed)
        return bar

    @staticmethod
    def _tab_bar(object_name: str) -> QTabBar:
        bar = QTabBar()
        bar.setObjectName(object_name)
        bar.setDrawBase(True)
        bar.setExpanding(False)
        bar.setUsesScrollButtons(True)
        bar.setElideMode(Qt.TextElideMode.ElideRight)
        return bar

    def refresh_sub_tabs(self) -> None:
        """Rebuild the contextual row from the central mode catalog."""
        self._sync_main_tab()
        bar = getattr(self.app, "sub_tab_bar", None)
        if bar is not None:
            self._replace_sub_tabs(bar)
        self._refresh_workbench_selection()

    def _replace_sub_tabs(self, bar: QTabBar) -> None:
        bar.blockSignals(True)
        while bar.count():
            bar.removeTab(0)
        for mode in self.app.sub_tabs_by_main.get(self.app.current_main_tab, []):
            bar.setTabData(bar.addTab(self.app.mode_titles.get(mode, mode)), mode)
        bar.setCurrentIndex(self._index_for_data(bar, self.app.current_mode))
        bar.blockSignals(False)
        self.fit_sub_tabs()

    def fit_sub_tabs(self):
        bar = getattr(self.app, "sub_tab_bar", None)
        if bar is None or not bar.count():
            return
        width = max(62, min(122, (self.app.width() - 16) // bar.count()))
        content = width - 23
        style = mode_navigation_stylesheet() + (
            f"QTabBar#SubModeTabs::tab {{ width: {content}px; min-width: {content}px; max-width: {content}px; }}"
        )
        if bar.styleSheet() != style:
            bar.setStyleSheet(style)
        for i in range(bar.count()):
            mode = str(bar.tabData(i))
            bar.setTabToolTip(i, mode)

    def refresh_theme(self) -> None:
        """Refresh shared tab styling and active selection."""
        frame = getattr(self.app, "mode_navigation_frame", None)
        if frame is not None:
            frame.setStyleSheet(mode_navigation_stylesheet())
        self._apply_tab_styles()

    def _apply_tab_styles(self) -> None:
        """Synchronize native tab selection with application mode state."""
        self._sync_main_tab()
        bar = getattr(self.app, "sub_tab_bar", None)
        if bar is not None:
            self._set_current_data(bar, self.app.current_mode)
        self._refresh_workbench_selection()

    def _sync_main_tab(self) -> None:
        bar = getattr(self.app, "main_tab_bar", None)
        if bar is not None:
            self._set_current_data(bar, self.app.current_main_tab)

    @staticmethod
    def _set_current_data(bar: QTabBar, value: str) -> None:
        index = NavigationBuilder._index_for_data(bar, value)
        if index >= 0 and index != bar.currentIndex():
            bar.blockSignals(True)
            bar.setCurrentIndex(index)
            bar.blockSignals(False)

    @staticmethod
    def _index_for_data(bar: QTabBar, value: str) -> int:
        return next((index for index in range(bar.count()) if bar.tabData(index) == value), -1)

    def _on_main_tab_changed(self, index: int) -> None:
        tab_id = self.app.main_tab_bar.tabData(index)
        if tab_id is not None:
            getattr(self.app, "request_main_tab_switch", self.app.switch_main_tab)(str(tab_id))

    def _on_sub_tab_changed(self, index: int) -> None:
        mode = self.app.sub_tab_bar.tabData(index)
        if mode is not None:
            getattr(self.app, "request_sub_tab_switch", self.app.switch_sub_tab)(str(mode))

    def _refresh_workbench_selection(self) -> None:
        workbench = getattr(self.app, "feature_workbench", None)
        if workbench is not None:
            workbench.refresh_selection()
