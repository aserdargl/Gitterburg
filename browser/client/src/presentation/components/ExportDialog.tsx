import type { MeshExportFormat } from "../../domain/MeshExportFormat";
import type { PreviewMesh } from "../../domain/PreviewMesh";
import { MESH_EXPORT_OPTIONS, type MeshExportOption } from "../constants/meshExportFormats";

interface ExportDialogProps {
  open: boolean;
  mesh: PreviewMesh | null;
  onExport: (format: MeshExportFormat) => void;
  onClose: () => void;
}

/** Render truthful CAD, mesh, and technical-view export choices. */
export function ExportDialog(props: ExportDialogProps) {
  if (!props.open) return null;
  return (
    <div className="dialog-backdrop" role="presentation" onMouseDown={props.onClose}>
      <section className="settings-dialog export-dialog" role="dialog" aria-modal="true" aria-label="Export model" onMouseDown={stop}>
        <header><strong>Export model</strong><button onClick={props.onClose}>Close</button></header>
        <div className="export-options">{MESH_EXPORT_OPTIONS.map(option => <ExportOption key={option.key} option={option} mesh={props.mesh} onExport={props.onExport} />)}</div>
      </section>
    </div>
  );
}

function ExportOption({ option, mesh, onExport }: { option: MeshExportOption; mesh: PreviewMesh | null; onExport: (format: MeshExportFormat) => void }) {
  const reason = disabledReason(option, mesh);
  const disabled = !mesh || Boolean(reason);
  const activate = () => !disabled && onExport(option.key);
  return (
    <button className="export-option" disabled={disabled} title={reason || option.description} onClick={activate}>
      <span><strong>{option.label}</strong><small>{option.group}</small></span><em>{option.extension}</em><p>{reason || option.description}</p>
    </button>
  );
}

function disabledReason(option: MeshExportOption, mesh: PreviewMesh | null): string {
  if (option.solidOnly && !mesh?.isSolid) return "Requires a closed, manifold volume mesh.";
  if (option.volumeOnly && !mesh?.tetrahedra.length) return "Generate Tetrahedral Volume first.";
  return "";
}

function stop(event: React.MouseEvent): void {
  event.stopPropagation();
}
