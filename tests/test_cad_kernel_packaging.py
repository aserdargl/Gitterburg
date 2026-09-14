"""Packaging regressions for exact CAD and mesh Boolean backends."""

from pathlib import Path
import unittest

import trimesh


ROOT = Path(__file__).resolve().parents[1]


class CadKernelPackagingTest(unittest.TestCase):
    """Keep optional-looking geometry engines in production builds."""

    def test_manifold_engine_is_installed_for_mesh_booleans(self) -> None:
        """Trimesh must discover the production Manifold3D engine."""
        self.assertIn("manifold", trimesh.boolean.engines_available)

    def test_manifold_is_declared_and_collected_for_release(self) -> None:
        """Dependency and PyInstaller declarations must remain paired."""
        project = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        spec = (ROOT / "Gitterburg.spec").read_text(encoding="utf-8")
        self.assertIn('"manifold3d>=3.5,<4"', project)
        self.assertIn('"manifold3d"', spec)


if __name__ == "__main__":
    unittest.main()

