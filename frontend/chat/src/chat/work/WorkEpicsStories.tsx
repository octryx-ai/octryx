// The stories of one epic with their sub-tasks: lane, reason, checks and pull request as recorded.

import { text, useLocale } from "../../i18n/index";
import { StatusLabel } from "../../layout/StatusLabel";
import { checksTone, laneTone, type EpicProgressRow, type EpicProgressStory } from "./epicViewModel";
import { checksText, epicReasonText, epicTasksDoneText, laneText } from "./workEpicsText";

// The pull request link already says "open" or "merged"; the reason would repeat it.
const PULL_REQUEST_REASONS = new Set(["pull request open", "merged"]);

type RowActions = { failedRowId: string | null; onOpen: (row: EpicProgressRow) => void };

export function WorkEpicsStories({ stories, failedRowId, onOpen }: { stories: EpicProgressStory[] } & RowActions) {
  const locale = useLocale();
  return (
    <section className="work-epics__stories" aria-label={text(locale, "Stories", "Storys")}>
      {stories.map((story) => <StoryRow key={story.id} story={story} failedRowId={failedRowId} onOpen={onOpen} />)}
    </section>
  );
}

function RowLine({ row, failedRowId, onOpen }: { row: EpicProgressRow } & RowActions) {
  const locale = useLocale();
  const reason = row.pullRequest && PULL_REQUEST_REASONS.has(row.reason) ? "" : epicReasonText(locale, row.reason);
  const phase = row.runPhase && epicReasonText(locale, row.runPhase) !== reason ? epicReasonText(locale, row.runPhase) : "";
  // A lane that still moves names its reason, or says that none was recorded.
  const unexplained = !reason && !phase && !row.pullRequest && row.lane !== "done";
  return (
    <span className="work-epics__row">
      <button type="button" className="work-epics__row-name" data-work-item-id={row.id} onClick={() => onOpen(row)}>{row.key} · {row.title}</button>
      <StatusLabel label={laneText(locale, row.lane)} tone={laneTone(row.lane)} />
      {row.needsYou ? <StatusLabel label={text(locale, "Needs you", "Wartet auf Sie")} tone="attention" /> : null}
      {row.checks ? <StatusLabel label={checksText(locale, row.checks)} tone={checksTone(row.checks)} /> : null}
      <span className="work-epics__reason">
        {unexplained ? text(locale, "No reason recorded", "Kein Grund erfasst")
          : [reason, phase && `${text(locale, "Run", "Lauf")}: ${phase}`].filter(Boolean).join(" · ")}
      </span>
      {row.pullRequest ? (
        <span className="work-epics__pr">
          {row.pullRequest.url
            ? <a href={row.pullRequest.url} target="_blank" rel="noreferrer">Pull request</a>
            : "Pull request"}
          {row.pullRequest.status ? ` (${epicReasonText(locale, row.pullRequest.status).toLowerCase()})` : ""}
        </span>
      ) : null}
      {failedRowId === row.id ? (
        <span className="work-epics__failure" role="alert">
          {row.key || text(locale, "The item", "Der Vorgang")} {text(locale, "could not be opened.", "konnte nicht geöffnet werden.")}{" "}
          <button type="button" className="work-area__button" onClick={() => onOpen(row)}>
            {text(locale, "Try again", "Erneut versuchen")}
          </button>
        </span>
      ) : null}
    </span>
  );
}

function StoryRow({ story, failedRowId, onOpen }: { story: EpicProgressStory } & RowActions) {
  const locale = useLocale();
  const done = epicTasksDoneText(locale, story);
  return (
    <div className="work-epics__story" data-testid="work-epics-story" data-lane={story.lane}>
      <RowLine row={story} failedRowId={failedRowId} onOpen={onOpen} />
      {done ? <span className="work-epics__story-progress">{done}</span> : null}
      {story.tasks.length ? (
        <ul className="work-epics__tasks">
          {story.tasks.map((task) => <li key={task.id} data-testid="work-epics-task"><RowLine row={task} failedRowId={failedRowId} onOpen={onOpen} /></li>)}
        </ul>
      ) : null}
    </div>
  );
}
