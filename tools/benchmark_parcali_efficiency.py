"""Reproducible real-chunk render, seam, and streamed-export measurements."""

import argparse
import hashlib
import json
from pathlib import Path
import sys
from time import perf_counter

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def values_for(length):
    """Use the geometry and resolution of the bounded-generation benchmark."""
    return dict(length=length, width=length, height=length, mesh=.1,
                boundary="Cuboid", radius=0., cell=2., density=30.,
                tpms="Gyroid", lattice_family="tpms")


def render_chunks(model, plan):
    """Time actual VTK renders separately from reduction and accumulation."""
    from types import SimpleNamespace
    from PySide6.QtWidgets import QApplication, QGridLayout, QWidget
    import vedo
    from services.mesh_chunk_progress import MeshChunkProgress
    from ui_components.chunked_generation_controller import ChunkedGenerationController

    app = QApplication.instance() or QApplication([])
    window = QWidget()
    window.preview_container = QWidget(window)
    window.preview_layout = QGridLayout(window.preview_container)
    window._schedule_left_panel_state_save = lambda: None
    window._clear_render_scene = lambda: None
    plotter = vedo.Plotter(offscreen=True, size=(800, 600), bg="white")
    window.plotter = plotter
    controller = ChunkedGenerationController(window)
    controller.button.setChecked(True)
    controller.start(SimpleNamespace(generation_id=1))
    controller.timer.stop()
    controller.render_timer.stop()
    render = plotter.render
    render_times = []

    def measured_render():
        started = perf_counter()
        render()
        render_times.append(perf_counter() - started)

    plotter.render = measured_render
    bounds = (0., plan.lengths[0], 0., plan.lengths[1], 0., plan.lengths[2])
    # Fixed batches make before/after use identical flush points, independent
    # of generation timing. The production timer remains 200 ms.
    started = perf_counter()
    for index, chunk in enumerate(model.mesh_chunks, 1):
        controller.receive_chunk(1, MeshChunkProgress(index, len(plan.partitions), chunk, bounds))
        if index % 48 == 0:
            controller.flush()
    controller.flush()
    elapsed = perf_counter() - started
    result = dict(seconds=elapsed, actors=len(controller.actors), faces=controller.faces,
                  flush_render_seconds=render_times.copy(),
                  mean_render_ms=float(np.mean(render_times) * 1000),
                  final_render_ms=render_times[-1] * 1000)
    controller.finish()
    plotter.close()
    window.close()
    app.processEvents()
    return result


def seam_counts(model, plan):
    """Count exact float32 seam copies, including edge/corner neighbours."""
    # Cropping assigns triangles by centroid; shared vertices can lie off the
    # nominal cut plane. Compare ALL coordinates of all 26 touching neighbours.
    from itertools import product
    active = {}
    shared = set()
    total_vertices = copies = pairs = 0
    stored_copy_bytes = 0
    source_dtypes = set()
    offsets = tuple(offset for offset in product((-1, 0, 1), repeat=3)
                    if offset != (0, 0, 0))
    if len(model.mesh_chunks) != len(plan.partitions):
        raise ValueError("Seam benchmark requires a nonempty mesh in every partition")
    for partition, chunk in zip(plan.partitions, model.mesh_chunks):
        points = np.array(chunk.vertices, dtype=np.float32)
        points[points == 0] = 0  # Exact numerical equality includes signed zero.
        source_dtypes.add(str(chunk.vertices.dtype))
        total_vertices += len(points)
        keys = np.unique(np.ascontiguousarray(points).view("V12").ravel())
        position = partition.position
        active = {pos: rows for pos, rows in active.items() if pos[2] >= position[2] - 1}
        matched = set()
        for offset in offsets:
            neighbour = tuple(a + b for a, b in zip(position, offset))
            if neighbour in active:
                common = np.intersect1d(keys, active[neighbour], assume_unique=True)
                pairs += len(common)
                matched.update(row.tobytes() for row in common)
        copies += len(matched)
        stored_copy_bytes += len(matched) * chunk.vertices.dtype.itemsize * 3
        shared.update(matched)
        active[position] = keys
    return dict(total_vertices=total_vertices, unique_shared_coordinates=len(shared),
                redundant_vertex_copies=copies, redundant_coordinate_bytes=copies * 12,
                redundant_stored_coordinate_bytes=stored_copy_bytes,
                source_vertex_dtypes=sorted(source_dtypes), neighbouring_pair_matches=pairs)


def actor_scaling(model):
    """Compare 957 actors versus one using identical bounded real-chunk faces."""
    import vedo
    from services.bounded_mesh_display import DISPLAY_FACE_BUDGET
    from services.mesh_chunk import MeshChunk
    from ui_components.progressive_mesh_buffer import ProgressiveMeshBuffer

    parts = []
    assigned = 0
    for index, chunk in enumerate(model.mesh_chunks, 1):
        target = index * DISPLAY_FACE_BUDGET // len(model.mesh_chunks)
        face_indices = np.linspace(0, len(chunk.faces) - 1, target - assigned, dtype=int)
        faces = chunk.faces[face_indices]
        used, remapped = np.unique(faces, return_inverse=True)
        parts.append(MeshChunk(chunk.vertices[used].astype(np.float32), remapped.reshape(-1, 3)))
        assigned = target
    results = {}
    for single in (False, True):
        plotter = vedo.Plotter(offscreen=True, size=(800, 600), bg="white")
        buffer = ProgressiveMeshBuffer(DISPLAY_FACE_BUDGET) if single else None
        actor = None
        renders, flushes = [], []
        for index, part in enumerate(parts, 1):
            if single:
                buffer.append(part)
            else:
                plotter.add(vedo.Mesh([part.vertices, part.faces]))
            if index % 48 and index != len(parts):
                continue
            started = perf_counter()
            if single:
                buffer.publish()
                if actor is None:
                    actor = vedo.Mesh(buffer.data)
                    plotter.add(actor)
            plotter.renderer.ResetCamera(0., 32., 0., 32., 0., 32.)
            render_started = perf_counter()
            plotter.render()
            renders.append(perf_counter() - render_started)
            flushes.append(perf_counter() - started)
        final = []
        for _ in range(5):
            started = perf_counter()
            plotter.render()
            final.append(perf_counter() - started)
        results["single_actor" if single else "per_block_actors"] = dict(
            actors=1 if single else len(parts), faces=assigned,
            flush_render_seconds=renders, flush_total_seconds=flushes,
            mean_render_ms=float(np.mean(renders) * 1000),
            final_render_median_ms=float(np.median(final) * 1000))
        plotter.close()
    return results


def main():
    """Run one operation in a fresh process for meaningful process peak RSS."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("display", "actors", "seams", "export"))
    parser.add_argument("--length", type=float, default=32.)
    parser.add_argument("--baseline", action="store_true", help="Load measured implementations from db03f14")
    args = parser.parse_args()
    import importlib
    import subprocess
    modules = ["services.disk_mesh_chunks", "services.streamed_field_cache",
               "services.binary_stl_stream_writer"]
    if args.operation == "display":
        modules.extend(("services.bounded_mesh_display", "ui_components.chunked_generation_controller"))
    # Both variants import the same modules, excluding irrelevant GUI imports
    # from export RSS. Keep the 393ecd1 cache constants in both variants.
    for name in modules:
        module = importlib.import_module(name)
        if args.baseline:
            source = subprocess.check_output(
                ["git", "show", f"db03f14:{name.replace('.', '/')}.py"], text=True)
            exec(compile(source, module.__file__, "exec"), module.__dict__)
    from services.performance_runtime import configure_runtime
    from tools.benchmark_bounded_parallel import peak_rss_bytes
    configure_runtime("Max")
    values = values_for(args.length)
    started = perf_counter()
    if args.operation == "export":
        from services.work_directory import temporary_work_directory
        from services.streamed_stl_export import export_streamed_stl
        with temporary_work_directory(prefix="gitterburg-export-benchmark-") as directory:
            path = Path(directory) / "mesh.stl"
            result = export_streamed_stl("Normal", values, path, lambda _: None)
            if not result.is_success:
                raise RuntimeError(result)
            elapsed = perf_counter() - started
            peak = peak_rss_bytes() / 1024**2
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            details = dict(seconds=elapsed, peak_rss_mib=peak, stl_sha256=digest,
                           stl_bytes=path.stat().st_size)
    else:
        from services.model_generation_context import build_model_generation_context
        from services.model_generation_settings import resolve_generation_resolution
        from services.model_service_shape_fields import _boundary_layer_padding
        from services.model_slab_pipeline import generate_model_streamed, _build_plan
        context = build_model_generation_context(values, _boundary_layer_padding)
        resolution = resolve_generation_resolution(values, None, None, False)
        plan = _build_plan(values, context, resolution, 250_000)
        model = generate_model_streamed("Normal", values, context, resolution,
                                       None, False, slab_target_voxels=250_000)
        try:
            if args.operation == "display":
                details = render_chunks(model, plan)
            elif args.operation == "actors":
                details = actor_scaling(model)
            else:
                details = seam_counts(model, plan)
            details["blocks"] = len(model.mesh_chunks)
        finally:
            model.mesh_chunks.close()
    print(json.dumps(dict(operation=args.operation, length=args.length, **details)), flush=True)


if __name__ == "__main__":
    main()
