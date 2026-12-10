"""Desktop model export commands and their worker payloads."""

from pathlib import Path

import numpy as np

from services.file_dialog_history import get_save_file_name
from services.geometry_export_source import export_geometry_sources
from services.lattice_export_filename import build_lattice_export_filename
from services.mesh_export_constants import MESH_EXPORT_DEFAULT_FILENAME, MESH_EXPORT_FORMAT_3MF, MESH_EXPORT_FORMAT_STL
from services.mesh_exporter import export_mesh
from services.model_mesh_parts import materialize_model_mesh
from services.responsiveness_constants import (
    STEP_EXPORT_STATUS,
    STEP_EXPORT_TASK_ID,
    SURFACE_EXPORT_STATUS,
    SURFACE_EXPORT_TASK_ID,
)
from services.step_export_progress import ignore_step_progress
from services.step_solid_export_constants import STEP_SOLID_EXPORT_DEFAULT_FILENAME, STEP_SOLID_EXPORT_FILTER, STEP_SOLID_EXPORT_TITLE
from services.task_cancellation import raise_if_task_cancelled
from ui_components.export_notification import show_export_notification
from ui_components.mesh_export_dialog import select_mesh_export_path


class GeometryProductExportMixin:
    """Export the committed model using the shared UI and worker boundaries."""

    def save_current_surface_mesh(self) -> None:
        """Export the current triangle surface in a standard mesh format."""
        self._save_current_surface_mesh(None)

    def save_selected_generation_format(self) -> None:
        """Save the generated product using the shared selected format."""
        from services.generation_format import STEP_GENERATION_FORMAT, normalized_generation_format

        selected = normalized_generation_format(getattr(self, "generation_format", None))
        if selected == STEP_GENERATION_FORMAT:
            self.save_current_step_solid()
        else:
            self._save_current_surface_mesh(selected)

    def save_current_stl_mesh(self) -> None:
        """Export committed geometry as STL through the shared surface service."""
        self._save_current_surface_mesh(MESH_EXPORT_FORMAT_STL)

    def save_current_3mf_mesh(self) -> None:
        """Export committed geometry as 3MF through the shared surface service."""
        self._save_current_surface_mesh(MESH_EXPORT_FORMAT_3MF)

    def _save_current_surface_mesh(self, mesh_format: str | None) -> None:
        supports = getattr(self, "conical_supports", None)
        with_supports = supports is not None and supports.options() is not None
        if not with_supports and self.current_mode in {"Region Studio", "Contacts"} and getattr(self, "region_studio_project", None) is not None:
            self.page_builder._region_studio_export_as(mesh_format)
            return
        default_name = self._lattice_export_filename(MESH_EXPORT_DEFAULT_FILENAME)
        mesh_format, filename = select_mesh_export_path(self, default_name, mesh_format=mesh_format)
        if not mesh_format or not filename:
            return
        # Regeneration would restore supports the user removed in the viewport.
        if with_supports and supports.exports_edited_model():
            self._start_surface_mesh_export(filename, mesh_format)
            return
        self.ensure_product_for_action(
            lambda: self._start_surface_mesh_export(filename, mesh_format)
        )

    def _start_surface_mesh_export(self, filename: str, mesh_format: str) -> None:
        supports = getattr(self, "conical_supports", None)
        if supports is not None and supports.defer_export(lambda: self._start_surface_mesh_export(filename, mesh_format)):
            return
        model, mesh = self._current_export_sources()
        self._start_background_task(
            SURFACE_EXPORT_TASK_ID,
            SURFACE_EXPORT_STATUS,
            lambda: self._export_current_mesh_files(filename, model, mesh, mesh_format),
            self._handle_surface_mesh_exported,
            self._handle_surface_mesh_export_failed,
            (getattr(self, "sticky_save_btn", None),),
        )

    def _export_mesh_files(self, filename: str, vertices, faces, wall_parts: dict, mesh_format: str) -> list[str]:
        """Write the selected mesh and its optional wall-layer parts."""
        export_mesh(filename, vertices, faces, mesh_format)
        return [filename, *self._export_wall_layer_parts(filename, wall_parts, mesh_format)]

    def _handle_surface_mesh_exported(self, exported: object) -> None:
        """Report a completed surface export from the UI thread."""
        paths = list(exported)
        status = f"Saved {len(paths)} mesh files: {Path(paths[0]).parent}" if len(paths) > 1 else self.tr("saved").format(path=paths[0])
        self.status.setText(status)
        show_export_notification(self, paths[0])

    def _handle_surface_mesh_export_failed(self, reason: str) -> None:
        """Report a background surface-mesh export failure."""
        if self.current_language == "TR":
            self._report_error("Mesh kaydedilemedi: {reason}", "Kaydetme Hatasi", "Mesh dosyasi kaydedilemedi.", reason)
            return
        self._report_error("Mesh export failed: {reason}", "Save Error", "Mesh file could not be saved.", reason)

    def _lattice_export_filename(self, fallback: str) -> str:
        """Return an export filename derived from the selected lattice."""
        naming = getattr(self, "_configured_sample_name", None)
        name = naming() if naming else ""
        if name:
            return name + Path(fallback).suffix
        selector = getattr(self, "inputs", {}).get(f"{self.current_mode}_type")
        model = getattr(self, "current_model", None)
        lattice_name = selector.currentText() if selector is not None else getattr(model, "title", "")
        return build_lattice_export_filename(lattice_name, fallback)

    def save_current_step_solid(self) -> None:
        """Export the exact product as STEP solids and open surfaces."""
        filename = self._select_step_solid_filename()
        if not filename:
            return
        if self._has_independent_step_product():
            self._start_step_solid_export(filename)
            return
        self.ensure_product_for_action(lambda: self._start_step_solid_export(filename))

    def _has_independent_step_product(self) -> bool:
        """Allow imported surfaces and explicit primitives without regenerating a lattice."""
        imported = self.current_model is None and self.current_mesh is not None
        primitive = getattr(self.current_model, "step_native_source", None) is not None
        return (imported or primitive) and not getattr(self, "current_model_is_visual_preview", False)

    def _current_export_sources(self):
        """Use the committed product, excluding an unapplied texture preview."""
        return export_geometry_sources(self.current_model, self.current_mesh, self.current_mode,
                                       getattr(self, "texture_preview_source_mesh", None))

    def _select_step_solid_filename(self) -> str:
        """Return the chosen STEP solid destination or an empty path."""
        default_name = self._lattice_export_filename(STEP_SOLID_EXPORT_DEFAULT_FILENAME)
        return get_save_file_name(self, STEP_SOLID_EXPORT_TITLE, default_name, STEP_SOLID_EXPORT_FILTER)

    def _start_step_solid_export(self, filename: str) -> None:
        """Write the validated STEP solid in the shared background worker."""
        supports = getattr(self, "conical_supports", None)
        if supports is not None and supports.options() is not None:
            self.status.setText("Export conical supports as STL or 3MF.")
            return
        model, mesh = self._current_export_sources()
        source = getattr(self.current_model, "step_native_source", None) or getattr(self, "current_step_native_source", None)
        from services.generation_format import STEP_GENERATION_FORMAT
        require_native = getattr(self, "generation_format", None) == STEP_GENERATION_FORMAT
        self._start_background_task(
            STEP_EXPORT_TASK_ID,
            STEP_EXPORT_STATUS,
            lambda cancel, progress: self._export_current_step_solid(filename, model, mesh, cancel, progress, source, require_native=require_native),
            self._handle_step_solid_exported,
            self._handle_step_solid_export_failed,
            (getattr(self, "sticky_step_solid_btn", None),),
            cancellable=True, reports_progress=True,
        )

    @staticmethod
    def _export_step_solid_file(filename: str, vertices, faces, cancel_check=None, progress=None, native_source=None, *, require_native=False):
        """Route desktop exports through the shared isolated STEP exporter."""
        from services.step_mesh_exporter import export_step_geometry
        from services.step_export_outcome import StepExportOutcome
        from services.step_export_progress import ignore_step_progress

        path = Path(filename)
        output = path if path.suffix.lower() in {".step", ".stp"} else path.with_suffix(".step")
        report = export_step_geometry(output, vertices, faces, cancel_check, progress or ignore_step_progress,
                                      native_source, require_native=require_native)
        return StepExportOutcome(str(output), report)

    def _handle_step_solid_exported(self, output: object) -> None:
        """Report a completed validated STEP solid export."""
        self.status.setText(f"{output.summary} Saved: {output}")
        show_export_notification(self, str(output))

    def _handle_step_solid_export_failed(self, reason: str) -> None:
        """Report why a surface could not become a valid STEP solid."""
        self._report_error(
            "STEP export failed: {reason}",
            "STEP Export",
            "STEP export could not be completed. See details below.",
            reason,
        )

    def _export_wall_layer_parts(self, filename: str, wall_parts: dict, mesh_format: str) -> list[str]:
        exported: list[str] = []
        base_path = Path(filename)
        for part_key, suffix in (("outer", "outer"), ("core", "core")):
            part = wall_parts.get(part_key)
            if not part:
                continue
            exported.append(self._export_wall_layer_part(base_path, suffix, part, mesh_format))
        return exported

    def _export_wall_layer_part(self, base_path: Path, suffix: str, part: dict, mesh_format: str) -> str:
        part_path = base_path.with_name(f"{base_path.stem}_{suffix}{base_path.suffix}")
        export_mesh(
            str(part_path),
            np.asarray(part["vertices"], dtype=np.float32),
            np.asarray(part["faces"], dtype=np.int32),
            mesh_format,
        )
        return str(part_path)

    def _show_export_notification(self, exported_path: str) -> None:
        show_export_notification(self, exported_path)

    def _export_current_mesh_files(self, filename: str, model, mesh, mesh_format: str) -> list[str]:
        """Write a surface in the worker, retaining disk parts when present."""
        from services.disk_mesh_chunks import DiskMeshChunks
        from services.mesh_exporter import export_mesh_path,export_model_mesh

        if isinstance(getattr(model, "mesh_chunks", None), DiskMeshChunks):
            path = export_mesh_path(filename, mesh_format)
            export_model_mesh(path, model, mesh_format)
            return [path]
        vertices, faces = self._export_mesh_arrays(model, mesh)
        wall_parts = getattr(model, "wall_layer_parts", None) or {}
        return self._export_mesh_files(filename, vertices, faces, wall_parts, mesh_format)

    @classmethod
    def _export_current_step_solid(cls, filename: str, model, mesh, cancel_check=None, progress=ignore_step_progress, native_source=None, require_native=False):
        """Materialize and write STEP geometry entirely in the worker."""
        raise_if_task_cancelled(cancel_check)
        vertices, faces = cls._export_mesh_arrays(model, mesh)
        source = getattr(model, "step_native_source", None) if model is not None else native_source
        if require_native:
            return cls._export_step_solid_file(filename, vertices, faces, cancel_check, progress, source, require_native=True)
        return cls._export_step_solid_file(filename, vertices, faces, cancel_check, progress, source)

    @staticmethod
    def _export_mesh_arrays(model, mesh) -> tuple[np.ndarray, np.ndarray]:
        """Return exact export arrays from worker-owned source references."""
        if model is not None:
            return materialize_model_mesh(model)
        faces = np.asarray(mesh.faces, dtype=np.int32).reshape(-1, 4)[:, 1:]
        return np.asarray(mesh.points), faces
