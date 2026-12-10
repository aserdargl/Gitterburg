# Gitterburg

Gitterburg is a PySide6 desktop application for generating lattice, triply periodic minimal surface (TPMS), and porous structures. It provides parameter controls, interactive 3D visualization, and geometry export for exploring cellular designs.

## Main features

- Truss lattices, TPMS families such as Gyroid, and porous structures including Voronoi cells and stochastic foams.
- Gradient, hybrid, anisotropic, and custom-field TPMS generation modes.
- Region Studio for region-based structure generation with imported CAD geometry.
- Interactive 3D previews, section views, and user-selected chunked generation.
- Surface mesh export to STL, 3MF, OBJ, PLY, and VTP.

## Requirements

Python **3.11 or newer**. Runtime dependencies are declared in [pyproject.toml](pyproject.toml), including PySide6, NumPy, SciPy, VTK, PyVista, vedo, trimesh, manifold3d, meshio, tetgen, cadquery-ocp, and PyOpenCL. The same file defines optional `build`, `dev`, `jit`, and `cuda` dependencies.

## Running from source

From the repository root, create a virtual environment and install the declared runtime dependencies. For Windows PowerShell:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -c "import pathlib, subprocess, sys, tomllib; project = tomllib.loads(pathlib.Path('pyproject.toml').read_text(encoding='utf-8'))['project']; subprocess.check_call([sys.executable, '-m', 'pip', 'install', *project['dependencies']])"
.\.venv\Scripts\python.exe application_entry.py
```

`application_entry.py` launches the desktop application through `application_bootstrap.py`.

## Building the Windows setup

Use the `.venv` environment above. Installer builds also require Rust/Cargo and Visual Studio C++ build tools with the x64 MSVC runtime; `build_setup.py` builds the native Rust calculation module. The build scripts install the packaging dependencies from the `build` extra.

Set `GITTERBURG_QT_SDK` to the root of an x64 MSVC Qt SDK matching the PySide6 Qt version to compile the C++ Widgets DLL during the installer or Setup Builder build. The DLL is staged in the temporary build workspace. The application specs can also collect a compatible `gitterburg_qt_widgets.dll` already installed in the build environment's `site-packages`.

To build the standalone Setup Builder interface:

```powershell
.\build_setup_builder.ps1
```

Open `dist_setup_builder\Gitterburg Setup Builder.exe`, or build the installer directly:

```powershell
.\.venv\Scripts\python.exe build_setup.py
```

The build leaves one installer EXE in the Drive folder configured as `publish_dir` in `update_publish_config.json`. Packaging uses a temporary workspace. GitHub publication is checked on launch. Clear the checkbox for a Drive-only build.

`publish_github_release.ps1` publishes a built installer to [aserdargl/Gitterburg-Releases](https://github.com/aserdargl/Gitterburg-Releases). It requires an authenticated GitHub CLI (`gh auth login`) and the release source branch configured in `update_publish_config.json` (currently `main`):

```powershell
.\publish_github_release.ps1
```

## RustMesh

The **RustMesh** button in the main toolbar opens the RustMesh desktop workspace.
To mesh a Gitterburg object, open **Objects**, select the object, and press **RustMesh**
in the list. The workspace opens with the named surface in its original millimetre
coordinates. For a closed surface, open **3D Volume Mesh** and press **Generate**.

Use a RustMesh build that supports Gitterburg transfers. Gitterburg detects a
sibling checkout's `RustMesh/target/desktop` build or searches `PATH`. To point
Gitterburg at another build, set `GITTERBURG_RUSTMESH_EXECUTABLE` to its full path.

## Running tests

Install pytest (declared in the `dev` extra), then run it from the repository root:

```powershell
.\.venv\Scripts\python.exe -m pip install "pytest>=8,<10"
.\.venv\Scripts\python.exe -m pytest
```

## License

Gitterburg is licensed under the GNU General Public License v3.0 or later. See [LICENSE](LICENSE) for the full text and [LICENSE.md](LICENSE.md) for the license notice.
