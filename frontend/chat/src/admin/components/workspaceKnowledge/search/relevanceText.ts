import { text, type Locale } from "../../../../i18n/index";
import {
  relevanceStatus, searchHint, searchModeHint, SEARCH_MODES, type RelevanceStatus,
} from "../../../../features/workspaceKnowledge/knowledgeSearchPresenter";

// The search methods and the reranker's state in German; the English wording and the rules stay in the presenter.

const MODE_DE: Record<string, string> = {
  hybrid: "Hybrid: Stichwörter und Bedeutung, nach Relevanz sortiert, wenn der Reranker verfügbar ist",
  lexical: "Stichwort: die genauen Begriffe, nicht nach Relevanz gefiltert",
  vector: "Bedeutung: ähnliche Bedeutung, nicht nach Relevanz gefiltert",
};

export function searchModes(locale: Locale): { value: string; label: string }[] {
  return SEARCH_MODES.map((mode) => ({ value: mode.value, label: text(locale, mode.label, MODE_DE[mode.value] ?? mode.label) }));
}

export function modeHintText(locale: Locale, mode: string, rerank: boolean | null): string {
  if (locale === "en") return searchModeHint(mode, rerank);
  if (mode !== "hybrid") return "Nicht nach Relevanz gefiltert: Ergebnisse passen möglicherweise nur lose zur Frage.";
  if (rerank === true) return "Nach Relevanz sortiert; Textstellen, die der Reranker für irrelevant hält, fehlen.";
  if (rerank === false) {
    return "Die Relevanzsortierung ist nicht verfügbar. Ergebnisse sind nur nach Stichwörtern und Bedeutung sortiert und passen möglicherweise nur lose.";
  }
  return "Nach Relevanz sortiert, wenn der Reranker verfügbar ist.";
}

export function emptyWorkspaceText(locale: Locale): string {
  return text(locale, searchHint(true), "Noch keine Dokumente; die Suche umfasst auch mit diesem Workspace geteiltes Wissen.");
}

const HOLD_DE: Record<string, string> = {
  reranker_not_configured: "auf dieser Instanz ist kein Reranker konfiguriert; der Instanzbetrieb kann einen einrichten",
  reranker_unknown: "der konfigurierte Reranker ist nicht bekannt; der Instanzbetrieb korrigiert die Einstellung",
  region_missing: "auf dieser Instanz ist keine AWS-Region für den Reranker gesetzt; der Instanzbetrieb setzt sie",
  runtime_missing: "diese Instanz erreicht den Reranker nicht; der Instanzbetrieb vervollständigt die Installation",
  workspace_data_classification_missing:
    "dieser Workspace hat keine Datenklassifizierung; die Workspace-Administration setzt sie, oder der Instanzbetrieb setzt einen Instanzstandard",
  workspace_data_classification_unknown:
    "die Datenklassifizierung dieses Workspace ist unbekannt; die Workspace-Administration korrigiert sie",
  data_policy_class_insufficient:
    "die Datenklassifizierung dieses Workspace ist sensibler, als der Reranker erhalten darf; nur eine geänderte Klassifizierung durch die Workspace-Administration oder ein dafür zugelassener Reranker durch den Instanzbetrieb ändert das",
};

const STATE_DE: Record<string, string> = {
  needs_configuration:
    "der Reranker muss konfiguriert werden; Instanzbetrieb oder Workspace-Administration können die Wissenseinstellungen prüfen",
  denied: "die Datenrichtlinie dieses Workspace erlaubt den Reranker nicht; die Workspace-Administration kann die Datenklassifizierung prüfen",
  unavailable: "der Reranker ist gerade nicht erreichbar; später erneut versuchen",
};

const SOURCE_DE: Record<string, string> = {
  workspace: "für diesen Workspace gesetzt", instance_default: "Instanzstandard", unset: "nicht gesetzt",
};

const record = (value: unknown): Record<string, unknown> | null =>
  (typeof value === "object" && value !== null && !Array.isArray(value) ? (value as Record<string, unknown>) : null);
const word = (value: unknown): string => (typeof value === "string" ? value : "");

export function relevanceText(locale: Locale, settings: unknown, searchRerank: string | null | undefined): RelevanceStatus | null {
  const status = relevanceStatus(settings, searchRerank);
  if (!status || locale === "en") return status;
  const reranker = record(record(settings)?.reranker);
  const data = record(record(settings)?.data_classification);
  const effective = word(data?.effective);
  const source = SOURCE_DE[word(data?.source)];
  const classification = data
    ? `Datenklassifizierung: ${effective || "nicht gesetzt"}${effective && source ? ` (${source})` : ""}.` : null;
  if (status.active) return { active: true, text: "Relevanzsortierung aktiv.", classification };
  const state = searchRerank || word(reranker?.state);
  // A stored hold reason explains only the state it was stored with.
  const reason = (word(reranker?.state) === state && HOLD_DE[word(reranker?.hold_reason)]) || STATE_DE[state] || `Reranker-Status ${state}`;
  return { active: false, text: `Relevanzsortierung nicht verfügbar: ${reason}.`, classification };
}
