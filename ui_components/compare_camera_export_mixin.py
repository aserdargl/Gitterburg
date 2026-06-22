from services.file_dialog_history import get_save_file_name
from constants import (
    COMPARE_AXIS_LABEL_SIZE,
    COMPARE_AXIS_TEXT_SCALE,
    COMPARE_AXIS_TICK_LENGTH,
    COMPARE_AXIS_TITLE_SIZE,
)

# â”€â”€ Lazy rendering imports â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# vedo and QVTKRenderWindowInteractor are heavy (pulls in full VTK stack).
# They are loaded on demand the first time a compare window is instantiated so
# that merely importing this module does not inflate cold-start time.
_vedo = None
_QVTKRenderWindowInteractor = None


def _ensure_rendering_libs() -> None:
    """Import vedo and VTK interactor once; subsequent calls are no-ops."""
    global _vedo, _QVTKRenderWindowInteractor
    if _vedo is None:
        import vedo as _v  # noqa: PLC0415
        _vedo = _v
    if _QVTKRenderWindowInteractor is None:
        from vtkmodules.qt.QVTKRenderWindowInteractor import QVTKRenderWindowInteractor as _cls  # noqa: PLC0415
        _QVTKRenderWindowInteractor = _cls


# â”€â”€ Background gradient presets â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
_BG_PRESETS: dict[str, tuple[tuple[float, ...], tuple[float, ...]]] = {
    "Studio":  ((0.820, 0.835, 0.860), (0.955, 0.960, 0.968)),
    "White":   ((0.960, 0.960, 0.960), (1.000, 1.000, 1.000)),
    "Slate":   ((0.110, 0.125, 0.150), (0.240, 0.255, 0.285)),
    "Dark":    ((0.045, 0.045, 0.055), (0.100, 0.105, 0.120)),
}

class CompareCameraExportMixin:
        def _orthographic_active_for_view(self, view: str) -> bool:
            if self._active_preset == "publication":
                return True  # all views orthographic in publication mode
            return getattr(self._cb_ortho, "isChecked", lambda: False)() and view in {"front", "top", "right"}

        @staticmethod
        def _parallel_scale_for_view(bounds, view: str) -> float:
            sx = max(bounds[1] - bounds[0], 1e-6)
            sy = max(bounds[3] - bounds[2], 1e-6)
            sz = max(bounds[5] - bounds[4], 1e-6)
            if view == "front":
                return max(sx, sz) * 0.62
            if view == "right":
                return max(sy, sz) * 0.62
            if view == "top":
                return max(sx, sy) * 0.62
            return max(sx, sy, sz) * 0.78

        def _reset_defaults(self) -> None:
            self._bg_preset = "Studio"
            for name, btn in self._bg_buttons.items():
                btn.setStyleSheet(self._bg_btn_style(name == self._bg_preset))
            self._cb_axes.setChecked(True)
            self._cb_planes.setChecked(False)
            self._cb_smooth.setChecked(True)
            self._cb_ortho.setChecked(True)
            self._cb_edges.setChecked(False)
            self._cb_ao.setChecked(False)
            self._apply_preset("studio", render=False)
            self._full_refresh()
            self._set_view(self._current_view)

        @staticmethod
        def _make_numbered_axes(mesh, show_planes: bool = False):
            return _vedo.Axes(
                mesh,
                xtitle="X", ytitle="Y", ztitle="Z",
                c="#20242A",
                number_of_divisions=5,
                digits=3,
                text_scale=COMPARE_AXIS_TEXT_SCALE,
                axes_linewidth=2,
                grid_linewidth=1,
                xygrid=show_planes, yzgrid=show_planes, zxgrid=show_planes,
                xygrid2=False, yzgrid2=False, zxgrid2=False,
                xyplane_color="#F7F7F7",
                yzplane_color="#FAFAFA",
                zxplane_color="#FAFAFA",
                xygrid_color="#C8CCD2",
                yzgrid_color="#D5D8DE",
                zxgrid_color="#D5D8DE",
                xyalpha=0.10 if show_planes else 0.0,
                yzalpha=0.06 if show_planes else 0.0,
                zxalpha=0.06 if show_planes else 0.0,
                show_ticks=True,
                xminor_ticks=1, yminor_ticks=1, zminor_ticks=1,
                xtick_length=COMPARE_AXIS_TICK_LENGTH,
                ytick_length=COMPARE_AXIS_TICK_LENGTH,
                ztick_length=COMPARE_AXIS_TICK_LENGTH,
                xlabel_size=COMPARE_AXIS_LABEL_SIZE,
                ylabel_size=COMPARE_AXIS_LABEL_SIZE,
                zlabel_size=COMPARE_AXIS_LABEL_SIZE,
                xtitle_size=COMPARE_AXIS_TITLE_SIZE,
                ytitle_size=COMPARE_AXIS_TITLE_SIZE,
                ztitle_size=COMPARE_AXIS_TITLE_SIZE,
                xlabel_color="#20242A", ylabel_color="#20242A", zlabel_color="#20242A",
                xtitle_color="#111827", ytitle_color="#111827", ztitle_color="#111827",
                xline_color="#BD2D2D", yline_color="#2D7A3E", zline_color="#285A9B",
                z_use_bounds=True,
                use_global=False,
            )

        @staticmethod
        def _hex_to_rgb(hex_color: str) -> tuple[float, float, float]:
            value = hex_color.lstrip("#")
            if len(value) == 3:
                value = "".join(ch * 2 for ch in value)
            return tuple(int(value[i:i + 2], 16) / 255.0 for i in (0, 2, 4))  # type: ignore[return-value]

        def _save_figure(self) -> None:
            """Export the current viewport as a high-resolution PNG."""
            if self._plotter is None:
                return
            path = get_save_file_name(
                self, "Save Figure", "lattice_figure.png", "PNG Image (*.png)"
            )
            if not path:
                return
            from services.render_export import export_render_window_image
            try:
                self._plotter.render()
                export_render_window_image(
                    render_window=self._plotter.window,
                    filepath=path,
                    fmt="PNG",
                )
            except Exception as exc:
                from ui_components.message_dialogs import show_warning_box
                show_warning_box(self, "Export Failed", str(exc))

        def closeEvent(self, event) -> None:
            try:
                if self._plotter is not None:
                    self._plotter.close()
            except Exception:
                pass
            super().closeEvent(event)
