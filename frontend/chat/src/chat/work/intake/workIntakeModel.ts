import { intakeRules } from "../../../features/work/intake/workIntakeDraft";
import { text, type Locale } from "../../../i18n/index";
import type { IntakeConnection, IntakeSchedule, IntakeSource, IntakeSummary } from "../../../features/work/intake/workIntakeTypes";
import { statusText } from "./intakeRunText";
import { automationTitle, momentText, scheduleTitle } from "./intakeText";

// Pure presentation of the intake overview (no React): the words the page shows for each value.

const SCHEDULE_LABELS: Record<string, string> = {
  manual: "Manual only",
  every_15_min: "Every 15 min",
  hourly: "Hourly",
  every_4_hours: "Every 4 h",
  daily_0600: "Daily 06:00",
};

const AUTOMATION_LABELS: Record<string, string> = {
  needs_review: "Suggest only",
  direct: "Agent may start",
  human_only: "Humans only",
};

export function connectionLabel(connection: Pick<IntakeConnection, "name"> & Partial<IntakeConnection>, locale: Locale = "en"): string {
  const name = connection.name === "default" ? text(locale, "Default connection", "Standardverbindung") : connection.name;
  return connection.scope === "global" ? `${name} (global)` : name;
}

export function scheduleLabel(schedule: IntakeSchedule, locale: Locale = "en"): string {
  if (schedule.preset === "custom") return `${text(locale, "Custom", "Eigener Zeitplan")}: ${schedule.cron ?? ""}`.trim();
  return scheduleTitle(schedule.preset, SCHEDULE_LABELS[schedule.preset] ?? schedule.preset, locale);
}

export function automationLabel(intake: Pick<IntakeSummary, "automation_mode" | "automation_labels">, locale: Locale = "en"): string {
  const mode = intake.automation_mode || "needs_review";
  const label = automationTitle(mode, AUTOMATION_LABELS[mode] ?? mode, locale);
  if (mode !== "direct" || !intake.automation_labels.length) return label;
  return `${label} (${text(locale, "label", "Label")} ${intake.automation_labels.join(", ")})`;
}

/** A scalar the overview sends as stored (Custom REST's `operation`, `role`; backend); "" when unset. */
const oneName = (value: string[] | boolean | string | null | undefined): string => (typeof value === "string" ? value.trim() : "");

export const sourceLabel = (kind: string): string => kind === "custom_rest" ? "Custom REST" : intakeRules(kind)?.label ?? kind;

export function whatLabel(intake: Pick<IntakeSummary, "source_type" | "what">, locale: Locale = "en"): string {
  const what = intake.what;
  const t = (english: string, german: string) => text(locale, english, german);
  const parts = intakeRules(intake.source_type)?.describe(what, t) ?? [];
  if (intake.source_type === "custom_rest") {
    const operation = oneName(what.operation);
    const role = oneName(what.role);
    parts.push(operation ? `Operation ${operation}` : t("No operation", "Keine Operation"));
    if (role) parts.push(`${t("as", "als")} ${role}`);
  }
  if (!parts.length) parts.push(t("Read only", "Nur lesen"));
  if (what.custom_query === true) parts.push(t("custom query", "eigene Abfrage"));
  return parts.join(" · ");
}

const hasProblem = (intake: IntakeSummary) => intake.last_run_status === "failed" || !intake.connection.available;

/** Intakes whose last run failed or whose connection is not available first; otherwise the given order. */
export function problemIntakesFirst(intakes: IntakeSummary[]): IntakeSummary[] {
  return intakes.filter(hasProblem).concat(intakes.filter((intake) => !hasProblem(intake)));
}

export function lastRunLabel(intake: Pick<IntakeSummary, "last_run_at" | "last_run_status">, locale: Locale = "en"): string {
  if (!intake.last_run_status) return text(locale, "Not run yet", "Noch nicht gelaufen");
  const when = momentText(intake.last_run_at, locale);
  const status = statusText(intake.last_run_status, locale);
  return when ? `${status} · ${when}` : status;
}

export function workSourcesSummary(sources: IntakeSource[], locale: Locale = "en"): string {
  const capable = sources.filter((source) => source.work_capable);
  const done = capable.filter((source) => source.work_state === "set_up").length;
  return text(locale, `${done} of ${capable.length} work sources set up`, `${done} von ${capable.length} Arbeitsquellen eingerichtet`);
}

/** The first work source that is connected and synced into Knowledge but has no intake. */
export function gapSource(sources: IntakeSource[]): IntakeSource | null {
  return sources.find((source) => source.work_state === "no_intake" && source.knowledge !== null) ?? null;
}

export function knowledgeLabel(source: IntakeSource, locale: Locale = "en"): string | null {
  if (!source.knowledge) return null;
  const when = momentText(source.knowledge.last_synced_at, locale);
  return when ? text(locale, `synced ${when}`, `synchronisiert: ${when}`) : text(locale, "not synced yet", "noch nicht synchronisiert");
}

export function workLabel(source: IntakeSource, locale: Locale = "en"): string | null {
  if (!source.work) return null;
  const { items: count } = source.work;
  const items = text(locale, `${count} item${count === 1 ? "" : "s"}`, `${count} ${count === 1 ? "Eintrag" : "Einträge"}`);
  const when = momentText(source.work.last_run_at, locale);
  return when ? `${items} · ${text(locale, "last run", "letzter Lauf")} ${when}` : items;
}
