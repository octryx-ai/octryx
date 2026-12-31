import { text as t, useLocale } from "../../../i18n/index";
import type { PolicyScope } from "./policyScopeModel";
import { sourceName, type PolicyItem } from "../../../features/policyEngine/policyCatalogModel";

const CHANGE_LABELS: [string, string, string][] = [["new", "New", "Neu"], ["changed", "Changed", "Geändert"], ["removed", "Removed", "Entfernt"]];

const countOf = (items: PolicyItem[], key: "source" | "change", value: string) => items.filter((item) => item[key] === value).length;

// Narrows the table by where a policy comes from and what the open draft does to it, and says how many are left.
export function PolicyScopeBar({ items, scope, onScope, shown, filtered, onClear }: {
  items: PolicyItem[];
  scope: PolicyScope;
  onScope: (next: PolicyScope) => void;
  shown: number;
  filtered: boolean;
  onClear: () => void;
}) {
  const locale = useLocale();
  const sources = Array.from(new Set(items.map((item) => item.source)));
  const changes = CHANGE_LABELS.filter(([value]) => countOf(items, "change", value) > 0);
  if (!items.length) return null;
  return (
    <div className="policies__row policy-scope">
      {sources.length > 1 || scope.source ? (
        <select className="admin-users__toolbar-select" aria-label={t(locale, "Source", "Quelle")} value={scope.source} data-testid="policy-filter-source"
          onChange={(event) => onScope({ ...scope, source: event.target.value })}>
          <option value="">{t(locale, "Any source", "Jede Quelle")}</option>
          {sources.map((source) => <option key={source} value={source}>{sourceName(source, locale)} ({countOf(items, "source", source)})</option>)}
        </select>
      ) : null}
      {changes.length || scope.change ? (
        <select className="admin-users__toolbar-select" aria-label={t(locale, "Change in the draft", "Änderung im Entwurf")} value={scope.change} data-testid="policy-filter-change"
          onChange={(event) => onScope({ ...scope, change: event.target.value })}>
          <option value="">{t(locale, "Changed or not", "Geändert oder nicht")}</option>
          {changes.map(([value, label, german]) => <option key={value} value={value}>{t(locale, label, german)} ({countOf(items, "change", value)})</option>)}
        </select>
      ) : null}
      <span className="policies__src" role="status" data-testid="policy-count">{shown}{t(locale, " of ", " von ")}{items.length}{t(locale, " policies", " Richtlinien")}</span>
      {filtered ? <button type="button" className="ds-link-button" data-testid="policy-clear-filters" onClick={onClear}>{t(locale, "Clear filters", "Filter zurücksetzen")}</button> : null}
    </div>
  );
}

// Why "New policy" is locked while a draft is in review, with the way to that review.
export function PolicyReviewLock({ onOpenReview }: { onOpenReview: () => void }) {
  const locale = useLocale();
  return (
    <p className="policy-lock" role="note" data-testid="policy-review-lock">
      {t(locale, "New policies are locked while the draft is in review.", "Neue Richtlinien sind gesperrt, solange der Entwurf geprüft wird.")}{" "}
      <button type="button" className="ds-link-button" data-testid="policy-open-review" onClick={onOpenReview}>{t(locale, "Open the review", "Prüfung öffnen")}</button>
    </p>
  );
}
