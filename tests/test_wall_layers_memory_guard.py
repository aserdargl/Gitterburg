import unittest

from services.model_generation_settings import point_budget_for_memory_sensitive_features


class WallLayersMemoryGuardTests(unittest.TestCase):
    def test_wall_layers_gets_default_memory_budget(self) -> None:
        values = {"wall_layers_enabled": True}

        self.assertEqual(point_budget_for_memory_sensitive_features(values, None), 900_000)

    def test_wall_layers_keeps_lower_preview_budget(self) -> None:
        values = {"wall_layers_enabled": True}

        self.assertEqual(point_budget_for_memory_sensitive_features(values, 180_000), 180_000)

    def test_non_wall_layer_generation_is_unchanged(self) -> None:
        values = {"wall_layers_enabled": False}

        self.assertIsNone(point_budget_for_memory_sensitive_features(values, None))


if __name__ == "__main__":
    unittest.main()
