import { text, useLocale } from "../../i18n/index";

export function WorkRefreshButton({ loading, onRefresh }: { loading: boolean; onRefresh: () => void }) {
  const locale = useLocale();
  const label = text(locale, "Refresh", "Aktualisieren");
  return (
    <button type="button" className="work-area__button work-area__button--icon" data-testid="work-refresh"
      aria-label={label} title={label} aria-busy={loading || undefined} onClick={onRefresh}>
      <svg viewBox="0 0 20 20" aria-hidden="true">
        <path d="M16 10a6 6 0 1 1-1.8-4.3" />
        <path d="M16 3v3.5h-3.5" />
      </svg>
    </button>
  );
}
