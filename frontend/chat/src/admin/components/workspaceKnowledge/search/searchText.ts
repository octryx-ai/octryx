import { text, type Locale } from "../../../../i18n/index";
import {
  availabilityRows, availabilitySummary, hitMetaLine, matchReason, NO_MATCH_TEXT, optionsLabel, resultCountLabel, searchRefusal,
  searchScopeText, type AvailabilityRow, type SearchRefusal, type SearchScope,
} from "../../../../features/workspaceKnowledge/knowledgeSearchPresenter";
import {
  hitPlace, openInLabel, originLabel, TIME_WINDOWS, type HitDate, type TimeWindow,
} from "../../../../features/workspaceKnowledge/search/searchFacets";
import type { SourceStateWord } from "../../../../features/workspaceKnowledge/sources/sourceState";
import type { EvidenceHit } from "../../../../features/workspaceKnowledge/workspaceKnowledgeTypes";

// The German wording of the search page. English stays in the shared presenter, so each sentence has one owner.
// Names, products, versions, sections and unknown codes are data and pass through unchanged.

const METHOD_DE: Record<string, string> = {
  hybrid: "Stichwörter und Bedeutung", lexical: "Nur Stichwörter", vector: "Nur Bedeutung",
};

export function scopeText(locale: Locale, scope: SearchScope): string {
  if (locale === "en") return searchScopeText(scope);
  const products = scope.products.length
    ? `${scope.products.join(", ")}${scope.version ? ` ${scope.version}` : ""}` : "Alle Produkte";
  return ["Dieser Workspace und mit ihm geteiltes Wissen", products, METHOD_DE[scope.mode] ?? scope.mode].join(" · ");
}

const FOUND_BY_DE: Record<string, string> = { lexical: "Stichwörter", vector: "ähnliche Bedeutung", graph: "Beziehungen" };

export function matchText(locale: Locale, hit: Pick<EvidenceHit, "found_by" | "text">, terms: string[]): string {
  if (locale === "en") return matchReason(hit, terms);
  const methods = (hit.found_by ?? []).map((method) => FOUND_BY_DE[method] ?? method.replace(/[_-]+/g, " "));
  if (!methods.length) return "";
  const passage = hit.text.toLowerCase();
  const words = terms.filter((term) => passage.includes(term)).slice(0, 4).map((term) => `„${term}“`);
  const unique = methods.filter((method, index) => methods.indexOf(method) === index);
  return `Gefunden über ${unique.join(" und ")}${words.length ? `; enthält ${words.join(", ")}` : ""}`;
}

export function optionsText(locale: Locale, active: number): string {
  if (locale === "en") return optionsLabel(active);
  return active ? `Optionen (${active} aktiv)` : "Optionen";
}

export function countText(locale: Locale, count: number, query: string): string {
  if (locale === "en") return resultCountLabel(count, query);
  const subject = count === 0 ? "Keine Textstellen" : count === 1 ? "1 Textstelle" : `${count} Textstellen`;
  return `${subject} zu „${query}“`;
}

export function noMatchText(locale: Locale): string {
  return text(locale, NO_MATCH_TEXT,
    "Kein passendes Wissen gefunden. Eine andere Formulierung oder andere Begriffe versuchen. Das heißt nur, dass keine Textstelle passt; es bestätigt oder widerlegt nichts.");
}

export function metaText(locale: Locale, hit: Pick<EvidenceHit, "products" | "version" | "bound" | "workspace">): string {
  if (locale === "en") return hitMetaLine(hit);
  const shared = hit.bound ? `Geteilt aus ${hit.workspace || "einem anderen Workspace"}` : "";
  return [shared, hitMetaLine({ ...hit, bound: false })].filter(Boolean).join(" · ");
}

export function placeText(locale: Locale, hit: Pick<EvidenceHit, "section" | "pages" | "lines" | "source_title">): string {
  if (locale === "en") return hitPlace(hit);
  const range = (pair: [number, number], one: string, many: string) =>
    (pair[0] === pair[1] ? `${one} ${pair[0]}` : `${many} ${pair[0]}–${pair[1]}`);
  return [
    hitPlace({ ...hit, pages: null, lines: null }),
    hit.pages?.length === 2 ? range(hit.pages, "S.", "S.") : "",
    hit.lines?.length === 2 ? range(hit.lines, "Zeile", "Zeilen") : "",
  ].filter(Boolean).join(" · ");
}

export function dateLabel(locale: Locale, label: HitDate["label"]): string {
  return label === "changed" ? text(locale, "changed", "geändert") : text(locale, "received", "empfangen");
}

const ORIGIN_DE: Record<string, string> = { "": "Quellen", upload: "Hochgeladene Dokumente", custom_rest: "REST-API" };

export function originText(locale: Locale, kind: string): string {
  return locale === "de" ? ORIGIN_DE[kind] ?? originLabel(kind) : originLabel(kind);
}

export function openInText(locale: Locale, kind: string): string {
  const english = openInLabel(kind);
  if (locale === "en") return english;
  if (kind === "web") return "Website öffnen";
  return english === openInLabel("") ? "Quelle öffnen" : `In ${originText(locale, kind)} öffnen`;
}

const WINDOW_DE: Record<TimeWindow, string> = {
  any: "Beliebige Zeit", "7d": "Letzte 7 Tage", "30d": "Letzte 30 Tage", "365d": "Letztes Jahr",
};

export function windowText(locale: Locale, value: TimeWindow): string {
  return text(locale, TIME_WINDOWS.find((entry) => entry.value === value)?.label ?? value, WINDOW_DE[value]);
}

const STATE_WORD_DE: Record<SourceStateWord, string> = {
  Syncing: "Wird synchronisiert", "Up to date": "Aktuell", Synced: "Synchronisiert", "Out of date": "Veraltet",
  "Needs attention": "Handlungsbedarf", Paused: "Pausiert", "Never synced": "Nie synchronisiert",
};

export function sourceStateText(locale: Locale, word: SourceStateWord): string {
  return text(locale, word, STATE_WORD_DE[word]);
}

const MODE_DE: Record<string, string> = {
  lexical: "Stichwortsuche", vector: "Bedeutungssuche", graph: "Graphsuche", rerank: "Relevanzsortierung",
};
const STATE_DE: Record<string, string> = {
  ok: "Verfügbar", needs_configuration: "Konfiguration nötig", denied: "Abgelehnt", unavailable: "Nicht verfügbar",
  contract_violation: "Vertragsverletzung", invalid_request: "Ungültige Anfrage",
};

export function availabilityList(locale: Locale, states: Record<string, string> | null | undefined): AvailabilityRow[] {
  const rows = availabilityRows(states);
  if (locale === "en") return rows;
  return rows.map((row) => ({ ...row, label: MODE_DE[row.key] ?? row.label, state: STATE_DE[states?.[row.key] ?? ""] ?? row.state }));
}

export function availabilityText(locale: Locale, rows: AvailabilityRow[]): string {
  if (locale === "en") return availabilitySummary(rows);
  const available = rows.filter((row) => row.ok).length;
  if (rows.length === 1) return rows[0].state;
  return available === rows.length ? `alle ${rows.length} verfügbar` : `${available} von ${rows.length} verfügbar`;
}

export function refusalText(locale: Locale, state: string | null | undefined, isAdmin: boolean): SearchRefusal | null {
  const refusal = searchRefusal(state, isAdmin);
  if (!refusal || locale === "en") return refusal;
  if (state === "unavailable") {
    return { title: "Der Wissensspeicher ist gerade nicht erreichbar", text: "Die Suche gleich noch einmal versuchen." };
  }
  if (!refusal.link) {
    return { title: "Die Wissenssuche ist noch nicht verfügbar",
      text: "Die Administration hat den Wissensspeicher auf dieser Instanz noch nicht eingerichtet." };
  }
  return {
    title: "Der Wissensspeicher ist auf dieser Instanz nicht eingerichtet",
    text: "Suche, Uploads und Synchronisierung brauchen den Objektspeicher der Instanz. Die Installation mit Docker Compose "
      + "richtet ihn beim ersten Start ein; bei einer anderen Installation in der Konfiguration des Deployments setzen und den Server neu starten.",
    link: { href: refusal.link.href, label: "Wissensspeicher einrichten" },
  };
}
