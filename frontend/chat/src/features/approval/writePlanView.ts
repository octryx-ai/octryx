import { providerNames, presentation } from "../../providers/presentation";
import { text as t, type Locale } from "../../i18n/index";
import type { StatusTone } from "../../layout/StatusLabel";
import { isRestTool, restRequestLines, restRequestView } from "./restRequestView";

export type WritePlanScopeChip = { kind: string; value: string; text: string };
export type WritePlanScopeGroup = { key: string; label: string; chips: WritePlanScopeChip[] };
export type WritePlanField = { key: string; label: string; value: string };

export type WritePlanWrite = {
  key: string;
  action: string;
  subject: string;
  connection: string;
  why: string;
  fields: WritePlanField[];
  summary: string;
  details: string[];
  before: string;
  after: string;
};

export type WritePlanView = {
  planId: string;
  amendment: boolean;
  heading: string;
  request: string;
  count: number;
  countLabel: string;
  scope: WritePlanScopeGroup[];
  writes: WritePlanWrite[];
  confirmed: WritePlanWrite[];
  many: boolean;
};

// Rows start collapsed so Approve stays reachable without long scrolling.
export const COLLAPSE_FROM = 4;

// These belong to the model's own loop and are never an error for the person.
export const WRITE_PLAN_REFUSAL_CODES = new Set(["write_plan_required", "write_plan_amendment_required"]);

const record = (value: unknown): Record<string, unknown> | null =>
  value && typeof value === "object" && !Array.isArray(value) ? (value as Record<string, unknown>) : null;
const text = (value: unknown) => (typeof value === "string" ? value.trim() : "");

const PROPER: Record<string, string> = { ...providerNames,
  bitbucket: "Bitbucket",
  github: "GitHub",
  gitlab: "GitLab",
  teams: "Teams",
  slack: "Slack",
  pr: "PR",
  mr: "MR",
  url: "URL",
  id: "ID",
};

export function toolWords(tool: string): string {
  const parts = String(tool || "")
    .replace(/^mcp__.+?__/, "")
    .split(/[_\-\s]+/)
    .filter(Boolean)
    .map((part) => PROPER[part.toLowerCase()] ?? part.toLowerCase());
  if (!parts.length) return "";
  const [first, ...rest] = parts;
  return [first[0].toUpperCase() + first.slice(1), ...rest].join(" ");
}

function fieldLabel(key: string): string {
  return toolWords(key);
}

function fieldValue(value: unknown): string {
  if (value === null || value === undefined) return "";
  if (typeof value === "string") return value;
  if (typeof value === "number" || typeof value === "boolean") return String(value);
  if (Array.isArray(value) && value.every((item) => ["string", "number", "boolean"].includes(typeof item))) {
    return value.join(", ");
  }
  return JSON.stringify(value, null, 2);
}

const SUBJECT_KEYS = ["summary", "title", "branch_name", "name", "page_title", "issue_key", "key", "subject"];

const SCOPE_KINDS: Record<string, { group: string; label: string; german: string }> = {
  repository: { group: "code", label: "Repository", german: "Repository" },
  branch: { group: "code", label: "Branch", german: "Branch" },
  pull_request: { group: "code", label: "Pull request", german: "Pull Request" },
  ...presentation("scopeKinds"),
  work_item: { group: "work", label: "Work item", german: "Vorgang" },
  recipient: { group: "people", label: "Recipient", german: "Empfänger" },
  run: { group: "runs", label: "Run", german: "Lauf" },
  target: { group: "other", label: "Target", german: "Ziel" },
};

const SCOPE_GROUPS: Array<[key: string, english: string, german: string]> = [
  ["code", "Code", "Code"],
  ...Object.entries(presentation("families")).sort(([, a], [, b]) => a.slot - b.slot)
    .map(([key, { label }]): [string, string, string] => [key, label, label]),
  ["work", "Work items", "Vorgänge"],
  ["people", "Recipients", "Empfänger"],
  ["runs", "Runs", "Läufe"],
  ["other", "Other", "Sonstiges"],
];

export function writePlanScope(raw: unknown, locale: Locale = "en"): WritePlanScopeGroup[] {
  const seen = new Set<string>();
  const byGroup = new Map<string, WritePlanScopeChip[]>();
  for (const entry of Array.isArray(raw) ? raw : []) {
    const item = record(entry);
    const kind = text(item?.kind).toLowerCase();
    const value = text(item?.value);
    if (!value) continue;
    const id = `${kind}\u0000${value.toLowerCase()}`;
    if (seen.has(id)) continue;
    seen.add(id);
    const known = SCOPE_KINDS[kind];
    const label = known ? t(locale, known.label, known.german) : toolWords(kind) || t(locale, "Target", "Ziel");
    const group = known?.group ?? "other";
    const chips = byGroup.get(group) ?? [];
    chips.push({ kind, value, text: `${label} ${value}` });
    byGroup.set(group, chips);
  }
  return SCOPE_GROUPS.filter(([key]) => byGroup.has(key)).map(([key, english, german]) => ({
    key,
    label: t(locale, english, german),
    chips: byGroup.get(key) ?? [],
  }));
}

// The model's raw fields are never shown, only the server's masked body.
function readRestWrite(item: Record<string, unknown>, position: number, locale: Locale): WritePlanWrite | null {
  const view = restRequestView(item, locale);
  if (!view) return null;
  return {
    key: `${typeof item.index === "number" ? item.index : position}-${text(item.tool)}`,
    action: [view.method, view.path].filter(Boolean).join(" ") || t(locale, "Write", "Schreibvorgang"),
    subject: view.target,
    connection: view.connection,
    why: text(item.why),
    fields: view.fields.map((field) => ({ key: field.key, label: field.label, value: field.value })),
    summary: "",
    details: restRequestLines(view, locale),
    before: "",
    after: "",
  };
}

function readWrite(entry: unknown, position: number, locale: Locale): WritePlanWrite | null {
  const item = record(entry);
  if (!item) return null;
  if (isRestTool(item.tool)) return readRestWrite(item, position, locale);
  const tool = text(item.tool);
  const fieldsRecord = record(item.fields) ?? {};
  const fields: WritePlanField[] = Object.entries(fieldsRecord)
    .filter(([key, value]) => key !== "connection" && value !== null && value !== undefined && value !== "")
    .map(([key, value]) => ({ key, label: fieldLabel(key), value: fieldValue(value) }));
  const own = text(item.title);
  const ownTitle = own && !/^execute tool\b/i.test(own) ? own : "";
  const subjectKey = SUBJECT_KEYS.find((key) => typeof fieldsRecord[key] === "string" && text(fieldsRecord[key]));
  const connector = text(item.connector);
  const connection = text(item.connection) || text(fieldsRecord.connection) || (connector ? toolWords(connector) : "");
  const before = item.before === null || item.before === undefined ? "" : fieldValue(item.before);
  const after = item.after === null || item.after === undefined ? "" : fieldValue(item.after);
  return {
    key: `${typeof item.index === "number" ? item.index : position}-${tool}`,
    action: ownTitle || toolWords(tool) || t(locale, "Write", "Schreibvorgang"),
    subject: ownTitle || !subjectKey ? "" : text(fieldsRecord[subjectKey]),
    connection,
    why: text(item.why),
    fields,
    summary: text(item.summary),
    details: Array.isArray(item.details) ? item.details.map((line) => String(line ?? "")).filter((line) => line.trim()) : [],
    before,
    after,
  };
}

function readWrites(raw: unknown, locale: Locale): WritePlanWrite[] {
  return (Array.isArray(raw) ? raw : []).flatMap((entry, index) => {
    const write = readWrite(entry, index, locale);
    return write ? [write] : [];
  });
}

export function countLabel(count: number, locale: Locale = "en"): string {
  return `${count} ${count === 1 ? t(locale, "write", "Schreibvorgang") : t(locale, "writes", "Schreibvorgänge")}`;
}

export function writePlanView(preview: Record<string, unknown> | null | undefined, locale: Locale = "en"): WritePlanView | null {
  if (!preview || typeof preview !== "object" || preview.kind !== "write_plan") return null;
  const writes = readWrites(preview.writes, locale);
  const amends = text(preview.amends);
  const amendment = Boolean(amends);
  return {
    planId: text(preview.plan_id),
    amendment,
    heading: amendment
      ? t(locale, "Confirm a change to the plan", "Planänderung bestätigen")
      : t(locale, "Confirm the write plan", "Schreibplan bestätigen"),
    request: text(preview.request).replace(/\s+/g, " "),
    count: writes.length,
    countLabel: countLabel(writes.length, locale),
    scope: writePlanScope(preview.scope, locale),
    writes,
    confirmed: amendment ? readWrites(preview.confirmed_writes, locale) : [],
    many: writes.length >= COLLAPSE_FROM,
  };
}

export const WRITE_PLAN_NOTE =
  "After you confirm, these writes run without asking again. Anything outside this scope asks again.";

export const writePlanNote = (locale: Locale) => t(locale, WRITE_PLAN_NOTE,
  "Nach deiner Bestätigung laufen diese Schreibvorgänge ohne weitere Nachfrage. Für alles außerhalb dieses Umfangs wird erneut gefragt.");

export type WritePlanDecider = {
  approvedBy?: string | null;
  approvedByName?: string | null;
  currentUserId?: string | null;
};

/** Who decided, as it reads after "by" / "von". */
export function deciderLabel(decider: WritePlanDecider = {}, locale: Locale = "en"): string {
  const by = text(decider.approvedBy);
  const viewer = text(decider.currentUserId);
  if (by && viewer && by === viewer) return t(locale, "you", "dir");
  const name = text(decider.approvedByName);
  if (name) return name;
  return by ? t(locale, "another person", "einer anderen Person") : "";
}

export function writePlanResult(
  status: string | null | undefined,
  view: Pick<WritePlanView, "amendment" | "count">,
  decider: WritePlanDecider = {},
  locale: Locale = "en",
): { label: string; tone: StatusTone } | null {
  const key = String(status || "pending").trim().toLowerCase();
  const who = deciderLabel(decider, locale);
  const by = who ? ` ${t(locale, "by", "von")} ${who}` : "";
  const what = view.amendment ? t(locale, "Change confirmed", "Änderung bestätigt") : t(locale, "Plan confirmed", "Plan bestätigt");
  if (key === "approved") return { label: `${what}${by} · ${countLabel(view.count, locale)}`, tone: "neutral" };
  if (key === "rejected" || key === "denied") return { label: `${t(locale, "Rejected", "Abgelehnt")}${by}`, tone: "neutral" };
  if (key === "expired") return { label: t(locale, "Expired · nothing was written", "Abgelaufen · nichts wurde geschrieben"), tone: "neutral" };
  return null;
}

export function writePlanNotice(writePlan: unknown, locale: Locale = "en"): string | null {
  const plan = record(writePlan);
  if (!plan) return null;
  const writes = Array.isArray(plan.writes) ? plan.writes.length : 0;
  const chips = writePlanScope(plan.scope, locale).flatMap((group) => group.chips.map((chip) => chip.text));
  const shown = chips.slice(0, 3).join(", ");
  const more = chips.length > 3 ? ` +${chips.length - 3}` : "";
  return [
    t(locale, "Write plan confirmed", "Schreibplan bestätigt"),
    countLabel(writes, locale),
    shown ? `${t(locale, "scope", "Umfang")} ${shown}${more}` : "",
  ].filter(Boolean).join(" · ");
}

export function isWritePlanRefusal(result: unknown): boolean {
  const top = record(result);
  if (!top) return false;
  const candidates = [top, record(top.detail), record(top.preview), record(top.error)];
  return candidates.some((item) => WRITE_PLAN_REFUSAL_CODES.has(text(item?.code)));
}
