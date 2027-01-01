import { useState } from "react";

import { useAdminNavigation } from "../../../features/navigation/adminNavigation";
import { SettingsDrawer } from "../../../features/projectsTab/SettingsDrawer";
import { Checks } from "../../../features/settingsKit/SettingsKit";
import { text as t, useLocale, type Locale } from "../../../i18n/index";
import type { CatalogLevel } from "./classificationLevelCatalog";
import type { EffectRule, EffectType } from "./classificationEffectsModel";
import { effectPolicyText, effectRuleId, effectRuleSentence, effectWord } from "./classificationEffectsModel";

type Step = 1 | 2 | 3;
const steps = (locale: Locale): [Step, string][] => [
  [1, t(locale, "Effect", "Wirkung")], [2, t(locale, "Where", "Wo")], [3, t(locale, "Preview", "Vorschau")],
];

type RuleStepTabsProps = { step: Step; effect: EffectType | null; setStep: (step: Step) => void };

function RuleStepTabs({ step, effect, setStep }: RuleStepTabsProps) {
  const locale = useLocale();
  return (
    <div className="sk-steps">
      {steps(locale).map(([value, label]) => (
        <button key={value} type="button" className="sk-step" aria-current={step === value ? "step" : undefined}
          disabled={value > 1 && !effect} onClick={() => setStep(value)}>
          <span className="sk-step__n">{value}</span>{label}
        </button>
      ))}
    </div>
  );
}

type RuleFooterProps = { step: Step; effect: EffectType | null; duplicate: boolean; setStep: (step: Step) => void; next: () => void; onClose: () => void };

function RuleFooter({ step, effect, duplicate, setStep, next, onClose }: RuleFooterProps) {
  const locale = useLocale();
  return (
    <>
      <button type="button" className="admin-panel__action-btn" onClick={onClose}>{t(locale, "Cancel", "Abbrechen")}</button>
      <button type="button" className="admin-panel__action-btn" disabled={step === 1} onClick={() => setStep((step - 1) as Step)}>{t(locale, "Back", "Zurück")}</button>
      <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" data-testid="rule-next"
        disabled={!effect || (step === 3 && duplicate)} onClick={next}>
        {step === 3 ? t(locale, "Add to draft", "In den Entwurf übernehmen") : t(locale, "Next", "Weiter")}
      </button>
    </>
  );
}

type EffectStepProps = { catalog: EffectType[]; effect: EffectType | null; pick: (item: EffectType) => void; onWritePolicy: () => void };

function EffectStep({ catalog, effect, pick, onWritePolicy }: EffectStepProps) {
  const locale = useLocale();
  return (
    <>
      <p className="sk-hint">{t(locale, "Pick what the rule controls. Only effects the platform can enforce are offered.",
        "Wählen Sie, was die Regel steuert. Wählbar ist nur, was die Plattform durchsetzen kann.")}</p>
      <div className="sk-option-grid" role="radiogroup" aria-label={t(locale, "Effect", "Wirkung")}>
        {catalog.map((item) => (
          <label key={item.key} className="admin-option-card">
            <input type="radio" name="classification-effect" checked={effect?.key === item.key} disabled={!item.enforced}
              data-testid={`rule-effect-${item.key}`} onChange={() => pick(item)} />
            <span className="admin-option-card__body">
              <span className="admin-option-card__title">{effectWord(item, "label", locale)}</span>
              <span className="admin-option-card__desc">{effectWord(item, "description", locale)}</span>
              {!item.enforced ? <span className="sk-muted">{t(locale, "Not available yet", "Noch nicht verfügbar")}</span> : null}
            </span>
          </label>
        ))}
      </div>
      <p className="sk-hint">
        {t(locale, "Something else? ", "Etwas anderes? ")}
        <button type="button" className="sk-link" onClick={onWritePolicy}>{t(locale, "Write a policy", "Richtlinie schreiben")}</button>.
      </p>
    </>
  );
}

type WhereStepProps = {
  effect: EffectType;
  levels: CatalogLevel[];
  servers: string[];
  param: string;
  setParam: (param: string) => void;
  fromLevel: string;
  setFromLevel: (level: string) => void;
};

function WhereStep({ effect, levels, servers, param, setParam, fromLevel, setFromLevel }: WhereStepProps) {
  const locale = useLocale();
  return (
    <>
      <label className="admin-panel__field"><span>{t(locale, "Setting", "Einstellung")}</span>
        <select value={param} data-testid="rule-param" onChange={(event) => setParam(event.target.value)}>
          {effect.param === "server" ? (
            <>
              <option value="*">{t(locale, "Every MCP server: off", "Alle MCP-Server: aus")}</option>
              {servers.map((server) => <option key={server} value={server}>{server}{t(locale, ": off", ": aus")}</option>)}
            </>
          ) : <option value="off">{t(locale, "Off", "Aus")}</option>}
        </select>
      </label>
      <label className="admin-panel__field"><span>{t(locale, "Applies at and above", "Gilt ab Stufe")}</span>
        <select value={fromLevel} data-testid="rule-from" onChange={(event) => setFromLevel(event.target.value)}>
          {levels.map((level) => <option key={level.key} value={level.key}>{level.label}</option>)}
        </select>
      </label>
      <p className="sk-note">{t(locale, "Below that level the rule does not restrict anything. Workspaces may still make it stricter.",
        "Unterhalb dieser Stufe schränkt die Regel nichts ein. Arbeitsbereiche dürfen sie trotzdem verschärfen.")}</p>
    </>
  );
}

type PreviewStepProps = {
  effect: EffectType | null;
  sentence: string;
  policy: string;
  duplicate: boolean;
  affected: number | null;
};

function affectedText(affected: number | null, locale: Locale): string {
  if (affected === null) return t(locale, "Workspaces affected: loading…", "Betroffene Arbeitsbereiche: wird geladen…");
  return t(locale, `${affected} ${affected === 1 ? "Workspace" : "Workspaces"} affected`,
    `${affected} ${affected === 1 ? "Arbeitsbereich" : "Arbeitsbereiche"} betroffen`);
}

function PreviewStep({ effect, sentence, policy, duplicate, affected }: PreviewStepProps) {
  const locale = useLocale();
  const enforcedAt = effect ? effectWord(effect, "enforcedAt", locale) : "";
  return (
    <>
      <p className="sk-sentence" data-testid="rule-sentence">{sentence}</p>
      <div className="work-detail__section">
        <h3>{t(locale, "Generated policy", "Erzeugte Richtlinie")}</h3>
        <pre className="sk-code">{policy}</pre>
      </div>
      <div className="work-detail__section">
        <h3>{t(locale, "Impact", "Auswirkung")}</h3>
        <Checks items={[
          ...(duplicate ? [{ state: "bad" as const, text: t(locale, "This rule is already in the draft", "Diese Regel ist bereits im Entwurf") }] : []),
          { state: "info", text: affectedText(affected, locale) },
          { state: "info", text: t(locale, `Enforced at: ${enforcedAt}`, `Durchgesetzt bei: ${enforcedAt}`) },
          { state: "info", text: t(locale, "Saved policy test cases run on submit; published only after review under the Approval rule",
            "Gespeicherte Richtlinien-Testfälle laufen beim Einreichen; veröffentlicht wird erst nach der Prüfung gemäss Freigaberegel") },
        ]} />
      </div>
    </>
  );
}

// Add rule, three steps: the effect from the closed catalog (only effects
// the platform can enforce can be picked), where it applies (a setting and the level it applies from), and a preview
// (the rule as a sentence, its generated policy, the Workspaces it touches).
export function ClassificationAddRuleDrawer({ catalog, levels, servers, existing, workspaceLevels, levelLabel, onClose, onSave }: {
  catalog: EffectType[];
  levels: CatalogLevel[];
  servers: string[];
  existing: EffectRule[];
  workspaceLevels: (string | null)[] | null;
  levelLabel: (key: string) => string;
  onClose: () => void;
  onSave: (rule: EffectRule) => void;
}) {
  const locale = useLocale();
  const { openAdminTab } = useAdminNavigation();
  const [step, setStep] = useState<Step>(1);
  const [effect, setEffect] = useState<EffectType | null>(null);
  const [param, setParam] = useState("off");
  const middle = levels[Math.floor(levels.length / 2)]?.key ?? levels[0]?.key ?? "";
  const [fromLevel, setFromLevel] = useState(middle);

  const rule: EffectRule | null = effect ? { effect: effect.key, param, from_level: fromLevel } : null;
  const duplicate = rule ? existing.some((item) => effectRuleId(item) === effectRuleId(rule)) : false;
  const fromRank = levels.find((level) => level.key === fromLevel)?.rank ?? 0;
  const affected = workspaceLevels?.filter((key) => (levels.find((level) => level.key === key)?.rank ?? -1) >= fromRank).length ?? null;
  const pick = (item: EffectType) => {
    setEffect(item);
    setParam(item.param === "server" ? (servers[0] ?? "*") : "off");
  };
  const next = () => {
    if (step < 3) setStep((step + 1) as Step);
    else if (rule) onSave(rule);
  };

  return (
    <SettingsDrawer eyebrow={t(locale, "Classification · Draft", "Klassifizierung · Entwurf")} title={t(locale, "Add rule", "Regel hinzufügen")}
      size="detail" onClose={onClose}
      footer={(
        <RuleFooter step={step} effect={effect} duplicate={duplicate} setStep={setStep} next={next} onClose={onClose} />
      )}>
      <div className="sk-page" data-testid="classification-add-rule">
        <RuleStepTabs step={step} effect={effect} setStep={setStep} />
        {step === 1 ? (
          <EffectStep catalog={catalog} effect={effect} pick={pick} onWritePolicy={() => openAdminTab("cedarPolicies")} />
        ) : null}
        {step === 2 && effect ? (
          <WhereStep effect={effect} levels={levels} servers={servers} param={param} setParam={setParam} fromLevel={fromLevel}
            setFromLevel={setFromLevel} />
        ) : null}
        {step === 3 && rule ? (
          <PreviewStep effect={effect} sentence={effectRuleSentence(rule, catalog, levelLabel, locale)}
            policy={effectPolicyText(rule, levels, effectRuleSentence(rule, catalog, levelLabel))} duplicate={duplicate} affected={affected} />
        ) : null}
      </div>
    </SettingsDrawer>
  );
}

// An added rule's own drawer: the sentence, its generated policy, and remove (into the draft).
export function ClassificationRuleDetailDrawer({ title, sentence, policy, editable, onClose, onRemove }: {
  title: string;
  sentence: string;
  policy: string;
  editable: boolean;
  onClose: () => void;
  onRemove: () => void;
}) {
  const locale = useLocale();
  return (
    <SettingsDrawer eyebrow={t(locale, "Classification · Added rule", "Klassifizierung · Hinzugefügte Regel")} title={title} size="edit" onClose={onClose}
      footer={(
        <>
          {editable ? <button type="button" className="admin-panel__action-btn admin-panel__danger-btn" data-testid="rule-remove" onClick={onRemove}>{t(locale, "Remove rule", "Regel entfernen")}</button> : null}
          <button type="button" className="admin-panel__action-btn" onClick={onClose}>{t(locale, "Close", "Schliessen")}</button>
        </>
      )}>
      <div className="sk-page">
        <p className="sk-sentence">{sentence}</p>
        <div className="work-detail__section"><h3>{t(locale, "Generated policy", "Erzeugte Richtlinie")}</h3><pre className="sk-code">{policy}</pre></div>
      </div>
    </SettingsDrawer>
  );
}
