// How many entities match the search, how many of them this view loaded, and the pages that reach the rest.
import { formatLocaleNumber, text, useLocale, type Locale } from "../../../i18n/index";
import type { EntityGraphPayload } from "./entityGraphTypes";

type Props = {
  payload: EntityGraphPayload | null;
  // 0: the search window (matches with their neighbours and sources); from 1: pages of matching entities.
  page: number;
  loading: boolean;
  onPage: (page: number) => void;
};

const entities = (locale: Locale, count: number) => `${formatLocaleNumber(locale, count)} ${text(locale,
  `matching ${count === 1 ? "entity" : "entities"}`, count === 1 ? "passende Entität" : "passende Entitäten")}`;

function loadedMatches(locale: Locale, count: number): string {
  const shown = formatLocaleNumber(locale, count);
  return text(locale, `${shown} ${count === 1 ? "match" : "matches"} loaded `, `${shown} Treffer geladen `);
}

export function EntityGraphMatchPages({ payload, page, loading, onPage }: Props) {
  const locale = useLocale();
  const matches = payload?.stats?.structured_matches;
  const label = text(locale, "Matching entity pages", "Seiten mit passenden Entitäten");
  if (!page) {
    const loaded = payload?.nodes.filter((node) => node.matched && node.layer !== "evidence" && node.layer !== "extracted").length ?? 0;
    if (!matches || matches.total <= loaded) return null;
    const all = entities(locale, matches.total);
    return <nav className="kg-pages" aria-label={label}>
      <span>{loadedMatches(locale, loaded)}</span>
      <button type="button" className="admin-panel__action-btn" disabled={loading}
        onClick={() => onPage(1)}>{text(locale, `Browse all ${all}`, `Alle ansehen: ${all}`)}</button>
    </nav>;
  }
  // The server answers a page past the end with the last one, so its page number counts, not the requested one.
  const current = matches?.page ?? page;
  const last = matches ? Math.max(1, Math.ceil(matches.total / matches.page_size)) : 0;
  return <nav className="kg-pages" aria-label={label}>
    <button type="button" className="admin-panel__action-btn" onClick={() => onPage(0)}>
      {text(locale, "Back to search results", "Zurück zu den Suchergebnissen")}</button>
    <button type="button" className="admin-panel__action-btn" disabled={loading || current <= 1}
      onClick={() => onPage(current - 1)}>{text(locale, "Previous entities", "Vorherige Entitäten")}</button>
    <span role="status">{matches
      ? ` ${text(locale, `Page ${current} of ${last}`, `Seite ${current} von ${last}`)} · ${entities(locale, matches.total)} `
      : ` ${text(locale, "Page", "Seite")} ${current} `}</span>
    <button type="button" className="admin-panel__action-btn" disabled={loading || !matches?.has_next}
      onClick={() => onPage(current + 1)}>{text(locale, "Next entities", "Nächste Entitäten")}</button>
  </nav>;
}
