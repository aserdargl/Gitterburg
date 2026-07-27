import type { EngineCapabilities } from "../../domain/EngineCapabilities";
import type { FusionPreviewRequest } from "../../domain/FusionPreviewRequest";
import type { PreviewRequest } from "../../domain/PreviewRequest";
import { FamilyStructureFields, type StructureSelection } from "./FamilyStructureFields";
import { GenerationActions } from "./GenerationActions";
import { NumericField } from "./NumericField";
import { PreviewGeometryFields } from "./PreviewGeometryFields";

interface FusionPanelProps {
  capabilities: EngineCapabilities | null;
  request: FusionPreviewRequest;
  isGenerating: boolean;
  onChange: (request: FusionPreviewRequest) => void;
  onGeneratePreview: () => void;
  onGenerate: () => void;
}

/** Render the real two-structure browser Fusion workspace. */
export function FusionPanel(props: FusionPanelProps) {
  const update: FusionUpdate = (key, value) => props.onChange({ ...props.request, [key]: value });
  return (
    <aside className="parameter-panel">
      <div className="panel-heading"><span>Fusion / Two structures</span><small>Shared engine</small></div>
      <FusionStructure title="Structure A" selection={primarySelection(props.request)} preview={props.capabilities?.preview} onChange={next => updatePrimary(props, next)} density={props.request.density} onDensity={value => update("density", value)} />
      <FusionStructure title="Structure B" selection={secondarySelection(props.request)} preview={props.capabilities?.preview} onChange={next => updateSecondary(props, next)} density={props.request.secondaryDensity} onDensity={value => update("secondaryDensity", value)} />
      <MergeFields capabilities={props.capabilities} request={props.request} update={update} />
      <PreviewGeometryFields request={props.request} onChange={update as PreviewUpdate} />
      <GenerationActions disabled={!props.capabilities} isGenerating={props.isGenerating} previewLabel="Preview" onPreview={props.onGeneratePreview} onGenerate={props.onGenerate} />
    </aside>
  );
}

function FusionStructure(props: FusionStructureProps) {
  return <section><h2>{props.title}</h2><FamilyStructureFields preview={props.preview} selection={props.selection} onChange={props.onChange} /><NumericField label="Density" value={props.density} unit="%" min={1} max={99} onChange={props.onDensity} /></section>;
}

function MergeFields({ capabilities, request, update }: MergeFieldsProps) {
  const axes = capabilities?.fusion.axes ?? [request.axis];
  const methods = capabilities?.fusion.mergeMethods ?? [request.mergeMethod];
  return <section><h2>Transition</h2><label className="select-field">Axis<select value={request.axis} onChange={event => update("axis", event.target.value)}>{axes.map(axis => <option key={axis}>{axis}</option>)}</select></label><label className="select-field">Method<select value={request.mergeMethod} onChange={event => update("mergeMethod", event.target.value)}>{methods.map(method => <option key={method}>{method}</option>)}</select></label></section>;
}

function primarySelection(request: FusionPreviewRequest): StructureSelection {
  return { family: request.family, structure: request.structure, morphology: request.morphology };
}

function secondarySelection(request: FusionPreviewRequest): StructureSelection {
  return { family: request.secondaryFamily, structure: request.secondaryStructure, morphology: request.secondaryMorphology };
}

function updatePrimary(props: FusionPanelProps, next: StructureSelection): void {
  props.onChange({ ...props.request, ...next });
}

function updateSecondary(props: FusionPanelProps, next: StructureSelection): void {
  props.onChange({ ...props.request, secondaryFamily: next.family, secondaryStructure: next.structure, secondaryMorphology: next.morphology });
}

interface FusionStructureProps {
  title: string;
  selection: StructureSelection;
  preview: EngineCapabilities["preview"] | undefined;
  onChange: (selection: StructureSelection) => void;
  density: number;
  onDensity: (value: number) => void;
}

interface MergeFieldsProps {
  capabilities: EngineCapabilities | null;
  request: FusionPreviewRequest;
  update: FusionUpdate;
}

type FusionUpdate = <K extends keyof FusionPreviewRequest>(key: K, value: FusionPreviewRequest[K]) => void;
type PreviewUpdate = <K extends keyof PreviewRequest>(key: K, value: PreviewRequest[K]) => void;
