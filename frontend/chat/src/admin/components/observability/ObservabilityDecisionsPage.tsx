import { useOpsText } from "./opsText";
import { useCallback, useState, type ReactNode } from "react";

import { approvalDetailHref } from "../../../features/approval/approvalDetailModel";
import type { ReadJsonFn } from "../../hooks/useAdminTabLoader.types";
import { DecisionDrawer } from "./DecisionDrawer";
import {
  DECISION_OUTCOMES,
  decisionOutcomeLabel,
  decisionsQuery,
  decisionTone,
  GATE_LABELS,
  gateLabel,
  readDecisionParams,
  type DecisionItem,
  type DecisionPage,
  type DecisionsToday,
} from "./decisionsModel";
import { Badge, Segmented, WorkspaceSelect, type ProjectOption } from "./obUi";
import { formatCount, formatTime } from "./obFormat";
import { listClass, openRowProps } from "./obRows";
import { ListTotal, LoadProblem, ResetFilters } from "./obList";
import { Pager } from "./obPager";
import { clearAddress, focusRow, useOpsView, type AddressFilters } from "./obView";
import { RunDrawer } from "./RunDrawer";
import { useObLoad, usePageInRange } from "./useObLoad";
import "./observability.css";

type Props = { projects: ProjectOption[]; readJson: ReadJsonFn };

const DECISIONS_VIEW = { windowHours: 168, outcome: "", gate: "", workspaceId: "", policyId: "", page: 1 };
const ADDRESS: AddressFilters<typeof DECISIONS_VIEW> = {
  names: ["outcome", "policy", "decision"],
  read: (search) => {
    const { outcome, policy } = readDecisionParams(search);
    return outcome || policy ? { outcome, policyId: policy } : null;
  },
};


// Observability → Decisions: the "was it allowed" timeline of every gate. Allows are counted, not listed.
export function ObservabilityDecisionsPage({ projects, readJson }: Props) {
  const t = useOpsText();
  const { view, change, reset, filtered } = useOpsView("decisions", DECISIONS_VIEW, ADDRESS);
  const list = useObLoad<DecisionPage>(readJson, decisionsQuery(view), t("Decisions could not be loaded.", "Die Entscheidungen konnten nicht geladen werden."));
  const today = useObLoad<DecisionsToday>(readJson, "/api/v1/observability/decisions/today", t("Today's count could not be loaded.", "Die heutige Anzahl konnte nicht geladen werden."));
  const setPage = useCallback((page: number) => change({ page }), [change]);
  const pages = usePageInRange(list, view.page, setPage);
  const [openDecision, setOpenDecision] = useState<string | null>(
    () => readDecisionParams(typeof window === "undefined" ? "" : window.location.search).decision,
  );
  const [openRun, setOpenRun] = useState<{ key: string; decision: string | null } | null>(null);
  const { data, error, loading, reload } = list;

  const closeDecision = () => {
    clearAddress(["decision"]);
    if (openDecision) focusRow(openDecision);
    setOpenDecision(null);
  };
  const closeRun = () => {
    setOpenDecision(openRun?.decision ?? null);
    setOpenRun(null);
  };

  return (
    <div className="ob-page" data-testid="observability-decisions">
      <DecisionFilters projects={projects} outcome={view.outcome} workspaceId={view.workspaceId} gate={view.gate} windowHours={view.windowHours}
        onOutcome={(outcome) => change({ outcome })} onWorkspace={(workspaceId) => change({ workspaceId })}
        onGate={(gate) => change({ gate })} onWindow={(windowHours) => change({ windowHours })}
        reset={<ResetFilters shown={filtered && Boolean(data?.items.length)} onReset={reset} />} />
      <div className="ob-muted">
        {t("Every non-allow outcome of every gate, plus the approval lifecycle. Allows are counted, not listed:", "Alle Entscheidungen außer direkten Erlaubnissen sowie der Freigabeverlauf. Direkte Erlaubnisse werden nur gezählt.")}{" "}
        <b>{today.data ? `${formatCount(today.data.allowed)} ${t("allowed today", "heute erlaubt")}` : today.error ? t("today's count is not available", "Heutige Anzahl nicht verfügbar") : "…"}</b>
        {today.data ? t(", whatever the filters", ", unabhängig von den Filtern") : ""}.
      </div>
      {view.policyId ? <PolicyNote policyId={view.policyId} onShowAll={() => change({ policyId: "" })} /> : null}
      {error ? <LoadProblem text={error} busy={loading} onRetry={() => void reload()} /> : null}
      <DecisionsTable data={data} current={list.current} onOpen={setOpenDecision} reset={<ResetFilters shown={filtered} onReset={reset} />} />
      <div className="ob-between">
        <ListTotal list={list} text={data ? `${data.total} ${t("decisions in the window", "Entscheidungen im Zeitraum")}${filtered ? t(" match the filters", " passen zu den Filtern") : ""}` : ""} />
        <Pager page={view.page} pages={pages} onPage={setPage} />
      </div>
      {openDecision ? (
        <DecisionDrawer key={openDecision} decisionId={openDecision} readJson={readJson} onClose={closeDecision}
          onOpenRun={(key) => { setOpenRun({ key, decision: openDecision }); setOpenDecision(null); }} />
      ) : null}
      {openRun ? <RunDrawer runKey={openRun.key} readJson={readJson} onClose={closeRun} /> : null}
    </div>
  );
}

function PolicyNote({ policyId, onShowAll }: { policyId: string; onShowAll: () => void }) {
  const t = useOpsText();
  return (
    <div className="ob-note">
      {t("Showing the decisions of policy", "Entscheidungen zur Richtlinie")} <span className="admin-policy-inline-code">{policyId}</span>.{" "}
      <button type="button" className="ob-link" onClick={onShowAll}>{t("Show all", "Alle anzeigen")}</button>
    </div>
  );
}

function DecisionsTable({ data, current, onOpen, reset }: {
  data: DecisionPage | null; current: boolean; onOpen: (decisionId: string) => void; reset: ReactNode;
}) {
  const t = useOpsText();
  return (
    <table className={listClass(current)} aria-label={t("Decisions", "Entscheidungen")} aria-busy={!current}>
      <thead>
        <tr><th>{t("Time", "Zeit")}</th><th>{t("Outcome", "Ergebnis")}</th><th>{t("What", "Vorgang")}</th><th>{t("Who · where", "Wer · wo")}</th><th>{t("Gate", "Prüfstelle")}</th><th>{t("Deciding rule", "Entscheidende Regel")}</th></tr>
      </thead>
      <tbody>
        {(data?.items ?? []).map((item) => <DecisionRow key={item.id} item={item} onOpen={() => onOpen(item.id)} />)}
        {data && current && !data.items.length ? (
          <tr><td colSpan={6} className="admin-panel__cell--muted ob-empty">{t("No decisions match. Allowed requests are counted, not listed.", "Keine passenden Entscheidungen. Erlaubte Anfragen werden nur gezählt.")} {reset}</td></tr>
        ) : null}
      </tbody>
    </table>
  );
}

function DecisionFilters({ projects, outcome, workspaceId, gate, windowHours, onOutcome, onWorkspace, onGate, onWindow, reset }: {
  projects: ProjectOption[];
  outcome: string;
  workspaceId: string;
  gate: string;
  windowHours: number;
  onOutcome: (value: string) => void;
  onWorkspace: (value: string) => void;
  onGate: (value: string) => void;
  onWindow: (value: number) => void;
  reset: ReactNode;
}) {
  const t = useOpsText();
  const WINDOWS = [
    { value: 24, label: t("24 h", "24 Std.") },
    { value: 168, label: t("7 d", "7 T.") },
    { value: 720, label: t("30 d", "30 T.") },
  ];
  return (
    <div className="ob-toolbar ob-toolbar--filters">
      <Segmented label={t("Outcome", "Ergebnis")} value={outcome} onChange={onOutcome}
        options={["", ...DECISION_OUTCOMES].map((item) => ({ value: item, label: item ? decisionOutcomeLabel(item) : t("All", "Alle") }))} />
      <WorkspaceSelect projects={projects} value={workspaceId} onChange={onWorkspace} />
      <select className="admin-users__toolbar-select" aria-label={t("Gate", "Prüfstelle")} value={gate}
        onChange={(event) => onGate(event.target.value)}>
        <option value="">{t("All gates", "Alle Prüfstellen")}</option>
        {Object.keys(GATE_LABELS).map((key) => <option key={key} value={key}>{gateLabel(key)}</option>)}
      </select>
      <Segmented label={t("Window", "Zeitraum")} options={WINDOWS} value={windowHours} onChange={onWindow} />
      {reset}
    </div>
  );
}

function DecisionRow({ item, onOpen }: { item: DecisionItem; onOpen: () => void }) {
  const t = useOpsText();
  return (
    <tr {...openRowProps(item.id, onOpen)}>
      <td data-label={t("Time", "Zeit")} className="ob-nowrap">{formatTime(item.time)}</td>
      <td data-label={t("Outcome", "Ergebnis")}><Badge tone={decisionTone(item.outcome)}>{decisionOutcomeLabel(item.outcome)}</Badge></td>
      <td data-label={t("What", "Vorgang")}>
        <div>
          {item.what}
          {item.approval_id ? (
            <>
              {" "}
              <a className="ob-approval-link" href={approvalDetailHref(item.approval_id)} data-testid="decision-approval-link"
                onClick={(event) => event.stopPropagation()}>{t("Approval ›", "Freigabe ›")}</a>
            </>
          ) : null}
          {item.subtitle ? <div className="ob-muted">{item.subtitle}</div> : null}
        </div>
      </td>
      <td data-label={t("Who · where", "Wer · wo")} className="admin-panel__cell--muted">
        {item.decided_by ? `${decisionOutcomeLabel(item.outcome)} ${t("by", "von")} ${item.decided_by}` : item.who} · {item.workspace_name ?? t("global", "plattformweit")}
      </td>
      <td data-label={t("Gate", "Prüfstelle")}>{gateLabel(item.gate)}</td>
      <td data-label={t("Deciding rule", "Entscheidende Regel")} className="admin-panel__cell--muted">{item.rule ?? "–"}</td>
    </tr>
  );
}
