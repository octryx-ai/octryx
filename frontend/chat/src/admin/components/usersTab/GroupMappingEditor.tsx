import { text as t, useLocale } from "../../../i18n/index";
import type { MappingRow } from "./identityMappingRows";
import { mappingProblems, mappingRowProblem } from "./identityMappingRows";

// One mapping list of an identity provider: the external group name typed as the provider sends it, the local roles
// or groups picked by name (never typed ids).
export function GroupMappingEditor({ title, rows, options, onChange, testId }: {
  title: string;
  rows: MappingRow[];
  options: { value: string; label: string }[];
  onChange: (rows: MappingRow[]) => void;
  testId: string;
}) {
  const update = (index: number, next: MappingRow) => onChange(rows.map((row, at) => (at === index ? next : row)));
  const locale = useLocale();
  const problems = mappingProblems(rows, locale);
  return (
    <div className="admin-users__mapping-editor" data-testid={testId}>
      <strong>{title}</strong>
      {rows.length === 0 ? <p className="admin-panel__hint">{t(locale, "No mapping.", "Keine Zuordnung.")}</p> : null}
      {rows.map((row, index) => (
        <div key={index} className={`admin-users__mapping-row${mappingRowProblem(row) ? " is-invalid" : ""}`}>
          <label className="admin-panel__field">
            <span>{t(locale, "External group", "Externe Gruppe")}</span>
            <input value={row.external} aria-invalid={mappingRowProblem(row) ? true : undefined} aria-label={t(locale, `${title}: external group ${index + 1}`, `${title}: externe Gruppe ${index + 1}`)}
              onChange={(event) => update(index, { ...row, external: event.target.value })} />
          </label>
          <div className="admin-users__provider-checks">
            {options.map((option) => (
              <label key={option.value} className="admin-panel__checkbox">
                <input type="checkbox" checked={row.targets.includes(option.value)}
                  onChange={(event) => update(index, {
                    ...row,
                    targets: event.target.checked
                      ? [...row.targets, option.value]
                      : row.targets.filter((target) => target !== option.value),
                  })} />
                {option.label}
              </label>
            ))}
            {options.length === 0 ? <span className="admin-panel__hint">{t(locale, "Nothing to map to yet.", "Noch nichts zum Zuordnen vorhanden.")}</span> : null}
          </div>
          <button type="button" className="admin-panel__action-btn" onClick={() => onChange(rows.filter((_, at) => at !== index))}>
            {t(locale, "Remove", "Entfernen")}
          </button>
        </div>
      ))}
      <div>
        <button type="button" className="admin-panel__action-btn" onClick={() => onChange([...rows, { external: "", targets: [] }])}>
          {t(locale, "Add mapping", "Zuordnung hinzufügen")}
        </button>
      </div>
      {problems.length ? <ul className="admin-panel__error">{problems.map((line) => <li key={line}>{line}</li>)}</ul> : null}
    </div>
  );
}
