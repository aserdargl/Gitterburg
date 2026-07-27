import { useMemo, useState } from "react";

import { openBrowserProject, saveBrowserProject } from "../application/browserProjectFiles";
import { exportMesh } from "../application/meshExport";
import type { MeshExportFormat } from "../domain/MeshExportFormat";
import { HttpEngineGateway } from "../infrastructure/HttpEngineGateway";
import { WorkerMeshDecoder } from "../infrastructure/WorkerMeshDecoder";
import { AppHeader } from "./components/AppHeader";
import { ExportDialog } from "./components/ExportDialog";
import { FusionPanel } from "./components/FusionPanel";
import { MetricsPanel } from "./components/MetricsPanel";
import { ParameterPanel } from "./components/ParameterPanel";
import { PreviewViewport } from "./components/PreviewViewport";
import { SettingsDialog } from "./components/SettingsDialog";
import { StatusBar } from "./components/StatusBar";
import { TexturePanel } from "./components/TexturePanel";
import { ToolRail } from "./components/ToolRail";
import { ViewportQuickActions } from "./components/ViewportQuickActions";
import { WorkspaceNavigation } from "./components/WorkspaceNavigation";
import { useBrowserSettings } from "./hooks/useBrowserSettings";
import { useEngineWorkspace } from "./hooks/useEngineWorkspace";
import { usePreviewNavigation } from "./hooks/usePreviewNavigation";
import { usePreviewScene } from "./hooks/usePreviewScene";
import { DEFAULT_TEXTURE_OPTIONS } from "./constants/defaultTextureOptions";
import { canVisuallyRefine } from "./three/visualRefinedGeometry";
import { captureViewport } from "./viewportCapture";

/** Compose the browser workspace from replaceable presentation dependencies. */
export function GitterburgWebApp() {
  const gateway = useMemo(
    () => new HttpEngineGateway(browserRequest, new WorkerMeshDecoder(createMeshWorker)),
    [],
  );
  const workspace = useEngineWorkspace(gateway);
  const navigation = usePreviewNavigation(workspace);
  const browserSettings = useBrowserSettings();
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [exportOpen, setExportOpen] = useState(false);
  const [texture, setTexture] = useState(DEFAULT_TEXTURE_OPTIONS);
  const activeTexture = navigation.activeTab === "texture" ? texture : null;
  const viewport = usePreviewScene(workspace.mesh, activeTexture);
  return (
    <main className="app-shell">
      <AppHeader capabilities={workspace.capabilities} onSettings={() => setSettingsOpen(true)} />
      <WorkspaceNavigation
        tabs={navigation.tabs}
        activeTab={navigation.activeTab}
        activeMode={navigation.activeMode}
        onTabChange={navigation.selectTab}
        onModeChange={navigation.selectMode}
        isModeAvailable={navigation.isModeAvailable}
        keepSubTabsOpen={browserSettings.settings.keepSubTabsOpen}
        endActions={<ViewportQuickActions
          disabled={!workspace.mesh} meshVisible={viewport.display.wireframe}
          visualRefinement={viewport.display.visualRefinement}
          refinementDisabled={!canVisuallyRefine(workspace.mesh)}
          onMesh={() => viewport.toggle("wireframe", visible => viewport.sceneRef.current?.setWireframe(visible))}
          onCapture={() => captureViewport(viewport.sceneRef.current)}
          onVisualRefinement={viewport.toggleVisualRefinement}
        />}
      >
        <ToolRail canExport={Boolean(workspace.mesh)} onNew={workspace.reset} onOpen={file => void openProject(file, workspace)} onSave={() => saveProject(workspace)} onExport={() => setExportOpen(true)} />
      </WorkspaceNavigation>
      <div className="workspace">
        <div className="left-workspace-column">
          <ActivePanel navigation={navigation} workspace={workspace} texture={texture} onTexture={setTexture} />
        </div>
        <PreviewViewport mesh={workspace.mesh} viewport={viewport}
          isGenerating={workspace.isGenerating} status={workspace.status} />
        <MetricsPanel mesh={workspace.mesh} />
      </div>
      <StatusBar status={workspace.status} progress={workspace.operationProgress} />
      <SettingsDialog open={settingsOpen} settings={browserSettings.settings} onChange={browserSettings.updateSettings} onClose={() => setSettingsOpen(false)} />
      <ExportDialog open={exportOpen} mesh={workspace.mesh} onExport={format => void runExport(format, workspace, navigation.activeTab === "fusion", setExportOpen)} onClose={() => setExportOpen(false)} />
    </main>
  );
}

function createMeshWorker(): Worker {
  return new Worker(
    new URL("../infrastructure/meshBinaryDecoder.worker.ts", import.meta.url),
    { type: "module" },
  );
}

async function runExport(
  format: MeshExportFormat,
  workspace: ReturnType<typeof useEngineWorkspace>,
  fusionActive: boolean,
  setOpen: (open: boolean) => void,
): Promise<void> {
  if (!workspace.mesh) return;
  const sourceRequest = fusionActive ? undefined : workspace.request;
  const result = await exportMesh(
    workspace.mesh, format, browserRequest, sourceRequest,
  );
  workspace.updateStatus(result.success ? `${format.toUpperCase()} export completed` : result.error ?? "Export failed");
  if (result.success) setOpen(false);
}

function ActivePanel({ navigation, workspace, texture, onTexture }: ActivePanelProps) {
  if (navigation.activeTab === "fusion") return <FusionPanel capabilities={workspace.capabilities} request={workspace.fusionRequest} isGenerating={workspace.isGenerating} onChange={workspace.updateFusionRequest} onGeneratePreview={() => void workspace.generateFusion()} onGenerate={() => void workspace.generateFusionFull()} />;
  if (navigation.activeTab === "texture") return <TexturePanel capabilities={workspace.capabilities} mesh={workspace.mesh} options={texture} onChange={onTexture} onReset={() => onTexture({ ...DEFAULT_TEXTURE_OPTIONS, intensity: 0 })} />;
  return <ParameterPanel capabilities={workspace.capabilities} activeTab={navigation.activeTab} activeMode={navigation.activeMode} request={workspace.request} isGenerating={workspace.isGenerating} onChange={workspace.updateRequest} onGeneratePreview={() => void workspace.generate()} onGenerate={() => void workspace.generateFull()} />;
}

interface ActivePanelProps {
  navigation: ReturnType<typeof usePreviewNavigation>;
  workspace: ReturnType<typeof useEngineWorkspace>;
  texture: typeof DEFAULT_TEXTURE_OPTIONS;
  onTexture: (options: typeof DEFAULT_TEXTURE_OPTIONS) => void;
}

async function openProject(file: File, workspace: ReturnType<typeof useEngineWorkspace>): Promise<void> {
  try {
    const project = await openBrowserProject(file);
    await workspace.generateRequest(project.request);
  } catch (error) {
    workspace.updateStatus(error instanceof Error ? error.message : "Project could not be opened.");
  }
}

function saveProject(workspace: ReturnType<typeof useEngineWorkspace>): void {
  saveBrowserProject(workspace.request);
  workspace.updateStatus("Project saved");
}

function browserRequest(input: RequestInfo | URL, init?: RequestInit): Promise<Response> {
  return window.fetch(input, init);
}
