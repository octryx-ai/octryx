// The session pool on the phone: the same entries, words and atomic take-over as the web panel's "Pool"
// (companionPoolModel), as cards. Taking one over opens it as the person's own chat.
import { useCallback, useEffect, useState } from "react";
import {
  POOL_EMPTY, POOL_PATH, needsText, orderPool, readPool, refusalWords, runNowText, takePath, type PoolEntry,
} from "../chat/companion/api";
import { LoadProblem } from "./LoadProblem";
import { api } from "./mobileSession";
import { DetailHeader } from "./PageHeader";
import { useRefreshEvent } from "./pullToRefresh";

function PoolCard({ entry, busy, onTake }: { entry: PoolEntry; busy: string | null; onTake: () => void }) {
  return (
    <li data-testid="m-pool-entry">
      <section className="m-panel m-ops-card" aria-label={entry.title}>
        <header className="m-ops-card-head">
          <span className="m-row-text">
            <b>{entry.title}</b>
            <span>{[needsText(entry), entry.state].filter(Boolean).join(" · ")}</span>
          </span>
        </header>
        {entry.summary && <p className="m-ops-line">{entry.summary}</p>}
        <p className="m-ops-why">{runNowText(entry)}</p>
        <button type="button" className="m-primary m-full" data-testid="m-pool-take"
          disabled={busy !== null || !entry.canRunNow} onClick={onTake}>
          {busy === entry.id ? "Taking over…" : "Take over"}
        </button>
      </section>
    </li>
  );
}

export function PoolPage({ onBack, onOpenChat }: {
  onBack: () => void;
  onOpenChat: (entry: PoolEntry) => void;
}) {
  const [entries, setEntries] = useState<PoolEntry[] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [problem, setProblem] = useState("");

  const [loadProblem, setLoadProblem] = useState("");

  const load = useCallback(() => api<unknown>(POOL_PATH)
    .then((payload) => { setEntries(orderPool(readPool(payload))); setLoadProblem(""); })
    .catch((error) => {
      if (error?.status === 403) setEntries(null); // no access any more: nothing of the pool stays
      setLoadProblem(typeof error?.detail === "string" && error.detail ? error.detail : "The pool could not be loaded.");
    }), []);
  useEffect(() => { void load(); }, [load]);
  useRefreshEvent(load);

  const take = (entry: PoolEntry) => {
    setBusy(entry.id);
    setProblem("");
    api<unknown>(takePath(entry.id), { method: "POST", body: JSON.stringify({}) })
      .then(() => onOpenChat(entry))
      .catch((error) => setProblem(refusalWords(error, "The session could not be taken over.")))
      .finally(() => { setBusy(null); void load(); });
  };

  return (
    <div className="m-screen">
      <DetailHeader title="Session pool" onBack={onBack} />
      <main className="m-body" data-testid="m-pool">
        {problem && <p className="m-banner m-banner-problem" role="alert">{problem}</p>}
        {loadProblem && <LoadProblem text={loadProblem} onRetry={load} />}
        {entries === null && !loadProblem && <p className="m-empty">Loading…</p>}
        {entries?.length === 0 && <div className="m-empty"><p>{POOL_EMPTY}</p></div>}
        {entries && entries.length > 0 && (
          <ul className="m-cards" aria-label="Sessions in the pool">
            {entries.map((entry) => (
              <PoolCard key={entry.id} entry={entry} busy={busy} onTake={() => take(entry)} />
            ))}
          </ul>
        )}
      </main>
    </div>
  );
}
