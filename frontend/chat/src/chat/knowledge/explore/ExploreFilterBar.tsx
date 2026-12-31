import { text, useLocale } from "../../../i18n/index";
import { useEffect, useState } from "react";
import type { ExploreFilter, FilterOption } from "./exploreModel";

type Props = {
  filter: ExploreFilter;
  // What the type choice means in the current view: "Kind of relationship" (List) or "Entity type" (Graph).
  typeLabel: string;
  typeOptions: FilterOption[];
  originOptions: FilterOption[];
  busy: boolean;
  // False in the Graph view: its legend is the type filter there.
  showType?: boolean;
  onChange: (filter: ExploreFilter) => void;
};

// One filter bar for both Explore views: the name or term applies on submit (it asks the server), the type and
// the origin narrow at once. An origin choice is offered only when the shown items carry their origin.
export function ExploreFilterBar({ filter, typeLabel, typeOptions, originOptions, busy, showType = true, onChange }: Props) {
  const locale = useLocale();
  const [draft, setText] = useState(filter.text);
  useEffect(() => { setText(filter.text); }, [filter.text]);
  return (
    <form className="knowledge-explore__filters" role="search" aria-label={text(locale, "Filter Explore", "Ergebnisse filtern")}
      onSubmit={(event) => { event.preventDefault(); onChange({ ...filter, text: draft.trim() }); }}>
      <label className="knowledge-explore__field knowledge-explore__field--text">
        <span>{text(locale, "Entity or term", "Entität oder Begriff")}</span>
        <input type="search" className="admin-panel__input" value={draft} maxLength={500}
          placeholder={text(locale, "Name or search term", "Name oder Suchbegriff")} onChange={(event) => setText(event.target.value)} />
      </label>
      {showType ? <label className="knowledge-explore__field">
        <span>{typeLabel}</span>
        <select className="admin-panel__input" value={filter.type} disabled={!typeOptions.length && !filter.type}
          onChange={(event) => onChange({ ...filter, type: event.target.value })}>
          <option value="">{text(locale, "All", "Alle")}</option>
          {typeOptions.map((option) => <option key={option.value} value={option.value}>
            {option.label} ({option.count})</option>)}
        </select>
      </label> : null}
      {originOptions.length ? <label className="knowledge-explore__field">
        <span>{text(locale, "Origin", "Herkunft")}</span>
        <select className="admin-panel__input" value={filter.origin}
          onChange={(event) => onChange({ ...filter, origin: event.target.value })}>
          <option value="">{text(locale, "All", "Alle")}</option>
          {originOptions.map((option) => <option key={option.value} value={option.value}>
            {option.label} ({option.count})</option>)}
        </select>
      </label> : null}
      <div className="knowledge-explore__filter-actions">
        <button type="submit" className="admin-panel__action-btn admin-panel__action-btn--primary" disabled={busy}>
          {busy ? text(locale, "Loading…", "Wird geladen…") : text(locale, "Show", "Anzeigen")}</button>
        {filter.text || filter.type || filter.origin ? <button type="button" className="admin-panel__action-btn"
          onClick={() => { setText(""); onChange({ text: "", type: "", origin: "" }); }}>{text(locale, "Clear", "Zurücksetzen")}</button> : null}
      </div>
    </form>
  );
}
