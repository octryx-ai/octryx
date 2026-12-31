import { useEffect, useState } from "react";

import "../workflowRun/workflowRun.css";
import { text, useLocale, type Locale } from "../../i18n/index";
import { readJson } from "../../features/api/chatApiClient";
import { INSTALL_LAUNCHER_HREF, sampleRunBadge } from "../../features/workflowRun/workflowRunModel";
import { runStatusTone } from "../../features/workflowRun/workflowRunStatus";
import { runsForWorkItemPath } from "../../features/workflowRun/workflowRunRequests";
import { type RunRow } from "../../features/workflowRun/workflowRunTypes";
import { DetailSection } from "./WorkItemDetailParts";
import { followUp, nextStepLabel, runFlag, runStatus, runStop, sampleRun } from "./WorkItemRunText";
import { runNextStep, runsNeedingYouFirst } from "./workItemRunsModel";
import type { WorkItem } from "./workItemTypes";

// The runs shown on Overview; the rest are counted, never listed (the panel stays short).
export const RUNS_SHOWN = 5;

// The Work item's workflow runs (S1 anchor) on Overview: the runs that wait for a person first, then newest first, each
// with the link to where it continues. Nothing at all while the item has none; starting a run is the header's
// "Start workflow" (WorkItemRunStart), never a form here.
export function WorkItemRuns({ item }: { item: WorkItem }) {
  const locale = useLocale();
  const [runs, setRuns] = useState<RunRow[]>([]);
  const [failure, setFailure] = useState<{ message: string } | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    void readJson<{ runs: RunRow[] }>(runsForWorkItemPath(item.id))
      .then((payload) => {
        if (cancelled) return;
        setRuns(payload.runs || []);
        setFailure(null);
      })
      .catch((reason: unknown) => {
        if (!cancelled) setFailure({ message: reason instanceof Error ? reason.message : "" });
      });
    return () => {
      cancelled = true;
    };
  }, [item.id, attempt]);

  const title = text(locale, "Workflow runs", "Workflow-Läufe");
  if (failure) {
    return (
      <DetailSection title={title}>
        <p className="work-detail__empty" role="alert">
          {failure.message || text(locale, "The runs could not be loaded.", "Die Läufe konnten nicht geladen werden.")}
        </p>
        <button type="button" className="work-area__button" onClick={() => setAttempt((value) => value + 1)}>
          {text(locale, "Try again", "Erneut versuchen")}
        </button>
      </DetailSection>
    );
  }
  if (!runs.length) return null;
  const hidden = runs.length - RUNS_SHOWN;
  return (
    <DetailSection title={title}>
      <div className="work-detail__runs" data-testid="work-detail-runs">
        <ul className="workflow-run-list">
          {runsNeedingYouFirst(runs).slice(0, RUNS_SHOWN).map((run) => <RunLine key={run.id} run={run} locale={locale} />)}
        </ul>
        {hidden > 0 ? (
          <p className="work-detail__empty">
            {hidden === 1 ? text(locale, "1 earlier run", "1 früherer Lauf") : text(locale, `${hidden} earlier runs`, `${hidden} frühere Läufe`)}
          </p>
        ) : null}
      </div>
    </DetailSection>
  );
}

function RunLine({ run, locale }: { run: RunRow; locale: Locale }) {
  const flag = runFlag(locale, run);
  const next = runNextStep(run);
  const label = next ? nextStepLabel(locale, next) : "";
  const failure = followUp(locale, run);
  const stop = runStop(locale, run);
  const sample = sampleRun(locale);
  return (
    <li className={next?.needsYou ? "work-run-line is-waiting" : "work-run-line"}>
      <span>{run.title}</span>{" "}
      {sampleRunBadge(run) ? (
        <>
          <span className="work-badge work-badge--info" title={sample.title}>{sample.label}</span>{" "}
        </>
      ) : null}
      <span className={`work-badge work-badge--${runStatusTone(run.status)}`}>{flag ?? runStatus(locale, run)}</span>{" "}
      {flag ? <span className="work-detail__empty">{runStatus(locale, run)}</span> : null}{" "}
      {stop ? <span className="work-detail__empty">{stop}</span> : null}{" "}
      {failure ? (
        <span className="work-detail__empty" role="alert">
          {failure.text}
          {failure.needsDevice ? (
            <>
              {" "}
              <a href={INSTALL_LAUNCHER_HREF}>
                {text(locale, "Pair Claude Code with the launcher", "Claude Code mit dem Launcher koppeln")}
              </a>
            </>
          ) : null}
        </span>
      ) : null}{" "}
      {next ? <a className="work-run-line__next" href={next.href} aria-label={`${label}: ${run.title}`}>{label}</a> : null}
    </li>
  );
}
