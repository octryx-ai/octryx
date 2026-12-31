import { useOpsText } from "./opsText";
// The page switch under an Observability list: "Page n of m" with Previous and Next.
export function Pager({ page, pages, onPage }: { page: number; pages: number; onPage: (page: number) => void }) {
  const t = useOpsText();
  return (
    <div className="ob-row">
      <span className="ob-muted">{t("Page", "Seite")} {page} {t("of", "von")} {pages}</span>
      <button type="button" className="admin-panel__action-btn" disabled={page <= 1} onClick={() => onPage(page - 1)}>{t("Previous", "Zurück")}</button>
      <button type="button" className="admin-panel__action-btn" disabled={page >= pages} onClick={() => onPage(page + 1)}>{t("Next", "Weiter")}</button>
    </div>
  );
}
