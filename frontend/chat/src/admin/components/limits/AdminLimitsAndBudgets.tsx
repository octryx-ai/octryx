import { text, useLocale, type Locale } from "../../../i18n/index";
import { BudgetDrawer } from "./BudgetDrawer";
import "../modelCatalog/modelCatalog.css";
import {
  GATEWAY_DAILY,
  LIMIT_ROWS,
  environmentLabel,
  isNoLimit,
  limitLabel,
  limitScope,
  overrideCount,
  unitSuffix,
  usd,
} from "./limitsContract";
import type { LimitRow } from "./limitsContract";
import { BudgetPeriods } from "./BudgetPeriods";
import { MissingPricesNotice } from "./MissingPricesNotice";
import { UnpricedModelPolicyField } from "./UnpricedModelPolicyField";
import { useLimitsAndBudgets, type LimitsPage } from "./useLimitsAndBudgets";
import { WorkflowRunCeilingField } from "./WorkflowRunCeilingField";
import { WorkspaceCostOverrides } from "./WorkspaceCostOverrides";
import "./limits.css";
import { LoadingState } from "../../../layout/LoadingState";

type PageProps = { page: LimitsPage };

// The table's column names, also each cell's label on a phone.
const columnNames = (locale: Locale) => ({
  limit: text(locale, "Limit", "Limit"),
  value: text(locale, "Platform value", "Plattformwert"),
  source: text(locale, "Source", "Quelle"),
  overrides: text(locale, "Workspace overrides", "Workspace-Abweichungen"),
  scope: text(locale, "Applies to", "Gilt für"),
});

// Runtime → Execution → Limits & budgets: every limit in one table with its
// source and Workspace overrides, the budget periods, and the Workspace cost-cap overrides. Saves only its own keys.
export function AdminLimitsAndBudgets() {
  const locale = useLocale();
  const page = useLimitsAndBudgets();
  const { stored, overview, message, saving, budget, setBudget, reloadOverview, save } = page;

  return (
    <div className="model-catalog" data-testid="limits-and-budgets">
      {!stored && !message ? (
        <div className="limits__loading"><LoadingState label={text(locale, "the limits", "Limits")} variant="page" /></div>
      ) : null}
      {stored ? <LimitsTable page={page} /> : null}
      <OverridesList page={page} />
      {stored ? (
        <details className="admin-panel__card">
          <summary className="model-catalog__name">{text(locale, "Technical limits", "Technische Limits")}</summary>
          <table className="admin-panel__table model-catalog__table limits__table">
            <LimitsTableHead />
            <tbody>{LIMIT_ROWS.filter((limit) => limit.technical).map((limit) => <LimitTableRow key={limit.key} page={page} limit={limit} />)}</tbody>
          </table>
        </details>
      ) : null}
      <MissingPricesNotice />
      <BudgetPeriods page={page} />
      {overview ? <WorkspaceCostOverrides workspaces={overview.workspaces} onSaved={reloadOverview} /> : null}
      <UnpricedModelPolicyField />
      <WorkflowRunCeilingField />
      {message ? (
        <p className={message.error ? "admin-panel__error" : "admin-panel__success"} role={message.error ? "alert" : "status"}>
          {text(locale, message.en, message.de)}
        </p>
      ) : null}
      <div className="model-catalog__row-group">
        <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" data-testid="limits-save"
          disabled={saving || !stored} onClick={() => void save()}>
          {saving ? text(locale, "Saving…", "Wird gespeichert…") : text(locale, "Save limits", "Limits speichern")}
        </button>
      </div>
      {budget && overview ? (
        <BudgetDrawer budget={budget === "new" ? null : budget} overview={overview} onClose={() => setBudget(null)}
          onSaved={() => { setBudget(null); reloadOverview(); }} />
      ) : null}
    </div>
  );
}

function LimitsTableHead() {
  const names = columnNames(useLocale());
  return (
    <thead><tr><th>{names.limit}</th><th>{names.value}</th><th>{names.source}</th><th>{names.overrides}</th><th>{names.scope}</th></tr></thead>
  );
}

function LimitTableRow({ page, limit }: PageProps & { limit: LimitRow }) {
  const locale = useLocale();
  const names = columnNames(locale);
  const { drafts, setDrafts, overview, stored } = page;
  const draft = drafts[limit.key] ?? "";
  const count = overrideCount(overview, limit.key);
  const label = limitLabel(limit, locale);
  return (
    <tr>
      <td data-label={names.limit}><b>{label}</b></td>
      <td data-label={names.value}>
        <div className="limits__value">
          <input className="admin-users__toolbar-input limits__input" inputMode="decimal" aria-label={label}
            value={isNoLimit(limit, draft) ? "" : draft} disabled={isNoLimit(limit, draft)}
            data-testid={`limit-${limit.key}`}
            onChange={(event) => setDrafts((current) => ({ ...current, [limit.key]: event.target.value }))} />
          <span className="model-catalog__sub">{unitSuffix(limit.unit, locale)}</span>
          {limit.costCap ? (
            <label className="admin-panel__checkbox">
              <input type="checkbox" checked={isNoLimit(limit, draft)}
                onChange={(event) => setDrafts((current) => ({
                  ...current, [limit.key]: event.target.checked ? "0" : (stored?.[limit.key] === "0" ? "" : stored?.[limit.key] ?? ""),
                }))} />
              {text(locale, "No limit", "Kein Limit")}
            </label>
          ) : null}
          {stored && draft.trim() !== (stored[limit.key] ?? "").trim() ? (
            <span className="model-catalog__sub" data-testid={`limit-stored-${limit.key}`}>
              {text(locale, "Not saved yet · in effect: ", "Noch nicht gespeichert · in Kraft: ")}{isNoLimit(limit, stored[limit.key] ?? "")
                ? text(locale, "no limit", "kein Limit") : stored[limit.key] || text(locale, "not set", "nicht gesetzt")}
            </span>
          ) : null}
        </div>
      </td>
      <td data-label={names.source}><span className="limits__src">{text(locale, "Platform", "Plattform")}</span></td>
      <td data-label={names.overrides}><OverridesCell page={page} limitKey={limit.key} count={count} /></td>
      <td data-label={names.scope} className="limits__muted">{limitScope(limit, locale)}</td>
    </tr>
  );
}

function OverridesCell({ page: { openOverrides, setOpenOverrides }, limitKey: key, count }: PageProps & { limitKey: string; count: number }) {
  return count ? (
    <button type="button" className="admin-panel__action-btn" aria-expanded={openOverrides === key}
      onClick={() => setOpenOverrides((current) => (current === key ? "" : key))}>
      {count} {count === 1 ? "Workspace" : "Workspaces"}
    </button>
  ) : <span className="model-catalog__off">—</span>;
}

function LimitsTable({ page }: PageProps) {
  const locale = useLocale();
  const names = columnNames(locale);
  const { overview } = page;
  return (
    <table className="admin-panel__table model-catalog__table limits__table">
      <LimitsTableHead />
      <tbody>
        {LIMIT_ROWS.filter((limit) => !limit.technical).map((limit) => <LimitTableRow key={limit.key} page={page} limit={limit} />)}
        <tr>
          <td data-label={names.limit}><b>{text(locale, "Claude Code per person per day", "Claude Code pro Person und Tag")}</b></td>
          <td data-label={names.value}>
            <span className="model-catalog__sub">{text(locale, "Baseline ", "Grundwert ")}{usd(String(overview?.gatewayBaseline ?? ""))}{text(locale,
              " where a Workspace sets none", ", wenn ein Workspace keinen festlegt")}</span>
          </td>
          <td data-label={names.source}><span className="limits__src">{text(locale, "Workspace only", "Nur Workspace")}</span></td>
          <td data-label={names.overrides}><OverridesCell page={page} limitKey={GATEWAY_DAILY} count={overrideCount(overview, GATEWAY_DAILY)} /></td>
          <td data-label={names.scope} className="limits__muted">Claude Code</td>
        </tr>
        {overview?.environment.map((limit) => (
          <tr key={limit.key}>
            <td data-label={names.limit}><b>{environmentLabel(limit, locale)}</b></td>
            <td data-label={names.value}>{limit.value || "—"}</td>
            <td data-label={names.source}><span className="limits__src">{text(locale, "Environment (read-only)", "Umgebung (nur lesbar)")}</span></td>
            <td data-label={names.overrides}><span className="model-catalog__off">—</span></td>
            <td data-label={names.scope} className="limits__muted">{text(locale, "All API calls", "Alle API-Aufrufe")}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function OverridesList({ page: { openOverrides, overview } }: PageProps) {
  const locale = useLocale();
  const overrideList = openOverrides && overview ? overview.overrides[openOverrides] ?? [] : [];
  return (
    <>
    {overrideList.length ? (
      <div className="admin-panel__card" data-testid="limit-overrides">
        <div className="admin-panel__section-header"><span>{columnNames(locale).overrides}</span></div>
        <ul className="limits__list">
          {overrideList.map((item) => (
            <li key={item.workspaceId}>
              {item.name}: {item.value === "0" ? text(locale, "no limit (explicit)", "kein Limit (ausdrücklich)") : usd(item.value)}
            </li>
          ))}
        </ul>
      </div>
    ) : null}
    </>
  );
}
