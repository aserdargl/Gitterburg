"""Section dialogs, signals, precision, styling, and geometry contracts."""
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractItemView, QApplication, QLabel, QPushButton, QSpinBox, QWidget
from constants import (SECTION_POSITION_MIN, SECTION_POSITION_MAX, SECTION_ANALYSIS_SAMPLE_MIN,
                       SECTION_ANALYSIS_SAMPLE_MAX, SECTION_ADVANCED_PRECISION_SPINBOX_WIDTH, C_BTN_GREEN)
from source_behavior_fixtures import clean_widgets as clean_widgets
from ui_components.appearance_section_mixin import AppearanceSectionMixin, _SectionProfileWorker
from ui_components.section_control_dialog import SectionControlDialog, SectionAdvancedPage
from ui_components.custom_widgets import _NoScrollSlider
from ui_components.render_mixin import RenderMixin

class SectionHost(AppearanceSectionMixin, QWidget):
    def __init__(self):
        super().__init__()
        self.section_enabled = True
        self.section_axis = "Z"
        self.section_position = 50
        self.current_mesh = object()
        self.current_model = None
        self.section_area_is_exact = False
        self.section_control_dialog = None
        self.current_mode = "Normal"
        self.status = Mock()
        self._refresh_section_controls = Mock()
        self._apply_fast_section_plane = Mock(return_value=True)
        self.apply_render_settings = Mock()

@pytest.fixture
def host(clean_widgets, monkeypatch):
    # Window-size persistence is an independent dependency; never alter user settings.
    monkeypatch.setattr("ui_components.section_control_dialog.bind_window_size_state", lambda *a: None)
    monkeypatch.setattr("ui_components.appearance_section_mixin.bind_window_size_state", lambda *a: None)
    instance = SectionHost()
    yield instance
    instance._close_section_profile_worker()

@pytest.fixture
def dialogs(host):
    control = SectionControlDialog(host)
    return host, control, control.advanced_page

def test_section_tab_owns_slider_and_cut_color(dialogs):
    host, control, _ = dialogs
    assert control.parentWidget() is host
    assert isinstance(control.slider, _NoScrollSlider)
    host._apply_section_plane_now = Mock()
    control.sync_from_app()
    assert not control.color_combo.isEnabled()
    control.cap_checkbox.click()
    assert host.section_cap_enabled
    host._apply_section_plane_now.assert_called_once_with()
    control.sync_from_app()
    assert control.color_combo.isEnabled()
    index = control.color_combo.findText("Blue")
    control.color_combo.activated.emit(index)
    assert host.section_cap_color == "#2A4D78"
    host._set_section_cap_color("#123456")
    control.sync_from_app()
    assert control.color_combo.currentData() == "#123456"


def test_section_axis_and_position_controls_share_the_same_start(dialogs):
    _, control, _ = dialogs
    control.show()
    QApplication.processEvents()
    assert control.minus_button.x() == control.axis_buttons["X"].x()
    position_controls = (control.minus_button, control.plus_button, control.spin)
    assert len({widget.y() for widget in position_controls}) == 1
    assert len({widget.height() for widget in position_controls}) == 1


def test_section_percent_control_uses_zero_to_hundred(dialogs):
    host, control, _ = dialogs
    assert (control.spin.minimum(), control.spin.maximum()) == (SECTION_POSITION_MIN, SECTION_POSITION_MAX)
    for value in (0, 25, 100):
        host.section_position = value
        control.sync_from_app()
        assert control.spin.value() == control.slider.value() == value
    control.spin.setValue(37)
    assert host.section_position == 37
    control.axis_buttons["X"].click()
    assert host.section_axis == "X"
    renderer = RenderMixin()
    renderer.current_mesh = SimpleNamespace(bounds=(0, 10, 0, 20, 0, 40))
    renderer.section_axis = "Z"
    renderer.section_position = 25
    normal, origin = renderer._section_plane_definition()
    assert tuple(normal) == (0, 0, 1)
    assert tuple(origin) == (5, 10, 10)

def test_advanced_tab_shares_the_section_window_width(dialogs):
    host, control, advanced = dialogs
    from constants import SECTION_DIALOG_WIDTH

    host._section_advanced_sample_options = lambda: [(0, "Sample 1")]
    control.sync_from_app()
    control.show()
    QApplication.processEvents()
    assert control.width() == SECTION_DIALOG_WIDTH
    for width in (SECTION_DIALOG_WIDTH, 600):
        control.resize(width, control.height())
        for index in (1, 0):
            control.tabs.setCurrentIndex(index)
            QApplication.processEvents()
            assert control.width() == width
            assert advanced.isVisible() == (index == 1)
            if index == 1:
                bottom = advanced.export_button.mapTo(control, advanced.export_button.rect().bottomLeft())
                assert control.rect().contains(bottom)
    host.current_mesh = None
    control.sync_from_app()
    assert not control.tabs.isTabEnabled(1)

def test_section_dialog_close_disables_section_button(host):
    host.open_section_control_dialog()
    host._apply_fast_section_plane.reset_mock()
    host.section_control_dialog.reject()
    assert not host.section_enabled
    host._refresh_section_controls.assert_called()
    host._apply_fast_section_plane.assert_called_once_with()

def test_section_button_opens_dialog_before_rendering(host, monkeypatch):
    queued = []
    monkeypatch.setattr("ui_components.appearance_section_mixin.QTimer.singleShot", lambda delay, call: queued.append((delay, call)))
    host._on_section_button_toggled(True)
    assert host.section_control_dialog.isVisible()
    host._apply_fast_section_plane.assert_not_called()
    assert len(queued) == 1 and queued[0][0] == 0
    queued[0][1]()
    host._apply_fast_section_plane.assert_called_once_with()

def test_section_drag_throttles_without_restarting_active_frame(host):
    from constants import SECTION_RENDER_DEBOUNCE_MS, SECTION_PREVIEW_RENDER_DEBOUNCE_MS
    assert SECTION_RENDER_DEBOUNCE_MS == 35
    assert SECTION_PREVIEW_RENDER_DEBOUNCE_MS == 60
    host._schedule_section_render()
    timer = host._section_render_timer
    assert timer.isActive() and timer.interval() == 35
    remaining = timer.remainingTime()
    host._schedule_section_render()
    assert timer.remainingTime() <= remaining
    timer.stop()
    host._on_section_slider_pressed()
    assert host._section_interaction_active
    host._on_section_slider_released()
    assert not host._section_interaction_active
    host._apply_fast_section_plane.assert_called_once_with()

def test_section_profile_precision_axis_range_and_samples(dialogs):
    host, _, advanced = dialogs
    assert (advanced.precision_spin.minimum(), advanced.precision_spin.maximum()) == (SECTION_ANALYSIS_SAMPLE_MIN, SECTION_ANALYSIS_SAMPLE_MAX)
    assert advanced.precision_spin.width() == SECTION_ADVANCED_PRECISION_SPINBOX_WIDTH
    requested = SECTION_ANALYSIS_SAMPLE_MIN + 10
    advanced.precision_spin.setValue(requested)
    assert advanced.profile_sample_count() == requested
    advanced.start_percent_spin.setValue(80)
    advanced.end_percent_spin.setValue(20)
    assert (advanced.profile_start_percent(), advanced.profile_end_percent()) == (20, 80)
    for action in advanced.axis_menu.actions():
        action.defaultWidget().click()
        assert advanced.analysis_axis() == action.text()
    assert advanced.axis_button.size().width() == 42
    assert advanced.selected_sample_index() is None
    advanced.set_sample_options([(0, "S1"), (2, "S3")], 2)
    assert advanced.selected_sample_index() == 2
    advanced.set_sample_options([], 0)
    assert advanced.selected_sample_index() is None

def test_section_advanced_calculate_button_starts_only_on_click(host):
    host._start_section_profile_worker = Mock()
    host.open_section_control_dialog()
    host.section_control_dialog.tabs.setCurrentIndex(1)
    dialog = host.section_control_dialog.advanced_page
    host._start_section_profile_worker.assert_not_called()
    assert dialog.calculate_button.isEnabled()
    dialog.calculate_button.click()
    host._start_section_profile_worker.assert_called_once_with(dialog)
    assert not dialog.calculate_button.isEnabled()

def test_section_dialog_restores_normal_and_maximized_geometry(host, tmp_path, monkeypatch):
    from services.window_size_state import bind_window_size_state

    monkeypatch.setattr(
        "ui_components.section_control_dialog.bind_window_size_state",
        lambda window, key: bind_window_size_state(window, key, tmp_path / "geometry.json"),
    )
    dialog = SectionControlDialog(host)
    dialog.resize(630, 460)
    dialog.move(65, 80)
    dialog.show()
    QApplication.processEvents()
    normal = dialog.geometry()
    dialog.showMaximized()
    QApplication.processEvents()
    dialog.close()
    reopened = SectionControlDialog(host)
    reopened.show()
    QApplication.processEvents()
    assert reopened.isMaximized()
    reopened.showNormal()
    QApplication.processEvents()
    assert reopened.geometry() == normal

def test_section_advanced_shows_green_progress_bar(dialogs):
    _, control, dialog = dialogs
    control.tabs.setCurrentIndex(1)
    dialog.ensurePolished()
    dialog.set_profile_progress(3, 4)
    assert dialog.progress_bar.value() == 75
    assert "75%" in dialog.status_label.text()
    assert dialog.progress_bar.objectName() == "sectionAdvancedProgressBar"
    control.resize(920, 680)
    control.show()
    image = dialog.progress_bar.grab().toImage()
    assert any(image.pixelColor(x, image.height() // 2).name().lower() == C_BTN_GREEN.lower() for x in range(image.width() // 2))

def test_section_advanced_buttons_labels_alignment_and_steppers(dialogs):
    _, control, dialog = dialogs
    control.tabs.setCurrentIndex(1)
    dialog.set_sample_options([(0, "Sample 1"), (1, "Sample 2")], 1)
    control.resize(control.minimumSizeHint())
    control.show()
    QApplication.processEvents()
    fields = (dialog.sample_combo, dialog.axis_button, dialog.start_percent_spin,
              dialog.end_percent_spin, dialog.precision_spin)
    assert all(dialog.rect().contains(field.mapTo(dialog, field.rect().bottomRight())) for field in fields)
    assert len({field.mapTo(dialog, field.rect().topLeft()).y() for field in fields}) == 1
    assert len({field.height() for field in fields}) == 1
    assert all(label.height() >= label.sizeHint().height()
               for label in dialog.findChildren(QLabel, "sectionAdvancedControlLabel"))
    assert dialog.calculate_button.y() == dialog.export_button.y()
    for button, name in ((dialog.calculate_button, "sectionAdvancedCalculateButton"), (dialog.export_button, "sectionAdvancedExportButton")):
        assert button.objectName() == name
        assert button.parentWidget().objectName() == "sectionCommandPanel"
        assert button.height() == dialog.axis_button.height()
    for panel in (fields[0].parentWidget().parentWidget(), dialog.chart, dialog.table,
                  dialog.calculate_button.parentWidget()):
        assert dialog.rect().contains(panel.geometry())
    assert dialog.chart.geometry().bottom() < dialog.table.geometry().top()
    assert not any(button.text() == "Close" for button in dialog.findChildren(QPushButton))
    for label in dialog.findChildren(QLabel, "sectionAdvancedControlLabel"):
        label.ensurePolished()
        assert not label.font().bold()
    for spin in (dialog.precision_spin, dialog.start_percent_spin, dialog.end_percent_spin):
        assert spin.property("stepperFamily") == "GitterburgCompactStepper"
        assert spin.buttonSymbols() == QSpinBox.UpDownArrows
        margins = spin.lineEdit().textMargins()
        assert (margins.left(), margins.top(), margins.right(), margins.bottom()) == (0, 0, 0, 0)

def test_section_advanced_table_is_range_selectable_and_copyable(dialogs):
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QTableWidgetSelectionRange
    _, _, dialog = dialogs
    profile = [(0.125, 1.0), (0.375, 2.0), (0.625, None)]
    dialog.set_profile(profile)
    assert dialog.chart.profile == profile
    assert dialog.table.rowCount() == 3 and dialog.table.columnCount() == 2
    assert dialog.table.selectionMode() == QAbstractItemView.ExtendedSelection
    assert dialog.table.selectionBehavior() == QAbstractItemView.SelectItems
    assert float(dialog.table.item(0, 0).text()) == pytest.approx(0.12)
    dialog.table.setRangeSelected(QTableWidgetSelectionRange(0, 0, 1, 1), True)
    QTest.keyClick(dialog.table, Qt.Key_C, Qt.ControlModifier)
    assert QApplication.clipboard().text() == dialog.table.selected_cells_text()
    assert "1.000000" in QApplication.clipboard().text()

def test_section_profile_worker_uses_selected_percent_range():
    worker = _SectionProfileWorker(None, "Y", 20, 10, 3, 1)
    assert worker.axis == "Y"
    assert [worker._profile_position(i) for i in range(3)] == [20, 15, 10]
    worker = _SectionProfileWorker(None, "Z", 0, 1, 4, 1)
    assert worker._profile_position(1) == pytest.approx(1 / 3)

def test_section_profile_chart_uses_academic_axes_and_grid(dialogs):
    from constants import SECTION_PROFILE_TICK_COUNT, SECTION_PROFILE_TITLE, SECTION_PROFILE_X_LABEL, SECTION_PROFILE_Y_LABEL
    _, _, dialog = dialogs
    chart = dialog.chart
    painter = Mock()
    chart.resize(600, 240)
    bounds = (0, 100, 0, 10)
    plot = chart._plot_rect(bounds)
    chart._draw_chart_frame(painter, plot, bounds)
    labels = [str(call.args[-1]) for call in painter.drawText.call_args_list]
    assert SECTION_PROFILE_TITLE in labels and SECTION_PROFILE_X_LABEL in labels
    assert any(SECTION_PROFILE_Y_LABEL in label for label in labels)
    assert painter.drawLine.call_count == SECTION_PROFILE_TICK_COUNT * 2 + 2
    painter.reset_mock()
    chart._draw_profile_line(painter, plot, bounds, [(0, 1), (100, 9)])
    painter.drawPath.assert_called_once()
    assert painter.drawEllipse.call_count == 2

def test_cut_surface_actor_colors_and_clears_on_disable():
    import pyvista as pv
    from vtkmodules.vtkRenderingCore import vtkActor, vtkPolyDataMapper

    host = RenderMixin()
    host.current_mesh = pv.Cube().triangulate()
    host.section_enabled = True
    host.section_cap_enabled = True
    host.section_cap_color = "#2A4D78"
    host._refresh_embedded_preview = Mock()
    host.plotter = SimpleNamespace(renderer=Mock(), render=Mock())
    actor = vtkActor()
    actor.SetMapper(vtkPolyDataMapper())
    host.current_mesh_actor = actor

    cap = host._cross_section_mesh((0, 0, 1), (0, 0, 0))
    host._show_section_cap_mesh(cap)
    cap_actor = host.current_section_cap_actor
    assert cap_actor.GetProperty().GetColor() == pytest.approx(pv.Color("#2A4D78").float_rgb)
    assert not cap_actor.GetPickable()
    host.plotter.renderer.AddActor.assert_called_once_with(cap_actor)
    host.section_enabled = False
    assert host._apply_fast_section_plane()
    assert host.current_section_cap_actor is None
    host.plotter.renderer.RemoveActor.assert_called_once_with(cap_actor)


def test_cut_face_mesh_is_surface_fill_not_slab():
    import pyvista as pv
    host = RenderMixin()
    host.current_mesh = pv.Cube().triangulate()
    cap = host._cross_section_mesh((0, 0, 1), (0, 0, 0))
    assert cap is not None and cap.n_cells > 0
    assert np.ptp(cap.points[:, 2]) < 1e-6
    assert cap.area == pytest.approx(1.0), "PRODUCTION BUG: unit cube central planar section must have area 1 mm2; actual fill has area %s mm2" % cap.area




def test_display_dialog_section_cut_controls_stay_inline(appearance):
    window = appearance
    from PySide6.QtWidgets import QHBoxLayout
    from constants import APPEARANCE_SECTION_GROUP_HEIGHT
    group = window.section_group
    assert isinstance(group.layout(), QHBoxLayout)
    assert group.height() == APPEARANCE_SECTION_GROUP_HEIGHT
    assert group.layout().alignment() == Qt.AlignLeft | Qt.AlignTop
    assert group.layout().indexOf(window.section_toggle) >= 0
    assert group.layout().indexOf(window.section_controls_button) >= 0
    assert not hasattr(window, "section_quick_slider")
    assert not hasattr(window, "section_cap_color_button")
    assert not hasattr(window, "section_cap_actor")
    color_parent = window.color_pick_button.parentWidget()
    assert color_parent is not None
    appearance = window._project_appearance_state()
    assert appearance["section_cap_enabled"] is False
    assert appearance["surface_mesh_edge_color"] == window.surface_mesh_edge_color
    assert appearance["surface_mesh_edge_opacity"] == window.surface_mesh_edge_opacity


def test_tetrahedral_section_always_uses_cell_edges():
    import pyvista as pv
    from services.result import Result
    from unittest.mock import patch
    host = RenderMixin()
    host.section_enabled = True
    host.current_solid_mesh = object()
    host.current_section_volume_edges_actor = None
    host.plotter = SimpleNamespace(renderer=Mock())
    normal, origin = (0, 0, 1), (0, 0, 0)
    host._section_plane_definition = lambda: (normal, origin)
    edges = pv.Line((0, 0, 0), (1, 0, 0))
    with patch("services.tetrahedral_section_mesh.tetrahedral_section_edges", return_value=Result.ok(edges)) as section:
        host._sync_solid_volume_section()
    section.assert_called_once_with(host.current_solid_mesh, normal, origin)
    actor = host.current_section_volume_edges_actor
    assert actor is not None
    assert actor.GetMapper().GetInput().GetNumberOfCells() == edges.n_cells
    host.plotter.renderer.AddActor.assert_called_once_with(actor)


def test_cut_face_prefers_exact_signed_field_and_avoids_fill_holes(monkeypatch):
    import pyvista as pv
    host = RenderMixin()
    host.current_mesh = pv.Cube().triangulate()
    expected = pv.Plane().triangulate()
    host._cross_section_field_mesh = Mock(return_value=expected)
    host._cross_section_lines = Mock(side_effect=AssertionError("Exact signed field must precede polygon reconstruction"))
    monkeypatch.setattr(pv.PolyData, "fill_holes", Mock(side_effect=AssertionError("Slider sections must not rebuild capped geometry")))
    result, exact = host._cross_section_mesh_with_quality((0, 0, 1), (0, 0, 0))
    assert result is expected and exact


def test_multiple_section_profile_uses_selected_region_mesh(host):
    import pyvista as pv
    from services.multiple_design_constants import MULTIPLE_OVERLAY_MODE, MULTIPLE_OVERLAY_MODE_KEY, MULTIPLE_OVERLAY_REGIONS_KEY
    mesh = pv.Plane(i_resolution=1, j_resolution=1).triangulate()
    host.current_mesh = mesh
    host.current_model = SimpleNamespace(overlay_info={MULTIPLE_OVERLAY_MODE_KEY: MULTIPLE_OVERLAY_MODE,
                                                      MULTIPLE_OVERLAY_REGIONS_KEY: [{"start": 0, "end": 1}, {"start": 1, "end": 2}]})
    selected = host._section_profile_mesh(1)
    assert selected.n_cells == 1
    assert selected.area == pytest.approx(mesh.extract_cells([1]).area)
    assert host._section_profile_mesh(None) is mesh
    assert host._section_profile_mesh(9) is None
    assert host._section_advanced_sample_options() == []
    host.current_mode = "Multiple"
    assert len(host._section_advanced_sample_options()) == 2


def test_profile_worker_keeps_dialog_axis_range_precision_and_sample(host, monkeypatch):
    from PySide6.QtCore import QObject, Signal

    class DormantThread(QObject):
        started = Signal()
        finished = Signal()

        def __init__(self, parent):
            super().__init__(parent)
            self.start = Mock()

        def quit(self):
            # Deliver the lifecycle signal, including retained-wrapper cleanup.
            self.finished.emit()
    worker_factory = Mock()
    monkeypatch.setattr("ui_components.appearance_section_mixin.QThread", DormantThread)
    monkeypatch.setattr("ui_components.appearance_section_mixin._SectionProfileWorker", worker_factory)
    dialog = SectionAdvancedPage(host)
    dialog._set_axis_button_text("Y")
    dialog.start_percent_spin.setValue(20)
    dialog.end_percent_spin.setValue(70)
    dialog.precision_spin.setValue(101)
    dialog.set_sample_options([(2, "S3")], 2)
    host._start_section_profile_worker(dialog)
    worker_factory.assert_called_once_with(host, "Y", 20, 70, 101, 1, 2)
    worker_factory.return_value.moveToThread.assert_called_once_with(host._section_profile_thread)
    host._section_profile_thread.start.assert_called_once_with()
    host._close_section_profile_worker()


def test_section_advanced_compact_stepper_assets_exist():
    from pathlib import Path
    for name in ("spin-up-blue.svg", "spin-down-blue.svg"):
        assert Path("assets/images", name).is_file()


@pytest.mark.parametrize("name", ["section_toggle", "section_controls_button"])
def test_inline_section_buttons_keep_their_fixed_height(appearance, name):
    window = appearance
    from constants import APPEARANCE_SECTION_BUTTON_HEIGHT
    if not hasattr(window, "section_toggle"):
        window._build_appearance_dialog()
    button = getattr(window, name)
    expected = APPEARANCE_SECTION_BUTTON_HEIGHT
    button.ensurePolished()
    minimum, maximum = button.minimumHeight(), button.maximumHeight()
    # Keep failed assertion reports independent of deleted PySide wrappers.
    del button, window, appearance
    assert minimum == maximum == expected, (
        f"PRODUCTION BUG: {name} must keep fixed height {expected}px; "
        f"actual minimum={minimum}px, maximum={maximum}px. "
        "Appearance button padding conflicts with its fixed geometry."
    )


@pytest.fixture
def appearance(host):
    from types import MethodType
    from styles import get_global_stylesheet
    from ui_components.main_window_layout import MainWindowLayoutMixin
    from ui_components.main_window_project_state_mixin import MainWindowProjectStateMixin
    host.setStyleSheet(get_global_stylesheet())
    host.current_language = "EN"
    host.current_color = "#ffffff"
    host.current_tone = host.current_lighting = 0
    host.designer_render_enabled = False
    host.gradient_enabled = host.csa_enabled = host.field_view_enabled = False
    host.material_opacity = host.surface_mesh_edge_opacity = 100
    host.surface_mesh_edge_color = "#1f2937"
    host.surface_mesh_edges_enabled = False
    for name in ("select_color", "reset_material_color_to_default", "on_tone_changed", "on_lighting_changed",
                 "on_designer_render_toggled", "_fast_update_color", "_update_key_light",
                 "on_material_opacity_changed", "_set_surface_mesh_edge_opacity", "_set_surface_mesh_edge_color",
                 "on_surface_mesh_edges_toggled"):
        setattr(host, name, Mock())
    for owner_type, names in ((MainWindowLayoutMixin, ("_make_display_mesh_edges_button", "_register_surface_mesh_edge_button")),
                              (MainWindowProjectStateMixin, ("_project_appearance_state", "_project_camera_views"))):
        for name in names:
            setattr(host, name, MethodType(getattr(owner_type, name), host))
    host._build_appearance_dialog()
    host.appearance_dialog.ensurePolished()
    return host


@pytest.mark.parametrize("scale", [0.01, 1.0, 100.0])
def test_section_polygon_fill_preserves_circular_hole(scale):
    import pyvista as pv

    ring = pv.Disc(inner=0.4, outer=1.0, r_res=1, c_res=128)
    outer = np.linalg.norm(ring.points[:, :2], axis=1) > 0.9
    ring.points[outer, :2] /= np.max(np.abs(ring.points[outer, :2]), axis=1)[:, None]
    plate = ring.extrude((0, 0, 1), capping=True).translate((0, 0, -0.5))
    plate.points *= scale
    host = RenderMixin()
    lines = host._cross_section_lines(plate.triangulate(), (0, 0, 1), (0, 0, 0))
    cap = host._section_fill_polygon_mesh(lines, (0, 0, 1))
    hole_area = 128 * 0.4**2 * np.sin(2 * np.pi / 128) / 2
    assert cap is not None
    assert cap.area == pytest.approx((4 - hole_area) * scale**2, rel=1e-6)
    for x, y in ((0, 0), (0.2, 0), (-0.2, 0.1), (0, -0.2)):
        hits, _ = cap.ray_trace((x * scale, y * scale, -scale), (x * scale, y * scale, scale))
        assert len(hits) == 0, "The circular pore must remain empty"


@pytest.mark.parametrize("normal", [(0, 0, 1), (0, 1, 0)])
def test_section_polygon_fill_preserves_disjoint_boxes(normal):
    import pyvista as pv

    boxes = pv.Cube(center=(-1, 0, 0)).merge(pv.Cube(center=(1, 0, 0))).triangulate()
    host = RenderMixin()
    lines = host._cross_section_lines(boxes, normal, (0, 0, 0))
    cap = host._section_fill_polygon_mesh(lines, normal)
    assert cap is not None
    assert cap.area == pytest.approx(2.0)
    hits, _ = cap.ray_trace(-np.asarray(normal), np.asarray(normal))
    assert len(hits) == 0, "The gap between disconnected solids must remain empty"


@pytest.mark.parametrize("checked_axis", [None, "Y"])
def test_inline_section_axis_buttons_match_section_row_height(appearance, checked_axis):
    """X/Y/Z must share the 24 px row height so the Section Cut row stays aligned."""
    window = appearance
    from constants import APPEARANCE_SECTION_AXIS_BUTTON_SIZE, APPEARANCE_SECTION_BUTTON_HEIGHT
    if not hasattr(window, "section_toggle"):
        window._build_appearance_dialog()
    if checked_axis is not None:
        window.section_enabled = True
        window._set_section_axis(checked_axis)
    heights = []
    for button in window.section_axis_buttons.values():
        button.ensurePolished()
        heights.append((button.text(), button.minimumHeight(), button.maximumHeight()))
    expected = APPEARANCE_SECTION_AXIS_BUTTON_SIZE
    assert expected == APPEARANCE_SECTION_BUTTON_HEIGHT
    assert all(low == high == expected for _, low, high in heights), heights
