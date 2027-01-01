import { useCallback, useEffect, useState } from "react";

import { text, useLocale, type Locale } from "../../../i18n/index";
import { DataTable, type DataTableColumn } from "../../../layout/DataTable";
import { StatusLabel } from "../../../layout/StatusLabel";
import { AgentCheckPanel } from "./AgentCheckPanel";
import {
  checkStatus, loadAgentChecks, offName, scopeWords, teamChecks, workspaceChecks, type AgentCheck, type AgentCheckList,
} from "./agentChecksModel";
import { lessonsText } from "./lessonsGerman";
import { useViewerId } from "./useViewerId";

function checkColumns(locale: Locale): DataTableColumn<AgentCheck>[] {
  const t = (english: string) => lessonsText(locale, english);
  return [
    { key: "name", header: t("Check"), grow: true, minWidth: "12rem", render: (row) => <span title={row.rule}>{row.name}</span> },
    { key: "scope", header: t("Applies to"), clip: "16rem",
      render: (row) => <span className="coding-rules__cell" data-label={t("Applies to")}>{scopeWords(row.scope, locale)}</span> },
    { key: "severity", header: t("Severity"), nowrap: true,
      render: (row) => <span className="coding-rules__cell" data-label={t("Severity")}>
        {t(row.severity === "blocking" ? "Blocking" : "Warning")}</span> },
    { key: "version", header: t("Version"), nowrap: true, align: "end", render: (row) => <span>{row.version}</span> },
    { key: "state", header: t("State"), nowrap: true, render: (row) => {
      const shown = checkStatus(row, locale);
      return <StatusLabel label={shown.label} tone={shown.tone} testId={`agent-check-state-${row.id}`} />;
    } },
  ];
}

function useChecks(base: string) {
  const [list, setList] = useState<AgentCheckList | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(async () => {
    try { setList(await loadAgentChecks(base)); setError(null); } catch (failure) { setError((failure as Error).message); }
  }, [base]);
  useEffect(() => { void load(); }, [load]);
  return { list, error, load };
}

// One set of checks (the Workspace's own, or one team's) with its table and panel.
type Here = { workspaceId: string; mayApprove: boolean; off: string[]; reload: () => Promise<void> };

function CheckSection({ base, title, hint, testId, list, error, load, viewerId, here }: {
  base: string; title: string; hint: string; testId: string; list: AgentCheckList | null; error: string | null;
  load: () => Promise<void>; viewerId: string; here?: Here;
}) {
  const locale = useLocale();
  const t = (english: string) => lessonsText(locale, english);
  const [open, setOpen] = useState<AgentCheck | "new" | null>(null);
  if (!list) return error ? <p role="alert" className="work-problems-line work-problems-line--problem">{t(error)}</p> : null;
  const columns = checkColumns(locale);
  return <section className="coding-rules coding-rules__proposed" aria-label={title} data-testid={testId}>
    <div className="coding-rules__proposed-head">
      <h2 className="coding-rules__proposed-title">{title}</h2>
      {list.may_approve ? <button type="button" className="admin-panel__action-btn" data-testid={`${testId}-new`}
        onClick={() => setOpen("new")}>{t("New check")}</button> : null}
    </div>
    <p className="admin-panel__hint">{hint}</p>
    <DataTable label={title} columns={here ? [...columns, { key: "here", header: t("Here"), nowrap: true,
      render: (row) => <span data-testid={`agent-check-here-${row.id}`}>{t(here.off.includes(offName(row)) ? "Off" : "On")}</span> }]
      : columns} rows={list.items} rowKey={(row) => row.id}
      selectedKey={open && open !== "new" ? open.id : null} onOpen={(row) => setOpen(row)} testId={`${testId}-table`}
      empty={{ text: t("No agent checks yet.") }} />
    {open ? <AgentCheckPanel key={open === "new" ? "new" : open.id} base={base} check={open === "new" ? null : open}
      viewerId={viewerId} mayApprove={list.may_approve} onClose={() => setOpen(null)}
      onChanged={() => { void load(); void here?.reload(); }}
      here={here && open !== "new" ? { workspaceId: here.workspaceId, mayApprove: here.mayApprove,
        off: here.off.includes(offName(open)) } : undefined} /> : null}
  </section>;
}

function TeamChecks({ team, viewerId, here }: { team: { id: string; name: string }; viewerId: string; here: Here }) {
  const locale = useLocale();
  const base = teamChecks(team.id);
  const checks = useChecks(base);
  return <CheckSection base={base} testId={`team-checks-${team.id}`}
    title={text(locale, `Agent checks of the team ${team.name}`, `Agentenprüfungen des Teams ${team.name}`)}
    hint={lessonsText(locale, "The team's own checks run in every Workspace linked to it; the team's owners and admins decide on them. "
      + "This Workspace's approver can switch one off for its pull requests.")}
    viewerId={viewerId} here={here} {...checks} />;
}

// Work › Coding rules › Agent checks: the rules in words the PR review bot runs on every matching pull request,
// the Workspace's own and those of the teams it is linked to.
export function AgentChecks({ workspaceId }: { workspaceId: string }) {
  const locale = useLocale();
  const viewerId = useViewerId();
  const base = workspaceChecks(workspaceId);
  const checks = useChecks(base);
  return <>
    <CheckSection base={base} title={lessonsText(locale, "Agent checks")} testId="agent-checks" viewerId={viewerId} {...checks}
      hint={lessonsText(locale, "Rules in words the review bot checks on every pull request they apply to, each as its own status check. "
        + "A change is a new version; a second person approves it before it runs.")} />
    {(checks.list?.teams ?? []).map((team) => <TeamChecks key={team.id} team={team} viewerId={viewerId}
      here={{ workspaceId, mayApprove: checks.list?.may_approve ?? false, off: checks.list?.team_off ?? [], reload: checks.load }} />)}
  </>;
}
