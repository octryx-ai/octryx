// "Put into the session pool" on a phone's Server chat: the same call, words and refusal as the web header's entry
// (useSessionPool), behind one confirming tap.
import { useState } from "react";
import { POOL_ACTION, POOLED, useSessionPool } from "../chat/header/useSessionPool";
import { api } from "./mobileSession";

export function HandIntoPool({ sessionId }: { sessionId: string }) {
  const pool = useSessionPool(sessionId, api);
  const [asking, setAsking] = useState(false);
  if (!pool) return null;
  // Asked again after a refusal too; never while sending or once it is in the pool.
  if (!asking || pool.disabled || pool.label === POOLED)
    return (
      <div className="m-buttons">
        <button type="button" className="m-secondary m-wide" data-testid="m-hand-into-pool"
          disabled={pool.disabled || pool.label === POOLED} onClick={() => setAsking(true)}>
          {pool.label}
        </button>
      </div>
    );
  return (
    <div className="m-buttons" role="group" aria-label={POOL_ACTION}>
      <p className="m-state">Whoever in this Workspace can run it may take it over; it is no longer yours then.</p>
      <button type="button" className="m-primary" data-testid="m-hand-into-pool-confirm"
        onClick={() => { setAsking(false); pool.onSelect(); }}>
        Put it in
      </button>
      <button type="button" className="m-secondary" onClick={() => setAsking(false)}>Cancel</button>
    </div>
  );
}
