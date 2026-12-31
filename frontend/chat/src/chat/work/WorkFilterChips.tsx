import { text, useLocale } from "../../i18n/index";
import type { WorkFilterChip } from "./workFilterText";
import type { WorkFilters } from "./workTypes";

export function WorkFilterChips({ chips, onRemove, onReset }: {
  chips: WorkFilterChip[];
  onRemove: (without: WorkFilters) => void;
  onReset: () => void;
}) {
  const locale = useLocale();
  return (
    <div className="work-filter-chips" role="group" aria-label={text(locale, "Active filters", "Aktive Filter")} data-testid="work-filter-chips">
      {chips.map((chip) => (
        <button key={chip.id} type="button" className="work-area__button work-filter-chips__chip" data-testid="work-filter-chip"
          aria-label={text(locale, `Remove filter ${chip.label}`, `Filter ${chip.label} entfernen`)} onClick={() => onRemove(chip.without)}>
          <span title={chip.label}>{chip.label}</span>
          <svg viewBox="0 0 20 20" aria-hidden="true">
            <path d="M6 6l8 8M14 6l-8 8" />
          </svg>
        </button>
      ))}
      <button type="button" className="work-area__button" data-testid="work-filter-reset" onClick={onReset}>
        {text(locale, "Reset filters", "Filter zurücksetzen")}
      </button>
    </div>
  );
}
