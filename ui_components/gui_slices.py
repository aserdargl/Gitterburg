"""Run widget work in short, cancellable Qt event-loop slices."""
from time import perf_counter

from PySide6.QtCore import QObject, QTimer, Qt, Slot

SLICE_INTERVAL_MS = 2
SLICE_BUDGET_SECONDS = .002


def drain_slices(iterator):
    """Execute the same plan synchronously for noninteractive callers."""
    while True:
        try:
            next(iterator)
        except StopIteration as finished:
            return finished.value


class GuiSlices(QObject):
    """Keep iterator lifetime tied to its GUI owner."""

    # Optional in-memory diagnostic hook; never perform trace I/O in the GUI loop.
    step_observer = None

    def __init__(self, owner, iterator, done, failed, *, budget_seconds=SLICE_BUDGET_SECONDS,
                 interval_ms=SLICE_INTERVAL_MS):
        super().__init__(owner)
        self.iterator, self.done, self.failed = iterator, done, failed
        self.budget_seconds = budget_seconds
        if not hasattr(owner, "_gui_slice_tasks"):
            owner._gui_slice_tasks = set()
        owner._gui_slice_tasks.add(self)
        self.timer = QTimer(self)
        # These short, finite UI jobs need millisecond scheduling on Windows;
        # coarse timers can add a platform timer tick between every slice.
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setInterval(interval_ms)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.advance)
        self.timer.start()

    @Slot()
    def advance(self):
        if getattr(self.parent(), "_background_closed", False):
            self.finish()
            return
        try:
            deadline = perf_counter() + self.budget_seconds
            while True:
                self._advance_step()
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
        if self.iterator is not None:
            # Rearm after work, so a slow slice cannot queue a catch-up timeout.
            self.timer.start()

    def _advance_step(self):
        observer = GuiSlices.step_observer
        if observer is None:
            return next(self.iterator)
        before = _slice_location(self.iterator)
        started = perf_counter()
        try:
            return next(self.iterator)
        finally:
            observer((perf_counter() - started) * 1000, before, _slice_location(self.iterator))

    def finish(self):
        self.parent()._gui_slice_tasks.discard(self)
        self.timer.stop()
        self.iterator.close()
        self.iterator = self.done = self.failed = None
        self.deleteLater()


def _slice_location(iterator):
    locations = []
    while getattr(iterator, "gi_frame", None) is not None:
        frame = iterator.gi_frame
        locations.append(f"{frame.f_code.co_name}:{frame.f_lineno}")
        iterator = iterator.gi_yieldfrom or frame.f_locals.get("iterator")
    return " -> ".join(locations)
