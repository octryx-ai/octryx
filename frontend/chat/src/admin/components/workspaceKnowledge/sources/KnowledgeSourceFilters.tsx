import type { SourceConnector } from "../../../../features/workspaceKnowledge/connectorTypes";
import type { SourceStateWord } from "../../../../features/workspaceKnowledge/sources/sourceState";
import { text, useLocale } from "../../../../i18n/index";
import { NO_SOURCE_FILTER, type SourceFilter } from "./sourceRowModel";
import { originText, stateLabel } from "./sourceWords";

const STATES: SourceStateWord[] = ["Needs attention", "Out of date", "Syncing", "Up to date", "Synced", "Paused", "Never synced"];

export function KnowledgeSourceFilters({ connectors, filter, onChange }: {
  connectors: SourceConnector[]; filter: SourceFilter; onChange: (filter: SourceFilter) => void;
}) {
  const locale = useLocale();
  const kinds = connectors.map((connector) => connector.kind).filter((kind, index, all) => all.indexOf(kind) === index);
  return (
    <div className="knowledge-filters" role="group" aria-label={text(locale, "Filter sources", "Quellen filtern")}>
      <label className="admin-panel__field">
        <span>{text(locale, "Kind", "Art")}</span>
        <select className="admin-panel__input" value={filter.kind} data-testid="sources-filter-kind"
          onChange={(event) => onChange({ ...filter, kind: event.target.value })}>
          <option value="">{text(locale, "All kinds", "Alle Arten")}</option>
          {kinds.map((kind) => <option key={kind} value={kind}>{originText(locale, kind)}</option>)}
        </select>
      </label>
      <label className="admin-panel__field">
        <span>{text(locale, "State", "Status")}</span>
        <select className="admin-panel__input" value={filter.state} data-testid="sources-filter-state"
          onChange={(event) => onChange({ ...filter, state: event.target.value })}>
          <option value="">{text(locale, "All states", "Alle Status")}</option>
          {STATES.map((state) => <option key={state} value={state}>{stateLabel(locale, state)}</option>)}
        </select>
      </label>
      {filter.kind || filter.state ? <button type="button" className="admin-panel__action-btn knowledge-source__action"
        onClick={() => onChange(NO_SOURCE_FILTER)}>{text(locale, "Reset filters", "Filter zurücksetzen")}</button> : null}
    </div>
  );
}
