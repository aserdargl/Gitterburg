from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, TypeVar


T = TypeVar("T")


@dataclass(frozen=True)
class Result(Generic[T]):
    """Generic result wrapper for success/failure outcomes."""

    value: T | None
    is_success: bool
    error: str | None = None

    @classmethod
    def ok(cls, value: T) -> "Result[T]":
        """Create a success result."""
        return cls(value=value, is_success=True, error=None)

    @classmethod
    def fail(cls, error: str) -> "Result[T]":
        """Create a failure result."""
        return cls(value=None, is_success=False, error=error)
