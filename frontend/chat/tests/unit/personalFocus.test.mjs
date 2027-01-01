import assert from "node:assert/strict";
import test from "node:test";
import { coverageLabel, scopedLink, priorityLabel, hintLabel } from "../../src/features/personal/focusModel.ts";

test("personal deep links preserve the selected step and reject other scopes", () => {
  assert.equal(scopedLink("/chat?session_id=a", "b"), "/chat?session_id=a&workspace_id=b");
  for (const path of ["https://invalid.example", "//elsewhere", "/chat?workspace_id=b&workspace_id=c", "/chat?x=\n"]) {
    assert.equal(scopedLink(path, "b"), null);
  }
});
test("priority reasons and observed versions are distinct in both locales", () => {
  assert.equal(priorityLabel("de", "overdue"), "Überfällig");
  assert.equal(priorityLabel("en", "decision"), "Decision needed");
  const hint = { signal: { kind: "delivery_drift", desired: "2", actual: "1" } };
  assert.match(hintLabel("de", hint), /Soll 2 .*Job 1/);
  assert.match(hintLabel("en", hint), /Expected 2 .*job 1/);
});

test("a truncated list links to workspace work and runs and never promises all rows", async () => {
  const { priorityViews, expandLabel } = await import("../../src/features/personal/focusModel.ts");
  for (const language of ["en", "de"]) {
    const views = priorityViews(language, "space & two");
    assert.deepEqual(views.map(({ view }) => view), ["table", "runs"]);
    for (const { view, href } of views) {
      const query = new URLSearchParams(href.slice(6));
      assert.equal(query.get("workspace_id"), "space & two");
      assert.equal(query.get("work_view"), view);
      assert.equal(query.get("area"), "work");
    }
    assert.doesNotMatch(expandLabel(language, true, 50), /all/i);
    assert.match(expandLabel(language, false, 50), /all/i);
  }
});

test("a phone keeps urgent tasks and opens every decision page with a nonempty cursor", async () => {
  const { act, load, render, text } = await import("./renderGuardHarness.mjs");
  const { PersonalFocus } = load("features/personal/PersonalFocus.tsx", {}, { URLSearchParams });
  const requests = [];
  const task = { id: "task:a", kind: "task", title: "Check deployment", reason: "overdue",
    due_at: "2025-02-21", href: "/chat?area=work&work_item_id=a" };
  const request = async (path) => {
    if (path.includes("/signals")) return { items: [] };
    const query = new URLSearchParams(path.split("?")[1]);
    assert.equal(query.get("workspace_id"), "team");
    const cursor = query.get("decision_after");
    requests.push(cursor);
    if (cursor === null) return { items: [task], truncated: true };
    return { items: [], next: cursor === "0" ? "2025-02-21|run:a" : null };
  };
  const view = await render(PersonalFocus, { workspace: "team", request,
    native: { revision: 0, decisions: [], tasks: [task.id], open() {}, browse() {} } });
  assert.match(text(view.root), /Overdue/);
  const click = (label) => act(async () => {
    view.root.findAllByType("button").find((button) => text(button) === label).props.onClick();
  });
  await click("Decisions");
  await click("Next");
  await click("Previous");
  await click("My priorities");
  assert.deepEqual(requests, [null, "0", "2025-02-21|run:a", "0", null]);
  act(() => view.unmount());
});

test("coverage is explicit for incomplete results and silent on success", () => {
  assert.equal(coverageLabel("en", { items: [] }), "");
  for (const reason of ["source", "limit", "timeout", "repositories", "unknown"]) {
    const page = { items: [], partial: true, reasons: [reason] };
    assert.ok(coverageLabel("en", page));
    assert.notEqual(coverageLabel("de", page), coverageLabel("en", page));
    assert.ok(!coverageLabel("en", page).includes("unknown"));
  }
});
