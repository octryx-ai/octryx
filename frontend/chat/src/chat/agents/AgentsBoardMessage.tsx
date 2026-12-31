import { KIND_LABEL, authorLabel, decidedLabel, mayDecide } from "../../features/agents/agentBoardLabels";
import type { BoardMessage, BoardViewer } from "../../features/agents/agentBoardTypes";
import { BoardDecisionControls, BoardMessageBody, BoardMessageFooter, BoardMessageHeader } from "./AgentsBoardMessageParts";
import { useBoardMessageActions } from "./useBoardMessageActions";

// One board envelope. The body is data from an agent or a person: it is rendered as a plain text
// node (React escapes it), never as HTML or markdown. Decision controls appear only for an undecided request the
// viewer may answer; redaction only when the answer's `viewer.can_admin` is true (D-F1). The server authorizes both,
// and a refusal is shown in the card.
export function AgentsBoardMessage({ message, projectId, viewer, isPlatformAdmin = false, focused = false, onOpenThread, onChanged }: {
  message: BoardMessage;
  projectId: string;
  viewer: BoardViewer | null;
  isPlatformAdmin?: boolean;
  focused?: boolean;
  onOpenThread?: (id: string) => void;
  onChanged: () => void;
}) {
  const { note, setNote, busy, confirmRedact, setConfirmRedact, outcome, decide, redact } = useBoardMessageActions(message.id, onChanged);
  const canDecide = mayDecide(message, viewer, isPlatformAdmin) && !outcome?.ok;

  return (
    <article className={`admin-panel__card agents-board__message${focused ? " is-focused" : ""}`} data-testid="agents-board-message"
      data-message-id={message.id} aria-label={`${KIND_LABEL[message.kind]} from ${authorLabel(message)}`}>
      <BoardMessageHeader message={message} projectId={projectId} />
      <BoardMessageBody message={message} />
      {message.decided ? (
        <p className="agents-area__hint" data-testid="agents-board-decided">{decidedLabel(message.decided)}</p>
      ) : null}
      {!message.redacted && !message.decided && message.options.length > 0 && !canDecide ? (
        <p className="agents-area__hint" data-testid="agents-board-options">
          {message.kind === "decision" ? "Choice" : "Options"}: {message.options.join(" · ")}
        </p>
      ) : null}
      {canDecide ? (
        <BoardDecisionControls options={message.options} note={note} busy={busy} onNote={setNote} onDecide={decide} />
      ) : null}
      <BoardMessageFooter message={message} isAdmin={viewer?.canAdmin === true} busy={busy} confirmRedact={confirmRedact}
        onConfirmRedact={setConfirmRedact} onRedact={redact} onOpenThread={onOpenThread} />
      {outcome ? (
        <p className={outcome.ok ? "agents-area__hint" : "work-area__error"} role={outcome.ok ? "status" : "alert"}
          data-testid="agents-board-outcome">{outcome.text}</p>
      ) : null}
    </article>
  );
}
