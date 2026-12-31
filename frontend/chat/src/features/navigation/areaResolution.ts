// Keep saved links working when a page moves between areas.
import type { AdminTab } from "../governance/adminPanelTypes.governance";
import type { WorkspaceArea } from "../workspace/workspaceAreas";
import { resolveAdminAreaForTab } from "./adminPanelAreas";
import { AREA_TAB_EVENT, readAreaTabFromSearch, workspaceAreaFromSearch } from "./areaNavigation";

const SPLIT_AREAS: ReadonlySet<WorkspaceArea> = new Set<WorkspaceArea>(["agents", "workflows"]);

/** Only redirect addresses previously used for these pages. */
export function canonicalArea(area: WorkspaceArea, tab: string | null | undefined): WorkspaceArea {
  if (!tab) return area;
  if (area === "knowledge" && tab === "knowledge") return "coding";
  if (area === "knowledge" && tab === "researchPolicies") return "admin";
  if (area === "admin" && ["adminProblems", "restApiCalls", "schedulers", "tasks"].includes(tab)) {
    return resolveAdminAreaForTab(tab as AdminTab);
  }
  if (!SPLIT_AREAS.has(area)) return area;
  const home = resolveAdminAreaForTab(tab as AdminTab);
  return SPLIT_AREAS.has(home) ? home : area;
}

export function canonicalAreaFromSearch(search: string): WorkspaceArea {
  return canonicalArea(workspaceAreaFromSearch(search), readAreaTabFromSearch(search));
}

/** The same address under the page's own area; every other field and the fragment stay. */
export function canonicalAreaHref(href: string): string {
  const url = new URL(href);
  const area = canonicalAreaFromSearch(url.search);
  if (area === "coding" && url.searchParams.get("tab") === "knowledge") {
    url.searchParams.delete("tab");
    url.searchParams.set("coding_view", "knowledge");
  } else if (area === workspaceAreaFromSearch(url.search)) return href;
  url.searchParams.set("area", area);
  return url.toString();
}

/** Corrects an old address in place, so Back, a reload and a copied link name the area that is shown. */
export function writeCanonicalArea() {
  const next = canonicalAreaHref(window.location.href);
  if (next === window.location.href) return;
  window.history.replaceState(window.history.state, "", next);
  window.dispatchEvent(new Event(AREA_TAB_EVENT));
}
