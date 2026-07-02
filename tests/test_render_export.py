import unittest
from pathlib import Path


class RenderExportTests(unittest.TestCase):
    def test_viewport_exports_use_shared_scale_helper(self) -> None:
        render_source = Path("ui_components/render_export_mixin.py").read_text(encoding="utf-8")
        compare_source = Path("ui_components/compare_camera_export_mixin.py").read_text(encoding="utf-8")
        helper_source = Path("services/render_export.py").read_text(encoding="utf-8")

        self.assertIn("export_render_window(", render_source)
        self.assertIn("export_render_window_image", compare_source)
        self.assertIn("VIEWPORT_EXPORT_SCALE", helper_source)
        self.assertNotIn("SetScale(1)", render_source)
        self.assertNotIn("SetScale(3)", compare_source)

    def test_render_window_camera_state_roundtrip(self) -> None:
        from services.render_export import _restore_camera_state, _capture_camera_state

        camera_state = {
            "position": (1.25, -2.0, 3.75),
            "focal_point": (0.5, -1.2, 2.0),
            "view_up": (0.0, 0.0, 1.0),
            "window_center": (0.15, 0.22),
            "parallel_projection": True,
            "parallel_scale": 0.83,
            "distance": 11.5,
            "view_angle": 37.0,
            "clipping_range": (0.3, 120.0),
        }

        camera_log = {
            "position": camera_state["position"],
            "focal_point": camera_state["focal_point"],
            "view_up": camera_state["view_up"],
            "window_center": camera_state["window_center"],
            "parallel_projection": camera_state["parallel_projection"],
            "parallel_scale": camera_state["parallel_scale"],
            "distance": camera_state["distance"],
            "view_angle": camera_state["view_angle"],
            "clipping_range": camera_state["clipping_range"],
        }

        class FakeCamera:
            def __init__(self) -> None:
                self._state = dict(camera_state)

            def GetPosition(self): return self._state["position"]
            def GetFocalPoint(self): return self._state["focal_point"]
            def GetViewUp(self): return self._state["view_up"]
            def GetWindowCenter(self): return self._state["window_center"]
            def GetParallelProjection(self): return self._state["parallel_projection"]
            def GetParallelScale(self): return self._state["parallel_scale"]
            def GetDistance(self): return self._state["distance"]
            def GetViewAngle(self): return self._state["view_angle"]
            def GetClippingRange(self): return self._state["clipping_range"]

            def SetPosition(self, *v): self._state["position"] = tuple(v)
            def SetFocalPoint(self, *v): self._state["focal_point"] = tuple(v)
            def SetViewUp(self, *v): self._state["view_up"] = tuple(v)
            def SetWindowCenter(self, x, y): self._state["window_center"] = (x, y)
            def SetDistance(self, value): self._state["distance"] = value
            def SetViewAngle(self, value): self._state["view_angle"] = value
            def ParallelProjectionOn(self): self._state["parallel_projection"] = True
            def ParallelProjectionOff(self): self._state["parallel_projection"] = False
            def SetParallelScale(self, value): self._state["parallel_scale"] = value
            def SetClippingRange(self, lower, upper): self._state["clipping_range"] = (lower, upper)

        fake = FakeCamera()
        snapshot = _capture_camera_state(fake)
        self.assertEqual(snapshot["position"], camera_log["position"])

        fake.SetPosition(0.0, 0.0, 0.0)
        fake.SetFocalPoint(0.0, 0.0, 0.0)
        fake.SetWindowCenter(0.0, 0.0)
        fake.SetViewUp(0.0, 1.0, 0.0)
        fake.ParallelProjectionOff()
        fake.SetParallelScale(2.5)
        fake.SetDistance(99.9)
        fake.SetViewAngle(90.0)
        fake.SetClippingRange(1.0, 1000.0)

        _restore_camera_state(fake, snapshot)
        self.assertEqual(fake._state["position"], camera_log["position"])
        self.assertEqual(fake._state["focal_point"], camera_log["focal_point"])
        self.assertEqual(fake._state["view_up"], camera_log["view_up"])
        self.assertEqual(fake._state["window_center"], camera_log["window_center"])
        self.assertEqual(fake._state["parallel_projection"], camera_log["parallel_projection"])
        self.assertEqual(fake._state["parallel_scale"], camera_log["parallel_scale"])
        self.assertEqual(fake._state["distance"], camera_log["distance"])
        self.assertEqual(fake._state["view_angle"], camera_log["view_angle"])
        self.assertEqual(fake._state["clipping_range"], camera_log["clipping_range"])

    def test_svg_export_format_normalization(self) -> None:
        from constants import VIEWPORT_EXPORT_FORMAT_JPEG
        from services.render_export import _normalize_render_export_format

        self.assertEqual(_normalize_render_export_format("jpg"), VIEWPORT_EXPORT_FORMAT_JPEG)
        self.assertEqual(_normalize_render_export_format("SVG"), "SVG")
        with self.assertRaises(ValueError):
            _normalize_render_export_format("BMP")

    def test_gl2ps_base_extension_is_stripped(self) -> None:
        from services.render_export import _strip_extension_for_vector_export

        self.assertEqual(
            _strip_extension_for_vector_export("viewport.svg", "SVG"),
            "viewport",
        )
        self.assertEqual(
            _strip_extension_for_vector_export("viewport.SVG", "SVG"),
            "viewport",
        )
        self.assertEqual(
            _strip_extension_for_vector_export("viewport.pdf", "PDF"),
            "viewport",
        )
        self.assertEqual(
            _strip_extension_for_vector_export("viewport", "SVG"),
            "viewport",
        )

    def test_transparent_export_state_roundtrip(self) -> None:
        """Transparent export must not leave the live viewport transparent."""
        from services.render_export import (
            _capture_transparency_state,
            _enable_transparent_background,
            _restore_transparency_state,
        )

        class FakeRenderWindow:
            alpha_bit_planes = 0

            def GetAlphaBitPlanes(self): return self.alpha_bit_planes
            def SetAlphaBitPlanes(self, value): self.alpha_bit_planes = value

        class FakeRenderer:
            background_alpha = 1.0

            def GetBackgroundAlpha(self): return self.background_alpha
            def SetBackgroundAlpha(self, value): self.background_alpha = value

        window = FakeRenderWindow()
        renderer = FakeRenderer()
        state = _capture_transparency_state(window, renderer)
        _enable_transparent_background(window, renderer)
        self.assertEqual((window.alpha_bit_planes, renderer.background_alpha), (1, 0.0))
        _restore_transparency_state(window, renderer, state)
        self.assertEqual((window.alpha_bit_planes, renderer.background_alpha), (0, 1.0))

    def test_background_removal_is_not_a_ui_only_option(self) -> None:
        """Dialog choice must reach the shared render export service."""
        source = Path("ui_components/render_export_mixin.py").read_text(encoding="utf-8")
        helper = Path("services/render_export.py").read_text(encoding="utf-8")

        self.assertIn("transparent_background=remove_background", source)
        self.assertIn("SetInputBufferTypeToRGBA", helper)
        self.assertIn("Background removal is supported only for PNG", helper)
