import { AREA_TAB_EVENT } from "../../areaTabEvent";
import type { WorkspaceArea } from "../workspace/workspaceAreas";

const TAB_PARAM = "tab";

const AREAS: ReadonlySet<string> = new Set<WorkspaceArea>([
  "chat", "knowledge", "work", "coding", "agents", "workflows", "admin", "operations", "personal", "help",
]);

export function workspaceAreaFromKey(area: string | null | undefined): WorkspaceArea | null {
  return area && AREAS.has(area) ? (area as WorkspaceArea) : null;
}

/** The area an address opens; without a known area key it is the chat. */
export function workspaceAreaFromSearch(search: string): WorkspaceArea {
  try {
    return workspaceAreaFromKey(new URLSearchParams(search).get("area")) ?? "chat";
  } catch {
    return "chat";
  }
}

const KEEP_ALWAYS = ["workspace_id"];
const KEEP_FOR: Partial<Record<WorkspaceArea, string[]>> = {
  chat: ["session_id"],
  work: ["work_item_id"],
  coding: ["work_item_id"],
  operations: ["decision", "policy"],
  workflows: ["session"],
};

/** `openSessionId` is the chat the Chat area will show (null: none); without it the address keeps the one it names. */
export function areaSwitchHref(
  href: string,
  area: WorkspaceArea,
  params: Record<string, string> = {},
  openSessionId?: string | null,
): string {
  const current = new URL(href);
  const next = new URL(current.pathname, current.origin);
  if (area !== "chat") next.searchParams.set("area", area);
  for (const key of [...KEEP_ALWAYS, ...(KEEP_FOR[area] ?? [])]) {
    const value = current.searchParams.get(key);
    if (value) next.searchParams.set(key, value);
  }
  if (area === "chat" && openSessionId !== undefined) {
    if (openSessionId) next.searchParams.set("session_id", openSessionId);
    else next.searchParams.delete("session_id");
  }
  for (const [key, value] of Object.entries(params)) next.searchParams.set(key, value);
  return next.toString();
}

// pushState and replaceState fire no event of their own, so readers of the address listen for this.
export { AREA_TAB_EVENT } from "../../areaTabEvent";

export function pushAreaAddress(href: string) {
  if (href === window.location.href) return;
  window.history.pushState(null, "", href);
  window.dispatchEvent(new Event(AREA_TAB_EVENT));
}

export function readAreaTabFromSearch(search: string): string | null {
  try {
    return new URLSearchParams(search).get(TAB_PARAM);
  } catch {
    return null;
  }
}

export function withAreaTab(href: string, tab: string | null): string {
  const url = new URL(href);
  if (tab) url.searchParams.set(TAB_PARAM, tab);
  else url.searchParams.delete(TAB_PARAM);
  return url.toString();
}

export function writeAreaTabToUrl(tab: string | null) {
  if (typeof window === "undefined") return;
  const next = withAreaTab(window.location.href, tab);
  if (next === window.location.href) return;
  window.history.replaceState(window.history.state, "", next);
  window.dispatchEvent(new Event(AREA_TAB_EVENT));
}
