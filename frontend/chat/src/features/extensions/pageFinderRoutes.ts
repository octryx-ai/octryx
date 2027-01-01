import { writeback } from "../../providers/workNavigation";
// The pages a shortcut may open and who is offered them. Presentation only: the server authorizes every request.
import { ADMIN_AREA_KEYS, listAdminAreaTabRefs, type AdminAreaKey, type AdminAreaTabRef } from "../navigation/adminPanelAreas";
import type { WorkspaceArea } from "../workspace/workspaceAreas";
import type { PageAccess } from "./pageFinderContract";

type Role = "anyone" | "reader" | "manager" | "workspaceAdmin" | "anyWorkspaceAdmin" | "admin";
type WorkspaceNeed = "none" | "required" | "requiredForMembers";

export type PageRoute = {
  area: WorkspaceArea;
  params: Readonly<Record<string, string>>;
  role: Role;
  workspace: WorkspaceNeed;
  // The page exists only while this connector is installed.
  connector?: string;
};

function views(area: WorkspaceArea, name: string, values: readonly string[], role: Role,
  workspace: WorkspaceNeed = "required"): PageRoute[] {
  return values.map((value) => ({ area, params: Object.freeze({ [name]: value }), role, workspace }));
}

// Areas whose admin panel pages open for a platform admin only (the Agents pages of a member are `agents_view` routes).
const PLATFORM_ADMIN_AREAS: ReadonlySet<AdminAreaKey> = new Set<AdminAreaKey>(["admin", "agents", "workflows"]);

function tabRole(area: AdminAreaKey, ref: AdminAreaTabRef): Role {
  if (PLATFORM_ADMIN_AREAS.has(area) || ref.adminOnly) return "admin";
  if (ref.workspaceAdmin) return "workspaceAdmin";
  return ref.anyWorkspaceAdmin ? "anyWorkspaceAdmin" : "anyone";
}

function tabWorkspace(area: AdminAreaKey, ref: AdminAreaTabRef): WorkspaceNeed {
  if (area === "knowledge") return "required";
  const role = tabRole(area, ref);
  return role === "admin" || role === "anyWorkspaceAdmin" ? "none" : "requiredForMembers";
}

// Outside Admin a hidden page needs an item in its address. A page of a platform feature may be switched off.
function tabRoutes(area: AdminAreaKey): PageRoute[] {
  return listAdminAreaTabRefs(area)
    .filter((ref) => !ref.feature && (area === "admin" || !ref.hidden))
    .flatMap((ref) => views(area, "tab", [ref.id], tabRole(area, ref), tabWorkspace(area, ref)));
}

const writebackKey = writeback?.key;

export const PAGE_ROUTES: readonly PageRoute[] = Object.freeze([
  { area: "chat", params: {}, role: "anyone", workspace: "none" },
  { area: "help", params: {}, role: "anyone", workspace: "none" },
  ...views("personal", "tab", ["profile", "devices", "notifications"], "anyone", "none"),
  ...views("work", "work_view", ["board", "table", "plans", "reviews", "runs", "epics", "flows"], "reader"),
  ...views("work", "work_view", ["intake"], "manager"),
  ...(writebackKey ? views("work", "work_view", ["writeback"], "manager").map((route) => ({ ...route, connector: writebackKey })) : []),
  ...views("coding", "coding_view", ["knowledge"], "admin", "none"),
  ...views("coding", "coding_view", ["repositories", "map"], "anyone"),
  ...views("coding", "coding_view", ["sessions", "delivery_pipeline", "rules"], "manager"),
  ...views("agents", "agents_view", ["install"], "anyone", "none"),
  ...views("agents", "agents_view", ["clients", "classification", "policy"], "anyone"),
  ...ADMIN_AREA_KEYS.flatMap(tabRoutes),
] satisfies PageRoute[]);

function routeKey(area: string, params: object): string {
  return JSON.stringify([area, Object.entries(params).sort(([a], [b]) => (a < b ? -1 : 1))]);
}

const ROUTES_BY_KEY = new Map(PAGE_ROUTES.map((route) => [routeKey(route.area, route.params), route]));

/** The host's own route for exactly this area and these params; anything else, one extra param included, is null. */
export function findPageRoute(area: unknown, params: unknown): PageRoute | null {
  if (typeof area !== "string" || typeof params !== "object" || params === null || Array.isArray(params)) return null;
  if (!Object.values(params).every((value) => typeof value === "string")) return null;
  return ROUTES_BY_KEY.get(routeKey(area, params)) ?? null;
}

export function isPageOffered(route: PageRoute, access: PageAccess): boolean {
  const { isAdmin, canReadWork, canManageWork, workspaceId, workspaceAdmin } = access;
  if (route.connector && !access.connectors?.includes(route.connector)) return false;
  if (route.role === "admin" && !isAdmin) return false;
  if (route.role === "workspaceAdmin" && !(isAdmin || workspaceAdmin === "active")) return false;
  if (route.role === "anyWorkspaceAdmin" && !(isAdmin || workspaceAdmin === "active" || workspaceAdmin === "any")) return false;
  if (route.role === "reader" && !canReadWork) return false;
  if (route.role === "manager" && !(canReadWork && canManageWork)) return false;
  if (workspaceId !== null || route.workspace === "none") return true;
  return route.workspace === "requiredForMembers" && isAdmin;
}
