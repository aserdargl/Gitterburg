export type ViewportActionIconName = "axes" | "color" | "export" | "fit" | "grid" | "mesh" | "refine";

/** Render a shared desktop-compatible viewport action symbol. */
export function ViewportActionIcon({ name }: { name: ViewportActionIconName }) {
  return (
    <svg className="viewport-action-icon" viewBox="0 0 24 24" aria-hidden="true">
      <IconPath name={name} />
    </svg>
  );
}

function IconPath({ name }: { name: ViewportActionIconName }) {
  if (name === "axes") return <AxesPath />;
  if (name === "color") return <ColorPath />;
  if (name === "fit") return <FitPath />;
  if (name === "grid") return <GridPath />;
  if (name === "mesh") return <MeshPath />;
  if (name === "refine") return <RefinePath />;
  return <ExportPath />;
}

function AxesPath() {
  return <><path d="M5 19V7m0 12h12M5 19l8-8" /><path d="m3 9 2-2 2 2m8 8 2 2-2 2m-4-8 2-2v3" /></>;
}

function ColorPath() {
  return <><path d="M12 3a9 9 0 1 0 0 18h1.2a2 2 0 0 0 0-4H12a2 2 0 0 1 0-4h5.5A3.5 3.5 0 0 0 21 9.5C21 5.9 17 3 12 3Z" /><circle cx="7.5" cy="9" r="1" /><circle cx="10.5" cy="6.5" r="1" /><circle cx="15" cy="7" r="1" /></>;
}

function FitPath() {
  return <><path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5" /><path d="M9 9h6v6H9Z" /></>;
}

function GridPath() {
  return <><path d="m4 7 8-4 8 4-8 4-8-4Z" /><path d="m4 11 8 4 8-4M4 15l8 4 8-4M8 5l8 4m0-4L8 9" /></>;
}

function MeshPath() {
  return <><path d="M4 6 12 3l8 3-8 3-8-3Z" /><path d="m4 6 8 6 8-6M4 10l8 6 8-6M4 14l8 6 8-6" /></>;
}

function RefinePath() {
  return <><path d="M4 16c3-5 5-7 8-7s5 2 8 7" /><path d="M4 11c3-3 5-4 8-4s5 1 8 4M12 3v4m-2-2h4" /></>;
}

function ExportPath() {
  return <><path d="M5 5h6l2 2h6v12H5Z" /><path d="M12 10v6m0 0-3-3m3 3 3-3" /></>;
}
