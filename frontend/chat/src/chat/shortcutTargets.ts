// Which page a menu entry opens, so the search lists a page once, whatever name each entry gives it.
import type { WorkspaceArea } from "../features/workspace/workspaceAreas";
import { codingNavFromSearch, codingViewParam } from "./coding/codingNav";
import { workLocation, workViewOf } from "./work/workNavRedirects";
import { codingWorkspaceView, type WorkspaceDestination } from "./workspaceDestinations";

export type PageTarget = { area: WorkspaceArea; params: Readonly<Record<string, string>> };

// The page an area shows when its address names none.
function defaultParams(area: WorkspaceArea, canManageWork: boolean): PageTarget["params"] {
  if (area === "work") return { work_view: workViewOf(workLocation("")) };
  if (area === "coding") {
    return { coding_view: codingWorkspaceView(canManageWork) === "repositories"
      ? "repositories" : codingViewParam(codingNavFromSearch("")) };
  }
  if (area === "agents") return { agents_view: "clients" };
  if (area === "personal") return { tab: "devices" };
  return {};
}

/** The page an area entry opens. The open area stays on its current page when chosen again, so it stands for no
 * other page; an area opened by its admin tab always goes to that tab. */
export function areaTarget(item: WorkspaceDestination, activeArea: WorkspaceArea | undefined, canManageWork: boolean): PageTarget {
  if (item.adminTab) return { area: item.area, params: { tab: item.adminTab } };
  return { area: item.area, params: item.area === activeArea ? {} : defaultParams(item.area, canManageWork) };
}

function targetKey({ area, params }: PageTarget): string {
  return JSON.stringify([area, Object.entries(params).sort(([a], [b]) => (a < b ? -1 : 1))]);
}

/** The found pages that no shown entry opens already, each page once and in their order. */
export function withoutShownPages<T extends PageTarget>(found: readonly T[], shown: readonly PageTarget[]): T[] {
  const seen = new Set(shown.map(targetKey));
  return found.filter((page) => {
    const key = targetKey(page);
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}
