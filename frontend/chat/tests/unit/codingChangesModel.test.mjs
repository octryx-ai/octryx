// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/codingChangesModel.test.mjs
//
// Which files a reviewer sees: every changed file, planned or not, per repository; planned-only files apart, and only
// called unchanged when the whole change was read.
import assert from "node:assert/strict";
import fs from "node:fs";
import { test } from "node:test";
import { allTargets, eventBasis, eventBelongsTo, openTarget, pathTarget, planCovers, reviewGroups, sameRepository, unitForTarget } from "../../src/chat/coding/changes/reviewTargets.ts";
import { reasonText, uncertaintyText, withheldText } from "../../src/chat/coding/changes/changeWords.ts";
import { checkout, file, view } from "./codingChangesSupport.mjs";

const groupsOf = (extra) => reviewGroups({ view: null, allRepositories: true, candidates: [], units: [], events: [], drafts: [], ...extra });
const paths = (targets) => targets.map((target) => target.path);
const event = (file_path, metadata = {}) => ({ id: file_path, event_type: "inline_comment", file_path, metadata });

test("unplanned changed files are listed, planned-only files are separate", () => {
  const groups = groupsOf({ view: view([checkout("web", [file("src/a.ts"), file("src/new.ts")])]), candidates: ["src/a.ts", "src/later.ts"] });
  assert.deepEqual(groups.checkouts[0].targets.map((target) => [target.path, target.planned]), [["src/a.ts", true], ["src/new.ts", false]]);
  assert.deepEqual(paths(groups.planned), ["src/later.ts"]);
  assert.equal(groups.provesUnchanged, true);
});

test("a path planned for one repository is not planned in another, and the same path stays two files", () => {
  const units = [{ id: "u-web", repository_name: "team/web", expected_paths: ["src/a.ts"] }];
  const groups = groupsOf({ view: view([checkout("web", [file("src/a.ts")]), checkout("api", [file("src/a.ts")])]), candidates: ["src/a.ts"], units });
  const [web, api] = groups.checkouts.map((group) => group.targets[0]);
  assert.deepEqual([web.planned, api.planned], [true, false]);
  assert.notEqual(web.key, api.key);
  assert.equal(unitForTarget(units, web)?.id, "u-web");
  assert.equal(unitForTarget(units, api), undefined, "feedback is never tied to another repository's Change Unit");
  assert.equal(eventBelongsTo(event("src/a.ts", { repository_id: "web" }), api), false);
  assert.equal(eventBelongsTo(event("src/a.ts"), api), true, "earlier feedback names no repository");
});

test("nothing is called unchanged when part of the change was not read", () => {
  const files = [file("src/a.ts")];
  const proven = (extra, answer = view([checkout("web", files, extra)])) => groupsOf({ view: answer, candidates: ["x.ts"] }).provesUnchanged;
  assert.equal(proven({}), true);
  assert.equal(proven({ state: "unavailable", files: [] }), false);
  assert.equal(proven({ files_truncated: true }), false);
  assert.equal(proven({ uncertainties: ["base_is_last_reviewed_head"] }), false);
  assert.equal(proven({ files: [file(null)] }), false, "a withheld path can be the planned one");
  assert.equal(proven({}, view([checkout("web", files)], { complete: false })), false);
  assert.equal(groupsOf({ view: view([checkout("web", files)]), allRepositories: false }).provesUnchanged, false);
});

test("a renamed or deleted file meets its plan by either path; folders cover their files", () => {
  const groups = groupsOf({ candidates: ["old.ts", "gone.ts", "docs/"],
    view: view([checkout("web", [file("new.ts", { old_path: "old.ts" }), file("gone.ts", { new_path: null }), file("docs/a.md")])]) });
  assert.deepEqual(groups.planned, []);
  assert.equal(planCovers("docs/**", "docs/deep/a.md"), true);
  assert.equal(planCovers("docs", "docs/a.md"), false, "a bare name is a file, not a guess");
});

test("repository names match exactly, never by a part of the name", () => {
  for (const name of ["github:team/web", "Team/Web", "web"]) assert.equal(sameRepository(name, "github:team/web"), true, name);
  for (const name of ["", "eb", "other/web", "web-app"]) assert.equal(sameRepository(name, "github:team/web"), false, name);
});

test("files with feedback or an unsaved draft stay reachable when the change no longer lists them", () => {
  const draft = groupsOf({ view: view([checkout("web", [file("src/a.ts")])]) }).checkouts[0].targets[0];
  const groups = groupsOf({ drafts: [draft], events: [event("src/seen.ts"), event("src/seen.ts"), event("")] });
  assert.deepEqual(paths(groups.feedback), ["src/a.ts", "src/seen.ts"]);
  assert.equal(openTarget(allTargets(groups), draft, []).key, draft.key);
});

test("the open file follows its path into the loaded change; else feedback comes first", () => {
  const targets = allTargets(groupsOf({ view: view([checkout("web", [file("src/a.ts"), file("src/b.ts")])]) }));
  assert.equal(openTarget(targets, pathTarget("src/b.ts", true), []).path, "src/b.ts");
  assert.equal(openTarget(targets, null, [event("src/b.ts")]).path, "src/b.ts");
  assert.equal(openTarget(targets, null, []).path, "src/a.ts");
  assert.equal(openTarget([], null, []), null);
});

test("a newer change keeps the chosen repository and run, and never opens the same path of another repository", () => {
  const listed = (revision, ...checkouts) => allTargets(groupsOf({ view: view(checkouts, { revision }) }));
  const a = [file("src/a.ts")];
  const all = [checkout("web", a), checkout("api", a), checkout("api", a, { run_id: "r2" })];
  const place = (target) => [target.origin.repositoryId, target.origin.runId, target.path];
  const [, first, second] = listed("sha256:1", ...all);
  assert.deepEqual(place(openTarget(listed("sha256:2", ...all), first, [])), ["api", "r1", "src/a.ts"]);
  assert.deepEqual(place(openTarget(listed("sha256:2", ...all), second, [])), ["api", "r2", "src/a.ts"]);
  assert.deepEqual(place(openTarget(listed("sha256:2", ...all.slice(0, 2)), second, [])), ["api", "r1", "src/a.ts"]);
  const without = listed("sha256:2", checkout("web", [file("src/b.ts"), ...a]));
  assert.deepEqual(place(openTarget(without, first, [])), ["web", "r1", "src/b.ts"], "the default, not web's file of that path");
});

test("feedback is current only on the run and revision it was given on", () => {
  const originOf = (revision, own) => groupsOf({ view: view([checkout("web", [file("src/a.ts")], { revision: own })], { revision }) })
    .checkouts[0].targets[0].origin;
  const given = (extra) => event("src/a.ts", { repository_id: "web", change_run_id: "r1", change_revision: "sha256:1", ...extra });
  assert.equal(eventBasis(given(), originOf("sha256:1")), "current");
  assert.equal(eventBasis(given(), originOf("sha256:2")), "earlier_revision");
  assert.equal(eventBasis(given({ change_run_id: "r2" }), originOf("sha256:1")), "other_run");
  assert.equal(eventBasis(event("src/a.ts"), originOf("sha256:1")), "not_recorded");
  assert.equal(eventBasis(given(), null), "current", "a planned file has no revision to differ from");
  const own = given({ change_checkout_revision: "sha256:web" });
  assert.equal(eventBasis(own, originOf("sha256:2", "sha256:web")), "current", "only the selection moved");
  assert.equal(eventBasis(own, originOf("sha256:1", "sha256:web2")), "earlier_revision");
});

test("every code the server defines has English and German words; an unknown one stays visible", () => {
  const server = ["source", "git", "files"].map((name) => fs.readFileSync(
    new URL(`../../../../backend/app/services/workflow_runs/change_view_${name}.py`, import.meta.url), "utf8")).join("\n");
  const codes = (prefix) => [...server.matchAll(new RegExp(`^${prefix}_\\w+ = "([a-z_]+)"`, "gm"))].map((match) => match[1]);
  for (const [name, words] of [["REASON", reasonText], ["UNCERTAIN", uncertaintyText], ["WITHHELD", withheldText]]) {
    assert.ok(codes(name).length > 5, name);
    for (const code of codes(name)) {
      assert.doesNotMatch(words("en", code), new RegExp(`\\(${code}\\)`), code);
      assert.notEqual(words("en", code), words("de", code), code);
    }
    assert.match(words("de", "brand_new"), /\(brand_new\)$/);
    assert.match(words("en", "constructor"), /\(constructor\)$/);
  }
});
