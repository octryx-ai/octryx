import "./connectorWriteCard.css";
import type { ApprovalSummary } from "../../chatDecisionTypes";
import { text, useLocale } from "../../i18n/index";
import { StatusLabel } from "../../layout/StatusLabel";
import type { ApprovalDecisionKind } from "./approvalCardActions";
import { approvalTime } from "./approvalTime";
import { RedactedText } from "../redaction/RedactedText";
import { connectorWriteStatus, type ConnectorWriteView } from "./connectorWriteView";

// Every field the connector write sets (masked by the server); the approval detail page shows the same list.
export function ConnectorWriteFields({ view }: { view: ConnectorWriteView }) {
  const locale = useLocale();
  return view.fields.length ? (
    <dl className="write-approval__fields" aria-label={text(locale, "Fields to write", "Zu schreibende Felder")}>
      {view.fields.map((field, index) => (
        <div key={`${field.key}-${index}`} className="write-approval__field">
          <dt>{field.label}</dt>
          <dd><RedactedText value={field.value} /></dd>
        </div>
      ))}
    </dl>
  ) : (
    <p className="write-approval__empty">{text(locale, "The call writes no fields.", "Der Aufruf schreibt keine Felder.")}</p>
  );
}

// The confirmation of one connector write from a chat: what is written and where as the title, every field
// the call writes, then Reject and Approve. There is no "Always": every call is confirmed anew.
export function ConnectorWriteCard({
  approval,
  view,
  subtitle = "",
  onDecision,
  actionsDisabled = false,
}: {
  approval: ApprovalSummary;
  view: ConnectorWriteView;
  // Why the person is asked, one quiet line under the title.
  subtitle?: string;
  onDecision: (approval: ApprovalSummary, decision: ApprovalDecisionKind) => void;
  actionsDisabled?: boolean;
}) {
  const locale = useLocale();
  const status = connectorWriteStatus(approval.status, locale);
  const pending = status.tone === "attention";
  const when = approvalTime(approval.resolvedAt || approval.createdAt, locale);
  const where = [view.connector, view.connection && view.connection !== view.connector ? `${text(locale, "connection", "Verbindung")} ${view.connection}` : ""]
    .filter(Boolean)
    .join(" · ");
  return (
    <article className="message-row message-row--approval">
      <section
        className={`write-approval write-approval--${pending ? "pending" : "done"}`}
        aria-label={text(locale, `Confirm: ${view.title}`, `Bestätigen: ${view.title}`)}
        data-testid="connector-write-approval"
        data-status={String(approval.status || "pending").toLowerCase()}
      >
        <header className="write-approval__head">
          <div className="write-approval__heading">
            <span className="write-approval__eyebrow">
              {pending ? text(locale, "Confirm before Octryx writes", "Bestätigen, bevor Octryx schreibt") : text(locale, "Write request", "Schreibanfrage")}
            </span>
            <h3 className="write-approval__title">{view.title}</h3>
            {subtitle ? <p className="write-approval__where" data-testid="connector-write-subtitle">{subtitle}</p> : null}
            {where ? <p className="write-approval__where">{text(locale, "Writes to", "Schreibt in")} {where}</p> : null}
          </div>
          <StatusLabel label={status.label} tone={status.tone} testId="connector-write-status" />
        </header>
        <ConnectorWriteFields view={view} />
        <footer className="write-approval__foot">
          <span className="write-approval__note">
            {pending ? text(locale, "Only this call. The next write asks again.", "Nur dieser Aufruf. Beim nächsten Schreibvorgang wird erneut gefragt.") : when ? `${status.label} ${when}` : status.label}
          </span>
          {pending ? (
            <ConnectorWriteActions disabled={actionsDisabled} onDecide={(decision) => onDecision(approval, decision)} />
          ) : null}
        </footer>
      </section>
    </article>
  );
}

function ConnectorWriteActions({ disabled, onDecide }: {
  disabled: boolean; onDecide: (decision: ApprovalDecisionKind) => void;
}) {
  const locale = useLocale();
  return (
    <div className="write-approval__actions">
      <button
        type="button"
        className="admin-panel__action-btn"
        disabled={disabled}
        onClick={() => onDecide("reject")}
      >
        {text(locale, "Reject", "Ablehnen")}
      </button>
      <button
        type="button"
        className="admin-panel__action-btn admin-panel__action-btn--primary"
        disabled={disabled}
        onClick={() => onDecide("approve")}
      >
        {text(locale, "Approve", "Genehmigen")}
      </button>
    </div>
  );
}
