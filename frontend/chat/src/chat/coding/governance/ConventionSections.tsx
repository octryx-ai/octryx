import { editConvention, scopeText, workspaceOnly, type CheckProposal, type ConventionScope } from "./proposedChecksModel";

export type ConventionDraft = { summary: string; scope: ConventionScope };

export function ConventionSection({ row }: { row: CheckProposal }) {
  return (
    <section aria-label="Convention">
      <h3 className="proposed-check__heading">The convention agents and reviewers get</h3>
      <p data-testid="proposed-check-convention">{row.draft.summary}</p>
      <p className="admin-panel__hint">Applies to: {scopeText(row)}. Once approved it joins the team rules: every
        changing phase gets it in its contract and the reviewers check it.</p>
      {row.draft.check_problem ? <p className="admin-panel__hint" role="note" data-testid="proposed-check-check-problem">
        No check could be drafted: {row.draft.check_problem}. It stays a convention.</p> : null}
    </section>
  );
}

export function ConventionEditForm({ formId, draft, setDraft, act, workspaceId, row }: {
  formId: string; draft: ConventionDraft; setDraft: (draft: ConventionDraft) => void;
  act: (run: () => Promise<CheckProposal>) => Promise<void>; workspaceId: string; row: CheckProposal;
}) {
  return (
    <form id={`${formId}-edit`} className="admin-panel__form" onSubmit={(event) => {
      event.preventDefault();
      void act(() => editConvention(workspaceId, row.id, draft.summary, draft.scope));
    }}>
      <label className="admin-panel__field">The convention (one rule, e.g. "In shop/**/*.py: prices are integer cents")
        <textarea className="admin-panel__input" value={draft.summary} maxLength={500} rows={3} data-testid="proposed-check-convention-input"
          onChange={(event) => setDraft({ ...draft, summary: event.target.value })} /></label>
      <label className="admin-panel__field">Applies to
        <select className="admin-panel__input" value={draft.scope} data-testid="proposed-check-scope"
          onChange={(event) => setDraft({ ...draft, scope: event.target.value as ConventionScope })}>
          {workspaceOnly(row) ? null : <option value="repository">
            {scopeText({ draft: { ...row.draft, rule: { ...row.draft.rule, scope: "repository" } } })}</option>}
          <option value="workspace">The whole Workspace</option>
        </select></label>
      <p className="admin-panel__hint">After your change a second person approves it.</p>
    </form>
  );
}

export function DraftingSection({ row }: { row: CheckProposal }) {
  return (
    <section aria-label="Draft">
      <h3 className="proposed-check__heading">The check</h3>
      <p role="status">{row.draft.problem ? `The review model could not draft it: ${row.draft.problem}.`
        : "The review model drafts this check from the evidence; it appears here when it is ready."}</p>
    </section>
  );
}
