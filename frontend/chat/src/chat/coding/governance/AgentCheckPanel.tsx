import { useEffect, useId, useState, type ReactNode } from "react";

import { text, useLocale, type Locale } from "../../../i18n/index";
import { SidePanel } from "../../../layout/SidePanel";
import { StatusLabel } from "../../../layout/StatusLabel";
import { lessonsText } from "./lessonsGerman";
import {
  approveAgentCheck, approveBlocker, bodyOf, changeAgentCheck, checkStatus, createAgentCheck, draftOf, EMPTY_DRAFT,
  loadVersions, rejectAgentCheck, scopeWords, severityWords, statusContext, switchAgentCheck, switchHere,
  type AgentCheck, type AgentCheckDraft, type HereSwitch,
} from "./agentChecksModel";

type Mode = "view" | "edit" | "reject" | "switch" | "here";

function CheckForm({ formId, draft, setDraft, onSubmit }: {
  formId: string; draft: AgentCheckDraft; setDraft: (draft: AgentCheckDraft) => void; onSubmit: () => void;
}) {
  const locale = useLocale();
  const t = (english: string) => lessonsText(locale, english);
  const field = (key: keyof AgentCheckDraft) => (event: { target: { value: string } }) => setDraft({ ...draft, [key]: event.target.value });
  return (
    <form id={formId} className="admin-panel__form" onSubmit={(event) => { event.preventDefault(); onSubmit(); }}>
      <label className="admin-panel__field">{t("Name")}<input className="admin-panel__input" value={draft.name} maxLength={120}
        data-testid="agent-check-name" onChange={field("name")} /></label>
      <label className="admin-panel__field">{t("The rule, in words (what a pull request must or must not do)")}
        <textarea className="admin-panel__input" rows={4} value={draft.rule} maxLength={1000} data-testid="agent-check-rule"
          onChange={field("rule")} /></label>
      <label className="admin-panel__field">{t("Repositories (comma-separated; empty: every repository of the Workspace)")}
        <input className="admin-panel__input" value={draft.repositories} data-testid="agent-check-repositories"
          onChange={field("repositories")} /></label>
      <label className="admin-panel__field">{t("Paths (globs such as shop/*.py; empty: every changed file)")}
        <input className="admin-panel__input" value={draft.paths} data-testid="agent-check-paths" onChange={field("paths")} /></label>
      <label className="admin-panel__field">{t("Severity")}
        <select className="admin-panel__input" value={draft.severity} data-testid="agent-check-severity" onChange={field("severity")}>
          <option value="warning">{t("Warning: reported, never blocks")}</option>
          <option value="blocking">{t("Blocking: a failure fails the pull request")}</option>
        </select></label>
      <p className="admin-panel__hint">{t("A second person approves it before the review bot runs it.")}</p>
    </form>
  );
}

function CheckView({ check, versions }: { check: AgentCheck; versions: AgentCheck[] }) {
  const locale = useLocale();
  const t = (english: string) => lessonsText(locale, english);
  return <>
    <section aria-label={t("Rule")}>
      <h3 className="proposed-check__heading">{t("The rule")}</h3>
      <p data-testid="agent-check-rule-text">{check.rule}</p>
      <p className="admin-panel__hint">{`${t("Applies to")}: ${scopeWords(check.scope, locale)}`}</p>
      <p className="admin-panel__hint">{severityWords(check, locale)} · {text(locale, "reported as the status check", "gemeldet als Statuscheck")} <code>{statusContext(check)}</code></p>
    </section>
    {versions.length > 1 ? <section aria-label={t("Versions")}>
      <h3 className="proposed-check__heading">{t("Versions")}</h3>
      <ul className="proposed-check__list" data-testid="agent-check-versions">
        {versions.map((item) => <li key={item.id}>Version {item.version}: {checkStatus(item, locale).label}
          {item.decision?.reason ? ` (${item.decision.reason})` : ""}</li>)}
      </ul>
    </section> : null}
  </>;
}

// The check on screen, what the person is doing with it, and the calls that change it.
function useAgentCheck(base: string, check: AgentCheck | null, onChanged: (check: AgentCheck) => void, here?: HereSwitch) {
  const [row, setRow] = useState<AgentCheck | null>(check);
  const [mode, setMode] = useState<Mode>(check ? "view" : "edit");
  const [draft, setDraft] = useState<AgentCheckDraft>(check ? draftOf(check) : EMPTY_DRAFT);
  const [versions, setVersions] = useState<AgentCheck[]>([]);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let current = true;
    if (row) void loadVersions(base, row.id).then((items) => { if (current) setVersions(items); }).catch(() => {});
    return () => { current = false; };
  }, [base, row]);

  const act = async (run: () => Promise<AgentCheck>) => {
    setBusy(true); setError(null);
    try { const next = await run(); setRow(next); setDraft(draftOf(next)); setMode("view"); setReason(""); onChanged(next); }
    catch (failure) { setError((failure as Error).message); } finally { setBusy(false); }
  };
  const save = () => void act(() => (row ? changeAgentCheck(base, row.id, bodyOf(draft)) : createAgentCheck(base, bodyOf(draft))));
  const decide = () => void act(() => (mode === "reject" ? rejectAgentCheck(base, row!.id, reason)
    : mode === "here" && here ? switchHere(here.workspaceId, row!.id, here.off, reason)
      : switchAgentCheck(base, row!.id, !row!.enabled, reason)));
  const approve = () => void act(() => approveAgentCheck(base, row!.id));
  return { row, mode, setMode, draft, setDraft, versions, reason, setReason, busy, error, save, decide, approve };
}

// The panel's actions. A plain function, not a component: null must reach SidePanel, which then draws no footer.
function panelFooter(panel: ReturnType<typeof useAgentCheck>, { formId, mayApprove, here, blocker, locale }: {
  formId: string; mayApprove: boolean; here?: HereSwitch; blocker: string; locale: Locale;
}): ReactNode {
  const { row, mode, setMode, draft, reason, busy, decide, approve } = panel;
  const open = row?.state === "proposed";
  const button = (label: string, onClick: () => void, testId: string, primary = false, disabled = false) =>
    <button type="button" className={`admin-panel__action-btn${primary ? " admin-panel__action-btn--primary" : ""}`}
      disabled={busy || disabled} onClick={onClick} data-testid={testId}>{lessonsText(locale, label)}</button>;
  return mode === "edit" ? <>
    {row ? button("Cancel", () => setMode("view"), "agent-check-cancel") : null}
    <button type="submit" form={formId} className="admin-panel__action-btn admin-panel__action-btn--primary"
      disabled={busy || !draft.name.trim() || !draft.rule.trim()} data-testid="agent-check-save">
      {lessonsText(locale, row ? "Propose this change" : "Propose the check")}</button>
  </> : mode === "reject" || mode === "switch" || mode === "here" ? <>
    {button("Cancel", () => setMode("view"), "agent-check-cancel")}
    {button(mode === "reject" ? "Reject" : mode === "here" ? (here?.off ? "Switch on here" : "Switch off here")
      : row?.enabled ? "Switch off" : "Switch on", decide, "agent-check-confirm", true, !reason.trim())}
  </> : row && here?.mayApprove && row.state === "approved" && !mayApprove ? <>
    {button(here.off ? "Switch on here" : "Switch off here", () => setMode("here"), "agent-check-here")}
  </> : row && mayApprove ? <>
    {row.state === "approved" && here?.mayApprove
      ? button(here.off ? "Switch on here" : "Switch off here", () => setMode("here"), "agent-check-here") : null}
    {row.state === "approved" || open ? button("Change", () => setMode("edit"), "agent-check-change") : null}
    {open ? button("Reject", () => setMode("reject"), "agent-check-reject") : null}
    {row.state === "approved" ? button(row.enabled ? "Switch off" : "Switch on", () => setMode("switch"), "agent-check-switch") : null}
    {open && !blocker ? button("Approve", approve, "agent-check-approve", true) : null}
  </> : null;
}

// One agent check, or a new one (id null). Four-eyes: who wrote or changed a version does not approve it.
export function AgentCheckPanel({ base, check, viewerId, mayApprove, onClose, onChanged, here }: {
  base: string; check: AgentCheck | null; viewerId: string; mayApprove: boolean; onClose: () => void;
  onChanged: (check: AgentCheck) => void; here?: HereSwitch;
}) {
  const locale = useLocale();
  const t = (english: string) => lessonsText(locale, english);
  const formId = useId();
  const panel = useAgentCheck(base, check, onChanged, here);
  const { row, mode, draft, setDraft, versions, reason, setReason, error, save } = panel;
  const blocker = row ? approveBlocker(row, viewerId, mayApprove) : "";
  const open = row?.state === "proposed";
  const shown = row ? checkStatus(row, locale) : null;
  return <SidePanel title={row ? row.name : t("New agent check")} subtitle={row ? `Version ${row.version}` : undefined} onClose={onClose}
    testId="agent-check-panel" footer={panelFooter(panel, { formId, mayApprove, here, blocker, locale })}>
    <div className="proposed-check" data-testid="agent-check-body">
      {shown ? <p><StatusLabel label={shown.label} tone={shown.tone} /></p> : null}
      {mode === "edit" ? <CheckForm formId={formId} draft={draft} setDraft={setDraft} onSubmit={save} /> : null}
      {row && mode !== "edit" ? <CheckView check={row} versions={versions} /> : null}
      {here?.off ? <p className="admin-panel__hint" data-testid="agent-check-off-here">
        {t("Switched off for this Workspace's pull requests.")}</p> : null}
      {mode === "reject" || mode === "switch" || mode === "here" ? <label className="admin-panel__field">{t(mode === "reject" ? "Why not?" : "Why?")}
        <input className="admin-panel__input" value={reason} maxLength={500} data-testid="agent-check-reason"
          onChange={(event) => setReason(event.target.value)} /></label> : null}
      {blocker && open && mode === "view" ? <p className="admin-panel__hint" role="note" data-testid="agent-check-blocker">{t(blocker)}</p> : null}
      {error ? <p role="alert">{t(error)}</p> : null}
    </div>
  </SidePanel>;
}
