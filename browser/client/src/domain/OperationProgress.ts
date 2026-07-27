/** Current measurable progress for one active browser operation. */
export interface OperationProgress {
  percent: number;
  description: string;
  stage: string;
}

