// The actions of one Engineering Pack version: publish a passed draft, assign a published version, reject a draft.
import { text as t, useLocale } from "../../i18n/index";
import type { EngineeringKnowledgePackVersion } from "../types/engineeringKnowledgeTypes";
import type { AdminKnowledgeTabProps } from "./knowledgeTypes";

type PackVersionActionsProps = {
  version: EngineeringKnowledgePackVersion;
  busy: boolean;
  onPublish: AdminKnowledgeTabProps["handlePublishEngineeringKnowledgeVersion"];
  onAssign: AdminKnowledgeTabProps["handleAssignEngineeringKnowledgeVersion"];
  onReject: AdminKnowledgeTabProps["handleRejectEngineeringKnowledgeVersion"];
};

const COMPACT_BUTTON_STYLE = {
  fontSize: "var(--ds-text-2xs)",
  padding: "0.18rem 0.5rem",
};

export function PackVersionActions({ version, busy, onPublish, onAssign, onReject }: PackVersionActionsProps) {
  const locale = useLocale();
  const undecided = version.status === "draft" || version.status === "pending_review";
  return (
    <div
      style={{
        display: "flex",
        gap: "0.3rem",
        marginLeft: "auto",
      }}
    >
      {undecided && version.quality_status === "passed" && (
        <button
          type="button"
          className="admin-panel__action-btn admin-panel__action-btn--primary"
          style={COMPACT_BUTTON_STYLE}
          disabled={busy}
          onClick={() => void onPublish(version.id)}
        >
          {t(locale, "Publish", "Veröffentlichen")}
        </button>
      )}
      {version.status === "published" && (
        <button
          type="button"
          className="admin-panel__action-btn"
          style={COMPACT_BUTTON_STYLE}
          disabled={busy}
          onClick={() => void onAssign(version.id)}
        >
          {t(locale, "Assign Global", "Global zuweisen")}
        </button>
      )}
      {undecided && (
        <button
          type="button"
          className="admin-panel__danger-btn"
          style={COMPACT_BUTTON_STYLE}
          disabled={busy}
          onClick={() => void onReject(version.id)}
        >
          {t(locale, "Reject", "Ablehnen")}
        </button>
      )}
    </div>
  );
}
