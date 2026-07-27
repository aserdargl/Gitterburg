import type { EngineCapabilities } from "../../domain/EngineCapabilities";
import type { PreviewRequest } from "../../domain/PreviewRequest";
import { DEFAULT_PREVIEW_MODE } from "../constants/previewFamilies";
import { isPreviewModeAvailable } from "../structureNavigationPolicy";
import { FamilyStructureFields } from "./FamilyStructureFields";
import { GradientFields } from "./GradientFields";
import { GenerationActions } from "./GenerationActions";
import { AnisotropicFields } from "./AnisotropicFields";
import { NumericField } from "./NumericField";
import { PreviewGeometryFields } from "./PreviewGeometryFields";
import { MeshRepresentationField } from "./MeshRepresentationField";

interface ParameterPanelProps {
  capabilities: EngineCapabilities | null;
  activeTab: string;
  activeMode: string;
  request: PreviewRequest;
  isGenerating: boolean;
  onChange: (request: PreviewRequest) => void;
  onGeneratePreview: () => void;
  onGenerate: () => void;
}

/** Render family-aware parameters for the shared-engine preview. */
export function ParameterPanel(props: ParameterPanelProps) {
  const update = <K extends keyof PreviewRequest>(key: K, value: PreviewRequest[K]) => props.onChange({ ...props.request, [key]: value });
  const supported = isPreviewModeAvailable(props.capabilities, props.activeTab, props.activeMode);
  return (
    <aside className="parameter-panel">
      <PanelHeading capabilities={props.capabilities} activeTab={props.activeTab} activeMode={props.activeMode} />
      {supported && <StructureFields {...props} update={update} />}
      {supported && <section><h2>Mesh representation</h2><MeshRepresentationField value={props.request.meshRepresentation} adaptiveInterior={props.request.adaptiveTetraInterior} onChange={value => update("meshRepresentation", value)} onAdaptiveInteriorChange={value => update("adaptiveTetraInterior", value)} /></section>}
      {supported && props.activeMode === "Gradient" && <GradientFields request={props.request} onChange={props.onChange} />}
      {supported && props.activeMode === "Anisotropic" && <AnisotropicFields request={props.request} onChange={props.onChange} />}
      {!supported && <UnavailableMode activeTab={props.activeTab} activeMode={props.activeMode} />}
      <PreviewGeometryFields request={props.request} onChange={update} />
      <section><h2>Material</h2><NumericField label="Density" value={props.request.density} unit="%" min={1} max={99} onChange={value => update("density", value)} /></section>
      <GenerationActions disabled={!props.capabilities || !supported} isGenerating={props.isGenerating} onPreview={props.onGeneratePreview} onGenerate={props.onGenerate} />
      <p className="boundary-note">Calculated by the existing Python engine. Desktop files and startup remain unchanged.</p>
    </aside>
  );
}

function PanelHeading({ capabilities, activeTab, activeMode }: Pick<ParameterPanelProps, "capabilities" | "activeTab" | "activeMode">) {
  const label = capabilities?.navigation.tabs.find(tab => tab.id === activeTab)?.label;
  return <div className="panel-heading"><span>{label || "Structure"} / {activeMode || DEFAULT_PREVIEW_MODE}</span><small>Desktop catalog</small></div>;
}

function StructureFields(props: ParameterPanelProps & { update: UpdateRequest }) {
  const preview = props.capabilities?.preview;
  const selection = { family: props.request.family, structure: props.request.structure, morphology: props.request.morphology };
  const change = (next: typeof selection) => props.onChange({ ...props.request, ...next });
  return (
    <section><h2>Structure</h2><FamilyStructureFields preview={preview} selection={selection} onChange={change} showFamily={false} /></section>
  );
}

type UpdateRequest = <K extends keyof PreviewRequest>(key: K, value: PreviewRequest[K]) => void;

function UnavailableMode({ activeTab, activeMode }: { activeTab: string; activeMode: string }) {
  return <section className="mode-boundary"><h2>{activeMode || activeTab}</h2><p>This desktop workspace is listed from the shared catalog. Its browser engine port is not connected yet, so another mode is never substituted silently.</p></section>;
}
