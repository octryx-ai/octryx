// The words of the check results and their detail panel in both languages.
import { checkTypeLabel } from "../../../../features/agentsWorkflows/canvas/checkTypeLabels";
import type { Locale } from "../../../../i18n/index";

const EN = {
  title: "Check results",
  about: "Checks run after each workflow turn. If a blocking check fails, chat tries one repair, then shows \"Not verified\"; octryx-claude blocks Stop with the reason.",
  latestOnly: (limit: number) => ` Only the latest ${limit} results are listed.`,
  loading: "Loading check results…",
  empty: "No check results yet. Results appear here after a turn runs a workflow that has checks.",
  noMatch: "No check result matches these filters.",
  filters: "Filters",
  shown: (shown: number, total: number) => `${shown} of ${total} results`,
  byResult: "Check results by result",
  all: "All",
  when: "When",
  session: "Session",
  workflow: "Workflow",
  anyWorkflow: "Any workflow",
  runtime: "Runtime",
  anyRuntime: "Any runtime",
  result: "Result",
  reason: "Reason",
  viewChecks: "View checks",
  panelTitle: (state: string) => `Check result · ${state}`,
  openSession: "Open session",
  openDefinition: "Open workflow definition",
  allWorkflows: "All workflows",
  notRecorded: "Not recorded",
  checks: "Checks",
  noChecks: "This result recorded no single checks.",
  noReason: "The check recorded no further reason.",
  blocking: "blocking",
  advisory: "advisory",
  noWorkflow: "No single workflow in the list has this key: it may be removed, renamed or not visible to you.",
  linksUnavailable: "The workflow list is not available right now, so this result cannot be linked to its definition.",
  outcomeUnknown: "Unknown",
};

const DE: typeof EN = {
  title: "Prüfergebnisse",
  about: "Prüfungen laufen nach jedem Workflow-Turn. Schlägt eine blockierende Prüfung fehl, versucht der Chat eine Korrektur und zeigt danach „Nicht bestätigt“; octryx-claude blockiert Stop mit der Begründung.",
  latestOnly: (limit) => ` Nur die neuesten ${limit} Ergebnisse sind aufgeführt.`,
  loading: "Prüfergebnisse werden geladen…",
  empty: "Noch keine Prüfergebnisse. Sie erscheinen hier, sobald ein Turn einen Workflow mit Prüfungen ausführt.",
  noMatch: "Kein Prüfergebnis passt zu diesen Filtern.",
  filters: "Filter",
  shown: (shown, total) => `${shown} von ${total} Ergebnissen`,
  byResult: "Prüfergebnisse nach Ergebnis",
  all: "Alle",
  when: "Wann",
  session: "Sitzung",
  workflow: "Workflow",
  anyWorkflow: "Alle Workflows",
  runtime: "Laufzeit",
  anyRuntime: "Alle Laufzeiten",
  result: "Ergebnis",
  reason: "Grund",
  viewChecks: "Prüfungen ansehen",
  panelTitle: (state) => `Prüfergebnis · ${state}`,
  openSession: "Sitzung öffnen",
  openDefinition: "Workflow-Definition öffnen",
  allWorkflows: "Alle Workflows",
  notRecorded: "Nicht erfasst",
  checks: "Prüfungen",
  noChecks: "Dieses Ergebnis enthält keine einzelnen Prüfungen.",
  noReason: "Die Prüfung hat keinen weiteren Grund erfasst.",
  blocking: "blockierend",
  advisory: "beratend",
  noWorkflow: "Kein einzelner Workflow in der Liste hat diesen Schlüssel: Er wurde entfernt, umbenannt oder ist für Sie nicht sichtbar.",
  linksUnavailable: "Die Workflow-Liste ist gerade nicht verfügbar, daher fehlt der Link zur Definition.",
  outcomeUnknown: "Unbekannt",
};

export type CheckWords = typeof EN;

export const checkWords = (locale: Locale): CheckWords => (locale === "de" ? DE : EN);

const GERMAN_TYPES: Record<string, string> = {
  tool_called: "Ein Werkzeug wurde aufgerufen",
  tool_not_called: "Ein Werkzeug wurde nicht aufgerufen",
  evidence_count: "Genügend Belege gesammelt",
  artifact_created: "Ein Artefakt wurde erstellt",
  citations_present: "Die Antwort nennt ihre Quellen",
  urls_cited: "Quellen als URLs genannt",
  answer_contains_any: "Die Antwort enthält eine Formulierung",
  field_present: "Ein Feld ist vorhanden",
  test_command_passed: "Der Testbefehl war erfolgreich",
  tests_red: "Tests schlagen zuerst fehl (rot)",
  tests_green: "Tests sind erfolgreich (grün)",
  confirmed_tests_intact: "Bestätigte Tests unverändert",
  ci_green: "CI ist grün",
  reproduces: "Das Problem ist reproduziert",
  review_passed: "Das Review ist bestanden",
  artefact_review_passed: "Das Artefakt-Review ist bestanden",
  slices_merged: "Alle Teilschritte sind zusammengeführt",
  definition_of_ready: "Definition of Ready vollständig",
  specification_ready: "Spezifikation bereit",
  ci_findings_addressed: "CI-Befunde behoben",
  evidence_families: "Alle Belegarten beantwortet",
  judge: "Bewertung (beratend)",
};

export function checkTypeText(locale: Locale, type: string): string {
  return (locale === "de" && GERMAN_TYPES[type]) || checkTypeLabel(type);
}

const GERMAN_OUTCOMES: Record<string, string> = {
  passed: "Bestanden", failed: "Fehlgeschlagen", not_applicable: "Nicht anwendbar", skipped: "Übersprungen",
};

export function outcomeText(locale: Locale, outcome: string): string {
  return (locale === "de" && GERMAN_OUTCOMES[outcome]) || outcome.replace(/_/g, " ") || checkWords(locale).outcomeUnknown;
}
