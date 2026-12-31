import { useOpsText } from "./opsText";
import "./opsRefresh.css";

export function OpsRefresh({ busy, onRefresh }: { busy?: boolean; onRefresh: () => void }) {
  const t = useOpsText();
  const label = t("Refresh", "Aktualisieren");
  return (
    <button type="button" className="ds-btn ops-refresh" title={label} disabled={busy} onClick={onRefresh}>
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor"
        strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M20 10a8 8 0 1 0-1.2 6M20 4v6h-6" />
      </svg>
      <span className="ds-visually-hidden">{label}</span>
    </button>
  );
}
