from pathlib import Path
import unittest

from ui_components.navigation import NavigationBuilder


class _FrameProbe:
    def __init__(self) -> None:
        self.hide_calls = 0

    def hide(self) -> None:
        self.hide_calls += 1


class _NavigationAppProbe:
    def __init__(self, persistent: bool) -> None:
        self.sub_tabs_persistent = persistent
        self.sub_tabs_frame = _FrameProbe()
        self.selected_modes: list[str] = []

    def switch_sub_tab(self, mode: str) -> None:
        self.selected_modes.append(mode)


class SubTabDropdownNavigationTest(unittest.TestCase):
    """Regression checks for the temporary horizontal sub-tab strip."""

    def test_sub_tab_strip_lives_below_main_navigation(self) -> None:
        """The strip must save left-column space while remaining contextual."""
        source = Path("ui_components/main_window_layout.py").read_text(encoding="utf-8")
        left_panel_source = source.split("def build_left_panel", 1)[1]

        self.assertIn("self.main_layout.addWidget(self.navigation_builder.build_sub_tabs())", source)
        self.assertNotIn("build_sub_tabs()", left_panel_source)

    def test_sub_tab_strip_uses_persisted_close_behavior(self) -> None:
        """A mode selection closes the strip only when persistence is disabled."""
        source = Path("ui_components/navigation.py").read_text(encoding="utf-8")

        self.assertIn("self.app.sub_tabs_frame.show()", source)
        self.assertIn("self.app.switch_sub_tab(mode)", source)
        self.assertIn("if not self.app.sub_tabs_persistent:", source)
        self.assertNotIn("self.app.switch_sub_tab(mode)\n        self.app.sub_tabs_frame.hide()", source)

    def test_sub_tabs_are_persistent_by_default(self) -> None:
        """The old auto-close default must not return."""
        source = Path("constants.py").read_text(encoding="utf-8")

        self.assertIn("SUB_TABS_PERSISTENT_DEFAULT = True", source)

    def test_mode_selection_applies_both_supported_behaviors(self) -> None:
        """Persistent mode stays open while auto-close mode hides after selection."""
        persistent_app = _NavigationAppProbe(True)
        auto_close_app = _NavigationAppProbe(False)

        NavigationBuilder(persistent_app)._on_sub_tab_clicked("Normal")
        NavigationBuilder(auto_close_app)._on_sub_tab_clicked("Normal")

        self.assertEqual(["Normal"], persistent_app.selected_modes)
        self.assertEqual(0, persistent_app.sub_tabs_frame.hide_calls)
        self.assertEqual(1, auto_close_app.sub_tabs_frame.hide_calls)

    def test_sub_tab_strip_builds_every_catalog_option(self) -> None:
        """Every mode must use its stable id and one shared button path."""
        source = Path("ui_components/navigation.py").read_text(encoding="utf-8")

        self.assertIn("for mode in modes:", source)
        self.assertIn("self.app.sub_tab_buttons[mode] = button", source)
        self.assertIn("mode_id=mode", source)
        self.assertNotIn("QComboBox", source)

    def test_multiple_tools_are_not_removed_with_the_sub_tab_row(self) -> None:
        """Multiple actions remain in an independent contextual toolbar."""
        source = Path("ui_components/navigation.py").read_text(encoding="utf-8")

        self.assertIn("build_workspace_tools", source)
        self.assertIn("self.app.page_builder._build_multiple_tools_bar(layout)", source)

    def test_viewport_actions_use_a_persistent_sub_tab_layout(self) -> None:
        """Dynamic mode refresh must not delete the three viewport actions."""
        source = Path("ui_components/navigation.py").read_text(encoding="utf-8")
        self.assertIn("self.app.sub_tabs_buttons_layout", source)
        self.assertIn("self.app.sub_tabs_actions_layout", source)
        self.assertIn("self._clear_layout(self.app.sub_tabs_buttons_layout)", source)
        self.assertIn("self._clear_layout(layout, delete_widgets=False)", source)


if __name__ == "__main__":
    unittest.main()
