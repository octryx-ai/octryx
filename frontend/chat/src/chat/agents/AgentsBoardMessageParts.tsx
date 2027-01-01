// The sections of one board message card: who wrote it to whom, its text, the decision controls and the footer.
import { KIND_LABEL, KIND_TONE, addresseeLabel, authorLabel, offeredToLabel } from "../../features/agents/agentBoardLabels";
import { workItemHref } from "../../features/agents/agentBoardModel";
import type { BoardMessage } from "../../features/agents/agentBoardTypes";
import { formatRelativeTime } from "../../features/format/formatters";
import { AgentsCopyId } from "./AgentsCopyId";

export function BoardMessageHeader({ message, projectId }: { message: BoardMessage; projectId: string }) {
  const addressee = addresseeLabel(message);
  return (
    <header className="agents-board__meta">
      <span className={`work-badge work-badge--${KIND_TONE[message.kind]}`}>{KIND_LABEL[message.kind]}</span>
      <strong className={message.authorType === "human" ? "agents-board__human" : undefined} data-testid="agents-board-author">
        {authorLabel(message)}
      </strong>
      {addressee ? <span data-testid="agents-board-to">to {addressee}</span> : null}
      {offeredToLabel(message) ? <span data-testid="agents-board-offered">offered to {offeredToLabel(message)}</span> : null}
      {message.to?.agentHash && !message.to.user ? <AgentsCopyId value={message.to.agentHash} label="agent key" /> : null}
      {message.workItem ? (
        <a href={workItemHref(projectId, message.workItem.id)} data-testid="agents-board-work-item"
          title={message.workItem.title || undefined}>{message.workItem.key || message.workItem.title || "work item"}</a>
      ) : null}
      <span className="agents-board__time">{formatRelativeTime(message.createdAt) || "time not reported"}</span>
    </header>
  );
}

export function BoardMessageBody({ message }: { message: BoardMessage }) {
  // judge-board F1: redacting a request blanks its decision too (no option, no text, no redacted_at of its own).
  // A real decision always has an option or a text, so an empty one is that tombstone.
  const blankDecision = message.kind === "decision" && !message.redacted && !message.body && !message.options.length;
  if (message.redacted || blankDecision) {
    return (
      <p className="agents-board__body agents-board__redacted" data-testid="agents-board-body">
        {blankDecision ? "Removed with its redacted request." : "Redacted by a Workspace admin."}
      </p>
    );
  }
  return <p className="agents-board__body" data-testid="agents-board-body">{message.body}</p>;
}

export function BoardDecisionControls({ options, note, busy, onNote, onDecide }: {
  options: string[];
  note: string;
  busy: boolean;
  onNote: (note: string) => void;
  onDecide: (option: string | null) => void;
}) {
  return (
    <div className="agents-board__decision" data-testid="agents-board-decision">
      {options.map((option) => (
        <button key={option} type="button" className="admin-panel__action-btn" disabled={busy} onClick={() => onDecide(option)}>{option}</button>
      ))}
      <input type="text" className="admin-panel__input agents-board__note" maxLength={2000} value={note} disabled={busy}
        placeholder={options.length ? "Optional note with your choice" : "Your decision"}
        aria-label="Decision note" onChange={(event) => onNote(event.target.value)} />
      {!options.length ? (
        <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" disabled={busy || !note.trim()}
          onClick={() => onDecide(null)}>Send decision</button>
      ) : null}
    </div>
  );
}

export function BoardMessageFooter({ message, isAdmin, busy, confirmRedact, onConfirmRedact, onRedact, onOpenThread }: {
  message: BoardMessage;
  isAdmin: boolean;
  busy: boolean;
  confirmRedact: boolean;
  onConfirmRedact: (confirm: boolean) => void;
  onRedact: () => void;
  onOpenThread?: (id: string) => void;
}) {
  return (
    <footer className="agents-board__meta agents-board__footer">
      <span data-testid="agents-board-acks">
        {message.acks.length ? `Read by ${message.acks.map((ack) => ack.recipient).join(", ")}` : "Not acknowledged yet"}
      </span>
      {onOpenThread ? (
        <button type="button" className="admin-panel__action-btn" onClick={() => onOpenThread(message.replyTo || message.id)}>Thread</button>
      ) : null}
      {isAdmin && !message.redacted && !confirmRedact ? (
        <button type="button" className="admin-panel__action-btn admin-panel__action-btn--danger" onClick={() => onConfirmRedact(true)}>Redact</button>
      ) : null}
      {confirmRedact ? (
        <span className="agents-board__confirm" role="group" aria-label="Confirm redaction">
          Blank this message for everyone? It stays as a tombstone.
          <button type="button" className="admin-panel__action-btn" disabled={busy} onClick={() => onConfirmRedact(false)}>Cancel</button>
          <button type="button" className="admin-panel__action-btn admin-panel__action-btn--danger" disabled={busy}
            onClick={onRedact}>Redact now</button>
        </span>
      ) : null}
    </footer>
  );
}
