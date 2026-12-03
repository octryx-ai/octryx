// An enabled model cleared for no data class says so in its row and offers to set the clearance there; a cleared or
// disabled model shows no hint.
import assert from "node:assert/strict";
import { test } from "node:test";
import { act, load, render, text } from "./renderGuardHarness.mjs";
import { readCatalog } from "../../src/admin/components/modelCatalog/modelCatalogContract.ts";

const LEVELS = ["public", "internal", "confidential", "restricted"];
const raw = (overrides) => ({
  id: "m1", catalog_key: "model-a", model_id: "model-a", display_name: "Model A",
  provider: { id: "p1", display_name: "Bundled LiteLLM", is_gateway: true, is_active: true },
  enabled: true, capabilities: { tools: true }, cleared_up_to: null, approved_data_categories: [],
  cost: {}, used_by_workspaces: 0, order_position: null, status: "needs_attention", issues: [{ code: "not_cleared" }],
  ...overrides,
});

async function row(overrides) {
  const catalog = readCatalog({ models: [raw(overrides)], providers: [], clearance_levels: LEVELS });
  const opened = [];
  const { CatalogTableRow } = load("admin/components/modelCatalog/ModelCatalogParts.tsx");
  const view = await render(CatalogTableRow, { row: catalog.models[0], catalog, categories: [], openId: null,
    setOpenId: (id) => opened.push(id) });
  return { view, opened };
}

test("an enabled model without clearance names it and opens its clearance from the row", async () => {
  const { view, opened } = await row({});
  const hint = view.root.findByProps({ "data-testid": "catalog-not-cleared" });
  assert.match(text(hint), /Not cleared: no Workspace can use it for its data yet\..*Set clearance/s);
  await act(async () => hint.findByType("button").props.onClick({ stopPropagation() {} }));
  assert.deepEqual(opened, ["m1"]);
  act(() => view.unmount());
});

test("a cleared or a disabled model shows no hint", async () => {
  for (const overrides of [{ cleared_up_to: "internal", status: "enabled", issues: [] }, { enabled: false, status: "off" }]) {
    const { view } = await row(overrides);
    assert.equal(view.root.findAllByProps({ "data-testid": "catalog-not-cleared" }).length, 0);
    act(() => view.unmount());
  }
});
