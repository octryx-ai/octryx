import { issuePack, incidentPack } from "../../../providers/workSources";
import { providerFacts } from "../../../providers/installedFacts";
import { text as say, type Locale } from "../../../i18n/index";

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);
const text = (value: unknown) => (typeof value === "string" ? value.trim() : typeof value === "number" ? String(value) : "");

function intakeErrorText(error: unknown, action: string, subject: string): string {
  const record = isRecord(error) ? error : null;
  if (record?.status === 404) return `This server does not offer ${subject} yet, or the Workspace is not visible to you.`;
  if (record?.status === 403) return `You may not ${action} (Workspace admin or owner needed).`;
  const message = typeof record?.message === "string" && record.message ? record.message : "the request failed";
  return `Could not ${action}: ${message}.`;
}

export function analysisSettingsRequestError(error: unknown, during: "load" | "save", locale: Locale): string {
  if (locale !== "de") return intakeErrorText(error, `${during} the analysis settings`, "the incident analysis settings");
  const record = isRecord(error) ? error : null;
  if (record?.status === 404) return "Dieser Server bietet die Einstellungen der Incident-Analyse noch nicht an, oder der Workspace ist nicht sichtbar.";
  if (record?.status === 403) return "Dafür fehlt die Berechtigung (Admin oder Owner des Workspace nötig).";
  const message = typeof record?.message === "string" && record.message ? record.message : "die Anfrage ist fehlgeschlagen";
  return `Die Analyse-Einstellungen konnten nicht ${during === "load" ? "geladen" : "gespeichert"} werden: ${message}.`;
}

// Unknown keys are refused (422), so only these are sent; model_policy and cost_cap_usd go back as loaded.
// `runner: seat`: the server never starts a run, not even an automatic one.

export type AnalysisRunner = "governed" | "seat";

export type AnalysisSettings = {
  unhandled?: Record<string, unknown>;
  newIncidents: boolean;
  issueLabelOn: boolean;
  issueLabel: string;
  askReporter: boolean;
  runner: AnalysisRunner;
  maxOutputTokens: string;
  modelPolicy: string | null;
  maxCostUsd: number | null;
  canEdit: boolean;
};

export const DEFAULT_ISSUE_LABEL = "octryx";
export const MAX_OUTPUT_TOKENS_MIN = 1024;
export const MAX_OUTPUT_TOKENS_MAX = 32000;
export const MAX_OUTPUT_TOKENS_DEFAULT = 8192;
const LABEL = /^[^\s,]{1,64}$/;
const positive = (value: unknown) => (typeof value === "number" && value > 0 ? value : null);

export function readAnalysisSettings(payload: unknown): AnalysisSettings | null {
  const settings = isRecord(payload) && isRecord(payload.settings) ? payload.settings : payload;
  if (!isRecord(settings) || !isRecord(settings.auto_analyze)) return null;
  const { auto_analyze: remaining } = settings;
  const unhandled = { ...remaining };
  const flag = incidentPack?.incidents?.autoAnalyze;
  const field = issuePack?.issue?.label;
  const label = field ? text(remaining[field]) : "";
  if (flag) delete unhandled[flag];
  if (field) delete unhandled[field];
  return {
    ...(Object.keys(unhandled).length ? { unhandled } : {}),
    newIncidents: flag ? remaining[flag] === true : false,
    issueLabelOn: Boolean(label),
    issueLabel: label || DEFAULT_ISSUE_LABEL,
    askReporter: settings.ask_reporter === true,
    runner: settings.runner === "seat" ? "seat" : "governed",
    maxOutputTokens: text(settings.max_output_tokens) || String(MAX_OUTPUT_TOKENS_DEFAULT),
    modelPolicy: text(settings.model_policy) || null,
    maxCostUsd: positive(settings.cost_cap_usd),
    canEdit: !isRecord(payload) || payload.can_edit !== false,
  };
}

export function analysisSettingsError(settings: AnalysisSettings, locale: Locale = "en"): string | null {
  if (settings.issueLabelOn && !LABEL.test(settings.issueLabel.trim())) {
    const error = providerFacts.find((pack) => pack.analysisLabelError)?.analysisLabelError;
    return error ? say(locale, ...error) : say(locale, "Invalid automation label.", "Ungültiges Automations-Label.");
  }
  const tokens = settings.maxOutputTokens.trim();
  if (!/^\d+$/.test(tokens) || Number(tokens) < MAX_OUTPUT_TOKENS_MIN || Number(tokens) > MAX_OUTPUT_TOKENS_MAX) {
    return say(locale, `Enter the max output tokens as a whole number from ${MAX_OUTPUT_TOKENS_MIN} to ${MAX_OUTPUT_TOKENS_MAX}.`,
      `Bitte die maximalen Ausgabe-Tokens als ganze Zahl von ${MAX_OUTPUT_TOKENS_MIN} bis ${MAX_OUTPUT_TOKENS_MAX} eingeben.`);
  }
  return null;
}

export function analysisSettingsPayload(settings: AnalysisSettings): Record<string, unknown> {
  return {
    model_policy: settings.modelPolicy,
    ...(settings.maxCostUsd !== null ? { cost_cap_usd: settings.maxCostUsd } : {}),
    auto_analyze: {
      ...settings.unhandled,
      ...(incidentPack?.incidents ? { [incidentPack.incidents.autoAnalyze]: settings.newIncidents } : {}),
      ...(issuePack?.issue ? { [issuePack.issue.label]: settings.issueLabelOn ? settings.issueLabel.trim() : null } : {}),
    },
    ask_reporter: settings.askReporter,
    runner: settings.runner,
    max_output_tokens: Number(settings.maxOutputTokens.trim()),
  };
}
