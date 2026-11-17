"""GUI-thread ownership of progressive blocks and generation measurements."""

from time import perf_counter

from PySide6.QtCore import QObject, QTimer, Qt, Signal, Slot
from PySide6.QtWidgets import QPushButton

from constants import (
    GENERATION_MEASUREMENT_INTERVAL_MS, PARCALI_BUTTON_LABEL,
    PARCALI_BUTTON_TOOLTIP, PARCALI_RENDER_INTERVAL_MS,
)
from services.process_memory import (
    format_generation_measurements, format_generation_measurements_compact,
    format_generation_measurements_tiny, process_memory_bytes,
)
from services.process_cpu import CpuUsageSampler
from services.generation_resource_history import GenerationResourceHistory
from services.streamed_generation_settings import set_streamed_generation_enabled
from ui_components.chunked_readout import ChunkedReadout


class ChunkedGenerationController(QObject):
    """Keep all VTK mutations on the GUI thread and batch render requests."""

    chunk_consumed = Signal(int)

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.generation_id = None
        self.actors = []
        self._mesh_buffer = None
        self._model_bounds = None
        self.faces = 0
        self.started = None
        self.elapsed = 0.0
        self.peak = 0
        self._initial_process_peak = 0
        self.blocks = None
        self.dirty = False
        self._periodic_display = None
        self.cpu = CpuUsageSampler()
        self._cpu_final = None
        self.resource_history = GenerationResourceHistory()
        self._resource_dialog = None
        # Both the readout and the toggle live in the bottom command bar
        # (attach_to_command_bar): the readout sits left of the toggle at its height.
        self.panel = ChunkedReadout()
        self.panel.clicked.connect(self.show_resource_analysis)
        self.measurements = self.panel.label
        self.button = QPushButton(PARCALI_BUTTON_LABEL)
        self.button.setObjectName("ParcaliModeButton")
        self.button.setCheckable(True)
        self.button.toggled.connect(self._toggle)
        self.button.setToolTip(PARCALI_BUTTON_TOOLTIP)
        self.button.setChecked(False)
        self._sync_toggle_label()
        set_streamed_generation_enabled(False)
        self.timer = QTimer(self)
        self.timer.setInterval(GENERATION_MEASUREMENT_INTERVAL_MS)
        self.timer.timeout.connect(self.update_measurements)
        self.render_timer = QTimer(self)
        self.render_timer.setInterval(PARCALI_RENDER_INTERVAL_MS)
        self.render_timer.timeout.connect(self.flush)
        self.update_measurements()

    def attach_to_command_bar(self, layout):
        """Place the RAM readout and, right of it, the toggle at the right end of the bottom command bar."""
        from ui_components.command_bar_constants import COMMAND_BUTTON_PRIMARY_WIDTH, COMMAND_SWITCH
        from ui_components.command_button import configure_command_button

        configure_command_button(self.button, COMMAND_BUTTON_PRIMARY_WIDTH, role=COMMAND_SWITCH)
        alignment = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        layout.addWidget(self.panel, 0, alignment)
        layout.addWidget(self.button, 0, alignment)

    def _toggle(self, enabled):
        self._sync_toggle_label()
        set_streamed_generation_enabled(enabled)
        self.window._schedule_left_panel_state_save()
        if getattr(getattr(self.window, "current_model", None), "periodic_display", None) is not None:
            self.window.apply_render_settings(reset_camera=False)

    def _sync_toggle_label(self):
        is_tr = getattr(self.window, "current_language", "EN") == "TR"
        state = ("Acik" if self.button.isChecked() else "Kapali") if is_tr else ("On" if self.button.isChecked() else "Off")
        self.button.setText(f"Chunked: {state}")
        self.button.setAccessibleName(self.button.text())

    def start(self, request):
        """Start measurements and bind progress to an immutable request ID."""
        self.clear()
        self.generation_id = request.generation_id
        self.started = perf_counter()
        self.elapsed = 0.0
        memory = process_memory_bytes()
        self.peak = memory[0] if memory else 0
        self._initial_process_peak = memory[1] if memory else 0
        self.blocks = (0, 0) if self.button.isChecked() else None
        self.cpu = CpuUsageSampler()
        self._cpu_final = None
        self.resource_history.start(
            f"{getattr(request, 'mode', 'Generation')} - "
            f"{'Preview' if getattr(request, 'preview', False) else 'Generate'}", self.cpu.cpu_count,
        )
        self.resource_history.record(0.0, memory[0] if memory else None, 0.0)
        self.button.setEnabled(False)
        self.timer.start()
        self.render_timer.start()
        self.update_measurements()

    @Slot(int, object)
    def receive_chunk(self, generation_id, progress):
        """Acknowledge even discarded chunks so cancellation cannot block workers."""
        try:
            self._append_chunk(generation_id, progress)
        finally:
            self.chunk_consumed.emit(generation_id)

    def _append_chunk(self, generation_id, progress):
        """Append bounded geometry exclusively on the GUI thread."""
        if generation_id != self.generation_id or self.blocks is None:
            return
        from services.periodic_display_geometry import PeriodicDisplay
        from services.periodic_display_policy import periodic_render_allowed

        if isinstance(progress, PeriodicDisplay):
            if periodic_render_allowed(self.window) and self.window.plotter is not None:
                self._show_periodic_preview(progress)
            return
        self.blocks = (progress.generation_index, progress.generation_total)
        if self._periodic_display is not None:
            if periodic_render_allowed(self.window):
                return
            self.clear()
        from services.bounded_mesh_display import DISPLAY_FACE_BUDGET, sampled_progress_chunk
        from ui_components.progressive_mesh_buffer import ProgressiveMeshBuffer

        self.blocks = (progress.generation_index, progress.generation_total)
        plotter = self.window.plotter
        if plotter is None:
            return
        # Unused shares from empty/skipped/tiny blocks flow to later blocks.
        remaining = DISPLAY_FACE_BUDGET - self.faces
        blocks_left = max(1, progress.generation_total - progress.generation_index + 1)
        allowance = min(remaining, max(1, remaining // blocks_left))
        if allowance <= 0:
            return
        part = sampled_progress_chunk(progress.chunk, allowance)
        if not len(part.faces):
            return
        if self._mesh_buffer is None:
            self._mesh_buffer = ProgressiveMeshBuffer(DISPLAY_FACE_BUDGET)
        self._mesh_buffer.append(part)
        self.faces = self._mesh_buffer.face_count
        self._model_bounds = progress.model_bounds
        self.dirty = True

    def _show_periodic_preview(self, display):
        from ui_components.periodic_display_renderer import create_periodic_actors

        self.window._prepare_chunked_scene()
        color = self.window._current_material_render_color()
        actors = create_periodic_actors(display, color, self.window._style_main_mesh_actor)
        for actor in actors:
            self.window.plotter.renderer.AddActor(actor)
        self.actors.extend(actors)
        self._periodic_display = display
        self.faces = display.uploaded_triangles
        self.window.plotter.renderer.ResetCamera(*display.bounds)
        self.window.plotter.render()

    def flush(self):
        """Render at most five times per second regardless of signal frequency."""
        if self.dirty and self.window.plotter is not None:
            from constants import MODEL_COLOR
            import vedo

            self._mesh_buffer.publish()
            plotter = self.window.plotter
            if not self.actors:
                clear_scene = getattr(self.window, "_clear_render_scene", None)
                if callable(clear_scene):
                    clear_scene()
                actor = vedo.Mesh(self._mesh_buffer.data).c(MODEL_COLOR)
                plotter.add(actor)
                self.actors.append(actor)
                plotter.renderer.ResetCamera(*self._model_bounds)
            plotter.render()
        self.dirty = False

    def update_measurements(self):
        """Sample current working set and generation-local sampled peak."""
        memory = process_memory_bytes()
        current = memory[0] if memory else None
        if self.started is not None:
            self.elapsed = perf_counter() - self.started
            if current is not None:
                self.peak = max(self.peak, current)
                if memory[1] > self._initial_process_peak:
                    self.peak = max(self.peak, memory[1])
        # Before the first generation there is no sampled peak yet; never show one below current use.
        peak = max(self.peak, current or 0)
        # While generating: busy cores over the last interval; afterwards: the run's
        # average; before the first run there is nothing of ours to measure.
        if self._cpu_final is not None:
            cores = self._cpu_final
        elif self.started is not None:
            cores = self.cpu.sample()
        else:
            cores = 0.0
        cpu = (cores, self.cpu.cpu_count)
        self.resource_history.record(self.elapsed, current, cores)
        if self._resource_dialog is not None and self._resource_dialog.isVisible():
            self._resource_dialog.refresh()
        self.panel.set_measurements(
            format_generation_measurements(current, peak, self.elapsed, self.blocks, cpu),
            format_generation_measurements_compact(current, self.elapsed, cpu),
            format_generation_measurements_tiny(current, self.elapsed, cpu),
        )

    def finish(self, model=None):
        """Freeze final values and remove temporary actors before the final scene."""
        if model is not None and self.blocks is not None:
            total = int(getattr(model, "profile", {}).get("generation_blocks", self.blocks[1]))
            self.blocks = (total, total)
        self.update_measurements()
        self.resource_history.finish()
        if self.started is not None:
            self._cpu_final = self.cpu.average()
            self.update_measurements()
        self.started = None
        self.generation_id = None
        self.timer.stop()
        self.render_timer.stop()
        self.button.setEnabled(True)
        self.clear()

    def show_resource_analysis(self):
        """Open or focus the modeless timeline for the current or last run."""
        if self._resource_dialog is None:
            from ui_components.generation_resource_dialog import GenerationResourceDialog

            self._resource_dialog = GenerationResourceDialog(self.resource_history, self.window)
        self._resource_dialog.refresh()
        self._resource_dialog.show()
        self._resource_dialog.raise_()
        self._resource_dialog.activateWindow()

    def clear(self):
        """Remove progressive actors on completion, failure, or cancellation."""
        if self.window.plotter is not None:
            for actor in self.actors:
                if self._periodic_display is not None:
                    self.window.plotter.renderer.RemoveActor(actor)
                else:
                    self.window.plotter.remove(actor)
            if self.actors:
                self.window.plotter.render()
        self.actors.clear()
        self._mesh_buffer = None
        self._model_bounds = None
        self._periodic_display = None
        self.faces = 0
        self.dirty = False
