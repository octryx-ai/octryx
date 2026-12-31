// The phased canvas's framing: the opening view, the view after the set of boxes, the direction or the folding changes,
// a new box brought into view, and what the canvas controls do.
import { useCallback, useEffect, useRef, useState } from "react";
import type { MutableRefObject } from "react";
import type { useReactFlow } from "@xyflow/react";
import { fitsReadably, fitViewport, openingViewport, startViewport, type CanvasViewport, type FrameBox } from "./canvasFraming";
import { BOX_HEIGHT, BOX_WIDTH, type GraphBox, type PhasedGraph, type Point } from "./phasedGraphTypes";
import { type GraphLayout } from "./phasedGraphLayout";
import type { CanvasEditing } from "./phasedCanvasTypes";

type PhasedCanvasFramingInput = {
  graph: PhasedGraph;
  layout: GraphLayout;
  positions: Map<string, Point>;
  drawn: GraphBox[];
  folded: ReadonlySet<string>;
  heights: Map<string, number>;
  width: number;
  height: number;
  minZoom: number;
  editing: boolean;
  lr: boolean;
  edit?: CanvasEditing;
  view: Pick<ReturnType<typeof useReactFlow>, "setViewport" | "setCenter" | "getZoom">;
};

export function usePhasedCanvasFraming({
  graph, layout, positions, drawn, folded, heights, width, height, minZoom, editing, lr, edit, view,
}: PhasedCanvasFramingInput) {
  const { setViewport, setCenter, getZoom } = view;
  const [ready, setReady] = useState(false);
  // The person panned or zoomed since the last framing: a resized canvas (a panel opens) then keeps their view.
  const moved = useRef(false);
  const framedShape = useRef<string | null>(null);
  const arrangement = `${layout.direction}|${[...folded].sort().join("|")}`;
  const shape = `${arrangement}|${graph.boxes.map((box) => box.id).join("|")}`;
  const boxesRef = useRef<FrameBox[]>([]);
  boxesRef.current = drawn.flatMap((box) => {
    const point = positions.get(box.id);
    return point ? [{ id: box.id, x: point.x, y: point.y, height: heights.get(box.id) }] : [];
  });
  const startId = drawn.find((box) => box.family === "start")?.id;
  // The boxes' positions arrive one render after the boxes themselves: frame once every box has one.
  const placed = graph.boxes.every((box) => positions.has(box.id));

  const show = useCallback((next: CanvasViewport | null) => {
    if (next) void setViewport(next);
  }, [setViewport]);
  const frame = useCallback(() => {
    const boxes = boxesRef.current;
    const size = { width, height };
    if (!boxes.length || !width || !height) return;
    const before = framedShape.current;
    if (before === shape && moved.current) return;
    // While editing, a long chart keeps its view when a box comes or goes (`edit.focus` brings a new one into view);
    // another direction or folding moves every box, so the old view would show an empty place.
    const sameArrangement = before !== null && before.startsWith(`${arrangement}|`);
    framedShape.current = shape;
    if (editing && sameArrangement && !fitsReadably(boxes, size)) return;
    moved.current = false;
    show(openingViewport(boxes, startId, size, lr));
  }, [arrangement, shape, startId, width, height, editing, lr, show]);
  useEffect(() => {
    if (!ready || !placed) return undefined;
    const timer = window.setTimeout(frame, 30);
    return () => window.clearTimeout(timer);
  }, [ready, placed, frame]);

  const showBox = useCallback((id: string) => {
    const box = boxesRef.current.find((item) => item.id === id);
    if (!box) return;
    moved.current = true;
    void setCenter(box.x + BOX_WIDTH / 2, box.y + (box.height ?? BOX_HEIGHT) / 2, { zoom: Math.max(getZoom(), 0.7) });
  }, [setCenter, getZoom]);
  useFocusedBox({ focus: edit?.focus, ready, showBox, moved, boxesRef, width, height });
  const controls = useFramingControls({ show, moved, boxesRef, startId, width, height, minZoom, lr });

  return { setReady, showBox, ...controls };
}

type FramedCanvas = {
  moved: MutableRefObject<boolean>;
  boxesRef: MutableRefObject<FrameBox[]>;
  width: number;
  height: number;
};

// Brings the box an edit asks for into view.
function useFocusedBox({ focus, ready, showBox, moved, boxesRef, width, height }: FramedCanvas & {
  focus: CanvasEditing["focus"] | undefined;
  ready: boolean;
  showBox: (id: string) => void;
}) {
  // Each request is served once: a canvas resized later must not jump back to the box.
  const served = useRef<number | null>(null);
  useEffect(() => {
    if (!focus || !ready || served.current === focus.nonce) return undefined;
    const timer = window.setTimeout(() => {
      served.current = focus.nonce;
      // A readable chart nobody moved is framed whole (`frame`): the box is in view already.
      if (!moved.current && fitsReadably(boxesRef.current, { width, height })) return;
      showBox(focus.id);
    }, 60);
    return () => window.clearTimeout(timer);
  }, [focus, ready, showBox, moved, boxesRef, width, height]);
}

// What the canvas controls do, and the mark a manual pan or zoom leaves.
function useFramingControls({ show, moved, boxesRef, startId, width, height, minZoom, lr }: FramedCanvas & {
  show: (next: CanvasViewport | null) => void;
  startId: string | undefined;
  minZoom: number;
  lr: boolean;
}) {
  const fitAll = useCallback(() => {
    moved.current = false;
    show(fitViewport(boxesRef.current, { width, height }, minZoom));
  }, [show, moved, boxesRef, width, height, minZoom]);
  const goToStart = useCallback(() => {
    moved.current = true;
    show(startViewport(boxesRef.current, startId, { width, height }, lr));
  }, [show, moved, boxesRef, startId, width, height, lr]);
  const markMoved = useCallback(() => { moved.current = true; }, [moved]);

  return { fitAll, goToStart, markMoved };
}
