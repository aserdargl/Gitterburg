"""Cold-process exact chunked benchmarks, runnable against any checkout.

Use --root to compare a TEMP baseline with the same interpreter and harness.
I/O counters are OS process bytes (including cached I/O), not device traffic.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.project_test_storage import verification_temporary_directory


CASES = ("tpms", "strut", "morph", "multiple", "export")


def mesh_digest(model):
    from services.model_mesh_parts import iter_model_mesh_parts

    digest = hashlib.sha256()
    for chunk in iter_model_mesh_parts(model):
        digest.update(chunk.vertices.tobytes())
        digest.update(chunk.faces.tobytes())
    return digest.hexdigest()


def run_case(args):
    sys.path.insert(0, str(args.root.resolve()))
    import psutil
    from services.performance_runtime import configure_runtime
    from services.streamed_generation_settings import set_streamed_generation_enabled
    from services.model_service import generate_model

    configure_runtime("Max")
    set_streamed_generation_enabled(True)
    values = dict(length=args.length, width=args.length, height=args.length,
                  mesh=args.mesh, boundary="Cuboid", radius=0., cell=2.,
                  density=30., tpms="Gyroid", lattice_family="tpms")
    process = psutil.Process()
    model = None
    transferred = None
    started = time.perf_counter()
    cpu = process.cpu_times()
    io = process.io_counters()
    try:
        with patch("services.model_service._slab_target_voxels", return_value=args.target), \
                patch("services.performance_runtime.current_generation_target_voxels", return_value=args.target):
            if args.case == "morph":
                from services.tpms_morph_field import MorphParameters
                from services.tpms_morph_mesh import generate_morph
                model = generate_morph(MorphParameters(
                    dimensions=(args.length,) * 3, cell=2., start=args.length / 3,
                    end=2 * args.length / 3, spacing=args.mesh),
                    block_target_points=args.target)
            elif args.case == "multiple":
                from services.multiple_design_constants import MULTIPLE_SAMPLE_VALUES_KEY
                samples = [dict(values, family="tpms", structure=name)
                           # Preserve the legacy label in the measured input;
                           # changing it selects a different field backend.
                           for name in ("Gyroid", "Schwarz Diamond")]
                model = generate_model("Multiple", {MULTIPLE_SAMPLE_VALUES_KEY: samples})
            else:
                if args.case == "strut":
                    values.update(lattice_family="lattice", tpms="BCC")
                model = generate_model("Normal", values)
        if args.case == "export":
            # Report export independently; generation is covered by tpms.
            started = time.perf_counter()
            cpu, io = process.cpu_times(), process.io_counters()
            from services.export_stl import export_model_stl
            with verification_temporary_directory(prefix="gitterburg-bench-export-") as folder:
                path = Path(folder) / "model.stl"
                export_model_stl(str(path), model)
                elapsed = time.perf_counter() - started
                end_cpu, end_io = process.cpu_times(), process.io_counters()
                with path.open("rb") as stream:
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
        elif args.case == "transfer":
            from services.generated_model_npz import save_generated_model_npz, load_generated_model_npz
            started = time.perf_counter()
            cpu, io = process.cpu_times(), process.io_counters()
            with verification_temporary_directory(prefix="gitterburg-bench-transfer-") as folder:
                path = Path(folder) / "model.npz"
                save_generated_model_npz(model, path)
                transferred = load_generated_model_npz(path)
                elapsed = time.perf_counter() - started
                end_cpu, end_io = process.cpu_times(), process.io_counters()
                digest = mesh_digest(transferred)
        else:
            elapsed = time.perf_counter() - started
            end_cpu, end_io = process.cpu_times(), process.io_counters()
            digest = mesh_digest(model)
        memory = process.memory_info()
        return dict(case=args.case, seconds=elapsed,
                    peak_rss_mib=getattr(memory, "peak_wset", memory.rss) / 1024**2,
                    busy_cores=(end_cpu.user + end_cpu.system - cpu.user - cpu.system) / elapsed,
                    read_bytes=end_io.read_bytes - io.read_bytes,
                    write_bytes=end_io.write_bytes - io.write_bytes,
                    sha256=digest, profile=model.profile)
    except Exception as error:
        return dict(case=args.case, error=f"{type(error).__name__}: {error}")
    finally:
        for owned in (model, transferred):
          if owned is not None:
            for name in ("mesh_chunks", "solid_field_store", "raw_field_store", "threshold_field_store"):
                resource = getattr(owned, name, None)
                if resource is not None and hasattr(resource, "close"):
                    resource.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--case", choices=CASES + ("transfer",))
    parser.add_argument("--length", type=float, default=12.)
    parser.add_argument("--mesh", type=float, default=.1)
    parser.add_argument("--target", type=int, default=250_000)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.case:
        if sys.platform == "win32" and not os.environ.get("GITTERBURG_WORK_DIR", "").strip():
            with verification_temporary_directory(prefix="gitterburg-bench-work-") as work:
                with patch.dict(os.environ, {"GITTERBURG_WORK_DIR": work}):
                    row = run_case(args)
        else:
            row = run_case(args)
        print(json.dumps(row, default=str))
        return
    rows = []
    import psutil
    hardware = dict(logical_cpus=psutil.cpu_count(), total_ram_bytes=psutil.virtual_memory().total,
                    available_ram_bytes=psutil.virtual_memory().available, python=sys.version)
    for case in CASES:
        command = [sys.executable, str(Path(__file__).resolve()), "--case", case,
                   "--root", str(args.root), "--length", str(args.length),
                   "--mesh", str(args.mesh), "--target", str(args.target)]
        result = subprocess.run(command, capture_output=True, text=True, cwd=args.root,
                                env=dict(os.environ, QT_QPA_PLATFORM="offscreen"))
        try:
            row = json.loads(result.stdout.strip().splitlines()[-1])
        except (IndexError, ValueError):
            row = dict(case=case, error=result.stderr[-4000:], returncode=result.returncode)
        rows.append(row)
        print(json.dumps(row), flush=True)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(dict(root=str(args.root), length=args.length,
                mesh=args.mesh, target=args.target, hardware=hardware, results=rows), indent=2), encoding="ascii")


if __name__ == "__main__":
    main()
