"""Weave geometry is stored in millimetres, including micrometre-scale models."""
MIN_SIZE_MM = 0.0001
MIN_PITCH_MM = 1e-8
SIZE_DECIMALS = 6


def measurement(value, digits=2):
    """Retain conventional formatting unless rounding would hide a small result."""
    return f"{value:.5g}" if 0 < abs(value) < 10**-digits else f"{value:,.{digits}f}"
