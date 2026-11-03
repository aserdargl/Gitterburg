from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from services.file_dialog_history import (
    get_last_file_directory,
    remember_file_path,
    resolve_dialog_start_path,
)


class FileDialogHistoryTests(unittest.TestCase):
    def test_ui_code_uses_shared_dialog_history_service(self):
        import ast

        # Architectural boundary: UI modules may import only the history wrappers.
        direct_calls = []
        for source_path in Path("ui_components").glob("*.py"):
            tree = ast.parse(source_path.read_text(encoding="utf-8-sig"))
            aliases = {"QFileDialog"}
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom):
                    aliases.update(
                        item.asname or item.name
                        for item in node.names
                        if item.name == "QFileDialog"
                    )
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr in {"getOpenFileName", "getSaveFileName"}
                ):
                    receiver = node.func.value
                    if (isinstance(receiver, ast.Name) and receiver.id in aliases) or (
                        isinstance(receiver, ast.Attribute)
                        and receiver.attr == "QFileDialog"
                    ):
                        direct_calls.append((str(source_path), node.lineno))
        self.assertEqual([], direct_calls)

    def test_updated_directory_is_used_for_next_dialog_seed(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            state_file = Path(tmpdir) / "file_dialog_state.json"
            old_path = Path(tmpdir) / "old" / "a.stl"
            new_path = Path(tmpdir) / "new" / "a.stl"
            remember_file_path(str(old_path), state_file=state_file)
            self.assertEqual(
                get_last_file_directory(state_file=state_file), str(old_path.parent)
            )
            seed_before = resolve_dialog_start_path("region.stl", state_file=state_file)
            self.assertEqual(seed_before, str(old_path.parent / "region.stl"))

            remember_file_path(str(new_path), state_file=state_file)
            last_dir = get_last_file_directory(state_file=state_file)
            seed_after = resolve_dialog_start_path("region.stl", state_file=state_file)
            self.assertEqual(last_dir, str(new_path.parent))
            self.assertNotEqual(seed_before, seed_after)
            self.assertEqual(seed_after, str(new_path.parent / "region.stl"))

    def test_explicit_path_hint_takes_precedence_over_history(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            state_file = Path(tmpdir) / "file_dialog_state.json"
            remember_file_path(
                str(Path(tmpdir) / "history" / "a.stl"), state_file=state_file
            )

            explicit = Path(tmpdir) / "project" / "exported.ald.json"
            self.assertEqual(
                resolve_dialog_start_path(str(explicit), state_file=state_file),
                str(explicit),
            )

    def test_open_and_save_directories_are_remembered_separately(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            from constants import (
                FILE_DIALOG_OPEN_HISTORY_KEY,
                FILE_DIALOG_SAVE_HISTORY_KEY,
            )

            state_file = Path(tmpdir) / "nested" / "file_dialog_state.json"
            open_path = Path(tmpdir) / "open" / "input.stl"
            save_path = Path(tmpdir) / "export" / "output.stl"
            remember_file_path(
                str(open_path),
                history_key=FILE_DIALOG_OPEN_HISTORY_KEY,
                state_file=state_file,
            )
            remember_file_path(
                str(save_path),
                history_key=FILE_DIALOG_SAVE_HISTORY_KEY,
                state_file=state_file,
            )

            open_seed = resolve_dialog_start_path(
                "next.stl",
                history_key=FILE_DIALOG_OPEN_HISTORY_KEY,
                state_file=state_file,
            )
            save_seed = resolve_dialog_start_path(
                "next.stl",
                history_key=FILE_DIALOG_SAVE_HISTORY_KEY,
                state_file=state_file,
            )
            self.assertEqual(open_seed, str(open_path.parent / "next.stl"))
            self.assertEqual(save_seed, str(save_path.parent / "next.stl"))


if __name__ == "__main__":
    unittest.main()
