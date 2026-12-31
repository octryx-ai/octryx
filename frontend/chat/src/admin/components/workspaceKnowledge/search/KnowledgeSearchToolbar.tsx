import { useRef, type FormEvent, type KeyboardEvent } from "react";

import {
  activeOptionCount, type RelevanceStatus, type SearchScope,
} from "../../../../features/workspaceKnowledge/knowledgeSearchPresenter";
import { text, useLocale } from "../../../../i18n/index";
import { KnowledgeSearchScope } from "./KnowledgeSearchScope";
import { emptyWorkspaceText, modeHintText, searchModes } from "./relevanceText";
import { optionsText } from "./searchText";

export type SearchFields = { query: string; mode: string; products: string; version: string; optionsOpen: boolean };

// One search toolbar (§9.3): a single-line field, the primary "Search" and an "Options" disclosure for
// method, products and version. Enter submits; Escape clears the field, a second Escape leaves it.
export function KnowledgeSearchToolbar({ id, busy, fields, onField, scope, searched, relevance, emptyWorkspace, isAdmin, onSubmit }: {
  id: string;
  busy: boolean;
  fields: SearchFields;
  onField: (patch: Partial<SearchFields>) => void;
  scope: SearchScope;
  searched: SearchScope | null;
  relevance: RelevanceStatus | null;
  emptyWorkspace: boolean;
  isAdmin: boolean;
  onSubmit: () => void;
}) {
  const locale = useLocale();
  const { query, mode, products, version, optionsOpen } = fields;
  const toggleOptions = () => onField({ optionsOpen: !optionsOpen });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    onSubmit();
  };
  return (
    <form className="knowledge-search__toolbar" role="search" onSubmit={submit}>
      <div className="knowledge-search__bar">
        <label htmlFor={`${id}-query`} className="knowledge-search__sr-only">
          {text(locale, "Search this workspace's sources", "Quellen dieses Workspace durchsuchen")}</label>
        <SearchQueryField id={id} query={query} describedBy={emptyWorkspace ? `${id}-hint` : undefined}
          onQuery={(next) => onField({ query: next })} />
        <button type="submit" className="admin-panel__action-btn admin-panel__action-btn--primary"
          disabled={busy || !query.trim()}>{busy ? text(locale, "Searching…", "Suche läuft…") : text(locale, "Search", "Suchen")}</button>
        <button type="button" className="admin-panel__action-btn" aria-expanded={optionsOpen}
          aria-controls={`${id}-options`} onClick={toggleOptions}>
          {optionsText(locale, activeOptionCount({ mode, products, version }))}</button>
      </div>
      <KnowledgeSearchScope scope={scope} searched={searched} open={optionsOpen} controls={`${id}-options`} onToggle={toggleOptions} />
      <SearchOptions id={id} fields={fields} onField={onField} relevance={relevance} />
      {/* No explanatory line under the field; only an empty Workspace says what search still covers. */}
      {emptyWorkspace ? <p id={`${id}-hint`} className="knowledge-search__hint">{emptyWorkspaceText(locale)}</p> : null}
      {/* Only a degraded ranking is worth a line, and only for an admin, who can change it; it is a quiet note, not a
          warning (outsider walkthrough). The active state and the classification live in Options. */}
      {isAdmin && relevance && !relevance.active ? (
        <p className="knowledge-search__hint" data-testid="relevance-status" data-active={relevance.active}>{relevance.text}</p>
      ) : null}
    </form>
  );
}

/** The question field with its icon and the button that empties it. */
function SearchQueryField({ id, query, describedBy, onQuery }: {
  id: string;
  query: string;
  describedBy: string | undefined;
  onQuery: (query: string) => void;
}) {
  const locale = useLocale();
  const input = useRef<HTMLInputElement>(null);
  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key !== "Escape") return;
    event.preventDefault();
    if (query) onQuery("");
    else event.currentTarget.blur();
  };
  // The clear button goes away with the text, so the focus moves to the field.
  const clear = () => {
    onQuery("");
    input.current?.focus();
  };
  return (
    <div className="knowledge-search__field">
      <SearchIcon />
      <input className="knowledge-search__control" ref={input} id={`${id}-query`} type="text" enterKeyHint="search" autoComplete="off" maxLength={2000} required
        aria-describedby={describedBy} value={query}
        placeholder={text(locale, "Ask a question", "Frage stellen")}
        onChange={(event) => onQuery(event.target.value)} onKeyDown={onKeyDown} />
      {query ? <button type="button" className="knowledge-search__clear" aria-label={text(locale, "Clear search", "Suche leeren")}
        onClick={clear}>
        <ClearIcon />
      </button> : null}
    </div>
  );
}

/** The "Options" disclosure: method, products, version and what the ranking does. */
function SearchOptions({ id, fields, onField, relevance }: {
  id: string;
  fields: SearchFields;
  onField: (patch: Partial<SearchFields>) => void;
  relevance: RelevanceStatus | null;
}) {
  const locale = useLocale();
  const { mode, products, version, optionsOpen } = fields;
  return (
    <div id={`${id}-options`} className="knowledge-search__fields" hidden={!optionsOpen}>
      <label>{text(locale, "Search method", "Suchmethode")}
        <select className="knowledge-search__control" value={mode} onChange={(event) => onField({ mode: event.target.value })} aria-describedby={`${id}-mode-hint`}>
          {searchModes(locale).map((entry) => <option key={entry.value} value={entry.value}>{entry.label}</option>)}
        </select>
        <span id={`${id}-mode-hint`} className="knowledge-search__hint" data-testid="search-mode-hint">
          {modeHintText(locale, mode, relevance ? relevance.active : null)}</span>
      </label>
      <label>{text(locale, "Products (optional)", "Produkte (optional)")}
        <input className="knowledge-search__control" value={products} placeholder={text(locale, "Comma-separated product names", "Produktnamen, durch Kommas getrennt")}
          onChange={(event) => onField({ products: event.target.value })} />
      </label>
      <label>{text(locale, "Version (requires a product)", "Version (braucht ein Produkt)")}
        <input className="knowledge-search__control" value={version} disabled={!products.trim()} placeholder={text(locale, "For example: 4.0", "Zum Beispiel: 4.0")}
          onChange={(event) => onField({ version: event.target.value })} />
      </label>
      {relevance ? <p className="knowledge-search__hint knowledge-search__relevance" data-testid="relevance-detail">
        {relevance.text}{relevance.classification ? ` ${relevance.classification}` : ""}</p> : null}
    </div>
  );
}

function SearchIcon() {
  return (
    <svg className="knowledge-search__icon" viewBox="0 0 16 16" aria-hidden="true" focusable="false">
      <circle cx="7" cy="7" r="4.5" fill="none" stroke="currentColor" strokeWidth="1.5" />
      <path d="M10.5 10.5 14 14" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  );
}

function ClearIcon() {
  return (
    <svg viewBox="0 0 16 16" aria-hidden="true" focusable="false">
      <path d="M4.5 4.5 11.5 11.5M11.5 4.5 4.5 11.5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  );
}
