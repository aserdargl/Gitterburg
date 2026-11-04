from __future__ import annotations

import os
from types import SimpleNamespace
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QComboBox

from constants import DEFAULT_TPMS_ITEM
from ui_components.main_window_mode_state_mixin import MainWindowModeStateMixin
from ui_components.mode_pages import ModePageBuilder
from ui_components.sequential_structure_defaults import sequential_structure_defaults
from ui_components.sequential_page_state import create_sequential_pages


class _PageBuilderSpy:
    def __init__(self, events: list[str] | None = None) -> None:
        self.refresh_count = 0
        self.mode_resets: list[str] = []
        self.events = events

    def refresh_lattice_family_ui(self) -> None:
        """Record the family-control refresh."""
        self.refresh_count += 1
        if self.events is not None:
            self.events.append("refresh")

    def reset_tpms_mode_selection(self, mode: str) -> None:
        """Record a post-restore mode-specific reset."""
        self.mode_resets.append(mode)


class _NavigationSpy:
    @staticmethod
    def refresh_sub_tabs() -> None:
        """Accept the navigation refresh performed during tab switching."""


class _ModeWindow(MainWindowModeStateMixin):
    def switch_sub_tab(self, mode: str) -> None:
        """Keep the test focused on main-tab selection behavior."""
        self.current_mode = mode
        if hasattr(self, "events"):
            self.events.append("switch")


class _SequentialBuilder:
    @staticmethod
    def _is_fusion_mode(_mode: str) -> bool:
        return False

    @staticmethod
    def _family_for_mode(_mode: str) -> str:
        return "tpms"


class TpmsDefaultSelectionTest(unittest.TestCase):
    """Regression checks for the shared TPMS structure default."""

    @classmethod
    def setUpClass(cls) -> None:
        """Create the Qt application required by structure selectors."""
        cls.qt_app = QApplication.instance() or QApplication([])

    def test_tpms_mode_reset_replaces_previous_family_selection_with_gyroid(self) -> None:
        """A restored TPMS page must select Gyroid instead of an old family."""
        combo = QComboBox()
        combo.addItem("Body-Centered Cubic")
        app = self._app(combo)

        ModePageBuilder(app).reset_tpms_mode_selection("Normal")

        self.assertEqual(DEFAULT_TPMS_ITEM, combo.currentText())

    def test_regular_refresh_preserves_existing_tpms_selection(self) -> None:
        """Non-entry refreshes must not erase an explicit TPMS selection."""
        combo = QComboBox()
        combo.addItems([DEFAULT_TPMS_ITEM, "Neovius"])
        combo.setCurrentText("Neovius")
        app = self._app(combo)

        ModePageBuilder(app).refresh_lattice_family_ui()

        self.assertEqual("Neovius", combo.currentText())

    def test_tpms_entry_resets_hierarchic_secondary_to_gyroid(self) -> None:
        """The secondary TPMS selector must use the same shared default."""
        primary = QComboBox()
        secondary = QComboBox()
        secondary.addItems([DEFAULT_TPMS_ITEM, "Neovius"])
        secondary.setCurrentText("Neovius")
        app = self._app(primary)
        app.inputs["hi_type2"] = secondary

        ModePageBuilder(app).reset_tpms_mode_selection("Hierarchic")

        self.assertEqual(DEFAULT_TPMS_ITEM, secondary.currentText())

    def test_entering_tpms_defers_defaults_until_pages_are_restored(self) -> None:
        """Every lazy TPMS page must remain pending after the main-tab switch."""
        window = _ModeWindow()
        window.events = []
        window.current_main_tab = "lattice"
        window.current_mode = "Normal"
        window.sub_tabs_by_main = {"tpms": ["Normal"]}
        window.page_builder = _PageBuilderSpy(window.events)
        window.navigation_builder = _NavigationSpy()
        window.tpms_morphology_selectors = {}

        window.switch_main_tab("tpms")

        self.assertEqual(1, window.page_builder.refresh_count)
        self.assertEqual(["switch", "refresh"], window.events)
        self.assertEqual({"Normal"}, window._tpms_default_pending_modes)

    def test_pending_tpms_default_is_applied_once_after_restore(self) -> None:
        """A lazy page reset must run once without erasing later user choices."""
        window = _ModeWindow()
        window.current_main_tab = "tpms"
        window._tpms_default_pending_modes = {"Hybrid"}
        window.page_builder = _PageBuilderSpy()

        window._apply_pending_tpms_default("Hybrid")
        window._apply_pending_tpms_default("Hybrid")

        self.assertEqual(["Hybrid"], window.page_builder.mode_resets)
        self.assertEqual(set(), window._tpms_default_pending_modes)

    def test_every_new_hybrid_card_defaults_to_gyroid(self) -> None:
        """TPMS sequential cards must not rotate through other structures."""
        defaults = [
            sequential_structure_defaults(_SequentialBuilder(), "Hybrid", index)
            for index in range(6)
        ]

        self.assertEqual([("tpms", DEFAULT_TPMS_ITEM)] * 6, defaults)

    @staticmethod
    def _app(combo: QComboBox) -> SimpleNamespace:
        """Return the smallest app state needed by the shared refresh path."""
        return SimpleNamespace(
            current_main_tab="tpms",
            inputs={"Normal_type": combo},
            sequential_pages=create_sequential_pages(),
            input_meta={},
            page_meta={},
        )
