export type WorkspaceToolIconName = "new" | "open" | "save" | "export";

const ICON_PATHS: Record<WorkspaceToolIconName, string> = {
  new: "M6 3.5h8l4 4V20H6z M14 3.5V8h4 M12 11v6 M9 14h6",
  open: "M3.5 7.5h6l2-2H16a2 2 0 0 1 2 2v2 M4 8v9.5A1.5 1.5 0 0 0 5.5 19h11.2a1.5 1.5 0 0 0 1.45-1.1L21 10H7l-3 7",
  save: "M5 3.5h11l3 3V20H5z M8 3.5v6h8v-6 M8 20v-6h8v6 M14 6h2",
  export: "M12 3v12 M7.5 7.5 12 3l4.5 4.5 M5 12v8h14v-8",
};

/** Render a compact workspace action icon with a shared visual language. */
export function WorkspaceToolIcon({ name }: { name: WorkspaceToolIconName }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24">
      <path d={ICON_PATHS[name]} />
    </svg>
  );
}

