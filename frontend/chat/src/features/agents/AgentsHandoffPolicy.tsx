import { useEffect, useState } from "react";

import { text, useLocale } from "../../i18n/index";
import { loadHandoffPolicy, saveHandoffPolicy } from "./handoffPolicyApi";
import { policyBody, policyProblems, readHandoffPolicy } from "./handoffPolicyModel";
import type { AllowedRequesters, HandoffPolicy, HandoffPolicyAnswer, HandoffMode, PushMode } from "./handoffPolicyModel";
import {
  policyExplanationTexts, policyLoadProblemText, policyProblemTexts, policySaveText, type PolicyLoadProblem, type PolicySaveOutcome,
} from "./handoffPolicyText";

type Words = { en: string; de: string };

const MODES: Array<{ mode: HandoffMode; label: Words; help: Words }> = [
  { mode: "confirm", label: { en: "Confirm each handoff", de: "Jede Übergabe bestätigen" },
    help: { en: "The receiving person or a Workspace admin confirms every takeover.",
      de: "Die empfangende Person oder ein Workspace-Admin bestätigt jede Übernahme." } },
  { mode: "auto", label: { en: "Hand over automatically", de: "Automatisch übergeben" },
    help: { en: "Octryx confirms a takeover by itself when the rules below hold; otherwise a person confirms.",
      de: "Octryx bestätigt eine Übernahme selbst, wenn die Regeln unten erfüllt sind; sonst bestätigt eine Person." } },
];

function useHandoffPolicy(projectId: string) {
  const [answer, setAnswer] = useState<HandoffPolicyAnswer | null>(null);
  const [draft, setDraft] = useState<HandoffPolicy | null>(null);
  const [problem, setProblem] = useState<PolicyLoadProblem | null>(null);
  const [message, setMessage] = useState<PolicySaveOutcome | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let current = true;
    setAnswer(null);
    setProblem(null);
    loadHandoffPolicy(projectId).then((payload) => {
      if (!current) return;
      const read = readHandoffPolicy(payload);
      if (!read) setProblem({ kind: "unreadable" });
      else { setAnswer(read); setDraft(read.policy); }
    }).catch((error) => {
      if (current) setProblem({ kind: "failed", error });
    });
    return () => { current = false; };
  }, [projectId]);

  const update = (patch: Partial<HandoffPolicy>) => { setMessage(null); setDraft((previous) => (previous ? { ...previous, ...patch } : previous)); };
  const invalid = draft ? policyProblems(draft).length > 0 : false;
  const changed = Boolean(answer && draft && JSON.stringify(policyBody(answer.policy)) !== JSON.stringify(policyBody(draft)));

  const save = async () => {
    if (!draft || invalid) return;
    setBusy(true);
    setMessage(null);
    try {
      const result = await saveHandoffPolicy(projectId, policyBody(draft));
      const read = result.ok ? readHandoffPolicy(result.body) : null;
      if (read) {
        setAnswer(read);
        setDraft(read.policy);
        setMessage({ kind: "saved" });
      } else {
        setMessage(result.ok ? { kind: "unreadable" } : { kind: "refused", status: result.status, body: result.body });
      }
    } catch {
      setMessage({ kind: "unreachable" });
    } finally {
      setBusy(false);
    }
  };
  return { answer, draft, setDraft, problem, message, setMessage, busy, update, invalid, changed, save };
}

type Update = (patch: Partial<HandoffPolicy>) => void;

function NumberField({ label, ariaLabel, min, max, value, onChange }: {
  label: string; ariaLabel: string; min: number; max: number; value: number; onChange: (value: number) => void;
}) {
  return (
    <label className="admin-panel__field"><span>{label}</span>
      <input type="number" min={min} max={max} step={1} value={value} aria-label={ariaLabel}
        onChange={(event) => onChange(Number(event.target.value))} />
    </label>
  );
}

function AutoModeFields({ shown, update }: { shown: HandoffPolicy; update: Update }) {
  const locale = useLocale();
  return (
    <>
      <NumberField label={text(locale, "Holder threshold (% of weekly allowance)", "Schwelle des haltenden Agenten (% des Wochenkontingents)")}
        ariaLabel={text(locale, "Holder threshold", "Schwelle des haltenden Agenten")} min={1} max={100}
        value={shown.autoThresholdPct} onChange={(value) => update({ autoThresholdPct: value })} />
      <NumberField label={text(locale, "Required spare allowance of the requester (%)", "Erforderliches freies Kontingent des anfragenden Agenten (%)")}
        ariaLabel={text(locale, "Required spare allowance", "Erforderliches freies Kontingent")} min={0} max={99}
        value={shown.requireSparePct} onChange={(value) => update({ requireSparePct: value })} />
      {shown.offerTimeoutMinutes !== null ? (
        <NumberField label={text(locale, "Offer moves to the next agent after (minutes)", "Angebot geht an den nächsten Agenten nach (Minuten)")}
          ariaLabel={text(locale, "Offer moves on after", "Angebot geht weiter nach")} min={1} max={1440}
          value={shown.offerTimeoutMinutes} onChange={(value) => update({ offerTimeoutMinutes: value })} />
      ) : null}
      <label className="admin-panel__field"><span>{text(locale, "Who may receive automatically", "Wer automatisch übernehmen darf")}</span>
        <select value={shown.allowedRequesters} aria-label={text(locale, "Allowed requesters", "Zugelassene Anfragende")}
          onChange={(event) => update({ allowedRequesters: event.target.value as AllowedRequesters })}>
          <option value="members">{text(locale, "Any Workspace member's agent", "Agenten aller Workspace-Mitglieder")}</option>
          <option value="admins_and_owners">{text(locale, "Only agents of admins and owners", "Nur Agenten von Admins und Eigentümern")}</option>
        </select>
      </label>
    </>
  );
}

function PolicyGrid({ shown, update }: { shown: HandoffPolicy; update: Update }) {
  const locale = useLocale();
  const travels = text(locale, "Work in progress travels as", "Unfertige Arbeit wird übergeben als");
  return (
    <div className="agents-handoff-policy__grid">
      {shown.mode === "auto" ? <AutoModeFields shown={shown} update={update} /> : null}
      {shown.autoTriggerPct !== null ? (
        <NumberField label={text(locale, "Hand over by itself at (% of the allowance or daily budget)", "Selbst übergeben bei (% des Kontingents oder Tagesbudgets)")}
          ariaLabel={text(locale, "Automatic handoff trigger", "Auslöser der automatischen Übergabe")} min={1}
          max={100} value={shown.autoTriggerPct} onChange={(value) => update({ autoTriggerPct: value })} />
      ) : null}
      {shown.push !== null ? (
        <label className="admin-panel__field"><span>{travels}</span>
          <select value={shown.push} aria-label={travels}
            onChange={(event) => update({ push: event.target.value as PushMode })}>
            <option value="branch">{text(locale, "A branch on the registered repository (bundle if the push fails)",
              "Branch im registrierten Repository (Bundle, falls der Push fehlschlägt)")}</option>
            <option value="bundle_only">{text(locale, "A bundle on Octryx only", "Nur als Bundle auf Octryx")}</option>
            <option value="off">{text(locale, "Nothing: it stays on the machine", "Gar nicht: Sie bleibt auf dem Rechner")}</option>
          </select>
        </label>
      ) : null}
    </div>
  );
}

function PolicyFields({ projectId, shown, disabled, update }: { projectId: string; shown: HandoffPolicy; disabled: boolean; update: Update }) {
  const locale = useLocale();
  return (
    <fieldset className="agents-handoff-policy__fields" disabled={disabled}>
      <legend className="agents-handoff-policy__legend">{text(locale, "Mode", "Modus")}</legend>
      <div className="agents-choice-cards" role="radiogroup" aria-label={text(locale, "Handoff mode", "Übergabemodus")}>
        {MODES.map(({ mode, label, help }) => (
          <label key={mode} className="admin-option-card">
            <input type="radio" name={`handoff-mode-${projectId}`} value={mode} checked={shown.mode === mode}
              onChange={() => update({ mode })} />
            <span className="admin-option-card__body">
              <span className="admin-option-card__title">{text(locale, label.en, label.de)}</span>
              <span className="admin-option-card__desc">{text(locale, help.en, help.de)}</span>
            </span>
          </label>
        ))}
      </div>
      <PolicyGrid shown={shown} update={update} />
    </fieldset>
  );
}

function PolicyBody({ projectId, answer, shown, policy }: {
  projectId: string; answer: HandoffPolicyAnswer; shown: HandoffPolicy; policy: ReturnType<typeof useHandoffPolicy>;
}) {
  const locale = useLocale();
  const { busy, invalid, changed, message, update, setDraft, setMessage, save } = policy;
  const saved = message?.kind === "saved";
  return (
    <>
      <p className="agents-area__hint" data-testid="agents-handoff-policy-source">
        {answer.source === "default" ? text(locale, "This Workspace uses the default policy.", "Dieser Workspace verwendet die Standardrichtlinie.")
          : text(locale, "This Workspace has its own policy.", "Dieser Workspace hat eine eigene Richtlinie.")}
        {answer.canEdit ? "" : text(locale, " Read-only: Workspace admins and owners can change it.",
          " Schreibgeschützt: Admins und Eigentümer des Workspace können sie ändern.")}
      </p>
      <PolicyFields projectId={projectId} shown={shown} disabled={!answer.canEdit || busy} update={update} />
      <div className="agents-area__hint" data-testid="agents-handoff-policy-explanation">
        {policyExplanationTexts(locale, shown).map((line) => <p key={line} className="agents-handoff-policy__line">{line}</p>)}
      </div>
      {policyProblemTexts(locale, shown).map((entry) => <p key={entry} className="work-area__error" role="alert">{entry}</p>)}
      {answer.canEdit ? (
        <div className="agents-board__actions agents-board__actions--end">
          {changed ? (
            <button type="button" className="admin-panel__action-btn" disabled={busy}
              onClick={() => { setDraft(answer.policy); setMessage(null); }}>{text(locale, "Discard changes", "Änderungen verwerfen")}</button>
          ) : null}
          <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" disabled={busy || !changed || invalid}
            onClick={() => void save()}>
            {busy ? text(locale, "Saving…", "Wird gespeichert…") : text(locale, "Save handoff policy", "Übergaberichtlinie speichern")}
          </button>
        </div>
      ) : null}
      {message ? (
        <p className={saved ? "agents-area__hint" : "work-area__error"} role={saved ? "status" : "alert"}
          data-testid="agents-handoff-policy-message">{policySaveText(locale, message)}</p>
      ) : null}
    </>
  );
}

// "Automatic handoff" in Agents → Claims and handoffs (root freeze 3b): the Workspace's handoff mode. Members
// read it; Workspace admins/owners and platform admins (the server's `can_edit`) change it. The plain-language
// explanation is built from the values, so it always says what the server will do.
export function AgentsHandoffPolicy({ projectId }: { projectId: string }) {
  const locale = useLocale();
  const policy = useHandoffPolicy(projectId);
  const { answer, draft, problem } = policy;
  const shown = draft ?? answer?.policy ?? null;
  const title = text(locale, "Automatic handoff", "Automatische Übergabe");
  return (
    <section className="admin-panel__card agents-board" aria-label={title} data-testid="agents-handoff-policy">
      <div className="admin-panel__section-header"><h2 className="agents-area__section-title">{title}</h2></div>
      {problem ? <p className="work-area__error" role="alert" data-testid="agents-handoff-policy-error">{policyLoadProblemText(locale, problem)}</p>
        : !answer || !shown ? <p className="agents-area__hint" role="status">{text(locale, "Loading the handoff policy…", "Übergaberichtlinie wird geladen…")}</p>
          : <PolicyBody projectId={projectId} answer={answer} shown={shown} policy={policy} />}
    </section>
  );
}
