// The sections of the policy-set lifecycle drawer: the timeline, the changes with the Cedar diff, the checks with the
// change note, the review, the version history and the footer actions.
import { approvalModeHistoryText } from "../approvalRule/approvalRule";
import { createDraft, rollbackVersion } from "./policyEngineApi";
import { stateName } from "../../../features/policyEngine/policyEngineStatus";
import { policyText } from "../../../features/policyEngine/policyGerman";
import type { PolicyVersion } from "../../../features/policyEngine/policyEngineVersions";
import type { DiffLine, HistoryRow, Review } from "./policyLifecycleModel";
import type { PolicyItem } from "../../../features/policyEngine/policyCatalogModel";
import { formatDateTime } from "../../../features/format/dateTime";
import { text as t, useLocale } from "../../../i18n/index";

const CHANGE_BADGES: Record<string, { label: string; tone: string }> = {
  new: { label: "New", tone: "active" }, changed: { label: "Changed", tone: "running" }, removed: { label: "Removed", tone: "danger" },
};
const STATE_TONES: Record<string, string> = { draft: "attention", in_review: "running", published: "active", retired: "neutral" };

type Act = (action: () => Promise<unknown>, done: string) => Promise<void>;

// Draft → In review (or Approved under the single-admin rule) → Published, with the current step marked.
export function LifecycleTimeline({ state, changes, selfApproval, published }: {
  state: string | null;
  changes: PolicyItem[];
  selfApproval: boolean;
  published: PolicyVersion | null;
}) {
  const locale = useLocale();
  const step = (index: number, title: string, text: string) => {
    const current = index === (state === "draft" ? 0 : state === "in_review" ? 1 : 2);
    const done = index < (state === "draft" ? 0 : state === "in_review" ? 1 : 3);
    return <div className={`policies__timeline-step${current ? " policies__timeline-step--current" : done ? " policies__timeline-step--done" : ""}`}><b>{index + 1} · {title}</b>{text}</div>;
  };
  return (
    <div className="policies__timeline">
      {step(0, t(locale, "Draft", "Entwurf"), `${t(locale, "Editing", "In Bearbeitung")} · ${changes.length} ${changes.length === 1 ? t(locale, "change", "Änderung") : t(locale, "changes", "Änderungen")}`)}
      {selfApproval
        ? step(1, t(locale, "Approved", "Genehmigt"), t(locale, "You approve it yourself (approval rule: single admin)", "Sie genehmigen selbst (Genehmigungsregel: einzelner Admin)"))
        : step(1, t(locale, "In review", "In Prüfung"), t(locale, "Another platform admin approves (four-eyes)", "Ein anderer Plattform-Admin genehmigt (Vier-Augen-Prinzip)"))}
      {step(2, t(locale, "Published", "Veröffentlicht"), `${t(locale, "Test cases run again", "Testfälle laufen erneut")}${published ? t(locale, `; v${published.version} is retired`, `; v${published.version} wird stillgelegt`) : ""}`)}
    </div>
  );
}

export function LifecycleChanges({ changes, published, diff }: {
  changes: PolicyItem[];
  published: PolicyVersion | null;
  diff: DiffLine[] | null;
}) {
  const locale = useLocale();
  return (
      <section className="work-detail__section">
        <h3>{published ? t(locale, `Changes against published v${published.version}`, `Änderungen gegenüber der veröffentlichten v${published.version}`)
          : t(locale, "Changes against nothing published", "Änderungen (noch nichts veröffentlicht)")}</h3>
        {changes.length ? changes.map((item) => (
          <div key={item.id} className="policies__summary" data-testid="lifecycle-change">
            <span className={`work-badge work-badge--${CHANGE_BADGES[item.change!].tone}`}>{policyText(locale, CHANGE_BADGES[item.change!].label)}</span> {item.name}
          </div>
        )) : <p>{t(locale, "No policy changed yet.", "Noch keine Richtlinie geändert.")}</p>}
        <details className="policies__advanced">
          <summary>{t(locale, "Cedar diff", "Cedar-Vergleich")}</summary>
          {diff ? (
            <pre className="policies__code" data-testid="lifecycle-diff">
              {diff.filter((line) => line.kind !== "same").length ? diff.map((line, index) => (
                line.kind === "same" ? `  ${line.text}\n` : <span key={index} className={`policies__code-${line.kind}`}>{line.kind === "added" ? "+ " : "- "}{line.text}{"\n"}</span>
              )) : t(locale, "No difference.", "Kein Unterschied.")}
            </pre>
          ) : <p>{t(locale, "The texts are too large to compare here; use Advanced · Edit the whole set as Cedar.",
            "Die Texte sind für den Vergleich hier zu gross; verwenden Sie „Erweitert · Gesamten Satz als Cedar bearbeiten“.")}</p>}
        </details>
      </section>
  );
}

// The checks the store runs before publishing and, on a draft, the change note.
export function LifecycleChecks({ working, schemaVersion, state, note, setNote, selfApproval }: {
  working: PolicyVersion;
  schemaVersion: string;
  state: string | null;
  note: string;
  setNote: (note: string) => void;
  selfApproval: boolean;
}) {
  const locale = useLocale();
  const report = working.testReport ?? null;
  const tests = !report || !report.total ? t(locale, "no saved test cases", "keine gespeicherten Testfälle")
    : report.ok ? t(locale, `✓ ${report.passed}/${report.total} saved test cases pass`, `✓ ${report.passed}/${report.total} gespeicherte Testfälle bestanden`)
      : <span className="policies__fail">{t(locale, `✗ ${report.failed} of ${report.total} saved test cases fail (publishing is blocked)`,
        `✗ ${report.failed} von ${report.total} gespeicherten Testfällen fehlgeschlagen (Veröffentlichen ist gesperrt)`)}</span>;
  return (
      <section className="work-detail__section">
        <h3>{t(locale, "Checks", "Prüfungen")}</h3>
        <div className="policies__summary" data-testid="lifecycle-checks">
          {t(locale, "✓ Validates against schema ", "✓ Entspricht dem Schema ")}{schemaVersion} · {tests} · {t(locale, "✓ only ", "✓ nur ")}<b>forbid</b>{t(locale, " policies", "-Richtlinien")}
        </div>
        {state === "draft" ? (
          <>
            <label className="admin-panel__field"><span>{t(locale, "Change note", "Änderungsnotiz")}</span>
              <input value={note} maxLength={500} data-testid="lifecycle-note" onChange={(event) => setNote(event.target.value)} /></label>
            <div className="policies__note">{selfApproval
              ? t(locale, "Publishing freezes the text. The approval rule lets you approve and publish your own version in one step; it is recorded as self-approved.",
                "Mit dem Veröffentlichen wird der Text gesperrt. Die Genehmigungsregel erlaubt Ihnen, Ihre eigene Version in einem Schritt zu genehmigen und zu veröffentlichen; dies wird als selbst genehmigt protokolliert.")
              : t(locale, "After you submit, the text is frozen. A platform admin other than you (author and submitter) must approve before anyone can publish.",
                "Nach dem Einreichen ist der Text gesperrt. Vor dem Veröffentlichen muss ein anderer Plattform-Admin als Sie genehmigen.")}</div>
          </>
        ) : null}
      </section>
  );
}

export function LifecycleReview({ review }: { review: Review }) {
  const locale = useLocale();
  const self = review.singleAdmin ? [t(locale, "you (approval rule: single admin)", "Sie (Genehmigungsregel: einzelner Admin)")] : [];
  return (
      <section className="work-detail__section" data-testid="lifecycle-review">
        <h3>{t(locale, "Review", "Prüfung")}</h3>
        <p>{t(locale, "Submitted by ", "Eingereicht von ")}<b>{review.submitter?.name ?? review.requestedBy?.name ?? "—"}</b>{review.requestedAt ? `${t(locale, " on ", " am ")}${formatDateTime(review.requestedAt)}` : ""}
          {t(locale, " · status ", " · Status ")}<b>{policyText(locale, review.status)}</b>{review.decidedBy ? `${t(locale, " by ", " von ")}${review.decidedBy.name}` : ""}.</p>
        {review.comment ? <p>{t(locale, "Comment: ", "Kommentar: ")}{review.comment}</p> : null}
        <p>{t(locale, "May approve: ", "Genehmigen dürfen: ")}{[...self, ...review.candidates.map((item) => item.name)].join(", ") || t(locale, "no other platform admin exists yet", "noch kein anderer Plattform-Admin vorhanden")}.</p>
        <div className="policies__note" data-testid="lifecycle-four-eyes">
          {!review.singleAdmin && (review.viewer.isSubmitter || review.viewer.isAuthor) ? t(locale, "You wrote or submitted this version — another platform admin must approve it. ",
            "Sie haben diese Version verfasst oder eingereicht – ein anderer Plattform-Admin muss sie genehmigen. ") : ""}{review.rule}
        </div>
      </section>
  );
}

// Every version with its state, note, author and reviewer; roll back a retired one, retire the published one.
export function LifecycleHistory({ rows, busy, act }: { rows: HistoryRow[]; busy: boolean; act: Act }) {
  const locale = useLocale();
  const open = rows.some((row) => row.state === "draft" || row.state === "in_review");
  return (
    <section className="work-detail__section">
      <h3>{t(locale, "History", "Verlauf")}</h3>
      <table className="admin-panel__table" data-testid="lifecycle-history">
        <thead><tr><th scope="col">Version</th><th scope="col">{t(locale, "State", "Status")}</th><th scope="col">{t(locale, "Note", "Notiz")}</th><th scope="col">{t(locale, "Author · reviewer", "Autor · Prüfer")}</th><th scope="col"><span className="classification-policy__sr">{t(locale, "Actions", "Aktionen")}</span></th></tr></thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.version} data-testid="lifecycle-history-row">
              <td>v{row.version}</td>
              <td><span className={`work-badge work-badge--${STATE_TONES[row.state] ?? "neutral"}`}>{stateName(row.state, locale)}</span></td>
              <td className="admin-panel__cell--muted">{row.note || "—"}</td>
              <td className="admin-panel__cell--muted">{row.authorName || "—"}{row.reviewerName ? ` · ${row.reviewerName}` : ""}{approvalModeHistoryText(row.approvalMode, locale) ? ` (${approvalModeHistoryText(row.approvalMode, locale)})` : ""}</td>
              <td>
                {row.state === "retired" ? <button type="button" className="admin-panel__action-btn" data-testid={`lifecycle-rollback-${row.version}`} disabled={busy || open}
                  onClick={() => void act(() => rollbackVersion(row.version), t(locale, `Draft created from version ${row.version}; review and publish it.`,
                    `Entwurf aus Version ${row.version} erstellt; prüfen und veröffentlichen Sie ihn.`))}>{t(locale, "Roll back", "Zurücksetzen")}</button> : null}
                {row.state === "published" ? <button type="button" className="admin-panel__action-btn" data-testid={`lifecycle-retire-${row.version}`} disabled={busy || open}
                  title={t(locale, "Removing every custom policy widens access, so it goes through review: this creates an empty draft to submit and publish.",
                    "Ohne eigene Richtlinien ist mehr erlaubt, deshalb ist eine Prüfung nötig: Es entsteht ein leerer Entwurf zum Einreichen und Veröffentlichen.")}
                  onClick={() => void act(() => createDraft("", `Retire version ${row.version}`), t(locale, `Empty draft created: submit it for review; publishing it retires version ${row.version}.`,
                    `Leerer Entwurf erstellt: Reichen Sie ihn zur Prüfung ein; mit dem Veröffentlichen wird Version ${row.version} stillgelegt.`))}>{t(locale, "Retire (via review)", "Stilllegen (mit Prüfung)")}</button> : null}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="admin-panel__hint">{t(locale, "Roll back creates a new draft from that version; it goes through review like any draft.",
        "Zurücksetzen erstellt aus dieser Version einen neuen Entwurf; er wird wie jeder Entwurf geprüft.")}</p>
    </section>
  );
}
