import json
import os
import tempfile
import unittest
from pathlib import Path

from PySide6.QtWidgets import QApplication

from constants import (
    EQUATION_BOX_HEIGHT_KEY,
    EQUATION_TEXT_MIN_HEIGHT,
    EQUATION_TEXT_USER_MAX_HEIGHT,
)
from services.equation_box_height_state import (
    load_custom_equation_editor_height,
    load_equation_box_height,
    save_custom_equation_editor_height,
    save_equation_box_height,
)
from ui_components.custom_widgets import _ResizableDragScrollPlainTextEdit
from ui_components.mode_page_equation_mixin import ModePageEquationMixin


import pytest
from source_behavior_fixtures import clean_widgets  # noqa: F401

pytestmark = pytest.mark.usefixtures("clean_widgets")


class EquationBoxHeightStateTests(unittest.TestCase):
    def setUp(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        if QApplication.instance() is None:
            QApplication([])

    def test_height_roundtrip_uses_current_state_key(self) -> None:
        """Saved equation box height should restore by the current key only."""
        with tempfile.TemporaryDirectory() as temp_dir:
            state_file = Path(temp_dir) / "equation_box_state.json"

            save_equation_box_height(180, state_file)

            self.assertEqual(load_equation_box_height(state_file), 180)
            self.assertEqual(
                json.loads(state_file.read_text(encoding="utf-8"))[
                    EQUATION_BOX_HEIGHT_KEY
                ],
                180,
            )

    def test_old_or_invalid_height_path_does_not_restore(self) -> None:
        """Legacy or invalid state must not bring the removed auto path back."""
        with tempfile.TemporaryDirectory() as temp_dir:
            state_file = Path(temp_dir) / "equation_box_state.json"
            state_file.write_text(json.dumps({"legacy_height": 220}), encoding="utf-8")

            self.assertIsNone(load_equation_box_height(state_file))

    def test_user_sized_box_is_not_shrunk_by_auto_sync(self) -> None:
        """Text refreshes must not overwrite a user-resized equation box."""
        box = _ResizableDragScrollPlainTextEdit()
        box.set_user_height(EQUATION_TEXT_USER_MAX_HEIGHT)
        box.setPlainText("x")

        ModePageEquationMixin._sync_equation_box_height(object(), box)

        self.assertEqual(box.height(), EQUATION_TEXT_USER_MAX_HEIGHT)

    def test_default_min_height_is_not_persisted_as_custom_size(self) -> None:
        """Default-size state should behave like no custom user height."""
        with tempfile.TemporaryDirectory() as temp_dir:
            state_file = Path(temp_dir) / "equation_box_state.json"
            save_equation_box_height(EQUATION_TEXT_MIN_HEIGHT, state_file)

            self.assertIsNone(load_equation_box_height(state_file))

    def test_custom_equation_editor_height_roundtrip(self) -> None:
        """Editable equation fields should remember their shared user height."""
        with tempfile.TemporaryDirectory() as temp_dir:
            state_file = Path(temp_dir) / "equation_box_state.json"

            save_custom_equation_editor_height(210, state_file)

            self.assertEqual(load_custom_equation_editor_height(state_file), 210)


if __name__ == "__main__":
    unittest.main()
