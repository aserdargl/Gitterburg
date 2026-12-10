"""Generate and display a DoE specimen without replacing the main viewport model."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QLabel, QVBoxLayout

from services.bounded_mesh_display import iter_display_mesh_parts
from services.window_size_state import bind_window_size_state
from ui_components.background_task_mixin import BackgroundTaskMixin


class DoePreviewDialog(QDialog, BackgroundTaskMixin):
    def __init__(self, parent, title, factory, request, project, mesh):
        super().__init__(parent)
        self.setObjectName("DoeSamplePreview")
        self.setWindowTitle(title)
        self.setWindowFlag(Qt.WindowType.WindowMinMaxButtonsHint)
        self.resize(760, 560)
        self.setMinimumSize(420, 300)
        self._init_background_task_state()
        self.mesh = mesh
        self.view = None
        self.plotter = None
        layout = QVBoxLayout(self)
        self.status = QLabel(parent.t("Numune hesaplaniyor...", "Generating specimen..."))
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        bind_window_size_state(self)
        self.finished.connect(self._release_preview)
        self.submit_background(
            "doe_preview", lambda cancelled: self._generate(factory, request, project, cancelled),
            self._display, self.status.setText, status=self.status.text(), cancellable=True,
        )

    @staticmethod
    def _generate(factory, request, project, cancelled):
        if project is not None:
            from services.region_project_generation import generate_region_project
            return generate_region_project(project, preview=request.preview)

        worker = factory.create_generation_worker(request)
        worker.runtime_configurator.configure(request.performance_profile)
        result = worker.model_generator.generate(request.mode, request.values, request.mesh_override,
                                                 request.point_budget, cancelled, request.preview, None)
        if not result.is_success:
            raise ValueError(str(result.error))
        return result.value

    def _display(self, model):
        try:
            from vedo import Mesh, Plotter
            from vtkmodules.qt.QVTKRenderWindowInteractor import QVTKRenderWindowInteractor

            parts = []
            for part in iter_display_mesh_parts(model):
                actor = Mesh([part.vertices, part.faces]).color("#AEC5DE")
                if self.mesh:
                    actor.linewidth(1).linecolor("#3C536B")
                parts.append(actor)
            if not parts:
                self.status.setText(self.parentWidget().t("Numune bos.", "The specimen is empty."))
                return
            self.view = QVTKRenderWindowInteractor(self)
            self.layout().addWidget(self.view, 1)
            self.plotter = Plotter(qt_widget=self.view, bg="white", interactive=False)
            self.view.Initialize()
            self.plotter.show(*parts, axes=1, viewup="z", resetcam=True, interactive=False)
            self.status.hide()
        except (ImportError, RuntimeError, ValueError) as error:
            self.status.setText(str(error))

    def _release_preview(self):
        self.close_background_tasks()
        if self.plotter is not None:
            self.plotter.close()
            self.plotter = None
