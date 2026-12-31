import { currentText, statusText } from "./opsText";
// Observability → Overview: what needs attention, at a glance. Nothing is decided here.
import type { HealthLink, HealthStatus } from "./healthModel";

export type AttentionItem = {
  severity: "danger" | "attention";
  label: string;
  title: string;
  cause: string;
  age: string;
  action: string;
  link: NonNullable<HealthLink>;
};
export type StripEntry = { key: string; label: string; status: HealthStatus; counts: Partial<Record<HealthStatus, number>>; detail: string };
export type OverviewPayload = {
  checked_at: string;
  attention: AttentionItem[];
  health: { summary: Record<HealthStatus, number>; strip: StripEntry[] };
  spend: { month_spend: number; priced_coverage: number | null; since: string };
  decisions_today: { by_outcome: Record<string, number>; total: number; allowed: number };
};

export function attentionBreakdown(items: AttentionItem[]): string {
  const kinds = ["failing", "waiting", "cost"];
  const kindOf = (item: AttentionItem) => kinds.find((kind) => item.label.includes(kind)) ?? "other";
  return [...kinds, "other"]
    .map((kind) => ({ kind, count: items.filter((item) => kindOf(item) === kind).length }))
    .filter(({ count }) => count)
    .map(({ kind, count }) => `${count} ${statusText(kind)}`)
    .join(" · ") || currentText("nothing needs attention", "kein Handlungsbedarf");
}

const UNIT_MINUTES: Record<string, number> = { s: 1 / 60, m: 1, min: 1, h: 60, d: 1440, w: 10080, mo: 43200 };

function ageMinutes(age: string): number {
  const parts = [...(age ?? "").matchAll(/(\d+)\s*(min|mo|[smhdw])/g)];
  return parts.length ? parts.reduce((sum, [, count, unit]) => sum + Number(count) * UNIT_MINUTES[unit], 0) : -1;
}

/** Problems before warnings, the oldest first; an age that cannot be read goes last in its group. */
export function sortAttention(items: AttentionItem[]): AttentionItem[] {
  const rank = (item: AttentionItem) => (item.severity === "danger" ? 0 : 1);
  return [...items].sort((a, b) => rank(a) - rank(b) || ageMinutes(b.age) - ageMinutes(a.age));
}

export const attentionKey = (item: AttentionItem) => [item.severity, item.title, item.cause].join("|");

export function coverageText(coverage: number | null): string {
  if (coverage === null) return currentText("how much of it is priced is not known", "Anteil mit Preisangabe unbekannt");
  if (coverage >= 1) return currentText("all platform-billed tokens are priced", "alle über die Plattform abgerechneten Tokens haben einen Preis");
  return `${Math.max(1, Math.round((1 - coverage) * 100))} ${currentText("% of tokens unpriced → the real figure is higher", "% der Tokens ohne Preis. Die tatsächlichen Kosten sind höher.")}`;
}

export function decisionsBreakdown(byOutcome: Record<string, number>): string {
  const order = ["denied", "needs_approval", "approved", "rejected", "expired", "remedied"];
  const parts = order.filter((key) => byOutcome[key]).map((key) => `${byOutcome[key]} ${statusText(key, key.replace(/_/g, " "))}`);
  return parts.join(" · ") || currentText("no decisions recorded today", "heute keine Entscheidungen erfasst");
}
