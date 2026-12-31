import { useState } from "react";
import { text as t, useLocale } from "../../../i18n/index";
import { approvalDetailHref } from "../../../features/approval/approvalDetailModel";
import { useApprovalRule } from "../approvalRule/approvalRule";
import type { PromptDetailModel } from "./usePromptCatalog";
import type { PromptVersion } from "./promptCatalogTypes";

type Props = { model: PromptDetailModel; version: PromptVersion; currentUserId?: string };

// The governed lifecycle of one version (the same for every key): a draft is submitted for four-eyes
// review and published with the approved approval; retire asks first. When the approval rule allows
// self-approval, a version publishes in one step instead. Only actions the server would accept for the
// version's state are offered.
export function PromptVersionActions({ model, version, currentUserId = "" }: Props) {
  const locale = useLocale();
  // Typed by hand only when the server has not linked one yet; after a submit the version carries its approval.
  const [typedApprovalId, setApprovalId] = useState("");
  const approvalId = typedApprovalId || version.approval_id || "";
  const [confirmRetire, setConfirmRetire] = useState(false);
  const selfApprove = useApprovalRule().selfApprovalAllowed;
  const busy = model.busy !== null;
  const { state } = version;
  const selfPublish = selfApprove && (state === "draft" || state === "in_review");

  return (
    <div className="pc-actions">
      <VersionButtons model={model} version={version} busy={busy} selfApprove={selfApprove} selfPublish={selfPublish}
        onRetire={() => setConfirmRetire(true)} />
      {selfPublish ? (
        <span className="ws-muted">{t(locale, "The approval rule lets you approve and publish your own change in one step.", "Nach der Freigaberegel dürfen Sie Ihre eigene Änderung in einem Schritt freigeben und veröffentlichen.")}</span>
      ) : null}
      {state === "in_review" && !selfApprove ? (
        <InReviewApproval model={model} version={version} currentUserId={currentUserId} busy={busy} approvalId={approvalId}
          onApprovalId={setApprovalId} />
      ) : null}
      {confirmRetire ? (
        <RetireConfirm model={model} version={version} busy={busy} onClose={() => setConfirmRetire(false)} />
      ) : null}
    </div>
  );
}

type PartProps = { model: PromptDetailModel; version: PromptVersion; busy: boolean };

// Diff, the one-step or four-eyes publish path the rule allows, and Retire (which asks first).
function VersionButtons({ model, version, busy, selfApprove, selfPublish, onRetire }: PartProps & {
  selfApprove: boolean;
  selfPublish: boolean;
  onRetire: () => void;
}) {
  const { state } = version;
  const locale = useLocale();
  return (
    <div className="pc-row">
      <button type="button" className="admin-panel__action-btn" disabled={busy} onClick={() => void model.showDiff(version.id)}>
        {model.busy === "diff" ? t(locale, "Loading diff…", "Vergleich wird geladen…") : t(locale, "Diff", "Vergleich")}
      </button>
      {selfPublish ? (
        <button
          type="button"
          className="admin-panel__action-btn admin-panel__action-btn--primary"
          disabled={busy}
          onClick={() => void model.publishSelfApproved(version.id, state)}
        >
          {model.busy === "publish" ? t(locale, "Publishing…", "Wird veröffentlicht…") : t(locale, "Publish", "Veröffentlichen")}
        </button>
      ) : null}
      {state === "draft" && !selfApprove ? (
        <button
          type="button"
          className="admin-panel__action-btn admin-panel__action-btn--primary"
          disabled={busy}
          onClick={() => void model.submit(version.id)}
        >
          {model.busy === "submit" ? t(locale, "Submitting…", "Wird eingereicht…") : t(locale, "Submit for four-eyes review", "Zur Vier-Augen-Prüfung einreichen")}
        </button>
      ) : null}
      {state !== "retired" ? (
        <button type="button" className="admin-panel__danger-btn" disabled={busy} onClick={onRetire}>
          {t(locale, `Retire v${version.version}`, `v${version.version} zurückziehen`)}
        </button>
      ) : null}
    </div>
  );
}

// A version in four-eyes review: the second person decides here; anyone may publish with the approved approval.
function InReviewApproval({ model, version, currentUserId, busy, approvalId, onApprovalId }: PartProps & {
  currentUserId: string;
  approvalId: string;
  onApprovalId: (value: string) => void;
}) {
  const locale = useLocale();
  const approvalLabel = t(locale, "Approval id", "Freigabe-ID");
  return (
    <div className="pc-approval">
      <span className="ws-muted">
        {version.created_by === currentUserId
          ? t(locale, "In review: another person who may change this scope approves it. Then publish it.",
            "In Prüfung: Eine andere Person mit Änderungsrecht für diesen Geltungsbereich gibt sie frei. Danach veröffentlichen Sie sie.")
          : t(locale, "In review: approve or reject this change. After approval, publish it.",
            "In Prüfung: Geben Sie diese Änderung frei oder lehnen Sie sie ab. Nach der Freigabe veröffentlichen Sie sie.")}
      </span>
      {version.approval_id && version.created_by !== currentUserId ? (
        // The second person decides right here, like a skill review; the server checks who may approve.
        <div className="pc-row" data-testid="pc-review-decide">
          <button type="button" className="admin-panel__action-btn" disabled={busy}
            onClick={() => void model.approve(version.approval_id!)}>
            {model.busy === "decide" ? t(locale, "Saving…", "Wird gespeichert…") : t(locale, "Approve", "Freigeben")}
          </button>
          <button type="button" className="admin-panel__action-btn" disabled={busy}
            onClick={() => void model.reject(version.approval_id!)}>
            {t(locale, "Reject", "Ablehnen")}
          </button>
        </div>
      ) : null}
      {version.approval_id ? (
        <a className="pc-review-link" href={approvalDetailHref(version.approval_id)} data-testid="pc-open-review">
          {t(locale, "Review details", "Details zur Prüfung")}
        </a>
      ) : null}
      <div className="pc-row">
        <input
          className="admin-panel__form-input"
          aria-label={approvalLabel}
          placeholder={approvalLabel}
          value={approvalId}
          onChange={(event) => onApprovalId(event.target.value)}
        />
        <button
          type="button"
          className="admin-panel__action-btn admin-panel__action-btn--primary"
          disabled={busy || !approvalId.trim()}
          onClick={() => void model.publish(version.id, approvalId.trim())}
        >
          {model.busy === "publish" ? t(locale, "Publishing…", "Wird veröffentlicht…") : t(locale, "Publish with approval", "Mit Freigabe veröffentlichen")}
        </button>
      </div>
    </div>
  );
}

function RetireConfirm({ model, version, busy, onClose }: PartProps & { onClose: () => void }) {
  const locale = useLocale();
  return (
    <div className="ws-alert ws-alert--error" role="alertdialog" aria-label={t(locale, "Confirm retirement", "Zurückziehen bestätigen")}>
      <span>
        {version.state === "published"
          ? t(locale, `Retire the published v${version.version}? The next turn falls back to the next broader text (workflow, global or shipped).`,
            `Die veröffentlichte v${version.version} zurückziehen? Der nächste Turn verwendet dann den nächstallgemeineren Text (Workflow, global oder mitgeliefert).`)
          : t(locale, `Retire v${version.version}? It can no longer be published.`,
            `v${version.version} zurückziehen? Sie kann dann nicht mehr veröffentlicht werden.`)}
      </span>
      <div className="pc-row pc-row--end">
        <button type="button" className="admin-panel__action-btn" onClick={onClose}>
          {t(locale, "Cancel", "Abbrechen")}
        </button>
        <button
          type="button"
          className="admin-panel__danger-btn"
          disabled={busy}
          onClick={async () => {
            if (await model.retire(version.id)) onClose();
          }}
        >
          {t(locale, `Retire v${version.version}`, `v${version.version} zurückziehen`)}
        </button>
      </div>
    </div>
  );
}
