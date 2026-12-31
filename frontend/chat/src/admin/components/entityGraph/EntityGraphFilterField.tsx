import { formatLocaleNumber, text, useLocale } from "../../../i18n/index";

/** Filters relationships that are already loaded; `shown` and `total` describe this list, never the workspace. */
export function EntityGraphFilterField({ value, onChange, shown, total }: {
  value: string; onChange: (value: string) => void; shown: number; total: number;
}) {
  const locale = useLocale();
  const counts = [formatLocaleNumber(locale, shown), formatLocaleNumber(locale, total)];
  return <div className="kg-filter">
    <input type="search" className="admin-panel__input" value={value} onChange={(event) => onChange(event.target.value)}
      aria-label={text(locale, "Filter these relationships", "Diese Beziehungen filtern")}
      placeholder={text(locale, "Filter by entity, relationship or source", "Nach Entität, Beziehung oder Quelle filtern")} />
    <span className="kg-filter__count" role="status">
      {text(locale, `Showing ${counts[0]} of ${counts[1]}`, `${counts[0]} von ${counts[1]} gezeigt`)}</span>
    {shown ? null : <button type="button" className="admin-panel__action-btn" onClick={() => onChange("")}>
      {text(locale, "Clear filter", "Filter löschen")}</button>}
  </div>;
}
