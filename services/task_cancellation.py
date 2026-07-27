"""Cooperative cancellation primitives for long-running service tasks."""

from __future__ import annotations

from collections.abc import Callable


class TaskCancelledError(Exception):
    """Signal that a background task was stopped by the user."""


def raise_if_task_cancelled(cancel_check: Callable[[], bool] | None) -> None:
    """Raise the shared cancellation signal when a task has been stopped."""
    if cancel_check is not None and cancel_check():
        raise TaskCancelledError("Task cancelled by user.")
