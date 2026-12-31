import { useMemo } from "react";

import { useLocale } from "../../../i18n/index";
import type { CodingSessionDetailData, CodingSessionSummary } from "../codingTypes";
import { WorkJobCard, type FactsState } from "./WorkJobCard";
import { workJobFacts } from "./workJobFacts";
import { workJobs } from "./workJobs";
import { overviewWord } from "./workOverviewWords";
import "./workOverview.css";

export type CodingSessionView = "jobs" | "list";

type SwitchProps = { view: CodingSessionView; onChange: (view: CodingSessionView) => void };

export function WorkViewSwitch({ view, onChange }: SwitchProps) {
  const locale = useLocale();
  return (
    <div className="work-overview__choices" role="group" aria-label={overviewWord(locale, "view")}>
      {(["jobs", "list"] as const).map((key) => (
        <button key={key} type="button" className={`work-area__button${view === key ? " is-active" : ""}`}
          aria-pressed={view === key} onClick={() => onChange(key)}>
          {overviewWord(locale, key === "jobs" ? "overview" : "sessions")}
        </button>
      ))}
    </div>
  );
}

type OverviewProps = {
  sessions: CodingSessionSummary[];
  selectedId: string | null;
  // The Coding page's one loaded detail; only the selected job can show facts from it.
  detail: CodingSessionDetailData | null;
  detailLoading: boolean;
  needsMeOnly: boolean;
  onNeedsMeOnly: (only: boolean) => void;
  onLoad: (id: string) => void;
  onOpen: (id: string) => void;
};

/** The page's sessions as jobs. It reads nothing itself and starts nothing: every control navigates, selects or filters. */
export function WorkOverview({ sessions, selectedId, detail, detailLoading, needsMeOnly, onNeedsMeOnly, onLoad, onOpen }: OverviewProps) {
  const locale = useLocale();
  const jobs = useMemo(() => workJobs(sessions), [sessions]);
  const selectedSession = sessions.find((session) => session.id === selectedId) || null;
  const facts = useMemo(() => (selectedSession ? workJobFacts(selectedSession, detail) : null), [selectedSession, detail]);
  if (!jobs.length) return null;
  const waiting = jobs.filter((job) => job.waiting);
  const shown = needsMeOnly ? waiting : jobs;
  const factsState = (id: string): FactsState => {
    if (id !== selectedId) return "idle";
    if (detailLoading) return "loading";
    return facts ? "ready" : "missing";
  };
  return (
    <div className="work-overview">
      <div className="work-overview__choices" role="group" aria-label={overviewWord(locale, "filter")}>
        {([["allJobs", false, jobs.length], ["needsMe", true, waiting.length]] as const).map(([key, only, count]) => (
          <button key={key} type="button" className={`work-area__button${needsMeOnly === only ? " is-active" : ""}`}
            aria-pressed={needsMeOnly === only} onClick={() => onNeedsMeOnly(only)}>
            {overviewWord(locale, key)} ({count})
          </button>
        ))}
      </div>
      <p className="work-overview__hint">{overviewWord(locale, "needsMeHint")}</p>
      {shown.length ? (
        <ul className="work-overview__jobs">
          {shown.map((job) => (
            <li key={job.id}>
              <WorkJobCard job={job} selected={job.id === selectedId} factsState={factsState(job.id)}
                facts={job.id === selectedId ? facts : null} onLoad={onLoad} onOpen={onOpen} />
            </li>
          ))}
        </ul>
      ) : <p className="work-overview__hint" role="status">{overviewWord(locale, "nothingWaits")}</p>}
    </div>
  );
}
