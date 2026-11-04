"""Run widget work in short, cancellable Qt event-loop slices."""
from time import perf_counter

from PySide6.QtCore import QObject, QTimer, Slot

SLICE_INTERVAL_MS = 1
SLICE_BUDGET_SECONDS = .004


def drain_slices(iterator):
    """Execute the same plan synchronously for noninteractive callers."""
    while True:
        try:
            next(iterator)
        except StopIteration as finished:
            return finished.value


class GuiSlices(QObject):
    """Keep iterator lifetime tied to its GUI owner."""

    def __init__(self, owner, iterator, done, failed):
        super().__init__(owner)
        self.iterator, self.done, self.failed = iterator, done, failed
        if not hasattr(owner, "_gui_slice_tasks"):
            owner._gui_slice_tasks = set()
        owner._gui_slice_tasks.add(self)
        self.timer = QTimer(self)
        self.timer.setInterval(SLICE_INTERVAL_MS)
        self.timer.timeout.connect(self.advance)
        self.timer.start()

    @Slot()
    def advance(self):
        if getattr(self.parent(), "_background_closed", False):
            self.finish()
            return
        try:
            deadline = perf_counter() + SLICE_BUDGET_SECONDS
            while True:
                next(self.iterator)
                if perf_counter() >= deadline:
                    break
        except StopIteration as result:
            done, failed = self.done, self.failed
            self.finish()
            try:
                done(result.value)
            except Exception as error:
                failed(error)
        except Exception as error:
            failed = self.failed
            self.finish()
            failed(error)

    def finish(self):
        self.parent()._gui_slice_tasks.discard(self)
        self.timer.stop()
        self.iterator.close()
        self.iterator = self.done = self.failed = None
        self.deleteLater()
