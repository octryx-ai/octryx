import { text, useLocale, type Locale } from "../../../i18n/index";
import { EmptyLine } from "../../../layout/EmptyLine";
import { LoadingState } from "../../../layout/LoadingState";
import { atLimitText, budgetsByUse, periodLabel, usd, usedPercent, usedText, type Budget } from "./limitsContract";
import type { LimitsPage } from "./useLimitsAndBudgets";

/** "At the limit" from the stop share, "Near the limit" from the warning share; nothing below it. */
function limitMark(budget: Budget, locale: Locale): { label: string; tone: string } | null {
  const percent = usedPercent(budget);
  if (!budget.active || percent === null || percent < budget.warnAt) return null;
  return percent >= budget.stopAt ? { label: text(locale, "At the limit", "Limit erreicht"), tone: "danger" }
    : { label: text(locale, "Near the limit", "Nahe am Limit"), tone: "attention" };
}

// Every budget period, the most used first; a switched-off one stands last.
function BudgetTable({ budgets, onOpen }: { budgets: Budget[]; onOpen: (budget: Budget) => void }) {
  const locale = useLocale();
  const names = {
    scope: text(locale, "Scope", "Geltungsbereich"), period: text(locale, "Period", "Zeitraum"), amount: text(locale, "Amount", "Betrag"),
    used: text(locale, "Used", "Verbraucht"), atLimit: text(locale, "At limit", "Bei Erreichen"),
  };
  return (
    <table className="admin-panel__table model-catalog__table" data-testid="budget-table">
      <thead><tr><th>{names.scope}</th><th>{names.period}</th><th>{names.amount}</th><th>{names.used}</th><th>{names.atLimit}</th></tr></thead>
      <tbody>
        {budgetsByUse(budgets).map((item) => {
          const mark = limitMark(item, locale);
          return (
            <tr key={item.id} className={item.active ? "" : "admin-panel__row--inactive"} tabIndex={0}
              onClick={() => onOpen(item)} onKeyDown={(event) => { if (event.key === "Enter") onOpen(item); }}>
              <td data-label={names.scope}>{item.scopeLabel}{item.active ? "" : text(locale, " (off)", " (aus)")}</td>
              <td data-label={names.period}>{periodLabel(item.period, locale)}</td>
              <td data-label={names.amount}>{usd(item.amount)}</td>
              <td data-label={names.used}>
                {usedText(item)}
                {mark ? <> <span className={`work-badge work-badge--${mark.tone}`}>{mark.label}</span></> : null}
              </td>
              <td data-label={names.atLimit}>
                <span className={`work-badge work-badge--${item.stopAt <= 100 ? "danger" : "attention"}`}>{atLimitText(item, locale)}</span>
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

// While the budgets are loading or could not be loaded, the card says so; "no budget" is only said when it is known.
function BudgetsPending({ failed, onRetry }: { failed: boolean; onRetry: () => void }) {
  const locale = useLocale();
  if (!failed) {
    return (
      <div className="limits__loading">
        <LoadingState label={text(locale, "the budgets", "Budgets")} rows={2} onRetry={onRetry} />
      </div>
    );
  }
  return (
    <p className="admin-panel__error" role="alert" data-testid="budgets-failed">
      {text(locale, "The budgets could not be loaded.", "Die Budgets konnten nicht geladen werden.")}{" "}
      <button type="button" className="ds-link-button" onClick={onRetry}>{text(locale, "Try again", "Erneut versuchen")}</button>
    </p>
  );
}

export function BudgetPeriods({ page: { overview, overviewFailed, setBudget, reloadOverview } }: { page: LimitsPage }) {
  const locale = useLocale();
  const addLabel = text(locale, "Add budget", "Budget hinzufügen");
  return (
    <div className="admin-panel__card">
      <div className="model-catalog__bar">
        <div className="admin-panel__section-header"><span>{text(locale, "Budget periods", "Budgetzeiträume")}</span></div>
        <button type="button" className="admin-panel__action-btn" data-testid="budget-add" onClick={() => setBudget("new")}>
          {addLabel}
        </button>
      </div>
      {!overview ? <BudgetsPending failed={overviewFailed} onRetry={reloadOverview} />
        : overview.budgets.length ? <BudgetTable budgets={overview.budgets} onOpen={setBudget} />
          : <EmptyLine text={text(locale, "No budget period is set.", "Kein Budgetzeitraum festgelegt.")}
            action={{ label: addLabel, onClick: () => setBudget("new") }} testId="budget-empty" />}
    </div>
  );
}
