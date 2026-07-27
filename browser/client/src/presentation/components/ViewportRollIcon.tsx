export type ViewportRollDirection = "left" | "right";

/** Render the shared camera-roll symbol in the requested direction. */
export function ViewportRollIcon({ direction }: { direction: ViewportRollDirection }) {
  return (
    <svg className={`viewport-roll-icon ${direction}`} viewBox="0 0 24 24" aria-hidden="true">
      <path d="M6 8H3V5" />
      <path d="M3.4 7.7A8 8 0 1 1 5.7 17" />
    </svg>
  );
}

