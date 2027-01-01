import { useId, useState } from "react";

import { text, useLocale } from "../../../i18n/index";
import { SidePanel } from "../../../layout/SidePanel";
import { StatusLabel } from "../../../layout/StatusLabel";
import { ConventionEditForm, ConventionSection, DraftingSection, type ConventionDraft } from "./ConventionSections";
import { lessonsText } from "./lessonsGerman";
import {
  approveBlocker, approveProposal, backToConvention, draftAsCheck, editProposal, evidenceText, isConvention, kindLabel,
  proofStatus, proposalTitle, rejectProposal, sourceLabel, stateStatus, switchProposal, type CheckProposal,
} from "./proposedChecksModel";
import { useProposedCheck, type ProposalAct as Act, type ProposalMode as Mode } from "./useProposedCheck";

type Draft = { summary: string; what: string; why: string; instead: string };

/** The fixed words of the panel in the shown language. */
function useWords() {
  const locale = useLocale();
  return { locale, t: (english: string) => lessonsText(locale, english) };
}

// The footer's main button for the current mode: save the change, confirm the reason, or approve.
function ProposalPrimary({ formId, mode, row, busy, canSave, reason, open, blocker, unproven, note, act, workspaceId }: {
  formId: string; mode: Mode; row: CheckProposal; busy: boolean; canSave: boolean; reason: string; open: boolean;
  blocker: string | null; unproven: boolean; note: string; act: Act; workspaceId: string;
}) {
  const { t } = useWords();
  const proven = row.proof.state === "proven" || row.proof.state === "not_applicable";
  return mode === "edit" ? (
    <button type="submit" form={`${formId}-edit`} className="admin-panel__action-btn admin-panel__action-btn--primary"
      disabled={busy || !canSave}>{t("Save change")}</button>
  ) : mode === "reject" ? (
    <button type="submit" form={`${formId}-reason`} className="admin-panel__action-btn admin-panel__action-btn--primary"
      disabled={busy || !reason.trim()} data-testid="proposed-check-reject-confirm">{t("Reject")}</button>
  ) : mode === "switch" ? (
    <button type="submit" form={`${formId}-reason`} className="admin-panel__action-btn admin-panel__action-btn--primary"
      disabled={busy || !reason.trim()}>{t(row.enabled ? "Switch off" : "Switch on")}</button>
  ) : open && !blocker && (isConvention(row) || row.draft.rule) ? (
    <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" data-testid="proposed-check-approve"
      disabled={busy || (!proven && (!unproven || !note.trim()))}
      onClick={() => void act(() => approveProposal(workspaceId, row.id, !proven && unproven,
        !proven && unproven ? note.trim() : ""))}>{t("Approve")}</button>
  ) : null;
}

function ProposalFooter({ mode, setMode, open, mayApprove, row, busy, startEdit, draftCheck, backCheck, makeCheck, primary }: {
  mode: Mode; setMode: (mode: Mode) => void; open: boolean; mayApprove: boolean; row: CheckProposal; busy: boolean;
  startEdit: () => void; draftCheck: () => void; backCheck: () => void; makeCheck: () => void; primary: JSX.Element;
}) {
  const { t } = useWords();
  const drafting = !isConvention(row) && !row.draft.rule;
  const deciding = mode === "view" && open && mayApprove;
  return <>
    {mode !== "view" ? (
      <button type="button" className="admin-panel__action-btn" disabled={busy} onClick={() => setMode("view")}>{t("Cancel")}</button>
    ) : null}
    {mode === "view" && mayApprove && isConvention(row) && row.state !== "rejected" ? (
      <button type="button" className="admin-panel__action-btn" disabled={busy} onClick={makeCheck} data-testid="proposed-check-make-agent-check"
        title={t("Its text becomes a proposed agent check the review bot runs on pull requests, once a second person approves it.")}>
        {t("Make it an agent check")}</button>
    ) : null}
    {deciding && (isConvention(row) || (row.draft.problem && !row.draft.convention)) ? (
      <button type="button" className="admin-panel__action-btn" disabled={busy} onClick={draftCheck} data-testid="proposed-check-draft-check"
        title={t("The review model drafts it as a check; approving the check then needs its proof.")}>{t("Draft as a check")}</button>
    ) : null}
    {deciding && !isConvention(row) && row.draft.convention ? (
      <button type="button" className="admin-panel__action-btn" disabled={busy} onClick={backCheck}
        data-testid="proposed-check-back">{t("Back to the convention")}</button>
    ) : null}
    {deciding && !drafting ? (
      <button type="button" className="admin-panel__action-btn" disabled={busy} onClick={startEdit} data-testid="proposed-check-edit">
        {t("Change")}</button>
    ) : null}
    {deciding ? (
      <button type="button" className="admin-panel__action-btn" disabled={busy} onClick={() => setMode("reject")} data-testid="proposed-check-reject">
        {t("Reject")}</button>
    ) : null}
    {mode === "view" && row.state === "approved" && mayApprove ? (
      <button type="button" className="admin-panel__action-btn" disabled={busy} onClick={() => setMode("switch")}>
        {t(row.enabled ? "Switch off" : "Switch on")}</button>
    ) : null}
    {primary}
  </>;
}

function EvidenceSection({ row }: { row: CheckProposal }) {
  const { locale, t } = useWords();
  return (
    <section aria-label={t("Evidence")}>
      <h3 className="proposed-check__heading">{`${t("Why")}: ${evidenceText(row, locale)}`}</h3>
      <ul className="proposed-check__list">
        {(row.evidence.occurrences ?? []).map((item, index) => <li key={index}>
          <span className="admin-panel__hint">{sourceLabel(item.source, locale)}{item.work_item_key ? ` · ${item.work_item_key}` : ""}</span>
          <q>{item.excerpt}</q>
          {item.link ? <> <a href={item.link} className="admin-panel__hint">{t("Open")}</a></> : null}
        </li>)}
      </ul>
    </section>
  );
}

function ProposalEditForm({ formId, draft, setDraft, act, workspaceId, row }: {
  formId: string; draft: Draft; setDraft: (draft: Draft) => void; act: Act; workspaceId: string; row: CheckProposal;
}) {
  const { t } = useWords();
  return (
    <form id={`${formId}-edit`} className="admin-panel__form" onSubmit={(event) => {
      event.preventDefault();
      void act(() => editProposal(workspaceId, row.id, { what: draft.what, why: draft.why, instead: draft.instead }, draft.summary));
    }}>
      <label className="admin-panel__field">{t("The check")}<input className="admin-panel__input" value={draft.summary} maxLength={200}
        onChange={(event) => setDraft({ ...draft, summary: event.target.value })} /></label>
      <label className="admin-panel__field">{t("What is wrong")}<input className="admin-panel__input" value={draft.what} maxLength={300}
        onChange={(event) => setDraft({ ...draft, what: event.target.value })} /></label>
      <label className="admin-panel__field">{t("Why it matters")}<input className="admin-panel__input" value={draft.why} maxLength={500}
        onChange={(event) => setDraft({ ...draft, why: event.target.value })} /></label>
      <label className="admin-panel__field">{t("What to do instead (required)")}<input className="admin-panel__input" value={draft.instead}
        maxLength={500} data-testid="proposed-check-instead" onChange={(event) => setDraft({ ...draft, instead: event.target.value })} /></label>
      <p className="admin-panel__hint">{t("After your change a second person approves it.")}</p>
    </form>
  );
}

function ProofSection({ row, open, mode, blocker, unproven, setUnproven, note, setNote }: {
  row: CheckProposal; open: boolean; mode: Mode; blocker: string | null; unproven: boolean; setUnproven: (value: boolean) => void;
  note: string; setNote: (note: string) => void;
}) {
  const { locale, t } = useWords();
  const proof = proofStatus(row.proof, locale);
  return (
    <section aria-label={t("Proof")}>
      <h3 className="proposed-check__heading">{t("Proof")} <StatusLabel label={proof.label} tone={proof.tone} /></h3>
      <p>{proof.title}</p>
      {open && row.proof.state !== "proven" && mode === "view" && !blocker ? (
        <label className="admin-panel__checkbox"><input type="checkbox" checked={unproven} data-testid="proposed-check-unproven"
          onChange={(event) => setUnproven(event.target.checked)} /> {t("Approve without proof")}</label>
      ) : null}
      {open && row.proof.state !== "proven" && mode === "view" && !blocker && unproven ? (
        <label className="admin-panel__field">{t("Why without proof? (required, kept in the audit log)")}
          <input className="admin-panel__input" value={note} maxLength={500} data-testid="proposed-check-note"
            onChange={(event) => setNote(event.target.value)} /></label>
      ) : null}
    </section>
  );
}

function ReasonForm({ formId, mode, reason, setReason, act, workspaceId, row }: {
  formId: string; mode: Mode; reason: string; setReason: (reason: string) => void; act: Act; workspaceId: string; row: CheckProposal;
}) {
  const { t } = useWords();
  return (
    <form id={`${formId}-reason`} className="admin-panel__form" onSubmit={(event) => {
      event.preventDefault();
      void act(() => (mode === "reject" ? rejectProposal(workspaceId, row.id, reason)
        : switchProposal(workspaceId, row.id, !row.enabled, reason)));
    }}>
      <label className="admin-panel__field">{t(mode === "reject" ? "Why not?" : "Why?")}<input className="admin-panel__input"
        value={reason} maxLength={500} data-testid="proposed-check-reason" onChange={(event) => setReason(event.target.value)} /></label>
    </form>
  );
}

function MessageSection({ row }: { row: CheckProposal }) {
  const { t } = useWords();
  return (
    <section aria-label={t("Message")}>
      <h3 className="proposed-check__heading">{t("The message an agent gets")}</h3>
      <dl className="proposed-check__facts">
        <dt>{t("What")}</dt><dd>{row.message.what}</dd>
        <dt>{t("Why")}</dt><dd>{row.message.why}</dd>
        <dt>{t("Instead")}</dt><dd data-testid="proposed-check-message-instead">{row.message.instead}</dd>
      </dl>
    </section>
  );
}

// Where the check lands and the old instances it would flag today.
function WhereItLands({ row }: { row: CheckProposal }) {
  const { locale, t } = useWords();
  return (
    <>
      <section aria-label={t("Draft")}>
        <h3 className="proposed-check__heading">{t("Where it lands")}</h3>
        <p>{kindLabel(row.draft.kind, locale)} · {row.draft.rule?.tool ?? t("rule")}{row.draft.rule?.rule_id ? ` ${row.draft.rule.rule_id}` : ""} · {row.draft.lands_in}</p>
      </section>
      <section aria-label={t("Old instances")}>
        <h3 className="proposed-check__heading">{`${t("Old instances")}: ${row.old_instances.count ?? 0}`}</h3>
        {row.old_instances.examples?.length ? <ul className="proposed-check__list">
          {row.old_instances.examples.map((item) => <li key={`${item.path}:${item.line ?? ""}`}>
            <code>{item.path}{item.line ? `:${item.line}` : ""}</code>{item.excerpt ? <> <code>{item.excerpt}</code></> : null}</li>)}
        </ul> : null}
        <p className="admin-panel__hint">{t("It starts as a warning; it becomes an error once these are cleaned up.")}</p>
      </section>
    </>
  );
}

function DecisionSection({ decision }: { decision: NonNullable<CheckProposal["decision"]> }) {
  const { locale, t } = useWords();
  return (
    <section aria-label={t("Decision")}>
      <h3 className="proposed-check__heading">{t("Decision")}</h3>
      <p>{t(decision.state === "approved" ? "Approved" : "Rejected")}{decision.accept_unproven ? text(locale, " without proof", " ohne Beleg") : ""}
        {decision.reason ? `: ${decision.reason}` : ""}</p>
    </section>
  );
}

// One proposal: the evidence, then the convention (text and where it applies) or the check (its message with what to
// do instead, the old instances and the proof), then the decision. Four-eyes: who changed it does not approve it;
// approving a check without a proof is an explicit choice.
export function ProposedCheckPanel({ workspaceId, id, viewerId, mayApprove, onClose, onChanged }: {
  workspaceId: string; id: string; viewerId: string; mayApprove: boolean; onClose: () => void; onChanged: () => void;
}) {
  const { locale, t } = useWords();
  const formId = useId();
  const { row, mode, setMode, reason, setReason, busy, error, made, act, makeAgentCheck } = useProposedCheck(workspaceId, id, onChanged);
  const [draft, setDraft] = useState<Draft>({ summary: "", what: "", why: "", instead: "" });
  const [convention, setConvention] = useState<ConventionDraft>({ summary: "", scope: "repository" });
  const [unproven, setUnproven] = useState(false);
  const [note, setNote] = useState("");
  if (!row) {
    return <SidePanel title={t("Proposed check")} onClose={onClose} testId="proposed-check-panel">
      {error ? <p role="alert">{t(error)}</p> : <p role="status">{t("Loading…")}</p>}</SidePanel>;
  }
  const shown = stateStatus(row, locale);
  const blocker = approveBlocker(row, viewerId, mayApprove);
  const open = row.state === "proposed";
  const lesson = isConvention(row);
  const startEdit = () => {
    if (lesson) setConvention({ summary: row.draft.summary ?? "", scope: row.draft.rule?.scope ?? "repository" });
    else setDraft({ summary: row.draft.summary ?? "", ...row.message });
    setMode("edit");
  };
  const canSave = lesson ? Boolean(convention.summary.trim()) : Boolean(draft.instead.trim());
  const primary = <ProposalPrimary formId={formId} mode={mode} row={row} busy={busy} canSave={canSave} reason={reason} open={open}
    blocker={blocker} unproven={unproven} note={note} act={act} workspaceId={workspaceId} />;
  const editing = mode === "edit";
  return <SidePanel title={proposalTitle(row, locale)} subtitle={`${kindLabel(row.draft.kind, locale)} · ${shown.label}`} onClose={onClose}
    testId="proposed-check-panel"
    footer={<ProposalFooter mode={mode} setMode={setMode} open={open} mayApprove={mayApprove} row={row} busy={busy}
      startEdit={startEdit} draftCheck={() => void act(() => draftAsCheck(workspaceId, row.id))}
      backCheck={() => void act(() => backToConvention(workspaceId, row.id))}
      makeCheck={() => makeAgentCheck(row)} primary={primary} />}>
    <div className="proposed-check" data-testid="proposed-check-body">
      <EvidenceSection row={row} />
      {lesson && editing ? <ConventionEditForm formId={formId} draft={convention} setDraft={setConvention} act={act}
        workspaceId={workspaceId} row={row} /> : null}
      {lesson && !editing ? <ConventionSection row={row} /> : null}
      {!lesson && !row.draft.rule ? <DraftingSection row={row} /> : null}
      {!lesson && row.draft.rule && editing ? (
        <ProposalEditForm formId={formId} draft={draft} setDraft={setDraft} act={act} workspaceId={workspaceId} row={row} />
      ) : null}
      {!lesson && row.draft.rule && !editing ? <><MessageSection row={row} /><WhereItLands row={row} /></> : null}
      {!lesson && row.draft.rule ? <ProofSection row={row} open={open} mode={mode} blocker={blocker} unproven={unproven}
        setUnproven={setUnproven} note={note} setNote={setNote} /> : null}
      {row.decision ? <DecisionSection decision={row.decision} /> : null}
      {mode === "reject" || mode === "switch" ? (
        <ReasonForm formId={formId} mode={mode} reason={reason} setReason={setReason} act={act} workspaceId={workspaceId} row={row} />
      ) : null}
      {blocker && open ? <p className="admin-panel__hint" role="note" data-testid="proposed-check-blocker">{t(blocker)}</p> : null}
      {made ? <p role="status" data-testid="proposed-check-made">{text(locale,
        `Proposed as the agent check "${made}" under Agent checks.`,
        `Als Agentenprüfung „${made}“ unter „Agentenprüfungen“ vorgeschlagen.`)}</p> : null}
      {error ? <p role="alert">{t(error)}</p> : null}
    </div>
  </SidePanel>;
}
