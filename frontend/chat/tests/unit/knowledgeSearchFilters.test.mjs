// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/knowledgeSearchFilters.test.mjs
// Knowledge → Search filters: only choices that change the list are offered; the chosen ones stay visible as chips.
import { offeredFilters } from "../../src/admin/components/workspaceKnowledge/search/filterOptions.ts";
import { act, assert, byTestId, hit, mountSearch, press, test, text } from "./phase20searchSupport.mjs";

const NOW = Date.parse("2026-11-06T12:00:00Z");
const values = (options) => options.map((option) => option.value);

test("a filter every hit matches is not offered; one that leaves some out is", () => {
  const same = [hit("a", { origin: { kind: "jira" }, container: "OPS" }), hit("b", { origin: { kind: "jira" }, container: "OPS" })];
  assert.deepEqual(offeredFilters(same, NOW), { kinds: [], containers: [], products: [], windows: [], any: false });
  const mixed = offeredFilters([...same, hit("c", { origin: { kind: "confluence" } })], NOW);
  assert.deepEqual(values(mixed.kinds), ["jira", "confluence"]);
  assert.deepEqual(values(mixed.containers), ["OPS"], "a single space still narrows when a hit has none");
  assert.equal(mixed.any, true);
  assert.equal(offeredFilters([], NOW).any, false);
});

test("time windows are offered only when they keep some hits and leave others out", () => {
  const hits = [hit("a", { changed_at: "2026-11-05T10:00:00Z" }), hit("b", { changed_at: "2026-10-20T10:00:00Z" })];
  assert.deepEqual(offeredFilters(hits, NOW).windows, ["7d"]);
  assert.deepEqual(offeredFilters([hit("a"), hit("b")], NOW).windows, [], "without dates there is no time filter");
});

test("chosen filters stay as chips when the panel is folded; each can be removed, and all at once", async () => {
  const evidence = [hit("a", { products: ["billing"] }), hit("b", { products: ["ledger"] }), hit("c", { products: ["ledger"] })];
  const page = await mountSearch({ search: () => ({ status: 200, body: { evidence } }) });
  const count = () => page.view.root.findAllByType("article").length;
  const chips = () => byTestId(page.view, "search-filter-chip");
  const toggle = () => byTestId(page.view, "search-filters-toggle")[0];
  page.type("credentials");
  await page.submit();
  assert.equal(byTestId(page.view, "search-active-filters").length, 0);
  await press(toggle());
  const boxes = () => byTestId(page.view, "search-filters")[0].findAllByType("input");
  act(() => boxes()[1].props.onChange());
  assert.equal(count(), 2);
  assert.equal(text(byTestId(page.view, "search-shown")[0]), "Showing 2 of 3 passages");
  await press(toggle());
  assert.equal(text(toggle()), "Filters (1)");
  assert.deepEqual(chips().map((chip) => chip.props["aria-label"]), ["Remove filter ledger"]);
  await press(chips()[0]);
  assert.equal(count(), 3);
  await press(toggle());
  act(() => boxes()[0].props.onChange());
  act(() => boxes()[1].props.onChange());
  assert.equal(chips().length, 2);
  await press(byTestId(page.view, "search-filters-clear")[0]);
  assert.equal(chips().length, 0);
  assert.equal(count(), 3);
  assert.equal(page.searches().length, 1, "filters narrow in the browser");
  act(() => page.view.unmount());
});

test("hits that cannot be narrowed show no filter control", async () => {
  const page = await mountSearch({ search: () => ({ status: 200, body: { evidence: [hit("a"), hit("b")] } }) });
  page.type("credentials");
  await page.submit();
  assert.equal(page.view.root.findAllByType("article").length, 2);
  assert.equal(byTestId(page.view, "search-filters-toggle").length, 0);
  act(() => page.view.unmount());
});
