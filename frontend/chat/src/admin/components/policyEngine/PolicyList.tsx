import { useState } from "react";
import type { ReactNode } from "react";

import { text as t, useLocale, type Locale } from "../../../i18n/index";
import { AdminHeaderActions } from "../../../features/navigation/AdminHeaderSlot";
import { PolicySentence } from "../../../features/policyEngine/PolicySentence";
import { formatExactTime, formatRecent } from "../../../features/format/dateTime";
import { ALL_POLICIES, inPolicyScope } from "./policyScopeModel";
import { PolicyScopeBar } from "./PolicyListScope";
import { NO_FILTERS, effectOf, filterPolicies, policyStatus, sourceName } from "../../../features/policyEngine/policyCatalogModel";
import type { ListFilters, PickerEntities, PolicyItem, PolicyView } from "../../../features/policyEngine/policyCatalogModel";

export type MenuEntry = { label: string; onSelect: () => void; disabled?: boolean };

const STATUS_OPTIONS = [["published", "Published", "Veröffentlicht"], ["draft", "Draft", "Entwurf"], ["in_review", "In review", "In Prüfung"]];

function RowMenu({ entries }: { entries: MenuEntry[] }) {
  const locale = useLocale();
  const [open, setOpen] = useState(false);
  return (
    <span className="policies__menu-shell" onClick={(event) => event.stopPropagation()}>
      <button type="button" className="admin-users__row-btn" title={t(locale, "More", "Mehr")} aria-haspopup="menu" aria-expanded={open}
        data-testid="policy-row-menu" onClick={() => setOpen(!open)}>⋯</button>
      {open ? (
        <span className="policies__menu" role="menu" onMouseLeave={() => setOpen(false)}>
          {entries.map((entry) => (
            <button key={entry.label} type="button" role="menuitem" disabled={entry.disabled}
              onClick={() => { setOpen(false); entry.onSelect(); }}>{entry.label}</button>
          ))}
        </span>
      ) : null}
    </span>
  );
}

type PolicyListProps = {
  view: PolicyView;
  filters: ListFilters;
  onFilters: (next: ListFilters) => void;
  entities: PickerEntities;
  groups: string[];
  loadingGenerated: boolean;
  onOpen: (item: PolicyItem) => void;
  menuFor: (item: PolicyItem) => MenuEntry[];
  onNew: () => void;
  onTemplates: (() => void) | null;
  empty: ReactNode;
  newDisabled?: boolean;
};

// The Workspace, connection and connector filters in words, each with the change that clears it.
function activeFilterChips(filters: ListFilters, entities: PickerEntities, locale: Locale) {
  const connectionName = (id: string) => entities.namedConnections.find((item) => item.id === id)?.name
    ?? (id === "default" ? t(locale, "default", "Standard") : t(locale, `unknown connection ${id}`, `unbekannte Verbindung ${id}`));
  const chips: { label: string; clear: Partial<ListFilters> }[] = [];
  if (filters.workspace) chips.push({ label: `Workspace: ${entities.workspaces.find((item) => item.id === filters.workspace)?.name ?? filters.workspace}`, clear: { workspace: "" } });
  if (filters.connection) chips.push({ label: `${t(locale, "Connection", "Verbindung")}: ${connectionName(filters.connection)}`, clear: { connection: "" } });
  if (filters.connector) chips.push({ label: `${t(locale, "Connector", "Konnektor")}: ${entities.connectorFamilies.find((item) => item.id === filters.connector)?.label ?? filters.connector}`, clear: { connector: "" } });
  return chips;
}

// The policy table: name and @id, effect, the who · what · where sentence, scope, status against
// the published version, source, author and last change. Generated baseline rows are read-only and open where they
// are edited. Filters: search, action group, status, Workspace, and the connection/connector of a deep link.
export function PolicyList({ view, filters, onFilters, entities, groups, loadingGenerated, onOpen, menuFor, onNew, onTemplates, empty, newDisabled = false }: PolicyListProps) {
  const locale = useLocale();
  const state = view.version?.state ?? null;
  const set = (patch: Partial<ListFilters>) => onFilters({ ...filters, ...patch });
  const [scope, setScope] = useState(ALL_POLICIES);
  const rows = filterPolicies(view.items, filters, state, entities.namedConnections).filter((item) => inPolicyScope(item, scope));
  const generated = (filters.showGenerated ? filterPolicies(view.generated ?? [], { ...filters, status: "", workspace: "", connection: "", connector: "" }, null) : [])
    .filter((item) => inPolicyScope(item, scope));
  const filtered = Boolean(filters.query || filters.group || filters.status || filters.workspace || filters.connection || filters.connector || scope.source || scope.change);
  const chips = activeFilterChips(filters, entities, locale);

  return (
    <div data-testid="policy-list">
      <PolicyToolbar filters={filters} groups={groups} workspaces={entities.workspaces} set={set} />
      {/* The page's actions sit in the page header like on every other page, so the open help panel
          never covers them; the header wraps when it is narrow. */}
      <AdminHeaderActions>
        {onTemplates ? <button type="button" className="admin-panel__action-btn" data-testid="policy-from-template" onClick={onTemplates}>{t(locale, "From template", "Aus Vorlage")}</button> : null}
        <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" data-testid="policy-new" disabled={newDisabled}
          title={newDisabled ? t(locale, "The draft is in review and frozen.", "Der Entwurf wird geprüft und ist gesperrt.") : undefined}
          onClick={onNew}>{t(locale, "New policy", "Neue Richtlinie")}</button>
      </AdminHeaderActions>
      {chips.length ? (
        <div className="policies__row policies__filters" data-testid="policy-active-filters">
          {chips.map((chip) => (
            <span key={chip.label} className="admin-policy-chip">{chip.label}
              <button type="button" className="policies__chip-clear" aria-label={t(locale, `Clear ${chip.label}`, `${chip.label} entfernen`)} onClick={() => set(chip.clear)}>✕</button></span>
          ))}
        </div>
      ) : null}
      <PolicyScopeBar items={view.items} scope={scope} onScope={setScope} shown={rows.length} filtered={filtered}
        onClear={() => { setScope(ALL_POLICIES); onFilters({ ...NO_FILTERS, showGenerated: filters.showGenerated }); }} />
      {/* Every column fits the page at 1280 and 1440 (fixed layout, long names cut with a tooltip,
          the source beside the @id, the author under the time). With the help open the frame narrows and the
          low-priority columns step back (container queries in policiesPage.css) instead of a sideways scroll. */}
      <div className="policies__table-wrap" data-testid="policy-table-frame">
      <table className="admin-panel__table policies__table" data-testid="policy-table">
        <thead><tr>
          <th scope="col" className="policies__col-name">Name</th>
          <th scope="col" className="policies__col-effect">{t(locale, "Effect", "Wirkung")}</th>
          <th scope="col" className="policies__col-sentence">{t(locale, "Who · What · Where", "Wer · Was · Wo")}</th>
          <th scope="col" className="policies__col-scope">{t(locale, "Scope", "Bereich")}</th>
          <th scope="col" className="policies__col-status">Status</th>
          <th scope="col" className="policies__col-updated">{t(locale, "Updated", "Aktualisiert")}</th>
          <th scope="col" className="policies__col-menu"><span className="classification-policy__sr">{t(locale, "Actions", "Aktionen")}</span></th>
        </tr></thead>
        <tbody>
          {rows.map((item) => <PolicyRow key={item.id} item={item} state={state} menu={menuFor(item)} onOpen={onOpen} />)}
          {generated.map((item) => <GeneratedRow key={`generated-${item.id}`} item={item} onOpen={onOpen} />)}
          {loadingGenerated ? <tr><td colSpan={7} className="admin-panel__cell--muted">{t(locale, "Loading the generated baseline…", "Generierte Grundregeln werden geladen …")}</td></tr> : null}
          {!rows.length && !generated.length && !loadingGenerated ? (
            <tr><td colSpan={7} className="policies__cell-empty">{view.items.length ? <div className="admin-panel__empty-state" data-testid="policy-empty-filtered">{t(locale, "No policies match. Clear the filters or start from a template.", "Keine Richtlinie entspricht den Filtern. Setzen Sie die Filter zurück oder beginnen Sie mit einer Vorlage.")}</div> : empty}</td></tr>
          ) : null}
        </tbody>
      </table>
      </div>
    </div>
  );
}

function PolicyToolbar({ filters, groups, workspaces, set }: {
  filters: ListFilters;
  groups: string[];
  workspaces: PickerEntities["workspaces"];
  set: (patch: Partial<ListFilters>) => void;
}) {
  const locale = useLocale();
  return (
    <div className="policies__toolbar">
      <input className="admin-users__toolbar-input" aria-label={t(locale, "Search policies", "Richtlinien durchsuchen")}
        placeholder={t(locale, "Search name, description, @id, Workspace, connection, tool …", "Name, Beschreibung, @id, Workspace, Verbindung, Werkzeug suchen …")}
        value={filters.query} data-testid="policy-search" onChange={(event) => set({ query: event.target.value })} />
      <select className="admin-users__toolbar-select" value={filters.group} data-testid="policy-filter-group"
        aria-label={t(locale, "Filter by action group", "Nach Aktionsgruppe filtern")} onChange={(event) => set({ group: event.target.value })}>
        <option value="">{t(locale, "All actions", "Alle Aktionen")}</option>
        {groups.map((group) => <option key={group} value={group}>{group}</option>)}
      </select>
      <select className="admin-users__toolbar-select" value={filters.status} data-testid="policy-filter-status"
        aria-label={t(locale, "Filter by status", "Nach Status filtern")} onChange={(event) => set({ status: event.target.value })}>
        <option value="">{t(locale, "Any status", "Jeder Status")}</option>
        {STATUS_OPTIONS.map(([value, label, german]) => <option key={value} value={value}>{t(locale, label, german)}</option>)}
      </select>
      <select className="admin-users__toolbar-select" value={filters.workspace} data-testid="policy-filter-workspace"
        aria-label={t(locale, "Filter by workspace", "Nach Workspace filtern")} onChange={(event) => set({ workspace: event.target.value })}>
        <option value="">{t(locale, "All Workspaces", "Alle Workspaces")}</option>
        {workspaces.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select>
      <label className="policies__row policies__src">
        <input type="checkbox" checked={filters.showGenerated} data-testid="policy-show-generated" onChange={(event) => set({ showGenerated: event.target.checked })} />
        {t(locale, "Show generated baseline", "Generierte Grundregeln anzeigen")}
      </label>
    </div>
  );
}

function PolicyRow({ item, state, menu, onOpen }: { item: PolicyItem; state: string | null; menu: MenuEntry[]; onOpen: (item: PolicyItem) => void }) {
  const locale = useLocale();
  const status = policyStatus(item, state, locale);
  const source = sourceName(item.source, locale);
  return (
    <tr className={`policies__table-row${item.change === "removed" ? " admin-panel__row--inactive" : ""}`} data-testid="policy-row" onClick={() => onOpen(item)}>
      <td className="policies__col-name">
        <div className="policies__name" title={item.description ? `${item.name} — ${item.description}` : item.name}>{item.name}</div>
        <div className="policies__sub" title={`${source} · ${item.id}`}><span className="policies__src">{source}</span> · <span className="admin-policy-inline-code">{item.id}</span></div>
      </td>
      <td className="policies__col-effect"><span className={`work-badge work-badge--${effectOf(item).tone}`} data-testid="policy-row-effect">{effectOf(item, locale).label}</span></td>
      <td className="policies__col-sentence policies__summary">
        <PolicySentence segments={item.sentence} className="policies__summary" />
        {item.warnings.length ? <> <span className="work-badge work-badge--attention" title={item.warnings.map((warning) => warning.message).join(" ")} data-testid="policy-row-warning">!</span></> : null}
      </td>
      <td className="policies__col-scope admin-panel__cell--muted" title={item.scope}>{item.scope}</td>
      <td className="policies__col-status"><span className={`work-badge work-badge--${status.tone}`} data-testid="policy-row-status">{status.label}</span></td>
      <td className="policies__col-updated admin-panel__cell--muted">
        <div title={item.lastChanged?.at ? formatExactTime(item.lastChanged.at) : undefined}>{formatRecent(item.lastChanged?.at)}</div>
        {item.lastChanged?.byName ? <div className="policies__sub" title={item.lastChanged.byName}>{item.lastChanged.byName}</div> : null}
      </td>
      <td className="policies__col-menu"><RowMenu entries={menu} /></td>
    </tr>
  );
}

function GeneratedRow({ item, onOpen }: { item: PolicyItem; onOpen: (item: PolicyItem) => void }) {
  const locale = useLocale();
  return (
    <tr className="policies__table-row admin-panel__row--inactive" data-testid="policy-generated-row" onClick={() => onOpen(item)}>
      <td className="policies__col-name">
        <div className="policies__name policies__name--generated" title={item.id}>{item.id}</div>
        <div className="policies__sub"><span className="policies__src">{sourceName(item.source, locale)} ↗</span>{t(locale, " · read-only · generated", " · schreibgeschützt · generiert")}</div>
      </td>
      <td className="policies__col-effect"><span className={`work-badge work-badge--${effectOf(item).tone}`}>{effectOf(item, locale).label}</span></td>
      <td className="policies__col-sentence policies__summary"><PolicySentence segments={item.sentence} className="policies__summary" /></td>
      <td className="policies__col-scope admin-panel__cell--muted" title={item.scope}>{item.scope}</td>
      <td className="policies__col-status"><span className="work-badge work-badge--neutral">{t(locale, "Generated", "Generiert")}</span></td>
      <td className="policies__col-updated admin-panel__cell--muted">{t(locale, "live", "aktiv")}</td>
      <td className="policies__col-menu" />
    </tr>
  );
}
