import { useId } from "react";

import {
  activeFacetCount, NO_FACETS, type FacetOption, type SearchFacets, type TimeWindow,
} from "../../../../features/workspaceKnowledge/search/searchFacets";
import { text, useLocale } from "../../../../i18n/index";
import type { OfferedFilters } from "./filterOptions";
import { originText, windowText } from "./searchText";

const without = (list: string[], value: string) => list.filter((entry) => entry !== value);
const toggled = (list: string[], value: string) => (list.includes(value) ? without(list, value) : [...list, value]);

function FacetGroup({ legend, options, chosen, labelOf, onToggle }: {
  legend: string; options: FacetOption[]; chosen: string[]; labelOf?: (value: string) => string; onToggle: (value: string) => void;
}) {
  if (!options.length) return null;
  return (
    <fieldset className="knowledge-search__filter">
      <legend>{legend}</legend>
      {options.map((option) => (
        <label key={option.value} className="admin-panel__checkbox">
          <input type="checkbox" checked={chosen.includes(option.value)} onChange={() => onToggle(option.value)} />
          {labelOf ? labelOf(option.value) : option.label} <span className="knowledge-search__count">{option.count}</span>
        </label>
      ))}
    </fieldset>
  );
}

// The filters above the results, opened on demand: source, space or project, product, time. They narrow the returned
// hits in the browser; only choices that change the list are offered (filterOptions.ts), each with its count.
export function KnowledgeSearchFilters({ id: panelId, offered, facets, onChange }: {
  id?: string;
  offered: OfferedFilters;
  facets: SearchFacets;
  onChange: (next: SearchFacets) => void;
}) {
  const locale = useLocale();
  const id = useId();
  const products = facets.products ?? [];
  return (
    <div id={panelId} role="group" className="knowledge-search__filters" data-testid="search-filters"
      aria-label={text(locale, "Filter results", "Ergebnisse filtern")}>
      <FacetGroup legend={text(locale, "Source", "Quelle")} options={offered.kinds} chosen={facets.kinds}
        labelOf={(kind) => originText(locale, kind)} onToggle={(value) => onChange({ ...facets, kinds: toggled(facets.kinds, value) })} />
      <FacetGroup legend={text(locale, "Space or project", "Bereich oder Projekt")} options={offered.containers} chosen={facets.containers}
        onToggle={(value) => onChange({ ...facets, containers: toggled(facets.containers, value) })} />
      <FacetGroup legend={text(locale, "Product", "Produkt")} options={offered.products} chosen={products}
        onToggle={(value) => onChange({ ...facets, products: toggled(products, value) })} />
      {offered.windows.length ? (
        <label className="admin-panel__field knowledge-search__filter" htmlFor={`${id}-time`}>
          <span>{text(locale, "Time", "Zeitraum")}</span>
          <select id={`${id}-time`} value={facets.within}
            onChange={(event) => onChange({ ...facets, within: event.target.value as TimeWindow })}>
            {(["any", ...offered.windows] as TimeWindow[]).map((value) => <option key={value} value={value}>{windowText(locale, value)}</option>)}
          </select>
        </label>
      ) : null}
    </div>
  );
}

// The chosen filters as removable chips, visible also while the filter panel is folded, so a short list explains itself.
export function KnowledgeActiveFilters({ facets, onChange }: { facets: SearchFacets; onChange: (next: SearchFacets) => void }) {
  const locale = useLocale();
  if (!activeFacetCount(facets)) return null;
  const products = facets.products ?? [];
  const chips = [
    ...facets.kinds.map((value) => ({ key: `kind:${value}`, label: originText(locale, value),
      next: { ...facets, kinds: without(facets.kinds, value) } })),
    ...facets.containers.map((value) => ({ key: `container:${value}`, label: value,
      next: { ...facets, containers: without(facets.containers, value) } })),
    ...products.map((value) => ({ key: `product:${value}`, label: value, next: { ...facets, products: without(products, value) } })),
    ...(facets.within === "any" ? [] : [{ key: "time", label: windowText(locale, facets.within), next: { ...facets, within: "any" as const } }]),
  ];
  return (
    <div role="group" className="knowledge-search__chips" data-testid="search-active-filters"
      aria-label={text(locale, "Active filters", "Aktive Filter")}>
      {chips.map((chip) => (
        <button key={chip.key} type="button" className="knowledge-search__chip" data-testid="search-filter-chip"
          aria-label={text(locale, `Remove filter ${chip.label}`, `Filter ${chip.label} entfernen`)} onClick={() => onChange(chip.next)}>
          {chip.label} <span aria-hidden="true">×</span>
        </button>
      ))}
      <button type="button" className="knowledge-search__toggle" data-testid="search-filters-clear" onClick={() => onChange(NO_FACETS)}>
        {text(locale, "Clear filters", "Filter zurücksetzen")}</button>
    </div>
  );
}
