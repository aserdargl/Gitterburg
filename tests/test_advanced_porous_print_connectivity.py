from __future__ import annotations

import numpy as np
from scipy.ndimage import generate_binary_structure, label

from services.advanced_porous_connectivity_constants import (
    BRIDGE_FLOATING_PARTS,
    REMOVE_FLOATING_PARTS,
)
from services.advanced_porous_print_connectivity import enforce_print_connectivity


def test_remove_keeps_build_plate_anchored_component() -> None:
    binary = _separated_blocks()

    result = enforce_print_connectivity(binary, REMOVE_FLOATING_PARTS, "Z+")

    assert result.component_count == 2
    assert result.removed_voxels == 8
    assert result.binary[1, 1, 0]
    assert not result.binary[4, 4, 5]


def test_negative_build_direction_selects_opposite_anchor() -> None:
    result = enforce_print_connectivity(_separated_blocks(), REMOVE_FLOATING_PARTS, "Z-")

    assert result.binary[4, 4, 5]
    assert not result.binary[1, 1, 0]


def test_bridge_preserves_blocks_and_creates_one_component() -> None:
    binary = _separated_blocks()

    result = enforce_print_connectivity(binary, BRIDGE_FLOATING_PARTS, "Z+")
    _labels, count = label(result.binary, structure=generate_binary_structure(3, 1))

    assert count == 1
    assert result.bridge_voxels > 0
    assert np.all(result.binary[binary])


def _separated_blocks() -> np.ndarray:
    binary = np.zeros((7, 7, 7), dtype=bool)
    binary[1:3, 1:3, 0:2] = True
    binary[4:6, 4:6, 5:7] = True
    return binary
