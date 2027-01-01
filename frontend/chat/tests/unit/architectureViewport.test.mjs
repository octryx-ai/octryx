import assert from "node:assert/strict";
import { test } from "node:test";

import {
  centerOn, dotGap, fitView, keepInReach, MAX_ZOOM, MIN_ZOOM, minZoom, pinch, READABLE_ZOOM, revealBox, startView, wheelFactor, zoomAt,
} from "../../src/chat/coding/map/viewportMath.ts";

const size = { width: 800, height: 600 };
const large = { width: 4000, height: 3000 };
const near = (actual, expected) => assert.ok(Math.abs(actual - expected) < 1e-6, `${actual} is not ${expected}`);
const toWorld = (view, point) => ({ x: (point.x - view.x) / view.zoom, y: (point.y - view.y) / view.zoom });
const toScreen = (view, box) => ({ left: box.x * view.zoom + view.x, top: box.y * view.zoom + view.y,
  right: (box.x + box.width) * view.zoom + view.x, bottom: (box.y + box.height) * view.zoom + view.y });
const assertInside = (view, box, frame = size) => {
  const { left, top, right, bottom } = toScreen(view, box);
  assert.ok(left >= 0 && top >= 0 && right <= frame.width && bottom <= frame.height, JSON.stringify({ left, top, right, bottom }));
};

test("fit shows the whole world, even one that needs less than the usual smallest zoom", () => {
  for (const world of [{ width: 300, height: 200 }, large, { width: 40000, height: 500 }]) {
    const view = fitView(world, size);
    assertInside(view, { x: 0, y: 0, ...world });
    assert.ok(view.zoom <= 1 && view.zoom >= minZoom(world, size));
  }
  assert.ok(minZoom({ width: 40000, height: 500 }, size) < MIN_ZOOM);
});

test("the start stays readable: a small world is fitted, a large one opens at its focus or its top left corner", () => {
  const small = { width: 300, height: 200 };
  assert.deepEqual(startView(small, size), fitView(small, size));
  const corner = startView(large, size);
  assert.equal(corner.zoom, READABLE_ZOOM);
  assertInside(corner, { x: 0, y: 0, width: 100, height: 60 });
  const focus = { x: 2000, y: 1500, width: 200, height: 80 };
  assertInside(startView(large, size, focus), focus);
  const phone = { width: 320, height: 400 };
  assert.equal(startView(large, phone, focus).zoom, READABLE_ZOOM);
  assertInside(startView(large, phone, focus), focus, phone);
});

test("centering zooms out for a box larger than the viewport", () => {
  const box = { x: 500, y: 500, width: 1500, height: 300 };
  const view = centerOn(box, large, size, 1);
  assert.ok(view.zoom < 1);
  assertInside(view, box);
});

test("zooming keeps the world point below the pointer and respects the limits", () => {
  const view = { x: -120, y: 40, zoom: 0.8 };
  const pointer = { x: 333, y: 222 };
  const zoomed = zoomAt(view, pointer, 1.3, MIN_ZOOM);
  near(toWorld(zoomed, pointer).x, toWorld(view, pointer).x);
  near(toWorld(zoomed, pointer).y, toWorld(view, pointer).y);
  assert.equal(zoomAt(view, pointer, 99, MIN_ZOOM).zoom, MAX_ZOOM);
  assert.equal(zoomAt(view, pointer, 0.001, MIN_ZOOM).zoom, MIN_ZOOM);
});

test("a pinch scales with the finger distance and follows the middle of the fingers", () => {
  const view = { x: 10, y: 20, zoom: 0.5 };
  const next = pinch(view, [{ x: 100, y: 100 }, { x: 200, y: 100 }], [{ x: 100, y: 140 }, { x: 300, y: 140 }], MIN_ZOOM);
  near(next.zoom, 1);
  near(toWorld(next, { x: 200, y: 140 }).x, toWorld(view, { x: 150, y: 100 }).x);
  near(toWorld(next, { x: 200, y: 140 }).y, toWorld(view, { x: 150, y: 100 }).y);
  const together = [{ x: 5, y: 5 }, { x: 5, y: 5 }];
  assert.ok(Number.isFinite(pinch(view, together, together, MIN_ZOOM).zoom));
});

test("panning cannot lose the world", () => {
  for (const offset of [-1e6, 1e6]) {
    const { left, top, right, bottom } = toScreen(keepInReach({ x: offset, y: offset, zoom: 1 }, large, size), { x: 0, y: 0, ...large });
    assert.ok(left < size.width && right > 0 && top < size.height && bottom > 0);
  }
  const view = { x: -500, y: -300, zoom: 1 };
  assert.deepEqual(keepInReach(view, large, size), view);
});

test("revealing moves only as far as needed and shows the start of an oversized box", () => {
  const view = { x: 0, y: 0, zoom: 1 };
  assert.deepEqual(revealBox(view, { x: 100, y: 100, width: 200, height: 80 }, size), view);
  for (const box of [{ x: 1500, y: 1200, width: 200, height: 80 }, { x: -400, y: -300, width: 200, height: 80 }]) {
    const next = revealBox(view, box, size);
    assert.equal(next.zoom, 1);
    assertInside(next, box);
  }
  const wide = { x: 1000, y: 100, width: 2000, height: 80 };
  const { left } = toScreen(revealBox(view, wide, size), wide);
  assert.ok(left >= 0 && left < 100);
});

test("wheel steps have a direction, a limit and the same size in lines and pixels", () => {
  const wheel = (deltaY, extra = {}) => wheelFactor({ deltaY, deltaMode: 0, ctrlKey: false, ...extra });
  assert.ok(wheel(-50) > 1 && wheel(50) < 1);
  near(wheel(-50) * wheel(50), 1);
  assert.equal(wheel(3, { deltaMode: 1 }), wheel(48));
  assert.equal(wheel(5000), wheel(100));
  assert.ok(wheel(-5, { ctrlKey: true }) > wheel(-5));
});

test("dots keep a visible distance at every zoom", () => {
  for (const zoom of [0.02, MIN_ZOOM, 0.7, 1, MAX_ZOOM]) assert.ok(dotGap(zoom) >= 14 && dotGap(zoom) <= 40);
});
