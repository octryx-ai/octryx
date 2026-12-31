export const CODING_NAV_ITEMS = [
  { key: "sessions", label: "Sessions", section: "Code work", purpose: "Coding sessions, from plan to review." },
  { key: "map", label: "Code map", section: "Code work", purpose: "Trace dependencies across repositories." },
  { key: "repositories", label: "Repositories", section: "Code work", purpose: "Every repository the Workspace uses: its source, branch, coding setup and runs." },
  { key: "pipelines", label: "Delivery pipeline", section: "Delivery", purpose: "The steps and checks every coding session runs." },
  { key: "rules", label: "Effective rules", section: "Governance", purpose: "Everything that limits the coding agent in this Workspace." },
] as const;

export type CodingNavKey = (typeof CODING_NAV_ITEMS)[number]["key"];

export const DELIVERY_PIPELINE_VIEW = "delivery_pipeline";

export function codingViewParam(key: CodingNavKey | "knowledge"): string {
  return key === "pipelines" ? DELIVERY_PIPELINE_VIEW : key;
}

export function codingNavFromSearch(search: string): CodingNavKey {
  const view = new URLSearchParams(search).get("coding_view");
  return CODING_NAV_ITEMS.find((item) => codingViewParam(item.key) === view)?.key ?? "sessions";
}

// Engineering guidance is hosted by the administrator panel inside Coding, outside the session queue.
export function codingDestination(search: string, isAdmin: boolean): CodingNavKey | "knowledge" {
  const params = new URLSearchParams(search);
  const knowledgeTab = params.get("area") === "knowledge" && params.get("tab") === "knowledge";
  if (isAdmin && (knowledgeTab || params.get("coding_view") === "knowledge")) return "knowledge";
  return codingNavFromSearch(search);
}
