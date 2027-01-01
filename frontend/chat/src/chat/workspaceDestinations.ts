import type { AdminTab } from "../features/governance/adminPanelTypes.governance";
import { isAdminAreaKey, listAdminAreaTabRefs, type AdminAreaKey } from "../features/navigation/adminPanelAreas";
import type { WorkspaceArea } from "../features/workspace/workspaceAreas";
import { AREA_LABELS } from "./areaLabels";

export type WorkspaceDestination = { area: WorkspaceArea; label: string; adminTab?: AdminTab };

function destination(area: WorkspaceArea, adminTab?: AdminTab): WorkspaceDestination {
  return { area, label: AREA_LABELS[area].en, ...(adminTab ? { adminTab } : {}) };
}

export function getWorkspaceDestinations(isAdmin: boolean, canReadWork: boolean): WorkspaceDestination[] {
  return [
    destination("chat"),
    destination("knowledge", "knowledgeLibrary"),
    ...(canReadWork ? [destination("work")] : []),
    destination("coding"),
    destination("agents"),
    // Workflows are admin pages; a member's link to one opens Agents, so it is not offered as a second name for it.
    ...(isAdmin ? [
      destination("workflows", "workflowList"),
      destination("operations", "observabilityOverview"),
      destination("admin", "projects"),
    ] : []),
    destination("personal"),
    destination("help"),
  ];
}

export function codingWorkspaceView(canManageWork: boolean): "work" | "repositories" {
  return canManageWork ? "work" : "repositories";
}

export function isDestinationActive(destination: WorkspaceDestination, activeArea: WorkspaceArea): boolean {
  return destination.area === activeArea;
}

/** A member's link to an admin area opens the area the rail offers, unless it names an Operations page that is not
 * platform-only (an approval to decide, a Workspace's costs); the server still authorizes that page. */
export function areaForRole(area: WorkspaceArea, isAdmin: boolean, tab?: string | null): WorkspaceArea {
  if (isAdmin) return area;
  if (area === "workflows") return "agents";
  if (area === "operations") {
    return listAdminAreaTabRefs("operations", false).some((tabRef) => tabRef.id === tab) ? area : "chat";
  }
  return area;
}

/** The area the admin panel shows for the shown area, or null for an area with a page of its own. Agents has both:
 * its builder pages are the panel's and only an admin's, everything else opens the member pages. */
export function adminPanelArea(area: WorkspaceArea, tab: string | null | undefined, isAdmin: boolean): AdminAreaKey | null {
  if (area === "agents") {
    return isAdmin && listAdminAreaTabRefs("agents").some((tabRef) => tabRef.id === tab) ? "agents" : null;
  }
  return isAdminAreaKey(area) ? area : null;
}
