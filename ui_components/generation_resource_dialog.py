"""Live, zoomable RAM and CPU timelines for the latest generation."""

import csv

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QLabel, QMessageBox, QPushButton, QVBoxLayout,
)

from constants import C_BG_PANEL, C_BTN_BLUE, C_TEXT_BLUE, C_UI_ACCENT_GREEN
from services.file_dialog_history import get_save_file_name
from services.generation_resource_history import GenerationResourceHistory

BYTES_PER_MIB = 1024 * 1024
DIALOG_SIZE = (820, 600)


class GenerationResourceDialog(QDialog):
    """Display the controller-owned history without interrupting generation."""

    def __init__(self, history: GenerationResourceHistory, parent=None):
        super().__init__(parent)
        self.history = history
        self.setWindowTitle("Generation resource analysis")
        self.resize(*DIALOG_SIZE)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(6)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        figure = Figure(facecolor=C_BG_PANEL, layout="constrained")
        self.canvas = FigureCanvasQTAgg(figure)
        self.memory_plot, self.cpu_plot = figure.subplots(2, 1, sharex=True)
        self.memory_curve = self._plot(self.memory_plot, "RAM (MiB)", C_BTN_BLUE)
        self.cpu_curve = self._plot(self.cpu_plot, "CPU (busy cores)", C_UI_ACCENT_GREEN)
        self.cpu_plot.set_xlabel("Elapsed (s)")
        layout.addWidget(NavigationToolbar2QT(self.canvas, self))
        layout.addWidget(self.canvas, 1)
        note = QLabel(
            "Application process only; excludes child processes and other applications.\n"
            "Samples every 0.5 s while the interface is responsive. Use the toolbar to zoom or pan.\n"
            "The next generation replaces this timeline."
        )
        note.setWordWrap(True)
        layout.addWidget(note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.close)
        reset = QPushButton("Fit graphs")
        reset.clicked.connect(self._fit)
        buttons.addButton(reset, QDialogButtonBox.ButtonRole.ActionRole)
        self.export_button = QPushButton("Export CSV")
        self.export_button.clicked.connect(self._export)
        buttons.addButton(self.export_button, QDialogButtonBox.ButtonRole.ActionRole)
        layout.addWidget(buttons)
        self.refresh()

    def _plot(self, plot, label, color):
        plot.set_facecolor(C_BG_PANEL)
        plot.set_ylabel(label, color=C_TEXT_BLUE, fontsize=9)
        plot.tick_params(labelsize=8, colors=C_TEXT_BLUE)
        plot.grid(alpha=0.15)
        return plot.plot([], [], color=color, linewidth=1.5)[0]

    def refresh(self) -> None:
        """Update an open window from all retained run samples."""
        samples = self.history.samples
        self.export_button.setEnabled(bool(samples))
        if not samples:
            self.summary.setText("No generation recorded. Run Preview or Generate to begin recording.")
            self.memory_curve.set_data([], [])
            self.cpu_curve.set_data([], [])
            self.canvas.draw_idle()
            return
        elapsed = [sample.elapsed for sample in samples]
        memory = [
            sample.memory_bytes / BYTES_PER_MIB if sample.memory_bytes is not None else float("nan")
            for sample in samples
        ]
        cores = [sample.cpu_cores for sample in samples]
        self.memory_curve.set_data(elapsed, memory)
        self.cpu_curve.set_data(elapsed, cores)
        for plot in (self.memory_plot, self.cpu_plot):
            plot.relim()
            plot.autoscale_view()
        self.canvas.draw_idle()
        peak_memory = max((s.memory_bytes for s in samples if s.memory_bytes is not None), default=None)
        ram = f"{peak_memory / BYTES_PER_MIB:.0f} MiB" if peak_memory is not None else "Unavailable"
        duration = elapsed[-1]
        cpu_time = sum(
            right.cpu_cores * (right.elapsed - left.elapsed)
            for left, right in zip(samples, samples[1:])
        )
        average = cpu_time / duration if duration > 0 else 0.0
        state = "Recording" if self.history.running else "Stopped"
        self.summary.setText(
            f"{self.history.title} | {state} | {duration:.1f} s\n"
            f"Sampled peak RAM: {ram} | CPU avg: {average:.1f}/{self.history.cpu_count} cores "
            f"| CPU peak: {max(cores):.1f} cores"
        )

    def _fit(self) -> None:
        for plot in (self.memory_plot, self.cpu_plot):
            plot.relim()
            plot.autoscale(enable=True)
        self.canvas.draw_idle()

    def _export(self) -> None:
        path = get_save_file_name(self, "Export resource history", "generation_resources.csv", "CSV (*.csv)")
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8") as stream:
                writer = csv.writer(stream)
                writer.writerow(("elapsed_s", "ram_mib", "cpu_busy_cores", "logical_cpu_count"))
                for sample in self.history.samples:
                    ram = "" if sample.memory_bytes is None else sample.memory_bytes / BYTES_PER_MIB
                    writer.writerow((sample.elapsed, ram, sample.cpu_cores, self.history.cpu_count))
        except OSError as error:
            QMessageBox.warning(self, "Export failed", str(error))
