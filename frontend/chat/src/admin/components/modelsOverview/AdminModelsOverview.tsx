import { useEffect, useState } from "react";

import { getLocale, text as t, useLocale } from "../../../i18n/index";
import { StatusLabel } from "../../../layout/StatusLabel";
import { useAdminNavigation } from "../../../features/navigation/adminNavigation";
import { TimeText } from "../../../features/format/TimeText";
import { requestAdminSection } from "../../config/adminPageSection";
import "../modelCatalog/modelCatalog.css";
import { loadModelsOverview, providerModelsLine, providerState, type ModelsOverview } from "./modelsOverviewModel";
import { OverviewModels, OverviewProblems, type OpenFromOverview } from "./OverviewModels";
import { NO_OVERVIEW_FILTERS, clearOverviewOrigin, leaveOverview, overviewOrigin } from "./overviewReturn";

// Global › Models: the problems, the providers (each set up the same way), the models a workspace can pick from, and
// every narrowing a workspace made. Read only; edits open the page that owns them (Providers, Catalog, Defaults).
export function AdminModelsOverview() {
  const locale = useLocale();
  const { openAdminTab } = useAdminNavigation();
  const [view, setView] = useState<ModelsOverview | null>(null);
  const [error, setError] = useState("");
  const [origin] = useState(overviewOrigin);
  const [filters, setFilters] = useState(origin?.filters ?? NO_OVERVIEW_FILTERS);

  useEffect(() => {
    let cancelled = false;
    clearOverviewOrigin();
    loadModelsOverview()
      .then((data) => !cancelled && setView(data))
      .catch((reason: unknown) => !cancelled && setError(reason instanceof Error ? reason.message
        : t(getLocale(), "The overview could not be loaded.", "Die Übersicht konnte nicht geladen werden.")));
    return () => { cancelled = true; };
  }, []);

  const returnedTo = origin?.rowKey ?? "";
  useEffect(() => {
    if (!view || !returnedTo || typeof document === "undefined") return;
    const row = document.querySelector<HTMLElement>(`[data-testid="overview-model-${returnedTo}"]`);
    row?.scrollIntoView?.({ block: "center" });
    row?.focus?.({ preventScroll: true });
  }, [view, returnedTo]);

  if (error) return <p className="admin-panel__error" role="alert">{error}</p>;
  if (!view) return <p className="model-catalog__sub">{t(locale, "Loading models…", "Modelle werden geladen …")}</p>;

  const open: OpenFromOverview = (tab, section, rowKey = "") => {
    leaveOverview({ tab, filters, rowKey });
    if (section) requestAdminSection(tab, section);
    openAdminTab(tab);
  };

  return (
    <div className="model-catalog" data-testid="models-overview">
      <p className="model-catalog__sub">
        {t(locale, "Global · applies to all ", "Global · Arbeitsbereiche: ")}{view.workspaces}{t(locale,
          " workspaces. Providers deliver the models; every provider is set up the same way. A workspace can only pick from what is switched on here.",
          ". Anbieter stellen die Modelle bereit; alle werden gleich eingerichtet. Ein Arbeitsbereich kann nur wählen, was hier eingeschaltet ist.")}
      </p>

      <OverviewProblems view={view} open={open} />

      <OverviewProviders providers={view.providers} open={open} />

      <OverviewModels view={view} filters={filters} onFilters={setFilters} returnedTo={returnedTo} open={open} />
    </div>
  );
}

// Every provider, set up the same way: its driver and endpoint, what it loaded, and its state.
function OverviewProviders({ providers, open }: { providers: ModelsOverview["providers"]; open: OpenFromOverview }) {
  const locale = useLocale();
  return (
    <section aria-label={t(locale, "Providers", "Anbieter")} className="models-overview__providers">
      <div className="model-catalog__bar">
        <h2 className="models-overview__heading">{t(locale, "Providers", "Anbieter")}</h2>
        <button type="button" className="admin-panel__action-btn" onClick={() => open("providers")}>{t(locale, "Add or edit providers", "Anbieter hinzufügen oder bearbeiten")}</button>
      </div>
      {providers.map((provider) => {
        const state = providerState(provider, locale);
        return (
          <article className="models-overview__provider" key={provider.id} data-testid={`overview-provider-${provider.id}`}>
            <div className="models-overview__provider-main">
              <div className="model-catalog__name">{provider.name}</div>
              <div className="model-catalog__sub">{[provider.driver, provider.endpoint].filter(Boolean).join(" · ")}</div>
              <div className="model-catalog__sub">
                {providerModelsLine(provider, locale)}
                {provider.loaded_at && provider.state !== "off" ? <>{t(locale, " · loaded ", " · geladen ")}<TimeText value={provider.loaded_at} /></> : null}
              </div>
              {provider.error ? <div className="admin-panel__error">{provider.error}</div> : null}
            </div>
            <StatusLabel label={state.label} tone={state.tone} />
          </article>
        );
      })}
    </section>
  );
}
