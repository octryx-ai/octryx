import { useEffect, useId, useRef, useState, type FocusEvent } from "react";

import type { ProjectOption } from "../../chatOptionTypes";
import type { WorkWorkflowDefinition } from "../../features/work/workSyncWorkflowTypes";
import { text, useLocale } from "../../i18n/index";
import { WorkFilterChips } from "./WorkFilterChips";
import { filterName, filterValueText, workFilterChips, type WorkFilterKey } from "./workFilterText";
import type { WorkFilters as WorkFiltersValue } from "./workTypes";
import { EMPTY_WORK_FILTERS, WORK_AUTOMATION_FILTERS, hasActiveFilters } from "./workUtils";

type WorkFiltersBarProps = {
  filters: WorkFiltersValue;
  setFilters: (filters: WorkFiltersValue) => void;
  options: Record<string, string[]>;
  projects: ProjectOption[];
  assigneeLabels: Record<string, string>;
  workflows: WorkWorkflowDefinition[];
};

type SingleKey = { [Key in WorkFilterKey]: WorkFiltersValue[Key] extends string ? Key : never }[WorkFilterKey];
type MultiKey = Exclude<WorkFilterKey, SingleKey>;

export function WorkFiltersBar({ filters, setFilters, options, assigneeLabels, workflows }: WorkFiltersBarProps) {
  const locale = useLocale();
  const searchRef = useRef<HTMLInputElement | null>(null);
  const words = { assigneeLabels, workflows };
  // The pressed chip or reset button is gone afterwards, so the focus moves to the search field.
  const updateFromChips = (next: WorkFiltersValue) => { setFilters(next); searchRef.current?.focus?.(); };
  const secondaryActive = [
    filters.sourceType, filters.sourceProject, filters.workState, filters.syncState, filters.automationMode,
  ].filter(Boolean).length + filters.labels.length + filters.fixVersions.length + filters.sprints.length;
  const labelsOf = (key: WorkFilterKey, values: string[]) =>
    Object.fromEntries(values.map((value) => [value, filterValueText(locale, key, value, words)]));
  const single = (key: SingleKey, values: string[]) => (
    <FilterSelect label={filterName(locale, key)} value={filters[key]} values={values} labels={labelsOf(key, values)}
      onChange={(value) => setFilters({ ...filters, [key]: value })} />
  );
  const multi = (key: MultiKey) => (
    <MultiFilterSelect label={filterName(locale, key)} values={options[key]} labels={labelsOf(key, options[key])}
      selected={filters[key]} onChange={(value) => setFilters({ ...filters, [key]: value })} />
  );
  return (
    <div className="work-area__filters work-area__filters--compact" role="search"
      aria-label={text(locale, "Filter work items", "Vorgänge filtern")}>
      <input
        ref={searchRef}
        type="search"
        value={filters.search}
        onChange={(event) => setFilters({ ...filters, search: event.target.value })}
        placeholder={text(locale, "Search work…", "Vorgänge suchen…")}
        aria-label={text(locale, "Search work", "Vorgänge suchen")}
      />
      {multi("sourceStatuses")}
      {multi("assignees")}
      <details className="work-area__more-filters">
        <summary className="work-area__button">
          {text(locale, "More filters", "Weitere Filter")}{secondaryActive ? ` (${secondaryActive})` : ""}
        </summary>
        <div className="work-area__more-filters-body">
          {single("sourceType", options.sourceTypes)}
          {single("sourceProject", options.sourceProjects)}
          {single("workState", options.workStates)}
          {single("syncState", options.syncStates)}
          {single("automationMode", WORK_AUTOMATION_FILTERS.map((entry) => entry.value))}
          {multi("labels")}
          {multi("fixVersions")}
          {multi("sprints")}
        </div>
      </details>
      {hasActiveFilters(filters) ? (
        <WorkFilterChips chips={workFilterChips(locale, filters, words)}
          onRemove={updateFromChips} onReset={() => updateFromChips(EMPTY_WORK_FILTERS)} />
      ) : null}
    </div>
  );
}

type MultiFilterSelectProps = {
  label: string;
  values: string[];
  labels: Record<string, string>;
  selected: string[];
  onChange: (value: string[]) => void;
};

/** An open menu closes on a click outside it and on Escape, which returns the focus to its trigger. */
function useFilterMenu() {
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const triggerRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    if (!open) return undefined;

    function closeOnOutsideClick(event: MouseEvent) {
      if (!containerRef.current?.contains(event.target as Node)) setOpen(false);
    }

    function closeOnEscape(event: KeyboardEvent) {
      if (event.key !== "Escape") return;
      setOpen(false);
      triggerRef.current?.focus?.();
    }

    document.addEventListener("mousedown", closeOnOutsideClick);
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      document.removeEventListener("mousedown", closeOnOutsideClick);
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, [open]);

  return { open, setOpen, containerRef, triggerRef };
}

function MultiFilterSelect({ label, values, labels, selected, onChange }: MultiFilterSelectProps) {
  const locale = useLocale();
  const { open, setOpen, containerRef, triggerRef } = useFilterMenu();
  const menuId = useId();
  const summary = selected.length === 0 ? label : `${label}: ${selected.length}`;

  // A click on an option's label blurs to nothing and must not close the list before it toggles.
  function closeOnFocusLeaving(event: FocusEvent<HTMLDivElement>) {
    if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget as Node)) setOpen(false);
  }

  function toggleValue(value: string) {
    onChange(selected.includes(value) ? selected.filter((item) => item !== value) : [...selected, value]);
  }

  return (
    <div className="work-filter-multi" ref={containerRef} onBlur={closeOnFocusLeaving}>
      <button
        ref={triggerRef}
        type="button"
        className="work-filter-multi__trigger"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        onClick={() => setOpen((current) => !current)}
      >
        <span>{summary}</span>
        <svg className={`work-filter-multi__chevron${open ? " work-filter-multi__chevron--open" : ""}`} viewBox="0 0 20 20"
          aria-hidden="true" data-testid="work-filter-chevron">
          <path d="M5.75 7.75 10 12.25 14.25 7.75" />
        </svg>
      </button>
      {open ? (
        <div className="work-filter-multi__menu" id={menuId} role="group" aria-label={label}>
          <button type="button" className="work-filter-multi__clear" disabled={!selected.length} onClick={() => onChange([])}>
            {text(locale, `Clear ${label.toLowerCase()}`, "Auswahl aufheben")}
          </button>
          {values.length === 0 ? <span className="work-filter-multi__empty">{text(locale, "No values", "Keine Werte")}</span> : null}
          {values.map((entry) => (
            <label key={entry} className="work-filter-multi__option admin-panel__checkbox">
              <input type="checkbox" checked={selected.includes(entry)} onChange={() => toggleValue(entry)} />
              <span>{labels[entry] || entry}</span>
            </label>
          ))}
        </div>
      ) : null}
    </div>
  );
}

type FilterSelectProps = {
  label: string;
  value: string;
  values: string[];
  labels: Record<string, string>;
  onChange: (value: string) => void;
};

function FilterSelect({ label, value, values, labels, onChange }: FilterSelectProps) {
  return (
    <select className="admin-users__toolbar-select" value={value} aria-label={label} onChange={(event) => onChange(event.target.value)}>
      <option value="">{label}</option>
      {values.map((entry) => (
        <option key={entry} value={entry}>
          {labels[entry] || entry}
        </option>
      ))}
    </select>
  );
}
