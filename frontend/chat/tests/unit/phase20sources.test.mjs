import { assert, fs, test, createElement, act, byTestId, text, tick, all, createAsync, includesAll, noop, plain, loadStubbed, button, stageOfRevision, stageOfUpload, uploadSteps, memoryRows, packageReadiness, sortPackages, bindNote, inertReason, PANELS, alerts, press, submit, type, SOURCE, mountDocuments, uploadForm, pick, doc, pkg, binding, inert, memory } from "./phase20sourcesSupport.mjs";

// ---- Documents and upload ------------------------------------------------------------------------

test("only an indexed revision counts as searchable", () => {
  assert.equal(stageOfUpload({ projection: "parsing", span_count: 0 }), "processing");
  assert.equal(stageOfUpload({ projection: "pending", span_count: 4 }), "processed");
  assert.equal(stageOfRevision({ state: "registered", span_count: 0 }), "processing");
  assert.equal(stageOfRevision({ state: "registered", span_count: 4 }), "processed");
  assert.equal(stageOfRevision({ state: "projected", span_count: 4 }), "indexed");
  assert.equal(stageOfRevision({ state: "tombstoned", span_count: 4 }), "not_current");
  assert.deepEqual(uploadSteps("processed").map((step) => step.state), ["done", "done", "current"]);
  assert.deepEqual(uploadSteps("indexed").map((step) => step.state), ["done", "done", "done"]);
});

test("an uploaded document is followed from the dialog to its marked row, searchable only once indexed", async () => {
  const { view, revision, timers } = await mountDocuments();
  await press(view, "Add document");
  pick(view, "guide.txt");
  await submit(uploadForm(view));
  includesAll(text(view.root), ["Revision 2 uploaded.", "not searchable yet"]);
  assert.doesNotMatch(text(view.root), /Searchable/);
  assert.equal(button(view, "Upload document").props.disabled, true, "the accepted file is not sent twice");
  await press(view, "Done");
  assert.equal(view.root.findAll((node) => node.props.role === "dialog").length, 0);
  const row = () => view.root.find((node) => node.type === "tr" && node.props["data-row-key"] === "s1");
  assert.equal(row().props["aria-selected"], true);
  assert.match(text(row()), /Processing/);
  Object.assign(revision, { state: "projected", span_count: 3 });
  await act(async () => { timers.at(-1)(); });
  await tick();
  assert.match(text(row()), /Searchable/);
  assert.match(text(byTestId(view, "knowledge-upload-notice")[0]), /is searchable/);
  await press(view, "Dismiss");
  assert.equal(byTestId(view, "knowledge-upload-notice").length, 0);
  act(() => view.unmount());
});

test("identical bytes say that no new revision exists; a refused upload keeps the entries", async () => {
  const same = await mountDocuments({ upload: async () => ({ source_id: "s1", revision_id: "r2", revision_ordinal: 2, span_count: 3, created: false, projection: "pending" }) });
  await press(same.view, "Add document");
  pick(same.view, "guide.txt");
  await submit(uploadForm(same.view));
  assert.match(text(same.view.root), /no new revision was created/);
  assert.doesNotMatch(text(same.view.root), /Revision 2 uploaded/);
  act(() => same.view.unmount());

  const refused = await mountDocuments({ upload: async () => { throw new Error("The parser refused this file."); } });
  await press(refused.view, "Add document");
  pick(refused.view, "guide.txt");
  const title = () => uploadForm(refused.view).findAll((node) => node.type === "input" && node.props.maxLength === 300)[0];
  type(title(), "My guide");
  await submit(uploadForm(refused.view));
  assert.match(alerts(refused.view).join(" "), /The parser refused this file\./);
  assert.equal(title().props.value, "My guide");
  assert.equal(button(refused.view, "Upload document").props.disabled, false);
  act(() => refused.view.unmount());
});

test("Documents says what still waits for the index and filters the loaded rows by origin", async () => {
  const synced = { ...SOURCE, source_id: "s2", display_title: "Runbook", origin: { type: "connector", connector_kind: "confluence" } };
  const { view } = await mountDocuments({ sourcePage: async () => ({ sources: [SOURCE, synced], next_cursor: null,
    projection_backlog: { pending: 2, dead_letter: 1 } }) });
  includesAll(text(byTestId(view, "knowledge-indexing-summary")[0]), ["2 indexing jobs are waiting", "1 indexing job failed"]);
  const origin = byTestId(view, "knowledge-origin-filter")[0];
  type(origin, "From Confluence");
  const keys = view.root.findAll((node) => node.type === "tr" && node.props["data-row-key"]).map((node) => node.props["data-row-key"]);
  assert.deepEqual(keys, ["s2"]);
  act(() => view.unmount());
});

test("packages with open reviews come first; only accepted sources are announced for ingestion", () => {
  const sorted = sortPackages([pkg("done", [doc("a", "ingested")]), pkg("open", [doc("b", "proposed")])]);
  assert.deepEqual(sorted.map((item) => item.id), ["open", "done"]);
  const mixed = packageReadiness(pkg("p", [doc("a", "accepted"), doc("b", "proposed"), doc("c", "proposed", "unknown")]));
  assert.equal(mixed.canApprove, true);
  assert.match(mixed.text, /1 accepted source will be ingested/);
  assert.match(mixed.text, /2 proposed sources stay out/);
  assert.equal(packageReadiness(pkg("p", [doc("b", "proposed")])).canApprove, false);
});

test("failed research keeps topic, product and versions and never approves anything", async () => {
  const approved = [];
  const api = { packages: async () => ({ packages: [pkg("one", [doc("b", "proposed")]), pkg("two", [], "ingested")] }),
    researchPackage: async () => { throw new Error("Search is not configured."); }, approvePackage: async (...args) => { approved.push(args); } };
  const { KnowledgePackagesPanel } = loadStubbed(`${PANELS}/KnowledgePackagesPanel.tsx`, [], {},
    { "/workspaceKnowledgeApi": { workspaceKnowledgeApi: api, webSearchApi: {} } });
  const view = await createAsync(createElement(KnowledgePackagesPanel, { workspaceId: "w1" }));
  const inputs = () => all(view, "form")[0].findAll((node) => node.type === "input");
  ["Upgrade", "demo", "1.0, 2.0"].forEach((value, index) => type(inputs()[index], value));
  await submit(all(view, "form")[0]);
  assert.match(alerts(view).join(" "), /Search is not configured\./);
  assert.deepEqual(inputs().map((node) => node.props.value), ["Upgrade", "demo", "1.0, 2.0"]);
  assert.equal(button(view, "Approve & ingest accepted sources").props.disabled, true);
  assert.deepEqual(approved, []);
  type(byTestId(view, "packages-state-filter")[0], "ingested");
  assert.equal(byTestId(view, "packages-table")[0].findAll((node) => node.type === "button").length, 1);
});

test("a package list that cannot be loaded is not shown as empty and can be retried", async () => {
  let fail = true;
  const api = { packages: async () => { if (fail) throw new Error("Down."); return { packages: [] }; } };
  const { KnowledgePackagesPanel } = loadStubbed(`${PANELS}/KnowledgePackagesPanel.tsx`, [], {},
    { "/workspaceKnowledgeApi": { workspaceKnowledgeApi: api, webSearchApi: {} } });
  const view = await createAsync(createElement(KnowledgePackagesPanel, { workspaceId: "w1" }));
  assert.doesNotMatch(text(view.root), /No packages yet/);
  fail = false;
  await press(view, "Retry");
  assert.match(text(view.root), /No packages yet/);
  assert.deepEqual(alerts(view), []);
});

test("a new binding without effect is never announced as read", () => {
  const overview = (reads_from) => ({ workspace_id: "w1", may_author: true, reads_from, read_by: [] });
  assert.equal(bindNote(overview([binding({})]), "w2").error, false);
  const note = bindNote(overview([inert]), "w2");
  assert.equal(note.error, true);
  assert.match(note.text, /not in effect/);
  assert.doesNotMatch(note.text, /now read/);
  assert.match(inertReason(inert, "read_by"), /this Workspace's data classification is now above the reading/);
  assert.match(inertReason(binding({ effective: "inert", inert_reason: "new_code" }), "reads_from"), /new code/);
});

test("ineffective bindings lead with their reason and the setting; a refused bind keeps the form", async () => {
  const overview = { workspace_id: "w1", may_author: true, reads_from: [inert], read_by: [] };
  const api = { bindings: async () => overview, bind: async () => { throw new Error("Refused."); } };
  const { KnowledgeBindingsPanel } = loadStubbed(`${PANELS}/KnowledgeBindingsPanel.tsx`, [], {},
    { "/workspaceKnowledgeApi": { workspaceKnowledgeApi: api } });
  const view = await createAsync(createElement(KnowledgeBindingsPanel, { workspaceId: "w1", projects: [{ id: "w3", name: "Docs" }] }));
  const notice = byTestId(view, "bindings-ineffective")[0];
  includesAll(text(notice), ["1 binding is not in effect", "Library", "above this Workspace's"]);
  assert.match(notice.findByType("a").props.href, /agents_view=classification/);
  assert.equal(view.root.findAll((node) => node.props.className?.includes?.("badge--active")).length, 0);
  await act(async () => byTestId(view, "bindings-add")[0].props.onClick());
  type(all(view, "select")[0], "w3");
  type(all(view, "input")[1], "Shared docs");
  await submit(all(view, "form")[0]);
  assert.match(alerts(view).join(" "), /Refused\./);
  assert.deepEqual([all(view, "select")[0].props.value, all(view, "input")[1].props.value], ["w3", "Shared docs"]);
});

// ---- Changes -------------------------------------------------------------------------------------

test("not extracted, no sources and no changes are three different answers with their next step", async () => {
  let answer = { state: "not_extracted", versions: [], episodes: 0, facts: [] };
  const extracted = [];
  const api = { graphStatus: async () => ({ episodes: 0, pending_revisions: 0 }), changes: async () => answer,
    products: async () => ({ products: { demo: ["3.5", "4.0"] } }),
    extractGraph: async (...args) => { extracted.push(args); return { episodes: 0, pending_revisions: 2 }; } };
  const { KnowledgeChangesPanel } = loadStubbed(`${PANELS}/KnowledgeChangesPanel.tsx`, [], {},
    { "/workspaceKnowledgeApi": { workspaceKnowledgeApi: api } });
  const view = await createAsync(createElement(KnowledgeChangesPanel, { workspaceId: "w1" }));
  const ask = async (next) => { answer = next; await submit(all(view, "form")[0]); return text(byTestId(view, "changes-answer")[0]); };
  const missing = await ask(answer);
  await press(view, "Extract version 4.0");
  assert.deepEqual(extracted, [["w1", "demo", "4.0"]]);
  const none = await ask({ state: "no_sources", versions: [], episodes: 0, facts: [] });
  const empty = await ask({ state: "ok", versions: ["3.5", "4.0"], episodes: 4, facts: [] });
  assert.match(missing, /not extracted/i);
  assert.match(none, /no sources/i);
  assert.match(empty, /No changes found/);
  assert.equal(new Set([missing, none, empty]).size, 3);
  const fact = (relation, name) => ({ relation, version: "4.0", fact: name, citation: "c", source_title: "Notes", source_url: "https://docs.example/n", section: null });
  await ask({ state: "ok", versions: ["4.0"], episodes: 4, facts: [fact("removed", "A"), fact("renamed", "B"), fact("removed", "C")] });
  assert.deepEqual(all(view, "h3").map(text), ["removed · 2", "renamed · 1"]);
  assert.equal(all(view, "a")[0].props.target, "_blank", "the comparison stays open behind its evidence");
});

test("memories are newest first, a correction keeps its place and old wording needs the history", () => {
  const items = [memory("old", "2026-01-01T00:00:00Z", { state: "superseded" }), memory("new", "2026-03-01T00:00:00Z", { supersedes_id: "old" }),
    memory("mid", "2026-02-01T00:00:00Z")];
  assert.deepEqual(memoryRows(items, false, new Map()).map((item) => item.id), ["new", "mid"]);
  const places = new Map([["new", Date.parse("2026-01-01T00:00:00Z")]]);
  assert.deepEqual(memoryRows(items, false, places).map((item) => item.id), ["mid", "new"]);
  assert.deepEqual(memoryRows(items, true, places).map((item) => item.id), ["mid", "new", "old"]);
});

test("correcting shows the old and new text; a failure keeps the draft, success closes the dialog", async () => {
  let items = [memory("m2", "2026-02-01T00:00:00Z"), memory("m1", "2026-01-01T00:00:00Z", { text: "Use tabs" })];
  let refuse = true;
  const api = { list: async () => ({ workspace_id: "w1", may_author: false, automatic_capture: false, items }),
    correct: async (_, id, value) => {
      if (refuse) throw new Error("Not saved.");
      items = [memory("m3", "2026-05-01T00:00:00Z", { text: value, supersedes_id: id }), items[0], { ...items[1], state: "superseded" }];
    } };
  const { KnowledgeMemoryPanel } = loadStubbed(`${PANELS}/KnowledgeMemoryPanel.tsx`, ["/KnowledgeFeedbackPanel"], {}, { "./memoryApi": { memoryApi: api } });
  const view = await createAsync(createElement(KnowledgeMemoryPanel, { workspaceId: "w1" }));
  await act(async () => all(view, "button").filter((node) => text(node) === "Correct")[1].props.onClick());
  const dialog = () => view.root.findAll((node) => node.props.role === "dialog")[0];
  assert.match(text(dialog()), /Use tabs/);
  assert.equal(button(view, "Save").props.disabled, true, "unchanged text is no correction");
  type(all(view, "textarea")[0], "Use spaces");
  await press(view, "Save");
  assert.match(text(dialog()), /Not saved\./);
  assert.equal(all(view, "textarea")[0].props.value, "Use spaces");
  refuse = false;
  await press(view, "Save");
  assert.equal(dialog(), undefined);
  const rows = all(view, "tbody")[0].findAll((node) => node.type === "tr").map(text);
  assert.equal(rows.length, 2);
  assert.match(rows[1], /Use spaces/, "the corrected row stays where it was");
  assert.doesNotMatch(rows.join(" "), /Use tabs/);
});

// ---- Episodes ------------------------------------------------------------------------------------

test("a missing public address comes first; a failed save keeps the server value and says why", async () => {
  const real = loadStubbed(`${PANELS}/episodePolicy.ts`, []);
  const api = { get: async () => ({ may_author: true, public_origin_configured: false, accept_session_episodes: false }),
    put: async () => { throw new Error("Save refused."); } };
  const { KnowledgeEpisodePolicyPanel } = loadStubbed(`${PANELS}/KnowledgeEpisodePolicyPanel.tsx`, [], {}, { "./episodePolicy": { ...real, episodePolicyApi: api } });
  const view = await createAsync(createElement(KnowledgeEpisodePolicyPanel, { workspaceId: "w1" }));
  assert.ok(text(view.root).startsWith("Episodes are refused until a platform operator"));
  const toggle = () => view.root.find((node) => node.type === "button" && node.props.role === "switch");
  await act(async () => toggle().props.onClick());
  await tick();
  assert.equal(toggle().props["aria-checked"], false);
  assert.match(alerts(view).join(" "), /Save refused\./);
});

// ---- Structured graph ----------------------------------------------------------------------------

test("every reported finding opens its place in the profile and leads back to the same finding", async () => {
  const finding = { setting: "port", value: "80", redacted: false, component: "web", file: "a.ini", line: 3, citation: null, variants: [] };
  const report = { state: "ok", counts: {}, undocumented_in_known_section: [{ ...finding, name_matches: [] }],
    unknown_section: [{ section: "db", component: "web", file: "b.ini", line: 1, key_count: 1, keys: ["k"], variant_files: [], citation: null, name_matches: [] }],
    deviations: [{ ...finding, documented: { default: "81", unit: null, citation: null } }],
    unresolved_placeholders: [{ ...finding, placeholders: ["HOST"], documented: {} }],
    inconsistencies: [{ setting: "host", values: [{ ...finding, compared_value: null }] }],
    documented_unused: [{ parameter: "timeout", default: null, files: ["a.ini"], citation: null }] };
  const focused = [];
  const graph = { STRUCTURED_LAYERS: ["manual", "configuration", "operations"],
    structuredGraphApi: { status: async () => ({ layers: null, builds: [], runner: null }), report: async () => report },
    structuredProfileApi: { get: async () => ({ source: "default", profile_id: "p", revision: null, document: {}, may_author: false, history: [] }) } };
  const { KnowledgeAdminPage } = loadStubbed(`${PANELS}/KnowledgeAdminPage.tsx`, ["/EntityGraphCitation"],
    { document: { activeElement: null, addEventListener: noop, removeEventListener: noop, getElementById: (id) => ({ focus: () => focused.push(id) }) } },
    { "/useActiveWorkspace": { useActiveWorkspace: () => ["w1"] }, "./structuredGraphApi": graph });
  const view = await createAsync(createElement(KnowledgeAdminPage, { tab: "knowledgeHandbook", projects: [{ id: "w1", name: "W" }] }));
  const jumps = () => view.root.findAll((node) => node.type === "button" && node.props["data-profile-field"]);
  assert.deepEqual(plain(jumps().map((node) => node.props["data-profile-field"])),
    ["parameterHeaders", "files", "defaultHeaders", "placeholderSources", "variantPatterns", "files"]);
  assert.equal(new Set(jumps().map((node) => node.props.id)).size, 6);
  for (const index of jumps().keys()) {
    await act(async () => jumps()[index].props.onClick());
    const note = byTestId(view, "profile-target");
    assert.equal(note.length, 1);
    await act(async () => note[0].findByType("a").props.onClick({ preventDefault: noop }));
    assert.equal(focused.at(-1), jumps()[index].props.id);
  }
});

// ---- Styles --------------------------------------------------------------------------------------

test("the page styles use theme tokens only and stack tables on narrow containers", () => {
  const css = fs.readFileSync(new URL("../../src/styles/chat/phase20-sources.css", import.meta.url), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
  assert.doesNotMatch(css, /#[0-9a-f]{3,8}\b|rgba?\(|hsla?\(/i);
  assert.match(css, /@container phase20-sources \(max-width: 40rem\)/);
  assert.match(css, /content: attr\(data-label\)/);
});
