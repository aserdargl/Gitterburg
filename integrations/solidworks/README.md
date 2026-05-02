# SolidWorks Integration MVP

This folder is the starting point for a SolidWorks add-in that exports a selected
region body, asks Lattice Designer to generate lattice geometry, then
imports the generated STL back into the active SolidWorks document.

## First target

1. In SolidWorks, create or select a separate body that represents the lattice region.
2. Export that selected body as a temporary STL.
3. Run `ald_solidworks_bridge.py` against the exported STL.
4. Import the generated lattice STL back into SolidWorks.

## Manual smoke test

From the repository root:

```powershell
.\.venv\Scripts\python.exe .\ald_solidworks_bridge.py --input C:\temp\region.stl --output C:\temp\ald_lattice.stl --family tpms --structure Gyroid --cell 5 --density 30 --mesh 80 --json
```

## Visual Studio setup

The add-in project targets .NET Framework because SolidWorks add-ins are COM
add-ins. Install these on the SolidWorks machine:

- Visual Studio with ".NET desktop development"
- .NET Framework 4.8 targeting pack
- SolidWorks API SDK / SolidWorks type libraries

Open `AdvancedLatticeSolidWorksAddin` in Visual Studio, add COM references to:

- `SldWorks`
- `SwConst`

Then build and register the add-in.

## Current scope

This is intentionally a scaffold. The Python bridge is functional; the C# add-in
shows the SolidWorks-side shape but still needs local SolidWorks API references
before it can be compiled.
