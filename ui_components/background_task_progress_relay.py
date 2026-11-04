"""Give worker progress an explicit Qt receiver owned by the UI thread."""

from collections.abc import Callable

from PySide6.QtCore import QObject, Slot


class BackgroundTaskProgressRelay(QObject):
    """Deliver progress through a real QObject slot, including dynamic mixins."""

    def __init__(self, callback: Callable[[str, str], None], parent: QObject, on_finished=None) -> None:
        """Bind the UI callback and inherit its owning thread from the parent."""
        super().__init__(parent)
        self._callback = callback
        self._on_finished = on_finished

    @Slot(str, str)
    def deliver(self, task_id: str, message: str) -> None:
        """Invoke the injected callback on this receiver's UI thread."""
        self._callback(task_id, message)


    @Slot()
    def finished(self) -> None:
        """Deliver thread completion through an explicit GUI-thread receiver."""
        if self._on_finished is not None:
            self._on_finished()
