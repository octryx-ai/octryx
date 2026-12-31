import { useEffect, useRef, useState } from "react";

import { text, useLocale } from "../../../i18n/index";
import { takeAdminSection } from "../../config/adminPageSection";
import { BackToOverview } from "../modelsOverview/BackToOverview";
import { ModelCatalogDrawer } from "./ModelCatalogDrawer";
import { ModelCatalogSyncDrawer } from "./ModelCatalogSyncDrawer";
import { CatalogBar, CatalogTable } from "./ModelCatalogParts";
import { filterRows, sortRows } from "./modelCatalogContract";
import type { CatalogRow } from "./modelCatalogContract";
import { modelToFocus } from "./modelFocus";
import { useModelCatalog } from "./useModelCatalog";
import "./modelCatalog.css";
import { LoadingState } from "../../../layout/LoadingState";

// Runtime → Models → Model catalog: every callable model, one row each.
export function AdminModelCatalog() {
  const locale = useLocale();
  const { catalog, setCatalog, loadError, categories, providerId, setProviderId, status, setStatus, scope, setScope, openId, setOpenId, syncing, setSyncing, reload } = useModelCatalog();

  // A Problems link (?model=<id>) or another Models page opens that model once and scrolls its row into view.
  const [requested] = useState(() => takeAdminSection("modelCatalog"));
  const [scrollTo, setScrollTo] = useState("");
  const focused = useRef(false);
  useEffect(() => {
    if (focused.current || !catalog) return;
    const search = requested ? `?model=${encodeURIComponent(requested)}` : typeof window === "undefined" ? "" : window.location.search;
    const target = modelToFocus(catalog.models, search);
    if (!target) return;
    focused.current = true;
    // A linked model that the default view hides is shown with all models, so its row is there to scroll to.
    if (!filterRows([target], "", "", "inUse").length) setScope("all");
    setOpenId(target.id);
    setScrollTo(target.catalogKey);
  }, [catalog, requested, setOpenId, setScope]);
  // After the render that shows the row: with the scope change above it is not in the page before.
  useEffect(() => {
    if (!scrollTo || typeof document === "undefined") return;
    document.querySelector(`[data-testid="catalog-row-${scrollTo}"]`)?.scrollIntoView?.({ block: "center" });
  }, [scrollTo]);

  const open = catalog?.models.find((row) => row.id === openId) ?? null;
  const replaceRow = (saved: CatalogRow) =>
    setCatalog((current) => current && { ...current, models: current.models.map((row) => (row.id === saved.id ? saved : row)) });
  const rows = catalog ? sortRows(filterRows(catalog.models, providerId, status, scope)) : [];
  const inUseCount = catalog ? filterRows(catalog.models, "", "", "inUse").length : 0;
  // What the default view leaves out under the chosen filters, offered in one click.
  const hidden = catalog && scope === "inUse" ? filterRows(catalog.models, providerId, status, "all").length - rows.length : 0;

  return (
    <div className="model-catalog">
      <BackToOverview tab="modelCatalog" />
      <CatalogBar catalog={catalog} shown={rows.length}scope={scope} setScope={setScope} inUseCount={inUseCount} providerId={providerId} setProviderId={setProviderId}
        status={status} setStatus={setStatus} onSync={() => setSyncing(true)} />
      {loadError ? <p className="admin-panel__error" role="alert">{text(locale, loadError,
        "Der Modellkatalog konnte nicht geladen werden (Rolle „Plattform-Admin“ erforderlich).")}</p> : null}
      {!catalog && !loadError ? <LoadingState label={text(locale, "the model catalog", "Modellkatalog")} /> : null}
      {catalog ? (
        <CatalogTable catalog={catalog} rows={rows} categories={categories} openId={openId} setOpenId={setOpenId} scope={scope}
          filtered={Boolean(providerId || status)} hidden={hidden} onShowAll={() => setScope("all")} />
      ) : null}
      {open && catalog ? (
        <ModelCatalogDrawer key={open.id} row={open} levels={catalog.levels} categories={categories}
          onClose={() => setOpenId(null)} onSaved={replaceRow} />
      ) : null}
      {syncing ? <ModelCatalogSyncDrawer onClose={() => setSyncing(false)} onChanged={reload} /> : null}
    </div>
  );
}
