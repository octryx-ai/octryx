// One run's brief: what the flow wrote, the items it cites (each with its link back to
// the source), who does what (the gathered items grouped by person, requester and parent)
// and where it was posted. A Teams post links here; the page reads at phone width.
import { lazy, Suspense, useEffect, useState } from "react";

import { TimeText } from "../../../admin/utils/TimeText";
import { readJson } from "../../chatApiClient";
import { BriefTrends } from "../WorkTrends";
import { briefPath, provenancePath, readBrief, runWord, type Brief, type TeamGroup } from "./workFlowsModel";

const MarkdownRenderer = lazy(async () => ({ default: (await import("../../MarkdownRenderer")).MarkdownRenderer }));
const pageTheme = (): "light" | "dark" =>
  typeof document !== "undefined" && document.documentElement?.getAttribute("data-theme") === "light" ? "light" : "dark";

export function WorkFlowBrief({ flowId, runId, onClose }: { flowId: string; runId: string; onClose: () => void }) {
  const [brief, setBrief] = useState<Brief | null>(null);
  const [problem, setProblem] = useState("");
  useEffect(() => {
    readJson(briefPath(flowId, runId)).then((payload) => setBrief(readBrief(payload)))
      .catch((error) => setProblem(error?.message || "The brief could not be loaded."));
  }, [flowId, runId]);
  const downloadProvenance = async () => {
    try {
      const body = JSON.stringify(await readJson(provenancePath(flowId, runId)), null, 2);
      const link = document.createElement("a");
      link.href = URL.createObjectURL(new Blob([body], { type: "application/json" }));
      link.download = `provenance-${runId}.json`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    } catch (error) {
      setProblem((error as Error)?.message || "The provenance could not be loaded.");
    }
  };
  return (
    <article className="work-flows__brief" data-testid="work-flows-brief" aria-label="Brief">
      <button type="button" className="work-area__button" onClick={onClose}>All flows</button>
      {problem ? <p className="work-flows__problem" role="alert">{problem}</p> : null}
      {brief === null && !problem ? <p className="work-flows__hint">Loading the brief…</p> : null}
      {brief ? (
        <>
          <h2>{brief.flowName}</h2>
          <p className="work-flows__hint">
            {brief.createdAt ? <TimeText value={brief.createdAt} /> : null} · {runWord({ status: brief.runStatus, outcome: brief.runOutcome })}
            {brief.approval ? <span data-testid="work-flows-brief-approval"> · Let on by {brief.approval.name} <TimeText value={brief.approval.at} /></span> : null}
            {brief.posted.map((entry) => <span key={`${entry.target}-${entry.at}`}> · Posted to {entry.target}</span>)}
          </p>
          <button type="button" className="work-area__button" data-testid="work-flows-provenance"
            onClick={() => void downloadProvenance()}>Provenance (JSON)</button>
          {brief.text ? (
            <div className="work-flows__brief-text" data-testid="work-flows-brief-text">
              <Suspense fallback={<p className="work-flows__brief-plain">{brief.text}</p>}>
                <MarkdownRenderer content={brief.text} theme={pageTheme()} />
              </Suspense>
            </div>
          ) : <p className="work-flows__hint">This run wrote no brief.</p>}
          {brief.truncated ? <p className="work-flows__hint">Written from part of what was gathered: there was more than fits.</p> : null}
          {brief.items.length ? (
            <section aria-label="Items the brief cites">
              <h3>Cited items</h3>
              <ul className="work-flows__items">
                {brief.items.map((item) => (
                  <li key={item.id} data-testid="work-flows-brief-item">
                    {item.link ? <a href={item.link} target="_blank" rel="noreferrer">{item.id}</a> : <strong>{item.id}</strong>}
                    {` ${item.title}`}
                    <span className="work-flows__item-facts">
                      {[item.status, item.assignee, item.customer, item.from].filter(Boolean).join(" · ")}
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          ) : null}
          {brief.team ? (
            <section aria-label="Who does what" data-testid="work-flows-team">
              <h3>Who does what</h3>
              <TeamGroups title="By person" groups={brief.team.byAssignee} />
              <TeamGroups title="By requester" groups={brief.team.byRequester} />
              <TeamGroups title="By parent" groups={brief.team.byParent} />
            </section>
          ) : null}
          {brief.trends ? <BriefTrends trends={brief.trends} /> : null}
        </>
      ) : null}
    </article>
  );
}

function TeamGroups({ title, groups }: { title: string; groups: TeamGroup[] }) {
  if (!groups.length) return null;
  return (
    <>
      <h4>{title}</h4>
      <ul className="work-flows__items">
        {groups.map((group) => (
          <li key={group.label} data-testid="work-flows-team-group">
            <strong>{group.label}</strong>{` ${group.count}: `}
            {group.items.map((item, index) => (
              <span key={`${index}-${item.id}`}>
                {index ? ", " : ""}
                {item.link ? <a href={item.link} target="_blank" rel="noreferrer" title={item.title}>{item.id}</a> : item.id}
              </span>
            ))}
          </li>
        ))}
      </ul>
    </>
  );
}
