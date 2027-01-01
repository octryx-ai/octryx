import { useCallback, useEffect, useState } from "react";

import { text as t, useLocale, type Locale } from "../../../i18n/index";
import { ChangeSummary } from "../settingChanges/ChangeSummary";
import { loadApprovalRule, saveApprovalRule, type ApprovalRule, type ApprovalRuleValue } from "./approvalRule";
import { approvalRuleErrorText, approvalRuleHint, approvalRuleLabel } from "./approvalRuleText";

// What the last save did; the words are chosen when shown, so they follow the language.
type Outcome = { saved: ApprovalRule } | { error: unknown };

const labelOf = (rule: ApprovalRule, value: ApprovalRuleValue, locale: Locale) =>
  approvalRuleLabel(value, rule.options.find((option) => option.value === value)?.label ?? value, locale);

function ApprovalRuleOptions({ rule, draft, disabled, locale, onChoose }: {
  rule: ApprovalRule;
  draft: ApprovalRuleValue;
  disabled: boolean;
  locale: Locale;
  onChoose: (value: ApprovalRuleValue) => void;
}) {
  return (
    <fieldset className="admin-panel__field" disabled={disabled}>
      <legend className="admin-panel__hint">{t(locale, "Rule", "Regel")}</legend>
      {rule.options.map((option) => (
        <label key={option.value} className="admin-panel__checkbox">
          <input type="radio" name="approval-rule" value={option.value} checked={draft === option.value}
            data-testid={`approval-rule-${option.value}`} onChange={() => onChoose(option.value)} />
          <span>
            <strong>{approvalRuleLabel(option.value, option.label, locale)}</strong>
            <span className="admin-panel__hint"> — {approvalRuleHint(option.value, locale)}</span>
          </span>
        </label>
      ))}
    </fieldset>
  );
}

// What applies now, who may change it, and what the unsaved choice would change.
function ApprovalRuleStatus({ rule, draft, isAdmin, locale }: { rule: ApprovalRule; draft: ApprovalRuleValue; isAdmin: boolean; locale: Locale }) {
  return (
    <>
      {rule.selfApprovalSource === "dev_flag" ? (
        <p className="security-field-hint--attention" data-testid="approval-rule-dev-flag">
          {t(locale, "This instance allows self-approval whatever the rule says; a platform operator can switch that off.",
            "Diese Instanz erlaubt die Selbstfreigabe unabhängig von der Regel; der Plattformbetrieb kann das ausschalten.")}
        </p>
      ) : null}
      {!isAdmin ? <p className="admin-panel__hint">{t(locale, "Only platform admins can change the approval rule.", "Nur Plattform-Admins können die Freigaberegel ändern.")}</p> : null}
      {!isAdmin ? <p data-testid="approval-rule-current">{t(locale, "Current rule:", "Aktuelle Regel:")} <b>{approvalRuleLabel(rule.rule, rule.label, locale)}</b></p> : null}
      {draft !== rule.rule ? (
        <ChangeSummary testId="approval-rule-changes"
          title={t(locale, "Not saved yet: applies to every governed change on the platform",
            "Noch nicht gespeichert: gilt für jede freigabepflichtige Änderung auf der Plattform")}
          changes={[{ label: t(locale, "Rule", "Regel"), before: labelOf(rule, rule.rule, locale), after: labelOf(rule, draft, locale) }]} />
      ) : null}
    </>
  );
}

function ApprovalRuleMessage({ outcome, locale }: { outcome: Outcome; locale: Locale }) {
  const ok = "saved" in outcome;
  return (
    <p className={ok ? "admin-panel__success" : "admin-panel__error"}
      role={ok ? "status" : "alert"} data-testid="approval-rule-message">
      {"saved" in outcome
        ? `${t(locale, "Approval rule saved", "Freigaberegel gespeichert")}: ${approvalRuleLabel(outcome.saved.rule, outcome.saved.label, locale)}.`
        : approvalRuleErrorText(outcome.error, "save", locale)}
    </p>
  );
}

// Settings → Governance → "Approval rule": whether a governed change needs a second admin. Platform admins only;
// every change is audited by the server (who, when, old → new).
export function AdminApprovalRule({ isAdmin }: { isAdmin: boolean }) {
  const locale = useLocale();
  const [rule, setRule] = useState<ApprovalRule | null>(null);
  const [draft, setDraft] = useState<ApprovalRuleValue>("four_eyes");
  const [problem, setProblem] = useState<{ error: unknown } | null>(null);
  const [saving, setSaving] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);

  const load = useCallback(async () => {
    try {
      const loaded = await loadApprovalRule();
      setRule(loaded);
      setDraft(loaded.rule);
      setProblem(null);
    } catch (error) {
      setProblem({ error });
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  const save = async () => {
    setSaving(true);
    setOutcome(null);
    try {
      const saved = await saveApprovalRule(draft);
      setRule(saved);
      setDraft(saved.rule);
      setOutcome({ saved });
    } catch (error) {
      setOutcome({ error });
    } finally {
      setSaving(false);
    }
  };

  if (problem) return <p className="admin-panel__error" role="alert" data-testid="approval-rule-error">{approvalRuleErrorText(problem.error, "load", locale)}</p>;
  if (!rule) return <p className="admin-panel__hint" role="status">{t(locale, "Loading the approval rule…", "Freigaberegel wird geladen…")}</p>;

  const title = t(locale, "Approval rule", "Freigaberegel");
  return (
    <section className="admin-panel__card" aria-label={title} data-testid="approval-rule">
      <div className="admin-panel__section-header">
        <span>{title}</span>
      </div>
      <ApprovalRuleOptions rule={rule} draft={draft} disabled={!isAdmin || saving} locale={locale}
        onChoose={(value) => { setDraft(value); setOutcome(null); }} />
      <ApprovalRuleStatus rule={rule} draft={draft} isAdmin={isAdmin} locale={locale} />
      <div>
        <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary"
          data-testid="approval-rule-save" disabled={!isAdmin || saving || draft === rule.rule} onClick={() => void save()}>
          {saving ? t(locale, "Saving…", "Wird gespeichert…") : t(locale, "Save approval rule", "Freigaberegel speichern")}
        </button>
      </div>
      {outcome ? <ApprovalRuleMessage outcome={outcome} locale={locale} /> : null}
    </section>
  );
}
