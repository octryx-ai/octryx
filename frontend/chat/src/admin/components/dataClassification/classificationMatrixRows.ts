// Classification matrix rows, cell values, cell options and cell edits.
import type { Rules } from "../../../features/dataClassification/classificationPolicyModel";
import { familyLabel } from "../../../features/dataClassification/classificationPolicyModel";
import { text as t, type Locale } from "../../../i18n/index";
import { isRecord } from "./classificationValueReaders";

export type CellTone = "yes" | "part" | "no" | "";
type Option = { value: unknown; text: string; tone: CellTone };

export type MatrixRow = {
  key: string;
  family: string;
  label: string;
  sub: string;
  // The stored rule and, for connectors, the family inside it.
  rule: string;
  connector?: string;
  derived?: boolean;
  notEnforced?: boolean;
  // The generated policy id suffix (`classification:<level>:<suffix>`), for "View policy".
  policySuffix: string;
  options: Option[];
};

export const allowedText = (locale: Locale) => t(locale, "Allowed", "Erlaubt");
export const offText = (locale: Locale) => t(locale, "Off", "Aus");

const allowedOff = (locale: Locale): Option[] => [
  { value: true, text: allowedText(locale), tone: "yes" },
  { value: false, text: offText(locale), tone: "no" },
];
const connectorOptions = (locale: Locale): Option[] => [
  { value: "read_write", text: t(locale, "Read & write", "Lesen und schreiben"), tone: "yes" },
  { value: "read", text: t(locale, "Read only", "Nur lesen"), tone: "part" },
  { value: "none", text: t(locale, "None", "Kein Zugriff"), tone: "no" },
];
const daysText = (days: number, locale: Locale) => t(locale, `${days} days`, `${days} ${days === 1 ? "Tag" : "Tage"}`);
export const RETENTION_CHOICES: (number | null)[] = [null, 365, 180, 90, 30];

/** The matrix rows; connector families come from the server (their order), so a new family needs no UI change. */
export function matrixRows(families: string[], locale: Locale = "en"): MatrixRow[] {
  const models = t(locale, "Models", "Modelle");
  const codingTools = t(locale, "Coding tools", "Coding-Werkzeuge");
  const knowledge = t(locale, "Knowledge", "Wissen");
  const connectors = t(locale, "Connectors", "Konnektoren");
  return [
    { key: "models", family: models, label: t(locale, "Models cleared", "Freigegebene Modelle"),
      sub: t(locale, "derived from each model's clearance", "aus der Freigabe jedes Modells abgeleitet"), rule: "allowed_model_aliases",
      derived: true, policySuffix: "model-aliases", options: [] },
    { key: "gateway", family: models, label: t(locale, "Company gateway required", "Unternehmens-Gateway erforderlich"),
      sub: t(locale, "every model call governed", "jeder Modellaufruf wird gesteuert"), rule: "requires_governed_routing",
      policySuffix: "requires-governed-routing",
      options: [{ value: false, text: t(locale, "Not required", "Nicht erforderlich"), tone: "yes" },
        { value: true, text: t(locale, "Required", "Erforderlich"), tone: "no" }] },
    { key: "seat", family: codingTools, label: t(locale, "Claude Code seat", "Claude-Code-Seat"),
      sub: t(locale, "members' own seats", "eigene Seats der Mitglieder"), rule: "seat_allowed",
      policySuffix: "seat-not-allowed", options: allowedOff(locale) },
    { key: "device", family: codingTools, label: t(locale, "Device runs", "Ausführung auf Geräten"),
      sub: t(locale, "runs on paired devices", "läuft auf gekoppelten Geräten"), rule: "device_runs_allowed",
      policySuffix: "device-runs-not-allowed", options: allowedOff(locale) },
    { key: "reranker", family: knowledge, label: "Reranker", sub: t(locale, "remote reranking", "externes Reranking"), rule: "reranker_allowed",
      policySuffix: "reranker-forbidden", options: allowedOff(locale) },
    { key: "embeddings", family: knowledge, label: t(locale, "Remote embeddings", "Externe Embeddings"), sub: "", rule: "remote_embeddings_allowed",
      policySuffix: "remote-embeddings-forbidden", options: allowedOff(locale) },
    ...families.map((family): MatrixRow => ({
      key: `connector:${family}`, family: connectors, label: familyLabel(family), sub: "", rule: "connectors", connector: family,
      policySuffix: `connector:${family}:`, options: connectorOptions(locale),
    })),
    { key: "logs", family: connectors, label: t(locale, "Log tools", "Log-Werkzeuge"),
      sub: t(locale, "blocked until sensitive data in logs can be masked", "blockiert, bis sensible Daten in Logs maskiert werden können"),
      rule: "log_masking_required", policySuffix: "log-masking-not-available",
      options: [{ value: false, text: allowedText(locale), tone: "yes" }, { value: true, text: t(locale, "Blocked", "Blockiert"), tone: "no" }] },
    { key: "retention", family: t(locale, "Retention", "Aufbewahrung"), label: t(locale, "Transcript retention", "Aufbewahrung der Transkripte"), sub: "",
      rule: "transcript_retention_days", notEnforced: true, policySuffix: "transcript-retention",
      options: RETENTION_CHOICES.map((days) => ({
        value: days, text: days === null ? t(locale, "Unlimited", "Unbegrenzt") : daysText(days, locale), tone: "" as CellTone,
      })) },
  ];
}

export function cellValue(row: MatrixRow, rules: Rules | undefined): unknown {
  if (!rules) return undefined;
  if (row.connector) return isRecord(rules.connectors) ? rules.connectors[row.connector] ?? "read_write" : "read_write";
  return rules[row.rule];
}

export function cellDisplay(row: MatrixRow, value: unknown, locale: Locale = "en"): { text: string; tone: CellTone } {
  if (row.derived) {
    if (!Array.isArray(value)) return { text: t(locale, "All cleared", "Alle freigegeben"), tone: "yes" };
    if (!value.length) return { text: t(locale, "None", "Keine"), tone: "no" };
    const one = value.length === 1;
    return { text: t(locale, `${value.length} ${one ? "model" : "models"}`, `${value.length} ${one ? "Modell" : "Modelle"}`), tone: "part" };
  }
  const option = row.options.find((item) => item.value === value);
  if (option) return { text: option.text, tone: row.notEnforced ? "" : option.tone };
  if (row.rule === "transcript_retention_days" && typeof value === "number") return { text: daysText(value, locale), tone: "" };
  return { text: "–", tone: "" };
}

/** The options a cell may take: retention keeps a stored custom number of days. */
export function cellOptions(row: MatrixRow, value: unknown, locale: Locale = "en"): Option[] {
  if (row.rule === "transcript_retention_days" && typeof value === "number" && !RETENTION_CHOICES.includes(value)) {
    return [...row.options, { value, text: daysText(value, locale), tone: "" }];
  }
  return row.options;
}

export type LevelRules = { level: string; rules: Rules };

export function setCell(levels: LevelRules[], level: string, row: MatrixRow, value: unknown): LevelRules[] {
  return levels.map((item) => {
    if (item.level !== level) return item;
    if (row.connector) {
      const connectors = isRecord(item.rules.connectors) ? item.rules.connectors : {};
      return { level, rules: { ...item.rules, connectors: { ...connectors, [row.connector]: value } } };
    }
    return { level, rules: { ...item.rules, [row.rule]: value } };
  });
}

export function policiesForCell(policies: { id: string; text: string }[], level: string, row: MatrixRow) {
  const prefix = `classification:${level}:${row.policySuffix}`;
  return policies.filter((policy) => (row.connector ? policy.id.startsWith(prefix) : policy.id === prefix));
}

export const levelLabelOf = (key: string, labels: Record<string, string> = {}) =>
  labels[key] || (key ? key.charAt(0).toUpperCase() + key.slice(1).replace(/_/g, " ") : key);
