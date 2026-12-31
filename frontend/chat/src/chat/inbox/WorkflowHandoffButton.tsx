import { useWorkflowHandoff } from "./useWorkflowHandoff";
import type { HandoffAction, HandoffOffer, HandoffResult } from "./workflowHandoffApi";

export function WorkflowHandoffButton({ handoffId }: { handoffId: string }) {
  return <HandoffPanel key={handoffId} handoffId={handoffId} />;
}

function HandoffPanel({ handoffId }: { handoffId: string }) {
  const { open, setOpen, busy, offer, server, setServer, reason, setReason, problem, result, show, choose } = useWorkflowHandoff(handoffId);
  return <span>
    <button type="button" className="admin-panel__action-btn" disabled={busy} onClick={() => void show()}>
      {busy ? "Loading…" : "Open handoff"}
    </button>
    {open ? <section aria-label="Workflow handoff" aria-live="polite">
      <button type="button" className="admin-panel__action-btn" disabled={busy} onClick={() => setOpen(false)}>Close handoff</button>
      {offer ? <>
        <OfferContent offer={offer} />
        {offer.state === "offered" ? (
          <OfferAnswer busy={busy} server={server} onServer={setServer} reason={reason} onReason={setReason}
            onChoose={(action) => void choose(action)} />
        ) : <p>This offer is no longer awaiting acceptance.</p>}
      </> : null}
      {result ? <AnswerResult result={result} /> : null}
      {problem ? <p role="status">{problem}</p> : null}
    </section> : null}
  </span>;
}

function OfferContent({ offer }: { offer: HandoffOffer }) {
  return <>
    <h3>Accept this approved handoff?</h3>
    <p>{offer.acceptance}</p>
    <p>Offer hash: <code>{offer.payload_hash}</code> · round {offer.round}</p>
    <h4>Approved artefacts</h4><pre>{JSON.stringify(offer.artefacts, null, 2)}</pre>
    <h4>Scope</h4><pre>{JSON.stringify(offer.scope, null, 2)}</pre>
  </>;
}

function OfferAnswer({ busy, server, onServer, reason, onReason, onChoose }: {
  busy: boolean;
  server: boolean;
  onServer: (server: boolean) => void;
  reason: string;
  onReason: (reason: string) => void;
  onChoose: (action: HandoffAction) => void;
}) {
  return <>
    <label className="admin-panel__field">Execution target
      <select value={server ? "server" : ""} disabled={busy} onChange={event => onServer(event.target.value === "server")}>
        <option value="">Select execution target</option><option value="server">Server</option>
      </select>
    </label>
    <p>Device and Terminal selection are not yet available in this panel.</p>
    <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" disabled={busy || !server} onClick={() => onChoose("accept")}>Accept and initialize on Server</button>
    <label className="admin-panel__field">Why do you decline?
      <input type="text" maxLength={2000} value={reason} disabled={busy} onChange={event => onReason(event.target.value)} />
    </label>
    <button type="button" className="admin-panel__action-btn" disabled={busy || !reason.trim()} onClick={() => onChoose("decline")}>Decline this round</button>
  </>;
}

function AnswerResult({ result }: { result: HandoffResult }) {
  return <p role="status">
    {result === "declined" ? "You declined this round." : <>
      {result.state === "started" ? "Accepted. The child workflow was initialized." : "Accepted. Child initialization is held."}
      {" "}<a href={`/chat?session_id=${encodeURIComponent(result.receiver_session_id)}`}>Open your child workflow</a>
    </>}
  </p>;
}
