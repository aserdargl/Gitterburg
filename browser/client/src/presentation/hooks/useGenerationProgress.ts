import { useEffect, useState } from "react";

import type { EngineGateway } from "../../application/EngineGateway";
import type { OperationProgress } from "../../domain/OperationProgress";
import {
  PROGRESS_POLL_INTERVAL_MS,
  PROGRESS_START_PERCENT,
  PROGRESS_TRANSFER_DESCRIPTION,
  PROGRESS_TRANSFER_PERCENT,
} from "../constants/progressUiConstants";

/** Poll real engine stages only while a generation request is active. */
export function useGenerationProgress(
  gateway: EngineGateway,
  active: boolean,
  description: string,
): OperationProgress | null {
  const [progress, setProgress] = useState<OperationProgress | null>(null);
  useEffect(() => monitorProgress(gateway, active, description, setProgress), [gateway, active, description]);
  return progress;
}

function monitorProgress(
  gateway: EngineGateway,
  active: boolean,
  description: string,
  setProgress: (progress: OperationProgress | null) => void,
): (() => void) | undefined {
  if (!active) {
    setProgress(null);
    return undefined;
  }
  setProgress({ percent: PROGRESS_START_PERCENT, description, stage: "request" });
  let monitoring = true;
  const refresh = createProgressRefresh(gateway, setProgress, () => monitoring);
  const interval = window.setInterval(refresh, PROGRESS_POLL_INTERVAL_MS);
  return () => {
    monitoring = false;
    window.clearInterval(interval);
  };
}

function createProgressRefresh(
  gateway: EngineGateway,
  setProgress: (progress: OperationProgress) => void,
  isCurrent: () => boolean,
): () => void {
  let observedActiveStage = false;
  return () => void gateway.getGenerationProgress()
    .then(next => {
      if (!isCurrent()) return;
      observedActiveStage ||= next.percent < 100;
      if (observedActiveStage) setProgress(activeProgress(next));
    })
    .catch(() => undefined);
}

function activeProgress(progress: OperationProgress): OperationProgress {
  if (progress.percent < 100) return progress;
  return {
    ...progress,
    percent: PROGRESS_TRANSFER_PERCENT,
    description: PROGRESS_TRANSFER_DESCRIPTION,
  };
}
