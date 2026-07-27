from __future__ import annotations

import numpy as np
import pytest

from constants import CUSTOM_STRUT_ITEM
from core.libraries import lattice_library
from services.lattice_variant import apply_lattice_variant
from services.lattice_variant_constants import LATTICE_VARIANT_SHEET, LATTICE_VARIANT_STRUT
from services.structure_item_catalog import lattice_items


@pytest.mark.parametrize("name", [item for item in lattice_items() if item != CUSTOM_STRUT_ITEM])
def test_every_lattice_topology_has_distinct_strut_and_sheet_fields(name: str) -> None:
    """Every preset must produce a real finite Sheet field, not a relabeled Strut."""
    axis = np.linspace(0.0, 2.0 * np.pi, 13, dtype=np.float32)
    grids = np.meshgrid(axis, axis, axis, indexing="ij")
    source = lattice_library(name, *grids)
    strut = apply_lattice_variant(source, LATTICE_VARIANT_STRUT)
    sheet = apply_lattice_variant(source, LATTICE_VARIANT_SHEET)
    assert np.isfinite(sheet).all()
    assert not np.allclose(strut, sheet)

