from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class RustReleasePackagingTests(unittest.TestCase):
    """Protect the native module from disappearing in release builds."""

    def test_setup_build_compiles_rust_before_pyinstaller(self) -> None:
        """The release workflow must build Rust before collecting binaries."""
        source = (ROOT / "build_setup.py").read_text(encoding="utf-8")
        build_app_position = source.index("def build_app")
        rust_position = source.index("build_rust_acceleration()", build_app_position)
        pyinstaller_position = source.index("run_pyinstaller(", build_app_position)
        self.assertLess(rust_position, pyinstaller_position)
        self.assertIn('RUST_BUILD_SCRIPT', source)

    def test_rust_build_uses_complete_msvc_static_runtime(self) -> None:
        """The native build must not select an incomplete Visual Studio toolset."""
        source = (ROOT / "build_rust_acceleration.ps1").read_text(encoding="utf-8")
        self.assertIn("lib\\x64\\libcmt.lib", source)
        self.assertIn("PYO3_USE_ABI3_FORWARD_COMPATIBILITY=1", source)
        self.assertIn("maturin develop --release", source)

    def test_pyinstaller_collects_the_dynamic_rust_module(self) -> None:
        """Dynamic import must not omit the compiled extension from setup."""
        source = (ROOT / "Gitterburg.spec").read_text(encoding="utf-8")
        self.assertIn("RUST_ACCELERATION_MODULE_NAME", source)
        self.assertIn("hiddenimports += [", source)
