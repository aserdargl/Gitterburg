from __future__ import annotations

import unittest
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

from services.result import Result
from browser.api.application import WebApplication
from browser.api.capabilities_service import CapabilitiesService
from browser.api.constants import (
    BINARY_MESH_CONTENT_TYPE,
    DEFAULT_POINT_BUDGET,
    DEFAULT_PORT,
    FIXED_BROWSER_HOST,
)
from browser.api.export_artifact import ExportArtifact
from browser.api.export_service import ExportService
from browser.api.fusion_preview_service import FusionPreviewService
from browser.api.generation_progress_service import GenerationProgressService, progress_details
from browser.api.navigation_capabilities import navigation_capabilities
from browser.api.mesh_topology import analyze_mesh_topology
from browser.api.model_generation_service import BrowserModelGenerationService
from browser.api.preview_family import PreviewFamily
from browser.api.preview_family_catalog import PreviewFamilyCatalog
from browser.api.preview_service import PreviewService
from browser.api.router import WebApiRouter
from browser.api.server import GitterburgWebRequestHandler
from browser.api.three_mf_export_adapter import export_3mf_artifact
from services.model_service_constants import (
    STREAMED_GENERATION_REQUESTED_KEY,
)


ROOT = Path(__file__).resolve().parents[1]


class _GeneratorStub:
    def __init__(self, result=None):
        self.result = result or Result.fail("not generated")
        self.calls = []

    def generate(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        return self.result

    def current_stage(self):
        return "idle"


class WebApiArchitectureTest(unittest.TestCase):
    """Protect the additive web boundary and the desktop startup path."""

    def test_capabilities_route_is_versioned(self) -> None:
        """The client contract must remain independent from desktop widgets."""
        response = _router().get("/api/v1/capabilities")
        self.assertEqual(200, response.status)
        self.assertGreaterEqual(response.payload["apiRevision"], 4)
        self.assertEqual("python-rust-local", response.payload["engine"])

    def test_web_adapter_does_not_modify_desktop_entry_points(self) -> None:
        """Desktop startup must never import the optional browser adapter."""
        for path in (ROOT / "application_bootstrap.py", ROOT / "main_ui.py"):
            self.assertNotIn("browser.api", path.read_text(encoding="utf-8"))

    def test_unknown_route_cannot_fall_back_to_engine_logic(self) -> None:
        """Removed or mistyped API routes must not restore an implicit path."""
        response = _router().post("/api/preview", {})
        self.assertEqual(404, response.status)

    def test_preview_uses_the_shared_generator_port(self) -> None:
        """A web preview must use the injected engine instead of a second formula."""
        generator = _GeneratorStub(Result.ok(_model()))
        response = _router(generator).post("/api/v1/previews", _payload())
        self.assertEqual(200, response.status)
        self.assertEqual(BINARY_MESH_CONTENT_TYPE, response.content_type)
        self.assertTrue(response.payload.startswith(b"GTBMSH01"))
        self.assertNotIn(b'"vertices"', response.payload)
        self.assertEqual("Normal", generator.calls[0][0][0])
        self.assertIsNone(generator.calls[0][0][2])
        self.assertEqual(0.07, generator.calls[0][0][1]["mesh"])
        values = generator.calls[0][0][1]
        self.assertNotIn(STREAMED_GENERATION_REQUESTED_KEY, values)
        self.assertEqual(DEFAULT_POINT_BUDGET, generator.calls[0][0][3])
        self.assertTrue(generator.calls[0][0][5])

    def test_generate_uses_exact_full_resolution_path(self) -> None:
        """Generate must remove the preview budget and request streaming."""
        generator = _GeneratorStub(Result.ok(_model()))
        response = _router(generator).post("/api/v1/models", _payload())
        self.assertEqual(200, response.status)
        self.assertEqual(BINARY_MESH_CONTENT_TYPE, response.content_type)
        self.assertTrue(response.payload.startswith(b"GTBMSH01"))
        values = generator.calls[0][0][1]
        self.assertTrue(values[STREAMED_GENERATION_REQUESTED_KEY])
        self.assertIsNone(generator.calls[0][0][3])
        self.assertFalse(generator.calls[0][0][5])

    def test_full_model_cannot_restore_the_old_json_mesh_payload(self) -> None:
        """Full models must remain typed binary instead of huge JSON arrays."""
        generator = _GeneratorStub(Result.ok(_model()))
        response = _router(generator).post("/api/v1/models", _payload())
        self.assertIsInstance(response.payload, bytes)
        self.assertNotIn(b'"vertices"', response.payload)

    def test_old_resolution_field_cannot_restore_the_removed_mesh_path(self) -> None:
        """The API must require millimeter mesh size instead of legacy points."""
        payload = _payload()
        payload.pop("meshSize")
        payload["resolution"] = 28
        response = _router().post("/api/v1/previews", payload)
        self.assertEqual(400, response.status)

    def test_closed_sheet_preview_is_recognized_as_a_solid(self) -> None:
        """Finite-thickness Sheet geometry must use measured solid topology."""
        generator = _GeneratorStub(Result.ok(_model()))
        response = _router(generator).post("/api/v1/previews", _payload(morphology="Sheet"))
        self.assertEqual(200, response.status)
        self.assertEqual(BINARY_MESH_CONTENT_TYPE, response.content_type)
        self.assertTrue(response.payload.startswith(b"GTBMSH01"))

    def test_capabilities_expose_all_browser_preview_families(self) -> None:
        """The browser must receive TPMS, truss lattice, and porous choices."""
        preview = _router().get("/api/v1/capabilities").payload["preview"]
        self.assertEqual(["lattice", "tpms", "porous"], [item["family"] for item in preview["families"]])
        lattice = next(item for item in preview["families"] if item["family"] == "lattice")
        tpms = next(item for item in preview["families"] if item["family"] == "tpms")
        porous = next(item for item in preview["families"] if item["family"] == "porous")
        self.assertEqual("BCC", lattice["structures"][0])
        self.assertEqual("Gyroid", tpms["structures"][0])
        self.assertEqual("Voronoi Cell", porous["structures"][0])
        self.assertEqual(["Strut", "Sheet"], lattice["morphologies"])

    def test_navigation_exposes_structure_families_and_sub_tabs(self) -> None:
        """Browser navigation must reuse the complete desktop mode catalog."""
        tabs = _router().get("/api/v1/capabilities").payload["navigation"]["tabs"]
        structures = [tab for tab in tabs if tab["id"] in {"tpms", "lattice", "porous"}]
        self.assertEqual({"tpms", "lattice", "porous"}, {tab["id"] for tab in structures})
        self.assertIn("Custom Field", [item["id"] for item in _tab(structures, "tpms")["subTabs"]])
        self.assertIn("Spinodal / Cahn-Hilliard", [item["id"] for item in _tab(structures, "porous")["subTabs"]])

    def test_navigation_exposes_browser_fusion_and_texture_tabs(self) -> None:
        """Fusion and Texture must remain present in the browser catalog."""
        tabs = _router().get("/api/v1/capabilities").payload["navigation"]["tabs"]
        self.assertIn("Fusion", [item["id"] for item in _tab(tabs, "fusion")["subTabs"]])
        self.assertIn("Texture Studio", [item["id"] for item in _tab(tabs, "texture")["subTabs"]])

    def test_navigation_cannot_drop_any_desktop_main_tab(self) -> None:
        """The browser catalog must stay in exact parity with the desktop source."""
        from mode_catalog import MAIN_TABS

        tabs = _router().get("/api/v1/capabilities").payload["navigation"]["tabs"]
        self.assertEqual([tab_id for tab_id, _label in MAIN_TABS], [tab["id"] for tab in tabs])

    def test_texture_capabilities_reuse_the_shared_surface_catalog(self) -> None:
        """Browser Texture options must be served from the central catalog."""
        operations = _router().get("/api/v1/capabilities").payload["texture"]["operations"]
        self.assertEqual(["relief", "roughness"], [operation["key"] for operation in operations])
        self.assertIn("bricks", [item["type"] for item in operations[0]["options"]])

    def test_fusion_preview_uses_shared_merge_and_generator_paths(self) -> None:
        """Browser Fusion must generate through the injected production port."""
        generator = _GeneratorStub(Result.ok(_model()))
        response = _router(generator).post("/api/v1/fusion-previews", _fusion_payload())
        self.assertEqual(200, response.status)
        self.assertEqual("Fusion", generator.calls[0][0][0])
        values = generator.calls[0][0][1]
        self.assertEqual("BCC", values["structures"][1]["tpms"])
        self.assertEqual("Sheet", values["structures"][1]["lattice_variant"])
        self.assertNotIn(STREAMED_GENERATION_REQUESTED_KEY, values)
        self.assertEqual(DEFAULT_POINT_BUDGET, generator.calls[0][0][3])
        self.assertEqual("smoothstep", generator.calls[0][0][1]["merge_regions"][0]["method"])

    def test_fusion_generate_uses_full_resolution_path(self) -> None:
        """Fusion Generate must use the uncapped production-engine path."""
        generator = _GeneratorStub(Result.ok(_model()))
        response = _router(generator).post("/api/v1/fusion-models", _fusion_payload())
        self.assertEqual(200, response.status)
        self.assertIsNone(generator.calls[0][0][3])
        self.assertFalse(generator.calls[0][0][5])

    def test_truss_lattice_preview_uses_lattice_engine_family(self) -> None:
        """A browser lattice request must reach the shared lattice evaluator."""
        generator = _GeneratorStub(Result.ok(_model()))
        response = _router(generator).post("/api/v1/previews", _payload("lattice", "BCC", "Sheet"))
        self.assertEqual(200, response.status)
        self.assertEqual("Normal", generator.calls[0][0][0])
        self.assertEqual("lattice", generator.calls[0][0][1]["lattice_family"])
        self.assertEqual("Sheet", generator.calls[0][0][1]["lattice_variant"])

    def test_porous_preview_uses_structure_as_engine_mode(self) -> None:
        """A browser porous request must activate its real porous generator."""
        generator = _GeneratorStub(Result.ok(_model()))
        response = _router(generator).post("/api/v1/previews", _payload("porous", "Voronoi Cell", ""))
        self.assertEqual(200, response.status)
        self.assertEqual("Voronoi Cell", generator.calls[0][0][0])
        self.assertEqual(24, generator.calls[0][0][1]["seed_count"])

    def test_structure_cannot_fall_back_to_another_family(self) -> None:
        """A mismatched family and structure must not restore the TPMS path."""
        response = _router().post("/api/v1/previews", _payload("porous", "Gyroid", ""))
        self.assertEqual(400, response.status)

    def test_step_export_returns_a_binary_attachment(self) -> None:
        """A closed browser solid must use the injected STEP export port."""
        response = _router().post("/api/v1/exports", _export_payload())
        self.assertEqual(200, response.status)
        self.assertEqual(b"STEP", response.payload)
        self.assertEqual("gitterburg-solid.step", response.filename)

    def test_step_export_ignores_legacy_solid_metadata(self) -> None:
        """Client metadata must not override server-side topology validation."""
        payload = {
            **_export_payload(),
            "isSolid": True,
            "vertices": [0, 0, 0, 1, 0, 0, 0, 1, 0],
            "indices": [0, 1, 2],
        }
        response = _router().post("/api/v1/exports", payload)
        self.assertEqual(422, response.status)

    def test_3mf_export_accepts_a_sheet_mesh(self) -> None:
        """A Sheet may export as a 3MF triangle mesh."""
        payload = {**_export_payload(), "format": "3mf", "isSolid": False}
        response = _router().post("/api/v1/exports", payload)
        self.assertEqual(200, response.status)
        self.assertEqual("model/3mf", response.content_type)
        self.assertEqual("gitterburg-model.3mf", response.filename)

    def test_removed_emf_export_cannot_return(self) -> None:
        """The mistakenly added EMF path must remain unsupported."""
        payload = {**_export_payload(), "format": "emf"}
        response = _router().post("/api/v1/exports", payload)
        self.assertEqual(400, response.status)

    def test_static_delivery_prevents_stale_browser_bundles(self) -> None:
        """Every response must invalidate an older locally cached interface."""
        handler = GitterburgWebRequestHandler.__new__(GitterburgWebRequestHandler)
        handler.request_version = "HTTP/1.1"
        handler._headers_buffer = []
        handler.wfile = BytesIO()
        handler.end_headers()
        headers = handler.wfile.getvalue().decode("latin-1")
        self.assertIn("Cache-Control: no-store, no-cache, must-revalidate, max-age=0", headers)

    def test_hidden_server_does_not_require_console_logging(self) -> None:
        """A pythonw-hosted API response must not write to missing stderr."""
        handler = GitterburgWebRequestHandler.__new__(GitterburgWebRequestHandler)
        self.assertIsNone(handler.log_message("POST %s", "/api/v1/models"))

    def test_progress_route_reports_real_streamed_brick_ratio(self) -> None:
        """Browser progress must derive its percentage from measured brick counts."""
        percent, description = progress_details("stream mesh brick 3/10")
        self.assertEqual(55, percent)
        self.assertEqual("Extracting streamed mesh 3/10", description)

    def test_progress_route_exposes_the_current_engine_stage(self) -> None:
        """The progress endpoint must read the injected production generator."""
        response = _router().get("/api/v1/progress")
        self.assertEqual(200, response.status)
        self.assertEqual("idle", response.payload["stage"])

    def test_windows_launcher_preserves_the_fixed_local_address(self) -> None:
        """The login launcher must keep one server and the documented address."""
        launcher = (ROOT / "browser" / "tools" / "start_gitterburg_web.ps1").read_text(encoding="utf-8")
        self.assertEqual("localhost", FIXED_BROWSER_HOST)
        self.assertEqual(8765, DEFAULT_PORT)
        self.assertIn("$WebPort = 8765", launcher)
        self.assertIn("$BrowserRoot", launcher)
        self.assertIn("Get-NetTCPConnection", launcher)
        self.assertIn("$RequiredApiRevision = 8", launcher)
        self.assertIn('CommandLine.Contains("-m browser.api")', launcher)
        self.assertIn("Stop-Process -Id $ExistingListener.OwningProcess", launcher)
        self.assertIn('"-m", "browser.api"', launcher)
        self.assertNotIn('"-m", "web_api"', launcher)

    def test_double_click_launcher_builds_waits_and_opens_fixed_address(self) -> None:
        """The root launcher must open only after the current browser build is ready."""
        batch = (ROOT / "Open Gitterburg Browser.bat").read_text(encoding="utf-8")
        launcher = (ROOT / "browser" / "tools" / "open_gitterburg_browser.ps1").read_text(encoding="utf-8")
        self.assertIn("%~dp0browser\\tools\\open_gitterburg_browser.ps1", batch)
        self.assertIn("npm.cmd --prefix $ClientRoot run build", launcher)
        self.assertIn('& $ServerLauncher', launcher)
        self.assertIn("$CapabilitiesAddress", launcher)
        self.assertIn("Start-Process $BrowserAddress", launcher)
        self.assertNotIn("web_api", launcher)

    def test_legacy_browser_roots_cannot_return(self) -> None:
        """Browser sources must remain grouped under their workspace root."""
        self.assertFalse((ROOT / "web").exists())
        self.assertFalse((ROOT / "web_api").exists())
        self.assertFalse((ROOT / "WEB_MIGRATION.md").exists())
        self.assertTrue((ROOT / "browser" / "client").is_dir())
        self.assertTrue((ROOT / "browser" / "api").is_dir())


def _router(generator=None) -> WebApiRouter:
    catalog = _family_catalog()
    active_generator = generator or _GeneratorStub()
    capabilities = CapabilitiesService(catalog, lambda: ("Hermite Interpolation / Smoothstep",), _texture_capabilities, navigation_capabilities)
    generation_service = BrowserModelGenerationService(active_generator, analyze_mesh_topology)
    fusion = FusionPreviewService(generation_service, lambda _display: "smoothstep")
    exports = ExportService(_step_artifact, export_3mf_artifact, analyze_mesh_topology)
    previews = PreviewService(generation_service, catalog)
    progress = GenerationProgressService(active_generator.current_stage)
    return WebApiRouter(WebApplication(capabilities, previews, fusion, exports, progress))


def _family_catalog() -> PreviewFamilyCatalog:
    families = (
        PreviewFamily("lattice", "Truss Lattice", "Normal", ("BCC",), ("Strut", "Sheet")),
        PreviewFamily("tpms", "TPMS", "Normal", ("Gyroid",), ("Sheet", "Solid")),
        PreviewFamily("porous", "Porous", "", ("Voronoi Cell",)),
    )
    return PreviewFamilyCatalog(families)


def _payload(family: str = "tpms", structure: str = "Gyroid", morphology: str | None = None) -> dict[str, object]:
    selected_form = morphology or ("Strut" if family == "lattice" else "Solid")
    return {"family": family, "structure": structure, "morphology": selected_form, "length": 4, "width": 4, "height": 4, "cellSize": 2, "density": 30, "meshSize": 0.07}


def _fusion_payload() -> dict[str, object]:
    return {
        **_payload(),
        "secondaryFamily": "lattice",
        "secondaryStructure": "BCC",
        "secondaryMorphology": "Sheet",
        "secondaryDensity": 35,
        "axis": "X",
        "mergeMethod": "Hermite Interpolation / Smoothstep",
    }


def _export_payload() -> dict[str, object]:
    return {
        "format": "step",
        "vertices": [0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1],
        "indices": [0, 2, 1, 0, 1, 3, 0, 3, 2, 1, 2, 3],
    }


def _step_artifact(_vertices, _faces) -> Result[ExportArtifact]:
    return Result.ok(ExportArtifact(b"STEP", "model/step", "gitterburg-solid.step"))


def _texture_capabilities() -> dict[str, object]:
    return {"operations": [{"key": "relief", "options": [{"type": "bricks"}]}, {"key": "roughness", "options": []}]}


def _model():
    stats = SimpleNamespace(relative_density=0.3, porosity=0.7, solid_volume=19.2, surface_area=0.0)
    profile = {"resolution_applied_spacing_mm": 0.07}
    vertices = [[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]]
    faces = [[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]]
    return SimpleNamespace(vertices=vertices, faces=faces, stats=stats, profile=profile, title="Gyroid")


def _tab(tabs: list[dict[str, object]], tab_id: str) -> dict[str, object]:
    return next(tab for tab in tabs if tab["id"] == tab_id)


if __name__ == "__main__":
    unittest.main()
