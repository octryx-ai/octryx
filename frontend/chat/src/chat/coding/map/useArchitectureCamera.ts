// The architecture map's camera: the measured frame, the view shown in it, and what moves that view.
import {
  useEffect, useLayoutEffect, useRef, useState, type Dispatch, type RefObject, type SetStateAction,
} from "react";

import {
  centerOn, fitView, keepInReach, MAX_ZOOM, minZoom, READABLE_ZOOM, startView, wheelFactor, zoomAt,
  type Box, type Size, type View,
} from "./viewportMath";
import { pointIn } from "./viewportSurface";

/** "start" and "fit" follow the world and the frame; a view is what the person chose. */
type Frame = { size: Size; camera: "start" | "fit" | View };
type SetFrame = Dispatch<SetStateAction<Frame>>;
type Move = (change: (view: View, size: Size) => View) => void;
type Shown = { view: View; min: number; move: Move };
type Surface = RefObject<HTMLDivElement | null>;

const sameView = (a: View, b: View) => a.x === b.x && a.y === b.y && a.zoom === b.zoom;

function viewOf({ size, camera }: Frame, world: Size, focus?: Box | null): View {
  if (!size.width || !size.height) return { x: 0, y: 0, zoom: 1 };
  if (camera === "start") return startView(world, size, focus);
  return camera === "fit" ? fitView(world, size) : keepInReach(camera, world, size);
}

function useMeasuredSize(surface: Surface, setFrame: SetFrame) {
  useLayoutEffect(() => {
    const element = surface.current;
    if (!element) return;
    const measure = () => {
      const size = { width: element.clientWidth, height: element.clientHeight };
      if (!size.width || !size.height) return;
      setFrame((current) => {
        const { size: old, camera } = current;
        if (old.width === size.width && old.height === size.height) return current;
        // A chosen view keeps its middle.
        return { size, camera: typeof camera === "string" ? camera
          : { ...camera, x: camera.x + (size.width - old.width) / 2, y: camera.y + (size.height - old.height) / 2 } };
      });
    };
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, [surface, setFrame]);
}

// React's wheel listener is passive. The plain wheel zooms only while the canvas has the focus and can still zoom, so the
// page keeps scrolling otherwise; a trackpad pinch or Ctrl/Cmd + wheel always zooms.
function useWheelZoom(surface: Surface, shown: { readonly current: Shown }) {
  useEffect(() => {
    const element = surface.current;
    if (!element) return;
    const onWheel = (event: WheelEvent) => {
      const explicit = event.ctrlKey || event.metaKey;
      if (!event.deltaY || (!explicit && (event.shiftKey || !element.contains(document.activeElement)))) return;
      const { view: now, min: lowest, move: apply } = shown.current;
      if (!explicit && (event.deltaY < 0 ? now.zoom >= MAX_ZOOM : now.zoom <= lowest)) return;
      event.preventDefault();
      const at = pointIn(element, event);
      const factor = wheelFactor(event);
      apply((current) => zoomAt(current, at, current.zoom * factor, lowest));
    };
    element.addEventListener("wheel", onWheel, { passive: false });
    return () => element.removeEventListener("wheel", onWheel);
  }, [surface, shown]);
}

function useRequestedFocus(focus: Box | null | undefined, { width, height }: Size, setFrame: SetFrame) {
  const previousFocus = useRef(focus);
  useLayoutEffect(() => {
    if (previousFocus.current === focus) return;
    previousFocus.current = focus;
    if (!focus) return;
    setFrame((current) => {
      if (!current.size.width) return current;
      const zoom = typeof current.camera === "string" ? 1 : current.camera.zoom;
      return { ...current, camera: centerOn(focus, { width, height }, current.size, Math.max(READABLE_ZOOM, zoom)) };
    });
  }, [focus, width, height, setFrame]);
}

export function useArchitectureCamera(surface: Surface, world: Size, focus?: Box | null, resetFocus?: Box | null) {
  const [frame, setFrame] = useState<Frame>({ size: { width: 0, height: 0 }, camera: "start" });
  const view = viewOf(frame, world, resetFocus);
  const min = minZoom(world, frame.size);

  const move: Move = (change) => setFrame((current) => {
    if (!current.size.width) return current;
    const before = viewOf(current, world, resetFocus);
    const after = keepInReach(change(before, current.size), world, current.size);
    return sameView(before, after) ? current : { ...current, camera: after };
  });
  const zoomBy = (factor: number) => move((now, size) =>
    zoomAt(now, { x: size.width / 2, y: size.height / 2 }, now.zoom * factor, minZoom(world, size)));
  const setCamera = (camera: Frame["camera"]) => setFrame((current) => ({ ...current, camera }));

  // What is on screen now, for listeners that outlive a render.
  const shown = useRef<Shown>({ view, min, move });
  useLayoutEffect(() => { shown.current = { view, min, move }; });

  useMeasuredSize(surface, setFrame);
  useWheelZoom(surface, shown);
  useRequestedFocus(focus, world, setFrame);

  return { camera: frame.camera, view, min, shown, move, zoomBy, setCamera };
}

export type ArchitectureCamera = ReturnType<typeof useArchitectureCamera>;
