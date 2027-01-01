import { text, useLocale } from "../../../i18n/index";
import { categoryLabel } from "./contentCategories";
import {
  CAPABILITY_KEYS, capabilityLabel, isOn, levelLabel, levelTone, notClearedHint, orderTag, priceText, statusView, usedByText,
} from "./modelCatalogContract";
import type { Catalog, CatalogRow, CatalogScope, StatusFilter } from "./modelCatalogContract";
import type { ContentCategory } from "../providerTab/litellmGatewayApprovedCategories";
import { SegmentedTabs } from "../../../layout/SegmentedTabs";

// The scope tabs, the provider and status filters, and "Sync from providers".
export function CatalogBar({ catalog, scope, setScope, inUseCount, providerId, setProviderId, status, setStatus, shown, onSync }: {
  catalog: Catalog | null;
  shown: number;
  scope: CatalogScope;
  setScope: (scope: CatalogScope) => void;
  inUseCount: number;
  providerId: string;
  setProviderId: (value: string) => void;
  status: StatusFilter;
  setStatus: (value: StatusFilter) => void;
  onSync: () => void;
}) {
  const locale = useLocale();
  return (
    <div className="model-catalog__bar">
      <div className="model-catalog__row-group">
        <SegmentedTabs label={text(locale, "Models shown", "Angezeigte Modelle")} idPrefix="catalog-scope" value={scope} testId="catalog-scope" size="small"
          tabs={[{ key: "inUse", label: text(locale, "Used or enabled", "Genutzt oder aktiviert"), count: inUseCount, testId: "catalog-scope-in-use" },
            { key: "all", label: text(locale, "All models", "Alle Modelle"), count: catalog?.models.length ?? 0, testId: "catalog-scope-all" }]}
          onChange={(key) => setScope(key as CatalogScope)} />
        <select className="admin-users__toolbar-select" value={providerId} aria-label={text(locale, "Provider", "Anbieter")} data-testid="catalog-filter-provider"
          onChange={(event) => setProviderId(event.target.value)}>
          <option value="">{text(locale, "All providers", "Alle Anbieter")}</option>
          {catalog?.providers.map((provider) => <option key={provider.id} value={provider.id}>{provider.displayName}</option>)}
        </select>
        <select className="admin-users__toolbar-select" value={status} aria-label="Status" data-testid="catalog-filter-status"
          onChange={(event) => setStatus(event.target.value as StatusFilter)}>
          <option value="">{text(locale, "Any status", "Beliebiger Status")}</option>
          <option value="on">{text(locale, "Enabled", "Aktiviert")}</option>
          <option value="off">{text(locale, "Not enabled", "Nicht aktiviert")}</option>
          <option value="issue">{text(locale, "Needs attention", "Prüfung nötig")}</option>
          <option value="price">{text(locale, "No price", "Kein Preis")}</option>
          <option value="clearance">{text(locale, "Not cleared", "Nicht freigegeben")}</option>
        </select>
        {catalog ? (
          <span className="model-catalog__sub" role="status" data-testid="catalog-count">
            {shown}{text(locale, " of ", " von ")}{catalog.models.length}{text(locale, " models", " Modellen")}
          </span>
        ) : null}
        {providerId || status ? (
          <button type="button" className="ds-link-button" data-testid="catalog-clear-filters"
            onClick={() => { setProviderId(""); setStatus(""); }}>{text(locale, "Clear filters", "Filter zurücksetzen")}</button>
        ) : null}
      </div>
      <button type="button" className="admin-panel__action-btn" data-testid="catalog-sync" onClick={onSync}>
        {text(locale, "Sync from providers", "Von Anbietern synchronisieren")}
      </button>
    </div>
  );
}

// One model: name and provider, capabilities, clearance, approved categories, price, use and status.
export function CatalogTableRow({ row, catalog, categories, openId, setOpenId }: {
  row: CatalogRow;
  catalog: Catalog;
  categories: ContentCategory[];
  openId: string | null;
  setOpenId: (id: string) => void;
}) {
  const locale = useLocale();
  const view = statusView(row, locale);
  const caps = CAPABILITY_KEYS.filter((key) => row.capabilities[key]);
  return (
    <tr className={`${row.enabled ? "" : "admin-panel__row--inactive"}${row.id === openId ? " model-catalog__row--focused" : ""}`.trim()} data-testid={`catalog-row-${row.catalogKey}`}
      tabIndex={0} onClick={() => setOpenId(row.id)}
      onKeyDown={(event) => { if (event.key === "Enter") setOpenId(row.id); }}>
      <td data-label={text(locale, "Model", "Modell")}>
        <div className="model-catalog__name">{row.displayName}</div>
        <div className="model-catalog__sub">{row.provider.displayName}</div>
      </td>
      <td data-label={text(locale, "Capabilities", "Fähigkeiten")}>
        <div className="model-catalog__chips">
          {caps.length ? caps.map((key) => (
            <span key={key} className="admin-policy-chip admin-policy-chip--secondary">{capabilityLabel(key, locale)}</span>
          )) : <span className="model-catalog__off">{text(locale, "None", "Keine")}</span>}
        </div>
      </td>
      <td data-label={text(locale, "Cleared up to", "Freigegeben bis")}>
        {row.clearedUpTo
          ? <span className={`work-badge work-badge--${levelTone(row.clearedUpTo, catalog.levels)}`}>{levelLabel(row.clearedUpTo, locale)}</span>
          : isOn(row) ? (
            <span className="model-catalog__uncleared" data-testid="catalog-not-cleared">
              <span className="model-catalog__off">{notClearedHint(locale)}</span>{" "}
              <button type="button" className="ds-link-button"
                onClick={(event) => { event.stopPropagation(); setOpenId(row.id); }}>{text(locale, "Set clearance", "Freigabe festlegen")}</button>
            </span>
          ) : <span className="model-catalog__off">—</span>}
      </td>
      <td data-label={text(locale, "Approved for", "Zugelassen für")}>
        {row.approvedFor.length ? (
          <div className="model-catalog__chips">
            {row.approvedFor.map((id) => <span key={id} className="admin-policy-chip">{categoryLabel(categories, id)}</span>)}
          </div>
        ) : <span className="model-catalog__off">—</span>}
      </td>
      <td data-label={text(locale, "Price", "Preis")}>{priceText(row, locale)}</td>
      <td data-label={text(locale, "Used by", "Genutzt von")}>
        {row.usedBy ? usedByText(row, locale) : <span className="model-catalog__off">{text(locale, "None", "Keine")}</span>}
        {row.orderPosition ? <span className="model-catalog__tag"> {orderTag(row, locale)}</span> : null}
      </td>
      <td data-label="Status">
        <span className={`work-badge work-badge--${view.tone}`} title={view.title}>{view.label}</span>
      </td>
    </tr>
  );
}

// The catalog table: one row per shown model, the empty line and the offer to show the hidden models.
export function CatalogTable({ catalog, rows, categories, openId, setOpenId, scope, filtered, hidden, onShowAll }: {
  catalog: Catalog;
  rows: CatalogRow[];
  categories: ContentCategory[];
  openId: string | null;
  setOpenId: (id: string) => void;
  scope: CatalogScope;
  filtered: boolean;
  hidden: number;
  onShowAll: () => void;
}) {
  const locale = useLocale();
  return (
    <table className="admin-panel__table model-catalog__table" data-testid="catalog-table">
      <thead>
        <tr>
          <th>{text(locale, "Model", "Modell")}</th><th>{text(locale, "Capabilities", "Fähigkeiten")}</th>
          <th>{text(locale, "Cleared up to", "Freigegeben bis")}</th><th>{text(locale, "Approved for", "Zugelassen für")}</th>
          <th>{text(locale, "Price / 1M (in · out)", "Preis / 1 Mio. (Ein · Aus)")}</th><th>{text(locale, "Used by", "Genutzt von")}</th><th>Status</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <CatalogTableRow key={row.id} row={row} catalog={catalog} categories={categories} openId={openId} setOpenId={setOpenId} />
        ))}
        {!rows.length ? (
          <tr className="model-catalog__empty"><td colSpan={7}>
            {scope === "inUse" && !filtered ? text(locale, "No model is used or enabled yet.", "Noch wird kein Modell genutzt oder ist aktiviert.")
              : text(locale, "No model matches the filters.", "Kein Modell entspricht den Filtern.")}
          </td></tr>
        ) : null}
        {hidden > 0 ? (
          <tr className="model-catalog__more"><td colSpan={7}>
            <button type="button" className="ds-link-button" data-testid="catalog-show-all" onClick={onShowAll}>
              {text(locale, `Show ${hidden} more ${hidden === 1 ? "model" : "models"} (off or at a disabled provider)`,
                `${hidden} ${hidden === 1 ? "weiteres Modell" : "weitere Modelle"} anzeigen (aus oder bei einem deaktivierten Anbieter)`)}
            </button>
          </td></tr>
        ) : null}
      </tbody>
    </table>
  );
}
