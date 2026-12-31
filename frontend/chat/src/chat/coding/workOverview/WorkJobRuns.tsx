import { useLocale } from "../../../i18n/index";
import { statusText } from "../codingDetailText";
import { CodingTime } from "../CodingTime";
import type { CodingAgentChatSession } from "../codingTypes";
import type { WorkJobFacts } from "./workJobFacts";
import { runStatus, type WorkJob } from "./workJobs";
import { earlierRunsWord, overviewWord } from "./workOverviewWords";

const SHOWN_RUNS = 3;

type RunProps = { run: CodingAgentChatSession; latest: boolean; cost: string | undefined; jobKey: string };

function RunRow({ run, latest, cost, jobKey }: RunProps) {
  const locale = useLocale();
  const name = overviewWord(locale, latest ? "latestRun" : "earlierRun");
  const chat = overviewWord(locale, "chat");
  const status = runStatus(run).replaceAll("_", " ");
  return (
    <li className="work-job__run">
      <strong>{name}</strong>
      <CodingTime value={run.started_at} fallback={overviewWord(locale, "startUnknown")} />
      <span>{status ? statusText(locale, status) : overviewWord(locale, "notReported")}</span>
      {run.restart ? <span>{overviewWord(locale, "restarted")}</span> : null}
      {cost ? <span>{cost}</span> : null}
      {run.chat_url ? <a href={run.chat_url} aria-label={`${chat}: ${jobKey}, ${name}`}>{chat}</a> : null}
    </li>
  );
}

// Retries stay in sight: the newest runs are listed, any further ones open in place.
export function WorkJobRuns({ job, facts }: { job: WorkJob; facts: WorkJobFacts | null }) {
  const locale = useLocale();
  if (!job.runs.length) return null;
  const further = job.runs.slice(SHOWN_RUNS);
  const row = (run: CodingAgentChatSession) => (
    <RunRow key={run.id} run={run} latest={run === job.runs[0]} cost={facts?.runCosts.get(run.id)} jobKey={job.session.sourceKey} />
  );
  return (
    <div className="work-job__runs">
      <h4>{overviewWord(locale, "runs")} ({job.runs.length})</h4>
      <ul>{job.runs.slice(0, SHOWN_RUNS).map(row)}</ul>
      {further.length ? (
        <details>
          <summary>{earlierRunsWord(locale, further.length)}</summary>
          <ul>{further.map(row)}</ul>
        </details>
      ) : null}
    </div>
  );
}
