import { text, useLocale } from "../../../../i18n/index";
import { availabilityList, availabilityText, refusalText } from "./searchText";

// Which search methods answered, collapsed after the list.
export function SearchAvailability({ states }: { states?: Record<string, string> }) {
  const locale = useLocale();
  const rows = availabilityList(locale, states);
  if (!rows.length) return null;
  return (
    <details className="knowledge-search__availability">
      <summary>{text(locale, "Search availability", "Verfügbarkeit der Suche")}: {availabilityText(locale, rows)}</summary>
      <dl>{rows.map((row) => <div key={row.key}><dt>{row.label}</dt><dd>{row.state}</dd></div>)}</dl>
    </details>
  );
}

// An instance state (storage not set up, not reachable) reads as that state with its next step; any other refusal
// keeps the server's sentence.
export function SearchError({ error, errorState, isAdmin, onRetry }: {
  error: string; errorState?: string | null; isAdmin: boolean; onRetry?: () => void;
}) {
  const locale = useLocale();
  const refusal = refusalText(locale, errorState, isAdmin);
  const retry = onRetry && errorState !== "needs_configuration" ? <button type="button" className="admin-panel__action-btn"
    data-testid="search-retry" onClick={onRetry}>{text(locale, "Try again", "Erneut versuchen")}</button> : null;
  if (!refusal) return <><p className="knowledge-search__error" role="alert">{error}</p>{retry}</>;
  return (
    <div className="knowledge-search__notice" role="status" data-testid="search-refusal">
      <p className="knowledge-search__notice-title">{refusal.title}</p>
      <p>{refusal.text}</p>
      {refusal.link ? <p><a href={refusal.link.href} target="_blank" rel="noopener noreferrer">{refusal.link.label}</a></p> : null}
      {retry ? <div>{retry}</div> : null}
    </div>
  );
}
