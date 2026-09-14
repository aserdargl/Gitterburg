"""Build six selectable virtual faces around one rendered object."""

from math import isfinite


def build_virtual_box_surface(pyvista_module, bounds: tuple[float, ...]):
    """Return one six-quad box surface matching valid world-space bounds."""
    values = tuple(float(value) for value in bounds)
    if len(values) != 6 or not all(isfinite(value) for value in values):
        raise ValueError("Virtual surface bounds must contain six finite values.")
    if any(values[index] >= values[index + 1] for index in (0, 2, 4)):
        raise ValueError("Virtual surface bounds must enclose a three-dimensional object.")
    return pyvista_module.Box(bounds=values)

