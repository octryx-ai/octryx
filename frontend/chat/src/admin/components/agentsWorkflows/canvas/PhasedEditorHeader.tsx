// Top bar of a phased workflow: back link, title and status, texts link, Edit as draft and Publish.
import { useLocale } from "../../../../i18n/index";
import { promptTextsHref } from "../../../editorLinks";
import { StatusLabel } from "../../../../layout/StatusLabel";
import { say } from "./canvasText";
import { designerStatus, phasedStatusLabel, type PhasedView } from "./phasedWorkflowModel";

type Props = {
  view: PhasedView;
  busy: boolean;
  blocked: string | null;
  onBack?: () => void;
  onEditAsDraft: () => void;
  onPublish: () => void;
};

export function PhasedEditorHeader({ view, busy, blocked, onBack, onEditAsDraft, onPublish }: Props) {
  useLocale();
  return (
  <div className="flow-builder__topbar">
    {onBack ? (
      <button type="button" className="admin-panel__action-btn flow-builder__back" onClick={onBack}>
        {say("← All workflows", "← Alle Workflows")}
      </button>
    ) : null}
    <div className="flow-builder__title-block">
      <span className="admin-panel__eyebrow">
        {say("Workflow · Runs in phases", "Workflow · Läuft in Phasen")}
      </span>
      <div className="flow-builder__title-row">
        <h2 title={view.title || view.key}>{view.title || view.key}</h2>
        <span data-testid="designer-status" data-status={designerStatus(view)}>
          <StatusLabel label={phasedStatusLabel(view)} tone={view.status === "published" ? "neutral" : "attention"} />
        </span>
      </div>
    </div>
    <div className="flow-builder__header-actions">
      {/* The run texts this workflow's runs get, in the prompt editor with this workflow's scope. A new tab:
          unsaved edits here stay. */}
      <a className="admin-panel__action-btn" href={promptTextsHref(`workflow:${view.key}`)} target="_blank"
        rel="noopener" data-testid="designer-texts-link"
        title={say("The texts this workflow's runs send their agent", "Die Texte, die die Läufe dieses Workflows ihrem Agenten senden")}>
        {say("Texts of this workflow", "Texte dieses Workflows")}
      </a>
      {view.editable && (view.composite || view.version_status !== "draft") && view.definition ? (
        <button type="button" className="admin-panel__action-btn" data-testid="designer-edit-draft" disabled={busy}
          title={view.composite
            ? say("Make an editable draft of this workflow; it stops following its building blocks. Runs keep using this version until you publish",
              "Einen bearbeitbaren Entwurf dieses Workflows erstellen; er folgt seinen Bausteinen nicht mehr. Läufe verwenden weiter diese Version, bis Sie veröffentlichen")
            : say("Make a draft of this version to change it; runs keep using this one until you publish",
              "Einen Entwurf dieser Version erstellen, um sie zu ändern; Läufe verwenden weiter diese, bis Sie veröffentlichen")}
          onClick={onEditAsDraft}>{say("Edit as draft", "Als Entwurf bearbeiten")}</button>
      ) : null}
      {view.editable ? (
        <>
          {blocked ? (
            <span className="admin-panel__hint aw-publish-reason" data-testid="phased-publish-reason" title={blocked}>{blocked}</span>
          ) : null}
          <button
            type="button"
            className="admin-panel__action-btn admin-panel__action-btn--primary"
            disabled={Boolean(blocked) || busy}
            title={blocked || say("Make this version the one new runs use", "Diese Version für neue Läufe verwenden")}
            onClick={onPublish}
          >
            {say("Publish", "Veröffentlichen")}
          </button>
        </>
      ) : null}
    </div>
  </div>
  );
}
