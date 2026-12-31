// Side panel of a box in the phased workflow chart: who runs it, its rules, checks, exits and loops.
import { useLocale } from "../../../../i18n/index";
import { AdvancedSection, FormSection } from "../../../../layout/FormSection";
import { SidePanel } from "../../../../layout/SidePanel";
import { StatusLabel, type StatusTone } from "../../../../layout/StatusLabel";
import { say } from "./canvasText";
import type { EdgeTone } from "./phasedGraphTypes";
import type { NodeDetails } from "./phasedNodeDetails";
import type { PhasedNode } from "./phasedWorkflowModel";

const EXIT_TONES: Record<EdgeTone, StatusTone> = { success: "success", failure: "problem", neutral: "neutral", loop: "attention" };

type Props = {
  selected: PhasedNode;
  details: NodeDetails;
  unsavedLayout: boolean;
  onClose: () => void;
  onOpenSteps: () => void;
};

// The panel's footer: a phase also opens its steps, unless moved boxes are not saved yet.
function NodePanelActions({ isPhase, unsavedLayout, onClose, onOpenSteps }: {
  isPhase: boolean;
  unsavedLayout: boolean;
  onClose: () => void;
  onOpenSteps: () => void;
}) {
  return (
    <>
      {isPhase ? (
        <button type="button" className="admin-panel__action-btn" disabled={unsavedLayout}
          title={unsavedLayout
            ? say("Save or undo the moved boxes first", "Speichern Sie zuerst die verschobenen Boxen oder machen Sie das Verschieben rückgängig")
            : say("Open this phase's steps and checks", "Schritte und Prüfungen dieser Phase öffnen")}
          onClick={onOpenSteps}>
          {say("Open steps", "Schritte öffnen")}
        </button>
      ) : null}
      <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" onClick={onClose}>
        {say("Done", "Fertig")}
      </button>
    </>
  );
}

function NodeExits({ exits }: { exits: NodeDetails["exits"] }) {
  return (
    <FormSection title={say("What happens next", "Wie es weitergeht")}>
      <ul className="aw-pnode__list aw-pnode__exits">
        {exits.map((exit, index) => (
          <li key={`${index}-${exit.label}-${exit.target}`} className="aw-pnode__exit">
            <StatusLabel label={exit.label} tone={EXIT_TONES[exit.tone]} />
            <span className="aw-pnode__exit-target">{exit.loop ? say("back to", "zurück zu") : "→"} {exit.target}</span>
          </li>
        ))}
      </ul>
    </FormSection>
  );
}

export function PhasedNodePanel({ selected, details, unsavedLayout, onClose, onOpenSteps }: Props) {
  useLocale();
  return (
    <SidePanel
      title={selected.title || selected.id}
      subtitle={details.kindLabel}
      onClose={onClose}
      testId="phased-node-panel"
      size="narrow"
      footer={(
        <NodePanelActions isPhase={selected.kind === "phase"} unsavedLayout={unsavedLayout} onClose={onClose} onOpenSteps={onOpenSteps} />
      )}
    >
      <div className="aw-pnode">
        <FormSection title={say("Who runs it", "Wer führt es aus")}>
          <p className="aw-pnode__who">{details.who}</p>
          {details.what ? <p className="aw-pnode__what">{details.what}</p> : null}
        </FormSection>
        {details.rules.length ? (
          <FormSection title={say("What it may do", "Was erlaubt ist")}>
            <ul className="aw-pnode__list">
              {details.rules.map((rule) => <li key={rule}>{rule}</li>)}
            </ul>
          </FormSection>
        ) : null}
        {details.checks.length ? (
          <FormSection title={selected.kind === "gate" ? say("Passes when", "Bestanden, wenn") : say("Done when", "Fertig, wenn")}>
            <ul className="aw-pnode__list">
              {details.checks.map((check, index) => (
                <li key={`${index}-${check.label}`} className="aw-pnode__row">
                  <span>{check.label}</span>
                  <StatusLabel label={check.blocking ? say("Required", "Erforderlich") : say("Reminder", "Hinweis")} tone="neutral" />
                </li>
              ))}
            </ul>
          </FormSection>
        ) : null}
        {details.exits.length ? (
          <NodeExits exits={details.exits} />
        ) : null}
        {details.loopsIn.length ? (
          <FormSection title={say("Comes back here", "Kommt hierher zurück")}>
            <ul className="aw-pnode__list">
              {details.loopsIn.map((line) => <li key={line}>{line}</li>)}
            </ul>
          </FormSection>
        ) : null}
        <AdvancedSection label="Details" testId="phased-node-details">
          <pre className="aw-pnode__raw">{JSON.stringify({ id: selected.id, kind: selected.kind, ...details.raw }, null, 2)}</pre>
        </AdvancedSection>
      </div>
    </SidePanel>
  );
}
