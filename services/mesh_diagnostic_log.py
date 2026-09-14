"""Persist geometry evidence independently of temporary export workers."""

import hashlib
import json
import logging
import os
from datetime import datetime, timezone
from uuid import uuid4

import numpy as np

from services.mesh_diagnostic_constants import (
    MESH_DIAGNOSTIC_DIRECTORY, MESH_DIAGNOSTIC_ARRAY_LIMIT,
    MESH_DIAGNOSTIC_SNAPSHOT_LIMIT_BYTES,
)
from services.mesh_topology_diagnostic import mesh_topology_diagnostic


def diagnostic_json_default(value):
    """Serialize settings without expanding large embedded geometry arrays."""
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, np.ndarray):
        return value.tolist() if value.size <= MESH_DIAGNOSTIC_ARRAY_LIMIT else _array_info(value)
    return str(value)


def record_mesh_diagnostic(stage, vertices, faces, context=None) -> dict:
    """Save a stage report and an exact failing mesh; logging never aborts work."""
    try:
        return _record_mesh(stage, np.asarray(vertices), np.asarray(faces), context or {})
    except Exception as error:
        logging.getLogger(__name__).warning("Mesh diagnostics unavailable: %s", error)
        return {}


def record_mesh_operation_outcome(stage: str, details: dict) -> None:
    """Persist operation outcomes even after the STEP temporary directory is removed."""
    try:
        MESH_DIAGNOSTIC_DIRECTORY.mkdir(parents=True, exist_ok=True)
        payload = {"stage": stage, "timestamp": datetime.now(timezone.utc).isoformat(),
                   "pid": os.getpid(), **details}
        path = MESH_DIAGNOSTIC_DIRECTORY / f"{stage}-{uuid4().hex}.json"
        path.write_text(json.dumps(payload, default=diagnostic_json_default, indent=2), encoding="utf-8")
    except Exception as error:
        logging.getLogger(__name__).warning("Mesh outcome log unavailable: %s", error)


def _record_mesh(stage, vertices, faces, context):
    topology = mesh_topology_diagnostic(vertices, faces)
    fingerprint = _fingerprint(vertices, faces)
    MESH_DIAGNOSTIC_DIRECTORY.mkdir(parents=True, exist_ok=True)
    payload = {"stage": stage, "timestamp": datetime.now(timezone.utc).isoformat(),
               "pid": os.getpid(), "mesh_sha256": fingerprint, "context": context,
               "vertices": _array_info(vertices), "faces": _array_info(faces), **topology}
    payload["snapshot"] = _snapshot(vertices, faces, fingerprint, topology)
    path = MESH_DIAGNOSTIC_DIRECTORY / f"{stage}-{uuid4().hex}.json"
    path.write_text(json.dumps(payload, default=diagnostic_json_default, indent=2), encoding="utf-8")
    return topology


def _snapshot(vertices, faces, fingerprint, topology):
    invalid = any(topology.get(key) for key in (
        "invalid_arrays", "zero_area_faces", "boundary_edges", "nonmanifold_edges"))
    if not invalid:
        return None
    if vertices.nbytes + faces.nbytes > MESH_DIAGNOSTIC_SNAPSHOT_LIMIT_BYTES:
        return "omitted: snapshot size limit"
    path = MESH_DIAGNOSTIC_DIRECTORY / f"mesh-{fingerprint}.npz"
    if not path.exists():
        _write_snapshot(path, vertices, faces)
    return str(path)


def _write_snapshot(path, vertices, faces):
    temporary = path.with_name(f"{path.stem}-{uuid4().hex}.tmp")
    with temporary.open("wb") as output:
        np.savez_compressed(output, vertices=vertices, faces=faces)
    temporary.replace(path)


def _fingerprint(vertices, faces):
    digest = hashlib.sha256()
    for array in (vertices, faces):
        digest.update(str((array.shape, array.dtype.str)).encode("ascii"))
        digest.update(np.ascontiguousarray(array).view(np.uint8))
    return digest.hexdigest()


def _array_info(array):
    return {"shape": list(array.shape), "dtype": str(array.dtype)}
