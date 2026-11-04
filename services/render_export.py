"""Shared helpers for exporting VTK render windows."""

from pathlib import Path
from typing import Any

from constants import (
    VIEWPORT_EXPORT_FORMAT_JPEG,
    VIEWPORT_EXPORT_FORMAT_PNG,
    VIEWPORT_EXPORT_FORMAT_SVG,
    VIEWPORT_EXPORT_JPEG_QUALITY,
    VIEWPORT_EXPORT_SCALE,
)

_VIEWPORT_EXPORT_FORMAT_PDF = "PDF"
_VIEWPORT_EXPORT_FORMAT_PS = "PS"
_VIEWPORT_EXPORT_FORMAT_EPS = "EPS"


_SUPPORTED_RENDER_EXPORT_FORMATS = {
    VIEWPORT_EXPORT_FORMAT_PNG,
    VIEWPORT_EXPORT_FORMAT_JPEG,
    VIEWPORT_EXPORT_FORMAT_SVG,
    _VIEWPORT_EXPORT_FORMAT_PDF,
    _VIEWPORT_EXPORT_FORMAT_PS,
    _VIEWPORT_EXPORT_FORMAT_EPS,
}

_VECTOR_FORMAT_EXTENSIONS = {
    VIEWPORT_EXPORT_FORMAT_SVG: ".svg",
    _VIEWPORT_EXPORT_FORMAT_PDF: ".pdf",
    _VIEWPORT_EXPORT_FORMAT_PS: ".ps",
    _VIEWPORT_EXPORT_FORMAT_EPS: ".eps",
}

_GL2PS_METHODS = {
    VIEWPORT_EXPORT_FORMAT_SVG: "SetFileFormatToSVG",
    _VIEWPORT_EXPORT_FORMAT_PDF: "SetFileFormatToPDF",
    _VIEWPORT_EXPORT_FORMAT_PS: "SetFileFormatToPS",
    _VIEWPORT_EXPORT_FORMAT_EPS: "SetFileFormatToEPS",
}


def _normalize_render_export_format(fmt: str) -> str:
    """Normalize export format string and map deprecated aliases."""
    normalized = str(fmt).strip().upper()
    if normalized == "JPG":
        return VIEWPORT_EXPORT_FORMAT_JPEG
    if normalized not in _SUPPORTED_RENDER_EXPORT_FORMATS:
        raise ValueError(f"Unsupported image export format: {fmt}")
    return normalized


def _strip_extension_for_vector_export(path: str, fmt: str) -> str:
    """Remove an explicit export extension if user provided one."""
    base = str(path)
    ext = _VECTOR_FORMAT_EXTENSIONS.get(fmt)
    if ext is None:
        return base
    if base.lower().endswith(ext):
        return base[: -len(ext)]
    return base


def _set_gl2ps_file_format(exporter, fmt: str) -> None:
    """Set the GL2PS output format without fragile integer codes."""
    method_name = _GL2PS_METHODS.get(fmt)
    if method_name is None:
        raise ValueError(f"Unsupported vector export format: {fmt}")
    getattr(exporter, method_name)()


def _active_renderer(render_window) -> Any | None:
    renderers = render_window.GetRenderers()
    if renderers is None or renderers.GetNumberOfItems() == 0:
        return None
    return renderers.GetItemAsObject(0)


def _capture_camera_state(camera) -> dict[str, Any]:
    """Capture the active VTK camera state for restoration after export."""
    return {
        "position": tuple(float(v) for v in camera.GetPosition()),
        "focal_point": tuple(float(v) for v in camera.GetFocalPoint()),
        "view_up": tuple(float(v) for v in camera.GetViewUp()),
        "window_center": tuple(float(v) for v in camera.GetWindowCenter()),
        "parallel_projection": bool(camera.GetParallelProjection()),
        "parallel_scale": float(camera.GetParallelScale()),
        "distance": float(camera.GetDistance()),
        "view_angle": float(camera.GetViewAngle()),
        "clipping_range": tuple(float(v) for v in camera.GetClippingRange()),
    }


def _restore_camera_state(camera, state: dict[str, Any]) -> None:
    """Restore a previously captured VTK camera state."""
    camera.SetPosition(*state["position"])
    camera.SetFocalPoint(*state["focal_point"])
    camera.SetViewUp(*state["view_up"])
    camera.SetWindowCenter(*state["window_center"])
    camera.SetDistance(state["distance"])
    camera.SetViewAngle(state["view_angle"])
    if state["parallel_projection"]:
        camera.ParallelProjectionOn()
    else:
        camera.ParallelProjectionOff()
    camera.SetParallelScale(state["parallel_scale"])
    camera.SetClippingRange(*state["clipping_range"])


def _capture_camera_state_if_possible(render_window) -> tuple[Any, dict[str, Any]] | None:
    renderer = _active_renderer(render_window)
    if renderer is None:
        return None
    camera = renderer.GetActiveCamera()
    if camera is None:
        return None
    return camera, _capture_camera_state(camera)


def _capture_transparency_state(render_window, renderer) -> dict[str, Any]:
    """Capture render settings changed by transparent PNG export."""
    return {
        "alpha_bit_planes": render_window.GetAlphaBitPlanes(),
        "background_alpha": renderer.GetBackgroundAlpha(),
    }


def _enable_transparent_background(render_window, renderer) -> None:
    """Configure a render window to produce a transparent background."""
    render_window.SetAlphaBitPlanes(1)
    renderer.SetBackgroundAlpha(0.0)


def _restore_transparency_state(render_window, renderer, state: dict[str, Any]) -> None:
    """Restore render settings after transparent PNG export."""
    render_window.SetAlphaBitPlanes(state["alpha_bit_planes"])
    renderer.SetBackgroundAlpha(state["background_alpha"])


def export_render_window(
    render_window,
    filepath: str,
    fmt: str,
    preserve_camera: bool = True,
    transparent_background: bool = False,
    submit_write=None,
) -> None:
    """
    Export a VTK render window while preserving camera state by default.

    Supported formats: PNG, JPEG/JPG and SVG/PDF/PS/EPS.
    """
    import vtk as _vtk

    from PySide6.QtCore import QCoreApplication, QThread
    app = QCoreApplication.instance()
    if app is not None and QThread.currentThread() != app.thread():
        raise RuntimeError("Viewport capture belongs to the GUI thread.")
    normalized = _normalize_render_export_format(fmt)

    if transparent_background and normalized != VIEWPORT_EXPORT_FORMAT_PNG:
        raise ValueError("Background removal is supported only for PNG exports.")
    camera_state = None
    camera = None
    if preserve_camera:
        captured = _capture_camera_state_if_possible(render_window)
        if captured is not None:
            camera, camera_state = captured

    renderer = _active_renderer(render_window)
    transparency_state = None
    if transparent_background and renderer is not None:
        transparency_state = _capture_transparency_state(render_window, renderer)
        _enable_transparent_background(render_window, renderer)
    render_window.Render()
    try:
        if normalized in _VECTOR_FORMAT_EXTENSIONS:
            exporter = _vtk.vtkGL2PSExporter()
            exporter.SetRenderWindow(render_window)
            base = _strip_extension_for_vector_export(filepath, normalized)
            _set_gl2ps_file_format(exporter, normalized)
            exporter.SetFilePrefix(base)
            exporter.Write()
        else:
            image_filter = _vtk.vtkWindowToImageFilter()
            image_filter.SetInput(render_window)
            image_filter.SetScale(VIEWPORT_EXPORT_SCALE)
            if transparent_background:
                image_filter.SetInputBufferTypeToRGBA()
            else:
                image_filter.SetInputBufferTypeToRGB()
            image_filter.ReadFrontBufferOff()
            image_filter.Update()

            image = _vtk.vtkImageData()
            image.DeepCopy(image_filter.GetOutput())
            def write():
                write_captured_image(image, filepath, normalized)
            if submit_write is None:
                write()
            else:
                submit_write(write)

    finally:
        if transparency_state is not None:
            _restore_transparency_state(render_window, renderer, transparency_state)
        if camera is not None and camera_state is not None:
            _restore_camera_state(camera, camera_state)
            render_window.Render()


def export_render_window_image(render_window, filepath: str, fmt: str) -> None:
    """Export a VTK render window to PNG or JPEG using a fixed high-quality scale."""
    export_render_window(render_window, filepath, fmt, preserve_camera=True)


def write_captured_image(image, filepath: str, fmt: str) -> None:
    """Encode and write detached image data without accessing a render window."""
    import vtk

    writer = vtk.vtkPNGWriter() if fmt == "PNG" else vtk.vtkJPEGWriter()
    if fmt != "PNG":
        writer.SetQuality(VIEWPORT_EXPORT_JPEG_QUALITY)
    writer.SetFileName(str(Path(filepath)))
    writer.SetInputData(image)
    writer.Write()
    if writer.GetErrorCode():
        raise OSError(f"Image export failed: {filepath}")
