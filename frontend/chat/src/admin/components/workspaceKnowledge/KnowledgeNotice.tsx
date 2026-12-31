export type Notice = { text: string; error: boolean };

export function KnowledgeNotice({ notice }: { notice: Notice }) {
  return notice.error
    ? <div className="phase20-sources__callout phase20-sources__callout--problem" role="alert">{notice.text}</div>
    : <div className="phase20-sources__callout" role="status">{notice.text}</div>;
}

export function LoadProblem({ notice, busy, onRetry }: { notice: Notice; busy: boolean; onRetry: () => void }) {
  return (
    <div className="admin-panel__stack">
      <KnowledgeNotice notice={notice} />
      <div className="phase20-sources__actions">
        <button type="button" className="admin-panel__action-btn" disabled={busy} onClick={onRetry}>Retry</button>
      </div>
    </div>
  );
}
