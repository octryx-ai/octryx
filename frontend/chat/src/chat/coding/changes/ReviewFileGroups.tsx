// The files of the review, grouped by what is known about them, and the review events of the open file.
import { formatLocaleNumber, text, useLocale, type Locale } from "../../../i18n/index";
import type { WorkCodingReviewEvent } from "../../work/workCodingReviewTypes";
import { labelForEvent } from "../codingReviewWorkspaceModel";
import { basisText, changeCounts, fileStatusText } from "./changeWords";
import { allTargets, eventBasis, eventBelongsTo, type ChangeOrigin, type ReviewGroups, type ReviewTarget } from "./reviewTargets";

type ListState = {
  events: WorkCodingReviewEvent[];
  // Files with feedback that was typed but not saved.
  draftKeys: string[];
  selectedKey: string | null;
  onSelect: (target: ReviewTarget) => void;
};

function targetFacts(locale: Locale, target: ReviewTarget, { events, draftKeys }: ListState): string {
  const count = events.filter((event) => eventBelongsTo(event, target)).length;
  const facts: string[] = [];
  if (target.origin && !target.file) facts.push(target.origin.repository, target.origin.revision.slice(0, 19));
  if (target.file) {
    facts.push(fileStatusText(locale, target.file.status), changeCounts(locale, target.file));
    if (!target.planned) facts.push(text(locale, "not planned", "nicht geplant"));
  }
  if (count) facts.push(count === 1 ? text(locale, "1 event", "1 Ereignis") : text(locale, `${count} events`, `${count} Ereignisse`));
  else if (!target.file && !target.origin) facts.push(text(locale, "ready", "bereit"));
  if (draftKeys.includes(target.key)) facts.push(text(locale, "unsaved feedback", "nicht gespeichertes Feedback"));
  return facts.join(" · ");
}

function FileGroup({ title, note, targets, list }: { title: string; note?: string; targets: ReviewTarget[]; list: ListState }) {
  const locale = useLocale();
  if (!targets.length) return null;
  return (
    <div className="coding-changes__group" role="group" aria-label={title}>
      <h3>{title}</h3>
      {note ? <p>{note}</p> : null}
      <div className="coding-review__file-list">
        {targets.map((target) => (
          <button key={target.key} type="button" className={target.key === list.selectedKey ? "is-active" : ""}
            aria-pressed={target.key === list.selectedKey} onClick={() => list.onSelect(target)}>
            <span title={target.path || undefined}>{target.path || text(locale, "Path not shown", "Pfad nicht angezeigt")}</span>
            <small>{targetFacts(locale, target, list)}</small>
          </button>
        ))}
      </div>
    </div>
  );
}

type GroupsProps = ListState & {
  groups: ReviewGroups;
  /** A change is on screen; without one the planned files are just that. */
  changeShown: boolean;
  runId: string | null;
  fileEvents: WorkCodingReviewEvent[];
  /** Where the open file was read; feedback given on another revision or run says so. */
  origin: ChangeOrigin | null;
};

function EventFacts({ event, origin }: { event: WorkCodingReviewEvent; origin: ChangeOrigin | null }) {
  const locale = useLocale();
  const facts = [
    event.line_number ? text(locale, `line ${event.line_number}`, `Zeile ${event.line_number}`) : text(locale, "file", "Datei"),
    severityLabel(locale, event.severity || "info"),
    basisText(locale, eventBasis(event, origin)),
  ];
  return <small>{facts.filter(Boolean).join(" · ")}</small>;
}

export function ReviewFileGroups({ groups, changeShown, runId, fileEvents, origin, ...list }: GroupsProps) {
  const locale = useLocale();
  const plannedTitle = changeShown ? text(locale, "Planned only", "Nur geplant") : text(locale, "Planned files", "Geplante Dateien");
  const plannedNote = groups.provesUnchanged
    ? text(locale, "Planned, but not part of the recorded change.", "Geplant, aber nicht Teil der erfassten Änderung.")
    : text(locale, "Planned, but not in the change shown here. That change is not proven complete, so these files may have changed.",
      "Geplant, aber nicht in der hier gezeigten Änderung. Deren Vollständigkeit ist nicht belegt; diese Dateien können geändert sein.");
  return (
    <aside className="coding-review__files" aria-label={text(locale, "Review files", "Dateien im Review")}>
      <div className="coding-review__section-heading">
        <span>{text(locale, "Files", "Dateien")}</span>
        <strong>{formatLocaleNumber(locale, allTargets(groups).length)}</strong>
      </div>
      {groups.checkouts.map(({ key, checkout, targets }) => (
        <FileGroup key={key} targets={targets} list={list}
          title={checkout.run_id === runId ? checkout.repository
            : `${checkout.repository} · ${text(locale, "sub-run", "Unterlauf")} ${checkout.run_id}`} />
      ))}
      <FileGroup title={plannedTitle} note={changeShown ? plannedNote : undefined} targets={groups.planned} list={list} />
      <FileGroup title={text(locale, "Other files with feedback", "Weitere Dateien mit Feedback")} targets={groups.feedback} list={list} />
      <div className="coding-review__event-list">
        <div className="coding-review__section-heading">
          <span>{text(locale, "Review events", "Review-Ereignisse")}</span>
          <strong>{fileEvents.length}</strong>
        </div>
        {fileEvents.length === 0 ? (
          <p>{text(locale, "No review feedback captured for this file.", "Für diese Datei ist kein Review-Feedback erfasst.")}</p>
        ) : null}
        {fileEvents.map((event) => (
          <article key={event.id} className={`coding-review__event is-${event.event_type}`}>
            <div>
              <strong>{eventLabel(locale, event.event_type)}</strong>
              <EventFacts event={event} origin={origin} />
            </div>
            <p>{event.body}</p>
          </article>
        ))}
      </div>
    </aside>
  );
}

const GERMAN_EVENTS: Record<string, string> = {
  inline_comment: "Kommentar", manual_edit: "Manuelle Änderung", diagnostic: "Diagnose", review_decision: "Review-Entscheidung",
};
const GERMAN_SEVERITIES: Record<string, string> = { info: "Info", low: "Niedrig", medium: "Mittel", high: "Hoch", critical: "Kritisch" };

function eventLabel(locale: Locale, eventType: string): string {
  const english = labelForEvent(eventType);
  return text(locale, english, GERMAN_EVENTS[eventType] ?? english);
}

function severityLabel(locale: Locale, severity: string): string {
  return text(locale, severity, GERMAN_SEVERITIES[severity] ?? severity);
}
