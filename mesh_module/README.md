# RustMech Mesh

Standalone Python and native meshing module extracted from RustMech at
`6376e21a32dced81dc5a90597d2dc0f691fb9e9a`. The module can be installed from this
directory and used from another project without either desktop application.

## Meshing capabilities

| Path | Element types and methods |
| --- | --- |
| Generated solid | Rust voxel sampling and face-connected component selection for HEX8 and HEX20. TET4 and TET10 use tiled periodic cells when eligible, or closed-surface Netgen. |
| Imported solid | STL, OBJ, PLY and VTP. Netgen TET4 or TET10 with global and local sizes, contact-plane and thin-wall refinement. |
| Standard specimen | Compression, tension and flexure profiles with the original specimen architectures, HEX8/HEX20 grids and Netgen TET4/TET10. |
| Surface and preview | Flying Edges and marching cubes, automatic or explicit chunking, procedural structure library, mesh quality and surface audits. A cancellable worker reuses preview data. |
| Experimental trimmed voxel | Explicit `build_trimmed_tet4(field, subdivisions)` entry point for a signed field. |
| Fluid | Cartesian HEX8 channels or fitted OpenFOAM `blockMesh` / `snappyHexMesh` with surface refinement, wall layers and mesh verification. |

## Install from source on Windows

From this directory, with the intended Python environment activated and Rust
with an MSVC linker available:

```powershell
.\Build-MeshKernel.ps1 -Check
python -m pip install -e ".[netgen]"
```

The Rust DLL is required for the native mesh kernels. For the optimized Netgen
path used by RustMech, run `.\Build-NetgenKernel.ps1 -Check -Install` with Visual
Studio C++ Build Tools, CMake, Ninja and Git. If the optimized pair is absent,
the package uses `netgen-mesher`. The optional
`.\Build-NetgenBridge.ps1 -Python <python.exe>` enables the array bridge with a
matching Python and Netgen build. The Netgen loader verifies binary revisions
and checksums before use.

An installed wheel contains Python code. Set `RUSTMECH_MESH_NATIVE_DIR` to the
absolute path of the separately built `native/bin` when using a wheel. Editable
installs find this source directory's `native/bin` automatically. OpenFOAM is
required for the fitted CFD path, using the configured WSL distribution on
Windows or OpenFOAM tools on PATH on Linux.

## Gitterburg desktop integration

The top-level **Mesh** tab generates volume meshes from the active Gitterburg
model, a surface file, or the RustMech specimen library. Build the native
kernel using the command above when working from a fresh source checkout.
The existing Gitterburg executable build bundles the runtime binaries.

The tab uses Netgen for tetrahedra on external surfaces and the Rust voxel
assembler for hexahedra on external surfaces. The periodic tetrahedral
strategy is available for eligible specimens from RustMech's structure
library. Global and local sizes are in millimetres. Use **Export Mesh** for
VTU, Abaqus INP, or Ansys CDB.

## Generate and inspect a mesh

```python
from rustmech_mesh import MeshSettings, generate_volume_mesh, make_surface, mesh_quality

settings = MeshSettings(size=6.0, cell_size=3.0, mesh_type="TET10",
                        mesh_resolution=0.4, local_mesh_size=0.2,
                        tetra_strategy="auto")
surface = make_surface(settings, on_progress=print)
mesh = generate_volume_mesh(settings, surface, on_progress=print)
_, report = mesh_quality(mesh.grid)
mesh.grid.save("specimen.vtu")
```

Settings and solid coordinates use millimetres. Use `tetra_strategy="netgen"`
to select Netgen directly, or `"periodic"` to require periodic tiling and
receive a diagnostic when the geometry is ineligible. Pass
`imported_geometry_path` and the specimen height in `size` for a
compression-aligned imported solid; its end planes must be at Z=0 and Z=`size`.
Use `imported_geometry_role="general"` for a general imported solid; the
returned contact-node arrays describe only the Z planes RustMech checks.
`make_surface(settings, chunked=True)` explicitly requests chunked generation
for procedural reference surfaces.

For integration, `mesh.grid.points` and `mesh.grid.cell_connectivity` expose the
coordinates and zero-based VTK connectivity. `mesh.grid.celltypes` identifies
the element type. The result also carries one-based node and element IDs,
top and bottom node IDs, and any discarded voxel components. Use
`build_hex_grid(mask, spacing)` to assemble HEX elements directly from a
boolean mask, with `quadratic=True` for HEX20. Use `write_apdl_mesh(mesh, path)`
for RustMech's native ANSYS mesh export.

`build_preview` can return either the surface alone or the surface and FE
mesh. Use `PreviewWorker` to run it in a child process and call `close()`
when finished. Pass a threading event for cancellation. When starting a
worker from a Windows script, use an `if __name__ == "__main__"` entry point.

`build_flow_grid` returns the Cartesian fluid grid in metres and its mesh
metadata. `write_poly_mesh` exports its OpenFOAM mesh files.
`fit_fluid_case` writes and verifies a fitted mesh in a dedicated case
directory and saves `fluid_mesh.vtu`.

The RustMech source is licensed under GPL-3.0-or-later. Netgen and zlib license
files are included alongside their native build sources.
