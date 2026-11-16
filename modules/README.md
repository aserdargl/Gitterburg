# Desktop feature modules

The shared Gitterburg workbench composes these features:

| Package | Main tab | Owned implementation |
| --- | --- | --- |
| `truss` | Truss Lattice (`lattice`) | Catalog, page entry, strut editor action, variant/metric/node values |
| `tpms` | TPMS (`tpms`) | Catalog, page entry, Custom Field page, morphology/field values and route |
| `porous` | Porous (`porous`) | Catalog, pages, values, page routes and advanced generation adapter |
| `cad` | CAD (`regions`) | Catalog, Studio pages, contacts, controls and generation coordination |
| `topology` | Topology (`topology`) | Catalog, inspector, workspace controller and route |
| `texture` | Texture (`texture`) | Catalog, Texture/Pattern pages and routes |
| `printing` | 3D Printing (`printing`) | Catalog, FDM inspector and route |

`structures/pages.py` contains the single cooperative form implementation shared
by Truss and TPMS. Their page entry points select the existing sequential builder
for Hybrid, Assembly, Regions and TPMS Core Layers, or the existing specialized
page registry followed by the shared form. Custom caller-provided registries keep
priority. GUI objects are still created in GUI-owned slices.

Each feature exports lightweight `MAIN_TAB` and ordered `MODES` metadata. The
central `mode_catalog.py` preserves the original public collections, labels,
ordering and IDs; it composes non-generative/placeholder policies from the feature
catalogs. Routes contribute through the existing registry factories. Imports are
explicit so package discovery continues through PyInstaller's normal analysis.

Compatibility modules under `ui_components` alias their relocated implementations
(including module globals) so old imports and monkeypatch targets still work.
`CustomPageMixin` inherits the moved TPMS Custom Field implementation. Main window
value methods stay available through their family mixins.

The shared host continues to own navigation, viewport, project/left-panel state,
window geometry and splitter persistence, background lifecycle, mesh and export
infrastructure. Numerical engines and reusable services stay at their existing
`core`/`services` paths for CAD, Fusion, Multiple and browser consumers. Main-window
Region Studio lazy imports and `application_bootstrap.py` are unchanged.

Multiple, Fusion and Advanced retain their existing implementation locations.
