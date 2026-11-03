"""Typing-only state required by the existing background task mixin."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from PySide6.QtCore import QThread

    from services.background_task_worker import BackgroundTaskWorker
    from ui_components.background_task_progress_relay import BackgroundTaskProgressRelay


class TaskStatus(Protocol):
    """Status text sink supplied by the main-window layout."""

    def setText(self, text: str) -> None: ...


class TaskProgress(Protocol):
    """Progress controls used by the existing show/hide hooks."""

    def setRange(self, minimum: int, maximum: int) -> None: ...
    def setValue(self, value: int) -> None: ...
    def show(self) -> None: ...
    def hide(self) -> None: ...


class TaskGenerationLifecycle(Protocol):
    """Generation activity queried before showing background progress."""

    def has_active_thread(self) -> bool: ...


class BackgroundTaskHost(Protocol):
    """Host state consumed by BackgroundTaskMixin, without Qt ownership changes.

    The layout supplies status/spinner and dependency binding supplies lifecycle.
    Spinner and lifecycle may be absent on partial hosts; existing probes remain.
    The mixin itself initializes the registry and UI-thread progress relay.
    The actual host must remain a QObject for thread/relay parenting; this state
    view deliberately does not model QObject or the mixin's own methods.
    """

    status: TaskStatus
    spinner: TaskProgress
    generation_lifecycle: TaskGenerationLifecycle | None
    _background_tasks: dict[
        str, tuple[QThread, BackgroundTaskWorker, tuple, Callable, Callable | None]
    ]
    _background_progress_relay: BackgroundTaskProgressRelay
