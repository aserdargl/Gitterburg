"""Focused widget regressions for Fusion structure cards."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PySide6.QtWidgets import QApplication, QComboBox, QLabel, QVBoxLayout, QWidget

from services.fusion_mode_constants import is_fusion_mode
from services.model_service_constants import CORE_LAYER_ENABLED_KEY
from ui_components.fusion_card_builders import make_structure_card
from ui_components.mode_page_sequential_mixin import ModePageSequentialMixin
from ui_components.fusion_structure_size_controls import attach_fusion_structure_size_controls


def _combo(items):
    combo = QComboBox()
    combo.addItems(items)
    return combo


def _replace_items(combo, items):
    combo.clear()
    combo.addItems(items)


def _builder():
    builder = Mock()
    builder.app = SimpleNamespace(inputs={}, hybrid_card_alpha=62, live_preview_policy=Mock())
    builder._is_fusion_mode = is_fusion_mode
    builder._family_for_mode.return_value = 'tpms'
    builder._family_label_from_key.return_value = 'TPMS'
    builder._family_key_from_text.return_value = 'tpms'
    builder._make_combo = _combo
    builder._replace_combo_items = _replace_items
    builder._fusion_items_for_family.return_value = ['Gyroid', 'Diamond']
    builder._combo_width_px.return_value = 110
    builder._input_text_font_px.return_value = 11
    builder._density_thickness_mode_button_style.return_value = ''
    return builder


class FusionCardLayoutTest(unittest.TestCase):
    """Check layout and selected colors without launching the rendering engine."""

    @classmethod
    def setUpClass(cls):
        """Keep one QApplication alive for all widget checks."""
        cls.app = QApplication.instance() or QApplication([])

    def test_structure_color_updates_background_and_survives_rebuild(self):
        """Selecting a color must update the card and the reconstructed state."""
        builder = _builder()
        frame, card = make_structure_card(builder, 'Fusion', 0, None)
        action = Mock()
        action.data.return_value = '#43a047'
        with patch('ui_components.fusion_card_builders.QMenu') as menu:
            menu.return_value.exec.return_value = action
            card['color_chip'].click()
        self.assertIn('rgba(67, 160, 71,', frame.styleSheet())
        preserved = {'name': 'My structure', 'color': card['color_chip'].property('structure_color')}
        restored_frame, restored = make_structure_card(builder, 'Fusion', 0, preserved)
        self.assertEqual(restored['name'].text(), 'My structure')
        self.assertEqual(restored_frame.styleSheet(), frame.styleSheet())
        frame.deleteLater()
        restored_frame.deleteLater()

    def test_replaced_merge_fields_are_hidden_immediately(self):
        """Old parameter controls cannot remain visible until deferred deletion."""
        container = QWidget()
        layout = QVBoxLayout(container)
        previous = QLabel('Previous parameter')
        layout.addWidget(previous)
        container.show()
        state = {'params_container': container, 'params_layout': layout, 'method': _combo([])}
        with patch('ui_components.mode_page_sequential_mixin.merge_method_by_display_name') as method:
            method.return_value.parameter_definitions.return_value = []
            ModePageSequentialMixin._populate_merge_parameter_panel(_builder(), 'Fusion', state)
        self.assertTrue(previous.isHidden())
        container.deleteLater()

    def test_controls_fit_inside_inspector_card(self):
        """Header and size fields stay aligned within the shared inspector width."""
        frame, card = make_structure_card(_builder(), 'Fusion', 0, {CORE_LAYER_ENABLED_KEY: True})
        attach_fusion_structure_size_controls([card])
        frame.setFixedWidth(344)
        frame.show()
        self.app.processEvents()
        self.assertLessEqual(card['name'].x() - card['color_chip'].geometry().right(), 8)
        self.assertLessEqual(frame.minimumSizeHint().width(), frame.width())
        size_grid = card['layout'].itemAt(2).widget().layout()
        for index in range(3):
            label, field = size_grid.itemAtPosition(0, index).widget(), size_grid.itemAtPosition(1, index).widget()
            self.assertEqual(label.x(), field.x())
        frame.hide()
        frame.deleteLater()


if __name__ == '__main__':
    unittest.main()

