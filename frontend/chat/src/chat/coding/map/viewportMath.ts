// Pan and zoom arithmetic for ArchitectureViewport. Pure: screen point = world point * zoom + view offset.
export type Point = { x: number; y: number };
export type Size = { width: number; height: number };
export type Box = Point & Size;
export type View = Point & { zoom: number };

export const MIN_ZOOM = 0.25;
export const MAX_ZOOM = 2;
/** Below this zoom the text on a card is hard to read. */
export const READABLE_ZOOM = 0.7;
export const ZOOM_STEP = 1.25;

const EDGE = 24;
/** Room kept free for the controls below the content. */
const CONTROLS = 72;
/** Part of the world that always stays in sight. */
const KEEP = 64;
const DOT_GAP = 20;

const clamp = (value: number, min: number, max: number) => Math.min(max, Math.max(min, value));

const roomOf = (size: Size): Box => ({
  x: EDGE, y: EDGE, width: Math.max(1, size.width - 2 * EDGE), height: Math.max(1, size.height - EDGE - CONTROLS),
});

function wholeZoom(world: Size, size: Size) {
  const room = roomOf(size);
  return Math.min(1, room.width / Math.max(1, world.width), room.height / Math.max(1, world.height));
}

/** Large worlds may zoom out further, so the whole of them can always be shown. */
export const minZoom = (world: Size, size: Size) => Math.min(MIN_ZOOM, wholeZoom(world, size));

/** Centers a box, without leaving empty room beside a world that is larger than the viewport. */
export function centerOn(box: Box, world: Size, size: Size, wantedZoom: number): View {
  const room = roomOf(size);
  const zoom = clamp(Math.min(wantedZoom, room.width / box.width, room.height / box.height), minZoom(world, size), MAX_ZOOM);
  const place = (start: number, length: number, extent: number, middle: number) => (extent * zoom <= length
    ? start + (length - extent * zoom) / 2
    : clamp(start + length / 2 - middle * zoom, start + length - extent * zoom, start));
  return {
    x: place(room.x, room.width, world.width, box.x + box.width / 2),
    y: place(room.y, room.height, world.height, box.y + box.height / 2),
    zoom,
  };
}

export const fitView = (world: Size, size: Size): View =>
  centerOn({ x: 0, y: 0, ...world }, world, size, wholeZoom(world, size));

/** The whole world while it stays readable, else the focused box or the top left corner at a readable zoom. */
export function startView(world: Size, size: Size, focus?: Box | null): View {
  return wholeZoom(world, size) >= READABLE_ZOOM ? fitView(world, size)
    : centerOn(focus ?? { x: 0, y: 0, width: 0, height: 0 }, world, size, READABLE_ZOOM);
}

/** Changes the zoom while the world point below `at` moves to `to`. */
export function zoomAt(view: View, at: Point, wantedZoom: number, min: number, to: Point = at): View {
  const zoom = clamp(wantedZoom, min, MAX_ZOOM);
  const ratio = zoom / view.zoom;
  return { x: to.x - (at.x - view.x) * ratio, y: to.y - (at.y - view.y) * ratio, zoom };
}

const distance = ([a, b]: [Point, Point]) => Math.max(1, Math.hypot(a.x - b.x, a.y - b.y));
const middle = ([a, b]: [Point, Point]): Point => ({ x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 });

export const pinch = (view: View, before: [Point, Point], after: [Point, Point], min: number): View =>
  zoomAt(view, middle(before), view.zoom * distance(after) / distance(before), min, middle(after));

export function keepInReach(view: View, world: Size, size: Size): View {
  const axis = (offset: number, extent: number, length: number) => {
    const keep = Math.min(KEEP, extent * view.zoom, length / 2);
    return clamp(offset, keep - extent * view.zoom, length - keep);
  };
  return { x: axis(view.x, world.width, size.width), y: axis(view.y, world.height, size.height), zoom: view.zoom };
}

/** The smallest pan that shows a world box; the start of a box larger than the viewport wins. */
export function revealBox(view: View, box: Box, size: Size): View {
  const room = roomOf(size);
  const axis = (offset: number, start: number, extent: number, roomStart: number, length: number) => {
    const before = roomStart - (start * view.zoom + offset);
    if (before > 0) return offset + before;
    const after = roomStart + length - ((start + extent) * view.zoom + offset);
    return after < 0 ? offset + Math.max(after, before) : offset;
  };
  return {
    x: axis(view.x, box.x, box.width, room.x, room.width),
    y: axis(view.y, box.y, box.height, room.y, room.height),
    zoom: view.zoom,
  };
}

/** Zoom factor of a wheel event. A trackpad pinch arrives as small deltas with ctrlKey set. */
export function wheelFactor({ deltaY, deltaMode, ctrlKey }: Pick<WheelEvent, "deltaY" | "deltaMode" | "ctrlKey">) {
  const pixels = deltaY * (deltaMode === 1 ? 16 : deltaMode === 2 ? 100 : 1);
  return ctrlKey ? Math.exp(-clamp(pixels, -25, 25) * 0.01) : Math.exp(-clamp(pixels, -100, 100) * 0.002);
}

/** Dot spacing on screen; it doubles when zoomed out so the pattern never turns into a grey area. */
export function dotGap(zoom: number) {
  let gap = DOT_GAP * zoom;
  while (gap > 0 && gap < 14) gap *= 2;
  return gap;
}
