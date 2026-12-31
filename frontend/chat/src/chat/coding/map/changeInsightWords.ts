import { formatLocaleNumber, text, type Locale } from "../../../i18n/index";
import type { ChangeInsight } from "./api";

type Pair = readonly [english: string, german: string];

const KINDS: Record<string, Pair> = {
  revision_link: ["Linked revision", "Verknüpfte Revision"],
  history: ["From the history", "Aus der Historie"],
  protected: ["Protected configuration · values hidden", "Geschützte Konfiguration · Werte verborgen"],
  decision: ["Recorded decision", "Dokumentierte Entscheidung"],
};

const CHECKS: Record<string, Pair> = {
  sql_index: ["Check the database indexes with a representative query plan", "Datenbankindizes mit einem typischen Abfrageplan prüfen"],
  sql_migration: ["Test the migration and rollback on a disposable database", "Migration und Rollback auf einer temporären Datenbank testen"],
  deployment_pin: ["Compare the deployed artifact with the pinned commit", "Deployment-Artefakt mit dem referenzierten Commit vergleichen"],
  configuration: ["Validate required keys and defaults against the schema", "Pflichtfelder und Standardwerte mit dem Schema abgleichen"],
  regression: ["Check for regressions", "Auf Regressionen prüfen"],
};

// Older history must never read like a statement about the reviewed commit.
const HISTORY: Record<string, Pair> = {
  change_at_revision: ["Change in this commit", "Änderung in diesem Commit"],
  earlier_change: ["Earlier change to this file", "Frühere Änderung an dieser Datei"],
  rationale_at_revision: ["Reason stated in this commit", "Begründung in diesem Commit"],
  earlier_rationale: ["Reason stated in an earlier change", "Begründung in einer früheren Änderung"],
  history_unavailable: ["History unavailable", "Historie nicht verfügbar"],
  history_limit: ["History not read for all files", "Historie nicht für alle Dateien gelesen"],
  linked_history_limit: ["History not read for all linked commits", "Historie nicht für alle verknüpften Commits gelesen"],
};

/** Says that history is missing. It is a note about the answer and not a finding. */
export const isHistoryGap = ({ kind, code }: ChangeInsight) =>
  kind === "history" && (code.endsWith("_unavailable") || code.endsWith("_limit"));

/** An unknown code is shown as it is, so nothing the service reports is hidden. */
export function insightWord(locale: Locale, insight: ChangeInsight): string {
  const { kind, code } = insight;
  if ((kind === "history" || kind === "decision") && Object.hasOwn(HISTORY, code)) return text(locale, ...HISTORY[code]);
  if (isHistoryGap(insight)) return text(locale, "History incomplete", "Historie unvollständig");
  if (kind === "revision_link") return text(locale, "Deployment references this commit", "Deployment verweist auf diesen Commit");
  if (kind === "check") {
    return Object.hasOwn(CHECKS, code) ? text(locale, ...CHECKS[code]) : text(locale, `Suggested check (${code})`, `Vorgeschlagene Prüfung (${code})`);
  }
  return Object.hasOwn(KINDS, kind) ? text(locale, ...KINDS[kind]) : `${kind} (${code})`;
}

/** Only what the service named. A count of zero is a value, an absent one is not. */
export function insightFacts(locale: Locale, insight: ChangeInsight): { label: string; value: string }[] {
  const { commit, ticket, subject, count } = insight;
  const facts: [string, string | null | undefined][] = [
    [text(locale, "Commit", "Commit"), commit === insight.revision ? undefined : commit?.slice(0, 12)],
    [text(locale, "Ticket", "Ticket"), ticket],
    [text(locale, "Subject", "Betreff"), subject],
    [isHistoryGap(insight) ? text(locale, "Affected entries", "Betroffene Einträge") : text(locale, "Count", "Anzahl"),
      count === undefined || count === null ? null : formatLocaleNumber(locale, count)],
  ];
  return facts.flatMap(([label, value]) => (value ? [{ label, value }] : []));
}
