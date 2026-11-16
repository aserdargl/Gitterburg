"""Scoped surface extraction overrides shared by generation engines."""

from contextlib import contextmanager
from contextvars import ContextVar


_extractor = ContextVar("surface_extractor", default=None)


def active_surface_extractor():
    return _extractor.get()


@contextmanager
def use_surface_extractor(extractor):
    token = _extractor.set(extractor)
    try:
        yield
    finally:
        _extractor.reset(token)
