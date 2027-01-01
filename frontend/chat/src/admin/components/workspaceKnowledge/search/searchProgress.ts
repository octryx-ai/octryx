import { text, type Locale } from "../../../../i18n/index";

// The client cannot see which stage runs, so it names the search as a whole.

export const SLOW_AFTER_SECONDS = 10;

export function searchProgressText(elapsedSeconds: number, locale: Locale = "en"): string {
  const searching = text(locale, "Searching the Workspace's sources", "Quellen des Workspace werden durchsucht");
  if (elapsedSeconds < 1) return `${searching}…`;
  if (elapsedSeconds < SLOW_AFTER_SECONDS) return `${searching} · ${elapsedSeconds} s`;
  return text(locale, `Still searching · ${elapsedSeconds} s. This takes longer than usual; the search keeps running.`,
    `Suche läuft noch · ${elapsedSeconds} s. Das dauert länger als üblich; die Suche läuft weiter.`);
}

export function answerProgressText(elapsedSeconds: number, locale: Locale = "en"): string {
  const writing = text(locale, "Writing a short answer", "Kurzantwort wird geschrieben");
  return elapsedSeconds < 1 ? `${writing}…` : `${writing} · ${elapsedSeconds} s`;
}

const STAGE_LABELS: Record<Locale, Record<string, string>> = {
  en: {
    lexical: "keywords", embed: "reading the question", vector_query: "meaning", vector: "meaning", rerank: "ranking",
    resolve: "citations", origin: "sources",
  },
  de: {
    lexical: "Stichwörter", embed: "Frage lesen", vector_query: "Bedeutung", vector: "Bedeutung", rerank: "Sortierung",
    resolve: "Belege", origin: "Quellen",
  },
};

type Timings = Record<string, unknown>;

const finite = (value: unknown): value is number => typeof value === "number" && Number.isFinite(value) && value >= 0;

function secondsText(ms: number, locale: Locale): string {
  const value = (ms / 1000).toFixed(ms < 10_000 ? 1 : 0);
  return `${locale === "de" ? value.replace(".", ",") : value} s`;
}

// Measured apart, embedding and index query make up the combined vector stage, which is then left out.
export function searchTimingText(timings: Timings | null | undefined, locale: Locale = "en"): string {
  if (!timings) return "";
  const nested = timings.stages && typeof timings.stages === "object" ? (timings.stages as Timings) : null;
  const values = nested ?? timings;
  const split = finite(values.vector_query);
  const stages = Object.entries(values)
    .filter((entry): entry is [string, number] => entry[0] !== "total" && finite(entry[1]))
    .filter(([key]) => !(split && key === "vector"))
    .map(([key, ms]) => `${STAGE_LABELS[locale][key] ?? key.replace(/[_-]+/g, " ")} ${secondsText(ms, locale)}`);
  const total = searchTimingSummary(timings, locale);
  if (!total) return stages.length ? `${text(locale, "Search stages", "Suchschritte")}: ${stages.join(" · ")}` : "";
  return stages.length ? `${total} (${stages.join(" · ")})` : total;
}

export function searchTimingSummary(timings: Timings | null | undefined, locale: Locale = "en"): string {
  const total = timings?.total;
  if (!finite(total)) return "";
  return `${text(locale, "Found in", "Gefunden in")} ${secondsText(total, locale)}`;
}
