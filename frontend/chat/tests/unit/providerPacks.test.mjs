// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/providerPacks.test.mjs
//
// OCTRYX_PROVIDERS selects the UI provider packs of a build. The registries in src/ list every pack; a selection
// imports the selected ones only, and nothing outside the packs imports their code.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import {
  knownProviders, packKeys, providerPacks, REGISTRIES, registrySource, selectProviders,
} from "../../scripts/providerPacks.ts";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const imports = (source) => [...source.matchAll(/^import (?!type).* from "\.\/([^/]+)\//gm)].map((match) => match[1]);

test("all, none and a list select packs; an unknown or empty key stops the build", () => {
  const known = ["jira", "github", "ldap"];
  assert.equal(selectProviders(undefined, known), null);
  assert.equal(selectProviders("all", known), null);
  assert.deepEqual(selectProviders("none", known), []);
  assert.deepEqual(selectProviders("jira, ldap,jira", known), ["jira", "ldap"]);
  for (const value of ["", "jira,", "jirra", "all,jira", "none,jira"]) {
    assert.throws(() => selectProviders(value, known), /unknown provider/, value);
  }
});

test("the registries in src/ list every pack, so a full build and the unit tests have all of them", () => {
  for (const registry of REGISTRIES) {
    const listed = imports(fs.readFileSync(path.join(ROOT, registry.file), "utf8"));
    assert.deepEqual(listed.sort(), packKeys(ROOT, registry), registry.file);
  }
});

test("a selection imports only its packs, and none imports nothing", () => {
  for (const registry of REGISTRIES) {
    assert.deepEqual(imports(registrySource(ROOT, registry, [])), []);
    assert.match(registrySource(ROOT, registry, []), new RegExp(`export const ${registry.exportName} = \\[\\];`));
    const expected = packKeys(ROOT, registry).filter((key) => key === "jira");
    assert.deepEqual(imports(registrySource(ROOT, registry, ["jira", "ldap"])), expected);
  }
});

test("the plugin discovers full builds and rejects direct imports of excluded packs", () => {
  const registry = REGISTRIES.find((item) => item.exportName === "providerLimits");
  const file = path.join(ROOT, registry.file);
  assert.deepEqual(imports(providerPacks(ROOT, undefined).load(file)), packKeys(ROOT, registry));
  const none = providerPacks(ROOT, "none");
  assert.throws(() => none.load(path.join(ROOT, "src/providers/jira/brand.tsx?import")), /excluded provider/);
  assert.throws(() => none.load(path.join(ROOT, "src/admin/providers/jira/ui.tsx")), /excluded provider/);
  for (const registry of REGISTRIES) {
    for (const key of packKeys(ROOT, registry)) {
      const entry = path.join(ROOT, registry.root, key, registry.entry);
      assert.throws(() => none.load(entry), /excluded provider/, entry);
    }
  }
  const some = providerPacks(ROOT, "github");
  assert.deepEqual(imports(some.load(file)), ["github"]);
  assert.equal(some.load(path.join(ROOT, "src/providers/types.ts")), null);
});

test("every provider the backend can install is a valid selection here", (t) => {
  const backend = path.join(ROOT, "../../backend/app/connector_packs");
  if (!fs.existsSync(backend)) return t.skip("the backend is not checked out");
  const keys = fs.readdirSync(backend).filter((key) => fs.existsSync(path.join(backend, key, "__init__.py")));
  assert.deepEqual(knownProviders(ROOT), keys.sort());
  const withUi = new Set(REGISTRIES.flatMap((registry) => packKeys(ROOT, registry)));
  assert.deepEqual([...withUi].filter((key) => !keys.includes(key)), []);
});

test("core admin files import no provider form, model or action directly", () => {
  const core = [
    "hooks/connectorSaveBody.ts", "hooks/useAdminConnectorCoreActions.ts",
    "components/connectorsTab/ConfiguredConnectorCard.tsx", "components/connectorsTab/ConfiguredConnectorActions.tsx",
    "components/namedConnections/useNamedConnections.ts", "components/namedConnections/NamedConnectionEditor.tsx",
    "components/projectsTab/ProjectConnectorAccessParts.tsx", "components/projectsTab/WorkspaceConnectorConnection.tsx",
    "components/projectsTab/WorkspaceOwnConnectionForm.tsx", "components/projectsTab/workspaceConnectionActions.ts",
    "components/projectsTab/workspaceConnectionModel.ts",
  ];
  for (const file of core) {
    const source = fs.readFileSync(path.join(ROOT, "src/admin", file), "utf8");
    assert.doesNotMatch(source, /from "[^"]*\/(atlassian|jira|confluence|serviceNow|github|NamedServiceNow|ConfiguredConnectorGithub)[^"/]*"/i, file);
  }
});

test("a new pack participates in builds and typed registries without editing the host", async () => {
  const { typedRegistry } = await import("../../scripts/syncProviderRegistries.mjs");
  const { tmpdir } = await import("node:os");
  const dir = fs.mkdtempSync(path.join(tmpdir(), "ui-pack-test-"));
  try {
    const registry = REGISTRIES.find((entry) => entry.exportName === "providerLimits");
    for (const { root } of REGISTRIES) fs.mkdirSync(path.join(dir, root), { recursive: true });
    const folder = path.join(dir, registry.root, "new_source");
    fs.mkdirSync(folder, { recursive: true });
    fs.writeFileSync(path.join(folder, registry.entry), "export default { key: 'new_source' };");
    const typed = typedRegistry(dir, registry, fs.readFileSync(path.join(ROOT, registry.file), "utf8"));
    assert.deepEqual(imports(typed), ["new_source"]);
    assert.match(typed, /providerLimits: ProviderLimits\[\]/);
    assert.deepEqual(imports(providerPacks(dir, "all").load(path.join(dir, registry.file))), ["new_source"]);
    assert.deepEqual(imports(providerPacks(dir, "none").load(path.join(dir, registry.file))), []);
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});
