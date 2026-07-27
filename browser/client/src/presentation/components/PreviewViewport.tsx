import { useState } from "react";

import type { PreviewMesh } from "../../domain/PreviewMesh";
import type { PreviewSceneState } from "../hooks/usePreviewScene";
import { openSectionFloatingWindow } from "../sectionFloatingWindow";
import { ScalarColorBar } from "./ScalarColorBar";
import { SectionSettingsWindow } from "./SectionSettingsWindow";
import { ViewportControls } from "./ViewportControls";

interface PreviewViewportProps {
  mesh: PreviewMesh | null;
  viewport: PreviewSceneState;
  isGenerating: boolean;
  status: string;
}

/** Render the generated mesh or a stable empty viewport state. */
export function PreviewViewport({ mesh, viewport, isGenerating, status }: PreviewViewportProps) {
  const [sectionWindow, setSectionWindow] = useState<Window | null>(null);
  const openSectionSettings = async () => {
    const popup = await openSectionFloatingWindow(sectionWindow);
    if (!popup) return;
    const current = viewport.display.section;
    viewport.setSectionSettings({ ...current, enabled: true });
    setSectionWindow(popup);
    popup.focus();
  };
  const closeSectionSettings = () => {
    viewport.setSectionSettings({ ...viewport.display.section, enabled: false });
    setSectionWindow(null);
  };
  return (
    <section className="viewport-shell">
      <div className="viewport-toolbar"><span>Orthographic</span><span>Shared engine preview</span></div>
      <div className="viewport-stage">
        <div className="viewport" ref={viewport.containerRef}>{!mesh && <EmptyViewport />}</div>
        <ViewportNotice error={viewport.renderError}
          loading={isGenerating || viewport.isSceneLoading} status={status} />
        <ViewportControls
          disabled={!mesh} gridVisible={viewport.display.grid} axesVisible={viewport.display.axes}
          meshLineColor={viewport.display.meshLineColor} meshLineOpacity={viewport.display.meshLineOpacity}
          materialColor={viewport.display.materialColor}
          scalarMode={viewport.display.scalarMode} scalarPalette={viewport.display.scalarPalette} sectionVisible={viewport.display.section.enabled}
          highQuality={viewport.display.highQuality}
          onView={view => viewport.sceneRef.current?.setView(view)}
          onRoll={degrees => viewport.sceneRef.current?.roll(degrees)}
          onReset={() => viewport.sceneRef.current?.resetView()}
          onGrid={() => viewport.toggle("grid", visible => viewport.sceneRef.current?.setGridVisible(visible))}
          onAxes={() => viewport.toggle("axes", visible => viewport.sceneRef.current?.setAxesVisible(visible))}
          onMeshLineColor={viewport.setMeshLineColor} onMeshLineOpacity={viewport.setMeshLineOpacity}
          onMaterialColor={viewport.setMaterialColor}
          onScalar={viewport.toggleScalar}
          onScalarPalette={viewport.setScalarPalette}
          onSectionSettings={() => void openSectionSettings()}
          onHighQuality={viewport.toggleHighQuality}
        />
        {mesh && viewport.display.scalarMode && <ScalarColorBar mesh={mesh} mode={viewport.display.scalarMode} palette={viewport.display.scalarPalette} />}
        {sectionWindow && <SectionSettingsWindow popup={sectionWindow}
          settings={viewport.display.section} onChange={viewport.setSectionSettings}
          onClose={closeSectionSettings} />}
        <div className="viewport-hint">Left drag rotate · Right drag pan · Wheel zoom</div>
      </div>
    </section>
  );
}

function ViewportNotice(props: { error: string | null; loading: boolean; status: string }) {
  if (props.error) return <div className="viewport-notice error" role="alert">Preview could not be displayed: {props.error}</div>;
  if (props.loading) return <div className="viewport-notice" role="status">{props.status}</div>;
  return null;
}

function EmptyViewport() {
  return <div className="empty-viewport"><div className="cell-glyph"><i /><i /><i /></div><strong>Ready for a shared-engine preview</strong><span>Generate a TPMS, truss lattice, or porous model.</span></div>;
}
