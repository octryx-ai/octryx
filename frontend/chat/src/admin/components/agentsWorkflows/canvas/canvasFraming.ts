// Where the chart's view stands: the whole chart when it stays readable, else its start at a readable zoom. Pure, from
// the boxes' own positions, so a box that is not measured yet counts too.
import { BOX_HEIGHT, BOX_WIDTH, type Point } from "./phasedGraphTypes";

export type FrameBox = Point & { id: string; height?: number };
export type CanvasSize = { width: number; height: number };
export type CanvasViewport = { x: number; y: number; zoom: number };
type Bounds = { minX: number; maxX: number; minY: number; maxY: number };

// Below this zoom the text in a box can no longer be read.
export const READABLE_ZOOM = 0.6;
const START_ZOOM = 0.85;
const NARROW_WIDTH = 600;
const START_GAP = 24;

/** The room the chart takes, with space for the loops drawn beside the boxes. */
export function chartBounds(boxes: FrameBox[]): Bounds | null {
  if (!boxes.length) return null;
  return {
    minX: Math.min(...boxes.map((box) => box.x)) - 140,
    maxX: Math.max(...boxes.map((box) => box.x)) + BOX_WIDTH + 60,
    minY: Math.min(...boxes.map((box) => box.y)) - 30,
    maxY: Math.max(...boxes.map((box) => box.y + (box.height ?? BOX_HEIGHT))) + 40,
  };
}

const hasRoom = (size: CanvasSize) => size.width > 0 && size.height > 0;

function wholeZoom(bounds: Bounds, size: CanvasSize): number {
  return 0.92 * Math.min(size.width / (bounds.maxX - bounds.minX), size.height / (bounds.maxY - bounds.minY), 1);
}

export function fitsReadably(boxes: FrameBox[], size: CanvasSize): boolean {
  const bounds = chartBounds(boxes);
  return Boolean(bounds) && hasRoom(size) && wholeZoom(bounds!, size) >= READABLE_ZOOM;
}

function wholeChart(bounds: Bounds, size: CanvasSize, minZoom: number): CanvasViewport {
  const zoom = Math.max(minZoom, wholeZoom(bounds, size));
  return {
    x: (size.width - (bounds.maxX - bounds.minX) * zoom) / 2 - bounds.minX * zoom,
    y: (size.height - (bounds.maxY - bounds.minY) * zoom) / 2 - bounds.minY * zoom,
    zoom,
  };
}

// One axis: centred when the chart fits it; else `wanted`, held so the view never runs past the chart's edge.
function axisOffset(room: number, min: number, max: number, zoom: number, wanted: number): number {
  if ((max - min) * zoom <= room) return (room - (max - min) * zoom) / 2 - min * zoom;
  return Math.min(-min * zoom, Math.max(room - max * zoom, wanted));
}

function atStart(boxes: FrameBox[], bounds: Bounds, startId: string | undefined, size: CanvasSize, lr: boolean): CanvasViewport {
  const start = boxes.find((box) => box.id === startId)
    ?? boxes.reduce((first, box) => ((lr ? box.x < first.x : box.y < first.y) ? box : first));
  const across = size.width < NARROW_WIDTH ? (size.width - 32) / BOX_WIDTH
    : lr ? size.height / (bounds.maxY - bounds.minY) : size.width / (bounds.maxX - bounds.minX);
  const zoom = Math.max(READABLE_ZOOM, Math.min(START_ZOOM, across));
  const centreX = size.width / 2 - (start.x + BOX_WIDTH / 2) * zoom;
  const centreY = size.height / 2 - (start.y + (start.height ?? BOX_HEIGHT) / 2) * zoom;
  return {
    x: axisOffset(size.width, bounds.minX, bounds.maxX, zoom, lr ? START_GAP - start.x * zoom : centreX),
    y: axisOffset(size.height, bounds.minY, bounds.maxY, zoom, lr ? centreY : START_GAP - start.y * zoom),
    zoom,
  };
}

/** The view a chart opens with; null while there is nothing to frame. */
export function openingViewport(boxes: FrameBox[], startId: string | undefined, size: CanvasSize, lr: boolean): CanvasViewport | null {
  const bounds = chartBounds(boxes);
  if (!bounds || !hasRoom(size)) return null;
  return fitsReadably(boxes, size) ? wholeChart(bounds, size, 0) : atStart(boxes, bounds, startId, size, lr);
}

/** The whole chart however small it gets ("Fit view"). */
export function fitViewport(boxes: FrameBox[], size: CanvasSize, minZoom: number): CanvasViewport | null {
  const bounds = chartBounds(boxes);
  return bounds && hasRoom(size) ? wholeChart(bounds, size, minZoom) : null;
}

/** The chart's start at a readable zoom ("Go to start"), also when the whole chart would fit. */
export function startViewport(boxes: FrameBox[], startId: string | undefined, size: CanvasSize, lr: boolean): CanvasViewport | null {
  const bounds = chartBounds(boxes);
  return bounds && hasRoom(size) ? atStart(boxes, bounds, startId, size, lr) : null;
}
