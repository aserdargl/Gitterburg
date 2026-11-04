"""Prevent shared mode widgets from returning to computed app attributes."""

import ast
from collections import Counter
import json
import os
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).parent / "fixtures" / "sequential_pages"
MODULES = (
    "fusion_pages", "main_window_mode_state_mixin", "main_window_mode_value_mixin",
    "mode_page_core_mixin", "mode_page_fields_mixin", "mode_page_sequential_mixin",
    "main_window_project_restore_mixin", "main_window_project_state_mixin",
    "left_panel_state_mixin", "language_update_helpers", "appearance_theme_mixin",
    "feature_workbench", "multiple_embedded_state_mixin", "main_window_language_audio_mixin",
    "multiple_embedded_mode_app", "sequential_page_state", "main_window_state",
)
APP_TARGETS = {"self", "app", "self.app", "builder.app", "proxy", "window"}


def _first_party_sources():
    for directory, subdirectories, files in os.walk(ROOT):
        subdirectories[:] = [name for name in subdirectories if not (
            name.startswith((".", "dist", "build")) or name in {"vendor", "artifacts", "__pycache__"}
        )]
        for name in files:
            if name.endswith(".py"):
                yield Path(directory) / name


def _computed_app_accesses(source):
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
            continue
        if node.func.id not in {"getattr", "setattr", "hasattr"} or len(node.args) < 2:
            continue
        if ast.unparse(node.args[0]) in APP_TARGETS and not isinstance(node.args[1], ast.Constant):
            yield ast.unparse(node)


def test_no_new_computed_app_attribute_access():
    # Existing unrelated dispatch and persistence constants are frozen, not expanded.
    # No sequential field access is exempted. A newly added computed call fails.
    existing = json.loads((FIXTURES / "unrelated_reflection.json").read_text(encoding="utf-8"))
    for module in MODULES:
        path = ROOT / "ui_components" / f"{module}.py"
        actual = Counter(_computed_app_accesses(path.read_text(encoding="utf-8")))
        assert not actual - Counter(existing.get(module, [])), path


def test_computed_app_access_guard_detects_each_operation():
    for operation in ("getattr", "setattr", "hasattr"):
        source = f'{operation}(builder.app, f"{{mode}}_field", None)'
        assert list(_computed_app_accesses(source))


def test_old_field_names_and_prefix_factory_are_absent():
    prefixes = "hybrid|advanced|architecture_regions|core_layers|fusion(?:_[a-z_]+)?"
    suffixes = "region_widgets|merge_widgets|count_input|apply_btn|sequence_container|sequence_layout|sequence_scroll|count_label"
    old_names = re.compile(rf"\b(?:{prefixes})_(?:{suffixes})\b")
    factory = "_sequential_mode_" + "prefix"
    offenders = []
    for path in _first_party_sources():
        relative = path.relative_to(ROOT)
        source = path.read_text(encoding="utf-8-sig")
        if old_names.search(source) or factory in source:
            offenders.append(relative.as_posix())
    assert offenders == []
