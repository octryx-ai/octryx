// Delivery outcomes as the backend sums them from dated facts (`/secure-work/outcomes`, an Epic's `/progress`); this
// module only maps and formats them. API dollars and seat use at list price stay two numbers, never one.
export type OutcomeRounds = { "1": number; "2": number; "3": number; "4+": number };
export type Outcome = {
  days: number;
  merged: number;
  firstPassRate: number | null;
  rounds: OutcomeRounds;
  unreviewed: number;
  reviewRoundsAvg: number | null;
  leadHoursAvg: number | null;
  reverted: number;
  revertRate: number | null;
  costApiPerMerged: number | null;
  costSeatPerMerged: number | null;
  firstChecks: number;
  firstGreenRate: number | null;
};
export type EpicOutcome = Outcome & { epicKey: string };
export type WorkspaceOutcome = Outcome & { epics: EpicOutcome[] };
export type OutcomeFact = { label: string; value: string; detail: string };

const EMPTY = "—";
const ROUND_KEYS: (keyof OutcomeRounds)[] = ["1", "2", "3", "4+"];

const record = (value: unknown) => (value && typeof value === "object" ? (value as Record<string, unknown>) : null);
const num = (value: unknown) => (typeof value === "number" && Number.isFinite(value) ? value : 0);
const rate = (value: unknown) => (typeof value === "number" && Number.isFinite(value) ? value : null);

export function workspaceOutcomesPath(workspaceId: string): string {
  return `/api/v1/secure-work/outcomes?project_id=${encodeURIComponent(workspaceId)}`;
}

export function readOutcome(raw: unknown): Outcome | null {
  const payload = record(raw);
  if (!payload) return null;
  const rounds = record(payload.merged_after_rounds) ?? {};
  return {
    days: num(payload.days), merged: num(payload.merged), firstPassRate: rate(payload.first_pass_rate),
    rounds: { "1": num(rounds["1"]), "2": num(rounds["2"]), "3": num(rounds["3"]), "4+": num(rounds["4+"]) },
    unreviewed: num(payload.merged_unreviewed), reviewRoundsAvg: rate(payload.review_rounds_avg),
    leadHoursAvg: rate(payload.lead_hours_avg), reverted: num(payload.reverted), revertRate: rate(payload.revert_rate),
    costApiPerMerged: rate(payload.cost_api_usd_per_merged),
    costSeatPerMerged: rate(payload.cost_seat_equivalent_usd_per_merged),
    firstChecks: num(payload.first_checks), firstGreenRate: rate(payload.first_time_green_rate),
  };
}

export function readWorkspaceOutcome(raw: unknown): WorkspaceOutcome | null {
  const outcome = readOutcome(raw);
  if (!outcome) return null;
  const epics = (Array.isArray(record(raw)?.epics) ? (record(raw)?.epics as unknown[]) : [])
    .map((entry) => {
      const epic = readOutcome(entry);
      const key = record(entry)?.epic_key;
      return epic && typeof key === "string" && key ? { ...epic, epicKey: key } : null;
    })
    .filter((epic): epic is EpicOutcome => epic !== null);
  return { ...outcome, epics };
}

export function percentText(value: number | null): string {
  return value === null ? EMPTY : `${Math.round(value * 100)}%`;
}

export function leadText(hours: number | null): string {
  if (hours === null) return EMPTY;
  return hours < 48 ? `${Math.round(hours * 10) / 10} h` : `${Math.round((hours / 24) * 10) / 10} days`;
}

export function dollarsText(value: number | null): string {
  return value === null ? EMPTY : `$${value.toFixed(2)}`;
}

export function roundsText(outcome: Outcome): string {
  const parts = ROUND_KEYS.map((key) => `${key}: ${outcome.rounds[key]}`);
  return [...parts, ...(outcome.unreviewed ? [`no review: ${outcome.unreviewed}`] : [])].join(" · ");
}

export function hasOutcome(outcome: Outcome): boolean {
  return outcome.merged > 0 || outcome.firstChecks > 0;
}

export function outcomeFacts(outcome: Outcome): OutcomeFact[] {
  return [
    { label: "Merged changes", value: String(outcome.merged), detail: `last ${outcome.days} days` },
    { label: "First pass", value: percentText(outcome.firstPassRate), detail: "merged without a send-back" },
    { label: "Review rounds", value: outcome.reviewRoundsAvg === null ? EMPTY : String(outcome.reviewRoundsAvg),
      detail: roundsText(outcome) },
    { label: "Lead time", value: leadText(outcome.leadHoursAvg), detail: "Work item to merge, on average" },
    { label: "Reverted", value: String(outcome.reverted), detail: `${percentText(outcome.revertRate)} of merged` },
    { label: "Cost per merged change", value: `API ${dollarsText(outcome.costApiPerMerged)}`,
      detail: `Seat use at list price ${dollarsText(outcome.costSeatPerMerged)}` },
    { label: "First check green", value: percentText(outcome.firstGreenRate),
      detail: `of ${outcome.firstChecks} first ${outcome.firstChecks === 1 ? "check" : "checks"}` },
  ];
}
