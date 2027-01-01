import { useEffect, useRef, useState } from "react";

import { SegmentedTabs } from "../../../layout/SegmentedTabs";
import { SettingsDrawer } from "../../../features/projectsTab/SettingsDrawer";
import type { IntakeSource } from "../../../features/work/intake/workIntakeTypes";
import { newDraft } from "../../../features/work/intake/workIntakeDraft";
import type { IntakeDraft } from "../../../features/work/intake/workIntakeDraft";
import { RestHowStep, RestWhatStep } from "../../../features/work/intake/WorkIntakeRestSteps";
import { REST_SOURCE } from "../../../features/work/intake/restIntakeForm";
import { say, useFlowText, type Message } from "../flows/flowText";
import { PreviewStep, SourceStep, WhenStep } from "./WorkIntakeSetupSteps";
import { HowStep } from "./WorkIntakeHowStep";
import { WhatStep } from "./WorkIntakeWhatStep";
import { stepTitles } from "./intakeText";
import { sourceLabel } from "./workIntakeModel";
import { intakeActions, useIntakeLoads, useIntakeSetupState, type IntakeSetupTarget, type SetupState } from "./useIntakeSetup";

type SetupProps = {
  workspaceId: string;
  workspaceName: string;
  sources: IntakeSource[];
  target: IntakeSetupTarget;
  onClose: () => void;
  onDone: (message: Message) => void;
  onOpenConnectors: () => void;
  /** The Workspace workflow's Sync as the overview reports it (`workflowModeOf`); undefined: read the workflows. */
  workflowMode?: string | null;
};

// Set up or edit one intake (§3.2): Source → What → When → How → Preview, then Enable. The intake is saved when
// the preview runs; a new intake stays off until it is enabled after a successful preview.
export function WorkIntakeSetupDrawer({ workspaceId, workspaceName, sources, target, onClose, onDone, onOpenConnectors, workflowMode }: SetupProps) {
  const { locale, t } = useFlowText();
  const state = useIntakeSetupState(sources, target);
  useIntakeLoads(workspaceId, target, state);
  const [leaving, setLeaving] = useState<{ go: () => void } | null>(null);
  const { draft, unsaved, step, setStep, busy, preview, error } = state;
  const eyebrow = `${t("Work · Intake", "Arbeit · Eingang")} · ${workspaceName}`;
  const editTitle = t("Edit intake", "Eingang bearbeiten");

  if (!draft) {
    return <SettingsDrawer eyebrow={eyebrow} title={editTitle} size="detail" onClose={onClose}>
      {error ? <div className="work-area__error" role="alert">{say(locale, error)}</div>
        : <p className="admin-panel__hint" role="status">{t("Loading the intake…", "Eingang wird geladen…")}</p>}
    </SettingsDrawer>;
  }

  const { update, next } = intakeActions(draft, state, workspaceId, onDone);
  // Changes no save has stored would be lost, so leaving asks first.
  const leave = (go: () => void) => { if (unsaved) setLeaving({ go }); else go(); };
  const kind = sourceLabel(draft.source_type);
  const last = draft.is_active ? t("Done", "Fertig") : t("Enable intake", "Eingang aktivieren");
  const nextLabel = step === 3 ? t("Run preview", "Vorschau starten") : step === 4 ? last : t("Next", "Weiter");
  const footer = (
    <>
      <button type="button" className="admin-panel__action-btn" disabled={step === 0 || busy} onClick={() => setStep(step - 1)}>{t("Back", "Zurück")}</button>
      <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary"
        disabled={busy || (step === 4 && !preview)} onClick={next}>{busy ? t("Working…", "In Arbeit…") : nextLabel}</button>
    </>
  );
  return (
    <SettingsDrawer eyebrow={eyebrow} size="detail" onClose={() => leave(onClose)} footer={footer}
      title={draft.id ? editTitle : t(`New ${kind} intake`, `Neuer ${kind}-Eingang`)}>
      {leaving ? <LeaveQuestion onLeave={leaving.go} onStay={() => setLeaving(null)} /> : null}
      <SegmentedTabs label={t("Setup steps", "Einrichtungsschritte")} idPrefix="work-intake-step" size="small" value={String(step)}
        onChange={(key) => setStep(Number(key))}
        tabs={stepTitles(locale).map((label, index) => ({ key: String(index), label: `${index + 1} ${label}`, disabled: index > step }))} />
      <IntakeStepPane draft={draft} state={state} update={update} workspaceId={workspaceId} workflowMode={workflowMode}
        onOpenConnectors={() => leave(onOpenConnectors)} />
      {error ? <div className="work-area__error" role="alert">{say(locale, error)}</div> : null}
    </SettingsDrawer>
  );
}

function LeaveQuestion({ onLeave, onStay }: { onLeave: () => void; onStay: () => void }) {
  const { t } = useFlowText();
  const safe = useRef<HTMLButtonElement>(null);
  useEffect(() => { safe.current?.focus(); }, []);
  const question = t("Leave without saving? Your changes to this intake are lost.",
    "Ohne Speichern verlassen? Deine Änderungen an diesem Eingang gehen verloren.");
  return (
    <div className="work-flows__confirm" role="group" aria-label={question} data-testid="intake-leave"
      onKeyDown={(event) => { if (event.key === "Escape") { event.stopPropagation(); onStay(); } }}>
      <p>{question}</p>
      <div className="work-flows__actions">
        <button type="button" className="work-area__button work-area__button--danger" data-testid="intake-leave-confirm" onClick={onLeave}>
          {t("Discard changes", "Änderungen verwerfen")}
        </button>
        <button ref={safe} type="button" className="work-area__button" onClick={onStay}>{t("Keep editing", "Weiter bearbeiten")}</button>
      </div>
    </div>
  );
}

function IntakeStepPane({ draft, state, update, workspaceId, workflowMode, onOpenConnectors }: {
  draft: IntakeDraft; state: SetupState; update: (patch: Partial<IntakeDraft>) => void; workspaceId: string;
  workflowMode?: string | null; onOpenConnectors: () => void;
}) {
  const { step, found, count, preview, fieldErrors, connections } = state;
  const rest = draft.source_type === REST_SOURCE;
  return (
    <div className="work-intake__pane" data-testid={`intake-step-${step}`}>
      {step === 0 ? <SourceStep draft={draft} connections={connections} onOpenConnectors={onOpenConnectors}
        update={(patch) => {
          const kindChanged = patch.source_type !== undefined && patch.source_type !== draft.source_type;
          // A REST API's operations are its own: another API starts the Custom REST form over.
          const apiChanged = draft.source_type === REST_SOURCE && patch.connection_id !== draft.connection_id;
          const fresh = newDraft(patch.source_type ?? draft.source_type, patch.connection_id ?? draft.connection_id);
          update((kindChanged || apiChanged) && !draft.id
            ? { ...patch, what: fresh.what, how: fresh.how, schedule: fresh.schedule, rest: fresh.rest } : patch);
        }} /> : null}
      {step === 1 && rest ? <RestWhatStep draft={draft} found={found} update={update} errors={fieldErrors} /> : null}
      {step === 1 && !rest ? <WhatStep draft={draft} found={found} count={count} update={update} /> : null}
      {step === 2 ? <WhenStep draft={draft} update={update} /> : null}
      {step === 3 ? <HowStep draft={draft} found={found} workspaceId={workspaceId} update={update}
        workflowMode={workflowMode} syncError={fieldErrors["how.sync_mode"]} sourceParts={rest
        ? <RestHowStep draft={draft} found={found} workspaceId={workspaceId} update={update} errors={fieldErrors} /> : undefined} /> : null}
      {step === 4 ? <PreviewStep draft={draft} preview={preview} found={found} /> : null}
    </div>
  );
}
