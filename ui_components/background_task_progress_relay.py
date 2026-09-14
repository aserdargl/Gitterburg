"""Give worker progress an explicit Qt receiver owned by the UI thread."""

from collections.abc import Callable

from PySide6.QtCore import QObject, Slot


class BackgroundTaskProgressRelay(QObject):
    """Deliver progress through a real QObject slot, including dynamic mixins."""

    def __init__(self, callback: Callable[[str, str], None], parent: QObject) -> None:
        """Bind the UI callback and inherit its owning thread from the parent."""
        super().__init__(parent)
        self._callback = callback

    @Slot(str, str)
    def deliver(self, task_id: str, message: str) -> None:
        """Invoke the injected callback on this receiver's UI thread."""
        self._callback(task_id, message)

