"""Cold-process generation/display comparison with reproducible surface checks."""

import argparse
import hashlib
import json
from pathlib import Path
import sys
from time import perf_counter

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.benchmark_bounded_parallel import peak_rss_bytes
from services.bounded_mesh_display import DISPLAY_FACE_BUDGET, _reduced_chunk, iter_display_mesh_parts
from services.mesh_chunk import MeshChunk
from services.model_generation_context import build_model_generation_context
from services.model_generation_settings import resolve_generation_resolution
from services.model_service_shape_fields import _boundary_layer_padding
from services.model_slab_pipeline import generate_model_streamed
from services.model_mesh_parts import iter_model_mesh_parts
from services.performance_runtime import configure_runtime
from services.periodic_display_geometry import PeriodicDisplay
from services.periodic_surface_error import chunk_polydata
from services.streamed_generation_settings import set_streamed_generation_enabled
from ui_components.periodic_display_renderer import create_periodic_actors
from ui_components.render_camera_scene_mixin import RenderCameraSceneMixin
from ui_components.render_mesh_factory import create_render_mesh

EXPECTED_SHA256 = {
    16: "2e12e9b583c174e77b41301bee29a0cf350cc682caf6e18ac83a6244cd503812",
    32: "2c262731fc17c5d3d29c8273ea0ab73909e434de0edfb8f733a048fdd1365b5b",
}


def normal_actors(parts):
    from constants import MODEL_COLOR

    actors = []
    style = RenderCameraSceneMixin()
    for chunk in parts:
        mesh = create_render_mesh(chunk_polydata(chunk), MODEL_COLOR)
        style._style_main_mesh_actor(mesh.actor)
        actors.append(mesh.actor)
    return actors


def render_scene(renderer, window, actors, length):
    renderer.RemoveAllViewProps()
    for actor in actors:
        renderer.AddActor(actor)
    renderer.ResetCamera(0., length, 0., length, 0., length)
    camera = renderer.GetActiveCamera()
    camera.SetPosition(length * 2.7, -length * 2.1, length * 1.9)
    camera.SetFocalPoint(length / 2, length / 2, length / 2)
    camera.SetViewUp(0., 0., 1.)
    camera.ParallelProjectionOn()
    camera.SetParallelScale(length * .86)
    renderer.ResetCameraClippingRange()
    window.Render()
    window.WaitForCompletion()


def save_frame(window, path):
    import vtk

    capture = vtk.vtkWindowToImageFilter()
    capture.SetInput(window)
    capture.ReadFrontBufferOff()
    capture.Update()
    writer = vtk.vtkPNGWriter()
    writer.SetFileName(str(path))
    writer.SetInputConnection(capture.GetOutputPort())
    writer.Write()


def main():
    import vtk
    from constants import MODEL_COLOR

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--length", type=float, choices=(16., 32.), required=True)
    parser.add_argument("--instanced", action="store_true")
    parser.add_argument("--full-reference", action="store_true", help="Also capture the un-reduced export surface after timing")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    tag = f"{int(args.length)}-{'instanced' if args.instanced else 'normal'}"
    configure_runtime("Max")
    set_streamed_generation_enabled(args.instanced)
    renderer = vtk.vtkRenderer()
    renderer.SetBackground(.94, .94, .94)
    window = vtk.vtkRenderWindow()
    window.SetOffScreenRendering(1)
    window.SetSize(768, 768)
    window.SetMultiSamples(0)
    window.AddRenderer(renderer)
    values = dict(length=args.length, width=args.length, height=args.length,
                  mesh=.1, boundary="Cuboid", radius=0., cell=2., density=30.,
                  tpms="Gyroid", lattice_family="tpms")
    context = build_model_generation_context(values, _boundary_layer_padding)
    resolution = resolve_generation_resolution(values, None, None, False)
    first_preview = None
    uploaded = None
    actors = []
    progressive = None
    started = perf_counter()

    def progress(event):
        nonlocal first_preview, uploaded, actors, progressive
        if isinstance(event, PeriodicDisplay):
            actors = create_periodic_actors(event, MODEL_COLOR, RenderCameraSceneMixin()._style_main_mesh_actor)
            render_scene(renderer, window, actors, args.length)
            first_preview = perf_counter() - started
            uploaded = event.uploaded_triangles
            print(f"{tag}: first full preview {first_preview:.3f}s", flush=True)
        elif not args.instanced:
            from ui_components.progressive_mesh_buffer import ProgressiveMeshBuffer

            if progressive is None:
                progressive = ProgressiveMeshBuffer(DISPLAY_FACE_BUDGET)
            remaining = DISPLAY_FACE_BUDGET - progressive.face_count
            left = max(1, event.generation_total - event.generation_index + 1)
            allowance = min(remaining, max(1, remaining // left))
            if allowance > 0:
                progressive.append(_reduced_chunk(event.chunk, allowance))
            if event.generation_index == event.generation_total:
                progressive.publish()
                part = MeshChunk(progressive.vertices[:progressive.vertex_count],
                                 progressive.connectivity[:progressive.face_count])
                actors = normal_actors((part,))
                render_scene(renderer, window, actors, args.length)
                first_preview = perf_counter() - started

    model = generate_model_streamed("Normal", values, context, resolution, None, False,
                                    slab_target_voxels=250_000, mesh_chunk_reporter=progress)
    generation_seconds = perf_counter() - started
    if model.periodic_display is None:
        parts = tuple(iter_display_mesh_parts(model))
        actors = normal_actors(parts)
        uploaded = sum(len(part.faces) for part in parts)
        render_scene(renderer, window, actors, args.length)
        if first_preview is None:
            first_preview = perf_counter() - started
    save_frame(window, args.output / f"{tag}.png")
    frame_started = perf_counter()
    frames = 20
    for _ in range(frames):
        renderer.GetActiveCamera().Azimuth(.2)
        window.Render()
        window.WaitForCompletion()
    frame_seconds = (perf_counter() - frame_started) / frames
    peak = peak_rss_bytes() / 1024**2
    digest = hashlib.sha256()
    for chunk in model.mesh_chunks:
        digest.update(chunk.vertices.tobytes())
        digest.update(chunk.faces.tobytes())
    result = dict(length=args.length, instanced=bool(model.periodic_display),
                  first_full_preview_seconds=first_preview, generation_and_check_seconds=generation_seconds,
                  uploaded_triangles=uploaded, peak_rss_mib=peak, frame_ms=frame_seconds * 1000,
                  sha256=digest.hexdigest(), full_triangles=model.mesh_chunks.face_count,
                  error=model.profile.get("periodic_display_error"))
    result["hash_matches_required"] = result["sha256"] == EXPECTED_SHA256[int(args.length)]
    if model.periodic_display is not None:
        result["cell_count"] = int(np.prod(model.periodic_display.counts))
        result["glyph_records"] = sum(len(p) for p in model.periodic_display.positions)
        result["source_variants"] = len(model.periodic_display.sources)
        result["cell_spacing_mm"] = model.periodic_display.spacing
        result["grid_spacing_mm"] = model.periodic_display.reference_spacing
    (args.output / f"{tag}.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result), flush=True)
    if args.full_reference:
        renderer.RemoveAllViewProps()
        actors.clear()
        full = normal_actors(iter_model_mesh_parts(model))
        render_scene(renderer, window, full, args.length)
        save_frame(window, args.output / f"{int(args.length)}-normal-full.png")
    model.mesh_chunks.close()
    window.Finalize()
    if not result["hash_matches_required"]:
        raise SystemExit("Generated chunks did not match the required benchmark hash")


if __name__ == "__main__":
    main()
