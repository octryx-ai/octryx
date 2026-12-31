import { incidentName } from "../../../providers/workSources";
import { providerFacts } from "../../../providers/installedFacts";
import { text, type Locale } from "../../../i18n/index";
import type { AnalysisView } from "./incidentAnalysisTypes";

// The analysis's states, reasons and refusals in words. Server messages, commands and model names stay as they are.

type Words = readonly [english: string, german: string];

export const SEAT_RUNNER_CODE = "analysis_runs_in_seat";

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);
const capitalize = (value: string) => value.charAt(0).toUpperCase() + value.slice(1);

const REASON_TEXT: Record<string, Words> = {
  model_policy_unresolved: ["no model policy is set for the analysis in this Workspace",
    "für die Analyse ist in diesem Workspace keine Modellrichtlinie festgelegt"],
  item_closed: ["closed items are not analysed automatically", "geschlossene Vorgänge werden nicht automatisch analysiert"],
  auto_rate_limited: ["this item was analysed automatically within the last 24 hours",
    "dieser Vorgang wurde in den letzten 24 Stunden bereits automatisch analysiert"],
  analysis_slot_busy: ["an analysis of this item is already running", "eine Analyse dieses Vorgangs läuft bereits"],
  work_item_without_workspace: ["the item belongs to no Workspace", "der Vorgang gehört zu keinem Workspace"],
  analysis_not_json: ["the model did not answer with the analysis format", "das Modell hat nicht im Analyseformat geantwortet"],
  analysis_invalid: ["the model's analysis was incomplete", "die Analyse des Modells war unvollständig"],
  analysis_uncited: ["the analysis cited nothing the tools had shown", "die Analyse belegt nichts mit Ergebnissen der Tools"],
  analysis_runtime_error: ["the analysis run stopped with an error", "der Analyselauf ist mit einem Fehler abgebrochen"],
  budget_exceeded: ["the analysis reached its cost cap for this Workspace", "die Analyse hat die Kostengrenze dieses Workspace erreicht"],
  [SEAT_RUNNER_CODE]: ["this Workspace analyses in each user's own seat session, not on the server",
    "dieser Workspace analysiert in der eigenen Seat-Sitzung der Benutzer, nicht auf dem Server"],
};

const WORKNOTE_REASON_TEXT: Record<string, Words> = {
  ...Object.fromEntries(providerFacts.flatMap((pack) => Object.entries(pack.worknoteReasons ?? {}))),
  external_action_uncertain: ["delivery is uncertain. Check the incident before trying again",
    "die Zustellung ist ungewiss. Vor einem neuen Versuch den Incident prüfen"],
  external_action_in_progress: ["a write is pending. Check its status before sending another note",
    "ein Schreibvorgang steht noch aus. Vor einer weiteren Work Note dessen Status prüfen"],
  emergency_stop: ["the emergency stop is active. No work note was sent", "der Not-Stopp ist aktiv. Es wurde keine Work Note gesendet"],
};

const messageOf = (record: Record<string, unknown> | null, locale: Locale): string =>
  typeof record?.message === "string" && record.message ? record.message
    : text(locale, "the request failed", "die Anfrage ist fehlgeschlagen");

export function reasonText(reason: string | null, locale: Locale = "en"): string {
  if (!reason) return "";
  const known = REASON_TEXT[reason];
  return known ? text(locale, ...known) : text(locale, `refused (${reason})`, `abgelehnt (${reason})`);
}

export function analysisStateText(view: AnalysisView, locale: Locale = "en"): string {
  const say = (english: string, german: string) => text(locale, english, german);
  const why = view.reason ? `: ${reasonText(view.reason, locale)}` : ".";
  if (view.state === "running") return say("Analysis running…", "Analyse läuft…");
  if (view.state === "done") {
    return view.reused ? say("Analysis done (already up to date for this item version).", "Analyse fertig (für diese Version des Vorgangs bereits aktuell).")
      : say("Analysis done.", "Analyse fertig.");
  }
  if (view.state === "failed") return say("The analysis failed", "Die Analyse ist fehlgeschlagen") + why;
  if (view.state === "needs_configuration") return say("The analysis needs configuration", "Die Analyse muss erst konfiguriert werden") + why;
  if (view.state === "denied") return say("The analysis was refused", "Die Analyse wurde abgelehnt") + why;
  if (view.state === "skipped") {
    const skipped = say("Not analysed", "Nicht analysiert") + why;
    return view.reason === SEAT_RUNNER_CODE && view.command ? `${skipped}. ${say("Run", "Ausführen")}: ${view.command}` : skipped;
  }
  return say("No analysis yet.", "Noch keine Analyse.");
}

export function analysisCauseText(view: AnalysisView, locale: Locale = "en"): string | null {
  if (!view.detail || view.state === "done" || view.state === "running" || view.state === "none") return null;
  return `${text(locale, "Cause", "Ursache")}: ${view.detail}`;
}

export function analysisRunnerText(view: AnalysisView, locale: Locale = "en"): string | null {
  if (view.runner !== "seat") return null;
  const model = view.model ? ` (${text(locale, "model", "Modell")} ${view.model})` : "";
  return text(locale, `Ran in a seat session${model}.`, `In einer Seat-Sitzung ausgeführt${model}.`);
}

function requestRefusal(error: unknown, locale: Locale, outcome: string): string {
  const record = isRecord(error) ? error : null;
  if (record?.status === 404) return text(locale, "This server does not offer the incident analysis yet.", "Dieser Server bietet die Incident-Analyse noch nicht an.");
  if (record?.status === 403) return text(locale, "You may not start an analysis in this Workspace.", "Für eine Analyse in diesem Workspace fehlt die Berechtigung.");
  const known = typeof record?.code === "string" ? REASON_TEXT[record.code] : undefined;
  return `${outcome}: ${known ? text(locale, ...known) : messageOf(record, locale)}.`;
}

export const analyzeRefusalText = (error: unknown, locale: Locale = "en"): string =>
  requestRefusal(error, locale, text(locale, "Not started", "Nicht gestartet"));

export const analysisLoadErrorText = (error: unknown, locale: Locale = "en"): string =>
  requestRefusal(error, locale, text(locale, "Not loaded", "Nicht geladen"));

export function worknoteRefusalText(error: unknown, locale: Locale = "en"): string {
  const record = isRecord(error) ? error : null;
  if (record?.status === 404 && !record.code) {
    return text(locale, `This server does not offer work notes to ${incidentName} yet`, `Dieser Server bietet Work Notes an ${incidentName} noch nicht an`);
  }
  if (record?.status === 403) return text(locale, "You may not send work notes in this Workspace", "Für Work Notes in diesem Workspace fehlt die Berechtigung");
  const known = typeof record?.code === "string" ? WORKNOTE_REASON_TEXT[record.code] : undefined;
  return known ? capitalize(text(locale, ...known)) : messageOf(record, locale);
}

const CONFIDENCE_DE: Record<string, string> = { low: "niedrig", medium: "mittel", high: "hoch" };

export const confidenceText = (locale: Locale, confidence: string): string => text(locale, confidence, CONFIDENCE_DE[confidence] ?? confidence);
