import { useState } from "react";

import { useLocale } from "../../../i18n/index";
import { KindBadge, SurfaceBadges, TrustBadge } from "./SkillBadges";
import { SkillCatalogTree } from "./SkillCatalogTree";
import { SkillUpdateBar } from "./SkillUpdateBar";
import type { DetailTab } from "./useSkillDetail";
import { SURFACES } from "./skillCatalogTypes";
import { categoryLabels, stateBadge, versionLine } from "./skillCatalogModel";
import { skillCatalogWords } from "./skillCatalogText";
import type { CategoryCatalog, SkillList, SkillRow } from "./skillCatalogTypes";
import { EMPTY_FILTERS, SOURCE_FILTERS, STATUS_FILTERS, cutText, filterRows, isRetired } from "./skillListModel";
import type { ListFilters, SourceFilter, StatusFilter, SurfaceFilter } from "./skillListModel";

// The Catalog tab (mock `#tab-catalog`, `renderTree`, `renderRows`): one update bar per entry with an upstream
// update, the category tree with tags, the toolbar filters with active-filter chips, and the entries table. Filtering
// is client-side over the loaded list; the category filter is owned by the page so other tabs can open a category.
export function SkillCatalogList({ list, categories, categoryFilter, onCategoryFilter, onOpen, onNew, onImport, onReviewUpdate }: {
  list: SkillList;
  categories: CategoryCatalog;
  categoryFilter: string;
  onCategoryFilter: (key: string) => void;
  onOpen: (skillId: string, sub?: DetailTab) => void;
  onNew: () => void;
  onImport: () => void;
  onReviewUpdate: (skillId: string) => void;
}) {
  const words = skillCatalogWords(useLocale());
  const [filters, setFilters] = useState<Omit<ListFilters, "category">>(EMPTY_FILTERS);
  const set = (patch: Partial<ListFilters>) => setFilters((current) => ({ ...current, ...patch }));
  const labels = categoryLabels(categories.categories);
  const rows = filterRows(list.items, { ...filters, category: categoryFilter });
  const updates = list.items.filter((row) => row.update_available);
  const chips = [
    categoryFilter ? { label: words.categoryChip(labels[categoryFilter] ?? categoryFilter), clear: () => onCategoryFilter("") } : null,
    filters.tag ? { label: `#${filters.tag}`, clear: () => set({ tag: "" }) } : null,
  ].filter((chip): chip is { label: string; clear: () => void } => chip !== null);

  return (
    <div data-testid="skills-catalog">
      {updates.map((row) => <SkillUpdateBar key={row.id} row={row} onOpen={onOpen} onReviewUpdate={onReviewUpdate} />)}
      <div className="skills__catalog">
        <SkillCatalogTree rows={list.items} categories={categories.categories} category={categoryFilter} tag={filters.tag}
          onCategory={onCategoryFilter} onTag={(tag) => set({ tag })} />
        <div style={{ minWidth: 0 }}>
          <CatalogToolbar filters={filters} onFilter={set} onNew={onNew} onImport={onImport} />
          {chips.length ? (
            <div className="policies__row" style={{ marginBottom: ".5rem" }} data-testid="skills-active-filters">
              {chips.map((chip) => (
                <span key={chip.label} className="admin-policy-chip">{chip.label}
                  <button type="button" className="policies__chip-clear" aria-label={words.clear(chip.label)} onClick={chip.clear}>✕</button></span>
              ))}
            </div>
          ) : null}
          <div className="skills__scroll" tabIndex={0}>
            <table className="admin-panel__table" data-testid="skills-table">
              <thead><tr><th scope="col">{words.entry}</th><th scope="col">{words.category}</th><th scope="col">{words.version}</th><th scope="col">{words.availableIn}</th><th scope="col">{words.source}</th><th scope="col">{words.workspaces}</th><th scope="col">{words.uses}</th></tr></thead>
              <tbody>
                {rows.map((row) => <CatalogRow key={row.id} row={row} onOpen={onOpen} onReviewUpdate={onReviewUpdate} />)}
                {rows.length ? null : (
                  <tr><td colSpan={7}><div className="admin-panel__empty-state" data-testid="skills-empty">{words.noMatch}</div></td></tr>
                )}
              </tbody>
            </table>
          </div>
          <CatalogHint />
        </div>
      </div>
    </div>
  );
}

/** What a skill and an MCP server entry are, and that neither grants permissions. */
function CatalogHint() {
  const locale = useLocale();
  const kind = <span className="skills__kind">{skillCatalogWords(locale).mcpServer}</span>;
  return locale === "de" ? (
    <p className="skills__hint" style={{ marginTop: ".6rem" }}>
      Ein Skill besteht aus veröffentlichten Anweisungen (und optionalen Referenzdateien), die ein Agent lädt, wenn eine Aufgabe
      dazu passt. Einträge mit {kind} stammen aus Plugins, die statt eines Skills einen Server mitbringen; ob er laufen darf,
      entscheidet die MCP-Richtlinie des Arbeitsbereichs. Beide erteilen keine Berechtigungen: Über jedes Werkzeug, das ein Skill
      braucht, entscheiden weiterhin die Werkzeugrichtlinie des Arbeitsbereichs und die Plattformrichtlinien.
    </p>
  ) : (
    <p className="skills__hint" style={{ marginTop: ".6rem" }}>
      A skill is published instructions (and optional reference files) that an agent loads when a task matches. Entries
      marked {kind} come from plugins that bring a server instead of a skill; whether
      one may run is decided by the Workspace MCP policy. Neither grants permissions: every tool a skill needs is still decided
      by the Workspace&apos;s tool policy and the platform policies.
    </p>
  );
}

// Search, the status, surface and source filters, and the two ways to add an entry.
function CatalogToolbar({ filters, onFilter, onNew, onImport }: {
  filters: Omit<ListFilters, "category">;
  onFilter: (patch: Partial<ListFilters>) => void;
  onNew: () => void;
  onImport: () => void;
}) {
  const words = skillCatalogWords(useLocale());
  return (
    <div className="policies__toolbar">
      <input className="admin-users__toolbar-input" placeholder={words.searchPlaceholder} aria-label={words.search}
        value={filters.query} data-testid="skills-search" onChange={(event) => onFilter({ query: event.target.value })} />
      <select className="admin-users__toolbar-select" aria-label={words.status} value={filters.status} data-testid="skills-filter-status"
        onChange={(event) => onFilter({ status: event.target.value as StatusFilter })}>
        {STATUS_FILTERS.map((value) => <option key={value} value={value}>{words.statusOptions[value]}</option>)}
      </select>
      <select className="admin-users__toolbar-select" aria-label={words.availableIn} value={filters.surface} data-testid="skills-filter-surface"
        onChange={(event) => onFilter({ surface: event.target.value as SurfaceFilter })}>
        <option value="">{words.availableAnywhere}</option>
        {SURFACES.map((surface) => <option key={surface} value={surface}>{words.surfaces[surface]}</option>)}
      </select>
      <select className="admin-users__toolbar-select" aria-label={words.source} value={filters.source} data-testid="skills-filter-source"
        onChange={(event) => onFilter({ source: event.target.value as SourceFilter })}>
        {SOURCE_FILTERS.map((value) => <option key={value} value={value}>{words.sourceOptions[value]}</option>)}
      </select>
      <button type="button" className="admin-panel__action-btn" data-testid="skills-new" onClick={onNew}>{words.newSkill}</button>
      <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" data-testid="skills-import" onClick={onImport}>{words.importSkill}</button>
    </div>
  );
}

function CatalogRow({ row, onOpen, onReviewUpdate }: { row: SkillRow; onOpen: (skillId: string) => void; onReviewUpdate: (skillId: string) => void }) {
  const locale = useLocale();
  const words = skillCatalogWords(locale);
  const path = row.category?.path ?? [];
  const states = [row.published?.state, row.open?.state].filter((state): state is NonNullable<typeof state> => Boolean(state));
  return (
    <tr className={`policies__table-row${isRetired(row) ? " admin-panel__row--inactive" : ""}`} data-testid="skills-row" onClick={() => onOpen(row.id)}>
      <td>
        <div className="policies__name skills__mono">{row.name} <KindBadge kind={row.kind} /></div>
        <div className="policies__sub" title={row.description}>{cutText(row.description)}</div>
        {row.tags.length ? <div className="policies__row" style={{ marginTop: ".25rem", flexWrap: "wrap" }}>{row.tags.map((tag) => <span key={tag} className="skills__tag">#{tag}</span>)}</div> : null}
      </td>
      <td className="skills__cat">
        {path.length > 1 ? <>{path.slice(0, -1).join(" / ")} / <b>{path[path.length - 1]}</b></> : path.length ? <b>{path[0]}</b> : <span className="admin-panel__cell--muted">—</span>}
      </td>
      <td>
        <div className="policies__row" style={{ flexWrap: "wrap" }}>
          <span className="skills__mono">{versionLine(row, locale)}</span>
          {states.length ? states.map((state) => <span key={state} className={stateBadge(state)}>{words.states[state]}</span>)
            : <span className={stateBadge("retired")}>{words.states.retired}</span>}
        </div>
      </td>
      <td>
        <SurfaceBadges available={row.available} />
        {row.kind === "mcp_server" ? <div className="policies__sub">{words.mcpOnly}</div> : null}
      </td>
      <td>
        <div className="policies__src">{row.source?.label ?? words.trust.written}</div>
        {row.source ? <div className="skills__trust"><TrustBadge source={row.source} /></div> : null}
        {row.update_available ? (
          <button type="button" className="work-badge work-badge--attention" style={{ marginTop: ".2rem", cursor: "pointer", border: 0 }}
            data-testid="skills-row-update" onClick={(event) => { event.stopPropagation(); onReviewUpdate(row.id); }}>{words.updateAvailable}</button>
        ) : null}
      </td>
      <td>{row.workspaces || <span className="admin-panel__cell--muted">—</span>}</td>
      <td>{row.uses || <span className="admin-panel__cell--muted">—</span>}</td>
    </tr>
  );
}
