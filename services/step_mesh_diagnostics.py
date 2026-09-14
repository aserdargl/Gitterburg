"""Describe invalid export arrays while preserving original mesh indices."""

import numpy as np

from services import step_mesh_diagnostic_constants as labels
from services.step_geometry_constants import STEP_ARRAY_ERROR
from services.step_triangle_analysis import triangle_area_masks


def step_mesh_input_error(vertices: np.ndarray, faces: np.ndarray) -> str | None:
    """Return bounded, actionable diagnostics or None for valid input arrays."""
    issues = _array_issues(vertices, faces)
    if not issues:
        issues = _geometry_issues(vertices, faces)
    if not issues:
        return None
    summary = labels.STEP_DIAGNOSTIC_ARRAYS.format(
        vertices_shape=vertices.shape, vertices_dtype=vertices.dtype,
        faces_shape=faces.shape, faces_dtype=faces.dtype)
    return "\n".join([STEP_ARRAY_ERROR, labels.STEP_DIAGNOSTIC_HEADER, summary, labels.STEP_DIAGNOSTIC_AREA_METHOD,
                      labels.STEP_DIAGNOSTIC_IDS.format(limit=labels.STEP_DIAGNOSTIC_SAMPLE_LIMIT), *issues])


def _array_issues(vertices, faces):
    issues = []
    for name, array in ((labels.STEP_DIAGNOSTIC_VERTICES, vertices), (labels.STEP_DIAGNOSTIC_FACES, faces)):
        if array.ndim != 2 or array.shape[1] != labels.STEP_TRIANGLE_WIDTH:
            issues.append(labels.STEP_DIAGNOSTIC_SHAPE.format(name=name, shape=array.shape))
    if not (np.issubdtype(vertices.dtype, np.integer) or np.issubdtype(vertices.dtype, np.floating)):
        issues.append(labels.STEP_DIAGNOSTIC_DTYPE.format(name=labels.STEP_DIAGNOSTIC_VERTICES,
                      expected=labels.STEP_DIAGNOSTIC_REAL, dtype=vertices.dtype))
    if not np.issubdtype(faces.dtype, np.integer):
        issues.append(labels.STEP_DIAGNOSTIC_DTYPE.format(name=labels.STEP_DIAGNOSTIC_FACES,
                      expected=labels.STEP_DIAGNOSTIC_INTEGER, dtype=faces.dtype))
    return issues


def _geometry_issues(vertices, faces):
    finite = np.all(np.isfinite(vertices), axis=1)
    valid_indices = np.all((faces >= 0) & (faces < len(vertices)), axis=1)
    issues = _issue_samples(labels.STEP_DIAGNOSTIC_NONFINITE, ~finite, vertices, labels.STEP_DIAGNOSTIC_VERTICES)
    issues += _issue_samples(labels.STEP_DIAGNOSTIC_INDICES, ~valid_indices, faces, labels.STEP_DIAGNOSTIC_FACES)
    if not np.all(valid_indices):
        issues.append(labels.STEP_DIAGNOSTIC_RANGE.format(maximum=len(vertices) - 1))
    safe_ids = np.flatnonzero(valid_indices)
    invalid_coordinates = np.zeros(len(faces), dtype=bool)
    invalid_coordinates[safe_ids] = ~np.all(finite[faces[safe_ids]], axis=1)
    issues += _issue_samples(labels.STEP_DIAGNOSTIC_REFERENCES, invalid_coordinates, faces, labels.STEP_DIAGNOSTIC_FACES)
    checkable = valid_indices & ~invalid_coordinates
    return _with_area_issues(issues, vertices, faces, checkable)


def _with_area_issues(issues, vertices, faces, checkable):
    errors, notes = _area_issues(vertices, faces, checkable)
    issues += errors
    if issues:
        issues += notes
    return issues


def _area_issues(vertices, faces, checkable):
    indices = np.flatnonzero(checkable)
    coincident, collinear, precision, arithmetic = triangle_area_masks(vertices[faces[indices]])
    issues = _area_samples(labels.STEP_DIAGNOSTIC_DEGENERATE, coincident | collinear, indices, vertices, faces)
    issues += _area_samples(labels.STEP_DIAGNOSTIC_COINCIDENT, coincident, indices, vertices, faces)
    issues += _area_samples(labels.STEP_DIAGNOSTIC_COLLINEAR, collinear, indices, vertices, faces)
    issues += _area_samples(labels.STEP_DIAGNOSTIC_ARITHMETIC, arithmetic, indices, vertices, faces)
    notes = _area_samples(labels.STEP_DIAGNOSTIC_PRECISION, precision, indices, vertices, faces)
    skipped = int(np.count_nonzero(~checkable))
    if skipped:
        notes.append(labels.STEP_DIAGNOSTIC_SKIPPED.format(count=skipped))
    return issues, notes


def _area_samples(label, mask, indices, vertices, faces):
    selected = indices[mask]
    full_mask = np.zeros(len(faces), dtype=bool)
    full_mask[selected] = True
    issues = _issue_samples(label, full_mask, faces, labels.STEP_DIAGNOSTIC_FACES)
    issues.extend(labels.STEP_DIAGNOSTIC_COORDINATES.format(
        index=int(index), coordinates=vertices[faces[index]].tolist())
        for index in selected[:labels.STEP_DIAGNOSTIC_SAMPLE_LIMIT])
    return issues


def _issue_samples(label, mask, array, name):
    indices = np.flatnonzero(mask)
    if not len(indices):
        return []
    sample = indices[:labels.STEP_DIAGNOSTIC_SAMPLE_LIMIT]
    issues = [labels.STEP_DIAGNOSTIC_GROUP.format(label=label, count=len(indices), ids=sample.tolist())]
    issues.extend(labels.STEP_DIAGNOSTIC_SAMPLE.format(name=name, index=int(index), values=array[index].tolist())
                  for index in sample)
    return issues
