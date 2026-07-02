from pathlib import Path

import pytest

from services.custom_strut_graph import load_custom_strut_edges, save_custom_strut_text


def test_custom_strut_graph_round_trips(tmp_path: Path) -> None:
    """A valid normalized node-edge graph must persist and load as segments."""
    path = tmp_path / "custom.json"
    result = save_custom_strut_text('{"nodes":[[0,0,0],[1,1,1]],"edges":[[0,1]]}', path)
    assert result.ok
    assert load_custom_strut_edges(path) == (((0.0, 0.0, 0.0), (1.0, 1.0, 1.0)),)


def test_custom_strut_rejects_invalid_node_coordinates(tmp_path: Path) -> None:
    """Coordinates outside the normalized cell must be rejected."""
    result = save_custom_strut_text('{"nodes":[[0,0,0],[2,1,1]],"edges":[[0,1]]}', tmp_path / "bad.json")
    assert not result.ok


def test_missing_custom_strut_does_not_fall_back_to_bcc(tmp_path: Path) -> None:
    """Missing custom data must fail explicitly instead of generating BCC."""
    with pytest.raises(ValueError, match="Define and save"):
        load_custom_strut_edges(tmp_path / "missing.json")

