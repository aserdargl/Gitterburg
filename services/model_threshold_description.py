from __future__ import annotations

from services.model_service_constants import TPMS_FAMILY, TPMS_THRESHOLD_LABEL


def density_threshold_description(density_pct: float, threshold: float, family: str) -> str:
    """Return the density result with the calculated TPMS C coefficient."""
    density_text = f"rho={density_pct:.1f}%"
    if family != TPMS_FAMILY:
        return density_text
    return f"{density_text} | {TPMS_THRESHOLD_LABEL}={threshold:.6g}"

