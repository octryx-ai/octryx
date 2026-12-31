import assert from "node:assert/strict";
import { test } from "node:test";
import { REV_A, REV_B, act, answer, buttonNamed, byTestId, click, crossRepositoryImpact, loadCodeMap, mountCodeMap,
  repository, summary, transport, words } from "./codeMapSupport.mjs";

test("a reviewed file opens its architecture first, traces outside the diff and keeps its selection in Graph", async () => {
  const requests = transport();
  const { CodeMap } = loadCodeMap(requests.module);
  const data = crossRepositoryImpact("w");
  const [client, handler] = data.paths;
  const changed = new Set([JSON.stringify([client.repository, client.revision, client.path])]);
  const { view, close } = await mountCodeMap(CodeMap, "w", {
    repositoryId: "one", before: null, after: { revision: REV_A, path: "src/api.py" }, changed,
  });
  await answer(requests.lists[0], summary("w", [repository("one"), repository("two", { revision: REV_B })]));
  await answer(requests.impacts[0], data);
  assert.equal(buttonNamed(view, "Architecture").props["aria-pressed"], true);
  const inDiff = byTestId(view, "architecture-file").filter((row) => words(row).includes("In diff"));
  assert.equal(inDiff.length, 1);
  assert.match(words(inDiff[0]), /client.py/);
  const outside = view.root.findByProps({ className: "code-map__outside" });
  assert.match(words(outside), /outside the shown diff \(2\)/);
  const select = outside.findByType("select");
  assert.equal(select.props.value, "page");
  await act(async () => select.props.onChange({ target: { value: handler.node_id } }));
  assert.match(words(byTestId(view, "code-map-chain")[0]), /Why handler is affected/);
  await click(buttonNamed(view, "Graph"));
  assert.match(words(byTestId(view, "code-map-chain")[0]), /Why handler is affected/);
  assert.equal(requests.impacts.length, 1);
  await close();
});
