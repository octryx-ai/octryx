// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/repositoryNames.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";

import { labelOf, repositoryLabels } from "../../src/chat/coding/map/repositoryNames.ts";
import { buildSystem, searchPlaces } from "../../src/chat/coding/map/systemMapModel.ts";
import { answer, loadCodeMap, mountCodeMap, repository, summary, transport, words } from "./codeMapSupport.mjs";

const PREFIX = "acme-group-customer-platform-";
const shorts = (...names) => {
  const labels = repositoryLabels(names.map((name, index) => ({ id: `id-${index}`, name })));
  return names.map((_, index) => labelOf(labels, `id-${index}`).short);
};

test("names with the same long prefix get their shortest unique ending and keep the full name", () => {
  assert.deepEqual(shorts(`${PREFIX}billing-api`, `${PREFIX}orders-api`, `${PREFIX}web`), ["billing-api", "orders-api", "web"]);
  assert.equal(labelOf(repositoryLabels([{ id: "a", name: `${PREFIX}api` }, { id: "b", name: `${PREFIX}web` }]), "a").full, `${PREFIX}api`);
  assert.deepEqual(shorts("web-name", "api-name"), ["web-name", "api-name"]);
  assert.deepEqual(shorts("api", "my-api"), ["api", "my-api"]);
  assert.deepEqual(shorts("service-1", "service-2"), ["service-1", "service-2"], "a bare number is no label");
  assert.deepEqual(shorts(`${PREFIX}api`), [`${PREFIX}api`], "a single repository has nothing to be told apart from");
});

test("long endings are cut in the middle, and equal names start with their identifier", () => {
  const cut = shorts(...["billing", "orders"].flatMap((name) => [`${name}-integration-service-backend`, `x${name}-integration-service-frontend`]));
  assert.equal(new Set(cut).size, 4);
  const labels = repositoryLabels([{ id: "11111111-a", name: `${PREFIX}api` }, { id: "11111111-b", name: `${PREFIX}api` }, { id: "c", name: `${PREFIX}web` }]);
  assert.deepEqual([...labels.values()].map((label) => label.short), ["11111111-a · api", "11111111-b · api", "web"]);
  assert.equal(labels.get("11111111-a").full, `${PREFIX}api (11111111-a)`);
  assert.deepEqual(labelOf(labels, "unknown"), { short: "unknown", full: "unknown" });
});

test("map places carry both names, and the search still finds the full one", () => {
  const repositories = ["api", "web"].map((name) => ({ id: name, name: PREFIX + name, revision: "r", state: "ready" }));
  const files = repositories.map(({ id }) => ({ id: `${id}-file`, repository: id, revision: "r", path: "x.ts" }));
  const model = buildSystem({ workspace_id: "w", status: "ready", limits_reached: [], repositories, files, links: [] });
  assert.deepEqual(model.root.children.map((place) => [place.label, place.name]).sort(), [["api", `${PREFIX}api`], ["web", `${PREFIX}web`]]);
  assert.equal(searchPlaces(model, `${PREFIX}web`)[0].repository, "web");
});

test("the repository choice shows the short label and names the checkbox with the full one", async () => {
  const requests = transport();
  const { CodeMap } = loadCodeMap(requests.module);
  const { view, close } = await mountCodeMap(CodeMap, "w");
  await answer(requests.lists[0], summary("w", ["api", "web"].map((name) => repository(name, { name: PREFIX + name }))));
  const choices = view.root.findAllByProps({ className: "code-map__repository-text" });
  assert.deepEqual(choices.map((item) => words(item.findByType("strong"))), ["api", "web"]);
  assert.equal(choices[0].findByType("strong").props["aria-hidden"], "true");
  assert.ok(words(choices[0]).includes(`${PREFIX}api`));
  assert.deepEqual(view.root.findAllByType("select")[0].findAllByType("option").map(words), [`api · ${PREFIX}api`, `web · ${PREFIX}web`]);
  await close();
});

test("a host prefix does not reduce a compound repository name to a file type", () => {
  assert.deepEqual(shorts("host/team/product-service-config", "host/team/product-web-client"), ["service-config", "web-client"]);
});
