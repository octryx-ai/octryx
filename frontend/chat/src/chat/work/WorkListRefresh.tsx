// The icon button that reads one Work list again. It stays focusable while it loads, so the focus never jumps away.
export function WorkListRefresh({ label, busy, onRefresh }: { label: string; busy: boolean; onRefresh: () => void }) {
  return (
    <button type="button" className="work-area__button work-list-refresh" aria-label={label} title={label}
      aria-busy={busy || undefined} aria-disabled={busy || undefined} onClick={() => { if (!busy) onRefresh(); }}>
      <svg viewBox="0 0 20 20" aria-hidden="true" focusable="false">
        <path d="M16 10a6 6 0 1 1-1.8-4.3" />
        <path d="M16 3v3.5h-3.5" />
      </svg>
    </button>
  );
}
