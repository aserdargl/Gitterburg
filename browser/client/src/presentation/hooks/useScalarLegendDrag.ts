import { useRef, type PointerEvent, type RefObject } from "react";

import type { ScalarLegendPosition } from "../../domain/ScalarLegendPosition";

interface DragOrigin {
  offsetX: number;
  offsetY: number;
}

/** Provide bounded pointer dragging for a scalar ruler inside its viewport. */
export function useScalarLegendDrag(
  rulerRef: RefObject<HTMLElement | null>,
  onMove: (position: ScalarLegendPosition) => void,
) {
  const originRef = useRef<DragOrigin | null>(null);
  const onPointerDown = (event: PointerEvent<HTMLElement>) => beginDrag(event, rulerRef, originRef);
  const onPointerMove = (event: PointerEvent<HTMLElement>) => updateDrag(event, rulerRef, originRef, onMove);
  const onPointerUp = (event: PointerEvent<HTMLElement>) => endDrag(event, originRef);
  return { onPointerDown, onPointerMove, onPointerUp };
}

function beginDrag(event: PointerEvent<HTMLElement>, rulerRef: RefObject<HTMLElement | null>,
  originRef: RefObject<DragOrigin | null>): void {
  if (event.button !== 0 || (event.target as HTMLElement).closest(".scalar-ruler-menu")) return;
  const bounds = rulerRef.current?.getBoundingClientRect();
  if (!bounds) return;
  originRef.current = { offsetX: event.clientX - bounds.left, offsetY: event.clientY - bounds.top };
  event.currentTarget.setPointerCapture(event.pointerId);
  event.preventDefault();
}

function updateDrag(event: PointerEvent<HTMLElement>, rulerRef: RefObject<HTMLElement | null>,
  originRef: RefObject<DragOrigin | null>, onMove: (position: ScalarLegendPosition) => void): void {
  const origin = originRef.current;
  const ruler = rulerRef.current;
  const parent = ruler?.parentElement;
  if (!origin || !ruler || !parent) return;
  onMove(normalizedPosition(event, parent.getBoundingClientRect(), ruler.getBoundingClientRect(), origin));
}

function endDrag(event: PointerEvent<HTMLElement>, originRef: RefObject<DragOrigin | null>): void {
  if (!originRef.current) return;
  originRef.current = null;
  event.currentTarget.releasePointerCapture(event.pointerId);
}

function normalizedPosition(event: PointerEvent<HTMLElement>, parent: DOMRect,
  ruler: DOMRect, origin: DragOrigin): ScalarLegendPosition {
  const maximumX = Math.max(parent.width - ruler.width, 1);
  const maximumY = Math.max(parent.height - ruler.height, 1);
  const left = clamp(event.clientX - parent.left - origin.offsetX, 0, maximumX);
  const top = clamp(event.clientY - parent.top - origin.offsetY, 0, maximumY);
  return { x: left / parent.width, y: top / parent.height };
}

function clamp(value: number, minimum: number, maximum: number): number {
  return Math.max(minimum, Math.min(maximum, value));
}
