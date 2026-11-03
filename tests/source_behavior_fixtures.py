"""Reuse the existing isolated application without native VTK rendering."""

import pytest

from test_bottom_workbench_layout import window as _workbench_window


@pytest.fixture(scope="module", name="window")
def behavior_window(tmp_path_factory):
    """Build the established offscreen host with isolated application storage."""
    yield from _workbench_window.__wrapped__(tmp_path_factory)
