// No "first workspace in the list" fallback: an unrelated workspace must never be preselected without intent.
export const ACTIVE_WORKSPACE_EVENT = "octryx-active-workspace-change";
const STORAGE_PREFIX = "octryx-active-workspace";
const NO_WORKSPACE = "__none__";
type WorkspaceRef = { id: string };
// null: no preference yet; "": explicitly no workspace.
export type WorkspacePreference = string | null;

let storageUser = "";

// Per signed-in user, so a shared browser never reopens the previous user's workspace.
export function setActiveWorkspaceUser(userId: string | null | undefined) {
  storageUser = userId || "";
}

export function activeWorkspaceUser() {
  return storageUser;
}

function storageKey() {
  return storageUser ? `${STORAGE_PREFIX}:${storageUser}` : "";
}

export function resolveActiveWorkspaceId(
  projects: WorkspaceRef[],
  preference: WorkspacePreference,
  fallbackId?: string | null,
): string {
  if (preference === "") return "";
  const known = new Set(projects.map((project) => project.id));
  if (preference && known.has(preference)) return preference;
  return fallbackId && known.has(fallbackId) ? fallbackId : "";
}

export function readStoredWorkspacePreference(): WorkspacePreference {
  return storedWorkspacePreferenceOf(storageUser);
}

export function storedWorkspacePreferenceOf(userId: string): WorkspacePreference {
  const key = userId ? `${STORAGE_PREFIX}:${userId}` : "";
  if (!key) return null;
  try {
    const value = window.localStorage.getItem(key);
    if (value === null) return null;
    return value === NO_WORKSPACE ? "" : value;
  } catch {
    return null;
  }
}

export function readUrlWorkspaceId(search?: string): string {
  try {
    return new URLSearchParams(search ?? window.location.search).get("workspace_id") || "";
  } catch {
    return "";
  }
}

export function hrefWithWorkspace(href: string, workspaceId: string): string {
  const url = new URL(href);
  const previous = url.searchParams.get("workspace_id");
  if (!previous && !workspaceId) return url.toString();
  if (workspaceId) url.searchParams.set("workspace_id", workspaceId);
  else url.searchParams.delete("workspace_id");
  return url.toString();
}

// Explore's search and entity (exploreModel) name things of one workspace, so they never follow into another.
const WORKSPACE_SCOPED_PREFIX = "explore_";

function hrefAfterSwitch(href: string, previousId: string, workspaceId: string): string {
  const url = new URL(hrefWithWorkspace(href, workspaceId));
  if (previousId && previousId !== workspaceId) {
    if (url.searchParams.get("work_view") === "flows") {
      url.searchParams.delete("flow_id");
      url.searchParams.delete("run_id");
    }
    Array.from(url.searchParams.keys()).filter((key) => key.startsWith(WORKSPACE_SCOPED_PREFIX))
      .forEach((key) => url.searchParams.delete(key));
  }
  return url.toString();
}

// No event: every view already ignores an unknown id.
export function forgetWorkspacePreference() {
  const key = storageKey();
  if (key) {
    try {
      window.localStorage.removeItem(key);
    } catch {
      // Nothing stored that could be read back.
    }
  }
  const next = hrefAfterSwitch(window.location.href, readUrlWorkspaceId(), "");
  if (next !== window.location.href) window.history.replaceState(window.history.state, "", next);
}

// shownId: the workspace on screen, which may be a default that neither the address nor the storage names.
export function storeWorkspacePreference(workspaceId: string, shownId = "") {
  const previousId = shownId || readUrlWorkspaceId() || readStoredWorkspacePreference() || "";
  const key = storageKey();
  if (key) {
    try {
      window.localStorage.setItem(key, workspaceId || NO_WORKSPACE);
    } catch {
      // The in-memory event below still keeps open views consistent.
    }
  }
  const next = hrefAfterSwitch(window.location.href, previousId, workspaceId);
  if (next !== window.location.href) window.history.replaceState(window.history.state, "", next);
  window.dispatchEvent(new CustomEvent(ACTIVE_WORKSPACE_EVENT, { detail: workspaceId }));
}
