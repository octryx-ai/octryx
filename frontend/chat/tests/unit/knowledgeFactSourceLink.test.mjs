// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/knowledgeFactSourceLink.test.mjs
// A fact without a website links to its captured original, in every list that shows change facts.
import { act, assert, button, byTestId, createElement, fact, hit, load, mountSearch, press, test, TestRenderer, text, tick } from "./phase20searchSupport.mjs";

const ORIGIN = "http://localhost";
const ORIGINAL = "/api/v1/workspaces/w1/knowledge/sources/s1/revisions/r1/original";
const WEBSITE = "https://docs.example.test/guide";
const { factSourceLink } = load("features/workspaceKnowledge/factSourceLink.ts");
const resolve = (source_url, original_url) => {
  const link = factSourceLink({ source_url, original_url }, ORIGIN);
  return link && { ...link };
};

const CASES = [
  { name: "captured original", extra: { original_url: ORIGINAL }, href: ORIGIN + ORIGINAL, captured: true },
  { name: "website first", extra: { source_url: WEBSITE, original_url: ORIGINAL }, href: WEBSITE, captured: false },
  { name: "unsafe website", extra: { source_url: "javascript:alert(1)", original_url: ORIGINAL }, href: ORIGIN + ORIGINAL, captured: true },
  { name: "unsafe addresses", extra: { source_url: "javascript:alert(1)", original_url: "javascript:alert(2)" }, href: null },
  { name: "no address", extra: {}, href: null },
];

function assertSource(root, { name, href, captured }) {
  const links = root.findAll((node) => node.type === "a" && /Guide/.test(text(node)));
  assert.match(text(root), /Guide/, `${name}: the title stays readable`);
  assert.deepEqual(links.map((node) => node.props.href), href ? [href] : [], name);
  assert.equal(/captured original/.test(text(root)), Boolean(captured), `${name}: only a captured file is named as one`);
  if (href) assert.equal(links[0].props.rel, "noopener noreferrer");
}

async function render(element) {
  let view;
  await act(async () => { view = TestRenderer.create(element); });
  return view;
}

test("only the server's own original route is accepted as a captured original", () => {
  assert.deepEqual(resolve(null, ORIGINAL), { href: ORIGIN + ORIGINAL, captured: true });
  assert.deepEqual(resolve(WEBSITE, ORIGINAL), { href: WEBSITE, captured: false });
  for (const address of [null, undefined, "", "javascript:alert(1)", `https://other.test${ORIGINAL}`, `//other.test${ORIGINAL}`,
    ORIGINAL.replace("/original", "/view"), `${ORIGINAL}?token=x`, "/chat"]) {
    assert.equal(resolve(null, address), null, String(address));
  }
});

test("the Explore source links to the captured original when there is no website", async () => {
  const { RelationshipSource } = load("chat/knowledge/explore/RelationshipSource.tsx");
  for (const entry of CASES) {
    const view = await render(createElement(RelationshipSource, { fact: fact("Billing", "Ledger", entry.extra) }));
    assertSource(view.root, entry);
    act(() => view.unmount());
  }
});

test("the version comparison links to the captured original when there is no website", async () => {
  const { KnowledgeChangesResult } = load("admin/components/workspaceKnowledge/KnowledgeChangesResult.tsx");
  for (const entry of CASES) {
    const answer = { asked: { product: "billing", from: "1.0", to: "2.0", query: "" },
      result: { state: "ok", versions: ["2.0"], episodes: 1, facts: [fact("Billing", "Ledger", entry.extra)] } };
    const view = await render(createElement(KnowledgeChangesResult, { answer, busy: false, extractable: true, requested: false, onExtract() {} }));
    assertSource(view.root, entry);
    act(() => view.unmount());
  }
});

test("related entities link to the captured original when there is no website", async () => {
  for (const entry of CASES) {
    const page = await mountSearch({
      search: () => ({ status: 200, body: { evidence: [hit("a", { products: ["billing"], version: "2.0" })] } }),
      changes: () => ({ status: 200, body: { state: "ok", versions: [], episodes: 1, facts: [fact("Billing", "Ledger", entry.extra)] } }),
    });
    page.type("credentials");
    await page.submit();
    await press(button(page.view, "Look up entities in billing 2.0"));
    await tick();
    const items = byTestId(page.view, "search-entities")[0].findAllByType("li");
    assert.equal(items.length, 2);
    for (const item of items) assertSource(item, entry);
    act(() => page.view.unmount());
  }
});
