import { presentation } from "../../../providers/presentation";
// What starts an Action, in words (schedulers, inbound webhooks, Work intake). Pure: no React.
import { text, type Locale } from "../../../i18n/index";
import type { PanelTaskRow } from "../taskTypes";

export function startedByLine(task: Pick<PanelTaskRow, "managed_by_work" | "started_by">, locale: Locale = "en"): string {
  if (task.managed_by_work) {
    return text(locale, "Started by Work → Intake (managed there)", "Gestartet durch Work → Intake (dort verwaltet)");
  }
  const starts = task.started_by ?? [];
  if (!starts.length) return text(locale, "Started only with Run now", "Startet nur mit „Jetzt ausführen“");
  const named = starts.map((start) => {
    const kind = start.kind === "webhook" ? text(locale, "webhook", "Webhook") : text(locale, "schedule", "Zeitplan");
    return `${kind} ${start.name} (${start.when}${start.active === "no" ? text(locale, ", paused", ", pausiert") : ""})`;
  });
  return `${text(locale, "Started by", "Gestartet durch")} ${named.join(", ")}`;
}

// The same in a few words for the Actions table (the long sentence pushed Name to 90 px and cut
// "Last run" off); the full sentence stays the cell's tooltip.
export function startedByShort(task: Pick<PanelTaskRow, "managed_by_work" | "started_by">, locale: Locale = "en"): string {
  if (task.managed_by_work) return "Work › Intake";
  const starts = task.started_by ?? [];
  if (!starts.length) return text(locale, "Run now only", "Nur manuell");
  const [first] = starts;
  const kind = first.kind === "webhook" ? "Webhook" : text(locale, "Schedule", "Zeitplan");
  const more = starts.length > 1 ? ` +${starts.length - 1}` : "";
  return `${kind} · ${first.name}${first.active === "no" ? text(locale, " (paused)", " (pausiert)") : ""}${more}`;
}

const ACTION_TYPE_LABELS: Record<string, [english: string, german: string]> = {
  agent_run: ["Agent run", "Agentenlauf"],
  custom: ["Custom", "Benutzerdefiniert"],
  ...presentation("taskNames"),
};

// An Action's type in words (agent_run → "Agent run"); a type this list does not know reads as its words.
export function actionTypeLabel(type: string | null | undefined, locale: Locale = "en"): string {
  const key = String(type ?? "").trim();
  if (!key) return "—";
  const known = ACTION_TYPE_LABELS[key];
  if (known) return text(locale, ...known);
  const words = key.replace(/^secure_work_/, "work ").replace(/[_-]+/g, " ").trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
}
