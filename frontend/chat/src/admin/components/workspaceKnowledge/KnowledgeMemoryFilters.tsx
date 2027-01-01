import { text, useLocale } from "../../../i18n/index";
import { MEMORY_STATES, PAST_STATES } from "./memoryHistoryModel";
import type { MemoryView } from "./memoryHistoryModel";
import { stateLabel } from "./memoryText";

type FilterProps = { view: MemoryView; show: (next: MemoryView) => void };

// The history switch always stays: an empty list may still have superseded or forgotten entries.
export function KnowledgeMemoryFilters({ view, show, withState }: FilterProps & { withState: boolean }) {
  const locale = useLocale();
  return (
    <div className="knowledge-filters">
      {withState ? (
        <label className="admin-panel__field">
          <span>{text(locale, "State", "Status")}</span>
          <select className="admin-panel__input" value={view.state} data-testid="memory-filter-state"
            onChange={(event) => show({ ...view, state: event.target.value,
              history: view.history || PAST_STATES.includes(event.target.value) })}>
            <option value="">{text(locale, "All states", "Alle Status")}</option>
            {MEMORY_STATES.map((state) => <option key={state} value={state}>{stateLabel(locale, state)}</option>)}
          </select>
        </label>
      ) : null}
      <label className="admin-panel__checkbox">
        <input type="checkbox" checked={view.history} data-testid="memory-filter-history"
          onChange={(event) => show({ ...view, history: event.target.checked,
            state: !event.target.checked && PAST_STATES.includes(view.state) ? "" : view.state })} />
        {text(locale, "Show superseded and forgotten", "Ersetzte und vergessene anzeigen")}
      </label>
    </div>
  );
}

export function KnowledgeMemoryEmpty({ view, show, historyLoaded }: FilterProps & { historyLoaded: boolean }) {
  const locale = useLocale();
  if (view.state) {
    return (
      <div className="admin-panel__empty-state" data-testid="memory-empty">
        {text(locale, "No memory has this state.", "Keine Erinnerung hat diesen Status.")}
        <button type="button" className="admin-panel__action-btn" onClick={() => show({ ...view, state: "" })}>
          {text(locale, "Reset filter", "Filter zurücksetzen")}
        </button>
      </div>
    );
  }
  return (
    <div className="admin-panel__empty-state" data-testid="memory-empty">
      {historyLoaded
        ? text(locale, "Nothing is remembered in this Workspace yet.", "In diesem Workspace ist noch nichts gespeichert.")
        : text(locale, "No current memories in this Workspace.", "Keine aktuellen Erinnerungen in diesem Workspace.")}{" "}
      {text(locale, "Ask the agent to “remember” a preference or a team decision.",
        "Den Agenten bitten, sich eine Vorliebe oder eine Teamentscheidung zu „merken“.")}
    </div>
  );
}
