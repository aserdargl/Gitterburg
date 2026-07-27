import type { OperationProgress } from "../../domain/OperationProgress";
import { PROGRESS_MAX_PERCENT, PROGRESS_MIN_PERCENT } from "../constants/progressUiConstants";

/** Render the current engine operation and its real progress in a stable footer. */
export function StatusBar({ status, progress }: { status: string; progress: OperationProgress | null }) {
  const description = progress?.description ?? status;
  return <footer className="status-bar"><span className="status-dot" /><span>{description}</span>{progress && <ProgressValue progress={progress} />}<em>Web Edition · incremental migration</em></footer>;
}

function ProgressValue({ progress }: { progress: OperationProgress }) {
  return <><strong className="operation-progress-percent">{progress.percent}%</strong><div className="operation-progress-track" role="progressbar" aria-label={progress.description} aria-valuemin={PROGRESS_MIN_PERCENT} aria-valuemax={PROGRESS_MAX_PERCENT} aria-valuenow={progress.percent}><i style={{ width: `${progress.percent}%` }} /></div></>;
}

