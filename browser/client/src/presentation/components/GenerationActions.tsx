interface GenerationActionsProps {
  disabled: boolean;
  isGenerating: boolean;
  previewLabel?: string;
  onPreview: () => void;
  onGenerate: () => void;
}

/** Render the shared bounded-preview and full-generation actions. */
export function GenerationActions(props: GenerationActionsProps) {
  const disabled = props.disabled || props.isGenerating;
  return (
    <div className="generation-actions">
      <button className="generate-button preview-generate-button" disabled={disabled} onClick={props.onPreview}>{props.isGenerating ? "Working..." : props.previewLabel ?? "Preview"}</button>
      <button className="generate-button" disabled={disabled} onClick={props.onGenerate}>{props.isGenerating ? "Working..." : "Generate"}</button>
    </div>
  );
}
