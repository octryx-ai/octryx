// A flow's When: the changes that start it (a type the Workspace can bind, an optional source, a filter, an optional
// quiet window). The server checks each one; this file reads its answers and says a When in words.
export const FILTER_LABELS: Record<string, string> = {
  kind: "Kind", status: "Status (now)", status_from: "Status (before)", customer: "Customer", assignee: "Assignee",
  text: "Title contains",
};
export type WhenType = { type: string; title: string; filterable: string[]; sources: string[]; external: boolean };
export type When = { type: string; source: string; filter: Record<string, string>; quietMinutes: number };
export type LastTrigger = { state: string; reason: string; type: string; title: string; at: string };

const record = (value: unknown): Record<string, unknown> =>
  value && typeof value === "object" && !Array.isArray(value) ? (value as Record<string, unknown>) : {};
const text = (value: unknown) => (typeof value === "string" ? value : "");
const texts = (value: unknown) => (Array.isArray(value) ? value.map(text).filter(Boolean) : []);

export function readWhenTypes(payload: unknown): WhenType[] {
  const types = record(payload).types;
  return (Array.isArray(types) ? types : []).map(record).filter((item) => text(item.type)).map((item) => ({
    type: text(item.type), title: text(item.title) || text(item.type), filterable: texts(item.filterable),
    sources: texts(item.sources), external: item.external === true,
  }));
}

export function readWhen(value: unknown): When[] {
  return (Array.isArray(value) ? value : []).map(record).filter((item) => text(item.type)).map((item) => ({
    type: text(item.type), source: text(item.source),
    filter: Object.fromEntries(Object.entries(record(item.filter)).map(([key, raw]) => [key, text(raw)]).filter(([, raw]) => raw)),
    quietMinutes: typeof item.quiet_minutes === "number" ? item.quiet_minutes : 0,
  }));
}

export function readLastTrigger(value: unknown): LastTrigger | null {
  const item = record(value);
  return text(item.state) ? { state: text(item.state), reason: text(item.reason), type: text(item.type),
    title: text(item.title), at: text(item.at) } : null;
}

export const whenBody = (when: When[]) => ({ when: when.map((item) => ({
  type: item.type, source: item.source || null, filter: item.filter, quiet_minutes: item.quietMinutes,
})) });

export function whenText(item: When, types: WhenType[]): string {
  const title = types.find((known) => known.type === item.type)?.title ?? item.type;
  const filters = Object.entries(item.filter).map(([key, value]) => `${(FILTER_LABELS[key] ?? key).toLowerCase()} ${value}`);
  return [`${title}${item.source ? ` in ${item.source}` : ""}`, filters.join(", "),
    item.quietMinutes ? `at most once per ${item.quietMinutes} quiet minutes` : ""].filter(Boolean).join(" · ");
}

export function lastTriggerText(last: LastTrigger): string {
  const what = last.title ? ` (${last.title})` : "";
  if (last.state === "started") return `Started by a change${what}`;
  if (last.state === "waiting") return `A change is waiting for the quiet window${what}`;
  if (last.state === "starting") return `Starting on a change${what}`;
  return `${last.state === "skipped" ? "Not started" : "Refused"}: ${last.reason || "no reason given"}${what}`;
}
