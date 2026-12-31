import { useCallback, useEffect, useState } from "react";

import { text, useLocale, type Locale } from "../../../../i18n/index";
import { DataTable, type DataTableColumn } from "../../../../layout/DataTable";
import { FormSection } from "../../../../layout/FormSection";
import { GatewayHealthStatus } from "./GatewayHealthStatus";
import { ModelRouteDrawer } from "./ModelRouteDrawer";
import { ModelRoutesError } from "./ModelRoutesError";
import {
  PROVIDER_TYPE_LABELS, draftFromRoute, emptyDraft, loadModelRoutes,
  type ModelRoute, type ModelRouteDraft, type ModelRoutesPayload,
} from "./modelRoutesApi";

const ERROR_ID = "model-routes-error-help";

const routeColumns = (locale: Locale): DataTableColumn<ModelRoute>[] => [
  { key: "alias", header: text(locale, "Model", "Modell"), render: (route) => route.alias, minWidth: "10rem" },
  { key: "provider", header: text(locale, "Provider", "Anbieter"), render: (route) => PROVIDER_TYPE_LABELS[route.provider_type] ?? "—", nowrap: true },
  { key: "upstream", header: text(locale, "Model ID", "Modell-ID"), render: (route) => route.model || "—", grow: true, clip: "16rem" },
  { key: "class", header: text(locale, "Data class", "Datenklasse"), render: (route) => route.data_policy_class ?? "—", nowrap: true },
  {
    key: "state", header: text(locale, "State", "Zustand"), nowrap: true,
    render: (route) => (
      <span className={`admin-panel__badge${route.state === "ok" ? " admin-panel__badge--active" : ""}`}
        title={route.problem || undefined}>
        {route.state === "ok" ? text(locale, "Ready", "Bereit") : text(locale, "Needs configuration", "Konfiguration nötig")}
      </span>
    ),
  },
];

// Admin › Models: the bundled LiteLLM's models, one table; a row or "Add model" opens the one side panel.
export function ModelRoutesSection() {
  const locale = useLocale();
  const [catalog, setCatalog] = useState<ModelRoutesPayload | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState<{ draft: ModelRouteDraft; editing: boolean } | null>(null);
  const [checked, setChecked] = useState(0);
  const reload = useCallback(() => {
    setError(null);
    setChecked((count) => count + 1);
    loadModelRoutes().then(setCatalog, (failure: unknown) =>
      setError(failure instanceof Error ? failure.message : String(failure)));
  }, []);
  useEffect(reload, [reload]);
  const add = () => catalog && setOpen({
    draft: emptyDraft({ providerType: Object.keys(catalog.provider_types)[0] ?? "",
      dataClass: catalog.data_policy_classes[0] ?? "" }),
    editing: false,
  });
  return (
    <FormSection title={text(locale, "Models (bundled LiteLLM)", "Modelle (mitgeliefertes LiteLLM)")} testId="model-routes">
      <GatewayHealthStatus refreshKey={checked} />
      <div className="admin-panel__form-actions">
        <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary"
          disabled={!catalog} aria-describedby={!catalog && error ? ERROR_ID : undefined} onClick={add}
          data-testid="model-route-add">{text(locale, "Add model", "Modell hinzufügen")}</button>
      </div>
      {error ? <ModelRoutesError id={ERROR_ID} error={error} onRetry={reload} /> : null}
      <DataTable label={text(locale, "Models of the bundled LiteLLM", "Modelle des mitgelieferten LiteLLM")}
        columns={routeColumns(locale)} rows={catalog?.routes ?? []}
        rowKey={(route) => route.alias} loading={!catalog && !error} loadingLabel={text(locale, "models", "Modelle")} onRetry={reload}
        selectedKey={open?.editing ? open.draft.alias : null}
        onOpen={(route) => setOpen({ draft: draftFromRoute(route), editing: true })}
        empty={{ text: error ? text(locale, "The models could not be listed (see above).", "Die Modelle konnten nicht aufgelistet werden (siehe oben).")
          : text(locale, "No model yet. Add the first one to use it in chats and runs.",
            "Noch kein Modell. Fügen Sie das erste hinzu, um es in Chats und Ausführungen zu nutzen.") }} testId="model-routes-table" />
      {open && catalog ? (
        <ModelRouteDrawer draft={open.draft} editing={open.editing} catalog={catalog}
          onClose={() => setOpen(null)} onChanged={reload} />
      ) : null}
    </FormSection>
  );
}
