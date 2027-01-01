import { text as t, useLocale, type Locale } from "../../../i18n/index";
import type { VersionRow, VersionsView } from "./classificationVersionsModel";
import { stateBadge } from "./classificationVersionsModel";

const by = (row: VersionRow, locale: Locale) =>
  [row.author, row.approvedBy ? t(locale, `approved by ${row.approvedBy}`, `genehmigt von ${row.approvedBy}`) : null].filter(Boolean).join(" · ") || "–";

// What the open draft adds to and removes from the generated policies.
function PolicyDiff({ draft }: { draft: VersionsView["draft"] }) {
  const locale = useLocale();
  if (!draft || (!draft.added.length && !draft.removed.length)) return null;
  return (
    <p className="sk-hint" data-testid="classification-policy-diff">
      {t(locale, "Generated policies: ", "Erzeugte Richtlinien: ")}<b>{draft.added.length}</b>{t(locale, " added, ", " hinzugefügt, ")}
      <b>{draft.removed.length}</b>{t(locale, " removed · ", " entfernt · ")}
      <b>{draft.affectedWorkspaces}</b> {draft.affectedWorkspaces === 1
        ? t(locale, "Workspace at a changed level.", "Arbeitsbereich auf einer geänderten Stufe.")
        : t(locale, "Workspaces at a changed level.", "Arbeitsbereiche auf einer geänderten Stufe.")}
    </p>
  );
}

// Drafts, reviews and published versions; an older version can be restored as a draft.
export function ClassificationChangesTab({ view, busy, onRollback }: {
  view: VersionsView;
  busy: boolean;
  onRollback: (version: number) => void;
}) {
  const locale = useLocale();
  const rows = [...(view.draft ? [view.draft] : []), ...view.versions];
  const heads = {
    version: "Version", state: t(locale, "State", "Status"), changes: t(locale, "Changes", "Änderungen"), by: t(locale, "By", "Von"),
  };
  return (
    <div className="sk-page">
      <PolicyDiff draft={view.draft} />
      <table className="admin-panel__table sk-cards" data-testid="classification-changes">
        <thead><tr><th>{heads.version}</th><th>{heads.state}</th><th>{heads.changes}</th><th>{heads.by}</th><th /></tr></thead>
        <tbody>
          {rows.length === 0 ? (
            <tr><td colSpan={5} className="admin-panel__cell--muted">{t(locale, "No versions yet: the policy is the platform default.",
              "Noch keine Versionen: Es gilt der Plattformstandard.")}</td></tr>
          ) : rows.map((row) => {
            const state = stateBadge(row.state, locale);
            return (
              <tr key={row.version}>
                <td data-label={heads.version}>{row.version}</td>
                <td data-label={heads.state}><span className={`work-badge ${state.badge}`}>{state.label}</span></td>
                <td data-label={heads.changes}>
                  {row.changes.length ? row.changes.map((line) => <div key={`${line.level}-${line.rule}`}>{line.text}</div>)
                    : <span className="admin-panel__cell--muted">{row.note ?? "–"}</span>}
                  {row.review?.status === "rejected" && row.review.comment
                    ? <div className="sk-sub">{t(locale, "Rejected: ", "Abgelehnt: ")}{row.review.comment}</div> : null}
                </td>
                <td data-label={heads.by}>{by(row, locale)}</td>
                <td>
                  {row.state === "retired" ? (
                    <button type="button" className="admin-panel__action-btn" disabled={busy || Boolean(view.draft)}
                      onClick={() => onRollback(row.version)}>{t(locale, "Restore as draft", "Als Entwurf wiederherstellen")}</button>
                  ) : null}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className="sk-hint">
        {view.selfApproval
          ? t(locale, "Approval rule: single admin — the author may publish their own change.",
            "Freigaberegel: einzelner Admin – wer die Änderung verfasst, darf sie auch veröffentlichen.")
          : t(locale, "Publishing needs a second admin (Approval rule: Four-eyes).",
            "Zum Veröffentlichen braucht es einen zweiten Admin (Freigaberegel: Vier-Augen-Prinzip).")}{" "}
        {t(locale, "Saved policy test cases run on submit and on publish.", "Gespeicherte Richtlinien-Testfälle laufen beim Einreichen und beim Veröffentlichen.")}
      </p>
    </div>
  );
}
