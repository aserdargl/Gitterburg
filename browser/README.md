# Gitterburg Web Migration

The browser workspace is an additive client. It does not replace or modify the
PySide6 startup path.

## Boundary

```text
browser/client/ React presentation
  -> EngineGateway port
  -> /api/v1 HTTP adapter
  -> browser.api application services
  -> ModelGeneratorProtocol
  -> existing Python model engine
```

The browser lists the complete desktop tab and sub-tab catalog from
`mode_catalog.py`. Real shared-engine paths include normal TPMS and truss,
porous, two-structure Fusion, and immediate procedural Texture previews, plus
browser project files, PNG capture, and STL export. Modes without a safe
browser application port remain visible as `Desktop only`; another generator
is never substituted silently.

## Development

```powershell
.\.venv\Scripts\python.exe -m browser.api
cd browser\client
npm.cmd run dev
```

Open `http://127.0.0.1:5173`. For a production-like local run, build the client
with `npm.cmd run build`, start the Python module, and open
`http://127.0.0.1:8765`.

## Performance

Run the real default-preview regression benchmark from the repository root:

```powershell
.\.venv\Scripts\python.exe -m browser.tools.benchmark_browser_preview
```

API responses expose generation and serialization durations through the
`Server-Timing` header. Requests exceeding the central slow-request budget are
appended to `artifacts/browser_performance.log`; fast requests are not logged.

Browser Preview uses a bounded, coarser mesh and never substitutes for final
manufacturing resolution. `STL High Resolution` regenerates supported Normal
TPMS/lattice models at the requested millimeter spacing, evaluates one small
Z slab at a time, writes binary triangles directly to a temporary file, and
uses a native single-use download so the full mesh never enters Three.js or a
JavaScript `Blob`. Fusion, porous, Gradient, Anisotropic, and other unsupported
streaming modes fail explicitly instead of falling back to a RAM-heavy export.
