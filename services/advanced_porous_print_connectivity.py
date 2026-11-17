from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.ndimage import (
    binary_dilation,
    distance_transform_edt,
    generate_binary_structure,
    label,
    minimum_position,
)

from services.advanced_porous_connectivity_constants import (
    BRIDGE_DILATION_ITERATIONS,
    BRIDGE_FLOATING_PARTS,
    FACE_CONNECTIVITY_RANK,
)


@dataclass(frozen=True)
class PrintConnectivityResult:
    """Result of enforcing a single printable solid component."""

    binary: np.ndarray
    component_count: int
    removed_voxels: int
    bridge_voxels: int


def enforce_print_connectivity(binary: np.ndarray, method: str, build_direction: str) -> PrintConnectivityResult:
    """Return one solid component anchored from the selected build direction."""
    solid = np.asarray(binary, dtype=bool)
    labels, count = label(solid, structure=_face_structure())
    if count <= 1:
        return PrintConnectivityResult(solid.copy(), count, 0, 0)
    anchor = _anchor_label(labels, count, build_direction)
    if method != BRIDGE_FLOATING_PARTS:
        return _removed_result(solid, labels == anchor, count)
    return _bridged_result(solid, labels, anchor, count)


def _face_structure() -> np.ndarray:
    return generate_binary_structure(3, FACE_CONNECTIVITY_RANK)


def _anchor_label(labels: np.ndarray, count: int, direction: str) -> int:
    axis, index = _build_plate_slice(direction)
    plate_labels = np.unique(np.take(labels, index, axis=axis))
    candidates = plate_labels[plate_labels > 0]
    if candidates.size == 0:
        candidates = np.arange(1, count + 1)
    sizes = np.bincount(labels.ravel(), minlength=count + 1)
    return int(candidates[np.argmax(sizes[candidates])])


def _build_plate_slice(direction: str) -> tuple[int, int]:
    axis = {"X": 0, "Y": 1, "Z": 2}.get(str(direction)[:1].upper(), 2)
    return axis, -1 if str(direction).endswith("-") else 0


def _removed_result(solid: np.ndarray, connected: np.ndarray, count: int) -> PrintConnectivityResult:
    removed = int(np.count_nonzero(solid & ~connected))
    return PrintConnectivityResult(connected, count, removed, 0)


def _bridged_result(solid: np.ndarray, labels: np.ndarray, anchor: int, count: int) -> PrintConnectivityResult:
    bridges = _component_bridges(labels, anchor, count)
    printable = solid | bridges
    added = int(np.count_nonzero(bridges & ~solid))
    return PrintConnectivityResult(printable, count, 0, added)


def _component_bridges(labels: np.ndarray, anchor: int, count: int) -> np.ndarray:
    anchor_mask = labels == anchor
    distances, nearest = distance_transform_edt(~anchor_mask, return_indices=True)
    bridges = np.zeros(labels.shape, dtype=bool)
    component_ids = np.delete(np.arange(1, count + 1), anchor - 1)
    # Resolve equal-distance candidates by their global C-order voxel index.
    # minimum_position with a vector of labels inherits unstable sort ties;
    # an explicit rule keeps the disk and in-memory solvers identical.
    flat_labels=labels.ravel()
    positions=np.arange(labels.size)
    order=np.lexsort((positions,distances.ravel(),flat_labels))
    sorted_labels=flat_labels[order]
    first=np.r_[True,sorted_labels[1:]!=sorted_labels[:-1]]
    best=np.zeros(count+1,np.int64)
    best[sorted_labels[first]]=order[first]
    starts=np.column_stack(np.unravel_index(best[component_ids],labels.shape))
    for start in starts:
        _add_component_bridge(bridges, np.asarray(start), nearest)
    return binary_dilation(bridges, structure=_face_structure(), iterations=BRIDGE_DILATION_ITERATIONS)


def _add_component_bridge(
    bridges: np.ndarray,
    start: np.ndarray,
    nearest: np.ndarray,
) -> None:
    end = nearest[(slice(None), *start)].astype(int)
    bridges[tuple(_voxel_line(start, end).T)] = True


def _voxel_line(start: np.ndarray, end: np.ndarray) -> np.ndarray:
    steps = int(np.max(np.abs(end - start))) + 1
    coordinates = np.linspace(start, end, max(steps, 2))
    return np.unique(np.rint(coordinates).astype(int), axis=0)
