// The designer's top bar: the way back, the workflow's name and status, and Save draft, Request publishing and Publish.
import { say } from "../canvasText";
import { StatusLabel } from "../../../../../layout/StatusLabel";
import { designerStatus, phasedStatusLabel, publishBlockReason, type PhasedView } from "../phasedWorkflowModel";

export function DesignerHeader({ view, title, setTitle, dirty, busy, onBack, save, requestPublishing, publish }: {
  view: PhasedView;
  title: string;
  setTitle: (title: string) => void;
  dirty: boolean;
  busy: boolean;
  onBack?: () => void;
  save: () => Promise<unknown>;
  requestPublishing: () => Promise<unknown>;
  publish: () => Promise<unknown>;
}) {
  const inReview = view.review_state === "awaiting_approval";
  const saveFirst = say("Save the draft first.", "Speichern Sie zuerst den Entwurf.");
  const requestBlocked = dirty ? saveFirst
    : !view.validation_report.valid ? say("Fix the problems listed above first.", "Beheben Sie zuerst die aufgeführten Probleme.")
      : inReview ? say("Already waiting for another admin.", "Die Prüfung durch einen anderen Admin steht noch aus.") : "";
  const blocked = dirty ? saveFirst : publishBlockReason(view, { busy })
    || (view.can_publish === false ? view.publish_reason || say("A second admin publishes this version.", "Ein zweiter Admin veröffentlicht diese Version.") : "");
  const status = designerStatus(view);
  return (
    <div className="flow-builder__topbar">
      {onBack ? <button type="button" className="admin-panel__action-btn flow-builder__back" onClick={onBack}>{say("← All workflows", "← Alle Workflows")}</button> : null}
      <div className="flow-builder__title-block">
        <span className="admin-panel__eyebrow">{say("Workflow · Runs in phases", "Workflow · Läuft in Phasen")}</span>
        <div className="flow-builder__title-row">
          <input className="admin-panel__input dsg__name" data-testid="designer-name" aria-label={say("Name of the workflow", "Name des Workflows")} value={title}
            onChange={(event) => setTitle(event.target.value)} />
          <span data-testid="designer-status" data-status={status}>
            <StatusLabel label={status === "in review" ? say(`In review · draft v${view.version}`, `In Prüfung · Entwurf v${view.version}`) : phasedStatusLabel(view)}
              tone={status === "published" ? "neutral" : "attention"} />
          </span>
        </div>
      </div>
      <div className="flow-builder__header-actions">
        <button type="button" className="admin-panel__action-btn" data-testid="designer-save-draft" disabled={busy || !dirty}
          title={dirty ? say("Save this unfinished draft", "Unfertigen Entwurf speichern") : say("Nothing changed since the last save", "Keine Änderungen seit dem letzten Speichern")}
          onClick={() => void save()}>{say("Save draft", "Entwurf speichern")}</button>
        <button type="button" className="admin-panel__action-btn" data-testid="designer-request-publish"
          disabled={busy || Boolean(requestBlocked)} title={requestBlocked || say("Ask another admin to check and publish this version", "Einen anderen Admin um Prüfung und Veröffentlichung bitten")}
          onClick={() => void requestPublishing()}>{say("Request publishing", "Veröffentlichung anfragen")}</button>
        {blocked ? <span className="admin-panel__hint aw-publish-reason" data-testid="phased-publish-reason" title={blocked}>{blocked}</span> : null}
        <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" disabled={Boolean(blocked) || busy}
          title={blocked || say("Make this version the one new runs use", "Diese Version für neue Läufe verwenden")} onClick={() => void publish()}>{say("Publish", "Veröffentlichen")}</button>
      </div>
    </div>
  );
}
