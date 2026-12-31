import type { Point } from "./viewportMath";

export function pointIn(element: HTMLElement, { clientX, clientY }: { clientX: number; clientY: number }): Point {
  const rect = element.getBoundingClientRect();
  return { x: clientX - rect.left, y: clientY - rect.top };
}

/** Browsers scroll even a hidden overflow to a focused card; the view alone decides what is shown. */
export function resetScroll(element: HTMLElement) {
  if (element.scrollLeft) element.scrollLeft = 0;
  if (element.scrollTop) element.scrollTop = 0;
}
