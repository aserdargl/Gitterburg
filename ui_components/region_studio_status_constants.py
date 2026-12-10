from __future__ import annotations

REGION_STUDIO_DEFAULT_WARNING_NAME = "Interphase"
REGION_STUDIO_DEFAULT_WARNING_REASON = "Heavy interphase generation"
REGION_STUDIO_DEFAULT_WARNING_RECOMMENDATION = "Use lower mesh or larger cell size."
REGION_STUDIO_STATUS_EN_TEMPLATE = (
    "{prefix} | Surface Area: {surface_area:.3f} mm^2 | "
    "Solid Volume: {solid_volume:.4f} mm^3 | "
    "Volume Fraction: {volume_fraction:.4f} | Density: {density:.2f}% | Porosity: {porosity:.2f}% | Faces: {faces}{resolution_summary}"
)
REGION_STUDIO_STATUS_NO_STATS_TEMPLATE = "{prefix} | Faces: {faces}{resolution_summary}"
REGION_STUDIO_STATUS_TR_TEMPLATE = (
    "{prefix} | Yuzey Alani: {surface_area:.3f} mm^2 | "
    "Kati Hacim: {solid_volume:.4f} mm^3 | "
    "Hacim Orani: {volume_fraction:.4f} | Yogunluk: {density:.2f}% | Porozite: {porosity:.2f}% | Faces: {faces}{resolution_summary}"
)
REGION_STUDIO_WARNING_APPLIED_TEMPLATE = (
    "Uygulanan: mesh {requested_mesh} -> {applied_mesh}, "
    "point budget {requested_point_budget} -> {applied_point_budget}"
)
REGION_STUDIO_WARNING_INTRO = "Interphase otomatik hafifletildi."
REGION_STUDIO_WARNING_POROUS_TEMPLATE = "Porous ayari: grid {grid_size}, seed {seed_count}, iteration {iterations}"
REGION_STUDIO_WARNING_RECOMMENDATION_TEMPLATE = "Tavsiye: {recommendation}"
REGION_STUDIO_WARNING_REASON_TEMPLATE = "Neden: {reason}"
REGION_STUDIO_WARNING_TITLE = "Interphase Auto-Lightening"
