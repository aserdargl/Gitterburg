import type { EngineCapabilities, TextureOperationCapability } from "../../domain/EngineCapabilities";
import type { PreviewMesh } from "../../domain/PreviewMesh";
import type { TextureOptions } from "../../domain/TextureOptions";
import { MAX_TEXTURE_INTENSITY_MM } from "../constants/texturePreviewLimits";
import { NumericField } from "./NumericField";

interface TexturePanelProps {
  capabilities: EngineCapabilities | null;
  mesh: PreviewMesh | null;
  options: TextureOptions;
  onChange: (options: TextureOptions) => void;
  onReset: () => void;
}

/** Render immediate browser Texture controls for the active mesh. */
export function TexturePanel(props: TexturePanelProps) {
  const operations = props.capabilities?.texture.operations ?? [];
  const operation = selectedOperation(operations, props.options.operation);
  return (
    <aside className="parameter-panel">
      <div className="panel-heading"><span>Texture / Live preview</span><small>Immediate</small></div>
      <section><h2>Surface effect</h2><OperationField operations={operations} options={props.options} onChange={props.onChange} /><PatternField operation={operation} options={props.options} onChange={props.onChange} /></section>
      <section><h2>Geometry</h2><NumericField label="Intensity" value={props.options.intensity} unit="mm" min={0} max={MAX_TEXTURE_INTENSITY_MM} step={0.01} onChange={value => props.onChange({ ...props.options, intensity: safeIntensity(value) })} /><NumericField label="Scale" value={props.options.scale} unit="x" min={0.25} max={20} step={0.25} onChange={value => props.onChange({ ...props.options, scale: value })} /></section>
      <button className="generate-button" disabled={!props.mesh} onClick={props.onReset}>Reset texture</button>
      <p className="boundary-note">{props.mesh ? "Changes update the browser mesh immediately." : "Generate a Design or Fusion mesh before applying Texture."}</p>
    </aside>
  );
}

function OperationField({ operations, options, onChange }: TextureFields & { operations: TextureOperationCapability[] }) {
  const change = (key: string) => {
    const operation = selectedOperation(operations, key);
    onChange({ ...options, operation: key, type: operation?.options[0]?.type ?? options.type });
  };
  return <label className="select-field">Operation<select value={options.operation} onChange={event => change(event.target.value)}>{operations.map(item => <option key={item.key} value={item.key}>{item.label}</option>)}</select></label>;
}

function PatternField({ operation, options, onChange }: TextureFields & { operation?: TextureOperationCapability }) {
  return <label className="select-field">Pattern<select value={options.type} onChange={event => onChange({ ...options, type: event.target.value })}>{(operation?.options ?? []).map(item => <option key={item.type} value={item.type}>{item.label}</option>)}</select></label>;
}

function selectedOperation(operations: TextureOperationCapability[], key: string): TextureOperationCapability | undefined {
  return operations.find(item => item.key === key);
}

interface TextureFields {
  options: TextureOptions;
  onChange: (options: TextureOptions) => void;
}

function safeIntensity(value: number): number {
  return Math.min(Math.max(value, 0), MAX_TEXTURE_INTENSITY_MM);
}
