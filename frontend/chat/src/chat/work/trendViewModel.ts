// Team trends as the backend reads them from dated facts (`/secure-work/trends`, a brief's `trends`): load per person
// and requests per customer by week, and this month against the last. Names arrive only where the backend resolved one.
export type TrendSubject = {
  key: string;
  kind: "person" | "customer" | "requester" | "team";
  label: string | null;
  opened: number[];
  closed: number[];
  blocked: number;
  cycleDaysAvg: number | null;
};
export type WorkspaceTrends = { weeks: string[]; team: TrendSubject | null; people: TrendSubject[];
  customers: TrendSubject[] };
export type MovedCustomer = { kind: "customer" | "requester"; key: string; label: string | null; now: number;
  before: number; change: "rise" | "fall" };
export type TeamCount = { now: number; before: number };
export type MonthTrends = { days: number; team: Record<"opened" | "closed" | "blocked", TeamCount>;
  customers: MovedCustomer[] };

const KINDS = ["person", "customer", "requester", "team"] as const;
const SHORT_KEY = 6;

const record = (value: unknown) => (value && typeof value === "object" ? (value as Record<string, unknown>) : {});
const num = (value: unknown) => (typeof value === "number" && Number.isFinite(value) ? value : 0);
const text = (value: unknown) => (typeof value === "string" ? value : "");
const counts = (value: unknown, length: number) =>
  Array.from({ length }, (_unused, index) => num(Array.isArray(value) ? value[index] : 0));

export function workspaceTrendsPath(workspaceId: string): string {
  return `/api/v1/secure-work/trends?project_id=${encodeURIComponent(workspaceId)}`;
}

function readSubject(raw: unknown, weeks: number): TrendSubject | null {
  const subject = record(raw);
  const kind = KINDS.find((known) => known === subject.kind);
  if (!kind || !text(subject.key)) return null;
  return { key: text(subject.key), kind, label: text(subject.label) || null, opened: counts(subject.opened, weeks),
    closed: counts(subject.closed, weeks), blocked: num(subject.blocked),
    cycleDaysAvg: typeof subject.cycle_days_avg === "number" ? subject.cycle_days_avg : null };
}

export function readWorkspaceTrends(raw: unknown): WorkspaceTrends {
  const body = record(raw);
  const weeks = (Array.isArray(body.weeks) ? body.weeks : []).map(text).filter(Boolean);
  const subjects = (value: unknown) => (Array.isArray(value) ? value : [])
    .map((entry) => readSubject(entry, weeks.length)).filter((entry): entry is TrendSubject => entry !== null);
  return { weeks, team: readSubject(body.team, weeks.length), people: subjects(body.people),
    customers: subjects(body.customers) };
}

// In the app a resolved name shows; a requester is always marked as one, never passed off as a customer.
export function subjectName(subject: { kind: string; key: string; label: string | null }): string {
  const short = subject.key.startsWith("p:") ? subject.key.slice(2, 2 + SHORT_KEY) : subject.key;
  if (subject.kind === "requester") return subject.label ? `${subject.label} (requester)` : `A requester (${short})`;
  if (subject.kind === "person") return subject.label || `Someone no longer on a recent item (${short})`;
  return subject.label || `A customer (${short})`;
}

export function total(values: number[]): number {
  return values.reduce((sum, value) => sum + value, 0);
}

export function barHeights(values: number[]): number[] {
  const top = Math.max(1, ...values);
  return values.map((value) => Math.round((value / top) * 100));
}

export function readMonthTrends(raw: unknown): MonthTrends | null {
  const body = record(raw);
  if (!raw || typeof body.days !== "number") return null;
  const team = record(body.team);
  const count = (name: string) => ({ now: num(record(team[name]).now), before: num(record(team[name]).before) });
  const customers = (Array.isArray(body.customers) ? body.customers : []).map((entry) => {
    const row = record(entry);
    const kind = row.kind === "requester" ? "requester" : "customer";
    const change = row.change === "fall" ? "fall" : "rise";
    return { kind, key: text(row.key), label: text(row.label) || null, now: num(row.now), before: num(row.before),
      change } as MovedCustomer;
  }).filter((row) => row.key);
  return { days: body.days, team: { opened: count("opened"), closed: count("closed"), blocked: count("blocked") },
    customers };
}

export function changeText(row: MovedCustomer): string {
  if (row.change === "fall") return `fewer requests than the month before (${row.now} against ${row.before})`;
  if (!row.before) return `${row.now} requests, none the month before`;
  return `${Math.round((row.now / row.before) * 10) / 10}× the requests of the month before (${row.now} against ${row.before})`;
}
