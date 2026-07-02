import numpy as np
import pytest

from core.research_lattice_fields import RESEARCH_LATTICE_FUNCTIONS


@pytest.mark.parametrize(
    "name",
    [name for name in RESEARCH_LATTICE_FUNCTIONS if name != "Custom Strut Designer"],
)
def test_research_lattice_field_is_finite_and_periodic(name: str) -> None:
    """Every preset must return a finite field with matching periodic faces."""
    axis = np.linspace(0.0, 2.0 * np.pi, 7)
    x, y, z = np.meshgrid(axis, axis, axis, indexing="ij")
    field = RESEARCH_LATTICE_FUNCTIONS[name](x, y, z)
    assert field.shape == x.shape
    assert np.isfinite(field).all()
    assert np.allclose(field[0], field[-1])
    assert np.allclose(field[:, 0], field[:, -1])
    assert np.allclose(field[:, :, 0], field[:, :, -1])
