// A Work item on the phone (phase A; run view): the ticket (state, people, labels,
// description), its change plan and comments, and its latest run as a summary that opens the run view, where the run
// is steered and its decisions are answered. A task without a running run can start one here.

import { useCallback, useEffect, useRef, useState } from "react";
import { formatDate } from "../features/format/dateTime";
import { StatusLabel } from "../layout/StatusLabel";
import { runPositionText } from "../features/workflowRun/workflowRunModel";
import { runStatusLabel } from "../features/workflowRun/workflowRunStatus";
import { type WorkflowRun } from "../features/workflowRun/workflowRunTypes";
import { Icon } from "./icons";
import { LoadProblem } from "./LoadProblem";
import { loadRun, loadTask, loadTaskPlans } from "./mobileApi";
import { type MobileError } from "./mobileSession";
import { planStatusLabel, readTaskDetail, readTaskPlan, sourceLabel, stateLabel, type Case, type TaskDetail, type TaskPlan } from "./mobileTasksModel";
import { isFinished, runTone } from "./mobileRuns";
import { DetailHeader } from "./PageHeader";
import { useRefreshEvent } from "./pullToRefresh";
import { RunStart } from "./RunStart";

const POLL_MS = 10000;
const COMMENT_CHARS = 600;
type PlanState = "loading" | "ready" | "failed";

// The task's detail and change plan (read once), and its shown run (polled, and on pull to refresh).
function useCaseData(item: Case) {
  const [run, setRun] = useState<WorkflowRun | null>(null);
  const [error, setError] = useState("");
  const [detail, setDetail] = useState<TaskDetail | null>(null);
  const [plan, setPlan] = useState<TaskPlan | null>(null);
  const [planState, setPlanState] = useState<PlanState>("loading");
  const [detailFailed, setDetailFailed] = useState(false);
  const asked = useRef(0);
  // The run shown: the task's newest, or the one just started here.
  const [runId, setRunId] = useState(item.run?.id ?? "");
  const readTask = useCallback(async () => {
    const ticket = ++asked.current;
    const [task, plans] = await Promise.allSettled([loadTask(item.id), loadTaskPlans(item.id)]);
    if (ticket !== asked.current) return;
    if (task.status === "fulfilled") setDetail(readTaskDetail(task.value));
    setDetailFailed(task.status === "rejected");
    if (plans.status === "fulfilled") setPlan(readTaskPlan(plans.value));
    setPlanState(plans.status === "fulfilled" ? "ready" : "failed");
  }, [item.id]);
  useEffect(() => {
    void readTask();
    return () => {
      asked.current += 1;
    };
  }, [readTask]);

  const refresh = useCallback(async () => {
    if (!runId) return;
    try {
      setRun((await loadRun(runId)).run as WorkflowRun);
      setError("");
    } catch (reason) {
      setError((reason as MobileError).status === 404 ? "The run is not there any more." : "The run could not be loaded.");
    }
  }, [runId]);
  useRefreshEvent(() => Promise.all([refresh(), readTask()]));
  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => !document.hidden && void refresh(), POLL_MS);
    return () => window.clearInterval(timer);
  }, [refresh]);
  return { run, error, detail, detailFailed, plan, planState, runId, setRunId, refresh, readTask };
}

function CaseFacts({ item, workspace, detail }: { item: Case; workspace: string; detail: TaskDetail | null }) {
  const facts: [string, string][] = (
    [
      ["State", stateLabel(item.state)],
      ["Priority", item.priority ? item.priority[0].toUpperCase() + item.priority.slice(1) : ""],
      ["Type", detail?.issueType ? detail.issueType[0].toUpperCase() + detail.issueType.slice(1) : ""],
      ["Assignee", item.assignee],
      ["Reporter", item.reporter],
      ["Workspace", workspace],
      ["Source", sourceLabel(item.source)],
    ] as [string, string][]
  ).filter(([, value]) => value);
  return (
    <section className="m-panel" aria-label="Work item">
      <h2 className="m-item-title">{item.title}</h2>
      <dl className="m-facts">
        {facts.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      {detail?.labels.length ? (
        <p className="m-labels">
          {detail.labels.map((label) => (
            <span key={label} className="m-tag">
              {label}
            </span>
          ))}
        </p>
      ) : null}
      {item.url && (
        <a className="m-link" href={item.url} target="_blank" rel="noreferrer">
          Open in {sourceLabel(item.source) || "the tracker"}
        </a>
      )}
    </section>
  );
}

function CaseRun({ run, onOpen }: { run: WorkflowRun; onOpen: () => void }) {
  return (
      <section aria-labelledby="m-case-run">
        <h2 id="m-case-run" className="m-section">
          Run
        </h2>
        <button type="button" className="m-run-card" onClick={onOpen}>
          <span className="m-run-card-text">
            <StatusLabel label={runStatusLabel(run)} tone={runTone(run.status)} />
            <span>{isFinished(run.status) ? run.title : runPositionText(run) || run.title}</span>
          </span>
          <Icon name="chevronRight" size={18} className="m-row-chevron" />
        </button>
      </section>
  );
}

function CasePlan({ plan, state, onRetry }: { plan: TaskPlan | null; state: PlanState; onRetry: () => unknown }) {
  return (
    <section className="m-panel" aria-labelledby="m-case-plan">
      <h2 id="m-case-plan" className="m-section">
        Change plan
      </h2>
      {plan ? (
        <>
          <p>
            <b>{planStatusLabel(plan.status)}</b>
            <span className="m-muted">
              {" "}
              · Version {plan.version}
              {plan.acceptance ? ` · ${plan.acceptance} acceptance criteria` : ""}
            </span>
          </p>
          {plan.understood && <p className="m-muted">{plan.understood}</p>}
          {plan.openQuestions.length > 0 && (
            <>
              <p>
                <b>Open questions</b>
              </p>
              <ul className="m-list">
                {plan.openQuestions.map((question) => (
                  <li key={question}>{question}</li>
                ))}
              </ul>
            </>
          )}
        </>
      ) : state === "failed" ? (
        <LoadProblem text="The change plan could not be loaded." onRetry={onRetry} />
      ) : (
        <p className="m-muted">{state === "loading" ? "Loading…" : "No change plan yet."}</p>
      )}
    </section>
  );
}

function CaseComments({ detail }: { detail: TaskDetail }) {
  return (
      <section className="m-panel" aria-labelledby="m-case-comments">
        <h2 id="m-case-comments" className="m-section">
          Comments <span className="m-count">{detail.commentsTotal}</span>
        </h2>
        {detail.comments.map((comment) => (
          <div key={comment.key} className="m-comment">
            <p className="m-muted">
              {[comment.author, comment.created && formatDate(comment.created)].filter(Boolean).join(" · ")}
            </p>
            <p>{comment.body.length > COMMENT_CHARS ? `${comment.body.slice(0, COMMENT_CHARS)}…` : comment.body}</p>
          </div>
        ))}
      </section>
  );
}

export function CasePage({
  item,
  workspace,
  onBack,
  onOpenRun,
}: {
  item: Case;
  workspace: string;
  onBack: () => void;
  onOpenRun: (runId: string, title: string) => void;
}) {
  const { run, error, detail, detailFailed, plan, planState, runId, setRunId, refresh, readTask } = useCaseData(item);
  const subject = `${item.key} · ${item.title}`;

  return (
    <div className="m-screen">
      <DetailHeader title={item.key} subtitle={item.title} onBack={onBack} />
      <main className="m-body">
        <CaseFacts item={item} workspace={workspace} detail={detail} />

        {run && <CaseRun run={run} onOpen={() => onOpenRun(run.id, subject)} />}
        {error && <LoadProblem text={error} onRetry={refresh} />}
        {/* A finished run (completed, stopped, failed) never blocks the next one: the task can be started again. */}
        {(!runId || (run !== null && isFinished(run.status))) && (
          <RunStart item={item} issueType={detail?.issueType ?? ""} onStarted={(id) => {
            setRunId(id);
            onOpenRun(id, subject);
          }} />
        )}

        <CasePlan plan={plan} state={planState} onRetry={readTask} />

        {detailFailed && !detail && (
          <LoadProblem text="The description and comments could not be loaded." onRetry={readTask} />
        )}
        {detail?.description && (
          <details className="m-panel m-fold-panel">
            <summary>Description</summary>
            <p className="m-wrap-text">{detail.description}</p>
          </details>
        )}

        {detail && detail.comments.length > 0 && <CaseComments detail={detail} />}
      </main>
    </div>
  );
}
