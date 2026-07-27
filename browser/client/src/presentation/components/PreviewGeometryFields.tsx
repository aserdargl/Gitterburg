import type { PreviewRequest } from "../../domain/PreviewRequest";
import { NumericField } from "./NumericField";

interface PreviewGeometryFieldsProps {
  request: PreviewRequest;
  onChange: <K extends keyof PreviewRequest>(key: K, value: PreviewRequest[K]) => void;
}

/** Render geometry controls shared by Design and Fusion previews. */
export function PreviewGeometryFields({ request, onChange }: PreviewGeometryFieldsProps) {
  return (
    <section><h2>Geometry</h2><NumericField label="Length" value={request.length} unit="mm" onChange={value => onChange("length", value)} /><NumericField label="Width" value={request.width} unit="mm" onChange={value => onChange("width", value)} /><NumericField label="Height" value={request.height} unit="mm" onChange={value => onChange("height", value)} /><NumericField label="Cell size" value={request.cellSize} unit="mm" min={0.2} max={50} onChange={value => onChange("cellSize", value)} /><NumericField label="Mesh spacing" value={request.meshSize} unit="mm" min={0.001} max={10} step={0.01} onChange={value => onChange("meshSize", value)} /></section>
  );
}
