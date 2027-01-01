import { useState } from "react";

import { text, useLocale } from "../../../i18n/index";
import { readJson } from "../../../features/format/adminPanelHelpers";
import { SidePanel } from "../../../layout/SidePanel";
import { PERIODS, budgetPayload, draftFromBudget, emptyBudget, periodLabel } from "./limitsContract";
import type { Budget, BudgetDraft, Overview } from "./limitsContract";

const SAVE = "/admin/chat/api/panel/budget-policies";

type Props = { budget: Budget | null; overview: Overview; onClose: () => void; onSaved: () => void };

type UpdateDraft = (patch: Partial<BudgetDraft>) => void;

// Whose budget it is: a Workspace or a person.
function BudgetScopeFields({ draft, overview, update }: { draft: BudgetDraft; overview: Overview; update: UpdateDraft }) {
  const locale = useLocale();
  const targets = draft.scope === "person" ? overview.users : overview.workspaces;
  return (
    <>
      <label className="admin-panel__field">
        <span>{text(locale, "Scope", "Geltungsbereich")}</span>
        <select value={draft.scope} onChange={(event) => update({ scope: event.target.value as BudgetDraft["scope"], targetId: "" })}>
          <option value="workspace">{text(locale, "A Workspace", "Ein Workspace")}</option>
          <option value="person">{text(locale, "A person", "Eine Person")}</option>
        </select>
      </label>
      <label className="admin-panel__field">
        <span>{draft.scope === "person" ? "Person" : "Workspace"}</span>
        <select value={draft.targetId} onChange={(event) => update({ targetId: event.target.value })} data-testid="budget-target">
          <option value="">{text(locale, "Choose", "Auswählen")}</option>
          {targets.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select>
      </label>
    </>
  );
}

// The period, its amount and the shares at which it warns and stops.
function BudgetAmountFields({ draft, update }: { draft: BudgetDraft; update: UpdateDraft }) {
  const locale = useLocale();
  return (
    <>
      <label className="admin-panel__field">
        <span>{text(locale, "Period", "Zeitraum")}</span>
        <select value={draft.period} onChange={(event) => update({ period: event.target.value })}>
          {PERIODS.map((period) => <option key={period.value} value={period.value}>{periodLabel(period.value, locale)}</option>)}
        </select>
      </label>
      <label className="admin-panel__field">
        <span>{text(locale, "Amount (USD)", "Betrag (USD)")}</span>
        <input inputMode="decimal" value={draft.amount} onChange={(event) => update({ amount: event.target.value })}
          data-testid="budget-amount" />
      </label>
      <label className="admin-panel__field">
        <span>{text(locale, "Warn at (% of the amount)", "Warnung bei (% des Betrags)")}</span>
        <input inputMode="numeric" value={draft.warnAt} onChange={(event) => update({ warnAt: event.target.value })} />
      </label>
      <label className="admin-panel__field">
        <span>{text(locale, "Stop at (% of the amount)", "Stopp bei (% des Betrags)")}</span>
        <input inputMode="numeric" value={draft.stopAt} onChange={(event) => update({ stopAt: event.target.value })} />
      </label>
    </>
  );
}

// Add or change a budget period (BudgetPolicy, enforced on every model call of its scope). Scope: a Workspace or a
// person; a budget is turned off, never deleted, so its history stays readable.
export function BudgetDrawer({ budget, overview, onClose, onSaved }: Props) {
  const locale = useLocale();
  const [draft, setDraft] = useState<BudgetDraft>(() => (budget ? draftFromBudget(budget) : emptyBudget()));
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const update = (patch: Partial<BudgetDraft>) => { setDraft((current) => ({ ...current, ...patch })); setError(""); };

  const save = async () => {
    const built = budgetPayload(draft, overview, locale);
    if ("error" in built) {
      setError(built.error);
      return;
    }
    setSaving(true);
    try {
      await readJson<unknown>(SAVE, { method: "POST", body: JSON.stringify(built.payload) });
      onSaved();
    } catch (failure) {
      const cause = failure instanceof Error ? failure.message : text(locale, "the budget was refused", "Das Budget wurde abgelehnt");
      setError(text(locale, `Not saved: ${cause}.`, `Nicht gespeichert: ${cause}.`));
    } finally {
      setSaving(false);
    }
  };

  return (
    <SidePanel
      title={budget ? text(locale, "Change budget", "Budget ändern") : text(locale, "Add budget", "Budget hinzufügen")}
      onClose={onClose}
      testId="budget-panel"
      footer={
        <>
          <button type="button" className="admin-panel__action-btn" onClick={onClose}>{text(locale, "Cancel", "Abbrechen")}</button>
          <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" disabled={saving}
            data-testid="budget-save" onClick={() => void save()}>
            {saving ? text(locale, "Saving…", "Wird gespeichert…") : text(locale, "Save budget", "Budget speichern")}
          </button>
        </>
      }
    >
      <div className="limits__form">
        <BudgetScopeFields draft={draft} overview={overview} update={update} />
        <BudgetAmountFields draft={draft} update={update} />
        {budget ? (
          <label className="admin-panel__checkbox">
            <input type="checkbox" checked={draft.active} onChange={(event) => update({ active: event.target.checked })} />
            {text(locale, "Budget is on", "Budget ist aktiv")}
          </label>
        ) : null}
        {error ? <p className="admin-panel__error" role="alert">{error}</p> : null}
      </div>
    </SidePanel>
  );
}
