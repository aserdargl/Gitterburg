import type { PreviewMesh, PreviewMetrics } from "../../domain/PreviewMesh";

interface MetricsPanelProps {
  mesh: PreviewMesh | null;
}

/** Render compact engineering metrics without changing viewport size. */
export function MetricsPanel({ mesh }: MetricsPanelProps) {
  const metrics = mesh?.metrics;
  return (
    <aside className="metrics-panel">
      <h2>Model summary</h2>
      <Metric label="Compute" value={mesh?.computeBackend ?? "-"} />
      <Metric label="Relative density" value={percentage(metrics?.relativeDensity)} />
      <Metric label="Porosity" value={percentage(metrics?.porosity)} />
      <Metric label="Solid volume" value={solidVolume(metrics)} />
      <Metric label="Tetrahedra" value={tetrahedraValue(metrics?.tetrahedronCount)} />
      <Metric label="Requested mesh" value={meshValue(metrics?.requestedMeshSize)} />
      <Metric label="Applied mesh" value={meshValue(metrics?.appliedMeshSize)} />
      <Metric label="Resolution" value={resolutionStatus(metrics?.resolutionLimited)} />
      <div className="migration-card"><strong>Engine</strong><span>{mesh?.computeBackend ?? "Shared core ready"}</span></div>
    </aside>
  );
}

function percentage(value?: number): string {
  return value === undefined ? "-" : `${(value * 100).toFixed(1)} %`;
}

function solidVolume(metrics?: PreviewMetrics): string {
  return metrics ? `${metrics.solidVolume.toFixed(2)} mm3` : "-";
}

function tetrahedraValue(value?: number): string {
  return value ? Math.round(value).toLocaleString() : "Surface only";
}

function meshValue(value?: number): string {
  return value ? `${value.toFixed(3)} mm` : "-";
}

function resolutionStatus(value?: number): string {
  return value ? "Safety limited" : "Requested";
}

function Metric({ label, value }: { label: string; value: string }) {
  return <div className="metric-row"><span>{label}</span><strong>{value}</strong></div>;
}
