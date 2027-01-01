import type { ReactNode } from "react";

import { useLocale, type Locale } from "../../../i18n/index";
import { nextActionText, toolCallsText, validationText } from "../codingDetailText";
import { sessionsText } from "../codingSessionsGerman";
import type { WorkJobFacts } from "./workJobFacts";
import type { WorkJob } from "./workJobs";
import { WorkJobRuns } from "./WorkJobRuns";
import { linkWord, overviewWord, reasonWord, runtimeWord } from "./workOverviewWords";

// "idle": this job's detail was not asked for; "missing": it was read and is not there.
export type FactsState = "idle" | "loading" | "missing" | "ready";

type CardProps = {
  job: WorkJob;
  selected: boolean;
  factsState: FactsState;
  facts: WorkJobFacts | null;
  onLoad: (id: string) => void;
  onOpen: (id: string) => void;
};

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return <div className="work-job__fact"><dt>{label}</dt><dd>{children}</dd></div>;
}

function detailFact(locale: Locale, state: FactsState, value: string | null | undefined, absent: "notReported" | "noCost"): string {
  if (state === "idle") return overviewWord(locale, "notLoaded");
  if (state === "loading") return overviewWord(locale, "loading");
  if (state === "missing") return overviewWord(locale, "unavailable");
  return value || overviewWord(locale, absent);
}

function JobFacts({ job, factsState, facts }: Pick<CardProps, "job" | "factsState" | "facts">) {
  const locale = useLocale();
  const word = (key: Parameters<typeof overviewWord>[1]) => overviewWord(locale, key);
  const { session, runs } = job;
  const assignee = session.workItem.assignee_display || session.workItem.assignee;
  const validation = facts?.validation ?? session.validation;
  const toolCalls = facts ? toolCallsText(locale, validation) : null;
  const runtime = facts?.runtime ? runtimeWord(locale, facts.runtime) : null;
  const stateOf = (read: boolean | undefined): FactsState => (factsState === "ready" && !read ? "missing" : factsState);
  return (
    <dl className="work-job__facts">
      <Fact label={word("next")}>{nextActionText(locale, session.nextAction)}</Fact>
      <Fact label={word("repositories")}>{session.repositories.join(", ") || word("noRepository")}</Fact>
      <Fact label={word("agent")}>{runs.length ? runs[0].agent_type || word("notReported") : word("noAgent")}</Fact>
      {runs.length ? <Fact label={word("runtime")}>{detailFact(locale, stateOf(facts?.runtimeRead), runtime, "notReported")}</Fact> : null}
      <Fact label={word("checks")}>{validationText(locale, validation)}{toolCalls ? ` · ${toolCalls}` : ""}</Fact>
      <Fact label={word("cost")}>{detailFact(locale, stateOf(facts?.usageRead), facts?.cost, "noCost")}</Fact>
      {assignee ? <Fact label={word("assignee")}>{assignee}</Fact> : null}
    </dl>
  );
}

function JobActions({ job, factsState, onLoad, onOpen }: Pick<CardProps, "job" | "factsState" | "onLoad" | "onOpen">) {
  const locale = useLocale();
  const { link, session } = job;
  const named = (label: string) => `${label}: ${session.sourceKey}`;
  const open = overviewWord(locale, "open");
  const load = overviewWord(locale, factsState === "loading" ? "loading" : factsState === "idle" ? "load" : "reload");
  const linkLabel = link ? linkWord(locale, link.label) : "";
  return (
    <div className="work-job__actions">
      {link ? (
        <a className="work-area__button work-area__button--primary" href={link.href}
          aria-label={named(link.external ? `${linkLabel} (${overviewWord(locale, "newTab")})` : linkLabel)}
          {...(link.external ? { target: "_blank", rel: "noreferrer" } : {})}>{linkLabel}</a>
      ) : null}
      <button type="button" className={`work-area__button${link ? "" : " work-area__button--primary"}`}
        aria-label={named(open)} onClick={() => onOpen(job.id)}>{open}</button>
      <button type="button" className="work-area__button" aria-label={named(load)} disabled={factsState === "loading"}
        onClick={() => onLoad(job.id)}>{load}</button>
    </div>
  );
}

export function WorkJobCard({ job, selected, factsState, facts, onLoad, onOpen }: CardProps) {
  const locale = useLocale();
  const { session, waiting } = job;
  const titleId = `work-job-${job.id}`;
  return (
    <article className={`work-job${selected ? " is-selected" : ""}`} aria-labelledby={titleId} aria-current={selected ? "true" : undefined}
      aria-busy={factsState === "loading"} data-testid="work-job">
      <header className="work-job__header">
        <h3 id={titleId}><span className="work-card__key">{session.sourceKey}</span> {session.title}</h3>
        <span className={`work-badge work-badge--${session.tone}`}>{sessionsText(locale, session.statusLabel)}</span>
      </header>
      {waiting ? (
        <p className="work-job__waiting" data-testid="work-job-waiting">
          <strong>{overviewWord(locale, "needsMe")}: </strong>{reasonWord(locale, waiting.reason)}
          {waiting.recorded ? <span className="work-job__recorded">{waiting.recorded}</span> : null}
        </p>
      ) : null}
      <JobFacts job={job} factsState={factsState} facts={facts} />
      <WorkJobRuns job={job} facts={facts} />
      <JobActions job={job} factsState={factsState} onLoad={onLoad} onOpen={onOpen} />
    </article>
  );
}
