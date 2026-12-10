"""One full generation and export at a time, with cooperative cancellation."""

from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

from PySide6.QtCore import QThread, Qt

from services.sample_batch import publish_sample
from services.task_cancellation import TaskCancelledError, raise_if_task_cancelled


class SampleBatchWorker(QThread):
    def __init__(self, factory, request, output, export, parent=None, region_project=None):
        super().__init__(parent)
        self.factory, self.request, self.output, self.export = factory, request, Path(output), export
        self.region_project = region_project
        self.cancelled = Event()
        self.paths, self.error = [], ""
        self._generation_worker = None

    def cancel(self):
        self.cancelled.set()
        if self._generation_worker is not None:
            self._generation_worker.cancel()

    def run(self):
        model = None
        try:
            raise_if_task_cancelled(self.cancelled.is_set)
            if self.region_project is not None:
                from services.region_project_generation import generate_region_project
                model = generate_region_project(self.region_project, preview=False)
            else:
                worker = self.factory.create_generation_worker(self.request)
                self._generation_worker = worker
                models, errors = [], []
                worker.finished.connect(lambda *args: models.append(args[-1]), Qt.ConnectionType.DirectConnection)
                worker.failed.connect(lambda *args: errors.append(str(args[-1])), Qt.ConnectionType.DirectConnection)
                if self.cancelled.is_set():
                    worker.cancel()
                worker.run()
                raise_if_task_cancelled(self.cancelled.is_set)
                if errors or not models:
                    raise ValueError(errors[0] if errors else "Generation produced no model.")
                model = models.pop()
                worker.deleteLater()
            raise_if_task_cancelled(self.cancelled.is_set)
            with TemporaryDirectory(prefix=".gitterburg-sample-", dir=self.output.parent) as temporary:
                paths = self.export(str(Path(temporary) / self.output.name), model, self.cancelled.is_set)
                raise_if_task_cancelled(self.cancelled.is_set)
                self.paths = publish_sample(temporary, self.output.parent, paths)
        except TaskCancelledError:
            return
        except Exception as error:
            self.error = str(error)
        finally:
            self._generation_worker = None
            model = None
