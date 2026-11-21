"""Regression coverage for real-valued sampled Schoen fields in Morph."""

import numpy as np
import pytest

from services.tpms_morph_field import MorphParameters, _field_gradient, evaluate_morph
from services.tpms_morph_mesh import generate_morph


@pytest.mark.parametrize("material", ["Batwing", "Manta"])
def test_sampled_gradient_is_finite_and_real(material):
    coordinates = np.array([0.43, 1.27, 2.13])
    value, gradient = _field_gradient(material, coordinates)
    assert np.isrealobj(value)
    for component in gradient:
        assert np.isrealobj(component)
        assert np.all(np.isfinite(component))


@pytest.mark.parametrize("material", ["Batwing", "Manta"])
@pytest.mark.parametrize("target", [1, 2])
def test_sampled_morph_gradient_matches_real_difference(material, target):
    parameters = MorphParameters(
        material_1=material if target == 1 else "Gyroid",
        material_2=material if target == 2 else "Gyroid",
        variant="TransitionPhase", phase_target=target,
        phase_shift=(0.07, 0.11, 0.13),
    )
    point = np.array([1.31, 2.71, 14.11])
    field, gradient, _, _ = evaluate_morph(*point, parameters)
    assert np.isfinite(field)
    assert all(np.isfinite(component) for component in gradient)
    # Sampled fields are float32 and piecewise linear: compare at a
    # displacement that is resolvable in the underlying phase grid.
    delta = 0.004
    for axis in range(3):
        offset = np.eye(3)[axis] * delta
        numerical = (
            evaluate_morph(*(point + offset), parameters)[0]
            - evaluate_morph(*(point - offset), parameters)[0]
        ) / (2 * delta)
        assert gradient[axis] == pytest.approx(numerical, abs=0.025, rel=0.08)


@pytest.mark.parametrize("material", ["Batwing", "Manta"])
@pytest.mark.parametrize("streamed", [False, True])
def test_sampled_morph_generates_normal_and_streamed(material, streamed):
    parameters = MorphParameters(
        dimensions=(6., 6., 6.), cell=3., spacing=0.3,
        start=2., end=4., material_1=material,
        material_2="Gyroid", match_density=False, thickness=0.5,
    )
    model = generate_morph(
        parameters, chunked_enabled=streamed,
        block_target_points=512 if streamed else None,
    )
    assert model.profile["morph_quality"]["valid"]
    assert np.isfinite(model.stats.relative_density)
