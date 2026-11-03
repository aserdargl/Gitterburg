import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import test from "node:test";

const read = path => readFileSync(new URL(path, import.meta.url), "utf8");

test("presentation depends on the engine port through the composition root", () => {
  const app = read("../src/presentation/GitterburgWebApp.tsx");
  const gateway = read("../src/infrastructure/HttpEngineGateway.ts");
  assert.match(app, /new HttpEngineGateway\(browserRequest, new WorkerMeshDecoder\(createMeshWorker\)\)/);
  assert.match(gateway, /implements EngineGateway/);
});

test("all generated meshes use worker-decoded binary arrays without the old JSON path", () => {
  const gateway = read("../src/infrastructure/HttpEngineGateway.ts");
  const worker = read("../src/infrastructure/meshBinaryDecoder.worker.ts");
  assert.match(gateway, /generateBinary\(MODELS_PATH/);
  assert.match(gateway, /generateBinary\(PREVIEWS_PATH/);
  assert.match(gateway, /generateBinary\(FUSION_PREVIEWS_PATH/);
  assert.match(gateway, /generateBinary\(FUSION_MODELS_PATH/);
  assert.match(gateway, /response\.arrayBuffer\(\)/);
  assert.match(worker, /new Float32Array\(payload/);
  assert.match(worker, /new Uint32Array\(payload/);
  assert.match(worker, /postMessage\(\{ mesh \}, \[event\.data\]\)/);
  assert.doesNotMatch(gateway, /generateJson/);
});

test("model summary reports the measured compute backend", () => {
  const request = read("../src/domain/PreviewMesh.ts");
  const metrics = read("../src/presentation/components/MetricsPanel.tsx");
  assert.match(request, /computeBackend:\s*string/);
  assert.match(metrics, /label="Compute" value=\{mesh\?\.computeBackend/);
  assert.doesNotMatch(metrics, /<span>Rust accelerated shared core<\/span>/);
});

test("web client uses only versioned API paths", () => {
  const gateway = read("../src/infrastructure/HttpEngineGateway.ts");
  const exports = read("../src/application/meshExport.ts");
  assert.match(gateway, /\/api\/v1\/capabilities/);
  assert.match(gateway, /\/api\/v1\/previews/);
  assert.match(gateway, /\/api\/v1\/fusion-previews/);
  assert.match(exports, /\/api\/v1\/exports/);
  assert.doesNotMatch(gateway, /model_service|PySide6/);
});

test("export formats stay centralized and truthful", () => {
  const catalog = read("../src/presentation/constants/meshExportFormats.ts");
  const exporter = read("../src/application/meshExport.ts");
  const legacy = read("../src/application/browserProjectFiles.ts");
  const app = read("../src/presentation/GitterburgWebApp.tsx");
  for (const format of ["step", "stl", "obj", "ply", "3mf", "vtu"]) assert.match(catalog, new RegExp(`key: "${format}"`));
  assert.match(catalog, /solidOnly:\s*true/);
  assert.match(exporter, /format === "step" \|\| format === "3mf"/);
  assert.doesNotMatch(exporter, /isSolid:\s*mesh\.isSolid/);
  assert.doesNotMatch(legacy, /mesh:\s*PreviewMesh|project\.mesh/);
  assert.match(app, /generateRequest\(project\.request\)/);
  assert.doesNotMatch(app, /updateMesh\(project\.mesh\)/);
  assert.doesNotMatch(catalog + exporter, /emf/i);
  assert.doesNotMatch(legacy, /STL|serializeMesh|exportMesh/i);
  assert.match(exporter, /volumeMeshVtu/);
  assert.match(exporter, /\/api\/v1\/high-resolution-exports/);
  assert.match(exporter, /startNativeDownload\(payload\.downloadUrl\)/);
  assert.match(exporter, /RAM-bounded high-resolution STL export is unavailable for Fusion/);
});

test("Fusion and Texture use real browser workspace paths", () => {
  const app = read("../src/presentation/GitterburgWebApp.tsx");
  const policy = read("../src/presentation/structureNavigationPolicy.ts");
  const texture = read("../src/presentation/three/textureDisplacement.ts");
  assert.match(app, /FusionPanel/);
  assert.match(app, /TexturePanel/);
  assert.match(policy, /fusion:\s*\[\"Fusion\"\]/);
  assert.match(policy, /texture:\s*\[\"Texture Studio\",\s*\"Pattern\"\]/);
  assert.match(texture, /applyTextureDisplacement/);
});

test("Texture updates the existing viewport without a debounce path", () => {
  const viewport = read("../src/presentation/three/EngineeringViewport.ts");
  const hook = read("../src/presentation/hooks/usePreviewScene.ts");
  assert.match(viewport, /public applyTexture/);
  assert.match(hook, /sceneRef\.current\?\.applyTexture\(texture\)/);
  assert.doesNotMatch(hook, /setTimeout|debounce/i);
});

test("Texture intensity keeps the old excessive displacement path bounded", () => {
  const defaults = read("../src/presentation/constants/defaultTextureOptions.ts");
  const limits = read("../src/presentation/constants/texturePreviewLimits.ts");
  const panel = read("../src/presentation/components/TexturePanel.tsx");
  assert.match(defaults, /DEFAULT_TEXTURE_INTENSITY_MM/);
  assert.match(limits, /DEFAULT_TEXTURE_INTENSITY_MM = 0\.08/);
  assert.match(limits, /MAX_TEXTURE_INTENSITY_MM = 0\.2/);
  assert.match(panel, /safeIntensity\(value\)/);
});

test("browser structure controls expose engine-provided families", () => {
  const app = read("../src/presentation/GitterburgWebApp.tsx");
  const panel = read("../src/presentation/components/ParameterPanel.tsx");
  const fields = read("../src/presentation/components/FamilyStructureFields.tsx");
  const navigation = read("../src/presentation/components/WorkspaceNavigation.tsx");
  const policy = read("../src/presentation/structureNavigationPolicy.ts");
  assert.match(app, /WorkspaceNavigation/);
  assert.match(panel, /FamilyStructureFields/);
  assert.match(fields, /preview\?\.families/);
  assert.match(panel, /showFamily=\{false\}/);
  assert.match(fields, /family\?\.structures/);
  assert.match(navigation, /props\.tab\.subTabs\.map/);
  assert.match(navigation, /Desktop only/);
  assert.match(policy, /capabilities\?\.navigation\?\.tabs/);
  assert.match(policy, /family\.modes\?\.includes\(modeId\) \?\? modeId === family\.mode/);
  assert.doesNotMatch(policy, /navigation\.tabs\.filter/);
  assert.doesNotMatch(panel + fields + policy, /const families\s*=\s*\[/);
});

test("Gradient coordinates keep browser controls aligned with engine semantics", () => {
  const fields = read("../src/presentation/components/GradientFields.tsx");
  const coordinates = read("../src/presentation/constants/gradientCoordinatePresentation.ts");
  assert.match(fields, /gradientControlModes\(system\)/);
  assert.match(fields, /updateCoordinates\(props, value\)/);
  assert.match(fields, /gradientAxisLabel\(system, axis\)/);
  assert.match(fields, /OptionalNumericField label="Middle"/);
  assert.match(fields, /placeholder="Auto"/);
  assert.match(coordinates, /cylindrical:\s*\{\s*x:\s*"Radial",\s*y:\s*"Axial",\s*z:\s*"Angular"/);
  assert.match(coordinates, /spherical:\s*\{\s*x:\s*"Radial",\s*y:\s*"Polar",\s*z:\s*"Azimuth"/);
  assert.match(coordinates, /system === "cartesian" \? \["density", "cell_pitch"\] : \["density"\]/);
});

test("browser sub-tab behavior follows the persistent-by-default setting", () => {
  const navigation = read("../src/presentation/components/WorkspaceNavigation.tsx");
  const defaults = read("../src/presentation/constants/defaultBrowserSettings.ts");
  const dialog = read("../src/presentation/components/SettingsDialog.tsx");
  const styles = read("../src/styles.css");
  assert.match(navigation, /useState<string \| null>\(null\)/);
  assert.match(navigation, /props\.onExpand\(tab\.id\)/);
  assert.match(navigation, /props\.onSelect\(\)/);
  assert.match(navigation, /if \(!props\.keepSubTabsOpen\) setExpandedTab\(null\)/);
  assert.match(defaults, /keepSubTabsOpen:\s*true/);
  assert.match(dialog, /Keep sub-tabs open after selection/);
  assert.match(navigation, /disabled=\{!available\}/);
  assert.match(styles, /\.sub-tab-list[^}]+overflow-x: auto/);
  assert.doesNotMatch(styles, /workspace-mode-selector/);
});

test("workspace file actions stay icon-only at the left edge of the tab row", () => {
  const app = read("../src/presentation/GitterburgWebApp.tsx");
  const navigation = read("../src/presentation/components/WorkspaceNavigation.tsx");
  const tools = read("../src/presentation/components/ToolRail.tsx");
  const styles = read("../src/styles.css");
  assert.match(app, /<WorkspaceNavigation[^>]*>[\s\S]*<ToolRail[\s\S]*<\/WorkspaceNavigation>/);
  assert.match(navigation, /workspace-navigation">\{props\.children\}<TabRow/);
  for (const label of ["New", "Open", "Save", "Export"]) assert.match(tools, new RegExp(`label="${label}"`));
  assert.doesNotMatch(tools, /<span>[1-4]<\/span>/);
  assert.match(styles, /\.workspace-navigation[^}]+display: flex/);
  assert.match(styles, /\.tool-rail button[^}]+width: 29px/);
  assert.match(styles, /\.tool-rail[^}]+border-right: 1px solid var\(--border\)/);
});

test("viewport quick actions stay at the right edge of the sub-tab row", () => {
  const app = read("../src/presentation/GitterburgWebApp.tsx");
  const navigation = read("../src/presentation/components/WorkspaceNavigation.tsx");
  const controls = read("../src/presentation/components/ViewportControls.tsx");
  const actions = read("../src/presentation/components/ViewportQuickActions.tsx");
  const constants = read("../src/presentation/constants/uiConstants.ts");
  const refinementConstants = read("../src/presentation/constants/visualRefinementConstants.ts");
  const styles = read("../src/styles.css");
  assert.match(app, /endActions=\{<ViewportQuickActions/);
  assert.match(navigation, /<div className="sub-tab-list">[^]*\{props\.endActions\}/);
  assert.match(actions, /icon="mesh"[^]*name="export"[^]*icon="refine"/);
  assert.match(constants, /VIEWPORT_CAPTURE_TITLE = "Export viewport PNG"[^]*VIEWPORT_MESH_TITLE = "Preview mesh lines"/);
  assert.match(refinementConstants, /VISUAL_REFINEMENT_TITLE = "Improve viewport appearance only"/);
  assert.match(styles, /\.sub-tab-actions[^}]+margin-left: auto/);
  assert.doesNotMatch(controls, /ViewportActions|Export viewport PNG|onCapture|icon="mesh"|onWireframe/);
  assert.match(controls, /viewport-color-action[^]*name="color"[^]*onMaterialColor/);
  assert.doesNotMatch(actions, /VIEWPORT_COLOR_TITLE|name="color"/);
  assert.doesNotMatch(styles, /\.viewport-actions|\.control-color/);
});

test("visual refinement changes display geometry without entering mesh export", () => {
  const app = read("../src/presentation/GitterburgWebApp.tsx");
  const actions = read("../src/presentation/hooks/previewDisplayActions.ts");
  const scene = read("../src/presentation/three/EngineeringViewport.ts");
  const refinement = read("../src/presentation/three/visualRefinedGeometry.ts");
  assert.match(app, /exportMesh\(\s*workspace\.mesh/);
  assert.match(app, /onVisualRefinement=\{viewport\.toggleVisualRefinement\}/);
  assert.match(actions, /sceneRef\.current\?\.setVisualRefinement\(visible\)/);
  assert.match(scene, /const geometry = visible \? this\.visualGeometry\(\) : this\.originalGeometry/);
  assert.match(refinement, /createPreviewGeometry\(\{ \.\.\.data, \.\.\.refined \}\)/);
  assert.doesNotMatch(refinement, /exportMesh|capturePng|workspace\.mesh\s*=/);
});

test("old TPMS-only browser copy cannot return", () => {
  const viewport = read("../src/presentation/components/PreviewViewport.tsx");
  const migration = read("../../README.md");
  assert.doesNotMatch(viewport, /generate a TPMS model/i);
  assert.doesNotMatch(migration, /first vertical slice supports a real `TPMS/);
});

test("repeated UI colors remain centralized", () => {
  const app = read("../src/presentation/GitterburgWebApp.tsx");
  assert.doesNotMatch(app, /#[0-9a-f]{3,8}/i);
});

test("light remains the default with black text and a darker yellow accent", () => {
  const defaults = read("../src/presentation/constants/defaultBrowserSettings.ts");
  const settings = read("../src/presentation/hooks/useBrowserSettings.ts");
  const styles = read("../src/styles.css");
  assert.match(defaults, /theme:\s*"light"/);
  assert.match(settings, /storageKey\("browser\.settings\.v2"\)/);
  assert.match(settings, /LEGACY_STORAGE_KEY = storageKey\("browser\.settings\.v1"\)/);
  assert.match(settings, /\.\.\.legacy,\s*theme:\s*"light"/);
  assert.match(styles, /--text:\s*#000000/);
  assert.match(styles, /--muted:\s*#242424/);
  assert.match(styles, /--accent:\s*#b68a1f/);
  assert.match(styles, /\.metric-row strong[^}]+color:\s*var\(--text\)/);
});

test("browser identity comes from the shared two-brand catalog", () => {
  const catalog = read("../src/branding/brandCatalog.ts");
  const header = read("../src/presentation/components/AppHeader.tsx");
  assert.match(catalog, /gitterburg:/);
  assert.match(catalog, /kafes:/);
  assert.match(catalog, /VITE_APP_BRAND/);
  assert.match(header, /activeBrand\(\)/);
  assert.doesNotMatch(header, /<strong>Gitterburg<\/strong>/);
});

test("generated models never restore automatic rotation", () => {
  const scene = read("../src/presentation/three/createPreviewScene.ts");
  assert.doesNotMatch(scene, /requestAnimationFrame|rotation\.[xyz]\s*[+]=/);
  assert.match(scene, /OrbitControls/);
});

test("browser preview defaults to the first Truss Lattice product", () => {
  const defaults = read("../src/presentation/constants/defaultPreviewRequest.ts");
  const families = read("../src/presentation/constants/previewFamilies.ts");
  const policy = read("../src/presentation/structureNavigationPolicy.ts");
  const workspace = read("../src/presentation/hooks/useEngineWorkspace.ts");
  assert.match(defaults, /family:\s*LATTICE_FAMILY/);
  assert.match(defaults, /structure:\s*DEFAULT_LATTICE_STRUCTURE/);
  assert.match(families, /DEFAULT_LATTICE_STRUCTURE = "BCC"/);
  assert.match(families, /DEFAULT_LATTICE_MORPHOLOGY = "Strut"/);
  assert.match(policy, /structure:\s*family\.structures\[0\]/);
  assert.match(workspace, /requestForFamily\(/);
});

test("lattice form selector is capability driven in preview and fusion", () => {
  const fields = read("../src/presentation/components/FamilyStructureFields.tsx");
  const fusion = read("../src/presentation/components/FusionPanel.tsx");
  const defaults = read("../src/presentation/constants/defaultFusionRequest.ts");
  assert.match(fields, /family\?\.morphologies\.length/);
  assert.match(fields, /family\.family === TPMS_FAMILY \? "Morphology" : "Form"/);
  assert.match(fusion, /secondaryMorphology: next\.morphology/);
  assert.match(defaults, /secondaryMorphology:\s*"Strut"/);
});

test("solid appearance remains centralized and depth-aware", () => {
  const scene = read("../src/presentation/three/createPreviewScene.ts");
  const material = read("../src/presentation/three/createSolidMaterial.ts");
  const lights = read("../src/presentation/three/createViewportLights.ts");
  const geometry = read("../src/presentation/three/createPreviewGeometry.ts");
  assert.match(scene, /createSolidMaterial\(\)/);
  assert.match(scene, /createShadowFloor/);
  assert.match(scene, /THREE\.ACESFilmicToneMapping/);
  assert.match(scene, /toneMappingExposure\s*=\s*RENDERER_EXPOSURE/);
  assert.match(material, /THREE\.FrontSide/);
  assert.match(material, /new THREE\.MeshPhysicalMaterial/);
  assert.match(material, /depthWrite:\s*true/);
  assert.match(material, /transparent:\s*false/);
  assert.match(lights, /FILL_LIGHT_INTENSITY|RIM_LIGHT_INTENSITY/);
  assert.doesNotMatch(geometry, /MODEL_CUT_COLOR|setAttribute\("color"/);
  assert.match(geometry, /boundaryFace/);
});

test("viewport keeps the removed haze and dark legacy material paths disabled", () => {
  const scene = read("../src/presentation/three/createPreviewScene.ts");
  const viewport = read("../src/presentation/three/EngineeringViewport.ts");
  const material = read("../src/presentation/three/createSolidMaterial.ts");
  assert.doesNotMatch(scene + viewport, /Fog|EffectComposer|SSAOPass/);
  assert.doesNotMatch(scene, /THREE\.NoToneMapping/);
  assert.doesNotMatch(material, /MeshPhongMaterial|MODEL_SHININESS|MODEL_SPECULAR_COLOR|vertexColors/);
  assert.match(viewport, /renderer\.render\(scene, camera\)/);
});

test("closed faces share one material while preserving flat cap normals", () => {
  const geometry = read("../src/presentation/three/createPreviewGeometry.ts");
  const constants = read("../src/presentation/constants/uiConstants.ts");
  assert.match(geometry, /indexed\.computeVertexNormals\(\);\s*const geometry = indexed\.toNonIndexed\(\)/);
  assert.match(geometry, /if \(boundaryFace[^)]+\)\) \{\s*writeFlatFaceNormal/);
  assert.doesNotMatch(geometry, /return withNormals\(geometry\)/);
  assert.doesNotMatch(geometry + constants, /MODEL_CUT_COLOR|CUT_COLOR|SURFACE_COLOR/);
});

test("missing scalar arrays cannot leave a generated mesh blank", () => {
  const geometry = read("../src/presentation/three/createPreviewGeometry.ts");
  assert.match(geometry, /values\?: number\[\]/);
  assert.match(geometry, /if \(!values\) return/);
});

test("browser viewport keeps the brighter sage engineering presentation", () => {
  const constants = read("../src/presentation/constants/uiConstants.ts");
  const styles = read("../src/styles.css");
  assert.match(constants, /VIEWPORT_BACKGROUND = 0xf6f8f6/);
  assert.match(constants, /MODEL_COLOR = "#6f854b"/);
  assert.match(constants, /MODEL_ROUGHNESS = 0\.64/);
  assert.match(styles, /\.viewport-stage, \.viewport[^}]+background: #f6f8f6/);
});

test("engineering grid stays GPU-rendered and infinite through zoom and pan", () => {
  const constants = read("../src/presentation/constants/uiConstants.ts");
  const displayConstants = read("../src/presentation/constants/displaySettingsConstants.ts");
  const display = read("../src/presentation/hooks/usePreviewScene.ts");
  const scene = read("../src/presentation/three/createPreviewScene.ts");
  const grid = read("../src/presentation/three/createInfiniteGrid.ts");
  const viewport = read("../src/presentation/three/EngineeringViewport.ts");
  assert.match(scene, /createInfiniteGrid/);
  assert.match(displayConstants, /DEFAULT_GRID_VISIBLE = false/);
  assert.match(grid, /grid\.visible = DEFAULT_GRID_VISIBLE/);
  assert.match(display, /grid: DEFAULT_GRID_VISIBLE/);
  assert.doesNotMatch(display, /grid: true/);
  assert.match(grid, /fwidth\(coordinate\)/);
  assert.match(grid, /grid\.position\.set\(target\.x, target\.y/);
  assert.match(viewport, /updateInfiniteGrid\(grid, camera, controls\.target\)/);
  assert.doesNotMatch(scene + constants, /GridHelper|GRID_SIZE_FACTOR|GRID_DIVISIONS/);
});

test("browser mesh setting uses millimeter spacing without the old resolution path", () => {
  const defaults = read("../src/presentation/constants/defaultPreviewRequest.ts");
  const panel = read("../src/presentation/components/ParameterPanel.tsx");
  const geometry = read("../src/presentation/components/PreviewGeometryFields.tsx");
  assert.match(defaults, /meshSize:\s*0\.07/);
  assert.doesNotMatch(defaults + panel + geometry, /resolution|Preview detail|unit="pts"/);
  assert.match(geometry, /label="Mesh spacing"/);
  assert.match(geometry, /unit="mm"/);
});

test("all browser structure families share the tetrahedral volume representation", () => {
  const panel = read("../src/presentation/components/ParameterPanel.tsx");
  const field = read("../src/presentation/components/MeshRepresentationField.tsx");
  const request = read("../src/domain/PreviewRequest.ts");
  assert.match(panel, /MeshRepresentationField/);
  assert.match(field, /Tetrahedral volume/);
  assert.match(request, /meshRepresentation:\s*MeshRepresentation/);
  assert.doesNotMatch(field, /TPMS|Gyroid/);
});

test("tetrahedral sections expose cut-cell edges when cut-face fill is off", () => {
  const controller = read("../src/presentation/three/SectionCapController.ts");
  const sectionLines = read("../src/presentation/three/createTetrahedralSectionLines.ts");
  assert.match(controller, /sectionVisible && !capVisible/);
  assert.match(controller, /createTetrahedralSectionLines/);
  assert.match(sectionLines, /data\.tetrahedra/);
  assert.match(sectionLines, /edgeIntersections/);
  assert.doesNotMatch(sectionLines, /TPMS|Gyroid/);
});

test("bounded preview and full generation remain separate actions", () => {
  const actions = read("../src/presentation/components/GenerationActions.tsx");
  const gateway = read("../src/infrastructure/HttpEngineGateway.ts");
  assert.match(actions, /previewLabel \?\? "Preview"/);
  assert.doesNotMatch(actions, /Generate preview/);
  assert.match(actions, /:\s*"Generate"/);
  assert.match(gateway, /"\/api\/v1\/previews"/);
  assert.match(gateway, /"\/api\/v1\/models"/);
  assert.match(gateway, /"\/api\/v1\/fusion-models"/);
});

test("generation progress uses real engine stages instead of a fake percentage timer", () => {
  const gateway = read("../src/infrastructure/HttpEngineGateway.ts");
  const progress = read("../src/presentation/hooks/useGenerationProgress.ts");
  const status = read("../src/presentation/components/StatusBar.tsx");
  const styles = read("../src/styles.css");
  assert.match(gateway, /"\/api\/v1\/progress"/);
  assert.match(progress, /gateway\.getGenerationProgress\(\)/);
  assert.match(progress, /observedActiveStage \|\|= next\.percent < 100/);
  assert.match(progress, /if \(!isCurrent\(\)\) return/);
  assert.match(progress, /monitoring = false/);
  assert.match(progress, /percent:\s*PROGRESS_TRANSFER_PERCENT/);
  assert.match(progress, /description:\s*PROGRESS_TRANSFER_DESCRIPTION/);
  assert.doesNotMatch(progress, /percent\s*\+\s*1|Math\.random/);
  assert.match(status, /role="progressbar"/);
  assert.match(status, /\{progress\.percent\}%/);
  assert.match(styles, /\.operation-progress-track i[^}]+background:\s*var\(--green\)/);
});

test("viewport exposes generation and render failures instead of failing silently", () => {
  const app = read("../src/presentation/GitterburgWebApp.tsx");
  const preview = read("../src/presentation/components/PreviewViewport.tsx");
  const hook = read("../src/presentation/hooks/usePreviewScene.ts");
  assert.match(app, /isGenerating=\{workspace\.isGenerating\}/);
  assert.match(preview, /role="status"/);
  assert.match(preview, /role="alert"/);
  assert.match(hook, /\.catch\(error => reportRenderError/);
});

test("camera framing keeps the generated model prominent", () => {
  const constants = read("../src/presentation/constants/uiConstants.ts");
  const viewport = read("../src/presentation/three/EngineeringViewport.ts");
  assert.match(constants, /CAMERA_FRAME_SCALE = 1\.2/);
  assert.match(viewport, /radius \* CAMERA_FRAME_SCALE/);
  assert.doesNotMatch(viewport, /radius \* 1\.35/);
});

test("viewport exposes desktop-compatible camera controls", () => {
  const controls = read("../src/presentation/components/ViewportControls.tsx");
  for (const view of ["front", "back", "right", "left", "top", "bottom", "iso"]) assert.match(controls, new RegExp(view));
  assert.match(controls, /Grid|Axes|Mesh|PNG/);
});

test("viewport controls remain visible in narrow browser panes", () => {
  const styles = read("../src/styles.css");
  assert.doesNotMatch(styles, /min-width:\s*980px/);
  assert.match(styles, /@media \(max-width: 760px\)/);
  assert.match(styles, /\.viewport-shell\s*\{\s*order:\s*-1;/);
});

test("inactive viewport controls stay black while active controls stay white", () => {
  const styles = read("../src/styles.css");
  assert.match(styles, /--viewport-control-text:\s*#000000/);
  assert.match(styles, /\.control-button, \.control-toggle[^}]+color:\s*var\(--viewport-control-text\)/);
  assert.match(styles, /\.control-toggle\.active[^}]+color:\s*#ffffff/);
});

test("viewport controls use enlarged buttons and shared roll icons", () => {
  const controls = read("../src/presentation/components/ViewportControls.tsx");
  const icon = read("../src/presentation/components/ViewportRollIcon.tsx");
  const styles = read("../src/styles.css");
  assert.match(controls, /ViewportRollIcon direction=\{props\.direction\}/);
  assert.doesNotMatch(controls, /[↶↷]/);
  assert.match(icon, /<svg[^>]+viewport-roll-icon/);
  assert.match(styles, /--viewport-controls-width:\s*82px/);
  assert.match(styles, /--viewport-control-height:\s*28px/);
  assert.match(styles, /--viewport-roll-icon-size:\s*19px/);
});

test("viewport group titles and button letters stay centered and legible", () => {
  const styles = read("../src/styles.css");
  assert.match(styles, /\.viewport-control-group > strong, \.viewport-group-title[^}]+text-align:\s*center/);
  assert.match(styles, /\.viewport-control-group > strong, \.viewport-group-title[^}]+font-size:\s*9px/);
  assert.match(styles, /\.control-button, \.control-toggle[^}]+font-size:\s*11px/);
  assert.match(styles, /\.control-button, \.control-toggle[^}]+font-weight:\s*700/);
  assert.match(styles, /\.control-button, \.control-toggle[^}]+color:\s*var\(--viewport-control-text\)/);
});

test("Section opens an independent window while scalar controls show a color bar", () => {
  const controls = read("../src/presentation/components/ViewportControls.tsx");
  const preview = read("../src/presentation/components/PreviewViewport.tsx");
  const actions = read("../src/presentation/hooks/previewDisplayActions.ts");
  const viewport = read("../src/presentation/three/EngineeringViewport.ts");
  const capController = read("../src/presentation/three/SectionCapController.ts");
  const sectionWindow = read("../src/presentation/components/SectionSettingsWindow.tsx");
  const sectionFloating = read("../src/presentation/sectionFloatingWindow.ts");
  const colorBar = read("../src/presentation/components/ScalarColorBar.tsx");
  const settingsMenu = read("../src/presentation/components/ScalarLegendSettingsMenu.tsx");
  const sizeHook = read("../src/presentation/hooks/useScalarLegendSize.ts");
  const precisionHook = read("../src/presentation/hooks/useScalarLegendPrecision.ts");
  const positionHook = read("../src/presentation/hooks/useScalarLegendPosition.ts");
  const titleHook = read("../src/presentation/hooks/useScalarLegendTitle.ts");
  const dragHook = read("../src/presentation/hooks/useScalarLegendDrag.ts");
  const precisions = read("../src/presentation/constants/scalarLegendPrecisions.ts");
  const legendScale = read("../src/presentation/three/scalarLegendScale.ts");
  const legendLabel = read("../src/presentation/three/scalarLegendLabel.ts");
  const styles = read("../src/styles.css");
  assert.match(controls, /props\.onScalar\(mode\)/);
  assert.match(preview, /<ScalarColorBar/);
  assert.match(preview, /openSectionFloatingWindow\(sectionWindow\)/);
  assert.match(preview, /<SectionSettingsWindow/);
  assert.match(preview, /setSectionSettings\(\{ \.\.\.viewport\.display\.section, enabled: false \}\)/);
  assert.match(actions, /sceneRef\.current\?\.setScalarOverlay\(next\)/);
  assert.match(viewport, /mode === "csa" \? crossSectionValues\(geometry\) : scalarAttribute\(geometry, mode\)/);
  assert.match(actions, /sceneRef\.current\?\.setSectionSettings\(settings\)/);
  assert.match(capController, /side:\s*THREE\.DoubleSide/);
  assert.match(capController, /sectionVisible && capVisible/);
  assert.match(read("../src/presentation/three/createPreviewScene.ts"), /stencil:\s*true/);
  assert.match(sectionWindow, /createPortal|pagehide|SECTION_AXES|Section position|Cut color/);
  assert.match(sectionWindow, /className="section-settings-panel"/);
  assert.match(sectionWindow, /className="section-settings-body"/);
  assert.doesNotMatch(sectionWindow, /section-window-content|Ã—/);
  assert.match(sectionFloating, /documentPictureInPicture|window\.open|link\[rel="stylesheet"\]|dataset\.theme/);
  assert.doesNotMatch(sectionWindow, /section-overlay|aria-modal/);
  assert.equal(existsSync(new URL("../src/presentation/components/SectionSettingsOverlay.tsx", import.meta.url)), false);
  assert.equal(existsSync(new URL("../src/presentation/sectionWindowDocument.ts", import.meta.url)), false);
  assert.match(colorBar, /scalarPaletteColors|scalarLegendTicks|RulerTick/);
  assert.match(colorBar, /onContextMenu|ScalarLegendSettingsMenu|--scalar-ruler-height|useScalarLegendDrag/);
  assert.match(settingsMenu, /role="menu"|menuitemradio|SCALAR_LEGEND_SIZE_OPTIONS|SCALAR_LEGEND_PRECISION_OPTIONS|Ruler name/);
  assert.match(sizeHook, /localStorage\.setItem|gitterburg\.scalar\.legend\.size\.v1/);
  assert.match(precisionHook, /localStorage\.setItem|gitterburg\.scalar\.legend\.precision\.v1/);
  assert.match(positionHook, /localStorage\.setItem|gitterburg\.scalar\.legend\.position\.v1/);
  assert.match(titleHook, /localStorage\.setItem|gitterburg\.scalar\.legend\.titles\.v1/);
  assert.match(dragHook, /setPointerCapture|normalizedPosition|releasePointerCapture/);
  assert.match(precisions, /DEFAULT_SCALAR_LEGEND_PRECISION:\s*ScalarLegendPrecision\s*=\s*2/);
  assert.equal(existsSync(new URL("../src/presentation/components/ScalarLegendSizeMenu.tsx", import.meta.url)), false);
  assert.match(legendScale, /crossSectionValues|gradientValues|fieldValues|LEGEND_TICK_COUNT/);
  assert.match(legendScale, /formatScalarLabel/);
  assert.match(legendLabel, /toFixed\(precision\)/);
  assert.doesNotMatch(legendScale, /Math\.round\(value\)|uniqueIntegerTicks/);
  assert.match(styles, /--scalar-ruler-height|--scalar-ruler-width|--scalar-ruler-font-family|--scalar-ruler-font-size/);
  assert.doesNotMatch(colorBar, />High<|>Low</);
  assert.doesNotMatch(styles, /\.scalar-color-bar[^}]+(?:background|border|box-shadow|padding):/);
  assert.equal(existsSync(new URL("../src/presentation/components/ScalarSettingsDialog.tsx", import.meta.url)), false);
  assert.doesNotMatch(actions, /toggleSection|setSectionVisible|setCapVisible/);
  assert.doesNotMatch(preview, /analyzeTraps|onTrap|trapSummary/);
});

test("browser viewport keeps the desktop control inventory after quick-action relocation", () => {
  const controls = read("../src/presentation/components/ViewportControls.tsx");
  const preview = read("../src/presentation/components/PreviewViewport.tsx");
  const scene = read("../src/presentation/three/EngineeringViewport.ts");
  const styles = read("../src/styles.css");
  for (const label of ["Gradient", "CSA", "Field", "Section"]) assert.match(controls, new RegExp(`\"${label}\"`));
  assert.doesNotMatch(controls, /Trap|onTrap/);
  assert.doesNotMatch(controls, /ToggleButton label="Cap"|capVisible|onCap:/);
  assert.doesNotMatch(preview, /toggleCap|onCap=/);
  assert.match(controls, /<ControlGroup label="View">/);
  assert.match(controls, /<ToggleButton label=\{VIEWPORT_RENDER_LABEL\}[^]*wide[^]*active=\{props\.highQuality\}[^]*onClick=\{props\.onHighQuality\}/);
  assert.match(read("../src/presentation/constants/uiConstants.ts"), /VIEWPORT_RENDER_LABEL = "RENDER"/);
  assert.doesNotMatch(controls, /onTitleClick=\{props\.onHighQuality\}/);
  assert.doesNotMatch(controls, /SubD|DesktopOnlyButton|requires the desktop rendering engine/);
  assert.match(controls, /name="color"/);
  assert.equal((controls.match(/icon="mesh"/g) ?? []).length, 0);
  assert.doesNotMatch(controls, /display-icon-row/);
  for (const icon of ["grid", "axes", "fit"]) assert.match(controls, new RegExp(`icon="${icon}"`));
  assert.match(controls, /display-action-grid"><IconButton icon="grid"[^]*icon="axes"[^]*icon="fit"/);
  assert.match(controls, /DisplayControlGroup[^]*DesktopDisplayControls/);
  assert.doesNotMatch(controls, /ControlGroup label="Scene"|ToggleButton label="Grid"|ToggleButton label="Axes"|ControlButton label="Fit"/);
  assert.match(styles, /\.display-action-grid\s*\{\s*grid-template-columns:\s*repeat\(3,\s*1fr\)/);
  assert.match(scene, /public setMaterialColor/);
  for (const command of ["setScalarOverlay", "setSectionSettings", "setHighQuality"]) assert.match(scene, new RegExp(`public ${command}`));
  assert.doesNotMatch(scene, /analyzeTraps|trapAnalysis/);
  assert.equal(existsSync(new URL("../src/presentation/three/trapAnalysis.ts", import.meta.url)), false);
  assert.doesNotMatch(scene, /public setSectionVisible|public setCapVisible/);
});

test("browser viewport starts with axes disabled from the shared display defaults", () => {
  const constants = read("../src/presentation/constants/displaySettingsConstants.ts");
  const previewScene = read("../src/presentation/hooks/usePreviewScene.ts");
  assert.match(constants, /DEFAULT_AXES_VISIBLE\s*=\s*false/);
  assert.match(previewScene, /axes:\s*DEFAULT_AXES_VISIBLE/);
  assert.doesNotMatch(previewScene, /axes:\s*true/);
});

test("physical dimensions have no browser UI upper limit", () => {
  const geometryFields = read("../src/presentation/components/PreviewGeometryFields.tsx");
  const dimensionFields = geometryFields.split('<NumericField label="Cell size"')[0];
  assert.doesNotMatch(dimensionFields, /\bmin=\{/);
  assert.doesNotMatch(dimensionFields, /\bmax=\{/);
});

test("Display title opens real mesh-line and scalar-palette settings", () => {
  const controls = read("../src/presentation/components/ViewportControls.tsx");
  const menu = read("../src/presentation/components/DisplaySettingsMenu.tsx");
  const actions = read("../src/presentation/hooks/previewDisplayActions.ts");
  const scene = read("../src/presentation/three/EngineeringViewport.ts");
  const styles = read("../src/styles.css");
  assert.match(controls, /<button ref=\{titleRef\}[^]*Display &gt;/);
  assert.match(controls, /menuOpen && <DisplaySettingsMenu/);
  assert.match(menu, /Mesh line color|Mesh line opacity|Scalar palette/);
  assert.match(menu, /createPortal/);
  assert.match(styles, /\.display-settings-menu\s*\{\s*position:\s*fixed/);
  assert.match(actions, /setMeshLineColor|setMeshLineOpacity|setScalarPalette/);
  assert.match(scene, /public setMeshLineColor|public setMeshLineOpacity|public setScalarPalette/);
  assert.doesNotMatch(scene, /model\.material\.wireframe/);
});

test("dense mesh lines preserve solid shading instead of returning the sheet-like path", () => {
  const opacity = read("../src/presentation/three/meshLineOpacity.ts");
  const viewport = read("../src/presentation/three/EngineeringViewport.ts");
  const menu = read("../src/presentation/components/DisplaySettingsMenu.tsx");
  assert.match(opacity, /MESH_LINE_REFERENCE_TRIANGLE_COUNT\s*\/\s*triangleCount\(geometry\)/);
  assert.doesNotMatch(opacity, /MESH_LINE_MINIMUM_DENSITY_FACTOR/);
  assert.match(viewport, /effectiveMeshLineOpacity/);
  assert.match(viewport, /refreshMeshLines[^]*applyMeshLineOpacity\(\)/);
  assert.match(menu, /Dense meshes automatically soften line opacity/);
  assert.doesNotMatch(viewport, /material\.wireframe/);
});
