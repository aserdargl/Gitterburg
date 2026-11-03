"""Measure identical disk-backed generation in a fresh process per worker count."""

import argparse
import ctypes
import hashlib
from contextlib import nullcontext
import json
import sys
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services.model_generation_context import build_model_generation_context
from services.model_generation_settings import resolve_generation_resolution
from services.model_service_shape_fields import _boundary_layer_padding
from services.model_slab_pipeline import generate_model_streamed
from services.performance_runtime import configure_runtime


def peak_rss_bytes():
    """Read Windows' process peak working set, including native allocations."""
    class Counters(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_ulong), ("faults", ctypes.c_ulong)] + [
            (name, ctypes.c_size_t) for name in
            ("peak", "working", "peak_paged", "paged", "peak_nonpaged",
             "nonpaged", "pagefile", "peak_pagefile")]
    counters = Counters()
    counters.cb = ctypes.sizeof(counters)
    kernel = ctypes.WinDLL("kernel32")
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    query = ctypes.WinDLL("psapi").GetProcessMemoryInfo
    query.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
    if not query(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
        raise ctypes.WinError()
    return counters.peak


def main():
    """Print time, peak RSS, and exact geometry counters for one cold run."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, choices=(0, 1, 2, 4, 6, 8), default=0,
                        help="0 uses the automatic CPU/RAM policy")
    parser.add_argument("--length", type=float, default=16.)
    parser.add_argument("--target", type=int, default=250_000)
    parser.add_argument("--baseline", action="store_true", help="Measure original NPZ storage from db03f14")
    args = parser.parse_args()
    if args.baseline:
        import subprocess
        import services.disk_mesh_chunks as storage
        import services.bounded_mesh_accumulator as accumulator
        source = subprocess.check_output(["git", "show", "db03f14:services/disk_mesh_chunks.py"], text=True)
        exec(compile(source, storage.__file__, "exec"), storage.__dict__)
        accumulator.DiskMeshChunks = storage.DiskMeshChunks
    configure_runtime("Max")
    values = dict(length=args.length, width=args.length, height=args.length,
                  mesh=.1, boundary="Cuboid", radius=0., cell=2., density=30.,
                  tpms="Gyroid", lattice_family="tpms")
    context = build_model_generation_context(values, _boundary_layer_padding)
    resolution = resolve_generation_resolution(values, None, None, False)
    started = perf_counter()
    override = nullcontext() if args.workers == 0 else patch(
        "services.bounded_mesh_accumulator.bounded_parallel_workers", return_value=args.workers)
    with override:
        model = generate_model_streamed("Normal", values, context, resolution,
                                       None, False, slab_target_voxels=args.target)
    elapsed = perf_counter() - started
    peak_rss = peak_rss_bytes()
    digest = hashlib.sha256()
    for chunk in model.mesh_chunks:
        digest.update(chunk.vertices.tobytes())
        digest.update(chunk.faces.tobytes())
    print(json.dumps(dict(workers=args.workers, seconds=elapsed,
                         peak_rss_mib=peak_rss / 1024**2, sha256=digest.hexdigest(),
                         blocks=len(model.mesh_chunks), faces=model.mesh_chunks.face_count,
                         area=model.stats.surface_area, profile=model.profile)))
    model.mesh_chunks.close()


if __name__ == "__main__":
    main()
