import { useCallback, useEffect, useRef, useState } from "react";
import { readJson } from "../../features/format/adminPanelHelpers";
import { formatExactTime, formatRelative } from "../../features/format/dateTime";
import type { ListSpec } from "../../foundry/contracts";
import { StandardList } from "../../foundry/StandardList";
import {
  isPoolPayload, needsText, orderPool, POOL_EMPTY, POOL_PATH, POOL_TAKEN, readPool, runNowText, takePath, type PoolEntry,
} from "./companionPoolModel";

// The panel's "Pool": the sessions of the person's Workspaces that wait for someone to take them over. Taking one is
// one atomic claim on the server; whoever is second reads its refusal here.

const LOAD_FAILED = "The pool could not be loaded.";
type Failure = { status?: number; message?: string };

function usePool(pollMs: number) {
  const [entries, setEntries] = useState<PoolEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [failure, setFailure] = useState<Failure | null>(null);
  const generation = useRef(0);

  const load = useCallback(() => {
    const run = ++generation.current;
    return readJson<unknown>(POOL_PATH).then((payload) => {
      if (run !== generation.current) return;
      if (!isPoolPayload(payload)) throw new Error(LOAD_FAILED);
      setEntries(orderPool(readPool(payload)));
      setFailure(null);
    }).catch((error: Failure) => {
      if (run === generation.current) setFailure(error ?? {});
    }).finally(() => {
      if (run === generation.current) setLoading(false);
    });
  }, []);

  useEffect(() => {
    const loads = generation;
    void load();
    const timer = setInterval(() => void load(), pollMs);
    return () => {
      loads.current++;
      clearInterval(timer);
    };
  }, [load, pollMs]);
  // Only the first load and a retry announce themselves; the poll stays silent.
  const retry = () => { setLoading(true); void load(); };
  return { entries, loading, failure, load, retry };
}

function useTakeover(load: () => Promise<void>, onOpenSession?: (sessionId: string) => void) {
  const [busy, setBusy] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  // A takeover that finishes after the pool was closed must not move the person to another chat.
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);

  const take = (entry: PoolEntry) => {
    setBusy(entry.id);
    setNotice(null);
    setProblem(null);
    readJson<unknown>(takePath(entry.id), { method: "POST", body: JSON.stringify({}) })
      .then(() => {
        if (!mounted.current) return;
        setNotice(POOL_TAKEN);
        onOpenSession?.(entry.sessionId);
      })
      .catch((error: Failure) => setProblem(error?.message || "The session could not be taken over."))
      .finally(() => { if (mounted.current) void load().finally(() => setBusy(null)); });
  };

  return { busy, notice, problem, take };
}

function PoolSession({ entry, now }: { entry: PoolEntry; now: () => number }) {
  return (
    <div className="octryx-pool__cell" data-testid="octryx-pool-entry">
      <strong>{entry.title}</strong>
      {entry.summary ? <p className="octryx-panel__text">{entry.summary}</p> : null}
      {entry.createdAt ? (
        <time className="octryx-panel__meta" dateTime={entry.createdAt} title={formatExactTime(entry.createdAt)}>
          {formatRelative(entry.createdAt, "", now())}
        </time>
      ) : null}
    </div>
  );
}

function TakeOverButton({ entry, busy, onTake }: { entry: PoolEntry; busy: string | null; onTake: (entry: PoolEntry) => void }) {
  const label = busy === entry.id ? "Taking over…" : "Take over";
  return (
    <div className="octryx-panel__buttons">
      <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" aria-label={`${label}: ${entry.title}`}
        disabled={busy !== null || !entry.canRunNow} data-testid="octryx-pool-take" onClick={() => onTake(entry)}>
        {label}
      </button>
    </div>
  );
}

function poolSpec(busy: string | null, take: (entry: PoolEntry) => void, now: () => number): ListSpec<PoolEntry> {
  return {
    title: "Session pool",
    empty: POOL_EMPTY,
    keyOf: (entry) => entry.id,
    columns: [
      { id: "session", label: "Session", cell: (entry) => <PoolSession entry={entry} now={now} /> },
      { id: "needs", label: "Needs", cell: (entry) => (
        <div className="octryx-pool__cell octryx-panel__meta">
          <span>{[needsText(entry), entry.state].filter(Boolean).join(" · ")}</span>
          <span>{runNowText(entry)}</span>
        </div>
      ) },
      { id: "action", label: "Action", cell: (entry) => <TakeOverButton entry={entry} busy={busy} onTake={take} /> },
    ],
  };
}

export function CompanionPool({ onOpenSession, pollMs = 30_000, now = Date.now }: {
  onOpenSession?: (sessionId: string) => void; pollMs?: number; now?: () => number;
}) {
  const { entries, loading, failure, load, retry } = usePool(pollMs);
  const { busy, notice, problem, take } = useTakeover(load, onOpenSession);
  const spec = poolSpec(busy, take, now);

  return (
    <section className="octryx-panel__section" aria-label="Session pool" data-testid="octryx-pool">
      {notice ? <p className="octryx-panel__hint" role="status" data-testid="octryx-pool-notice">{notice}</p> : null}
      {problem ? <p className="octryx-panel__refusal" role="alert" data-testid="octryx-pool-problem">{problem}</p> : null}
      {failure?.status === 404 ? (
        <p className="octryx-panel__hint" role="status" data-testid="octryx-pool-unavailable">The session pool is not available here.</p>
      ) : (
        <StandardList spec={spec} rows={entries} loading={loading}
          error={failure ? failure.message || LOAD_FAILED : undefined} onRetry={retry} />
      )}
    </section>
  );
}
