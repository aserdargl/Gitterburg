"""Resolve disposable paths for Gitterburg test tools."""

from pathlib import Path
import sys
from tempfile import TemporaryDirectory, gettempdir


WINDOWS_TEST_ROOT = Path("D:/Temp_Test/Gitterburg_test/temp_test") if Path("D:/").is_dir() else Path(gettempdir()) / "temp_test_x"
WINDOWS_TEST_OUTPUT = WINDOWS_TEST_ROOT / "test_x" / "gitterburg_x"


def verification_temporary_directory(*, prefix: str) -> TemporaryDirectory:
    if sys.platform != "win32":
        return TemporaryDirectory(prefix=prefix)
    WINDOWS_TEST_OUTPUT.mkdir(parents=True, exist_ok=True)
    return TemporaryDirectory(prefix=prefix, dir=WINDOWS_TEST_OUTPUT, suffix="_x")
