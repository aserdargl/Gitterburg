"""User-facing strings must not contain double-encoded (mojibake) UTF-8 text."""

from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIRS = ("core", "services", "ui_components", "cad_workspace", "branding", "browser")
ROOT_MODULES = ("localization.py", "main_ui.py", "constants.py", "mode_catalog.py", "styles.py")
# UTF-8 bytes of Turkish letters (c, g, i, o, s, u with marks) re-read as Latin-1
# start with U+00C3, U+00C4 or U+00C5 followed by a continuation-range character.
MOJIBAKE = re.compile("[ÃÄÅ][\u0080-¿]")


def _source_files() -> list[Path]:
    files = [ROOT / name for name in ROOT_MODULES if (ROOT / name).is_file()]
    for directory in SOURCE_DIRS:
        files.extend(p for p in (ROOT / directory).rglob("*.py") if "__pycache__" not in p.parts)
    return files


def _mojibake_constants(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and MOJIBAKE.search(node.value):
            found.append(f"{path.relative_to(ROOT)}:{node.lineno}: {node.value[:60]!r}")
    return found


def test_no_double_encoded_text_in_string_literals() -> None:
    problems = [item for path in _source_files() for item in _mojibake_constants(path)]
    assert not problems, "Double-encoded UTF-8 text found:\n" + "\n".join(problems)


def test_detector_flags_double_encoded_turkish() -> None:
    sample = "Seçili Yüzey".encode("utf-8").decode("latin-1")
    assert MOJIBAKE.search(sample)
    assert not MOJIBAKE.search("Seçili Yüzey")
