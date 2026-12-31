import { text as t, useLocale } from "../../../i18n/index";
import type { PolicyVersion } from "../../../features/policyEngine/policyEngineVersions";
import { relativeTime } from "../../../features/policyEngine/policyCatalogModel";

// The draft bar: only while a draft or a version in review exists — the change count against
// the published version, the saved test cases' result, who saved it, and the next lifecycle step, which opens the
// lifecycle drawer (changes, checks, note, review, history).
export function PolicyDraftBar({ working, publishedVersion, changeCount, authorName, selfApproval = false, onLifecycle }: {
  working: PolicyVersion;
  publishedVersion: number | null;
  changeCount: number;
  authorName: string;
  /** The approval rule lets the author publish in one step (no second admin). */
  selfApproval?: boolean;
  onLifecycle: () => void;
}) {
  const locale = useLocale();
  const review = working.state === "in_review";
  const report = working.testReport;
  const tests = !report ? t(locale, "test cases not run", "Testfälle nicht ausgeführt")
    : report.total ? t(locale, `${report.passed}/${report.total} test cases pass`, `${report.passed}/${report.total} Testfälle bestanden`)
      : t(locale, "no saved test cases", "keine gespeicherten Testfälle");
  const against = publishedVersion !== null
    ? t(locale, `against published v${publishedVersion}`, `gegenüber der veröffentlichten v${publishedVersion}`)
    : t(locale, "· nothing published yet", "· noch nichts veröffentlicht");
  const saved = [authorName ? t(locale, `by ${authorName}`, `von ${authorName}`) : "", relativeTime(working.updatedAt)].filter(Boolean).join(", ");
  const reviewNote = selfApproval ? t(locale, " · ready to publish", " · bereit zum Veröffentlichen")
    : t(locale, " · waiting for another platform admin", " · wartet auf einen anderen Plattform-Admin");
  return (
    <div className="policies__draft-bar" data-testid="policy-draft-bar">
      <div className="policies__row">
        <span className={`work-badge ${review ? "work-badge--running" : "work-badge--attention"}`}>{review ? t(locale, "In review", "In Prüfung") : t(locale, "Draft", "Entwurf")} v{working.version}</span>
        <span>
          <strong>{changeCount} {changeCount === 1 ? t(locale, "change", "Änderung") : t(locale, "changes", "Änderungen")}</strong> {against} ·{" "}
          <span className={report && !report.ok ? "policies__fail" : ""}>{tests}</span>
          {review ? reviewNote : saved ? t(locale, ` · last saved ${saved}`, ` · zuletzt gespeichert ${saved}`) : ""}
        </span>
      </div>
      <div className="policies__row">
        <button type="button" className="admin-panel__action-btn" data-testid="draft-review" onClick={onLifecycle}>{t(locale, "Review changes", "Änderungen prüfen")}</button>
        <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" data-testid="draft-next" onClick={onLifecycle}>
          {review ? t(locale, "Review & publish", "Prüfen und veröffentlichen")
            : selfApproval ? t(locale, "Publish", "Veröffentlichen") : t(locale, "Submit for review", "Zur Prüfung einreichen")}
        </button>
      </div>
    </div>
  );
}
