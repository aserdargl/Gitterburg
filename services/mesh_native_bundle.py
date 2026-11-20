"""Collect the standalone mesh kernels for the existing desktop executable build."""

from pathlib import Path
import subprocess
import sys


def mesh_bundle():
    from PyInstaller.utils.hooks import (
        collect_delvewheel_libs_directory, collect_dynamic_libs, collect_submodules, copy_metadata,
    )

    module = Path(__file__).resolve().parents[1] / "mesh_module"
    native = module / "native" / "bin"
    filename = {
        "win32": "rustmech_core.dll", "darwin": "librustmech_core.dylib",
    }.get(sys.platform, "librustmech_core.so")
    if not (native / filename).is_file():
        if sys.platform != "win32":
            raise FileNotFoundError(f"Build the RustMech mesh kernel before packaging: {native / filename}")
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-File", str(module / "Build-MeshKernel.ps1")],
            check=True,
        )

    target = "mesh_module/native/bin"
    datas = [(str(module / "LICENSE"), "mesh_module")]
    binaries = [(str(native / filename), target)]
    optimized = native / "netgen_kernel"
    dll_names = ("rustmech_netgen.dll", "rustmech_ngcore.dll")
    if (optimized / "build.json").is_file() and all((optimized / name).is_file() for name in dll_names):
        # Keep the original DLL bytes for the optimized kernel's checksum verification.
        datas += [(str(optimized / name), f"{target}/netgen_kernel") for name in ("build.json", *dll_names)]
        for license_path in (module / "native" / "netgen_kernel").glob("LICENSE.*"):
            datas.append((str(license_path), f"{target}/netgen_kernel"))

    datas += copy_metadata("netgen-mesher")
    binaries += collect_dynamic_libs("netgen")
    datas, binaries = collect_delvewheel_libs_directory("netgen", libdir_name="netgen_mesher.libs", datas=datas, binaries=binaries)
    return datas, binaries, collect_submodules("netgen")
