from __future__ import annotations

import numpy as np
import pytest

from services.fusion_density_field import build_fusion_density_field


def test_fusion_density_uses_final_occupancy_and_shows_merge_transition() -> None:
    """Local density must expose final solid fill instead of requested labels."""
    signed = _transition_signed_field()
    values = {"structures": [{"cell": 1.0}, {"cell": 1.0}]}

    field = build_fusion_density_field(
        "Fusion", values, signed, (3.0, 3.0, 3.0)
    )

    assert field is not None
    assert float(field[2, 4, 4]) == pytest.approx(100.0 / 3.0, abs=0.1)
    assert float(field[12, 4, 4]) == pytest.approx(200.0 / 3.0, abs=0.1)
    assert field[6, 4, 4] < field[8, 4, 4]


def test_fusion_density_requires_final_solid_field() -> None:
    """A target density must never be painted when final occupancy is absent."""
    values = {"structures": [{"density": 20.0}, {"density": 30.0}]}

    field = build_fusion_density_field(
        "Fusion", values, None, (1.0, 1.0, 1.0)
    )

    assert field is None


def _transition_signed_field() -> np.ndarray:
    solid = np.zeros((15, 9, 9), dtype=bool)
    solid[:7, 0::3, :] = True
    solid[7:, 0::3, :] = True
    solid[7:, 1::3, :] = True
    return np.where(solid, -1.0, 1.0).astype(np.float32)

