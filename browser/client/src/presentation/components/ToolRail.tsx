import { useRef } from "react";

import { WorkspaceToolIcon, type WorkspaceToolIconName } from "./WorkspaceToolIcon";

interface ToolRailProps {
  canExport?: boolean;
  onNew?: () => void;
  onOpen?: (file: File) => void;
  onSave?: () => void;
  onExport?: () => void;
}

/** Render functional project and engineering-export actions. */
export function ToolRail(props: ToolRailProps) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <nav className="tool-rail" aria-label="Workspace tools">
      <ToolButton label="New" icon="new" disabled={!props.onNew} onClick={props.onNew} />
      <ToolButton label="Open" icon="open" disabled={!props.onOpen} onClick={() => input.current?.click()} />
      <ToolButton label="Save" icon="save" disabled={!props.onSave} onClick={props.onSave} />
      <ToolButton label="Export" icon="export" disabled={!props.canExport || !props.onExport} onClick={props.onExport} />
      <input ref={input} hidden type="file" accept=".json,application/json" onChange={event => selectFile(event, props.onOpen)} />
    </nav>
  );
}

function ToolButton(props: ToolButtonProps) {
  return <button type="button" aria-label={props.label} title={props.label} disabled={props.disabled} onClick={props.onClick}><WorkspaceToolIcon name={props.icon} /></button>;
}

function selectFile(event: React.ChangeEvent<HTMLInputElement>, onOpen?: (file: File) => void): void {
  const file = event.target.files?.[0];
  if (file && onOpen) onOpen(file);
  event.target.value = "";
}

interface ToolButtonProps {
  label: string;
  icon: WorkspaceToolIconName;
  disabled: boolean;
  onClick?: () => void;
}
