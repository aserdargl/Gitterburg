"""Give worker progress an explicit Qt receiver owned by the UI thread."""

from collections.abc import Callable

from PyQt6.QtCore import QObject, QCoreApplication, pyqtSignal as Signal, pyqtSlot as Slot
from weakref import WeakMethod
from qt_compat import isValid


class BackgroundTaskProgressRelay(QObject):
    """Deliver progress through a real QObject slot, including dynamic mixins."""

    def __init__(self, callback: Callable[[str, str], None], parent: QObject) -> None:
        """Bind the UI callback and inherit its owning thread from the parent."""
        super().__init__(parent)
        try:
            self._callback = WeakMethod(callback)
        except TypeError:
            self._callback = lambda: callback

    @Slot(str, str)
    def deliver(self, task_id: str, message: str) -> None:
        """Invoke the injected callback on this receiver's UI thread."""
        callback = self._callback()
        if callback is not None:
            callback(task_id, message)



class BackgroundTaskCompletionRelay(QObject):
    """Keep one signal sender alive throughout the application's pool lifetime."""

    completed = Signal(object)

    def __init__(self) -> None:
        super().__init__(QCoreApplication.instance())
        from PyQt6.QtCore import Qt
        self.completed.connect(self.deliver, Qt.ConnectionType.QueuedConnection)

    @Slot(object)
    def deliver(self, completion) -> None:
        """Finish on the GUI thread, or clean up a destroyed owner's data."""
        owner_callback, orphan_cleanup = completion
        callback = owner_callback()
        if callback is not None and isValid(callback.__self__):
            callback()
        else:
            orphan_cleanup()
