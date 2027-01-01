import { text, useLocale } from "../../../i18n/index";
import { lessonsText } from "./lessonsGerman";
import { editConvention, scopeText, workspaceOnly, type CheckProposal, type ConventionScope } from "./proposedChecksModel";

export type ConventionDraft = { summary: string; scope: ConventionScope };

export function ConventionSection({ row }: { row: CheckProposal }) {
  const locale = useLocale();
  const problem = row.draft.check_problem;
  return (
    <section aria-label={lessonsText(locale, "Convention")}>
      <h3 className="proposed-check__heading">{lessonsText(locale, "The convention agents and reviewers get")}</h3>
      <p data-testid="proposed-check-convention">{row.draft.summary}</p>
      <p className="admin-panel__hint">{text(locale,
        `Applies to: ${scopeText(row)}. Once approved it joins the team rules: every changing phase gets it in its contract and the reviewers check it.`,
        `Gilt für: ${scopeText(row, locale)}. Nach der Freigabe gehört sie zu den Teamregeln: Jede ändernde Phase erhält sie in ihrem Auftrag, und die Prüfenden achten darauf.`)}</p>
      {problem ? <p className="admin-panel__hint" role="note" data-testid="proposed-check-check-problem">
        {text(locale, `No check could be drafted: ${problem}. It stays a convention.`,
          `Es konnte keine Prüfung entworfen werden: ${problem}. Es bleibt eine Konvention.`)}</p> : null}
    </section>
  );
}

export function ConventionEditForm({ formId, draft, setDraft, act, workspaceId, row }: {
  formId: string; draft: ConventionDraft; setDraft: (draft: ConventionDraft) => void;
  act: (run: () => Promise<CheckProposal>) => Promise<void>; workspaceId: string; row: CheckProposal;
}) {
  const locale = useLocale();
  return (
    <form id={`${formId}-edit`} className="admin-panel__form" onSubmit={(event) => {
      event.preventDefault();
      void act(() => editConvention(workspaceId, row.id, draft.summary, draft.scope));
    }}>
      <label className="admin-panel__field">
        {lessonsText(locale, "The convention (one rule, e.g. \"In shop/**/*.py: prices are integer cents\")")}
        <textarea className="admin-panel__input" value={draft.summary} maxLength={500} rows={3} data-testid="proposed-check-convention-input"
          onChange={(event) => setDraft({ ...draft, summary: event.target.value })} /></label>
      <label className="admin-panel__field">{lessonsText(locale, "Applies to")}
        <select className="admin-panel__input" value={draft.scope} data-testid="proposed-check-scope"
          onChange={(event) => setDraft({ ...draft, scope: event.target.value as ConventionScope })}>
          {workspaceOnly(row) ? null : <option value="repository">
            {scopeText({ draft: { ...row.draft, rule: { ...row.draft.rule, scope: "repository" } } }, locale)}</option>}
          <option value="workspace">{lessonsText(locale, "The whole Workspace")}</option>
        </select></label>
      <p className="admin-panel__hint">{lessonsText(locale, "After your change a second person approves it.")}</p>
    </form>
  );
}

export function DraftingSection({ row }: { row: CheckProposal }) {
  const locale = useLocale();
  const problem = row.draft.problem;
  return (
    <section aria-label={lessonsText(locale, "Draft")}>
      <h3 className="proposed-check__heading">{lessonsText(locale, "The check")}</h3>
      <p role="status">{problem
        ? text(locale, `The review model could not draft it: ${problem}.`, `Das Prüfmodell konnte sie nicht entwerfen: ${problem}.`)
        : lessonsText(locale, "The review model drafts this check from the evidence; it appears here when it is ready.")}</p>
    </section>
  );
}
