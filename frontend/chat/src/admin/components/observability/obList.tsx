import { useOpsText } from "./opsText";
// Parts every Operations list shares: a problem with its retry, an openable row, the filtered total, the reset.

export function LoadProblem({ text, action, busy = false, onRetry }: {
  text: string; action?: string; busy?: boolean; onRetry: () => void;
}) {
  const t = useOpsText();
  return (
    <div className="ob-warn ob-problem" role="alert">
      <span>{text}</span>
      <button type="button" className="ob-link" aria-disabled={busy} onClick={() => { if (!busy) onRetry(); }}>{action ?? t("Try again", "Erneut versuchen")}</button>
    </div>
  );
}

/** The total of the filters shown now; while they load it says so instead of repeating the previous total. */
export function ListTotal({ list, text }: { list: { current: boolean; loading: boolean }; text: string }) {
  const t = useOpsText();
  return <span className="ob-muted" role="status">{list.current ? text : list.loading ? t("Loading…", "Wird geladen…") : ""}</span>;
}

export function ResetFilters({ shown, onReset }: { shown: boolean; onReset: () => void }) {
  const t = useOpsText();
  return shown ? <button type="button" className="ob-link" onClick={onReset}>{t("Reset filters", "Filter zurücksetzen")}</button> : null;
}
