import assert from "node:assert/strict";
import { test } from "node:test";
import { findPageRoute, isPageOffered } from "../../src/features/extensions/pageFinderRoutes.ts";
import { canonicalAreaHref } from "../../src/features/navigation/areaResolution.ts";
import { readAreaNavigation } from "../../src/chat/appAreaNavigation.ts";

for (const [before, tab, area] of [
  ["admin", "adminProblems", "operations"],
  ["admin", "restApiCalls", "operations"],
  ["admin", "schedulers", "workflows"],
  ["admin", "tasks", "workflows"],
  ["knowledge", "researchPolicies", "admin"],
  ["knowledge", "knowledge", "coding"],
]) {
  test(`${tab} opens under ${area}, preserving deep links and platform permissions`, () => {
    const url = new URL(`https://example.org/chat?area=${before}&tab=${tab}&workspace_id=w&rest_api=a&rest_op=b#details`);
    assert.equal(readAreaNavigation(url.search).area, area);
    const next = new URL(canonicalAreaHref(url.href));
    const key = area === "coding" ? "coding_view" : "tab";
    assert.deepEqual(Object.fromEntries(next.searchParams), { area, [key]: tab, workspace_id: "w", rest_api: "a", rest_op: "b" });
    assert.equal(next.hash, "#details");
    assert.equal(canonicalAreaHref(next.href), next.href);
    const route = findPageRoute(area, { [key]: tab });
    assert.equal(findPageRoute(before, { tab }), null);
    assert.equal(isPageOffered(route, { isAdmin: true }), true);
    assert.equal(isPageOffered(route, { isAdmin: false, workspaceId: "w", canManageWork: true, canAdminWorkspace: true }), false);
  });
}
