import { GAP_TONE, rowHasGap } from "./coverageGapModel";
import { text as t, useLocale } from "../../../i18n/index";
import { SidePanel } from "../../../layout/SidePanel";
import type { Coverage, CoverageRow } from "./contentSecurityModel";
import { categoryText, outcomeText, placeSubText, placeText } from "./contentSecurityText";

// The coverage says what the content policies decide; while the engine does not enforce, that is not what happens.
export function CoverageModeWarning({ mode, onOpenPolicies }: { mode: string; onOpenPolicies: () => void }) {
  const locale = useLocale();
  if (mode === "enforce") return null;
  return (
    <p className="sk-warn" role="note" data-testid="content-mode-warning">
      {mode === "off"
        ? t(locale, "The policy engine is off: the outcomes below are not enforced.", "Die Richtlinien-Engine ist aus: Die Ergebnisse unten werden nicht durchgesetzt.")
        : t(locale, "The policy engine is in shadow: the outcomes below are recorded, not enforced.",
          "Die Richtlinien-Engine läuft im Schattenmodus: Die Ergebnisse unten werden aufgezeichnet, nicht durchgesetzt.")}{" "}
      {t(locale, "The always enforced platform policies still apply.", "Die immer durchgesetzten Plattformrichtlinien gelten weiterhin.")}{" "}
      <button type="button" className="sk-link" onClick={onOpenPolicies}>{t(locale, "Open Policies", "Richtlinien öffnen")}</button>
    </p>
  );
}

export function CoverageFilter({ rows, onlyGaps, onOnlyGaps, onReview }: {
  rows: CoverageRow[]; onlyGaps: boolean; onOnlyGaps: (next: boolean) => void; onReview: () => void;
}) {
  const locale = useLocale();
  const gaps = rows.filter(rowHasGap).length;
  if (rows.length < 2 || !gaps) return null;
  const shown = onlyGaps ? gaps : rows.length;
  return (
    <div className="sk-row">
      <select className="admin-users__toolbar-select" aria-label={t(locale, "Coverage rows", "Zeilen der Abdeckung")} value={onlyGaps ? "gaps" : ""} data-testid="content-gap-filter"
        onChange={(event) => onOnlyGaps(event.target.value === "gaps")}>
        <option value="">{t(locale, "Everywhere", "Überall")} ({rows.length})</option>
        <option value="gaps">{t(locale, "Not scanned", "Nicht geprüft")} ({gaps})</option>
      </select>
      <span className="sk-muted" role="status" data-testid="content-gap-count">{t(locale, `${shown} of ${rows.length} places`, `${shown} von ${rows.length} Stellen`)}</span>
      <button type="button" className="admin-panel__action-btn" data-testid="content-review-gaps" onClick={onReview}>{t(locale, "Review gaps", "Lücken prüfen")}</button>
    </div>
  );
}

// Every place and category without a scan, and the two places where a gap is closed.
export function CoverageGapsPanel({ coverage, onClose, onDetectors, onOpenPolicies }: {
  coverage: Coverage; onClose: () => void; onDetectors: () => void; onOpenPolicies: () => void;
}) {
  const locale = useLocale();
  const labelOf = (id: string) => categoryText(id, coverage.categories.find((item) => item.id === id)?.label || id, locale);
  const gaps = coverage.rows.flatMap((row) => row.cells.filter((cell) => cell.tone === GAP_TONE).map((cell) => ({ row, cell })));
  const heads = {
    where: t(locale, "Where", "Wo"), category: t(locale, "Category", "Kategorie"), detector: t(locale, "Detector", "Detektor"),
    policy: t(locale, "Policy", "Richtlinie"), effect: t(locale, "Effect", "Wirkung"),
  };
  const none = t(locale, "None reported", "Keine gemeldet");
  return (
    <SidePanel title={t(locale, "Not scanned", "Nicht geprüft")} testId="content-gaps" onClose={onClose}
      subtitle={t(locale, `${gaps.length} ${gaps.length === 1 ? "gap" : "gaps"} in the coverage`, `${gaps.length} ${gaps.length === 1 ? "Lücke" : "Lücken"} in der Abdeckung`)}
      footer={(
        <>
          <button type="button" className="admin-panel__action-btn" onClick={onOpenPolicies}>{t(locale, "Open Policies", "Richtlinien öffnen")}</button>
          <button type="button" className="admin-panel__action-btn" onClick={onDetectors}>{t(locale, "Open Detectors", "Detektoren öffnen")}</button>
        </>
      )}>
      <table className="admin-panel__table sk-cards">
        <thead><tr><th>{heads.where}</th><th>{heads.category}</th><th>{heads.detector}</th><th>{heads.policy}</th><th>{heads.effect}</th></tr></thead>
        <tbody>
          {gaps.map(({ row, cell }) => (
            <tr key={`${row.key}:${cell.category}`}>
              <td data-label={heads.where}>{placeText(row, locale)}{row.sub ? <div className="sk-sub">{placeSubText(row, locale)}</div> : null}</td>
              <td data-label={heads.category}>{labelOf(cell.category)}</td>
              <td data-label={heads.detector}>{none}</td>
              <td data-label={heads.policy}>{none}</td>
              <td data-label={heads.effect}>{outcomeText(cell, locale)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </SidePanel>
  );
}
