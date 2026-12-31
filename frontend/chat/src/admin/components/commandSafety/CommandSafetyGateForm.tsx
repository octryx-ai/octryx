import { Fragment, type CSSProperties } from "react";

import { useAdminNavigation } from "../../../features/navigation/adminNavigation";
import { ChipListEditor, ToggleRow } from "../../../features/settingsKit/SettingsKit";
import { text as t, useLocale, type Locale } from "../../../i18n/index";
import type { GateSettings, Lists, LlmRisk } from "./commandSafetyModel";
import { OUTCOME_TEXT, gateIssues } from "./commandSafetyModel";
import { checkDescription, checkLabel, outcomeText } from "./commandSafetyText";

const listRows = (locale: Locale): [keyof Lists, string][] => [["commands", t(locale, "Commands", "Befehle")], ["git", "git"], ["kubectl", "kubectl"]];

type GateSectionProps = {
  value: GateSettings;
  onChange: (next: GateSettings) => void;
  disabled: boolean;
};

/** The platform's defaults not in the list now (removed by an admin, or just now): new defaults still arrive. */
const removedDefaults = (value: GateSettings, key: keyof Lists) =>
  (value.origins?.[key]?.defaults ?? []).filter((item) => !value.lists[key].includes(item));

// The gate itself: checks, AI risk review, command lists. The platform page and a Workspace's
// override use this same form.
export function CommandSafetyGateForm({ value, onChange, disabled = false }: {
  value: GateSettings;
  onChange: (next: GateSettings) => void;
  disabled?: boolean;
}) {
  const { openAdminTab } = useAdminNavigation();
  return (
    <>
      <ChecksSection value={value} onChange={onChange} disabled={disabled} />
      <RiskReviewSection value={value} onChange={onChange} disabled={disabled} onOpenModelOrder={() => openAdminTab("modelOrder")} />
      <CommandListsSection value={value} onChange={onChange} disabled={disabled} />
    </>
  );
}

function ChecksSection({ value, onChange, disabled }: GateSectionProps) {
  const locale = useLocale();
  const title = t(locale, "Checks", "Prüfungen");
  return (
    <section className="admin-panel__card" aria-label={title}>
      <div className="admin-panel__section-header"><span>{title}</span><span className="sk-muted">{t(locale, "order does not matter", "Reihenfolge spielt keine Rolle")}</span></div>
      {value.checks.map((check) => (
        <ToggleRow key={check.key} title={checkLabel(check, locale)} on={check.enabled} disabled={disabled} testId={`command-check-${check.key}`}
          sub={(
            <>
              {checkDescription(check, locale)}
              <span className="sk-chips sk-chips--spaced">
                {check.outcomes.map((outcome) => (
                  <span key={outcome} className={`sk-out sk-out--${OUTCOME_TEXT[outcome]?.tone ?? "none"}`}>{outcomeText(outcome, locale)}</span>
                ))}
              </span>
            </>
          )}
          onChange={(enabled) => onChange({ ...value, checks: value.checks.map((item) => (item.key === check.key ? { ...item, enabled } : item)) })} />
      ))}
    </section>
  );
}

function RiskNumberField({ field, label, min, max, value, onChange, disabled }: GateSectionProps & {
  field: "timeout_seconds" | "review_threshold" | "deny_threshold";
  label: string;
  min: number;
  max: number;
}) {
  const setLlm = (patch: Partial<LlmRisk>) => onChange({ ...value, llm: { ...value.llm, ...patch } });
  const invalid = gateIssues(value).some((issue) => issue.field === `command-${field}`);
  return (
    <label className="admin-panel__field"><span>{label}</span>
      <input type="number" min={min} max={max} className="sk-num" value={String(value.llm[field])} disabled={disabled}
        data-testid={`command-${field}`} aria-invalid={invalid ? true : undefined}
        onChange={(event) => setLlm({ [field]: event.target.value === "" ? Number.NaN : Number(event.target.value) })} />
    </label>
  );
}

function RiskReviewSection({ value, onChange, disabled, onOpenModelOrder }: GateSectionProps & { onOpenModelOrder: () => void }) {
  const locale = useLocale();
  const llmOn = value.checks.some((check) => check.key === "llm_risk" && check.enabled);
  const bar = { "--sk-ask": `${value.llm.review_threshold}%`, "--sk-block": `${value.llm.deny_threshold}%` } as CSSProperties;
  const gate = { value, onChange, disabled };
  const title = t(locale, "AI risk review", "KI-Risikoprüfung");
  return (
    <section className="admin-panel__card" aria-label={title}>
      <div className="admin-panel__section-header">
        <span>{title}</span>
        {!llmOn ? <span className="work-badge work-badge--neutral">{t(locale, "Off", "Aus")}</span> : null}
      </div>
      <div className="admin-panel__form-grid">
        <div className="admin-panel__field"><span>{t(locale, "Model", "Modell")}</span>
          <span className="sk-hint">
            {value.llm.review_model || t(locale, "Platform priority #1", "Plattform-Priorität 1")} ·{" "}
            <button type="button" className="sk-link" onClick={onOpenModelOrder}>{t(locale, "Security review model", "Modell für Sicherheitsprüfungen")}</button>
          </span>
        </div>
        <RiskNumberField {...gate} field="timeout_seconds" label={t(locale, "Timeout (seconds, 1–60)", "Zeitlimit (Sekunden, 1–60)")} min={1} max={60} />
        <RiskNumberField {...gate} field="review_threshold" label={t(locale, "Ask a person from score", "Eine Person fragen ab Punktzahl")} min={0} max={100} />
        <RiskNumberField {...gate} field="deny_threshold" label={t(locale, "Block from score", "Blockieren ab Punktzahl")} min={0} max={100} />
      </div>
      <div>
        <div className="sk-bar" style={bar} />
        <div className="sk-bar-legend">
          <span>{t(locale, "0 allow", "0 erlauben")}</span><span>{value.llm.review_threshold}{t(locale, " ask", " fragen")}</span>
          <span>{value.llm.deny_threshold}{t(locale, " block", " blockieren")}</span><span>100</span>
        </div>
      </div>
      <p className="sk-hint">{t(locale, "If the model is unavailable or not allowed for the Workspace, the command waits for a person.",
        "Ist das Modell nicht verfügbar oder für den Arbeitsbereich nicht erlaubt, wartet der Befehl auf eine Person.")}</p>
    </section>
  );
}

function CommandListsSection({ value, onChange, disabled }: GateSectionProps) {
  const locale = useLocale();
  const setList = (key: keyof Lists, next: string[]) => onChange({ ...value, lists: { ...value.lists, [key]: next } });
  const blocked = t(locale, "Always blocked", "Immer blockiert");
  const operators = t(locale, "Risky shell operators", "Riskante Shell-Operatoren");
  return (
    <section className="admin-panel__card" aria-label={t(locale, "Command lists", "Befehlslisten")}>
      <div className="admin-panel__section-header"><span>{blocked}</span></div>
      <ChipListEditor label={blocked} values={value.lists.always_deny_patterns} tone="danger" disabled={disabled}
        testId="command-deny" onChange={(next) => setList("always_deny_patterns", next)} />
      <div className="admin-panel__section-header"><span>{t(locale, "Allowed without asking in read-only runs",
        "In schreibgeschützten Läufen ohne Rückfrage erlaubt")}</span></div>
      <dl className="work-detail__kv">
        {listRows(locale).map(([key, label]) => {
          const removed = removedDefaults(value, key).join(", ");
          return (
            <Fragment key={key}>
              <dt>{label}</dt>
              <dd>
                <ChipListEditor label={label} values={value.lists[key]} disabled={disabled} testId={`command-${key}`}
                  defaults={value.origins?.[key]?.defaults} onChange={(next) => setList(key, next)} />
                {removed ? (
                  <p className="sk-hint" data-testid={`command-${key}-removed`}>
                    {t(locale, `Defaults removed here: ${removed}. Add one again to allow it.`,
                      `Hier entfernte Standardwerte: ${removed}. Fügen Sie einen Wert wieder hinzu, um ihn zu erlauben.`)}
                  </p>
                ) : null}
              </dd>
            </Fragment>
          );
        })}
        <dt>{operators}</dt>
        <dd><ChipListEditor label={operators} values={value.lists.operators} disabled={disabled} testId="command-operators"
          onChange={(next) => setList("operators", next)} /></dd>
      </dl>
    </section>
  );
}
