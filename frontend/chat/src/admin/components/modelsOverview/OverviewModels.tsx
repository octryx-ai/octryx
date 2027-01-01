import { text as t, useLocale } from "../../../i18n/index";
import type { AdminTab } from "../../../features/governance/adminPanelTypes.governance";
import { availableText, priceText, workspaceChanges, type ModelsOverview, type OverviewModel } from "./modelsOverviewModel";
import { failingProvider, filterOverviewModels, missingPrice, overviewProblems } from "./overviewProblems";
import { NO_OVERVIEW_FILTERS, type OverviewFilters } from "./overviewReturn";

const LONG_LIST = 8;

/** Leaves the overview for the page that owns an entry; `rowKey` is the row to return to. */
export type OpenFromOverview = (tab: AdminTab, section?: string, rowKey?: string) => void;

type ModelsProps = {
  view: ModelsOverview;
  filters: OverviewFilters;
  onFilters: (next: OverviewFilters) => void;
  returnedTo: string;
  open: OpenFromOverview;
};

// What needs an admin, above everything else; every line opens the entry that fixes it.
export function OverviewProblems({ view, open }: { view: ModelsOverview; open: OpenFromOverview }) {
  const locale = useLocale();
  const problems = overviewProblems(view, locale);
  if (!problems.length) return null;
  return (
    <section aria-label={t(locale, "Problems", "Probleme")} className="overview-problems" data-testid="overview-problems">
      <h2 className="models-overview__heading">{problems.length} {problems.length === 1 ? t(locale, "problem", "Problem") : t(locale, "problems", "Probleme")}</h2>
      <ul className="overview-problems__list">
        {problems.map((problem) => (
          <li key={problem.id} className="overview-problems__item">
            <span><b>{problem.title}</b>{problem.detail ? <span className="model-catalog__sub"> · {problem.detail}</span> : null}</span>
            <button type="button" className="admin-panel__action-btn" aria-label={`${problem.fix}: ${problem.title}`}
              data-testid={`overview-fix-${problem.id}`} onClick={() => open(problem.tab, problem.section, problem.rowKey)}>{problem.fix}</button>
          </li>
        ))}
      </ul>
    </section>
  );
}

function OverviewFilterBar({ view, filters, onFilters, shown }: Pick<ModelsProps, "view" | "filters" | "onFilters"> & { shown: number }) {
  const locale = useLocale();
  const names = Array.from(new Set(view.models.map((model) => model.provider)));
  const filtered = Boolean(filters.provider) || filters.problemsOnly;
  return (
    <div className="model-catalog__row-group">
      <select className="admin-users__toolbar-select" aria-label={t(locale, "Provider", "Anbieter")} value={filters.provider} data-testid="overview-filter-provider"
        onChange={(event) => onFilters({ ...filters, provider: event.target.value })}>
        <option value="">{t(locale, "All providers", "Alle Anbieter")}</option>
        {names.map((name) => <option key={name} value={name}>{name}</option>)}
      </select>
      <label className="admin-panel__checkbox">
        <input type="checkbox" checked={filters.problemsOnly} data-testid="overview-filter-problems"
          onChange={(event) => onFilters({ ...filters, problemsOnly: event.target.checked })} />
        {t(locale, "Only with a problem", "Nur mit Problem")}
      </label>
      <span className="model-catalog__sub" role="status" data-testid="overview-count">{shown}{t(locale, " of ", " von ")}{view.models.length}{t(locale, " models", " Modellen")}</span>
      {filtered ? (
        <button type="button" className="ds-link-button" data-testid="overview-clear-filters" onClick={() => onFilters(NO_OVERVIEW_FILTERS)}>{t(locale, "Show all", "Alle anzeigen")}</button>
      ) : null}
    </div>
  );
}

function PriceCell({ model, open }: { model: OverviewModel; open: OpenFromOverview }) {
  const locale = useLocale();
  const price = priceText(model);
  if (price) return <>{price}</>;
  if (!missingPrice(model)) {
    return <>{model.cost_source === "governed_free" ? t(locale, "Free (governed)", "Kostenlos (geregelt)")
      : t(locale, "Reported by the gateway", "Vom Gateway gemeldet")}</>;
  }
  return (
    <span>
      <span className="model-catalog__off">{t(locale, "Price missing · ", "Preis fehlt · ")}</span>
      <button type="button" className="sk-link" aria-label={t(locale, `Add a price for ${model.label}`, `Preis für ${model.label} hinzufügen`)}
        onClick={() => open("modelCatalog", model.key, model.key)}>{t(locale, "add", "hinzufügen")}</button>
    </span>
  );
}

function ModelRow({ model, view, returnedTo, open }: { model: OverviewModel } & Pick<ModelsProps, "view" | "returnedTo" | "open">) {
  const locale = useLocale();
  const failing = failingProvider(view.providers, model);
  return (
    <tr data-testid={`overview-model-${model.key}`} tabIndex={model.key === returnedTo ? -1 : undefined}
      className={model.key === returnedTo ? "model-catalog__row--focused" : undefined}>
      <td data-label={t(locale, "Model", "Modell")}>
        <div className="model-catalog__name">{model.label}</div>
        {model.platform_default ? <div className="model-catalog__sub">{t(locale, "Platform default", "Plattformstandard")}</div> : null}
      </td>
      <td data-label={t(locale, "Provider", "Anbieter")}>
        {model.provider}
        {failing ? (
          <div className="overview-problems__mark">{t(locale, "Not reachable ·", "Nicht erreichbar ·")}{" "}
            <button type="button" className="sk-link" data-testid={`overview-model-provider-${model.key}`}
              onClick={() => open("providers", failing.id, model.key)}>{t(locale, "open connection", "Verbindung öffnen")}</button>
          </div>
        ) : null}
      </td>
      <td data-label={t(locale, "Price in / out", "Preis Ein-/Ausgabe")}><PriceCell model={model} open={open} /></td>
      <td data-label={t(locale, "Available in", "Verfügbar in")} className={model.provider_off ? "model-catalog__off" : ""}>{availableText(model, view.workspaces, locale)}</td>
      <td data-label={t(locale, "Workspace changes", "Abweichungen")} className={model.off_in.length || model.default_in.length ? "" : "model-catalog__off"}>{workspaceChanges(model, locale)}</td>
    </tr>
  );
}

// The models a workspace can choose, with their price, where they are available and what the workspaces changed.
export function OverviewModels({ view, filters, onFilters, returnedTo, open }: ModelsProps) {
  const locale = useLocale();
  const models = filterOverviewModels(view, filters);
  const filterable = view.models.length > LONG_LIST || overviewProblems(view).length > 0 || Boolean(filters.provider) || filters.problemsOnly;
  return (
    <section aria-label={t(locale, "Models", "Modelle")}>
      <div className="model-catalog__bar">
        <h2 className="models-overview__heading">{t(locale, "Models workspaces can choose", "Wählbare Modelle für Arbeitsbereiche")}</h2>
        <span className="model-catalog__sub">{t(locale, "Platform default: ", "Plattformstandard: ")}{view.platform_default || "–"}</span>
        <button type="button" className="admin-panel__action-btn" onClick={() => open("modelOrder")}>{t(locale, "Change default", "Standard ändern")}</button>
      </div>
      {filterable ? <OverviewFilterBar view={view} filters={filters} onFilters={onFilters} shown={models.length} /> : null}
      <table className="admin-panel__table model-catalog__table work-cards" data-testid="overview-models">
        <thead>
          <tr>
            <th>{t(locale, "Model", "Modell")}</th>
            <th>{t(locale, "Provider", "Anbieter")}</th>
            <th>{t(locale, "Price in / out per 1M", "Preis Ein-/Ausgabe je 1 Mio.")}</th>
            <th>{t(locale, "Available in", "Verfügbar in")}</th>
            <th>{t(locale, "Workspace changes", "Abweichungen")}</th>
          </tr>
        </thead>
        <tbody>
          {models.map((model) => <ModelRow key={model.key} model={model} view={view} returnedTo={returnedTo} open={open} />)}
          {!models.length && view.models.length ? (
            <tr><td colSpan={5} className="admin-panel__empty">{t(locale, "No model matches the filters.", "Kein Modell entspricht den Filtern.")}</td></tr>
          ) : null}
        </tbody>
      </table>
      <p className="model-catalog__sub">
        {t(locale,
          "Prices come from the provider when it reports them; otherwise you set them once in the Catalog. Usage and budgets use these prices.",
          "Preise stammen vom Anbieter, sofern er sie meldet; andernfalls legen Sie sie einmalig im Katalog fest. Nutzung und Budgets verwenden diese Preise.")}
      </p>
    </section>
  );
}
