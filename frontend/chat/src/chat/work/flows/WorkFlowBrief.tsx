// One run's brief: what the flow wrote, the items it cites (each with its link back to
// the source), who does what (the gathered items grouped by person, requester and parent)
// and where it was posted. A Teams post links here; the page reads at phone width.
import { lazy, Suspense, useEffect, useState } from "react";

import { readJson } from "../../../features/api/chatApiClient";
import { BriefTrends } from "../WorkTrends";
import { FlowMore } from "./FlowSection";
import { FlowTime } from "./FlowTime";
import { failure, message, say, useFlowText, type Message } from "./flowText";
import { briefPath, provenancePath, readBrief, runWord, type Brief, type TeamGroup } from "./workFlowsModel";

const MarkdownRenderer = lazy(async () => ({ default: (await import("../../../features/markdown/MarkdownRenderer")).MarkdownRenderer }));
const pageTheme = (): "light" | "dark" =>
  typeof document !== "undefined" && document.documentElement?.getAttribute("data-theme") === "light" ? "light" : "dark";
const NOT_LOADED = message("The brief could not be loaded.", "Das Briefing konnte nicht geladen werden.");
const NO_PROVENANCE = message("The provenance could not be loaded.", "Der Herkunftsnachweis konnte nicht geladen werden.");

export function WorkFlowBrief({ flowId, runId, onClose }: { flowId: string; runId: string; onClose: () => void }) {
  const { locale, t } = useFlowText();
  const [brief, setBrief] = useState<Brief | null>(null);
  const [problem, setProblem] = useState<Message | null>(null);
  useEffect(() => {
    readJson(briefPath(flowId, runId)).then((payload) => setBrief(readBrief(payload)))
      .catch((error) => setProblem(failure(error, NOT_LOADED)));
  }, [flowId, runId]);
  const downloadProvenance = async () => {
    setProblem(null);
    try {
      const body = JSON.stringify(await readJson(provenancePath(flowId, runId)), null, 2);
      const link = document.createElement("a");
      link.href = URL.createObjectURL(new Blob([body], { type: "application/json" }));
      link.download = `provenance-${runId}.json`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    } catch (error) {
      setProblem(failure(error as Error, NO_PROVENANCE));
    }
  };
  return (
    <article className="work-flows__brief" data-testid="work-flows-brief" aria-label={t("Brief", "Briefing")}>
      <button type="button" className="work-area__button" onClick={onClose}>{t("All flows", "Alle Flows")}</button>
      {problem ? <p className="work-flows__problem" role="alert">{say(locale, problem)}</p> : null}
      {brief === null && !problem ? <p className="work-flows__hint">{t("Loading the brief…", "Briefing wird geladen…")}</p> : null}
      {brief ? (
        <BriefContent brief={brief} onDownloadProvenance={() => void downloadProvenance()} />
      ) : null}
    </article>
  );
}

function BriefContent({ brief, onDownloadProvenance }: { brief: Brief; onDownloadProvenance: () => void }) {
  const { t } = useFlowText();
  return (
    <>
      <h2>{brief.flowName}</h2>
      <BriefFacts brief={brief} />
      {brief.text ? (
        <div className="work-flows__brief-text" data-testid="work-flows-brief-text">
          <Suspense fallback={<p className="work-flows__brief-plain">{brief.text}</p>}>
            <MarkdownRenderer content={brief.text} theme={pageTheme()} />
          </Suspense>
        </div>
      ) : <p className="work-flows__hint">{t("This run wrote no brief.", "Dieser Lauf hat kein Briefing geschrieben.")}</p>}
      {brief.truncated ? (
        <p className="work-flows__hint">
          {t("Written from part of what was gathered: there was more than fits.",
            "Aus einem Teil des Gesammelten geschrieben: Es war mehr, als hineinpasst.")}
        </p>
      ) : null}
      {brief.items.length ? <CitedItems items={brief.items} /> : null}
      {brief.team ? (
        <section aria-label={t("Who does what", "Wer macht was")} data-testid="work-flows-team">
          <h3>{t("Who does what", "Wer macht was")}</h3>
          <TeamGroups title={t("By person", "Nach Person")} groups={brief.team.byAssignee} />
          <TeamGroups title={t("By requester", "Nach anfragender Person")} groups={brief.team.byRequester} />
          <TeamGroups title={t("By parent", "Nach übergeordnetem Eintrag")} groups={brief.team.byParent} />
        </section>
      ) : null}
      {brief.trends ? <BriefTrends trends={brief.trends} /> : null}
      <FlowMore title={t("Technical details", "Technische Details")}>
        <button type="button" className="work-area__button" data-testid="work-flows-provenance"
          onClick={onDownloadProvenance}>{t("Provenance (JSON)", "Herkunftsnachweis (JSON)")}</button>
      </FlowMore>
    </>
  );
}

// When the brief was written, how its run ended, who let it on and where it was posted.
function BriefFacts({ brief }: { brief: Brief }) {
  const { locale, t } = useFlowText();
  return (
    <p className="work-flows__hint">
      {brief.createdAt ? <FlowTime value={brief.createdAt} /> : null} · {runWord({ status: brief.runStatus, outcome: brief.runOutcome }, locale)}
      {brief.approval ? (
        <span data-testid="work-flows-brief-approval">
          {t(" · Let on by ", " · Freigegeben von ")}{brief.approval.name || t("a person", "einer Person")} <FlowTime value={brief.approval.at} />
        </span>
      ) : null}
      {brief.posted.map((entry) => <span key={`${entry.target}-${entry.at}`}>{t(" · Posted to ", " · Gepostet in ")}{entry.target}</span>)}
    </p>
  );
}

function CitedItems({ items }: { items: Brief["items"] }) {
  const { t } = useFlowText();
  return (
    <section aria-label={t("Items the brief cites", "Einträge, die das Briefing zitiert")}>
      <h3>{t("Cited items", "Zitierte Einträge")}</h3>
      <ul className="work-flows__items">
        {items.map((item) => (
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
