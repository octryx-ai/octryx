import assert from "node:assert/strict";
import { test } from "node:test";
import {
  fitViewport, openingViewport, READABLE_ZOOM, startViewport,
} from "../../src/admin/components/agentsWorkflows/canvas/canvasFraming.ts";
import { listSteps, selectionWords } from "../../src/admin/components/agentsWorkflows/canvas/canvasListModel.ts";

const size = { width: 390, height: 500 };
const boxes = [{ id: "end", x: 0, y: 630 }, { id: "start", x: -20, y: -5 }];

test("the padded opening viewport stays readable even near the zoom threshold", () => {
  const view = openingViewport(boxes, "start", size, false);
  assert.ok(view.zoom >= READABLE_ZOOM);
  assert.ok(view.y - 5 * view.zoom >= 0);
  assert.ok(fitViewport(boxes, size, 0.1).zoom < READABLE_ZOOM);
  assert.equal(openingViewport([], "start", size, false), null);
  assert.equal(openingViewport(boxes, "start", { ...size, width: 0 }, false), null);
});

test("a long sideways chart opens on its real start, even when a branch is further left", () => {
  const chart = [{ id: "branch", x: -1400, y: -180 }, { id: "start", x: 840, y: 800 }, { id: "end", x: 3800, y: 0 }];
  const view = openingViewport(chart, "start", size, true);
  assert.deepEqual(view, startViewport(chart, "start", size, true));
  const startX = view.x + 840 * view.zoom;
  assert.ok(startX >= 0 && startX < 50);
  assert.ok(view.y + 800 * view.zoom > 0 && view.y + 878 * view.zoom < size.height);
});

test("the list starts with the entry, includes disconnected boxes and names loops and selected arrows", () => {
  const graph = {
    boxes: [{ id: "extra", title: "Free" }, { id: "end", title: "End" }, { id: "start", title: "Begin", family: "start" }],
    arrows: [
      { id: "a", source: "start", target: "end", edgeIds: ["e1"] },
      { id: "b", source: "end", target: "start", loop: true, edgeIds: ["e2"] },
    ],
  };
  const list = listSteps(graph);
  assert.deepEqual(list.map((step) => step.id), ["start", "end", "extra"]);
  assert.equal(list[1].ways[0].back, true);
  assert.equal(selectionWords(graph, new Set(), "e1"), "Selected arrow: Begin → End");
});

test("a direction switch does not discard unsaved layout changes", async () => {
  const { createElement } = await import("react");
  const { TestRenderer, act, loader, windowStub } = await import("./adminFlowRenderHarness.mjs");
  const { usePhasedLayout } = loader({ window: windowStub() })("admin/components/agentsWorkflows/canvas/usePhasedEditor.ts");
  const flow = {
    nodes: [{ id: "start", kind: "start", title: "Start" }, { id: "end", kind: "outcome", title: "End" }],
    edges: [{ id: "e", source: "start", target: "end", kind: "next" }],
  };
  const folded = new Set();
  let layout;
  let view;
  function Probe() {
    layout = usePhasedLayout(flow, folded);
    return null;
  }
  act(() => { view = TestRenderer.create(createElement(Probe)); });
  act(() => layout.onMove([["end", { x: 515, y: 775 }]]));
  assert.ok(layout.unsavedLayout);
  act(() => layout.setChosenDirection("lr"));
  assert.ok(layout.unsavedLayout);
  assert.equal(layout.positions.get("end").x, 515);
  act(() => layout.setPositions(layout.saved));
  assert.equal(layout.unsavedLayout, false);
  act(() => view.unmount());
});
