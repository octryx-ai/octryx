// Pointer, keyboard and focus input on the architecture map, turned into camera moves.
import { useRef, type FocusEvent, type KeyboardEvent, type MouseEvent, type PointerEvent } from "react";

import type { ArchitectureCamera } from "./useArchitectureCamera";
import { minZoom, pinch, revealBox, ZOOM_STEP, type Point, type Size } from "./viewportMath";
import { pointIn, resetScroll } from "./viewportSurface";

const DRAG_START = 5;
const PAN_STEP = 64;
const ARROWS: Record<string, [number, number]> = {
  ArrowLeft: [PAN_STEP, 0], ArrowRight: [-PAN_STEP, 0], ArrowUp: [0, PAN_STEP], ArrowDown: [0, -PAN_STEP],
};
const EDITABLE = "input, select, textarea, [contenteditable]";

export function usePointerGestures(world: Size, { camera, view, move, setCamera }: ArchitectureCamera) {
  const pointers = useRef(new Map<number, Point>());
  const dragged = useRef(false);

  function onPointerDown(event: PointerEvent<HTMLDivElement>) {
    const active = pointers.current;
    if (event.button !== 0 || active.size > 1 || (event.target as Element).closest(EDITABLE)) return;
    if (!active.size) dragged.current = false;
    active.set(event.pointerId, pointIn(event.currentTarget, event));
  }

  function onPointerMove(event: PointerEvent<HTMLDivElement>) {
    const active = pointers.current;
    const from = active.get(event.pointerId);
    if (!from) return;
    const element = event.currentTarget;
    const to = pointIn(element, event);
    const other = [...active].find(([id]) => id !== event.pointerId)?.[1];
    if (!dragged.current) {
      if (!other && Math.hypot(to.x - from.x, to.y - from.y) < DRAG_START) return;
      dragged.current = true;
    }
    // Captured only once it is a drag: an earlier capture would take the click away from the cards.
    if (!element.hasPointerCapture(event.pointerId)) element.setPointerCapture(event.pointerId);
    active.set(event.pointerId, to);
    move((now, size) => (other ? pinch(now, [from, other], [to, other], minZoom(world, size))
      : { ...now, x: now.x + to.x - from.x, y: now.y + to.y - from.y }));
  }

  const release = (event: PointerEvent) => { pointers.current.delete(event.pointerId); };

  function onClickCapture(event: MouseEvent) {
    // The click that ends a drag; a click from the keyboard has no detail.
    if (!dragged.current || !event.detail) {
      // Keep the activated card in place when opening it changes the size of the world.
      if ((event.target as Element).closest("button") && typeof camera === "string") setCamera(view);
      return;
    }
    dragged.current = false;
    event.preventDefault();
    event.stopPropagation();
  }

  return { onPointerDown, onPointerMove, release, onClickCapture };
}

export function moveByKey(event: KeyboardEvent<HTMLDivElement>, { move, zoomBy, setCamera }: ArchitectureCamera) {
  if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey) return;
  if ((event.target as Element).closest(EDITABLE)) return;
  // Arrow keys on a card belong to the card.
  const pan = event.target === event.currentTarget && !event.shiftKey ? ARROWS[event.key] : undefined;
  if (pan) move((now) => ({ ...now, x: now.x + pan[0], y: now.y + pan[1] }));
  else if (event.key === "+" || event.key === "=") zoomBy(ZOOM_STEP);
  else if (event.key === "-") zoomBy(1 / ZOOM_STEP);
  else if (event.key === "0") setCamera("fit");
  else return;
  event.preventDefault();
}

export function revealFocused(event: FocusEvent<HTMLDivElement>, { shown, move }: ArchitectureCamera) {
  const element = event.currentTarget;
  // Focus from a pointer stays put, or the card would move away below the click.
  if (event.target === element || !event.target.matches(":focus-visible")) return;
  resetScroll(element);
  const rect = event.target.getBoundingClientRect();
  const corner = pointIn(element, { clientX: rect.left, clientY: rect.top });
  const { x, y, zoom } = shown.current.view;
  const box = { x: (corner.x - x) / zoom, y: (corner.y - y) / zoom, width: rect.width / zoom, height: rect.height / zoom };
  move((now, size) => revealBox(now, box, size));
}
