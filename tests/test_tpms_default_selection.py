from __future__ import annotations

import os
from types import SimpleNamespace
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QComboBox

from constants import DEFAULT_TPMS_ITEM
from ui_components.main_window_mode_state_mixin import MainWindowModeStateMixin
from ui_components.mode_pages import ModePageBuilder


class _PageBuilderSpy:
    def __init__(self) -> None:
        self.reset_requests: list[bool] = []

    def refresh_lattice_family_ui(self, reset_tpms_selection: bool = False) -> None:
        """Record whether the tab transition requested the TPMS default."""
        self.reset_requests.append(reset_tpms_selection)


class _NavigationSpy:
    @staticmethod
    def refresh_sub_tabs() -> None:
        """Accept the navigation refresh performed during tab switching."""


class _ModeWindow(MainWindowModeStateMixin):
    def switch_sub_tab(self, mode: str) -> None:
        """Keep the test focused on main-tab selection behavior."""
        self.current_mode = mode


class TpmsDefaultSelectionTest(unittest.TestCase):
    """Regression checks for the shared TPMS structure default."""

    @classmethod
    def setUpClass(cls) -> None:
        """Create the Qt application required by structure selectors."""
        cls.qt_app = QApplication.instance() or QApplication([])

    def test_tpms_refresh_replaces_previous_family_selection_with_gyroid(self) -> None:
        """Entering TPMS must select Gyroid instead of preserving the old family."""
        combo = QComboBox()
        combo.addItem("Body-Centered Cubic")
        app = self._app(combo)

        ModePageBuilder(app).refresh_lattice_family_ui(True)

        self.assertEqual(DEFAULT_TPMS_ITEM, combo.currentText())

    def test_regular_refresh_preserves_existing_tpms_selection(self) -> None:
        """Non-entry refreshes must not erase an explicit TPMS selection."""
        combo = QComboBox()
        combo.addItems([DEFAULT_TPMS_ITEM, "Neovius"])
        combo.setCurrentText("Neovius")
        app = self._app(combo)

        ModePageBuilder(app).refresh_lattice_family_ui()

        self.assertEqual("Neovius", combo.currentText())

    def test_entering_tpms_requests_the_shared_default(self) -> None:
        """The main-tab transition must activate the centralized reset path."""
        window = _ModeWindow()
        window.current_main_tab = "lattice"
        window.current_mode = "Normal"
        window.sub_tabs_by_main = {"tpms": ["Normal"]}
        window.page_builder = _PageBuilderSpy()
        window.navigation_builder = _NavigationSpy()
        window.tpms_morphology_selectors = {}

        window.switch_main_tab("tpms")

        self.assertEqual([True], window.page_builder.reset_requests)

    @staticmethod
    def _app(combo: QComboBox) -> SimpleNamespace:
        """Return the smallest app state needed by the shared refresh path."""
        return SimpleNamespace(
            current_main_tab="tpms",
            inputs={"Normal_type": combo},
            input_meta={},
            page_meta={},
        )
