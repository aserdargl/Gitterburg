"""Nominal span calculation for concentric wall layers."""


def wall_layer_span(thickness: float, gap: float, count: int) -> float:
    """Return the total radial span occupied by wall layers and their gaps."""
    layer_count = max(int(count), 0)
    if layer_count == 0:
        return 0.0
    return layer_count * max(float(thickness), 0.0) + (layer_count - 1) * max(float(gap), 0.0)

