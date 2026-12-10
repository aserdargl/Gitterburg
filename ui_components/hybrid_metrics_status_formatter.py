from __future__ import annotations

from typing import Any

from services.hybrid_structure_metrics_constants import (
    HYBRID_STRUCTURE_METRICS_KEY,
    METRIC_GENERATOR_KEY,
    METRIC_NAME_KEY,
    METRIC_POROSITY_KEY,
    METRIC_SOLID_VOLUME_KEY,
    METRIC_SURFACE_AREA_KEY,
    METRIC_THICKNESS_APPROXIMATE_KEY,
    METRIC_THICKNESS_KEY,
)
from ui_components.hybrid_metrics_status_constants import (
    AREA_UNIT,
    COMBINED_LABEL_DEFAULT,
    COMBINED_LABEL_KEY,
    POROSITY_LABEL_DEFAULT,
    POROSITY_LABEL_KEY,
    SOLID_VOLUME_LABEL_DEFAULT,
    SOLID_VOLUME_LABEL_KEY,
    STRUCTURE_LABEL_DEFAULT,
    SURFACE_AREA_LABEL_DEFAULT,
    SURFACE_AREA_LABEL_KEY,
    THICKNESS_AVERAGE_LABEL_DEFAULT,
    THICKNESS_AVERAGE_LABEL_KEY,
    THICKNESS_LABEL_DEFAULT,
    THICKNESS_LABEL_KEY,
    THICKNESS_UNIT,
    VOLUME_UNIT,
)


def format_hybrid_metrics(profile: dict[str, Any], stats: Any, labels: dict[str, str]) -> str:
    """Format combined and per-structure Hybrid metrics for the status bar."""
    metrics = profile.get(HYBRID_STRUCTURE_METRICS_KEY, [])
    if not isinstance(metrics, list) or not metrics:
        return ""
    combined = _combined_text(metrics, stats, labels)
    structures = "".join(_structure_text(metric, labels) for metric in metrics)
    return f"{combined}{structures}"


def _combined_text(metrics: list[dict[str, Any]], stats: Any, labels: dict[str, str]) -> str:
    average, minimum, maximum = _thickness_summary(metrics)
    marker = "~" if any(bool(metric.get(METRIC_THICKNESS_APPROXIMATE_KEY)) for metric in metrics) else "="
    return (
        f"{_label(labels, COMBINED_LABEL_KEY, COMBINED_LABEL_DEFAULT)}: "
        f"{_label(labels, SOLID_VOLUME_LABEL_KEY, SOLID_VOLUME_LABEL_DEFAULT)}={float(stats.solid_volume):.4f} {VOLUME_UNIT}, "
        f"{_label(labels, POROSITY_LABEL_KEY, POROSITY_LABEL_DEFAULT)}={float(stats.porosity) * 100:.2f}%, "
        f"{_label(labels, THICKNESS_AVERAGE_LABEL_KEY, THICKNESS_AVERAGE_LABEL_DEFAULT)}{marker}{average:.3g} {THICKNESS_UNIT} "
        f"[{minimum:.3g}-{maximum:.3g}], "
        f"{_label(labels, SURFACE_AREA_LABEL_KEY, SURFACE_AREA_LABEL_DEFAULT)}={float(stats.surface_area):.3f} {AREA_UNIT}"
    )


def _structure_text(metric: dict[str, Any], labels: dict[str, str]) -> str:
    marker = "~" if bool(metric.get(METRIC_THICKNESS_APPROXIMATE_KEY)) else "="
    name = str(metric.get(METRIC_NAME_KEY, STRUCTURE_LABEL_DEFAULT))
    generator = str(metric.get(METRIC_GENERATOR_KEY, ""))
    porosity = float(metric.get(METRIC_POROSITY_KEY, 1.0))
    volume_fraction = 1.0 - porosity
    return (
        f" | {name} ({generator}): "
        f"{_label(labels, SOLID_VOLUME_LABEL_KEY, SOLID_VOLUME_LABEL_DEFAULT)}={float(metric.get(METRIC_SOLID_VOLUME_KEY, 0.0)):.4f} {VOLUME_UNIT}, "
        f"{_label(labels, 'metrics_volume_fraction', 'Volume Fraction')}={volume_fraction:.4f}, "
        f"{_label(labels, 'metrics_density', 'Density')}={volume_fraction * 100:.2f}%, "
        f"{_label(labels, POROSITY_LABEL_KEY, POROSITY_LABEL_DEFAULT)}={porosity * 100:.2f}%, "
        f"{_label(labels, THICKNESS_LABEL_KEY, THICKNESS_LABEL_DEFAULT)}{marker}{float(metric.get(METRIC_THICKNESS_KEY, 0.0)):.3g} {THICKNESS_UNIT}, "
        f"{_label(labels, SURFACE_AREA_LABEL_KEY, SURFACE_AREA_LABEL_DEFAULT)}={float(metric.get(METRIC_SURFACE_AREA_KEY, 0.0)):.3f} {AREA_UNIT}"
    )


def _thickness_summary(metrics: list[dict[str, Any]]) -> tuple[float, float, float]:
    thicknesses = [float(metric.get(METRIC_THICKNESS_KEY, 0.0)) for metric in metrics]
    volumes = [max(float(metric.get(METRIC_SOLID_VOLUME_KEY, 0.0)), 0.0) for metric in metrics]
    total_volume = sum(volumes)
    average = sum(value * volume for value, volume in zip(thicknesses, volumes)) / total_volume if total_volume else sum(thicknesses) / len(thicknesses)
    return average, min(thicknesses), max(thicknesses)


def _label(labels: dict[str, str], key: str, fallback: str) -> str:
    return str(labels.get(key, fallback))
