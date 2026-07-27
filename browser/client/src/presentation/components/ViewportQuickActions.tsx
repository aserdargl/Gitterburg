import { VISUAL_REFINEMENT_TITLE } from "../constants/visualRefinementConstants";
import { VIEWPORT_CAPTURE_TITLE, VIEWPORT_MESH_TITLE } from "../constants/uiConstants";
import { ViewportActionIcon } from "./ViewportActionIcon";

interface ViewportQuickActionsProps {
  disabled: boolean;
  meshVisible: boolean;
  visualRefinement: boolean;
  refinementDisabled: boolean;
  onMesh: () => void;
  onCapture: () => void;
  onVisualRefinement: () => void;
}

/** Render viewport-wide actions at the right edge of the sub-tab row. */
export function ViewportQuickActions(props: ViewportQuickActionsProps) {
  return (
    <div className="sub-tab-actions" aria-label="Viewport actions">
      <ActionButton icon="mesh" title={VIEWPORT_MESH_TITLE} active={props.meshVisible} disabled={props.disabled} onClick={props.onMesh} />
      <button className="sub-tab-action" title={VIEWPORT_CAPTURE_TITLE} aria-label={VIEWPORT_CAPTURE_TITLE} disabled={props.disabled} onClick={props.onCapture}>
        <ViewportActionIcon name="export" />
      </button>
      <ActionButton icon="refine" title={VISUAL_REFINEMENT_TITLE} active={props.visualRefinement} disabled={props.refinementDisabled} onClick={props.onVisualRefinement} />
    </div>
  );
}

function ActionButton(props: { icon: "mesh" | "refine"; title: string; active: boolean; disabled: boolean; onClick: () => void }) {
  const className = props.active ? "sub-tab-action active" : "sub-tab-action";
  return <button className={className} title={props.title} aria-label={props.title} aria-pressed={props.active} disabled={props.disabled} onClick={props.onClick}><ViewportActionIcon name={props.icon} /></button>;
}
