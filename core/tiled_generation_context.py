"""Scoped grid and global-reduction hooks for bounded model generation."""

from contextlib import contextmanager
from contextvars import ContextVar


_current = ContextVar("tiled_generation", default=None)


def tiled_generation_state():
    return _current.get()


@contextmanager
def use_tiled_generation(state):
    token = _current.set(state)
    try:
        yield state
    finally:
        _current.reset(token)
