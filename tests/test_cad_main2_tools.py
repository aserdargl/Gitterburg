"""Visible command regressions for the main2 CAD workbench."""

import unittest
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QWidget

from cad_workspace.cad_main_window import CadMainWindow
from cad_workspace.cad_export_service import CadExportService
from cad_workspace.cad_mesh_preparation import CadMeshPreparationService
from cad_workspace.cad_recompute_service import CadRecomputeService
from cad_workspace.command_registry import COMMAND_TABS, PARAMETER_COMMANDS
from cad_workspace.command_ribbon import CommandRibbon
from cad_workspace.constants import (
    BOOLEAN_RESULT_MODES, BOOLEAN_UNION, COMMAND_BOX, COMMAND_CHAMFER, COMMAND_CUT,
    COMMAND_CYLINDER, COMMAND_EXTRUDE, COMMAND_FILLET, COMMAND_LOFT, COMMAND_MOVE,
    COMMAND_PATTERN, COMMAND_REVOLVE, COMMAND_SHELL, COMMAND_SPHERE, COMMAND_START_SKETCH,
    COMMAND_SWEEP, WINDOW_TITLE,
)
from cad_workspace.document import CadDocument
from cad_workspace.models import ProfileKind, SketchProfile
from cad_workspace.ocp_cad_kernel import OcpCadKernel
from cad_workspace.properties_panel import PropertiesPanel
from cad_workspace.shape_metrics import shape_volume
from services.result import Result


class CadMain2ToolsTest(unittest.TestCase):
    """Ensure backend CAD operations remain reachable from main2."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_ribbon_exposes_primitive_and_move_commands(self) -> None:
        """The main2 ribbon must retain every newly wired CAD command."""
        callbacks = {name: lambda: None for name in _command_names()}
        ribbon = CommandRibbon(callbacks)
        commands = (
            COMMAND_BOX, COMMAND_CYLINDER, COMMAND_SPHERE, COMMAND_MOVE,
            COMMAND_REVOLVE, COMMAND_SWEEP, COMMAND_LOFT, COMMAND_SHELL, COMMAND_PATTERN,
        )
        for command in commands:
            self.assertIn(command, ribbon._buttons)

    def test_features_tab_is_removed_and_start_sketch_leads_sketch_tab(self) -> None:
        """Start Sketch must be the first Sketch command without a legacy Features tab."""
        callbacks = {name: lambda: None for name in _command_names()}
        ribbon = CommandRibbon(callbacks)
        self.assertNotIn("Features", ribbon._tab_indices)
        self.assertEqual(0, ribbon._tab_indices["Sketch"])
        self.assertEqual(COMMAND_START_SKETCH, COMMAND_TABS["Sketch"][0].identifier)

    def test_every_3d_feature_button_opens_its_property_manager(self) -> None:
        """Every visible 3D feature button must provide an actionable property surface."""
        window = _main_window()
        commands = (
            COMMAND_EXTRUDE, COMMAND_CUT, COMMAND_FILLET, COMMAND_CHAMFER, COMMAND_MOVE,
            COMMAND_REVOLVE, COMMAND_SWEEP, COMMAND_LOFT, COMMAND_SHELL, COMMAND_PATTERN,
        )
        for command in commands:
            window.ribbon._buttons[command].click()
            self.assertEqual(command, window.pending_command)
            self.assertIs(window.properties, window.manager_tabs.currentWidget())
            self.assertEqual(PARAMETER_COMMANDS[command].title, window.properties.title.text())
        window.close()

    def test_box_properties_expose_dimensions_position_and_booleans(self) -> None:
        """Box creation must expose all inputs needed for a useful Boolean tool."""
        panel = PropertiesPanel(lambda: None, lambda: None)
        panel.show_parameter(PARAMETER_COMMANDS[COMMAND_BOX])
        self.assertEqual({"width", "depth", "height", "x", "y", "z"}, set(panel.parameter_values()))
        self.assertEqual(BOOLEAN_RESULT_MODES, tuple(panel.result_choice.itemText(i) for i in range(panel.result_choice.count())))

    def test_main2_box_and_union_commands_update_exact_body(self) -> None:
        """Visible primitive commands must reach the exact CAD kernel."""
        window = _main_window()
        window._begin_parameter_command(COMMAND_BOX)
        window._apply_property_command()
        first_volume = shape_volume(window.document.solid_shape)
        window._begin_parameter_command(COMMAND_BOX)
        window.properties.result_choice.setCurrentText(BOOLEAN_UNION)
        window.properties._inputs["x"].setValue(20.0)
        window._apply_property_command()
        self.assertGreater(shape_volume(window.document.solid_shape), first_volume)
        self.assertEqual("Box2 [Union]", window.document.features[-1].name)
        window.close()
        self.app.processEvents()

    def test_extrude_button_opens_settings_with_sketch_selection(self) -> None:
        """Extrude must open its PropertyManager without tree reselection."""
        document = _document_with_two_sketches()
        document.select_feature("plane:xy")
        window = _main_window(document)
        window.ribbon._buttons[COMMAND_EXTRUDE].click()
        _assert_extrude_settings(self, window)
        _assert_first_sketch_is_applied(self, window)
        window.close()
        self.app.processEvents()

    def test_extrude_and_cut_buttons_commit_exact_features(self) -> None:
        """Extrude and Cut must execute through their visible buttons and Accept action."""
        extrude = _main_window(_document_with_profile(_rectangle_profile()))
        _click_and_accept(extrude, COMMAND_EXTRUDE)
        self.assertEqual("Extrude", extrude.document.features[-1].feature_type)
        extrude.close()
        cut = _window_with_box_and_profile(_circle_profile())
        _click_and_accept(cut, COMMAND_CUT)
        self.assertEqual("Cut", cut.document.features[-1].feature_type)
        cut.close()

    def test_remaining_solid_feature_buttons_commit_exact_features(self) -> None:
        """Every body-based 3D feature must execute through the visible command path."""
        for command in (COMMAND_FILLET, COMMAND_CHAMFER, COMMAND_PATTERN):
            with self.subTest(command=command):
                window = _window_with_box()
                _click_and_accept(window, command)
                self.assertEqual(PARAMETER_COMMANDS[command].title, window.document.features[-1].feature_type)
                window.close()
        shell = _window_with_box()
        shell._select_brep_face(6)
        _click_and_accept(shell, COMMAND_SHELL)
        self.assertEqual("Shell", shell.document.features[-1].feature_type)
        shell.close()

    def test_profile_feature_buttons_commit_exact_features(self) -> None:
        """Revolve, Sweep, and Loft must execute through the visible command path."""
        profiles = {
            COMMAND_REVOLVE: _rectangle_profile(),
            COMMAND_SWEEP: _circle_profile(),
            COMMAND_LOFT: _circle_profile(),
        }
        for command, profile in profiles.items():
            with self.subTest(command=command):
                window = _main_window(_document_with_profile(profile))
                _click_and_accept(window, command)
                self.assertEqual(PARAMETER_COMMANDS[command].title, window.document.features[-1].feature_type)
                window.close()

    def test_feature_edit_recomputes_and_undo_restores_body(self) -> None:
        """Property edits must rebuild history and participate in undo/redo."""
        window = _main_window()
        window._begin_parameter_command(COMMAND_BOX)
        window._apply_property_command()
        original_volume = shape_volume(window.document.solid_shape)
        window.feature_tree.select_feature("box:1")
        window.properties._inputs["width"].setValue(80.0)
        window._apply_property_command()
        self.assertGreater(shape_volume(window.document.solid_shape), original_volume)
        window._undo()
        self.assertAlmostEqual(original_volume, shape_volume(window.document.solid_shape))
        window._redo()
        self.assertGreater(shape_volume(window.document.solid_shape), original_volume)
        window.close()
        self.app.processEvents()

    def test_exact_face_selection_is_visible_in_properties(self) -> None:
        """A mapped BRep face pick must be shown to the user."""
        window = _main_window()
        window._select_brep_face(4)
        self.assertEqual("Face 4", window.properties.title.text())
        self.assertIn("Face 4", window.statusBar().currentMessage())
        window.close()


def _command_names() -> tuple[str, ...]:
    from cad_workspace.command_registry import COMMAND_TABS

    return tuple(item.identifier for definitions in COMMAND_TABS.values() for item in definitions)


def _document_with_two_sketches() -> CadDocument:
    document = CadDocument()
    for size in (4.0, 8.0):
        document.start_sketch()
        document.set_profile(SketchProfile(ProfileKind.CIRCLE, (0.0, 0.0), (size, 0.0)))
        document.finish_sketch()
        document.select_feature("plane:xy")
    return document


def _document_with_profile(profile: SketchProfile) -> CadDocument:
    document = CadDocument()
    document.start_sketch()
    document.set_profile(profile)
    document.finish_sketch()
    return document


def _window_with_box() -> CadMainWindow:
    window = _main_window()
    _click_and_accept(window, COMMAND_BOX)
    return window


def _window_with_box_and_profile(profile: SketchProfile) -> CadMainWindow:
    window = _window_with_box()
    window.document.select_feature("plane:xy")
    window.document.start_sketch()
    window.document.set_profile(profile)
    window.document.finish_sketch()
    window._refresh_context()
    return window


def _click_and_accept(window: CadMainWindow, command: str) -> None:
    window.ribbon._buttons[command].click()
    window._apply_property_command()


def _rectangle_profile() -> SketchProfile:
    return SketchProfile(ProfileKind.RECTANGLE, (4.0, 4.0), (8.0, 8.0))


def _circle_profile() -> SketchProfile:
    return SketchProfile(ProfileKind.CIRCLE, (10.0, 10.0), (14.0, 10.0))


def _assert_extrude_settings(test: unittest.TestCase, window: CadMainWindow) -> None:
    choices = window.properties.sketch_choice
    test.assertEqual(WINDOW_TITLE, window.windowTitle())
    test.assertEqual(COMMAND_EXTRUDE, window.pending_command)
    test.assertIs(window.properties, window.manager_tabs.currentWidget())
    test.assertEqual(("sketch:1", "sketch:2"), tuple(choices.itemData(i) for i in range(choices.count())))


def _assert_first_sketch_is_applied(test: unittest.TestCase, window: CadMainWindow) -> None:
    captured = []
    window.properties.sketch_choice.setCurrentIndex(0)
    window.cad_kernel.extrude = lambda profile, _depth, _base: captured.append(profile) or Result.ok(object())
    window._apply_property_command()
    test.assertEqual((4.0, 0.0), captured[0].second)


class _MeshBackend:
    def weld_vertices(self, *_arguments):
        return None


def _main_window(document: CadDocument | None = None) -> CadMainWindow:
    kernel = OcpCadKernel()
    with patch("cad_workspace.cad_main_window.CadViewport", _FakeViewport):
        return CadMainWindow(
            document or CadDocument(), kernel, CadMeshPreparationService(_MeshBackend()), CadRecomputeService(kernel),
            CadExportService(kernel),
        )


class _Signal:
    def __init__(self) -> None:
        self.callback = None

    def connect(self, callback) -> None:
        self.callback = callback

    def emit(self, *values) -> None:
        if self.callback is not None:
            self.callback(*values)


class _FakeViewport(QWidget):
    def __init__(self, *_arguments) -> None:
        super().__init__()
        self.point_clicked = _Signal()
        self.pointer_moved = _Signal()
        self.sketch_selected = _Signal()
        self.face_selected = _Signal()

    def show_solid(self, _shape):
        return Result.ok("test mesh")

    def __getattr__(self, _name):
        return lambda *_arguments, **_keywords: None


if __name__ == "__main__":
    unittest.main()
